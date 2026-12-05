#!/usr/bin/env python3
"""Dump the ISP3A MCU DDR log ring (variant C) from a running DUT.

The MCU writes the ring at 0x01660000 while the AP is in the alwayson WFI;
the AP reads it with /dev/mem after resume.  Use this after a wake (or while
the AP is awake) to inspect the last MCU samples without relying on UART2,
which the AP Linux driver owns.

Examples:
    bench/run.sh mcu_log.py --host 192.168.52.33
    bench/run.sh mcu_log.py --host 192.168.52.33 --last 64 --transport ssh
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import isp3a_check as core

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--transport", choices=("telnet", "ssh"), default="ssh")
    parser.add_argument("--last", type=int, default=32,
                        help="number of trailing ring entries to dump")
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    args = parser.parse_args()

    core.HOST = args.host
    ring = core.read_mcu_ring(args.transport, last=args.last)
    if ring.get("error"):
        print("ERROR: %s" % ring["error"], file=sys.stderr)
        return 2

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / ("mcu_ring-%s.json" % stamp)
    path.write_text(json.dumps(ring, indent=2, sort_keys=True))

    header = ring.get("header") or {}
    print("magic_ok=%s head=%s tail=%s entries=%s"
          % (ring.get("magic_ok"), header.get("head"),
             header.get("tail"), header.get("entries")))
    for entry in ring.get("entries", []):
        print("%6s %-8s t=%-10s ris=%s ae=%s awb=%s lo=%s hi=%s "
              "base=%s/%s md=%s streak=%s rtc=%02x int=%02x gic=%s/%s"
              % (entry["seq"], core.STATES.get(entry["state"], "?"),
                 entry["tick"], entry["ris"], entry["ae_mean"],
                 entry["awb_sum"], entry["lodif"], entry["hidif"],
                 entry["base_lodif"], entry["base_hidif"],
                 entry["motion"], entry["streak"],
                 entry["rtc_status0"], entry["rtc_int0"],
                 entry["gic_pend98"], entry["gic_en98"]))
    print("saved: %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
