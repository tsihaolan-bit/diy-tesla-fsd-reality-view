"""Temporal stability of the live stream: mean |frame_t - frame_t-1| (0..255) over N frames, for each mode, with the
drive paused (pure flicker) and playing (motion + flicker). Usage: python rt/bench_flicker.py ws://127.0.0.1:8800/ws"""
import asyncio
import json
import sys

import aiohttp
import cv2
import numpy as np


async def grab(ws, n):
    frames, meta, werr = [], None, []
    while len(frames) < n:
        m = await ws.receive()
        if m.type == aiohttp.WSMsgType.TEXT:
            meta = json.loads(m.data)
            if meta.get("type") == "frame":
                werr.append(meta.get("werr", 0.0))
        elif m.type == aiohttp.WSMsgType.BINARY and meta and meta.get("type") == "frame":
            frames.append(cv2.imdecode(np.frombuffer(m.data, np.uint8), cv2.IMREAD_COLOR).astype(np.float32))
    return frames, werr


async def main(url, modes, n=90):
    async with aiohttp.ClientSession() as s, s.ws_connect(url, max_msg_size=1 << 24) as ws:
        await ws.receive()
        for playing in (True,):
            for name, cfg in modes:
                await ws.send_str(json.dumps({"t": 8.0, "playing": playing, "measure": True, **cfg}))
                await grab(ws, 30)                                     # settle
                f, we = await grab(ws, n)
                d = [np.abs(a - b).mean() for a, b in zip(f[1:], f[:-1])]
                we = np.array(we[2:])
                print(f"{'playing' if playing else 'paused '} {name:10s} frame diff {np.mean(d):5.2f} | warp error "
                      f"mean {we.mean():5.2f} p95 {np.percentile(we, 95):5.2f}")


modes = [("raw", {"fix": False}), ("keyframe", {"fix": True, "nf": False, "blend": False}),
         ("blend", {"fix": True, "nf": False, "blend": True, "nffill": False, "alpha": 0.1}),
         ("hybrid", {"fix": True, "nf": False, "blend": True, "nffill": True, "alpha": 0.1}),
         ("neural", {"fix": True, "nf": True, "nffill": False})]
if len(sys.argv) > 2:
    modes = [m for m in modes if m[0].split()[0] in sys.argv[2].split(",")]
asyncio.run(main(sys.argv[1], modes))
