#!/usr/bin/env python3
"""Phase-marked INA3221 power measurement over ISP3A timed sleep cycles.

Runs the same 10 s MCU read-only cycles as isp3a_mcu_cycle.py, but marks the
INA phases pre/sleep/post so the summary gives the actual keep-media sleep
plateau (CH3 is the DUT 5 V input).  This is the R4 preliminary harness; the
60-minute soak is still a separate run.

Examples:
    bench/run.sh isp3a_power.py --cycles 3
    bench/run.sh isp3a_power.py --cycles 5 --hz 4 --channel 3
"""
import argparse
import csv
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

import ina_log
import isp3a_check as core
import isp3a_mcu_cycle as mcu

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--hz", type=float, default=4.0)
    parser.add_argument("--channel", type=int, default=3)
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "power"))
    args = parser.parse_args()

    core.HOST = args.host
    out_dir = Path(args.out) / ("isp3a-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    out_dir.mkdir(parents=True, exist_ok=True)

    mcu.prepare(args.transport)
    handle = ina_log.start_logging(
        hz=args.hz, channels=(args.channel,),
        out=str(out_dir / "raw.csv"),
        summary_json=str(out_dir / "ina_summary.json"),
        label="awake",
    )
    cycles = []
    summary = None
    try:
        for n in range(1, args.cycles + 1):
            result = mcu.cycle(args.transport, n, None, phase=handle.set_phase)
            cycles.append(result)
            print("cycle %d: %s sleep=%ss ring=%s"
                  % (n, "PASS" if result.get("pass") else "FAIL",
                     result.get("sleep_s"), result.get("ring_head")))
    finally:
        summary = handle.stop()
        mcu.cleanup(args.transport)

    phase_stats = {}
    try:
        groups = {}
        with open(summary.get("csv"), newline="") as handle_csv:
            for row in csv.DictReader(handle_csv):
                if row.get("ch") != str(args.channel):
                    continue
                try:
                    cur = float(row["cur_ma"])
                except (TypeError, ValueError):
                    continue
                groups.setdefault(row["phase"], []).append(cur)
        for name, values in groups.items():
            phase_stats[name] = {
                "n": len(values),
                "min": round(min(values), 2),
                "mean": round(statistics.mean(values), 2),
                "p50": round(statistics.median(values), 2),
                "max": round(max(values), 2),
            }
    except Exception as err:  # noqa: BLE001
        phase_stats = {"error": str(err)}
    sleep_stats = phase_stats.get("sleep") or {}
    data = {
        "host": args.host,
        "cycles": cycles,
        "ina": summary,
        "ina_phase_stats": phase_stats,
        "pass": bool(cycles) and all(c.get("pass") for c in cycles),
        "time": datetime.now().isoformat(timespec="seconds"),
    }
    (out_dir / "run.json").write_text(json.dumps(data, indent=2, sort_keys=True))
    print("INA phases: %s" % json.dumps(phase_stats, sort_keys=True))
    print("sleep CH%s: %s" % (args.channel, json.dumps(sleep_stats, sort_keys=True)))
    print("artifacts: %s" % out_dir)
    return 0 if data["pass"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:  # noqa: BLE001
        print("ERROR: %s" % err)
        sys.exit(2)
