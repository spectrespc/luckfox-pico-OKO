#!/usr/bin/env python3
"""Live VENC reconfiguration check for divinus.

The script keeps one RTSP decoder session open (PyAV) and changes encoder
parameters through the HTTP API while it runs.  It checks that the session is
not recreated, that decoding stays clean, that an IDR arrives, and that the
new GOP/FPS/bitrate (and, in `res` mode, the new picture size) is visible in
the stream.

Examples:
    bench/run.sh live_video_check.py --mode rc
    bench/run.sh live_video_check.py --mode rc --cycles 100
    bench/run.sh live_video_check.py --mode res --cycles 1

Exit codes: 0 - all checks passed; 1 - a check failed; 2 - the stream or the
API could not be measured (no frames / API unreachable).

The HTTP `bitrate` value is in kbit/s, exactly like `/api/mp4` and the YAML.
"""
import argparse
import base64
import json
import os
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import av

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "output" / "bench" / "live"


class Result:
    def __init__(self):
        self.ok = True
        self.measured = False
        self.failures = []
        self.warnings = []
        self.checks = 0

    def fail(self, text):
        self.ok = False
        self.failures.append(text)
        print(f"FAIL {text}", file=sys.stderr)

    def warn(self, text):
        self.warnings.append(text)
        print(f"warning: {text}", file=sys.stderr)

    def check(self, condition, text):
        self.checks += 1
        if not condition:
            self.fail(text)
        return condition


RESULT = Result()


def api(host, path, method="GET", timeout=6, user=None, password=None):
    url = f"http://{host}{path}"
    request = urllib.request.Request(url, method=method,
        data=b"" if method == "POST" else None)
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    request.add_header("Authorization", "Basic " + token)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode())
        except Exception:  # noqa: BLE001
            body = {"error": str(exc)}
        return exc.code, body
    except Exception as exc:  # noqa: BLE001
        return 0, {"error": str(exc)}


def status(host, user, password):
    code, body = api(host, "/api/status", user=user, password=password)
    if code != 200:
        return None
    return body


def identity(host, user, password):
    body = status(host, user, password)
    if not body:
        return None
    return {"pid": body.get("pid"), "start_ticks": body.get("start_ticks"),
            "app_start_ms": body.get("app_start_ms")}


def same_identity(a, b):
    return a is not None and b is not None and \
        a.get("pid") == b.get("pid") and \
        a.get("start_ticks") == b.get("start_ticks") and \
        a.get("app_start_ms") == b.get("app_start_ms")


class Decoder:
    """One long-lived RTSP session; never reconnects on its own."""

    def __init__(self, url, label):
        self.url = url
        self.label = label
        self.lock = threading.Lock()
        self.records = []       # one entry per decoded frame
        self.packets = []       # (arrival, bytes, keyframe, pts)
        self.errors = []
        self.connected = False
        self.ended = False
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.container = None
        self.started = time.monotonic()

    def start(self):
        self.thread.start()

    def _run(self):
        try:
            self.container = av.open(self.url, timeout=10)
            stream = self.container.streams.video[0]
            self.connected = True
            for packet in self.container.demux(stream):
                if self.stop_event.is_set():
                    break
                if packet.size == 0:
                    continue
                now = time.monotonic()
                pts = None
                if packet.pts is not None and packet.time_base is not None:
                    pts = float(packet.pts * packet.time_base)
                key = bool(packet.is_keyframe)
                with self.lock:
                    self.packets.append((now, packet.size, key, pts))
                try:
                    frames = packet.decode()
                except Exception as exc:  # noqa: BLE001
                    with self.lock:
                        self.errors.append(f"{now:.3f}: {exc}")
                    continue
                for frame in frames:
                    with self.lock:
                        self.records.append({
                            "t": now,
                            "pts": float(frame.time) if frame.time is not None else None,
                            "key": bool(frame.key_frame),
                            "w": frame.width,
                            "h": frame.height,
                        })
        except Exception as exc:  # noqa: BLE001
            if not self.stop_event.is_set():
                with self.lock:
                    self.errors.append(f"session: {exc}")
        finally:
            self.ended = True
            try:
                if self.container:
                    self.container.close()
            except Exception:  # noqa: BLE001
                pass

    def stop(self):
        # Closing the container from another thread races libav's demux loop
        # and segfaults; the decode thread owns the handle and closes it after
        # it sees the stop flag.  Packets arrive every frame interval, so the
        # loop notices the flag quickly.
        self.stop_event.set()
        self.thread.join(timeout=5)

    def snapshot(self):
        with self.lock:
            return len(self.records), len(self.packets), len(self.errors)

    def window(self, frame_from, packet_from, seconds):
        """Frame/packet samples newer than the given cursors, bounded by time."""
        with self.lock:
            records = list(self.records[frame_from:])
            packets = list(self.packets[packet_from:])
        if not records and not packets:
            return {"frames": [], "packets": []}
        end = max(records[-1]["t"] if records else 0,
                  packets[-1][0] if packets else 0)
        begin = end - seconds
        records = [r for r in records if r["t"] >= begin]
        packets = [p for p in packets if p[0] >= begin]
        return {"frames": records, "packets": packets}

    def wait_frame(self, timeout=15):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            count, _, _ = self.snapshot()
            if count:
                return True
            if self.ended and not self.connected:
                return False
            time.sleep(0.1)
        return False


def stats(window, expect_fps=None):
    frames = window["frames"]
    packets = window["packets"]
    out = {"frames": len(frames), "packets": len(packets), "kbps": 0.0,
           "fps": 0.0, "max_gap": None, "keyframes": 0, "gop_frames": None,
           "widths": sorted({f["w"] for f in frames}),
           "heights": sorted({f["h"] for f in frames})}
    if packets:
        duration = packets[-1][0] - packets[0][0]
        if duration > 0:
            out["kbps"] = round(sum(p[1] for p in packets) * 8 / 1000 / duration, 1)
    if frames:
        out["keyframes"] = sum(1 for f in frames if f["key"])
        if len(frames) > 1:
            out["fps"] = round((len(frames) - 1) /
                max(1e-6, frames[-1]["t"] - frames[0]["t"]), 1)
            gaps = [frames[i]["t"] - frames[i - 1]["t"]
                    for i in range(1, len(frames))]
            out["max_gap"] = round(max(gaps), 3)
        key_index = [i for i, f in enumerate(frames) if f["key"]]
        if len(key_index) >= 2:
            out["gop_frames"] = key_index[-1] - key_index[-2]
    if expect_fps:
        out["expected_fps"] = expect_fps
    return out


def request_stream(host, user, password, endpoint, query):
    return api(host, f"{endpoint}?{query}", method="POST",
        user=user, password=password)


def wait_identity_change(host, user, password, old, timeout=40):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = identity(host, user, password)
        if current and not same_identity(current, old):
            return current
        time.sleep(0.5)
    return identity(host, user, password)


MODE_NAMES = {0: "CBR", 1: "VBR", 2: "QP", 3: "ABR", 4: "AVBR"}


def mode_name(value):
    if isinstance(value, str):
        return value
    try:
        return MODE_NAMES.get(int(value), "CBR")
    except (TypeError, ValueError):
        return "CBR"


def jpeg_size(data):
    if not data or data[:2] != b"\xff\xd8":
        return None
    pos = 2
    while pos + 9 < len(data):
        if data[pos] != 0xFF:
            pos += 1
            continue
        marker = data[pos + 1]
        pos += 2
        if marker in (0xD8, 0xD9):
            continue
        if pos + 2 > len(data):
            break
        length = struct.unpack(">H", data[pos:pos + 2])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if pos + 7 <= len(data):
                height, width = struct.unpack(">HH", data[pos + 3:pos + 7])
                return width, height
            return None
        pos += length
    return None


class Checker:
    def __init__(self, args):
        self.args = args
        self.user = args.user
        self.password = args.password
        self.host = args.dut_host
        self.results = []

    def rc_step(self, decoder, endpoint, cursors, label, query, expect):
        before_id = identity(self.host, self.user, self.password)
        before_frames, before_packets = cursors
        code, body = request_stream(self.host, self.user, self.password,
            endpoint, query)
        applied = body.get("applied") if isinstance(body, dict) else None
        step = {"label": label, "query": query, "http": code,
                "applied": applied, "response": body}
        print(f"{label}: HTTP {code} applied={applied} {query}")
        RESULT.check(code == 200, f"{label}: HTTP {code}")
        RESULT.check(applied == "live", f"{label}: applied is {applied!r}, want 'live'")

        time.sleep(self.args.settle)
        # The IDR is requested right after SetChnAttr; give the encoder up to
        # one extra GOP (bounded) before declaring that no keyframe arrived.
        deadline = time.monotonic() + 3.0
        while True:
            frames, packets, _ = decoder.snapshot()
            window = decoder.window(before_frames, before_packets,
                                    self.args.settle + 1)
            if any(f["key"] for f in window["frames"]) or \
                time.monotonic() >= deadline:
                break
            time.sleep(0.25)
        measured = stats(window, expect.get("fps"))
        step["measured"] = measured
        after_id = identity(self.host, self.user, self.password)
        step["identity_before"] = before_id
        step["identity_after"] = after_id
        RESULT.check(same_identity(after_id, before_id),
            f"{label}: process identity changed (restart or SIGHUP)")
        RESULT.check(measured["frames"] > 0, f"{label}: no decoded frames")
        RESULT.check(not any(e for e in decoder.errors[-3:]),
            f"{label}: decoder errors {decoder.errors[-3:]}")
        if measured["max_gap"] is not None and expect.get("fps"):
            limit = 2.0 / expect["fps"] + 0.05
            RESULT.check(measured["max_gap"] <= limit,
                f"{label}: frame gap {measured['max_gap']} s > {limit:.3f} s")
        RESULT.check(measured["keyframes"] > 0, f"{label}: no keyframe after change")
        if expect.get("gop") and measured["gop_frames"] is not None:
            want = expect["gop"]
            ok = want * 0.5 <= measured["gop_frames"] <= want * 1.6 + 1
            RESULT.check(ok,
                f"{label}: GOP {measured['gop_frames']} frames, want ~{want}")
        if expect.get("fps") and measured["fps"]:
            want = expect["fps"]
            ok = abs(measured["fps"] - want) <= max(3.0, want * 0.35)
            RESULT.check(ok,
                f"{label}: decoded {measured['fps']} fps, want ~{want}")
        if expect.get("bitrate_kbps") and measured["kbps"]:
            want = expect["bitrate_kbps"]
            ok = measured["kbps"] <= max(want * 3.0, want + 500)
            RESULT.check(ok,
                f"{label}: measured {measured['kbps']} kbps vs target {want}")
        step["ok"] = RESULT.ok
        self.results.append(step)
        return step

    def run_rc(self, path, label, base, cycles):
        endpoint = "/api/mp4" if label == "main" else "/api/substream"
        url = self.rtsp_url(path)
        decoder = Decoder(url, label)
        decoder.start()
        if not decoder.wait_frame(self.args.open_timeout):
            RESULT.fail(f"{label}: RTSP session did not deliver a frame")
            decoder.stop()
            return None
        print(f"{label}: session open, first frame received")

        initial_frames, initial_packets, _ = decoder.snapshot()
        time.sleep(max(1.0, self.args.baseline))
        baseline = stats(decoder.window(initial_frames, initial_packets,
                                        self.args.baseline))
        print(f"{label}: baseline {baseline}")
        RESULT.measured = RESULT.measured or baseline["frames"] > 0

        gop_a = max(2, min(int(base.get("gop", 50)), 10))
        gop_b = int(base.get("gop", 50))
        fps_a = 15 if int(base.get("fps", 30)) > 15 else 30
        fps_b = int(base.get("fps", 30))
        bitrate_a = max(64, min(int(base.get("bitrate", 4096)) // 2, 2048))
        bitrate_b = int(base.get("bitrate", 4096))
        base_mode = mode_name(base.get("mode"))
        mode_a = "VBR" if base_mode == "CBR" else "CBR"
        mode_b = base_mode

        identity_start = identity(self.host, self.user, self.password)
        for cycle in range(1, cycles + 1):
            print(f"{label}: cycle {cycle}/{cycles}")
            cursors = decoder.snapshot()[:2]
            self.rc_step(decoder, endpoint, cursors, f"{label}.c{cycle}.bitrate",
                f"bitrate={bitrate_a}", {"bitrate_kbps": bitrate_a})
            cursors = decoder.snapshot()[:2]
            self.rc_step(decoder, endpoint, cursors, f"{label}.c{cycle}.gop",
                f"gop={gop_a}", {"gop": gop_a})
            cursors = decoder.snapshot()[:2]
            self.rc_step(decoder, endpoint, cursors, f"{label}.c{cycle}.mode",
                f"mode={mode_a}", {})
            cursors = decoder.snapshot()[:2]
            self.rc_step(decoder, endpoint, cursors, f"{label}.c{cycle}.fps",
                f"fps={fps_a}", {"fps": fps_a})
            if cycle % 10 == 0:
                current = identity(self.host, self.user, self.password)
                RESULT.check(same_identity(current, identity_start),
                    f"{label}: identity drift at cycle {cycle}")

        for key, value in (("bitrate", bitrate_b), ("gop", gop_b),
                           ("mode", mode_b), ("fps", fps_b)):
            cursors = decoder.snapshot()[:2]
            self.rc_step(decoder, endpoint, cursors, f"{label}.restore.{key}",
                f"{key}={value}", {})
        decoder.stop()
        if decoder.errors:
            RESULT.warn(f"{label}: decoder errors: {decoder.errors[-5:]}")
        return decoder

    def rtsp_url(self, path):
        return (f"rtsp://{self.args.rtsp_user}:{self.args.rtsp_password}"
                f"@{self.host}:{self.args.rtsp_port}{path}")

    def ensure_substream(self):
        code, body = api(self.host, "/api/substream", user=self.user,
            password=self.password)
        if code != 200:
            RESULT.warn(f"substream: GET failed with HTTP {code}")
            return None
        was_enabled = bool(body.get("enable"))
        if not was_enabled:
            before = identity(self.host, self.user, self.password)
            code, body = api(self.host, "/api/substream?enable=true",
                method="POST", user=self.user, password=self.password)
            print(f"substream: enable HTTP {code} applied={body.get('applied')}")
            RESULT.check(code == 200, f"substream enable: HTTP {code}")
            after = wait_identity_change(self.host, self.user, self.password,
                before)
            print("substream: application restarted to create the channel")
            RESULT.check(after and before and after != before,
                "substream enable did not restart the application")
            # The API needs a moment to rebuild the media pipeline.
            time.sleep(self.args.restart_wait)
        return was_enabled

    def run(self):
        code, mp4 = api(self.host, "/api/mp4", user=self.user,
            password=self.password)
        if code != 200:
            RESULT.fail(f"/api/mp4 is not reachable (HTTP {code})")
            return
        print(f"mp4: {json.dumps(mp4, sort_keys=True)}")

        substream_was_enabled = None
        if self.args.mode in ("rc", "all") and not self.args.no_substream:
            substream_was_enabled = self.ensure_substream()

        if self.args.mode in ("rc", "all"):
            self.run_rc("/live/0", "main", mp4, self.args.cycles)
            if substream_was_enabled is not None:
                code, sub = api(self.host, "/api/substream", user=self.user,
                    password=self.password)
                if code == 200 and sub.get("enable"):
                    self.run_rc("/live/1", "sub", sub, self.args.cycles)
                else:
                    RESULT.warn("substream: not enabled, sub RC skipped")

        if self.args.mode in ("res", "all"):
            self.run_res(mp4)

        if substream_was_enabled is False:
            code, body = api(self.host, "/api/substream?enable=false",
                method="POST", user=self.user, password=self.password)
            print(f"substream: restore disable HTTP {code} applied={body.get('applied')}")

    def run_res(self, mp4):
        url = self.rtsp_url("/live/0")
        decoder = Decoder(url, "res")
        decoder.start()
        if not decoder.wait_frame(self.args.open_timeout):
            RESULT.fail("res: RTSP session did not deliver a frame")
            decoder.stop()
            return
        start_width = int(mp4.get("width", 1920))
        start_height = int(mp4.get("height", 1080))
        chain = self.args.res_chain
        if not chain:
            chain = [start_width, start_height]
            for width, height in ((1280, 720), (640, 360)):
                if width <= start_width and height <= start_height:
                    chain.extend((width, height))
            chain.extend((start_width, start_height))

        identity_start = identity(self.host, self.user, self.password)
        _code, jpeg = api(self.host, "/api/jpeg", user=self.user,
            password=self.password)
        jpeg_size_expected = (jpeg.get("width"), jpeg.get("height")) \
            if isinstance(jpeg, dict) else None
        pairs = [(chain[i], chain[i + 1]) for i in range(0, len(chain) - 1, 2)]
        current = (start_width, start_height)
        for cycle in range(1, self.args.cycles + 1):
            for width, height in pairs:
                if (width, height) == current:
                    continue
                frames_before, packets_before, _ = decoder.snapshot()
                code, body = request_stream(self.host, self.user, self.password,
                    "/api/mp4", f"width={width}&height={height}")
                applied = body.get("applied") if isinstance(body, dict) else None
                print(f"res.c{cycle}: {width}x{height} HTTP {code} "
                      f"applied={applied}")
                RESULT.check(code == 200, f"res {width}x{height}: HTTP {code}")
                RESULT.check(applied in ("live-resize", "live"),
                    f"res {width}x{height}: applied is {applied!r}")
                time.sleep(self.args.settle)
                window = decoder.window(frames_before, packets_before,
                                        self.args.settle + 1)
                measured = stats(window, int(mp4.get("fps", 30)))
                RESULT.measured = RESULT.measured or measured["frames"] > 0
                sizes = list(zip(measured["widths"], measured["heights"]))
                RESULT.check((width, height) in sizes,
                    f"res {width}x{height}: decoded sizes {sizes}")
                RESULT.check(not any(e for e in decoder.errors[-3:]),
                    f"res {width}x{height}: decoder errors {decoder.errors[-3:]}")
                if measured["max_gap"] is not None:
                    RESULT.check(measured["max_gap"] <= 1.0,
                        f"res {width}x{height}: gap {measured['max_gap']} s")
                RESULT.check(same_identity(
                    identity(self.host, self.user, self.password),
                    identity_start),
                    f"res {width}x{height}: application restarted")
                self.results.append({"label": f"res.c{cycle}",
                    "query": f"width={width}&height={height}",
                    "http": code, "applied": applied, "measured": measured})
                if applied in ("live-resize", "live"):
                    current = (width, height)
                if self.args.image_check:
                    try:
                        request = urllib.request.Request(
                            f"http://{self.host}/image.jpg")
                        token = base64.b64encode(
                            f"{self.user}:{self.password}".encode()).decode()
                        request.add_header("Authorization", "Basic " + token)
                        with urllib.request.urlopen(request, timeout=10) as resp:
                            size = jpeg_size(resp.read())
                        RESULT.check(size == jpeg_size_expected,
                            f"res {width}x{height}: /image.jpg is {size}, "
                            f"JPEG config is {jpeg_size_expected}")
                    except Exception as exc:  # noqa: BLE001
                        RESULT.warn(f"res {width}x{height}: /image.jpg: {exc}")
        decoder.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=("rc", "res", "all"), default="rc")
    parser.add_argument("--dut-host", default=os.environ.get("OKO_DUT_HOST",
        "192.168.99.188"))
    parser.add_argument("--user", default=os.environ.get("OKO_RTSP_USER", "admin"))
    parser.add_argument("--password", default=os.environ.get("OKO_DUT_PASSWORD",
        "oko-change-me"))
    parser.add_argument("--rtsp-user", default=os.environ.get("OKO_RTSP_USER", "admin"))
    parser.add_argument("--rtsp-password", default=os.environ.get("OKO_RTSP_PASS",
        "oko-change-me"))
    parser.add_argument("--rtsp-port", type=int, default=554)
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--baseline", type=float, default=5.0)
    parser.add_argument("--settle", type=float, default=2.0,
        help="seconds to wait after each live change")
    parser.add_argument("--open-timeout", type=float, default=15.0)
    parser.add_argument("--restart-wait", type=float, default=8.0,
        help="wait after the substream enable restart")
    parser.add_argument("--no-substream", action="store_true",
        help="test only /live/0")
    parser.add_argument("--image-check", action="store_true",
        help="also check that /image.jpg follows a live resize")
    parser.add_argument("--res-chain", type=int, nargs="+", default=None,
        help="flat width height pairs for res mode")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out) if args.out else DEFAULT_OUT / f"{stamp}-{args.mode}"
    out_dir.mkdir(parents=True, exist_ok=True)

    checker = Checker(args)
    try:
        checker.run()
    except KeyboardInterrupt:
        RESULT.fail("interrupted")
    finally:
        report = {"stamp": stamp, "mode": args.mode, "dut": args.dut_host,
                  "ok": RESULT.ok, "measured": RESULT.measured,
                  "checks": RESULT.checks, "failures": RESULT.failures,
                  "warnings": RESULT.warnings, "steps": checker.results}
        (out_dir / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False))
        print(f"artifacts: {out_dir}")
        print(f"checks: {RESULT.checks}, failures: {len(RESULT.failures)}, "
              f"warnings: {len(RESULT.warnings)}")

    if not RESULT.ok:
        return 1
    if not RESULT.measured:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())