#!/usr/bin/env python3
"""Manual alwayson cycle prepared for a future real-motion gesture.

Uses divinus with sleep disabled, loads meta in real-MD mode (0), unbinds
xhci-hcd, arms the RTC fallback and writes "mem" after --pre-sleep seconds.
After wake it measures API/JPEG/RTSP, starts recording and measures the
first SD write, and decodes the MCU ring for state=4/motion=1.  No gesture is
injected by the script.
"""
import argparse, base64, json, socket, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
import isp3a_check as core
import ina_log

PROBE="/tmp/oko-mc-probe"; STOP="/tmp/oko-mc-stop"; BEFORE="/tmp/oko-mc-before"; WATCH="/tmp/oko-mc-watch.sh"
REC="/mnt/sdcard/recordings"
WATCH_SRC=r'''#!/bin/sh
OUT=%s; STOP=%s; BEFORE=%s; DIR=%s
rm -f "$OUT" "$STOP" "$BEFORE"
prev=$(cut -d' ' -f1 /proc/uptime)
echo "start $prev" > "$OUT"
resume=""; first=""
while [ ! -f "$STOP" ]; do
  now=$(cut -d' ' -f1 /proc/uptime)
  if [ -z "$resume" ] && awk -v a="$now" -v b="$prev" 'BEGIN{exit !((a-b)>0.3)}'; then
    echo "resume $now" >> "$OUT"; : > "$BEFORE"
    for f in "$DIR"/recording_*.mp4; do [ -e "$f" ] && echo "$f $(wc -c < "$f" 2>/dev/null || echo 0)" >> "$BEFORE"; done
    resume=1
  fi
  if [ -n "$resume" ] && [ -z "$first" ]; then
    for f in "$DIR"/recording_*.mp4; do
      [ -e "$f" ] || continue
      sz=$(wc -c < "$f" 2>/dev/null || echo 0)
      base=$(grep "^$f " "$BEFORE" 2>/dev/null | tail -1 | cut -d' ' -f2)
      [ -n "$base" ] || base=0
      if [ "${sz:-0}" -gt "$base" ]; then echo "first $now $sz $f" >> "$OUT"; first=1; break; fi
    done
  fi
  prev=$now; sleep 0.05
done
''' % (PROBE, STOP, BEFORE, REC)

def run(cmd, t=10.0): return core.run_once("ssh", cmd, timeout=t)
def api_ok(): return core.http("/api/status", timeout=0.5)[0] == 200
def wait_api(t=20.0):
    dl=time.monotonic()+t
    while time.monotonic()<dl:
        if api_ok(): return True
        time.sleep(0.2)
    return False
def read_uptime(t):
    for _ in range(6):
        try: return float(run("cut -d' ' -f1 /proc/uptime", t=5.0).strip().split()[0])
        except Exception: time.sleep(0.3)
    raise RuntimeError("no uptime")

ap=argparse.ArgumentParser()
ap.add_argument("--pre-sleep", type=float, default=8.0)
ap.add_argument("--rtc", type=int, default=50)
ap.add_argument("--timeout", type=int, default=70)
ap.add_argument("--hz", type=float, default=5.0)
ap.add_argument("--out", default=str(ROOT / "output" / "bench" / "isp3a"))
ap.add_argument("--label", default="motion")
ap.add_argument("--host", default=core.HOST)
ap.add_argument("--transport", choices=("ssh","telnet"), default="ssh")
args=ap.parse_args()
core.HOST = args.host if hasattr(args, "host") else "192.168.99.188"
out=Path(args.out)/(time.strftime("%Y%m%d-%H%M%S")+"-mcu-"+args.label)
out.mkdir(parents=True, exist_ok=True)
res={"label":args.label,"pre_sleep":args.pre_sleep,"rtc":args.rtc}
ina=None
try:
    if not wait_api(10):
        run("cd /userdata; HOME=/oem PATH=/oem:/oem/bin:/oem/usr/bin:/oem/sbin:/oem/usr/sbin:/bin:/sbin:/usr/bin:/usr/sbin LD_LIBRARY_PATH=/oem/usr/lib:/oem/lib setsid /oem/usr/bin/divinus >/tmp/divinus.log 2>&1 </dev/null &")
        if not wait_api(25): raise RuntimeError("API not ready")
    run("sed -i '/^sleep:/,/^[a-z]/ s/^  enable: .*/  enable: false/' /userdata/divinus.yaml")
    # clean recordings and configure recording
    run("curl -s -m 3 -u admin:oko-change-me -X POST 'http://192.168.99.188/api/record?enable=false&stop=1' >/dev/null || true")
    time.sleep(0.5)
    run("mkdir -p %s; rm -f %s/recording_*.mp4; sync" % (REC, REC))
    # kernel flags
    run("echo 1 > /sys/devices/platform/rockchip-suspend/keep_media_suspend; "
        "echo alwayson > /sys/devices/platform/rockchip-suspend/aov_mode; "
        "echo 0 > /sys/devices/platform/rockchip-suspend/aov_alwayson_nomcu; "
        "echo 1 > /sys/devices/platform/rockchip-suspend/aov_wakeproxy; "
        "echo 60 > /sys/devices/platform/rockchip-suspend/aov_mcu_heartbeat_s")
    # load meta blob and configure MD mode 0, run_count 0, max -1, quiet 0
    run("dd if=/oem/usr/share/oko/meta.img of=/dev/mem bs=4096 seek=4096 count=96 conv=notrunc 2>&1 >/dev/null; sync")
    run("devmem 0x1001c0c 32 0; devmem 0x1001c10 32 0; devmem 0x1001c14 32 0xffffffff; devmem 0x1001c24 32 0")
    r0=core.read_mcu_ring("ssh",last=1); hd=r0.get("header") or {}
    head0=hd.get("head") if hd.get("magic")==0x4933414c and isinstance(hd.get("head"),int) and hd["head"]<100000 else None
    res["head0"]=head0
    # watcher
    payload=base64.b64encode(WATCH_SRC.encode()).decode()
    run("echo %s | base64 -d > %s; chmod +x %s; rm -f %s %s; setsid %s >/tmp/oko-mc-watch.log 2>&1 </dev/null &" % (payload,WATCH,WATCH,PROBE,STOP,WATCH))
    time.sleep(0.5)
    run("dmesg -n 8; dmesg -c >/dev/null; echo 0 > /sys/class/rtc/rtc0/wakealarm; echo +%d > /sys/class/rtc/rtc0/wakealarm" % args.rtc)
    res["wakealarm"]=run("cat /sys/class/rtc/rtc0/wakealarm").strip()
    run("echo xhci-hcd.0.auto > /sys/bus/platform/drivers/xhci-hcd/unbind 2>/dev/null || true")
    ina=ina_log.start_logging(hz=args.hz, channels=(3,), out=out/"ina.csv", summary_json=out/"ina.summary.json", label="awake", cookie_file=out/"bridge.cookie")
    ina.set_phase("awake")
    h0a=time.monotonic(); u0=read_uptime("ssh"); h0b=time.monotonic(); offset=(h0a+h0b)/2.0-u0
    res["offset"]=round(offset,3)
    res["pre_sleep_until"]=time.strftime("%H:%M:%S", time.localtime(time.time()+args.pre_sleep))
    print("READY: echo mem in %.0fs" % args.pre_sleep); sys.stdout.flush()
    time.sleep(args.pre_sleep)
    try: run("sync; echo mem > /sys/power/state", t=5)
    except Exception as e: res["mem_cmd"]=type(e).__name__
    down=core.wait_down(30.0)
    res["down"]=down is not None
    if down is None: raise RuntimeError("AP did not suspend")
    ina.set_phase("sleep")
    up=core.wait_up(args.timeout)
    res["up"]=up is not None
    if up is None: raise RuntimeError("no wake within timeout")
    ina.set_phase("wake")
    res["down_to_up_s"]=round(up-down,2)
    # services timings from up
    dl=time.monotonic()+15; t_api=t_jpeg=t_rtsp=None; api_status=[]
    while time.monotonic()<dl:
        now=time.monotonic()
        st,body=core.http("/api/status", timeout=0.5)
        if st==200:
            if t_api is None: t_api=now
        elif len(api_status)<5: api_status.append(st)
        if t_jpeg is None:
            st,body=core.http("/image.jpg", timeout=0.8)
            if st==200 and body[:2]==b"\xff\xd8": t_jpeg=time.monotonic()
        if t_rtsp is None:
            try:
                with socket.create_connection((core.HOST,554),timeout=0.15): t_rtsp=time.monotonic()
            except OSError: pass
        if t_api and t_jpeg and t_rtsp: break
        time.sleep(0.05)
    res.update({"api_s":None if t_api is None else round(t_api-up,3),
                "jpeg_s":None if t_jpeg is None else round(t_jpeg-up,3),
                "rtsp_s":None if t_rtsp is None else round(t_rtsp-up,3),
                "api_status_samples":api_status})
    if not wait_api(20): res["api_after"]=False
    rec_start_mono=time.monotonic()
    run("curl -s -m 3 -u admin:oko-change-me -X POST 'http://192.168.99.188/api/record?enable=true&continuous=true&start=1' >/dev/null || true")
    time.sleep(1.0)
    # probe
    probe=""; first_u=resume_u=None
    dl=time.monotonic()+15
    while time.monotonic()<dl:
        try: probe=run("cat %s 2>/dev/null || true" % PROBE, t=4.0)
        except Exception: probe=""
        for line in probe.splitlines():
            p=line.split()
            if p and p[0]=="resume" and len(p)>=2:
                try: resume_u=float(p[1])
                except ValueError: pass
            if p and p[0]=="first" and len(p)>=4:
                try: first_u=float(p[1])
                except ValueError: pass
        if first_u is not None: break
        time.sleep(0.3)
    res["probe"]=probe
    if resume_u is not None:
        rm=resume_u+offset; res["resume_ut"]=resume_u; res["resume_mono"]=round(rm,3)
        res["network_restore_s"]=round(up-rm,3)
        if first_u is not None:
            res["sd_s_from_resume"]=round(first_u-resume_u,3)
            first_mono=first_u+offset
            res["sd_s_after_record_start"]=round(first_mono-rec_start_mono,3)
    try:
        res["last_suspend"]=run("cat /sys/kernel/wakeup_reasons/last_suspend_time").strip()
        res["aov_state"]=run("cat /sys/devices/platform/rockchip-suspend/aov_state /sys/devices/platform/rockchip-suspend/aov_mode").strip()
        res["dmesg"]=run("dmesg | grep -iE 'xhci|xHC error|mmc1: Timeout|DTO timeout|pre recovery|I/O error' | tail -15", t=6.0)
        res["xhci_err"]=run("dmesg | grep -ic 'xHC error in resume' || true", t=5.0).strip()
        res["dmesg_aov"]=run("dmesg | grep OKO_AOV | tail -10", t=5.0)
    except Exception as e: res["dmesg_err"]=str(e)
    ring=core.read_mcu_ring("ssh", last=1024)
    hd=ring.get("header") or {}; res["ring_header"]=hd
    es=sorted(ring.get("entries",[]), key=lambda e:e.get("seq",0))
    if head0 is not None:
        es=[e for e in es if (e.get("seq") or 0) >= head0]
    st={}
    for e in es:
        s=e.get("state"); st[s]=st.get(s,0)+1
    res["ring_states"]=st
    # motion detect entries and RESUME
    motion=[e for e in es if e.get("state") in (3,4) and (e.get("motion") or 0)]
    res["motion_entries_count"]=len(motion)
    resumes=[e for e in es if e.get("state")==4]
    if resumes:
        re_=resumes[-1]; res["resume_entry"]=re_
        polls_before=[e for e in es if e.get("state")==3 and (e.get("seq") or 0) < (re_.get("seq") or 0) and (e.get("motion") or 0)]
        if polls_before:
            det=polls_before[-1]
            res["detect_entry"]=det
            res["detect_to_resume_ms"]= (re_.get("tick",0)-det.get("tick",0))
    res["entries_tail"]=es[-10:]
    try:
        summary=ina.stop(); ina=None; res["ina_summary"]=summary
    except Exception: pass
    res["motion_wake"]= ("alwayson_motion" in (res.get("aov_state") or ""))
    (out/"run.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(json.dumps({k:v for k,v in res.items() if k not in ("entries_tail","probe","dmesg")}, ensure_ascii=False, indent=1, default=str))
    print("artifact:", out)
    sys.exit(0 if res["motion_wake"] else 2)
except Exception as e:
    res["error"]=repr(e)
    try: (out/"run.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    except Exception: pass
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    sys.exit(1)
finally:
    if ina is not None:
        try: ina.stop()
        except Exception: pass
    cmds=["touch %s" % STOP,
          "curl -s -m 3 -u admin:oko-change-me -X POST 'http://192.168.99.188/api/record?enable=false&stop=1' >/dev/null || true",
          "echo 0 > /sys/class/rtc/rtc0/wakealarm",
          "devmem 0x1001c0c 32 0",
          "echo 0 > /sys/devices/platform/rockchip-suspend/keep_media_suspend",
          "echo proxy > /sys/devices/platform/rockchip-suspend/aov_mode",
          "echo 0 > /sys/devices/platform/rockchip-suspend/aov_wakeproxy",
          "echo xhci-hcd.0.auto > /sys/bus/platform/drivers/xhci-hcd/bind"]
    for c in cmds:
        try: run(c,t=4)
        except Exception: pass
