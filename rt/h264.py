"""Live H.264 for the stream: NVENC through an ffmpeg subprocess, fragmented MP4 out (one moof+mdat per frame).
The browser plays it with WebCodecs (secure pages) or Media Source Extensions (plain http). ~10 Mbit/s instead of
~50 for JPEG at 1280x720, 50-60 fps."""
import queue
import struct
import subprocess
import threading
import time


def rgb_to_i420(img):
    """(H, W, 3) float 0..1 RGB -> flat uint8 I420 (BT.601 limited range), H and W even."""
    import torch
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    y = 16 + 219 * (0.299 * r + 0.587 * g + 0.114 * b)
    rs, gs, bs = (torch.nn.functional.avg_pool2d(c[None, None], 2)[0, 0] for c in (r, g, b))
    u = 128 + 224 * (-0.168736 * rs - 0.331264 * gs + 0.5 * bs)
    v = 128 + 224 * (0.5 * rs - 0.418688 * gs - 0.081312 * bs)
    return torch.cat([y.reshape(-1), u.reshape(-1), v.reshape(-1)]).round().clamp(0, 255).byte()


class H264Stream:
    def __init__(self, W, H, fps=30, bitrate="8M", gop=30):
        self.W, self.H = W, H
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{W}x{H}",
               "-use_wallclock_as_timestamps", "1", "-i", "-", "-c:v", "h264_nvenc", "-preset", "p1", "-tune", "ull",
               "-zerolatency", "1", "-delay", "0", "-rc", "cbr", "-b:v", bitrate, "-maxrate", bitrate, "-bufsize", bitrate, "-g", str(gop),
               "-bf", "0", "-pix_fmt", "yuv420p", "-profile:v", "high", "-fps_mode", "passthrough", "-f", "mp4",
               "-movflags", "empty_moov+default_base_moof+frag_every_frame", "-flush_packets", "1", "-"]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.init = None
        self.init_ready = threading.Event()
        self.q = queue.Queue()
        self.wq = queue.Queue(maxsize=2)                 # frames to write: the render loop never waits for ffmpeg
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._write, daemon=True).start()

    def _write(self):
        while True:
            b = self.wq.get()
            if b is None:
                return
            try:
                self.p.stdin.write(b)
            except (BrokenPipeError, ValueError, OSError):
                return

    def _box(self):
        hdr = self._exact(8)
        size, typ = struct.unpack(">I4s", hdr)
        if size == 1:
            ext = self._exact(8)
            size = struct.unpack(">Q", ext)[0]
            hdr += ext
        return typ.decode("latin1"), hdr + self._exact(size - len(hdr))

    def _exact(self, n):
        b = b""
        while len(b) < n:
            c = self.p.stdout.read(n - len(b))
            if not c:
                raise EOFError
            b += c
        return b

    def _read(self):
        try:
            init, moof = b"", None
            while True:
                typ, box = self._box()
                if typ in ("ftyp", "moov"):
                    init += box
                    if typ == "moov":
                        self.init = init
                        self.init_ready.set()
                elif typ == "moof":
                    moof = box
                elif typ == "mdat" and moof is not None:
                    self.q.put((moof + box, time.time()))
                    moof = None
        except (EOFError, ValueError, OSError):
            self.q.put(None)

    def push(self, frame):
        """frame: (H, W, 3) float 0..1 CUDA tensor (converted to I420 on the GPU) or a uint8 RGB numpy array."""
        if hasattr(frame, "is_cuda"):
            b = rgb_to_i420(frame).cpu().numpy().tobytes()
        else:
            import numpy as np
            import torch
            b = rgb_to_i420(torch.from_numpy(np.ascontiguousarray(frame)).float() / 255).numpy().tobytes()
        try:
            self.wq.put_nowait(b)
        except queue.Full:                               # encoder behind: drop this frame
            pass

    def pop(self, timeout=0.05):
        """Next encoded frame (bytes) or None."""
        try:
            it = self.q.get(timeout=timeout)
        except queue.Empty:
            return None
        return None if it is None else it[0]

    def close(self):
        self.wq.put(None)
        try:
            self.p.stdin.close()
        except OSError:
            pass
        self.p.kill()


if __name__ == "__main__":                       # self-test: latency per frame and sizes
    import numpy as np
    s = H264Stream(1280, 720)
    lat, sizes, lag = [], [], []
    img = np.zeros((720, 1280, 3), np.uint8)
    pushed = got = 0
    for k in range(120):
        img[:] = (k * 2) % 255
        img[100:300, (k * 8) % 1000:(k * 8) % 1000 + 200] = 255
        t0 = time.time()
        s.push(img)
        pushed += 1
        out = s.pop(timeout=0.1)
        while out is not None:
            got += 1
            sizes.append(len(out))
            out = s.pop(timeout=0.0005)
        lat.append((time.time() - t0) * 1e3)
        lag.append(pushed - got)
        time.sleep(1 / 60)
    print("frames in flight (median, max of last 60):", int(np.median(lag[60:])), max(lag[60:]))
    print("init", len(s.init or b""), "bytes; first frame", sizes[0], "B; latency ms median", np.median(lat[5:]).round(2),
          "p95", np.percentile(lat[5:], 95).round(2), "; sizes median", int(np.median(sizes[5:])))
    s.close()
