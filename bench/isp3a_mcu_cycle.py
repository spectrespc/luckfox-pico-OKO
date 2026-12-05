#!/usr/bin/env python3
"""Timed MCU read-only cycles for the ISP3A keep-media path (R2 gate).

Uses the bench-only `ae_wakeup_mode=5` MCU hook: after ENTER the MCU stays
read-only for 10 s, writes the DDR ring, then sends AP_RESUME.  This gives a
real sleep window without the broken RTC wake and without scene motion.

Per cycle:
  - force the keep-media/alwayson flags and ae_wakeup_mode=5 at 0x1001c0c;
  - take the pre sample, `echo mem`, wait for the AP to go down/up;
  - take the post sample and read the MCU ring;
  - PASS if the sleep is ~10 s, the ring is valid with a resume entry and
    live ris/ae/lo/hi, and no new mipi/fsfe/sfc/ubi errors or divinus restart.

The divinus [sleep] switch is turned off first; the cycles are driven
manually so the divinus meta copy cannot overwrite the test mode.

Examples:
    bench/run.sh isp3a_mcu_cycle.py --cycles 10
    bench/run.sh isp3a_mcu_cycle.py --cycles 3 --transport telnet
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import isp3a_check as core

ROOT = Path(__file__).resolve().parents[1]
META_AE_MODE = 0x1001C0C
DELAY_MODE = 5


def log(message):
    print(message)
    sys.stdout.flush()


def run(t, command, timeout=15.0):
    return core.run_once(t, command, timeout=timeout)


def prepare(t):
    # The divinus sleep policy would copy the meta over 0x1001c0c and arm the
    # (broken) RTC path; the manual cycles must own the meta and the mem write.
    # The YAML is set to enable:false; if the running config still has sleep
    # enabled (or the API is down), restart divinus cleanly instead of SIGHUP:
    # a HUP can leave the API dead on this image.
    run(t, "sed -i '/^sleep:/,/^[a-z]/ s/^  enable: true/  enable: false/' "
           "/userdata/divinus.yaml; true")
    cfg = core.sleep_config()
    if cfg is None or cfg.get("enable"):
        run(t, "killall divinus 2>/dev/null || true; sleep 1; "
               ". /etc/profile.d/RkEnv.sh; cd /userdata; "
               "setsid /oem/usr/bin/divinus >/tmp/div_cycle.log 2>&1 &")
        time.sleep(5.0)
        cfg = core.sleep_config()
        if cfg is None or cfg.get("enable"):
            raise RuntimeError("divinus is not running with sleep disabled")
    run(t, "echo 1 > /sys/devices/platform/rockchip-suspend/keep_media_suspend; "
           "echo alwayson > /sys/devices/platform/rockchip-suspend/aov_mode; "
           "echo 0 > /sys/devices/platform/rockchip-suspend/aov_alwayson_nomcu; "
           "echo 1 > /sys/devices/platform/rockchip-suspend/aov_wakeproxy; "
           "echo 60 > /sys/devices/platform/rockchip-suspend/aov_mcu_heartbeat_s")


def cleanup(t):
    try:
        run(t, "devmem 0x%x 32 0" % META_AE_MODE, timeout=5.0)
    except Exception:  # noqa: BLE001
        pass
    try:
        run(t, "echo 0 > /sys/devices/platform/rockchip-suspend/keep_media_suspend; "
               "echo proxy > /sys/devices/platform/rockchip-suspend/aov_mode; "
               "echo 0 > /sys/devices/platform/rockchip-suspend/aov_wakeproxy",
            timeout=5.0)
    except Exception:  # noqa: BLE001
        pass


def cycle(t, n, args, phase=None):
    if phase:
        phase("pre")
    run(t, "devmem 0x%x 32 %d" % (META_AE_MODE, DELAY_MODE))
    pre = core.probe_once(t)
    if phase:
        phase("sleep")
    try:
        run(t, "sync; echo mem > /sys/power/state", timeout=6.0)
    except Exception:  # noqa: BLE001
        pass

    down_at = core.wait_down(140.0)
    if down_at is None:
        return {"n": n, "pass": False, "error": "no suspend observed"}
    up_at = core.wait_up(70.0)
    if up_at is None:
        return {"n": n, "pass": False, "error": "no resume observed"}

    if phase:
        phase("post")
    post = core.probe_once(t)
    ring = core.read_mcu_ring(t, last=32)
    entries = ring.get("entries") or []
    resume = next((e for e in reversed(entries) if e.get("state") == 4), None)
    polls = [e for e in entries if e.get("state") == 3]

    new_err = {
        key: max(0, (post.get(key) or 0) - (pre.get(key) or 0))
        if pre.get(key) is not None and post.get(key) is not None else None
        for key in ("mipi", "fsfe", "sfc", "ubi")
    }
    sleep_s = post.get("sleep_s")
    checks = {
        "sleep_10s": sleep_s is not None and 8.0 <= sleep_s <= 20.0,
        "ring_magic": bool(ring.get("magic_ok")),
        "ring_resume": resume is not None and (resume.get("tick") or 0) >= 9000,
        "ring_stats": bool(polls) and all(
            (e.get("ris") or 0) != 0 or (e.get("lodif") or 0) != 0
            for e in polls[-4:]),
        "no_mipi": new_err["mipi"] == 0,
        "no_fsfe": new_err["fsfe"] == 0,
        "no_sfc": new_err["sfc"] == 0,
        "no_ubi": new_err["ubi"] == 0,
        "divinus_alive": (pre.get("divinus_pid") == post.get("divinus_pid")
                          and post.get("divinus_pid") is not None),
    }
    ok = all(checks.values())
    return {
        "n": n,
        "pass": ok,
        "checks": checks,
        "sleep_s": sleep_s,
        "resume_tick": resume.get("tick") if resume else None,
        "ring_head": (ring.get("header") or {}).get("head"),
        "ring_polls": len(polls),
        "new_errors": new_err,
        "aov_state": post.get("aov_state"),
        "pre_frame": pre.get("frame"),
        "post_frame": post.get("frame"),
        "pre_lodif": pre.get("lodif"),
        "post_lodif": post.get("lodif"),
        "pre_hidif": pre.get("hidif"),
        "post_hidif": post.get("hidif"),
        "ring": ring,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
    parser.add_argument("--cycles", type=int, default=10)
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    args = parser.parse_args()

    core.HOST = args.host
    out_dir = Path(args.out) / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)

    cycles = []
    try:
        prepare(args.transport)
        for n in range(1, args.cycles + 1):
            result = cycle(args.transport, n, args)
            cycles.append(result)
            log("cycle %d: %s sleep=%ss polls=%s errors=%s resume_t=%s"
                % (n, "PASS" if result.get("pass") else "FAIL",
                   result.get("sleep_s"), result.get("ring_polls"),
                   result.get("new_errors"), result.get("resume_tick")))
            if not result.get("pass"):
                log("  checks: %s" % result.get("checks"))
    finally:
        cleanup(args.transport)

    run_data = {
        "host": args.host,
        "cycles": cycles,
        "pass": bool(cycles) and all(c.get("pass") for c in cycles),
        "time": datetime.now().isoformat(timespec="seconds"),
    }
    (out_dir / "run.json").write_text(json.dumps(run_data, indent=2, sort_keys=True))
    log("artifacts: %s" % out_dir)
    log("verdict: %s" % ("PASS" if run_data["pass"] else "FAIL"))
    return 0 if run_data["pass"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:  # noqa: BLE001
        log("ERROR: %s" % err)
        sys.exit(2)
