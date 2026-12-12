#!/usr/bin/env python3
"""Measure wake -> first microSD write for the divinus recording path.

The tool configures `[sleep]` with the PMU timer wake and `fast_resume=exec`,
enables continuous recording, restarts divinus and leaves a small watcher on
the DUT.  The watcher records two `/proc/uptime` stamps:

  resume  first loop iteration after a >1 s gap (kernel returned from mem);
  first   first non-empty recording segment created after the resume.

`first - resume` is the AP-side wake -> SD latency.  The wake source is the
PMU timer, so the MCU motion decision is deliberately excluded; this is the
force-wake baseline from the plan.  A new recording file is distinguished
from the segment that was finalized before suspend by the file list captured
just before the gap.

Examples:
    bench/run.sh isp3a_sd_wake.py --host 192.168.52.33
    bench/run.sh isp3a_sd_wake.py --idle 6 --wake 2 --timeout 60

Artifacts: output/bench/isp3a/<stamp>-sdwake/{run.json,watcher.txt}.
Exit codes: 0 measured, 1 no resume/first write, 2 setup/transport error.
"""
import argparse
import base64
import json
import time
from pathlib import Path

import isp3a_check as core

ROOT = Path(__file__).resolve().parents[1]
PROBE = "/tmp/oko-sd-wake-probe"
STOP = "/tmp/oko-sd-wake-stop"
BEFORE = "/tmp/oko-sd-wake-before"
WATCHER = "/tmp/oko-sd-wake-watch.sh"
RECORD_DIR = "/mnt/sdcard/recordings"

WATCHER_SRC = r"""#!/bin/sh
OUT=%s
STOP=%s
BEFORE=%s
DIR=%s
LIMIT=${1:-90}
rm -f "$OUT" "$STOP" "$BEFORE" "$BEFORE.tmp"
prev=$(cut -d' ' -f1 /proc/uptime)
echo "start $prev" > "$OUT"
resume=""
first=""
now_sec=${prev%%.*}
end=$((now_sec + LIMIT))
while [ "$(cut -d' ' -f1 /proc/uptime | cut -d. -f1)" -lt "$end" ]; do
    [ -f "$STOP" ] && break
    now=$(cut -d' ' -f1 /proc/uptime)
    if [ -z "$resume" ]; then
        if awk -v a="$now" -v b="$prev" 'BEGIN{exit !((a-b)>0.3)}'; then
            echo "resume $now" >> "$OUT"
            resume=1
        else
            : > "$BEFORE.tmp"
            for f in "$DIR"/recording_*.mp4; do
                [ -e "$f" ] && echo "$f" >> "$BEFORE.tmp"
            done
            mv "$BEFORE.tmp" "$BEFORE"
        fi
    fi
    if [ -n "$resume" ] && [ -z "$first" ]; then
        for f in "$DIR"/recording_*.mp4; do
            [ -e "$f" ] || continue
            if [ -f "$BEFORE" ] && grep -qxF "$f" "$BEFORE"; then
                continue
            fi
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
    sleep 0.05
done
[ -n "$first" ] || echo "timeout $(cut -d' ' -f1 /proc/uptime)" >> "$OUT"
""" % (PROBE, STOP, BEFORE, RECORD_DIR)


def read_probe(t):
    try:
        return core.run_once(t, "cat %s 2>/dev/null || true" % PROBE, timeout=8.0)
    except Exception:  # noqa: BLE001
        return ""


def install_watcher(t):
    payload = base64.b64encode(WATCHER_SRC.encode()).decode()
    core.run_once(
        t,
        "echo %s | base64 -d > %s; chmod +x %s; rm -f %s"
        % (payload, WATCHER, WATCHER, PROBE),
        timeout=10.0,
    )


def stop_divinus(t):
    core.run_once(
        t,
        "killall divinus 2>/dev/null || true; sleep 1",
        timeout=12.0,
    )


def start_divinus(t):
    core.run_once(
        t,
        "cd /userdata; "
        "HOME=/oem PATH=$PATH:/oem:/oem/bin:/oem/usr/bin:/oem/sbin:/oem/usr/sbin "
        "LD_LIBRARY_PATH=/oem/usr/lib:/oem/lib "
        "setsid /oem/usr/bin/divinus >/tmp/divinus.log 2>&1 </dev/null &",
        timeout=12.0,
    )


def set_record_yaml(t, enabled):
    value = "true" if enabled else "false"
    core.run_once(
        t,
        "sed -i '/^record:/,/^[a-z]/ {"
        "s/^  enable: .*/  enable: %s/; "
        "s/^  continuous: .*/  continuous: %s/}' /userdata/divinus.yaml; "
        "grep -A3 '^record:' /userdata/divinus.yaml"
        % (value, value),
        timeout=10.0,
    )


def set_sleep_yaml(t, enabled, idle, wake, aov, keep_isp):
    bool_on = "true" if enabled else "false"
    aov_on = "true" if aov != "off" else "false"
    keep = "true" if keep_isp else "false"
    return core.run_once(
        t,
        "sed -i '/^sleep:/,/^[a-z]/ {"
        "s/^  enable: .*/  enable: %s/; "
        "s/^  pmu_timer_wake: .*/  pmu_timer_wake: %s/; "
        "s/^  aov_mcu: .*/  aov_mcu: %s/; "
        "s/^  aov_keep_isp: .*/  aov_keep_isp: %s/; "
        "s/^  idle_timeout_s: .*/  idle_timeout_s: %d/; "
        "s/^  wake_interval_s: .*/  wake_interval_s: %d/; "
        "s/^  wake_check_s: .*/  wake_check_s: 10/; "
        "s/^  heartbeat: .*/  heartbeat: false/; "
        "s/^  sd_off: .*/  sd_off: false/; "
        "s/^  fast_resume: .*/  fast_resume: exec/}' /userdata/divinus.yaml; "
        "sed -i '/^  aov_mode:/d' /userdata/divinus.yaml; "
        "sed -i '/^  aov_mcu:/a\\  aov_mode: %s' /userdata/divinus.yaml; "
        "sed -n '/^sleep:/,/^[a-z]/p' /userdata/divinus.yaml"
        % (bool_on, bool_on, aov_on, keep, idle, wake, aov),
        timeout=10.0,
    )


def cleanup(t):
    """Stop the watcher and return the DUT to awake/no-record."""
    try:
        core.run_once(t, "touch %s" % STOP, timeout=10.0)
    except Exception:  # noqa: BLE001
        pass
    deadline = time.monotonic() + 30.0
    while time.monotonic() < deadline:
        if core.http("/api/status", timeout=1.0)[0] == 200:
            break
        time.sleep(0.5)
    try:
        stop_divinus(t)
        set_record_yaml(t, False)
        set_sleep_yaml(t, False, 86400, 2, "off", False)
        start_divinus(t)
    except Exception:  # noqa: BLE001
        pass


def parse_probe(text):
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] in ("start", "resume", "timeout") and len(parts) >= 2:
            try:
                out[parts[0]] = float(parts[1])
            except ValueError:
                pass
        elif parts[0] == "first" and len(parts) >= 4:
            try:
                out["first"] = float(parts[1])
                out["first_size"] = int(parts[2])
                out["first_file"] = parts[3]
            except ValueError:
                pass
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
    parser.add_argument("--idle", type=int, default=12,
                        help="idle_timeout_s before the suspend (min 10)")
    parser.add_argument("--wake", type=int, default=2,
                        help="PMU wake_interval_s")
    parser.add_argument("--aov", choices=("off", "proxy", "alwayson"),
                        default="off",
                        help="AOV mode kept across the forced wake")
    parser.add_argument("--keep-isp", action="store_true",
                        help="keep the CSI/ISP pipeline up in AOV mode")
    parser.add_argument("--timeout", type=int, default=90,
                        help="watcher lifetime on the DUT")
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    args = parser.parse_args()
    core.HOST = args.host
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out) / (stamp + "-sdwake")
    out_dir.mkdir(parents=True, exist_ok=True)

    t = args.transport
    result = {"host": args.host, "idle_s": args.idle, "wake_s": args.wake,
              "aov": args.aov, "keep_isp": args.keep_isp}
    try:
        status, st = core.api_json("/api/status", timeout=3.0)
        if status != 200 or not (st.get("sd") or
                                 st.get("features", {}).get("sd")):
            raise RuntimeError("DUT API/SD is not ready: %s" % st)
        core.run_once(
            t,
            "mkdir -p %s; rm -f %s/recording_*.mp4; sync" % (RECORD_DIR, RECORD_DIR),
            timeout=10.0,
        )
        # Stop first: the old process can rewrite the YAML with its stale
        # in-memory [sleep] state while the new config is being saved.
        stop_divinus(t)
        install_watcher(t)
        set_record_yaml(t, True)
        core.run_once(
            t,
            "setsid %s %d >/tmp/oko-sd-wake-watch.log 2>&1 </dev/null &"
            % (WATCHER, args.timeout),
            timeout=10.0,
        )
        result["sleep_config"] = set_sleep_yaml(
            t, True, args.idle, args.wake, args.aov, args.keep_isp)
        start_divinus(t)

        deadline = time.monotonic() + args.timeout + 20
        text = ""
        while time.monotonic() < deadline:
            text = read_probe(t)
            if "first " in text or "timeout " in text:
                break
            time.sleep(1.0)
        (out_dir / "watcher.txt").write_text(text)
        parsed = parse_probe(text)
        result.update(parsed)
        if "resume" in parsed and "first" in parsed:
            result["wake_to_sd_s"] = round(parsed["first"] - parsed["resume"], 3)
        result["probe_text"] = text
        try:
            result["divinus_log"] = core.run_once(
                t, "grep -E 'sleep|record|Restarting' /tmp/divinus.log | tail -30",
                timeout=8.0,
            )
        except Exception:  # noqa: BLE001
            result["divinus_log"] = ""
        (out_dir / "run.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=1)
        )
        print(json.dumps(result, ensure_ascii=False, indent=1))
        print("artifact:", out_dir)
        return 0 if result.get("wake_to_sd_s") is not None else 1
    finally:
        cleanup(t)


if __name__ == "__main__":
    raise SystemExit(main())