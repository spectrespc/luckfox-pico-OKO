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
    # The product image has no sshd; telnetd (23) and the API (80) are the
    # shell/streamer surfaces.  Either one answering means the AP is awake.
    return port_open(23, 0.4) or port_open(80, 0.4) or port_open(22, 0.4)


# ---------------------------------------------------------------------------
# SSH probe


PROBE_CMDS = [
    (
        "printf 'FRAME:%s\\n' \"$(devmem " + ("0x%x" % FRAME_COUNT) + " 32 2>/dev/null)\";"
        "printf 'RIS:%s\\n' \"$(devmem " + ("0x%x" % REG_3A_RIS) + " 32 2>/dev/null)\";"
        "printf 'LODIF:%s\\n' \"$(devmem " + ("0x%x" % REG_BAY3D_LODIF) + " 32 2>/dev/null)\";"
        "printf 'HIDIF:%s\\n' \"$(devmem " + ("0x%x" % REG_BAY3D_HIDIF) + " 32 2>/dev/null)\";"
        "printf 'SUSPEND:%s\\n' \"$(cat " + SUSPEND_TIME + " 2>/dev/null)\";"
        "printf 'STAT:%s\\n' \"$(head -1 /proc/stat)\";"
        "printf 'UPTIME:%s\\n' \"$(cut -d' ' -f1 /proc/uptime)\""
    ),
    (
        "printf 'MIPI:%s\\n' \"$(dmesg | grep -c 'mipi-csi2-hw ERR')\";"
        "printf 'FSFE:%s\\n' \"$(dmesg | grep -c 'fs/fe mis')\";"
        "printf 'SFC:%s\\n' \"$(dmesg | grep -cE 'rockchip-sfc.*(timeout|failed)')\";"
        "printf 'UBIERR:%s\\n' \"$(dmesg | grep -c 'ubi_io_.*error')\";"
        "printf 'DIVINUS:%s\\n' \"$(for p in /proc/[0-9]*; do [ \"$(cat $p/comm 2>/dev/null)\" = divinus ] && basename $p && break; done)\""
    ),
    (
        "printf 'AOVSTATE:%s\\n' \"$(cat " + AOV_STATE + " 2>/dev/null)\";"
        "printf 'NOMCU:%s\\n' \"$(cat " + AOV_NOMCU + " 2>/dev/null)\";"
        "printf 'KEEPMEDIA:%s\\n' \"$(cat " + KEEP_MEDIA + " 2>/dev/null)\""
    ),
]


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
            if key == "UBIERR":
                out["ubi"] = out.get("ubierr")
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


class SshSession:
    """One SSH connection; the caller closes it after a probe."""

    def __init__(self):
        try:
            import paramiko
        except ImportError as err:
            raise RuntimeError("paramiko is not installed (bench/setup.sh)") from err
        self.client = paramiko.SSHClient()
        self.client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        self.client.connect(
            HOST,
            username=SSH_USER,
            password=SSH_PASSWORD,
            timeout=8,
            banner_timeout=10,
            auth_timeout=10,
        )

    def run(self, command, timeout=15.0):
        _stdin, stdout, stderr = self.client.exec_command(command, timeout=timeout)
        text = stdout.read().decode(errors="replace")
        err = stderr.read().decode(errors="replace")
        code = stdout.channel.recv_exit_status()
        if code != 0:
            raise RuntimeError((err or "ssh exit %d" % code).strip())
        return text

    def close(self):
        try:
            self.client.close()
        except Exception:  # noqa: BLE001
            pass


class TelnetSession:
    """Login shell on the DUT telnetd (the product image has no sshd).

    Commands are terminated with a unique marker so the call returns as soon
    as the shell is done, even while the kernel console is noisy.  The
    session is intentionally short-lived: a suspend kills the telnetd
    connection, so every probe reconnects.
    """

    def __init__(self, timeout=0.2):
        import uart

        self.port = uart.open_uart("telnet://%s:23" % HOST, timeout=timeout)
        self._login()

    def _wait_for(self, token, seconds):
        deadline = time.time() + seconds
        buf = b""
        while time.time() < deadline:
            data = self.port.read(4096)
            if data:
                buf += data
                if token in buf:
                    break
            else:
                time.sleep(0.05)
        return buf

    def _login(self):
        self.port.reset_input_buffer()
        self.port.write(b"\r\n")
        buf = self._wait_for(b"login:", 4)
        if b"login:" in buf:
            self.port.write(b"root\r")
            self._wait_for(b"Password:", 5)
            self.port.write(SSH_PASSWORD.encode() + b"\r")
            buf = self._wait_for(b"#", 10)
        elif b"#" not in buf:
            buf = self._wait_for(b"#", 5)
        if b"#" not in buf:
            raise RuntimeError("telnet login failed: %r"
                               % buf[-200:].decode(errors="replace"))

    def run(self, command, timeout=15.0):
        seq = int(time.time() * 1000) % 1000000
        begin = "OKO_B_%d" % seq
        end = "OKO_E_%d" % seq
        wrapped = ("printf '%s\\n' %s; %s; printf '%s\\n' %s"
                   % (begin, begin, command, end, end))
        self.port.write((wrapped + "\r\n").encode())
        deadline = time.time() + timeout
        buf = b""
        while time.time() < deadline:
            data = self.port.read(4096)
            if data:
                buf += data
                text = buf.decode(errors="replace").replace("\r", "")
                if any(line.strip() == end for line in text.splitlines()):
                    break
            else:
                time.sleep(0.05)
        text = buf.decode(errors="replace").replace("\r", "")
        lines = text.splitlines()
        out = []
        inside = False
        for line in lines:
            if line.strip() == begin:
                inside = True
                continue
            if line.strip() == end:
                break
            if inside:
                out.append(line)
        return "\n".join(out)

    def close(self):
        try:
            self.port.close()
        except Exception:  # noqa: BLE001
            pass


def open_session(transport):
    return SshSession() if transport == "ssh" else TelnetSession()


def run_once(transport, command, timeout=15.0):
    session = open_session(transport)
    try:
        return session.run(command, timeout=timeout)
    finally:
        session.close()


def probe_once(transport, timeout=20.0):
    out = {}
    for command in PROBE_CMDS:
        out.update(parse_probe(run_once(transport, command, timeout=timeout)))
    return out


def wait_probe(transport, timeout=120.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            probe_once(transport)
            return True
        except Exception:  # noqa: BLE001
            time.sleep(1.0)
    return False


# ---------------------------------------------------------------------------
# Measurement


MCU_LOG_BASE = 0x01660000
MCU_LOG_MAGIC = 0x4933414C
MCU_LOG_ENTRIES = 1024
MCU_LOG_ENTRY_WORDS = 13


def _ring_read_cmd(last=16):
    """Shell loop that dumps the last `last` MCU ring entries via devmem.

    Kept compact: the DUT telnet line limit is ~1 KiB.
    """
    return (
        "A=0x1660000; M=$(devmem $A 32); H=$(devmem $((A+4)) 32); "
        "T=$(devmem $((A+8)) 32); E=$(devmem $((A+12)) 32); "
        "echo RINGHDR:$M:$H:$T:$E; "
        "L=%d; C=$((H-T)); [ $C -lt $L ] && L=$C; i=0; "
        "while [ $i -lt $L ]; do "
        "s=$((H-1-i)); o=$((A+32+(s%%%d)*%d)); "
        "echo -n RINGE:$s; j=0; "
        "while [ $j -lt %d ]; do "
        "echo -n :$(devmem $((o+j*4)) 32); j=$((j+1)); done; echo; "
        "i=$((i+1)); done"
    ) % (last, MCU_LOG_ENTRIES, MCU_LOG_ENTRY_WORDS * 4, MCU_LOG_ENTRY_WORDS)


def read_mcu_ring(transport, last=16):
    """Read and decode the MCU DDR ring written by isp3a_readonly.c."""
    try:
        text = run_once(transport, _ring_read_cmd(last), timeout=60.0)
    except Exception as err:  # noqa: BLE001
        return {"error": str(err)}

    header = None
    entries = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("RINGHDR:"):
            parts = line.split(":")
            if len(parts) == 5:
                header = {
                    "magic": parse_hex(parts[1]),
                    "head": parse_hex(parts[2]),
                    "tail": parse_hex(parts[3]),
                    "entries": parse_hex(parts[4]),
                }
        elif line.startswith("RINGE:"):
            parts = line.split(":")
            if len(parts) != 2 + MCU_LOG_ENTRY_WORDS:
                continue
            try:
                seq = int(parts[1])
            except ValueError:
                continue
            words = [parse_hex(item) for item in parts[2:]]
            # The entry is seq,tick,state,ris,ae,awb,lo,hi,
            # base_lo,base_hi,motion,streak.
            entries.append({
                "seq": words[0] if words[0] is not None else seq,
                "tick": words[1],
                "state": words[2],
                "ris": words[3],
                "ae_mean": words[4],
                "awb_sum": words[5],
                "lodif": words[6],
                "hidif": words[7],
                "base_lodif": words[8],
                "base_hidif": words[9],
                "motion": words[10],
                "streak": words[11],
                "dbg": words[12],
                "rtc_status0": (words[12] or 0) & 0xFF,
                "rtc_int0": ((words[12] or 0) >> 8) & 0xFF,
                "gic_pend98": ((words[12] or 0) >> 16) & 1,
                "gic_en98": ((words[12] or 0) >> 17) & 1,
            })

    return {
        "header": header,
        "magic_ok": bool(header and header.get("magic") == MCU_LOG_MAGIC),
        "entries": entries,
    }


STATES = {
    1: "ready", 2: "enter", 3: "poll", 4: "resume", 5: "exit", 6: "timeout",
}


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
    down_since = None
    while time.monotonic() < deadline:
        if not reachable():
            if down_since is None:
                down_since = time.monotonic()
            elif time.monotonic() - down_since >= 2.0:
                # A SIGHUP restart also closes :80 briefly; require a real
                # outage before treating it as the pseudo-suspend.
                return down_since
        else:
            down_since = None
        time.sleep(0.25)
    return None


def wait_up(timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if reachable():
            return time.monotonic()
        time.sleep(0.25)
    return None


def wait_api(timeout=30.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if http("/api/status", timeout=1.0)[0] == 200:
            return True
        time.sleep(0.5)
    return False


def run_cycle(transport, args, index, pre=None):
    if pre is None:
        if not wait_probe(transport, 30.0):
            raise RuntimeError("the DUT shell is not reachable before the cycle")
        pre = probe_once(transport)
    if pre.get("keep_media") != 1:
        raise RuntimeError("keep_media_suspend did not read back 1: %r"
                           % pre.get("keep_media"))

    down_deadline = time.monotonic() + args.idle + args.seconds + args.quiet_window
    down_at = wait_down(120.0 + args.idle)
    if down_at is None:
        raise RuntimeError("device stayed reachable: no susppend observed")
    up_at = wait_up(args.seconds + args.quiet_window + 30.0)
    if up_at is None:
        raise RuntimeError("device did not resume within the window")

    if not wait_probe(transport):
        raise RuntimeError("the DUT shell did not come back after resume")
    post = probe_once(transport)
    # Second sample 0.5 s later: the frame counter must keep moving.
    time.sleep(0.5)
    post2 = probe_once(transport)
    mcu_ring = read_mcu_ring(transport, last=16)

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
        "mcu_ring": mcu_ring,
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
    for cycle in run["cycles"]:
        ring = cycle.get("mcu_ring") or {}
        entries = ring.get("entries") or []
        states = ",".join(STATES.get(entry.get("state"), "?")
                          for entry in entries[-4:])
        lines.append("MCU ring: magic_ok=%s head=%s tail=%s states=%s"
                     % (ring.get("magic_ok"),
                        (ring.get("header") or {}).get("head"),
                        (ring.get("header") or {}).get("tail"),
                        states or "none"))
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
    parser.add_argument("--transport", choices=("telnet", "ssh"), default="telnet",
                        help="DUT shell transport (the product image has no sshd)")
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

    transport = args.transport
    original = sleep_config()
    original_keep = None
    original_nomcu = None
    try:
        keep = run_once(transport, "cat %s" % KEEP_MEDIA).strip()
        original_keep = keep
        if not args.no_keep_media:
            run_once(transport, "echo 1 > %s" % KEEP_MEDIA)
        if not args.with_mcu:
            original_nomcu = run_once(transport, "cat %s" % AOV_NOMCU).strip()
            run_once(transport, "echo 1 > %s" % AOV_NOMCU)
        if not args.no_keep_media:
            run_once(transport, "echo alwayson > %s" % AOV_MODE)
        mode = run_once(transport, "cat %s" % AOV_MODE).strip()
        if mode != "alwayson":
            raise RuntimeError("aov_mode=%r; the image lacks the alwayson path"
                               % mode)

        # Capture the running stream before the sleep settings restart: the
        # policy can suspend within a few seconds of the SIGHUP.
        pre = probe_once(transport)
        if pre.get("keep_media") != 1:
            raise RuntimeError("keep_media_suspend did not read back 1: %r"
                               % pre.get("keep_media"))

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
        # The running divinus does not apply [sleep] live; SIGHUP re-execs it
        # with the saved config (same path as bench/aov_resume_matrix.py).
        run_once(transport, "killall -HUP divinus")
        time.sleep(2.0)
        log("sleep configured: %s" % json.dumps(values, sort_keys=True))

        cycles = []
        for n in range(1, args.cycles + 1):
            cycle = run_cycle(transport, args, n, pre)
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
                run_once(transport, "echo %s > %s" % (value, AOV_NOMCU))
            except Exception:  # noqa: BLE001
                pass
        if original_keep is not None:
            value = original_keep if original_keep in ("0", "1") else "0"
            try:
                run_once(transport, "echo %s > %s" % (value, KEEP_MEDIA))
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
                run_once(transport, "killall -HUP divinus", timeout=5.0)
            except Exception:  # noqa: BLE001
                pass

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