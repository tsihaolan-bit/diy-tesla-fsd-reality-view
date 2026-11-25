"""Measure the streaming server: connect, run N frames with fix on, then off, print fps."""
import asyncio, json, sys, time
import aiohttp

async def main(url, n=60):
    async with aiohttp.ClientSession() as s, s.ws_connect(url, max_msg_size=1 << 24) as ws:
        hello = json.loads((await ws.receive()).data)
        print("scenes", [x["name"] for x in hello["scenes"]], "difix", hello["difix"])
        for fix in (True, False):
            await ws.send_str(json.dumps({"fix": fix}))
            k, t0, ms, fx, size = 0, None, [], [], 0
            while k < n:
                m = await ws.receive()
                if m.type == aiohttp.WSMsgType.TEXT:
                    d = json.loads(m.data)
                    if d.get("type") == "frame":
                        ms.append(d["ms"]); fx.append(d["fix_ms"])
                else:
                    size += len(m.data); k += 1
                    if k == 10: t0 = time.time()
            fps = (n - 10) / (time.time() - t0)
            print(f"fix={fix}: {fps:.1f} fps, server {sorted(ms)[len(ms)//2]:.0f} ms, diffusion {sorted(fx)[len(fx)//2]:.0f} ms, "
                  f"jpeg {size / n / 1e3:.0f} KB")

asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8800/ws"))
