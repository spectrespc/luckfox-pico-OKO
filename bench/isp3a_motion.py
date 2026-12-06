#!/usr/bin/env python3
"""MCU motion detection in the AP alwayson sleep (R3 functional test).

The AP is parked in WFI; the read-only MCU computes the BAY3D LODIF/HIDIF
delta and sends AP_RESUME on real motion.  This script prints a WAVE prompt,
puts the AP to sleep and waits for the MCU wake; the DDR ring shows the
motion poll, the resume entry and the stats.  There is no timed/forced wake
and no RTC here.

Examples:
    bench/run.sh isp3a_motion.py --events 1 --timeout 60
    bench/run.sh isp3a_motion.py --events 20 --timeout 30
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import isp3a_check as core
import isp3a_mcu_cycle as mcu
import power

ROOT = Path(__file__).resolve().parents[1]


def motion_cycle(t, n, timeout):
    # MD mode: ae_wakeup_mode=0, run_count=0, max_run_count=-1.
    # quiet_timeout_s=0: the R3 motion test must wake only on the BAY3D MD,
    # not on the divinus quiet heartbeat (which otherwise fires at ~10 s).
    core.run_once(t, "devmem 0x1001c0c 32 0; devmem 0x1001c10 32 0; "
                     "devmem 0x1001c14 32 0xffffffff; "
                     "devmem 0x1001c24 32 0", timeout=10.0)
    pre = core.probe_once(t)
    down_at = None
    last_err = None
    # Motion during "echo mem" aborts the suspend entry: the MCU sees the wave
    # and sends AP_RESUME before the SoC powers down, so the API never drops
    # and wait_down misses the (zero-length) sleep.  Let the scene settle and
    # re-arm; 1 s was not enough and burned three attempts in a row.
    for attempt in range(1, 7):
        cmd = ("devmem 0x1001c0c 32 0; devmem 0x1001c10 32 0; "
               "devmem 0x1001c14 32 0xffffffff; devmem 0x1001c24 32 0; "
               "sync; echo mem > /sys/power/state")
        try:
            core.run_once(t, cmd, timeout=6.0)
        except Exception as err:  # noqa: BLE001
            last_err = str(err)
        down_at = core.wait_down(20.0)
        if down_at is not None:
            break
        time.sleep(5.0)
    if down_at is None:
        info = ""
        try:
            info = core.run_once(t, "dmesg | tail -25", timeout=10.0)
        except Exception:  # noqa: BLE001
            pass
        return {"n": n, "pass": False,
                "error": "AP did not suspend (3 attempts, %s)" % last_err,
                "dmesg_tail": info[-600:]}
    # The wave must happen only after the AP is in WFI; an early wave wakes
    # the MCU before the "down" sample and the cycle looks like no suspend.
    print("WAVE NOW: event %d, AP in WFI; wave for ~10 s" % n)
    sys.stdout.flush()
    up_at = core.wait_up(timeout)
    if up_at is None:
        try:
            power.run("cycle", bridge="192.168.52.17", off_seconds=3.0)
        except Exception:  # noqa: BLE001
            pass
        return {"n": n, "pass": False, "error": "no MCU wake"}

    if not core.wait_probe(t, 40.0):
        return {"n": n, "pass": False, "error": "shell did not return"}
    post = core.probe_once(t)
    ring = core.read_mcu_ring(t, last=48)
    entries = ring.get("entries") or []
    resume = next((e for e in reversed(entries) if e.get("state") == 4), None)
    motion_entries = [e for e in entries
                      if e.get("state") in (3, 4) and (e.get("motion") or 0)]
    new_err = {
        key: max(0, (post.get(key) or 0) - (pre.get(key) or 0))
        if pre.get(key) is not None and post.get(key) is not None else None
        for key in ("mipi", "fsfe", "sfc", "ubi")
    }
    checks = {
        "wake": True,
        "resume_motion": bool(resume and (resume.get("motion") or 0)),
        "aov_motion": post.get("aov_state") in ("alwayson_motion", "motion"),
        "ring_magic": bool(ring.get("magic_ok")),
        "stats_changed": (pre.get("lodif") != post.get("lodif")
                          or pre.get("hidif") != post.get("hidif")),
        "no_mipi": new_err["mipi"] == 0,
        "no_fsfe": new_err["fsfe"] == 0,
        "no_sfc": new_err["sfc"] == 0,
        "no_ubi": new_err["ubi"] == 0,
    }
    return {
        "n": n,
        "pass": all(checks.values()),
        "checks": checks,
        "wake_wall_s": round(up_at - down_at, 2),
        "aov_state": post.get("aov_state"),
        "resume": resume,
        "motion_entries": motion_entries[-3:],
        "pre_lodif": pre.get("lodif"),
        "post_lodif": post.get("lodif"),
        "pre_hidif": pre.get("hidif"),
        "post_hidif": post.get("hidif"),
        "new_errors": new_err,
        "ring": ring,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
    parser.add_argument("--events", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    args = parser.parse_args()

    core.HOST = args.host
    out_dir = Path(args.out) / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    events = []
    try:
        mcu.prepare(args.transport)
        for n in range(1, args.events + 1):
            result = motion_cycle(args.transport, n, args.timeout)
            events.append(result)
            print("event %d: %s checks=%s wall=%ss aov=%s err=%s"
                  % (n, "PASS" if result.get("pass") else "FAIL",
                     result.get("checks"), result.get("wake_wall_s"),
                     result.get("aov_state"), result.get("error")))
            if result.get("dmesg_tail"):
                print("  dmesg: %s" % result["dmesg_tail"].replace("\n", " | ")[-400:])
    finally:
        mcu.cleanup(args.transport)

    data = {
        "host": args.host,
        "events": events,
        "pass": bool(events) and all(e.get("pass") for e in events),
        "time": datetime.now().isoformat(timespec="seconds"),
    }
    (out_dir / "run.json").write_text(json.dumps(data, indent=2, sort_keys=True))
    print("artifacts: %s" % out_dir)
    print("verdict: %s" % ("PASS" if data["pass"] else "FAIL"))
    return 0 if data["pass"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:  # noqa: BLE001
        print("ERROR: %s" % err)
        sys.exit(2)
