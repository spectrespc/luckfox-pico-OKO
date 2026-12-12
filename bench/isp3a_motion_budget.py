#!/usr/bin/env python3
"""Real-motion wake/power/service budget for the product sleep path.

One cycle:
  continuous record armed -> divinus idle -> mem (AOV proxy, keep ISP) ->
  real scene motion -> MCU AP_RESUME -> exec -> API/RTSP/media -> first SD
  fragment.

The INA3221 bridge channel 3 (5 V DUT input) is logged at `--hz`, and the
phase markers split sleep floor from wake/record load.  The MCU DDR ring gives
the detection tick (state 3, motion=1) and the AP_RESUME tick (state 4), so the
reported detection->resume time does not depend on the host poll latency.

Reported, relative to both the MCU motion tick and the first reachable API:
  detection->resume, resume->API, resume->JPEG, resume->RTSP, resume->first SD
  (and the same from detection), plus power/current stats per phase.

The user must stay still until the camera is asleep, then wave.  The script
uses a 25 s idle window and a 120 s PMU fallback; start waving about 35 s
after launch and keep moving for ~20 s.

Example:
    bench/run.sh isp3a_motion_budget.py --idle 25 --wake 120 --hz 10
"""
import argparse
import base64
import csv
import json
import statistics
import sys
import time
from pathlib import Path

import ina_log
import isp3a_check as core
import isp3a_sd_wake as sdw

ROOT = Path(__file__).resolve().parents[1]
PROBE = "/tmp/oko-motion-budget"
STOP = "/tmp/oko-motion-budget-stop"
BEFORE = "/tmp/oko-motion-budget-before"
WATCH = "/tmp/oko-motion-budget.sh"
RECORD_DIR = "/mnt/sdcard/recordings"
WATCH_SRC = r"""#!/bin/sh
OUT=%s
STOP=%s
BEFORE=%s
DIR=%s
rm -f "$OUT" "$STOP" "$BEFORE"
prev=$(cut -d' ' -f1 /proc/uptime)
echo "start $prev" > "$OUT"
resume=""
first=""
while [ ! -f "$STOP" ]; do
    now=$(cut -d' ' -f1 /proc/uptime)
    if [ -z "$resume" ]; then
        if awk -v a="$now" -v b="$prev" 'BEGIN{exit !((a-b)>0.3)}'; then
            echo "resume $now" >> "$OUT"
            : > "$BEFORE"
            for f in "$DIR"/recording_*.mp4; do
                [ -e "$f" ] && echo "$f" >> "$BEFORE"
            done
            resume=1
        fi
    fi
    if [ -n "$resume" ] && [ -z "$first" ]; then
        for f in "$DIR"/recording_*.mp4; do
            [ -e "$f" ] || continue
            grep -qxF "$f" "$BEFORE" && continue
            sz=$(wc -c < "$f" 2>/dev/null || echo 0)
            if [ "${sz:-0}" -gt 0 ]; then
                echo "first $now $sz $f" >> "$OUT"
                first=1
                break
            fi
        done
    fi
    [ -n "$first" ] && break
    prev=$now
    sleep 0.02
done
""" % (PROBE, STOP, BEFORE, RECORD_DIR)


def log(msg):
    print(msg)
    sys.stdout.flush()


def read_probe(t):
    try:
        return core.run_once(t, "cat %s 2>/dev/null || true" % PROBE,
                             timeout=8.0)
    except Exception:  # noqa: BLE001
        return ""


def install_watcher(t):
    payload = base64.b64encode(WATCH_SRC.encode()).decode()
    core.run_once(
        t,
        "echo %s | base64 -d > %s; chmod +x %s; rm -f %s %s"
        % (payload, WATCH, WATCH, PROBE, STOP),
        timeout=10.0,
    )
    core.run_once(
        t,
        "setsid %s >/tmp/oko-motion-budget.log 2>&1 </dev/null &" % WATCH,
        timeout=10.0,
    )


def read_uptime(t):
    out = core.run_once(t, "cut -d' ' -f1 /proc/uptime", timeout=8.0)
    return float(out.strip().split()[0])


def wait_api(timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if core.http("/api/status", timeout=1.0)[0] == 200:
            return time.monotonic()
        time.sleep(0.1)
    return None


def wait_jpeg(timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, body = core.http("/image.jpg", timeout=2.0)
        if status == 200 and body[:2] == b"\xff\xd8":
            return time.monotonic()
        time.sleep(0.2)
    return None


def wait_rtsp(timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if core.port_open(554, 0.25):
            return time.monotonic()
        time.sleep(0.1)
    return None


def wait_first(t, timeout=20.0):
    deadline = time.monotonic() + timeout
    text = ""
    while time.monotonic() < deadline:
        text = read_probe(t)
        if "first " in text:
            for line in text.splitlines():
                parts = line.split()
                if parts and parts[0] == "first" and len(parts) >= 4:
                    return float(parts[1]), int(parts[2]), parts[3], text
        time.sleep(0.05)
    return None, None, None, text


def ring_snapshot(t, last=128):
    ring = core.read_mcu_ring(t, last=last)
    entries = ring.get("entries") or []
    return ring, entries


def mcu_clock(t):
    """Map the MCU millisecond tick to the DUT /proc/uptime clock."""
    ring, entries = ring_snapshot(t, 8)
    ticks = [e.get("tick") for e in entries
             if e.get("tick") is not None]
    if not ticks:
        return None, None
    tick = max(ticks)
    return read_uptime(t) - tick / 1000.0, tick


def parse_probe(text):
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0] == "resume" and len(parts) >= 2:
            try:
                out["resume"] = float(parts[1])
            except ValueError:
                pass
        if parts and parts[0] == "start" and len(parts) >= 2:
            try:
                out["start"] = float(parts[1])
            except ValueError:
                pass
        if parts and parts[0] == "first" and len(parts) >= 4:
            try:
                out["first"] = float(parts[1])
                out["first_size"] = int(parts[2])
                out["first_file"] = parts[3]
            except ValueError:
                pass
    return out


def power_stats(csv_path, phases):
    rows = []
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            if row.get("ch") != "3" or not row.get("cur_ma") or \
                    not row.get("power_mw"):
                continue
            try:
                rows.append({
                    "ms": int(row["ts_host_epoch_ms"]),
                    "phase": row["phase"],
                    "cur": float(row["cur_ma"]),
                    "pwr": float(row["power_mw"]),
                })
            except (ValueError, KeyError):
                continue
    result = {}
    for phase in phases:
        points = [r for r in rows if r["phase"] == phase]
        if not points:
            continue
        cur = [r["cur"] for r in points]
        pwr = [r["pwr"] for r in points]
        energy = 0.0
        for a, b in zip(points, points[1:]):
            energy += (a["pwr"] + b["pwr"]) / 2.0 * \
                max(0, b["ms"] - a["ms"]) / 3600000.0
        result[phase] = {
            "n": len(points),
            "cur_ma": {"p50": round(statistics.median(cur), 2),
                       "mean": round(statistics.mean(cur), 2),
                       "min": round(min(cur), 2),
                       "max": round(max(cur), 2)},
            "power_mw": {"p50": round(statistics.median(pwr), 2),
                         "mean": round(statistics.mean(pwr), 2),
                         "min": round(min(pwr), 2),
                         "max": round(max(pwr), 2)},
            "energy_mwh": round(energy, 2),
        }
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default=core.HOST)
    ap.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
    ap.add_argument("--idle", type=int, default=25)
    ap.add_argument("--wake", type=int, default=120)
    ap.add_argument("--aov", choices=("proxy", "alwayson"),
                    default="alwayson",
                    help="AOV mode used for the real-motion cycle")
    ap.add_argument("--usb-on-motion", action="store_true", default=True,
                    help="unbind the USB host before mem (required for xHCI)")
    ap.add_argument("--hz", type=float, default=10.0)
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    args = ap.parse_args()
    core.HOST = args.host
    out_dir = Path(args.out) / (time.strftime("%Y%m%d-%H%M%S") + "-motion")
    out_dir.mkdir(parents=True, exist_ok=True)
    t = args.transport
    ina = None
    result = {"host": args.host, "idle_s": args.idle, "wake_s": args.wake,
              "aov": args.aov, "usb_on_motion": args.usb_on_motion}
    try:
        status, st = core.api_json("/api/status", timeout=3.0)
        if status != 200 or not (st.get("sd") or
                                 st.get("features", {}).get("sd")):
            raise RuntimeError("DUT API/SD is not ready: %s" % st)
        core.run_once(
            t,
            "mkdir -p %s; rm -f %s/recording_*.mp4; sync" %
            (RECORD_DIR, RECORD_DIR), timeout=10.0)
        sdw.stop_divinus(t)
        sdw.set_record_yaml(t, True)
        sdw.set_sleep_yaml(t, True, args.idle, args.wake, args.aov, True)
        core.run_once(
            t,
            "sed -i '/^sleep:/,/^[a-z]/ s/^  usb_on_motion: .*/  usb_on_motion: %s/' "
            "/userdata/divinus.yaml" % ("true" if args.usb_on_motion else "false"),
            timeout=8.0)
        sdw.start_divinus(t)
        if wait_api(30.0) is None:
            raise RuntimeError("divinus API did not start")
        # Let services_start create the pre-sleep segment before snapshotting.
        time.sleep(2.0)
        install_watcher(t)
        _, pre_entries = ring_snapshot(t, 8)
        pre_ticks = [e.get("tick") for e in pre_entries
                     if e.get("tick") is not None]
        pre_tick = max(pre_ticks) if pre_ticks else 0
        result["pre_mcu_tick"] = pre_tick
        h0a = time.monotonic()
        u0 = read_uptime(t)
        h0b = time.monotonic()
        offset = (h0a + h0b) / 2.0 - u0
        result["uptime_offset_s"] = round(offset, 3)
        ina = ina_log.start_logging(
            hz=args.hz, channels=(3,),
            out=out_dir / "ina.csv",
            summary_json=out_dir / "ina.summary.json",
            label="awake", cookie_file=out_dir / "bridge.cookie")
        ina.set_phase("awake")
        log("STAY STILL: idle %d s -> mem; wave after ~%d s" %
            (args.idle, args.idle + 10))
        down = core.wait_down(args.idle + 45.0)
        if down is None:
            raise RuntimeError("AP did not enter suspend (movement during idle?)")
        ina.set_phase("sleep")
        result["down_mono"] = round(down, 3)
        log("AP down; WAVE NOW for ~20 s")
        up = core.wait_up(args.timeout)
        if up is None:
            raise RuntimeError("no MCU wake after real motion")
        up_uptime = read_uptime(t)
        ina.set_phase("wake")
        result["up_mono"] = round(up, 3)
        result["down_to_up_s"] = round(up - down, 3)

        api = wait_api(20.0)
        api_uptime = read_uptime(t)
        jpeg = wait_jpeg(20.0)
        jpeg_uptime = read_uptime(t)
        rtsp = wait_rtsp(20.0)
        rtsp_uptime = read_uptime(t)
        first_uptime, first_size, first_file, probe_text = wait_first(t, 20.0)
        result.update({
            "api_s": None if api is None else round(api - up, 3),
            "jpeg_s": None if jpeg is None else round(jpeg - up, 3),
            "rtsp_s": None if rtsp is None else round(rtsp - up, 3),
            "first_sd_s": None if first_uptime is None or
            parse_probe(read_probe(t)).get("resume") is None else
            round(first_uptime - parse_probe(read_probe(t))["resume"], 3),
            "first_after_up_s": None if first_uptime is None else
            round(first_uptime - up_uptime, 3),
            "first_size": first_size,
            "first_file": first_file,
            "probe": probe_text,
            "uptime": {
                "up": round(up_uptime, 3),
                "api": round(api_uptime, 3),
                "jpeg": round(jpeg_uptime, 3),
                "rtsp": round(rtsp_uptime, 3),
                "sd": None if first_uptime is None else round(first_uptime, 3),
            },
        })

        # MCU detection/resume ticks and the host mapping.
        ring, entries = ring_snapshot(t, 256)
        entries = [e for e in entries
                   if (e.get("tick") or 0) > pre_tick]
        pre_ring = [e for e in entries if e.get("state") in (3, 4)]
        motion = next((e for e in reversed(pre_ring)
                       if e.get("state") == 3 and e.get("motion")), None)
        resume = next((e for e in reversed(pre_ring)
                       if e.get("state") == 4), None)
        mcu_offset, tick_now = mcu_clock(t)
        result["mcu"] = {
            "motion_tick": motion.get("tick") if motion else None,
            "resume_tick": resume.get("tick") if resume else None,
            "detect_to_resume_s": None,
            "detect_to_api_s": None,
            "detect_to_sd_s": None,
            "resume_to_api_s": None,
            "resume_to_sd_s": None,
            "clock_offset_s": None if mcu_offset is None else round(mcu_offset, 3),
        }
        if motion and resume:
            result["mcu"]["detect_to_resume_s"] = round(
                (resume["tick"] - motion["tick"]) / 1000.0, 3)
        if motion and resume and mcu_offset is not None:
            motion_ut = motion["tick"] / 1000.0 + mcu_offset
            resume_ut = resume["tick"] / 1000.0 + mcu_offset
            result["motion_uptime"] = round(motion_ut, 3)
            result["resume_uptime"] = round(resume_ut, 3)
            if api_uptime is not None:
                result["mcu"]["detect_to_api_s"] = round(api_uptime - motion_ut, 3)
                result["mcu"]["resume_to_api_s"] = round(api_uptime - resume_ut, 3)
            if first_uptime is not None:
                result["mcu"]["detect_to_sd_s"] = round(first_uptime - motion_ut, 3)
                result["mcu"]["resume_to_sd_s"] = round(first_uptime - resume_ut, 3)
        result["ring"] = ring
        if first_uptime is not None:
            ina.set_phase("recording")
        time.sleep(8.0)
        ina.set_phase("post")
        time.sleep(2.0)
        summary = ina.stop()
        ina = None
        result["ina_summary"] = summary
        result["power"] = power_stats(out_dir / "ina.csv",
                                      ("awake", "sleep", "wake",
                                       "recording", "post"))
        result["pass"] = (api is not None and jpeg is not None and
                          rtsp is not None and first_uptime is not None)
        (out_dir / "run.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=1))
        log(json.dumps(result, ensure_ascii=False, indent=1))
        log("artifact: %s" % out_dir)
        return 0 if result["pass"] else 1
    finally:
        if ina is not None:
            try:
                ina.stop()
            except Exception:  # noqa: BLE001
                pass
        try:
            core.run_once(t, "touch %s" % STOP, timeout=5.0)
        except Exception:  # noqa: BLE001
            pass
        try:
            core.run_once(
                t,
                "cp /tmp/divinus.log %s/divinus.log 2>/dev/null || true; "
                "cp /tmp/oko-motion-budget %s/probe.txt 2>/dev/null || true"
                % (out_dir, out_dir), timeout=8.0)
        except Exception:  # noqa: BLE001
            pass
        try:
            sdw.cleanup(t)
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    raise SystemExit(main())