#!/usr/bin/env python3
"""Manual alwayson cycle via "echo mem" for MCU mode/RTC validation.

Runs a single manual alwayson suspend with divinus sleep disabled:
  * loads the meta blob and sets ae_wakeup_mode (0 real MD, 1 force motion,
    2 force quiet, 5 delayed forced wake), run_count/max/quiet fields;
  * unbinds xhci-hcd, arms the RTC alarm, writes "mem" and measures
    suspend/resume; reads the MCU DDR ring for state counts and state=4.

This is a diagnostic/forced-wake tool; mode 1/5 results are artificial and
must not be reported as real BAY3D motion.

Example:
    bench/run.sh isp3a_man_cycle.py --host 192.168.99.188 --meta 5 --rtc 20         --keep-mode
"""
import argparse, json, sys, time
from pathlib import Path
import isp3a_check as core

ROOT = Path(__file__).resolve().parents[1]

transport = "ssh"
def run(cmd, timeout=10.0): return core.run_once(transport, cmd, timeout=timeout)
def api(): return core.http("/api/status", timeout=0.5)[0]==200
def wait_api(t=20):
    dl=time.monotonic()+t
    while time.monotonic()<dl:
        if api(): return True
        time.sleep(0.2)
    return False
ap=argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--host", default=core.HOST)
ap.add_argument("--transport", choices=("ssh", "telnet"), default="ssh")
ap.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
ap.add_argument("--label", default="man")
ap.add_argument("--meta", type=int, default=5)
ap.add_argument("--keep", type=int, default=1)
ap.add_argument("--usb", type=int, default=1)
ap.add_argument("--rtc", type=int, default=20)
ap.add_argument("--waitdown", type=float, default=30)
ap.add_argument("--waitup", type=float, default=45)
ap.add_argument("--keep-mode", action="store_true")
ap.add_argument("--fast-wake", action="store_true",
                help="mode1 wakes in <2 s; skip the 2 s outage detector")
args=ap.parse_args()
core.HOST = args.host
transport = args.transport
out = Path(args.out) / (time.strftime("%Y%m%d-%H%M%S") + "-man-" + args.label)
out.mkdir(parents=True, exist_ok=True)
res={"host": args.host, "meta": args.meta, "keep": args.keep,
     "usb": args.usb, "rtc": args.rtc}
try:
    # ensure divinus running with sleep disabled and streaming
    run("if ! pidof divinus >/dev/null; then cd /userdata; HOME=/oem PATH=/oem:/oem/bin:/oem/usr/bin:/oem/sbin:/oem/usr/sbin:/bin:/sbin:/usr/bin:/usr/sbin LD_LIBRARY_PATH=/oem/usr/lib:/oem/lib setsid /oem/usr/bin/divinus >/tmp/divinus.log 2>&1 </dev/null & fi")
    if not wait_api(25): raise RuntimeError("divinus API not ready")
    time.sleep(1)
    run("sed -i '/^sleep:/,/^[a-z]/ s/^  enable: .*/  enable: false/' /userdata/divinus.yaml; true")
    # flags
    run("echo %d > /sys/devices/platform/rockchip-suspend/keep_media_suspend; "
        "echo alwayson > /sys/devices/platform/rockchip-suspend/aov_mode; "
        "echo 0 > /sys/devices/platform/rockchip-suspend/aov_alwayson_nomcu; "
        "echo 1 > /sys/devices/platform/rockchip-suspend/aov_wakeproxy; "
        "echo 60 > /sys/devices/platform/rockchip-suspend/aov_mcu_heartbeat_s" % args.keep)
    # load meta blob into reserved DDR before the first alwayson cycle
    run("dd if=/oem/usr/share/oko/meta.img of=/dev/mem bs=4096 seek=4096 count=96 conv=notrunc 2>&1; sync")
    # meta: ae_mode, run_count, max_run_count, quiet
    run("devmem 0x1001c0c 32 %d; devmem 0x1001c10 32 0; devmem 0x1001c14 32 0xffffffff; devmem 0x1001c24 32 0" % args.meta)
    res["meta_readback"]=run("devmem 0x1001c0c 32; devmem 0x1001c10 32; devmem 0x1001c14 32; devmem 0x1001c24 32")
    r0=core.read_mcu_ring(transport, last=1)
    hd=(r0.get("header") or {})
    head0=hd.get("head") if hd.get("magic")==0x4933414c and isinstance(hd.get("head"),int) and hd["head"]<100000 else None
    res["head0"]=head0
    run("dmesg -n 8; dmesg -c >/dev/null; echo 0 > /sys/class/rtc/rtc0/wakealarm; echo +%d > /sys/class/rtc/rtc0/wakealarm" % args.rtc)
    res["wakealarm"]=run("cat /sys/class/rtc/rtc0/wakealarm").strip()
    if args.usb:
        run("echo xhci-hcd.0.0.auto > /sys/bus/platform/drivers/xhci-hcd/unbind" if False else "echo xhci-hcd.0.auto > /sys/bus/platform/drivers/xhci-hcd/unbind")
    try:
        run("sync; echo mem > /sys/power/state", timeout=5.0)
    except Exception as e:
        res["mem_cmd"]=type(e).__name__
    if args.fast_wake:
        time.sleep(1.2)
        res["down"]=True
        res["up"]=True
        res["fast_wake"]=True
    else:
        down=core.wait_down(args.waitdown)
        res["down"]=down is not None
        if down:
            up=core.wait_up(args.waitup)
            res["up"]=up is not None
            res["down_to_up_s"]=None if up is None else round(up-down,2)
    if res.get("up"):
        if not wait_api(25): print("API not up after wake")
        time.sleep(0.5)
        if args.usb:
            try: run("echo xhci-hcd.0.auto > /sys/bus/platform/drivers/xhci-hcd/bind")
            except Exception: pass
        res["last_suspend"]=run("cat /sys/kernel/wakeup_reasons/last_suspend_time").strip()
        res["aov_state"]=run("cat /sys/devices/platform/rockchip-suspend/aov_state /sys/devices/platform/rockchip-suspend/aov_mode").strip()
        res["dmesg"]=run("dmesg | grep -iE 'xhci|xHC error|suspend entry|suspend exit|Resume cause|mipi-csi2|stream off|stream on' | tail -20", timeout=8.0)
        ring=core.read_mcu_ring(transport, last=200)
        res["header"]=ring.get("header")
        es=sorted(ring.get("entries",[]), key=lambda e:e.get("seq",0))
        if head0 is not None:
            es=[e for e in es if (e.get("seq") or 0) >= head0]
        res["entries_count"]=len(es)
        st={}
        for e in es:
            s=e.get("state")
            st[s]=st.get(s,0)+1
        res["states"]=st
        res["entries"]=es[-15:]
        motion=[e for e in es if e.get("state")==4 and e.get("motion")]
        res["motion_entries"]=motion[-3:]
except Exception as e:
    res["error"]=repr(e)
finally:
    cmds = ["echo 0 > /sys/class/rtc/rtc0/wakealarm",
            "devmem 0x1001c0c 32 0",
            "echo xhci-hcd.0.auto > /sys/bus/platform/drivers/xhci-hcd/bind"]
    if not args.keep_mode:
        cmds += ["echo 0 > /sys/devices/platform/rockchip-suspend/keep_media_suspend",
                 "echo proxy > /sys/devices/platform/rockchip-suspend/aov_mode",
                 "echo 0 > /sys/devices/platform/rockchip-suspend/aov_wakeproxy"]
    for cmd in cmds:
        try: run(cmd,timeout=4.0)
        except Exception: pass
try:
    (out / "run.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
except Exception:
    pass
print(json.dumps({k:v for k,v in res.items() if k not in ("entries","motion_entries")}, ensure_ascii=False, indent=1))
print("artifact:", out)
print("motion entries:", res.get("motion_entries"))
print("tail entries:")
for e in res.get("entries") or []:
    print({k:e.get(k) for k in ("seq","tick","state","motion","streak","lodif","hidif")})
