#!/usr/bin/env python3
"""TB (BIPC) wake-cycle soak: PMU-timer suspend -> wake -> camera restart.

Each cycle programs the RV1106 PMU wake timeout, enters ``mem``, and after
the wake restarts rkipc (the deep-suspend resume leaves the CSI2 link in
"ERR1:0x10 fs/fe mis" until the pipeline is re-opened).  The DUT side of the
cycle is a small shell script uploaded over the console, so a lost console
window right after resume does not break the measurement; the host reads
/tmp/tb_cycle.log afterwards.

Examples:
    bench/run.sh tb_wake_cycle.py --cycles 5 --interval-s 2
    bench/run.sh tb_wake_cycle.py --cycles 20 --interval-s 2 --soak
"""
import argparse
import os
import sys
import time

import shlex

import uart

DUT_SCRIPT = r"""#!/bin/sh
# tb_cycle.sh <cycle> <pmu_ticks> ; one wake cycle with a camera restart.
n=$1
ticks=$2
restart=$3
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
touch /tmp/oko-sleep.disable
dmesg -n 1
busybox devmem 0xff300048 32 "$ticks"
u0=$(cut -d' ' -f1 /proc/uptime)
echo mem > /sys/power/state
u1=$(cut -d' ' -f1 /proc/uptime)
if [ "$restart" != "0" ]; then
    killall rkipc 2>/dev/null
    cp -f /oem/usr/share/rkipc-300w.ini /tmp/rkipc.ini
    setsid /oem/usr/bin/rkipc -c /tmp/rkipc.ini -a /oem/usr/share/iqfiles > /tmp/rkipc_cycle.log 2>&1 &
fi
sleep 2
u2=$(cut -d' ' -f1 /proc/uptime)
mipi=$(dmesg | grep -c 'mipi-csi2-hw ERR1')
if [ "$restart" = "0" ]; then
    vito=-1
else
    vito=$(grep -c 'GetChnFrame timeout' /tmp/rkipc_cycle.log 2>/dev/null || echo 0)
fi
sfc=$(dmesg | grep -c 'sfc.*timeout')
ubi=$(dmesg | grep -c 'ubi_io_read')
alive=$(ps | grep -c '[r]kipc')
echo "CYCLE n=$n u0=$u0 u1=$u1 u2=$u2 mipi=$mipi vi_to=$vito sfc=$sfc ubi=$ubi rkipc=$alive" >> /tmp/tb_cycle.log
"""


def login(port, password, attempts=3):
    for _ in range(attempts):
        port.reset_input_buffer()
        port.write(b"\r\n")
        buf = uart_wait(port, b"login:", 3)
        if b"login:" not in buf:
            # The console may already be at a shell prompt; the prompt is in
            # the buffer we just drained, so do not wait for a second one.
            if b"#" in buf:
                return True
            continue
        port.write(b"root\r")
        uart_wait(port, b"Password:", 5)
        port.write(password.encode() + b"\r")
        buf = uart_wait(port, b"#", 10)
        if b"#" in buf:
            return True
    return False


def uart_wait(port, token, seconds):
    end = time.time() + seconds
    buf = b""
    while time.time() < end:
        data = port.read(4096)
        if data:
            buf += data
            if token in buf:
                return buf
    return buf


def run_cmd(port, cmd, wait):
    port.write(cmd.encode() + b"\r\n")
    time.sleep(0.3)
    end = time.time() + wait
    buf = b""
    while time.time() < end:
        data = port.read(4096)
        if data:
            buf += data
            end = time.time() + 0.5
    return buf.decode(errors="replace")


def upload_script(port):
    # The DUT busybox has no base64 applet and the console line discipline
    # drops long lines, so write the script one line per command with exact
    # shell quoting (single/double quotes inside the script survive).
    run_cmd(port, "rm -f /tmp/tb_cycle.sh", 0.4)
    for line in DUT_SCRIPT.splitlines():
        run_cmd(port, "printf '%s\\n' " + shlex.quote(line) + " >> /tmp/tb_cycle.sh", 0.4)
    run_cmd(port, "chmod +x /tmp/tb_cycle.sh; wc -l /tmp/tb_cycle.sh", 0.6)


def parse_cycles(text):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("CYCLE "):
            continue
        row = {}
        for token in line.split()[1:]:
            key, _, value = token.partition("=")
            row[key] = value
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cycles", type=int, default=5)
    parser.add_argument("--interval-s", type=float, default=2.0,
                        help="PMU wake timeout in seconds (ticks = s * 32768)")
    parser.add_argument("--settle", type=float, default=8.0,
                        help="host wait after the wake before the next cycle")
    parser.add_argument("--port", default=uart.default_target())
    parser.add_argument("--password", default=os.environ.get("OKO_DUT_PASSWORD", "luckfox"))
    parser.add_argument("--no-restart", action="store_true",
                        help="let the DUT resume watchdog restart rkipc instead of the host")
    parser.add_argument("--soak", action="store_true",
                        help="keep going on sfc/ubi errors (default: stop on the first one)")
    parser.add_argument("--upload-only", action="store_true",
                        help="upload the DUT script and exit (bring-up check)")
    args = parser.parse_args()

    ticks = int(args.interval_s * 32768)
    # --no-restart: the DUT watchdog restarts the camera within ~1 s, so the
    # host settle only has to cover the restart plus a first-frame check.
    settle = 3.0 if args.no_restart and args.settle == 8.0 else args.settle
    try:
        port = uart.open_uart(args.port, timeout=0.2)
    except OSError as exc:
        print(f"cannot open {args.port}: {exc}", file=sys.stderr)
        return 1

    if not login(port, args.password):
        print("login failed", file=sys.stderr)
        port.close()
        return 2
    upload_script(port)
    if args.upload_only:
        print(run_cmd(port, "cat /tmp/tb_cycle.sh", 1.5))
        port.close()
        return 0
    run_cmd(port, "rm -f /tmp/tb_cycle.log", 1.0)

    print(f"tb_wake_cycle: cycles={args.cycles} interval={args.interval_s}s ticks={ticks:#x}")
    for n in range(1, args.cycles + 1):
        started = time.time()
        restart = "0" if args.no_restart else "1"
        run_cmd(port, f"sh /tmp/tb_cycle.sh {n} {ticks} {restart}", 2.0)
        # The DUT script runs the whole cycle; wait it out on the host.  A
        # lost console window after resume is fine: results go to a file.
        time.sleep(args.interval_s + settle)
        wall = time.time() - started
        text = run_cmd(port, "tail -1 /tmp/tb_cycle.log", 2.0)
        rows = parse_cycles(text)
        if not rows:
            print(f"  cycle {n}: NO RESULT (wall {wall:.1f}s) - possibly hung, see UART")
            port.close()
            return 3
        row = rows[-1]
        dt = float(row["u1"]) - float(row["u0"])
        vito_num = int(row.get("vi_to", "99"))
        if vito_num < 0:
            frames = "wd"
        else:
            frames = "ok" if vito_num <= 2 else f"vi_to={row['vi_to']}"
        print(f"  cycle {n}: sleep={dt:5.2f}s restart={float(row['u2']) - float(row['u1']):4.2f}s "
              f"mipi={row['mipi']} {frames} sfc={row['sfc']} ubi={row['ubi']} rkipc={row['rkipc']}")
        if not args.soak and (int(row["sfc"]) or int(row["ubi"])):
            print("  stop: sfc/ubi error appeared", file=sys.stderr)
            port.close()
            return 4

    run_cmd(port, "rm -f /tmp/oko-sleep.disable", 0.5)
    port.close()
    print("tb_wake_cycle: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())