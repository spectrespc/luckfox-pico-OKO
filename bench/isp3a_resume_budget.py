#!/usr/bin/env python3
"""Measure the alwayson resume budget (AP_RESUME -> API -> first JPEG).

The manual alwayson cycle uses the bench-only mode 5 (`ae_wakeup_mode=5`):
the MCU keeps the AP in the pseudo-suspend for 10 s and then sends
AP_RESUME, so the down window is deterministic and the resume path can be
separated from the sleep.  keep_media_suspend=1 keeps the CSI/ISP alive.

For each cycle the script records, relative to the suspend command:
  down_s   first unreachable API (suspend entry);
  api_s    /api/status 200 (userspace/network back);
  jpeg_s   /image.jpg returns a real JPEG (media pipeline back);
  resume_* = the same minus the 10 s MCU sleep;
and dumps the kernel suspend markers plus the MCU ENTER->RESUME ticks.
The divinus exec/media path adds to these numbers; this is the lower
bound of the AP resume.
"""
import argparse
import json
import statistics
import threading
import time
from pathlib import Path

import isp3a_check as core
import isp3a_mcu_cycle as mcu

ROOT = Path(__file__).resolve().parents[1]
KEEP = "/sys/devices/platform/rockchip-suspend/keep_media_suspend"
AOV_MODE = "/sys/devices/platform/rockchip-suspend/aov_mode"
AOV_NOMCU = "/sys/devices/platform/rockchip-suspend/aov_alwayson_nomcu"
AOV_PROXY = "/sys/devices/platform/rockchip-suspend/aov_wakeproxy"
META_AE = 0x1001C0C
META_RUN = 0x1001C10
META_MAX = 0x1001C14
META_QUIET = 0x1001C24
SLEEP_S = 10.03  # mode-5 read-only window measured by the R2 gate


def wait_api(timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if core.http("/api/status", timeout=1.0)[0] == 200:
            return time.monotonic()
        time.sleep(0.2)
    return None


def wait_jpeg(timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, body = core.http("/image.jpg", timeout=2.0)
        if status == 200 and body[:2] == b"\xff\xd8":
            return time.monotonic()
        time.sleep(0.25)
    return None


def dmesg_marks(t):
    try:
        out = core.run_once(
            t,
            "dmesg | grep -E 'PM: suspend (entry|exit)|ao-wake|"
            "ao-wfi|alwayson enter' | tail -10",
            timeout=10.0,
        )
    except Exception:  # noqa: BLE001
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def ring_mcu(t):
    try:
        ring = core.read_mcu_ring(t, last=200)
    except Exception:  # noqa: BLE001
        return None
    entries = ring.get("entries") or []
    enter = next((e for e in reversed(entries) if e.get("state") == 2), None)
    resume = next((e for e in reversed(entries) if e.get("state") == 4), None)
    if not enter or not resume:
        return None
    return {
        "enter_tick": enter.get("tick"),
        "resume_tick": resume.get("tick"),
        "mcu_ms": (resume.get("tick") - enter.get("tick")),
        "motion": resume.get("motion"),
    }


def cycle(t, n):
    core.run_once(
        t,
        "echo 1 > %s; echo alwayson > %s; echo 0 > %s; echo 1 > %s; "
        "devmem 0x%x 32 5; devmem 0x%x 32 0; devmem 0x%x 32 0xffffffff; "
        "devmem 0x%x 32 0; sync"
        % (KEEP, AOV_MODE, AOV_NOMCU, AOV_PROXY,
           META_AE, META_RUN, META_MAX, META_QUIET),
        timeout=10.0,
    )
    t0 = time.monotonic()
    err = None

    def mem():
        nonlocal err
        try:
            core.run_once(t, "echo mem > /sys/power/state", timeout=6.0)
        except Exception as exc:  # noqa: BLE001
            err = str(exc)

    thread = threading.Thread(target=mem, daemon=True)
    thread.start()
    down = core.wait_down(20.0)
    api = wait_api(60.0)
    jpeg = wait_jpeg(60.0)
    thread.join(timeout=2.0)
    resume_base = None if down is None else down + SLEEP_S
    return {
        "n": n,
        "down_s": None if down is None else round(down - t0, 3),
        "api_s": None if api is None else round(api - t0, 3),
        "jpeg_s": None if jpeg is None else round(jpeg - t0, 3),
        "api_after_resume_s":
            None if api is None or resume_base is None
            else round(api - resume_base, 3),
        "jpeg_after_resume_s":
            None if jpeg is None or resume_base is None
            else round(jpeg - resume_base, 3),
        "mem_err": err,
        "dmesg": dmesg_marks(t),
        "mcu": ring_mcu(t),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    args = parser.parse_args()
    core.HOST = args.host
    out_dir = Path(args.out) / (time.strftime("%Y%m%d-%H%M%S") + "-resume")
    out_dir.mkdir(parents=True, exist_ok=True)
    records = []
    mcu.prepare(args.transport)
    try:
        for n in range(1, args.cycles + 1):
            record = cycle(args.transport, n)
            records.append(record)
            print(json.dumps(record, ensure_ascii=False))
    finally:
        mcu.cleanup(args.transport)
    (out_dir / "run.json").write_text(
        json.dumps({"records": records}, ensure_ascii=False, indent=1)
    )
    for key in ("down_s", "api_after_resume_s", "jpeg_after_resume_s"):
        values = [r[key] for r in records if r.get(key) is not None]
        if values:
            print("%s: min %.2f median %.2f max %.2f (n=%d)"
                  % (key, min(values), statistics.median(values),
                     max(values), len(values)))
    print("artifact:", out_dir)


if __name__ == "__main__":
    main()