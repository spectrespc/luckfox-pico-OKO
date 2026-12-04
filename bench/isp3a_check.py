#!/usr/bin/env python3
"""Verify the keep-media ISP3A path across an alwayson pseudo-suspend (R1/R2).

The script drives the DUT through one or more sleep cycles with
`[sleep] aov_mode=alwayson`, `/sys/.../keep_media_suspend=1` and a live
pipeline, and proves the two hypotheses of the research branch without any
MCU-owned stream:

  H1  the media pipeline keeps running while the AP is parked in WFI:
      the ISP frame counter grows by ~fps * sleep_s and the first frames
      after resume need no camera restart;
  H2  the ISP 3A block stayed live: `ISP3X_ISP_3A_RIS` (0xffa005d4) and the
      BAY3D / RAWAE registers are readable and non-constant across the sleep.

All register reads go through the DUT's busbox `devmem` (/dev/mem).  The
script never writes an ISP register; it only flips the keep-media sysfs
switch, the divinus [sleep] config, and restores both in a `finally` block.

Expected PASS per cycle:
  - frame counter delta >= 0.5 * fps * sleep_s;
  - 3A_RIS done bit (0x80000000) set after resume and RIS/hidif/lodif changed;
  - no new `mipi-csi2-hw ERR` / `fs/fe mis` (ERR1:0x10) lines;
  - no new `rockchip-sfc ... timeout|failed` and `ubi_io_ ... error`;
  - CPU busy jiffies grew by < 5% of the sleep window (AP did not spin);
  - the frame counter still grows 0.5 s after resume (pipeline alive);
  - divinus pid is unchanged (no exec restart).

Examples:
    bench/run.sh isp3a_check.py --host 192.168.52.33 --seconds 15
    bench/run.sh isp3a_check.py --cycles 10 --seconds 10 --quiet-window 20

Artifacts: output/bench/isp3a/<stamp>/{run.json,report.md}.
Exit codes: 0 all cycles PASS, 1 a cycle FAIL, 2 setup/transport error.
"""
import argparse
import base64
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "output" / "bench" / "isp3a"

FRAME_COUNT = 0xFFA00644       # ISP3X_ISP_FRAME_COUNT
REG_3A_RIS = 0xFFA005D4        # ISP3X_ISP_3A_RIS
REG_BAY3D_LODIF = 0xFFA02CB4   # ISP3X_BAY3D_LODIF_STAT0
REG_BAY3D_HIDIF = 0xFFA02CBC   # ISP3X_BAY3D_HIDIF_STAT0

KEEP_MEDIA = "/sys/devices/platform/rockchip-suspend/keep_media_suspend"
AOV_MODE = "/sys/devices/platform/rockchip-suspend/aov_mode"
AOV_STATE = "/sys/devices/platform/rockchip-suspend/aov_state"
AOV_NOMCU = "/sys/devices/platform/rockchip-suspend/aov_alwayson_nomcu"
SUSPEND_TIME = "/sys/kernel/wakeup_reasons/last_suspend_time"

HOST = os.environ.get("OKO_DUT_HOST", "192.168.52.33")
USER = os.environ.get("OKO_RTSP_USER", "admin")
PASSWORD = os.environ.get("OKO_DUT_PASSWORD", "oko-change-me")
SSH_USER = os.environ.get("OKO_DUT_SSH_USER", "root")
SSH_PASSWORD = os.environ.get("OKO_DUT_SSH_PASSWORD", "luckfox")


def log(message):
    print(message)
    sys.stdout.flush()


def stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


# ---------------------------------------------------------------------------
# DUT HTTP API (divinus [sleep] configuration)


def http(path, timeout=2.0, method="GET"):
    url = "http://%s%s" % (HOST, path)
    req = urllib.request.Request(
        url, data=b"" if method == "POST" else None, method=method
    )
    token = base64.b64encode(("%s:%s" % (USER, PASSWORD)).encode()).decode()
    req.add_header("Authorization", "Basic " + token)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()
    except Exception as err:  # noqa: BLE001
        return 0, str(err).encode()


def api_json(path, timeout=2.0, method="GET"):
    status, payload = http(path, timeout=timeout, method=method)
    try:
        return status, json.loads(payload.decode())
    except Exception:  # noqa: BLE001
        return status, {}


def sleep_config(timeout=2.0):
    status, dec = api_json("/api/sleep", timeout=timeout)
    return dec if status == 200 else None


def post_sleep(values, timeout=8.0):
    return api_json(
        "/api/sleep?" + urllib.parse.urlencode(values),
        timeout=timeout,
        method="POST",
    )


def port_open(port, timeout=0.4):
    try:
        with socket.create_connection((HOST, port), timeout=timeout):
            return True
    except OSError:
        return False


def reachable():
    return port_open(80, 0.4) or port_open(22, 0.4)


# ---------------------------------------------------------------------------
# SSH probe


PROBE_CMD = (
    "printf 'FRAME:%s\\n' \"$(devmem " + str(FRAME_COUNT) + " 32 2>/dev/null)\";"
    "printf 'RIS:%s\\n' \"$(devmem " + str(REG_3A_RIS) + " 32 2>/dev/null)\";"
    "printf 'LODIF:%s\\n' \"$(devmem " + str(REG_BAY3D_LODIF) + " 32 2>/dev/null)\";"
    "printf 'HIDIF:%s\\n' \"$(devmem " + str(REG_BAY3D_HIDIF) + " 32 2>/dev/null)\";"
    "printf 'SUSPEND:%s\\n' \"$(cat " + SUSPEND_TIME + " 2>/dev/null)\";"
    "printf 'STAT:%s\\n' \"$(head -1 /proc/stat)\";"
    "printf 'MIPI:%s\\n' \"$(dmesg | grep -c 'mipi-csi2-hw ERR')\";"
    "printf 'FSFE:%s\\n' \"$(dmesg | grep -c 'fs/fe mis')\";"
    "printf 'SFC:%s\\n' \"$(dmesg | grep -cE 'rockchip-sfc.*(timeout|failed)')\";"
    "printf 'UBIERR:%s\\n' \"$(dmesg | grep -c 'ubi_io_.*error')\";"
    "printf 'UPTIME:%s\\n' \"$(cut -d' ' -f1 /proc/uptime)\";"
    "printf 'DIVINUS:%s\\n' \"$(for p in /proc/[0-9]*; do [ \"$(cat $p/comm 2>/dev/null)\" = divinus ] && basename $p && break; done)\";"
    "printf 'AOVSTATE:%s\\n' \"$(cat " + AOV_STATE + " 2>/dev/null)\";"
    "printf 'NOMCU:%s\\n' \"$(cat " + AOV_NOMCU + " 2>/dev/null)\";"
    "printf 'KEEPMEDIA:%s\\n' \"$(cat " + KEEP_MEDIA + " 2>/dev/null)\""
)


def parse_hex(value):
    value = (value or "").strip()
    try:
        return int(value, 16)
    except ValueError:
        return None


def parse_probe(text):
    out = {"error": None}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            continue
        value = value.strip()
        if key in ("FRAME", "RIS", "LODIF", "HIDIF"):
            out[key.lower()] = parse_hex(value)
        elif key == "SUSPEND":
            parts = value.split()
            if len(parts) == 2:
                try:
                    out["resume_s"] = round(float(parts[0]), 3)
                    out["sleep_s"] = round(float(parts[1]), 3)
                except ValueError:
                    pass
        elif key == "STAT":
            fields = value.split()
            nums = []
            for item in fields[1:]:
                try:
                    nums.append(int(item))
                except ValueError:
                    nums.append(0)
            out["cpu_user"] = nums[0] if len(nums) > 0 else 0
            out["cpu_nice"] = nums[1] if len(nums) > 1 else 0
            out["cpu_system"] = nums[2] if len(nums) > 2 else 0
            out["cpu_idle"] = nums[3] if len(nums) > 3 else 0
            out["cpu_iowait"] = nums[4] if len(nums) > 4 else 0
            out["cpu_irq"] = nums[5] if len(nums) > 5 else 0
            out["cpu_softirq"] = nums[6] if len(nums) > 6 else 0
        elif key in ("MIPI", "FSFE", "SFC", "UBIERR"):
            try:
                out[key.lower()] = int(value)
            except ValueError:
                out[key.lower()] = None
        elif key == "UPTIME":
            try:
                out["uptime_s"] = round(float(value), 1)
            except ValueError:
                pass
        elif key == "DIVINUS":
            out["divinus_pid"] = value or None
        elif key == "AOVSTATE":
            out["aov_state"] = value or None
        elif key == "KEEPMEDIA":
            try:
                out["keep_media"] = int(value)
            except ValueError:
                out["keep_media"] = None
        elif key == "NOMCU":
            try:
                out["nomcu"] = int(value)
            except ValueError:
                out["nomcu"] = None
    return out


def ssh_exec(client, command, timeout=15.0):
    _stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    text = stdout.read().decode(errors="replace")
    err = stderr.read().decode(errors="replace")
    code = stdout.channel.recv_exit_status()
    if code != 0:
        raise RuntimeError((err or "ssh exit %d" % code).strip())
    return text


def ssh_probe(client):
    return parse_probe(ssh_exec(client, PROBE_CMD))


def connect():
    try:
        import paramiko
    except ImportError as err:
        raise RuntimeError("paramiko is not installed (bench/setup.sh)") from err
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        HOST,
        username=SSH_USER,
        password=SSH_PASSWORD,
        timeout=8,
        banner_timeout=10,
        auth_timeout=10,
    )
    return client


# ---------------------------------------------------------------------------
# Measurement


def cpu_busy(probe):
    if probe.get("cpu_user") is None:
        return None
    return (
        probe["cpu_user"]
        + probe["cpu_nice"]
        + probe["cpu_system"]
        + probe["cpu_irq"]
        + probe["cpu_softirq"]
    )


def cpu_idle(probe):
    if probe.get("cpu_idle") is None:
        return None
    return probe["cpu_idle"] + probe.get("cpu_iowait", 0)


def wait_down(timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not reachable():
            # Two samples: the PHY link flaps during a restart.
            time.sleep(0.3)
            if not reachable():
                return time.monotonic()
        time.sleep(0.2)
    return None


def wait_up(timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if reachable():
            return time.monotonic()
        time.sleep(0.25)
    return None


def wait_ssh(client, timeout=120.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            ssh_probe(client)
            return True
        except Exception:  # noqa: BLE001
            time.sleep(1.0)
    return False


def run_cycle(client, args, index):
    pre = ssh_probe(client)
    if pre.get("keep_media") != 1:
        raise RuntimeError("keep_media_suspend did not read back 1: %r"
                           % pre.get("keep_media"))

    down_deadline = time.monotonic() + args.idle + args.seconds + args.quiet_window
    down_at = wait_down(30.0 + args.idle)
    if down_at is None:
        raise RuntimeError("device stayed reachable: no susppend observed")
    up_at = wait_up(args.seconds + args.quiet_window + 30.0)
    if up_at is None:
        raise RuntimeError("device did not resume within the window")

    if not wait_ssh(client):
        raise RuntimeError("SSH did not come back after resume")
    post = ssh_probe(client)
    # Second sample 0.5 s later: the frame counter must keep moving.
    time.sleep(0.5)
    post2 = ssh_probe(client)

    pid_ok = (pre.get("divinus_pid") == post.get("divinus_pid")
              and post.get("divinus_pid") is not None)
    frame_delta = None
    if pre.get("frame") is not None and post.get("frame") is not None:
        frame_delta = (post["frame"] - pre["frame"]) & 0xFFFFFFFF
    frame_delta2 = None
    if post.get("frame") is not None and post2.get("frame") is not None:
        frame_delta2 = (post2["frame"] - post["frame"]) & 0xFFFFFFFF

    sleep_s = post.get("sleep_s")
    if sleep_s is None:
        sleep_s = round(up_at - down_at, 3)
    busy_delta = None
    idle_delta = None
    if pre.get("cpu_user") is not None and post.get("cpu_user") is not None:
        busy_delta = cpu_busy(post) - cpu_busy(pre)
        idle_delta = cpu_idle(post) - cpu_idle(pre)
    wall = None
    if pre.get("uptime_s") is not None and post.get("uptime_s") is not None:
        wall = round(post["uptime_s"] - pre["uptime_s"], 1)

    err = {
        "mipi": new_count(pre.get("mipi"), post.get("mipi")),
        "fsfe": new_count(pre.get("fsfe"), post.get("fsfe")),
        "sfc": new_count(pre.get("sfc"), post.get("sfc")),
        "ubi": new_count(pre.get("ubi"), post.get("ubi")),
    }
    ris_done = bool((post.get("ris") or 0) & 0x80000000)
    ris_changed = (pre.get("ris") != post.get("ris")
                   or pre.get("lodif") != post.get("lodif")
                   or pre.get("hidif") != post.get("hidif"))

    min_frames = int(0.5 * args.fps * sleep_s)
    checks = {
        "frames": frame_delta is not None and frame_delta >= min_frames,
        "frames_continue": frame_delta2 is not None and frame_delta2 > 0,
        "ris_done": ris_done,
        "ris_changed": ris_changed,
        "no_mipi_err": err["mipi"] == 0,
        "no_fsfe_err": err["fsfe"] == 0,
        "no_sfc_err": err["sfc"] == 0,
        "no_ubi_err": err["ubi"] == 0,
        "cpu_quiet": busy_delta is not None and sleep_s > 0
                     and busy_delta <= max(1.0, 0.05 * sleep_s),
        "divinus_alive": pid_ok,
    }
    passed = all(checks.values())

    cycle = {
        "n": index,
        "pass": passed,
        "checks": checks,
        "sleep_s": sleep_s,
        "wall_s": wall,
        "frame_delta": frame_delta,
        "frame_delta_after": frame_delta2,
        "min_frames": min_frames,
        "fps": args.fps,
        "ris_pre": hex(pre.get("ris") or 0),
        "ris_post": hex(post.get("ris") or 0),
        "lodif_pre": pre.get("lodif"),
        "lodif_post": post.get("lodif"),
        "hidif_pre": pre.get("hidif"),
        "hidif_post": post.get("hidif"),
        "busy_delta": busy_delta,
        "idle_delta": idle_delta,
        "new_errors": err,
        "aov_state_pre": pre.get("aov_state"),
        "aov_state_post": post.get("aov_state"),
        "keep_media": post.get("keep_media"),
        "nomcu": post.get("nomcu"),
        "divinus_pid": post.get("divinus_pid"),
        "pre": pre,
        "post": post,
    }
    return cycle


def new_count(before, after):
    if before is None or after is None:
        return None
    return max(0, after - before)


def render_report(run):
    lines = ["# ISP3A keep-media check", ""]
    lines.append("- host: `%s`" % run["host"])
    lines.append("- seconds: %s, cycles: %s, fps: %s"
                 % (run["seconds"], run["cycles"], run["fps"]))
    lines.append("- verdict: **%s**" % ("PASS" if run["pass"] else "FAIL"))
    lines.append("")
    lines.append("| # | pass | sleep s | frames | min | ris pre/post | busy | errors |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for cycle in run["cycles"]:
        lines.append(
            "| %s | %s | %s | %s | %s | %s/%s | %s | mipi=%s fsfe=%s sfc=%s ubi=%s |"
            % (
                cycle["n"],
                "PASS" if cycle["pass"] else "FAIL",
                cycle["sleep_s"],
                cycle["frame_delta"],
                cycle["min_frames"],
                cycle["ris_pre"],
                cycle["ris_post"],
                cycle["busy_delta"],
                cycle["new_errors"]["mipi"],
                cycle["new_errors"]["fsfe"],
                cycle["new_errors"]["sfc"],
                cycle["new_errors"]["ubi"],
            )
        )
    return "\n".join(lines) + "\n"


def main():
    global HOST

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--seconds", type=float, default=15.0,
                        help="requested sleep window (wake_interval_s)")
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--fps", type=float, default=25.0)
    parser.add_argument("--idle", type=float, default=5.0,
                        help="idle_timeout_s before the policy sleeps")
    parser.add_argument("--quiet-window", type=float, default=10.0,
                        help="resume/tolerance margin, seconds")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--keep-config", action="store_true",
                        help="do not restore the original [sleep] config")
    parser.add_argument("--no-keep-media", action="store_true",
                        help="A/B: leave keep_media_suspend=0 (expect FAIL)")
    parser.add_argument("--with-mcu", action="store_true",
                        help="use the A2B handshake instead of the RTC-only "
                             "no-MCU R1 bring-up (default: RTC-only)")
    args = parser.parse_args()

    HOST = args.host
    out_dir = Path(args.out) / stamp()
    out_dir.mkdir(parents=True, exist_ok=True)

    client = connect()
    original = sleep_config()
    original_keep = None
    original_nomcu = None
    try:
        keep = ssh_exec(client, "cat %s" % KEEP_MEDIA).strip()
        original_keep = keep
        if not args.no_keep_media:
            ssh_exec(client, "echo 1 > %s" % KEEP_MEDIA)
        if not args.with_mcu:
            original_nomcu = ssh_exec(client, "cat %s" % AOV_NOMCU).strip()
            ssh_exec(client, "echo 1 > %s" % AOV_NOMCU)
        mode = ssh_exec(client, "cat %s" % AOV_MODE).strip()
        if mode != "alwayson":
            raise RuntimeError("aov_mode=%r; the image lacks the alwayson path"
                               % mode)

        values = {
            "enable": "true",
            "pmu_timer_wake": "false",
            "aov_mcu": "true",
            "aov_mode": "alwayson",
            "aov_keep_isp": "true",
            "fast_resume": "live",
            "idle_timeout_s": str(int(args.idle)),
            "wake_interval_s": str(int(round(args.seconds))),
            "wake_check_s": "5",
            "heartbeat": "true",
            "heartbeat_interval_s": str(int(round(args.seconds))),
        }
        if not args.with_mcu:
            values["aov_mcu"] = "false"
        status, dec = post_sleep(values)
        if status != 200:
            raise RuntimeError("sleep settings refused: HTTP %s %s"
                               % (status, dec))
        log("sleep configured: %s" % json.dumps(values, sort_keys=True))

        cycles = []
        for n in range(1, args.cycles + 1):
            cycle = run_cycle(client, args, n)
            cycles.append(cycle)
            log(
                "cycle %d: %s sleep=%ss frames=%s ris=%s/%s errors=%s"
                % (
                    n,
                    "PASS" if cycle["pass"] else "FAIL",
                    cycle["sleep_s"],
                    cycle["frame_delta"],
                    cycle["ris_pre"],
                    cycle["ris_post"],
                    cycle["new_errors"],
                )
            )
    finally:
        if original_nomcu is not None:
            value = original_nomcu if original_nomcu in ("0", "1") else "0"
            try:
                ssh_exec(client, "echo %s > %s" % (value, AOV_NOMCU))
            except Exception:  # noqa: BLE001
                pass
        if original_keep is not None:
            value = original_keep if original_keep in ("0", "1") else "0"
            try:
                ssh_exec(client, "echo %s > %s" % (value, KEEP_MEDIA))
            except Exception:  # noqa: BLE001
                pass
        if original and not args.keep_config:
            restore = {}
            for key in ("enable", "pmu_timer_wake", "aov_mcu", "aov_mode",
                        "aov_keep_isp", "fast_resume", "idle_timeout_s",
                        "wake_interval_s", "wake_check_s", "heartbeat",
                        "heartbeat_interval_s"):
                if key in original:
                    restore[key] = original[key]
            try:
                post_sleep(restore)
            except Exception:  # noqa: BLE001
                pass
        client.close()

    if not cycles:
        raise RuntimeError("no cycle measured")

    run = {
        "host": HOST,
        "seconds": args.seconds,
        "cycles": args.cycles,
        "fps": args.fps,
        "pass": all(c["pass"] for c in cycles),
        "cycles": cycles,
        "time": datetime.now().isoformat(timespec="seconds"),
    }
    (out_dir / "run.json").write_text(json.dumps(run, indent=2, sort_keys=True))
    (out_dir / "report.md").write_text(render_report(run))
    log("artifacts: %s" % out_dir)
    log("verdict: %s" % ("PASS" if run["pass"] else "FAIL"))
    return 0 if run["pass"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:  # noqa: BLE001
        log("ERROR: %s" % err)
        sys.exit(2)