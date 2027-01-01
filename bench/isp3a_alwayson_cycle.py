#!/usr/bin/env python3
"""Divinus-driven alwayson sleep cycle(s) without a motion gesture.

Configures [sleep] for alwayson with the RTC/heartbeat fallback, recording
enabled, restarts divinus and runs N quiet cycles.  Every cycle records:

  * suspend/up time and the wake reason from the divinus log;
  * the MCU DDR ring entries added during the cycle (state counts, must not
    contain state=4/motion from real motion during a quiet cycle);
  * resume/first new recording segment latency;
  * API/JPEG/RTSP latency measured from the host-visible "up" sample;
  * xHCI / MMC error counters and INA CH3 power.

This is a no-motion validation tool: a wake by heartbeat/RTC is expected and
the result is NOT a real MCU motion detection measurement.

Examples:
    bench/run.sh isp3a_alwayson_cycle.py --host 192.168.99.188 --cycles 20 \
        --idle 20 --heartbeat 5 --wake-check 25
    bench/run.sh isp3a_alwayson_cycle.py --host 192.168.99.188 --cycles 1 \
        --idle 20 --heartbeat 12 --wake-check 30 --label alwayson

Artifacts: output/bench/isp3a/<stamp>-alwayson-<label>/{run.json,ina.csv,...}
"""
import argparse
import base64
import json
import os
import socket
import sys
import time
from pathlib import Path

import ina_log
import isp3a_check as core

ROOT = Path(__file__).resolve().parents[1]
PROBE = "/tmp/oko-ao-probe"
STOP = "/tmp/oko-ao-stop"
BEFORE = "/tmp/oko-ao-before"
WATCH = "/tmp/oko-ao-watch.sh"
RECORD_DIR = "/mnt/sdcard/recordings"

WATCH_SRC = r"""#!/bin/sh
OUT=__PROBE__
STOP=__STOP__
BEFORE=__BEFORE__
DIR=__DIR__
rm -f "$OUT" "$STOP" "$BEFORE"
prev=$(cut -d' ' -f1 /proc/uptime)
echo "start $prev" > "$OUT"
resume=""
first=""
while [ ! -f "$STOP" ]; do
  now=$(cut -d' ' -f1 /proc/uptime)
  if [ -z "$resume" ] && awk -v a="$now" -v b="$prev" 'BEGIN{exit !((a-b)>0.3)}'; then
    echo "resume $now" >> "$OUT"
    : > "$BEFORE"
    for f in "$DIR"/recording_*.mp4; do
      [ -e "$f" ] && echo "$f" >> "$BEFORE"
    done
    resume=1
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
  if [ -n "$first" ]; then break; fi
  prev=$now
  sleep 0.05
done
"""
WATCH_SRC = (WATCH_SRC.replace("__PROBE__", PROBE)
                     .replace("__STOP__", STOP)
                     .replace("__BEFORE__", BEFORE)
                     .replace("__DIR__", RECORD_DIR))


def run(t, cmd, timeout=10.0):
    return core.run_once(t, cmd, timeout=timeout)


def api_ok():
    return core.http("/api/status", timeout=0.5)[0] == 200


def wait_api(timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if api_ok():
            return True
        time.sleep(0.2)
    return False


def read_uptime(t):
    for _ in range(6):
        try:
            return float(run(t, "cut -d' ' -f1 /proc/uptime", 5.0)
                         .strip().split()[0])
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
    raise RuntimeError("cannot read DUT uptime")


def stop_divinus(t):
    run(t, "killall divinus 2>/dev/null || true", 8.0)
    for _ in range(60):
        try:
            pid = run(t, "pidof divinus || true", 3.0).strip()
        except Exception:  # noqa: BLE001
            pid = ""
        if not pid:
            return
        time.sleep(0.25)
    run(t, "killall -9 divinus 2>/dev/null || true; sleep 0.5", 5.0)


def start_divinus(t):
    run(t,
        "cd /userdata; HOME=/oem "
        "PATH=/oem:/oem/bin:/oem/usr/bin:/oem/sbin:/oem/usr/sbin:"
        "/bin:/sbin:/usr/bin:/usr/sbin "
        "LD_LIBRARY_PATH=/oem/usr/lib:/oem/lib "
        "setsid /oem/usr/bin/divinus >/tmp/divinus.log 2>&1 </dev/null &",
        10.0)


def set_yaml(t, idle, heartbeat, wake_check, record, sd_off=False):
    rec_val = "true" if record else "false"
    hb = max(int(heartbeat), 1)
    interval = max(hb, 10)
    return run(
        t,
        "sed -i '/^record:/,/^[a-z]/ {"
        "s/^  enable: .*/  enable: %s/; "
        "s/^  continuous: .*/  continuous: %s/}' /userdata/divinus.yaml; "
        "sed -i '/^sleep:/,/^[a-z]/ {"
        "s/^  enable: .*/  enable: true/; "
        "s/^  pmu_timer_wake: .*/  pmu_timer_wake: false/; "
        "s/^  aov_mcu: .*/  aov_mcu: true/; "
        "s/^  aov_keep_isp: .*/  aov_keep_isp: true/; "
        "s/^  usb_on_motion: .*/  usb_on_motion: true/; "
        "s/^  sd_off: .*/  sd_off: %s/; "
        "s/^  idle_timeout_s: .*/  idle_timeout_s: %d/; "
        "s/^  wake_interval_s: .*/  wake_interval_s: %d/; "
        "s/^  wake_check_s: .*/  wake_check_s: %d/; "
        "s/^  heartbeat: .*/  heartbeat: true/; "
        "s/^  heartbeat_interval_s: .*/  heartbeat_interval_s: %d/; "
        "s/^  fast_resume: .*/  fast_resume: exec/}' /userdata/divinus.yaml; "
        "sed -i '/^  aov_mode:/d' /userdata/divinus.yaml; "
        "sed -i '/^  aov_mcu:/a\\  aov_mode: alwayson' /userdata/divinus.yaml; "
        "sed -n '/^sleep:/,/^[a-z]/p' /userdata/divinus.yaml"
        % (rec_val, rec_val, "true" if sd_off else "false", idle, interval, wake_check, hb),
        10.0)


def install_watcher(t):
    payload = base64.b64encode(WATCH_SRC.encode()).decode()
    run(t,
        "echo %s | base64 -d > %s; chmod +x %s; rm -f %s %s; "
        "setsid %s >/tmp/oko-ao-watch.log 2>&1 </dev/null &"
        % (payload, WATCH, WATCH, PROBE, STOP, WATCH),
        10.0)


def stop_watcher(t):
    try:
        run(t, "touch %s" % STOP, 4.0)
    except Exception:  # noqa: BLE001
        pass


def parse_probe(text):
    out = {}
    for line in text.splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] in ("start", "resume") and len(p) >= 2:
            try:
                out[p[0]] = float(p[1])
            except ValueError:
                pass
        elif p[0] == "first" and len(p) >= 4:
            try:
                out["first"] = float(p[1])
                out["first_size"] = int(p[2])
                out["first_file"] = p[3]
            except ValueError:
                pass
    return out


def read_probe(t, timeout=8.0):
    deadline = time.monotonic() + timeout
    text = ""
    while time.monotonic() < deadline:
        try:
            text = run(t, "cat %s 2>/dev/null || true" % PROBE, 4.0)
            if "first " in text:
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.15)
    return text


def read_ring_delta(t, head_before):
    """Read only the state/motion words of entries added since head_before.

    A full core.read_mcu_ring(last=1024) spawns ~14k devmem calls and takes
    ~30 s on the DUT; that is longer than the awake window and desynchronises
    the cycle counter.  Reading two words per entry keeps it within ~1-2 s.
    """
    b = 0 if head_before is None else int(head_before)
    cmd = (
        "A=0x1660000; HX=$(devmem $((A+4)) 32); HN=$((HX)); "
        "B=%d; [ $B -gt $HN ] && B=0; "
        "[ $((HN-B)) -gt 1024 ] && B=$((HN-1024)); "
        "echo H:$HN; i=$B; "
        "while [ $i -lt $HN ]; do "
        "idx=$((i %% 1024)); O=$((A+32+idx*52)); "
        "ST=$(devmem $((O+8)) 32); MO=$(devmem $((O+40)) 32); "
        "echo R:$i:$ST:$MO; i=$((i+1)); done"
    ) % (b,)
    text = run(t, cmd, 25.0)
    head = None
    states = {}
    motion = 0
    entries = 0
    tail = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("H:"):
            try:
                head = int(line[2:])
            except ValueError:
                head = None
        elif line.startswith("R:"):
            parts = line.split(":")
            if len(parts) < 4:
                continue
            try:
                seq = int(parts[1])
                st = int(parts[2], 16)
                mo = int(parts[3], 16)
            except ValueError:
                continue
            entries += 1
            states[st] = states.get(st, 0) + 1
            if mo:
                motion += 1
            if len(tail) >= 5:
                tail.pop(0)
            tail.append({"seq": seq, "state": st, "motion": mo})
    return {
        "header": {"head": head},
        "states": states,
        "entries": entries,
        "motion_entries": motion,
        "tail": tail,
    }


def measure_services(up, timeout=12.0):
    deadline = time.monotonic() + timeout
    t_api = t_jpeg = t_rtsp = None
    while time.monotonic() < deadline:
        now = time.monotonic()
        if t_api is None:
            st, _ = core.http("/api/status", timeout=0.5)
            if st == 200:
                t_api = now
        if t_jpeg is None:
            st, body = core.http("/image.jpg", timeout=0.8)
            if st == 200 and body[:2] == b"\xff\xd8":
                t_jpeg = time.monotonic()
        if t_rtsp is None:
            try:
                with socket.create_connection((core.HOST, 554), timeout=0.15):
                    t_rtsp = time.monotonic()
            except OSError:
                pass
        if t_api and t_jpeg and t_rtsp:
            break
        time.sleep(0.05)
    return {
        "api_s": None if t_api is None else round(t_api - up, 3),
        "jpeg_s": None if t_jpeg is None else round(t_jpeg - up, 3),
        "rtsp_s": None if t_rtsp is None else round(t_rtsp - up, 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=core.HOST)
    parser.add_argument("--bridge",
                        default=os.environ.get("OKO_BRIDGE", "192.168.99.189"))
    parser.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--idle", type=int, default=20)
    parser.add_argument("--heartbeat", type=int, default=12)
    parser.add_argument("--wake-check", type=int, default=30)
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--hz", type=float, default=5.0)
    parser.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
    parser.add_argument("--label", default="alwayson")
    parser.add_argument("--no-ina", action="store_true")
    parser.add_argument("--no-record", action="store_true")
    parser.add_argument("--sd-off", action="store_true")
    args = parser.parse_args()

    core.HOST = args.host
    t = args.transport
    out = (Path(args.out)
           / (time.strftime("%Y%m%d-%H%M%S") + "-alwayson-" + args.label))
    out.mkdir(parents=True, exist_ok=True)
    res = {
        "host": args.host,
        "cycles_requested": args.cycles,
        "idle": args.idle,
        "heartbeat": args.heartbeat,
        "wake_check": args.wake_check,
        "record": not args.no_record,
        "cycles": [],
    }
    ina = None
    try:
        if not wait_api(10.0):
            start_divinus(t)
            if not wait_api(25.0):
                raise RuntimeError("DUT API is not ready")
        stop_divinus(t)
        # divinus is stopped here: clear old segments so the first segment
        # after the first wake is unambiguous for the watcher
        run(t, "mkdir -p %s; rm -f %s/recording_*.mp4; sync"
            % (RECORD_DIR, RECORD_DIR), 8.0)
        res["sleep_cfg"] = set_yaml(t, args.idle, args.heartbeat,
                                    args.wake_check, not args.no_record, args.sd_off)
        run(t, "dmesg -n 8; dmesg -c >/dev/null; "
               "devmem 0x1660000 32 0; "
               "rm -f /tmp/oko-sleep-probe /tmp/oko-sleep-heartbeat", 8.0)
        start_divinus(t)
        if not wait_api(25.0):
            raise RuntimeError("divinus API did not start")
        time.sleep(1.0)
        if not args.no_ina:
            ina = ina_log.start_logging(
                hz=args.hz, channels=(3,), out=out / "ina.csv",
                summary_json=out / "ina.summary.json", label="cycle",
                bridge=args.bridge, cookie_file=out / "bridge.cookie")
            ina.set_phase("awake")

        head_before = None
        for idx in range(1, args.cycles + 1):
            cycle = {"n": idx}
            print("CYCLE %d/%d" % (idx, args.cycles))
            sys.stdout.flush()
            install_watcher(t)
            if not wait_api(15.0):
                raise RuntimeError("API unavailable before cycle %d" % idx)
            if head_before is None:
                hd = (core.read_mcu_ring(t, last=1).get("header") or {})
                if hd.get("magic") == 0x4933414c and isinstance(hd.get("head"), int):
                    head_before = hd["head"]
            h0a = time.monotonic()
            u0 = read_uptime(t)
            h0b = time.monotonic()
            offset = (h0a + h0b) / 2.0 - u0
            cycle["offset"] = round(offset, 3)
            if ina:
                ina.set_phase("awake")
            wait_down_limit = (args.idle if idx == 1
                               else args.wake_check + args.heartbeat) + 45.0
            down = core.wait_down(wait_down_limit)
            cycle["down"] = down is not None
            if down is None:
                raise RuntimeError("AP did not suspend in cycle %d" % idx)
            if ina:
                ina.set_phase("sleep")
            up = core.wait_up(args.timeout)
            cycle["up"] = up is not None
            if up is None:
                raise RuntimeError("no wake in cycle %d" % idx)
            if ina:
                ina.set_phase("wake")
            cycle["down_to_up_s"] = round(up - down, 2)

            probe_text = read_probe(t, timeout=8.0)
            probe = parse_probe(probe_text)
            cycle["probe"] = probe
            if "resume" in probe:
                resume_u = probe["resume"]
                resume_mono = resume_u + offset
                cycle["resume_ut"] = resume_u
                cycle["network_restore_s"] = round(up - resume_mono, 3)
                if "first" in probe:
                    cycle["sd_s_from_resume"] = round(
                        probe["first"] - resume_u, 3)
                    cycle["first_size"] = probe.get("first_size")
                    cycle["first_file"] = probe.get("first_file")

            svc = measure_services(up, timeout=12.0)
            cycle.update(svc)
            try:
                ring = read_ring_delta(t, head_before)
            except Exception as exc:  # noqa: BLE001
                ring = {"error": repr(exc)}
            cycle["ring"] = ring
            hd = ring.get("header") or {}
            if isinstance(hd.get("head"), int):
                head_before = hd["head"]
            try:
                cycle["aov_state"] = run(
                    t,
                    "cat /sys/devices/platform/rockchip-suspend/aov_state "
                    "/sys/devices/platform/rockchip-suspend/aov_mode", 5.0).strip()
                cycle["xhci_err"] = run(
                    t, "dmesg | grep -ic 'xHC error in resume' || true",
                    5.0).strip()
                cycle["mmc_errs"] = run(
                    t,
                    "dmesg | grep -cE 'mmc1: Timeout|DTO timeout|pre recovery|"
                    "I/O error|FAT-fs' || true", 5.0).strip()
                cycle["last_suspend"] = run(
                    t, "cat /sys/kernel/wakeup_reasons/last_suspend_time",
                    5.0).strip()
            except Exception as exc:  # noqa: BLE001
                cycle["status_err"] = repr(exc)
            stop_watcher(t)
            res["cycles"].append(cycle)
            print(json.dumps(cycle, ensure_ascii=False, default=str))
            sys.stdout.flush()
            time.sleep(0.5)

        try:
            dlog = run(t, "grep -E 'resumed \\(|suspend cycle|alwayson' "
                          "/tmp/divinus.log | tail -120", 8.0)
            res["divinus_log"] = dlog
            res["heartbeat_resumes"] = dlog.count("alwayson_heartb")
            res["motion_resumes"] = dlog.count("alwayson_moti")
        except Exception as exc:  # noqa: BLE001
            res["divinus_log_err"] = repr(exc)
        res["dmesg_errors"] = run(
            t,
            "dmesg | grep -iE 'xHC error in resume|mmc1: Timeout|DTO timeout|"
            "pre recovery|I/O error|FAT-fs' | tail -20", 6.0)
        if ina:
            res["ina_summary"] = ina.stop()
            ina = None
        ok_cycles = [c for c in res["cycles"]
                     if c.get("down") and c.get("up")
                     and (c.get("ring") or {}).get("motion_entries", 0) == 0
                     and c.get("xhci_err") == "0"
                     and c.get("mmc_errs") == "0"]
        res["ok_cycles"] = len(ok_cycles)
        res["all_ok"] = (len(ok_cycles) == args.cycles
                         and res.get("motion_resumes", 0) == 0
                         and not res.get("dmesg_errors", "").strip())
        (out / "run.json").write_text(json.dumps(res, ensure_ascii=False,
                                                 indent=1, default=str))
        print(json.dumps({k: v for k, v in res.items()
                          if k not in ("cycles", "divinus_log", "sleep_cfg")},
                         ensure_ascii=False, indent=1, default=str))
        print("artifact:", out)
        return 0 if res["all_ok"] else 2
    except Exception as exc:  # noqa: BLE001
        res["error"] = repr(exc)
        try:
            res["dmesg_tail"] = run(t, "dmesg | tail -40", 6.0)
        except Exception:  # noqa: BLE001
            pass
        (out / "run.json").write_text(json.dumps(res, ensure_ascii=False,
                                                 indent=1, default=str))
        print(json.dumps({k: v for k, v in res.items()
                          if k not in ("cycles", "divinus_log")},
                         ensure_ascii=False, indent=1, default=str))
        print("artifact:", out)
        return 1
    finally:
        if ina is not None:
            try:
                ina.stop()
            except Exception:  # noqa: BLE001
                pass
        stop_watcher(t)
        try:
            stop_divinus(t)
            run(t,
                "sed -i '/^record:/,/^[a-z]/ s/^  enable: .*/  enable: false/' "
                "/userdata/divinus.yaml; "
                "sed -i '/^sleep:/,/^[a-z]/ s/^  enable: .*/  enable: false/' "
                "/userdata/divinus.yaml; "
                "sed -i '/^sleep:/,/^[a-z]/ s/^  sd_off: .*/  sd_off: false/' "
                "/userdata/divinus.yaml; "
                "echo proxy > "
                "/sys/devices/platform/rockchip-suspend/aov_mode 2>/dev/null; "
                "echo 0 > "
                "/sys/devices/platform/rockchip-suspend/aov_wakeproxy "
                "2>/dev/null; "
                "echo 0 > /sys/class/rtc/rtc0/wakealarm 2>/dev/null; "
                "echo xhci-hcd.0.auto > "
                "/sys/bus/platform/drivers/xhci-hcd/bind 2>/dev/null || true",
                10.0)
            start_divinus(t)
            wait_api(15.0)
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    raise SystemExit(main())
