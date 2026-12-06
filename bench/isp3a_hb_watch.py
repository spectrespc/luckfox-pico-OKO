#!/usr/bin/env python3
"""KI-088 reproduction: watch alwayson HB wakes and the MCU ring.

The divinus runs the normal alwayson cycle (keep_media=1, heartbeat=HB,
fast_resume=exec).  Every time the API comes back the script reads the last
MCU ring entries and the keep/proxy sysfs, so a silent HB stop can be tied
to the MCU loop state.  If the AP does not come back within --stuck seconds,
the run is marked stuck (the AP stays in WFI) and the JSON is written.

Run the UART capture in parallel to see whether the MCU `isp3a:` prints
continue after the stop:
  bench/run.sh serial_exec.py --listen 1800 > output/bench/isp3a/hb-uart.log 2>&1
"""
import argparse
import json
import time
from pathlib import Path

import isp3a_check as core
import isp3a_mcu_cycle as mcu

ROOT = Path(__file__).resolve().parents[1]
KEEP = "/sys/devices/platform/rockchip-suspend/keep_media_suspend"
PROXY = "/sys/devices/platform/rockchip-suspend/aov_wakeproxy"
STATE = "/sys/devices/platform/rockchip-suspend/aov_state"
KEY = "ssh"


def api_up():
    return core.http("/api/status", timeout=1.0)[0] == 200


def ring_tail():
    try:
        ring = core.read_mcu_ring(KEY, last=12)
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    entries = ring.get("entries") or []
    return {
        "n": len(entries),
        "last": [
            {
                "seq": e.get("seq"),
                "state": e.get("state"),
                "tick": e.get("tick"),
                "motion": e.get("motion"),
                "ris": e.get("ris"),
            }
            for e in entries[-6:]
        ],
    }


def sysfs():
    try:
        out = mcu.run(
            KEY,
            "printf '%s/%s/%s' \"$(cat %s 2>/dev/null)\" "
            "\"$(cat %s 2>/dev/null)\" \"$(cat %s 2>/dev/null)\""
            % (KEEP, PROXY, STATE),
            timeout=5.0,
        )
        return out.strip()
    except Exception as exc:  # noqa: BLE001
        return "error: %s" % exc


def arm(hb):
    query = (
        "enable=true&idle_timeout_s=30&aov_mcu=true&aov_mode=alwayson"
        "&aov_keep_isp=true&pmu_timer_wake=false&wake_interval_s=10"
        "&wake_check_s=10&heartbeat=true&heartbeat_interval_s=%d"
        "&fast_resume=exec" % hb
    )
    status, _ = core.http("/api/sleep?" + query, timeout=4.0, method="POST")
    if status != 200:
        raise RuntimeError("sleep config rejected: %s" % status)
    core.http("/api/cmd?restart", timeout=10.0, method="POST")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--heartbeat", type=int, default=10)
    parser.add_argument("--minutes", type=float, default=25.0)
    parser.add_argument("--stuck", type=float, default=120.0)
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    args = parser.parse_args()
    core.HOST = args.host
    out_dir = Path(args.out) / (time.strftime("%Y%m%d-%H%M%S") + "-hbwatch")
    out_dir.mkdir(parents=True, exist_ok=True)
    log = out_dir / "run.json"
    records = {"heartbeat_s": args.heartbeat, "wakes": [], "stuck": False}
    arm(args.heartbeat)
    print("armed; waiting for the first suspend", flush=True)
    last_up = time.monotonic()
    down_at = None
    deadline = time.monotonic() + args.minutes * 60.0
    while time.monotonic() < deadline:
        now = time.monotonic()
        if api_up():
            if down_at is not None:
                record = {
                    "t": round(now, 3),
                    "interval_s": round(now - last_up, 3),
                    "down_s": round(down_at - last_up, 3),
                    "ring": ring_tail(),
                    "sysfs": sysfs(),
                }
                records["wakes"].append(record)
                print(json.dumps(record, ensure_ascii=False), flush=True)
                down_at = None
            last_up = now
        else:
            if down_at is None:
                down_at = now
            elif now - down_at > args.stuck:
                records["stuck"] = True
                records["stuck_after_s"] = round(down_at - last_up, 3)
                records["last_ring"] = ring_tail()
                records["last_sysfs"] = sysfs()
                print("STUCK: no wake for %.1f s" % (now - down_at), flush=True)
                break
        log.write_text(json.dumps(records, ensure_ascii=False, indent=1))
        time.sleep(0.5)
    log.write_text(json.dumps(records, ensure_ascii=False, indent=1))
    if not records["stuck"]:
        core.http("/api/sleep?enable=false", timeout=4.0, method="POST")
    print("artifact:", out_dir, "wakes:", len(records["wakes"]),
          "stuck:", records["stuck"])


if __name__ == "__main__":
    main()