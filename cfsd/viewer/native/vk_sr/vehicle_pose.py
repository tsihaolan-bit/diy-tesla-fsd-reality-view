"""Per-exposure rigid boxes for reprojecting only the visible vehicle layer.

Author tracks take precedence. Unlabelled independent SPZ layers use conservative
mutual component matches. An unmatched or ambiguous surface starts fresh on the GPU.
"""
import gzip
import math
import struct


def native_box(track_id, x, y, z, yaw, length, width, height):
    # Source FLU -> Viewer Y-up. The incoming z is the bottom of the box.
    return [track_id, x, z + height/2, -y, yaw, length/2, height/2, width/2]


def author_boxes(tracks, count):
    if len(tracks["frames"]) != count:
        raise ValueError("vehicle tracks and exposure count differ")
    by_id = {t["id"]: t for t in tracks["tracks"]}
    if len(by_id) != len(tracks["tracks"]):
        raise ValueError("duplicate track identity")
    result = []
    for frame in tracks["frames"]:
        boxes = []
        for tid, x, y, z, yaw in frame:
            tr = by_id[tid]
            l, w, h = tracks["types"][tr["type"]][:3]
            scale = tr["scale"]
            boxes.append(native_box(tid + 1, x,y,z,yaw,l*scale*tr["stretch"],w*scale,h*scale))
        if len({box[0] for box in boxes}) != len(boxes):
            raise ValueError("duplicate vehicle in one exposure")
        result.append(boxes)
    return result


def observations(path):
    # Original web exporter writes degree-zero, signed 24-bit planar SPZ v2.
    with gzip.open(path, "rb") as stream:
        magic, ver, n, _, frac, _, _ = struct.unpack("<IIIBBBB", stream.read(16))
        if (magic, ver) != (0x5053474e, 2):
            return []
        positions = stream.read(9*n)
    if len(positions) != 9*n:
        raise ValueError(f"truncated SPZ positions: {path}")
    cells = {}
    scale = 2.0 ** -frac
    for i in range(0, n, max(1, n//50000)):
        off = 9*i
        p = tuple(int.from_bytes(positions[k:k+3], "little", signed=True) * scale for k in (off,off+3,off+6))
        cells.setdefault((math.floor(p[0]/0.6), math.floor(p[1]/0.6)), []).append(p)
    live = {k for k, values in cells.items() if len(values) >= 2}
    result = []
    for first in sorted(live):
        if first not in live:
            continue
        todo = [first]
        live.remove(first)
        points = []
        while todo:
            x,y = todo.pop()
            points.extend(cells[x,y])
            for dx,dy in ((0,1),(0,-1),(1,0),(-1,0),(1,1),(-1,-1),(1,-1),(-1,1)):
                k = x+dx,y+dy
                if k in live:
                    live.remove(k)
                    todo.append(k)
        if len(points)<16:
            continue
        x = sum(p[0] for p in points)/len(points)
        y = sum(p[1] for p in points)/len(points)
        xx = sum((p[0]-x)**2 for p in points)
        yy = sum((p[1]-y)**2 for p in points)
        xy = sum((p[0]-x)*(p[1]-y) for p in points)
        yaw = 0.5*math.atan2(2*xy, xx-yy)
        c,s = math.cos(yaw),math.sin(yaw)
        local = [((px-x)*c + (py-y)*s, -(px-x)*s + (py-y)*c, pz) for px, py, pz in points]
        axes = [sorted(axis) for axis in zip(*local)]
        trim=len(points)//50
        (u,U),(v,V),(z,Z)=[(a[trim],a[-1-trim]) for a in axes]
        l,w,h=U-u,V-v,Z-z
        if not (1.1<l<16 and 0.3<w<4.6 and 0.35<h<4.8 and l>1.15*w):
            continue
        a,b=(u+U)/2,(v+V)/2
        result.append(native_box(0,x+c*a-s*b,y+s*a+c*b,z,yaw,l,w,h))
    return result


def match(current, previous, dt, next_id):
    # Competing candidates are deliberately left unassociated.
    costs = []
    for i,a in enumerate(current):
        for j,b in enumerate(previous):
            dist = math.hypot(a[1]-b[1],a[3]-b[3])
            yaw = math.remainder(a[4]-b[4], math.pi)
            shape = abs(a[5]-b[5])+abs(a[7]-b[7])
            if dist <= min(5,0.8+25*dt) and abs(a[2]-b[2])<1.0 and abs(yaw)<0.55 and shape<1.4:
                costs.append((dist+shape+abs(yaw),i,j))
    for i,a in enumerate(current):
        options = sorted(k for k in costs if k[1]==i)
        if options:
            best,_,j=options[0]
            rivals=sorted(k for k in costs if k[2]==j)
            if rivals[0][1]==i and all(len(v)==1 or v[1][0]-best>0.65 for v in (options,rivals)):
                a[0]=previous[j][0]
                a[4]=previous[j][4]+math.remainder(a[4]-previous[j][4], math.pi)
        if not a[0]:
            a[0]=next_id
            next_id+=1
    return next_id


def add_motion(project, root, tracks=None, track_source=None):
    keys=project["diyReplay"]
    if tracks is not None:
        rows=author_boxes(tracks, len(keys))
        source=track_source or "author-tracks"
    else:
        files={s["id"]:root/s["path"] for s in project["splatSets"]}
        rows=[]
        previous=[]
        previous_layer=None
        previous_time=keys[0]["t"]
        next_id=1
        for key in keys:
            layer=key["layer"]
            if layer != previous_layer:
                boxes=observations(files[layer]) if layer else []
                next_id=match(boxes,previous,key["t"]-previous_time,next_id)
                previous=boxes
                previous_layer=layer
                previous_time=key["t"]
            rows.append(previous)
        source="spz-component-estimates"
    for key,boxes in zip(keys,rows):
        key["boxes"]=boxes if key["layer"] else []
    project["diyMotion"]={"version":1,"source":source}
