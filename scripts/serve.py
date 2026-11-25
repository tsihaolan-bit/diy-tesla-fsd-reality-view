#!/usr/bin/env python3
"""Tiny video viewer for the results: serves out/all with HTTP Range (Safari/iPhone needs it) and an index page.
   python3 scripts/serve.py [--port 8799] [--dir out/all]"""
import argparse
import html
import os
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

SCENES = {          "av2-182ba3f7": "Argoverse 2 · Miami downtown · 7 cameras @ 20 Hz",
          "av2-04994d08": "Argoverse 2 · Pittsburgh · 7 cameras @ 20 Hz",
          "av2-0b5142c1": "Argoverse 2 · Washington DC · held out from the diffusion fine-tune (test scene)",
          "av2-0b86f508": "Argoverse 2 · Miami · 7 cameras @ 20 Hz",
          "dashcam_downtown_la_55s": "LA dashcam · 1 camera (visual odometry)",
          "tesla_4cam_bella_vista_53s": "TeslaCam 4-cam grid · experimental"}
VIEWS = [("share3", "Share version, best quality: trained 3D map + checked vehicle models + fine-tuned Difix, 1080p"),
         ("ftcmp", "Diffusion fix: original Difix (left) vs fine-tuned on our own renders (right)"),
         ("share2", "Share version, fine-tuned Difix (camera feeds on top)"),
         ("share", "Share version (Tesla-style view + Difix, camera feeds on top)"), ("tesla_cmp", "Before / after 1-step diffusion (Difix)"), ("tesla_fix", "Tesla-style view + Difix"),
         ("tesla", "Tesla-style view (geometry only)"),
         ("chase_cmp", "Before / after 1-step diffusion (Difix)"), ("chase_fix", "Chase view + Difix"),
         ("chase", "Chase view (geometry only)"), ("orbit", "Orbit view"), ("top", "Top-down view")]


def page(directory):
    files = os.listdir(directory)
    out = []
    out.append('<h2>Live: real-time 3D + diffusion (GPU server)</h2><p><a class=btn href="/live/">Open live viewer</a> '
               '<span style="color:#9aa">orbit anywhere while the drive replays; the GPU renders and runs the '
               '1-step diffusion fix per frame. Works only while the RunPod GPU is on.</span></p>')
    refs = sorted(f for f in os.listdir(os.path.join(directory, "reference")) if f.endswith(".mp4")) \
        if os.path.isdir(os.path.join(directory, "reference")) else []
    if refs:
        out.append("<h2>Reference: Tesla FSD v15 Reality View (real footage)</h2>")
        for f in refs:
            out.append(f'<h3>{html.escape(f[:-4])}</h3><video src="reference/{f}" controls playsinline preload="metadata"></video>')
    for sc, label in SCENES.items():
        vids = [(f"reality_{sc}_{v}.mp4", lab) for v, lab in VIEWS if f"reality_{sc}_{v}.mp4" in files]
        w3 = os.path.isfile(os.path.join(directory, "web3d", sc, "timeline.json"))
        gs = os.path.isfile(os.path.join(directory, "web3d", sc + "-gs", "timeline.json"))
        if not vids and not w3 and not gs:
            continue
        out.append(f"<h2>{html.escape(label)}</h2>")
        if gs:
            out.append(f'<p><a class=btn href="viewer3d.html?d=web3d/{sc}-gs">Open 3D in the browser: trained splats '
                       f'(3DGS + diffusion distilled, drag to orbit)</a></p>')
        if w3:
            out.append(f'<p><a class=btn href="viewer3d.html?d=web3d/{sc}">Open 3D in the browser'
                       f'{" (older: fused splats only)" if gs else " (Gaussian splats, drag to orbit)"}</a></p>')
        for f, lab in vids:
            out.append(f'<h3>{html.escape(lab)}</h3><video src="{f}" controls playsinline preload="metadata"></video>')
    return "".join(out)


LIVE_PORT = int(os.environ.get("RV_LIVE_PORT", "8800"))


class H(SimpleHTTPRequestHandler):
    def proxy_live(self):
        """/live/... -> 127.0.0.1:LIVE_PORT (the GPU pod's streaming server through an SSH tunnel). Plain socket relay,
        so WebSocket upgrades pass through; non-upgrade requests ask upstream to close after one response."""
        import select
        import socket
        try:
            up = socket.create_connection(("127.0.0.1", LIVE_PORT), timeout=5)
        except OSError:
            self.send_error(502, "live server is not running (GPU pod off)")
            return
        upgrade = "upgrade" in self.headers.get("Connection", "").lower()
        path = self.path[len("/live"):] or "/"
        hdr = [f"{self.command} {path} HTTP/1.1"]
        for k, v in self.headers.items():
            if k.lower() == "connection" and not upgrade:
                continue
            hdr.append(f"{k}: {v}")
        if not upgrade:
            hdr.append("Connection: close")
        up.sendall(("\r\n".join(hdr) + "\r\n\r\n").encode())
        conn = self.connection
        up.settimeout(None)
        try:
            while True:
                # TLS: bytes already decrypted inside the SSL object do not wake select(), so check pending() first
                pend = [conn] if getattr(conn, "pending", None) and conn.pending() else []
                r = pend or select.select([conn, up], [], [], 300)[0]
                if not r:
                    break
                for sk in r:
                    data = sk.recv(1 << 16)
                    if not data:
                        raise EOFError
                    (up if sk is conn else conn).sendall(data)
        except (EOFError, OSError):
            pass
        finally:
            up.close()
            self.close_connection = True

    def do_GET(self):
        if self.path == "/live":
            self.send_response(301)
            self.send_header("Location", "/live/")
            self.end_headers()
            return
        if self.path.startswith("/live/"):
            return self.proxy_live()
        if self.path in ("/", "/index.html"):
            items = page(self.directory)
            body = (f'<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">'
                    f'<title>DIY Tesla FSD Reality View</title><style>a{{color:#6ab0ff}}body{{background:#111;color:#eee;font:15px system-ui;margin:0 auto;'
                    f'max-width:1100px;padding:16px}}video{{width:100%;border-radius:8px;background:#000}}h2{{font-size:18px;margin:34px 0 6px}}'
                    f'h3{{font-size:14px;color:#aab;margin:16px 0 6px;font-weight:500}}.btn{{display:inline-block;'
                    f'background:#2f86ff;color:#fff;padding:7px 12px;border-radius:6px;text-decoration:none}}</style><h1>DIY FSD v15 Reality View</h1>'
                    f'<p>Depth Pro 2-S metric depth → 3D world (live depth meshes + coloured point memory) → any camera; '
                    f'optional 1-step diffusion clean-up (NVIDIA Difix). Rendered on an RTX PRO 6000 (RunPod).</p>'
                    f'{items}').encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        path = self.translate_path(self.path)
        rng = self.headers.get("Range")
        if not rng or not os.path.isfile(path):
            return super().do_GET()
        size = os.path.getsize(path)
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        start = int(m.group(1)) if m and m.group(1) else 0
        end = int(m.group(2)) if m and m.group(2) else size - 1
        if m and not m.group(1) and m.group(2):
            start, end = size - int(m.group(2)), size - 1
        end = min(end, size - 1)
        if start > end:
            self.send_error(416)
            return
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--dir", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "all"))
    ap.add_argument("--https-port", type=int, default=0, help="also serve HTTPS here (secure context for WebCodecs)")
    ap.add_argument("--cert", default=os.path.expanduser("~/.config/realityview/ts.crt"))
    ap.add_argument("--key", default=os.path.expanduser("~/.config/realityview/ts.key"))
    a = ap.parse_args()
    mk = lambda *x, **k: H(*x, directory=a.dir, **k)
    if a.https_port and os.path.exists(a.cert):          # tailnet certificate (tailscale cert), TLS ends here
        import ssl
        import threading
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(a.cert, a.key)
        hs = ThreadingHTTPServer(("127.0.0.1", a.https_port), mk)
        hs.socket = ctx.wrap_socket(hs.socket, server_side=True)
        threading.Thread(target=hs.serve_forever, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", a.port), mk).serve_forever()
