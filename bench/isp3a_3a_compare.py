#!/usr/bin/env python3
"""H2: compare the MCU read-only 3A snapshot with the AP ISP 3A registers.

AP phase: the divinus media pipeline is streaming; the script reads the same
ISP registers the MCU reads (RAWAE mean, RAWAWB sum, BAY3D LODIF/HIDIF, RIS)
via devmem at ~10 Hz.

MCU phase: the alwayson path keeps the ISP alive; the MCU read-only loop
polls the same registers and writes them into the DDR ring; the script reads
the last POLL entries after the wake.

Same static scene, so the medians should agree if the MCU sees the same 3A
data as rkaiq's input.  The processed rkaiq AE/AWB (sensor params) is a
second level and is not read here.
"""
import argparse
import json
import statistics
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
ADDR = {
    "ris": 0xFFA005D4,
    "ae_mean": 0xFFA04510,
    "awb_sum": 0xFFA05340,
    "bay_lo": 0xFFA02CB4,
    "bay_hi": 0xFFA02CBC,
}
RING_KEYS = ("ris", "ae_mean", "awb_sum", "lodif", "hidif")


def stats(values):
    values = [v for v in values if isinstance(v, int)]
    if not values:
        return None
    values.sort()
    return {
        "n": len(values),
        "min": values[0],
        "median": values[len(values) // 2],
        "max": values[-1],
        "mean": round(statistics.mean(values), 1),
    }


def read_raw(t):
    cmd = " ".join(
        "printf '%s:'; devmem 0x%x 32;" % (key, addr)
        for key, addr in ADDR.items()
    )
    out = core.run_once(t, cmd, timeout=10.0)
    values = {}
    for line in out.splitlines():
        line = line.strip()
        if ":" not in line:
            continue
        key, _, raw = line.partition(":")
        try:
            values[key] = int(raw, 16) if raw.lower().startswith("0x") else int(raw)
        except ValueError:
            pass
    return values


def ap_phase(t, samples, interval):
    # The AP owns the ISP: keep-media is off for this phase.
    core.run_once(t, "echo 0 > %s" % KEEP, timeout=5.0)
    if core.http("/api/status", timeout=3.0)[0] != 200:
        raise RuntimeError("the AP API is not up")
    rows = []
    for _ in range(samples):
        rows.append(read_raw(t))
        time.sleep(interval)
    return rows


def ring_fast(t, n=32):
    """Block-read the last n 52-byte MCU ring entries via /dev/mem + od."""
    cmd = (
        "A=0x1660000; H=$(devmem $((A+4)) 32); T=$(devmem $((A+8)) 32); "
        "E=$(devmem $((A+12)) 32); S=$(( (H - %d + E) %% E )); "
        "O=$((A+32+S*52)); dd if=/dev/mem bs=1 skip=$O "
        "count=$((%d*52)) 2>/dev/null | od -An -tx4 -v"
    ) % (n, n)
    out = core.run_once(t, cmd, timeout=30.0)
    words = []
    for line in out.splitlines():
        for item in line.split():
            try:
                words.append(int(item, 16))
            except ValueError:
                pass
    entries = []
    for i in range(n):
        w = words[i * 13:(i + 1) * 13]
        if len(w) < 13:
            break
        entries.append({
            "seq": w[0], "tick": w[1], "state": w[2], "ris": w[3],
            "ae_mean": w[4], "awb_sum": w[5], "lodif": w[6],
            "hidif": w[7], "motion": w[10], "streak": w[11],
        })
    return entries


def mcu_phase(t):
    # Run the MCU read-only loop while the AP stays awake: write ENTER to the
    # A2B mailbox directly (no suspend), read the POLL_POST snapshots, EXIT.
    cmd = (
        "devmem 0xff5c0008 32 0x12345610; devmem 0xff5c000c 32 0; "
        "sleep 2; devmem 0xff5c0008 32 0x12345611; devmem 0xff5c000c 32 0"
    )
    try:
        core.run_once(t, cmd, timeout=12.0)
    except Exception:  # noqa: BLE001
        pass
    entries = [e for e in ring_fast(t, 16) if e.get("state") == 9]
    rows = [
        {
            "ris": e.get("ris"),
            "ae_mean": e.get("ae_mean"),
            "awb_sum": e.get("awb_sum"),
            "bay_lo": e.get("lodif"),
            "bay_hi": e.get("hidif"),
            "motion": e.get("motion"),
        }
        for e in entries
    ]
    return {"ring": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--interval", type=float, default=0.1)
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    args = parser.parse_args()
    core.HOST = args.host
    out_dir = Path(args.out) / (time.strftime("%Y%m%d-%H%M%S") + "-3a")
    out_dir.mkdir(parents=True, exist_ok=True)
    ap_rows = ap_phase(args.transport, args.samples, args.interval)
    mcu_data = mcu_phase(args.transport)
    mcu.cleanup(args.transport)
    report = {"ap": {}, "mcu": {}, "ratio": {}, "ap_samples": ap_rows}
    for key in ADDR:
        ap = stats(r.get(key) for r in ap_rows)
        mc = stats(r.get(key) for r in mcu_data["ring"])
        report["ap"][key] = ap
        report["mcu"][key] = mc
        if ap and mc and mc.get("median"):
            report["ratio"][key] = round(ap["median"] / mc["median"], 3)
    report["mcu_series"] = {"down_s": mcu_data.get("down_s"), "series": mcu_data["ring"]}
    (out_dir / "run.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1)
    )
    for key in ADDR:
        print(key, "AP", report["ap"][key], "MCU", report["mcu"].get(key),
              "ratio", report["ratio"].get(key))
    print("artifact:", out_dir)


if __name__ == "__main__":
    main()