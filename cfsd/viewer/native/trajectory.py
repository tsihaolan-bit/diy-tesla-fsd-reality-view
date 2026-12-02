"""Author viewer's Y-up orbit camera sampled from row-major ego poses, in metres."""
from bisect import bisect_right
import math


def quaternion(m):
    if len(m) != 16 or not all(map(math.isfinite, m)) or m[12:] != [0, 0, 0, 1]:
        raise ValueError("invalid ego transform")
    lengths = [math.hypot(m[i], m[4+i], m[8+i]) for i in range(3)]
    if min(lengths) < 1e-8:
        raise ValueError("degenerate ego rotation")
    r = [[m[4*i+j]/lengths[j] for j in range(3)] for i in range(3)]
    trace = sum(r[i][i] for i in range(3))
    if trace > 0:
        s = 2*math.sqrt(trace+1)
        return ((r[2][1]-r[1][2])/s, (r[0][2]-r[2][0])/s, (r[1][0]-r[0][1])/s, s/4)
    i = max(range(3), key=lambda j: r[j][j])
    j, k = (i+1) % 3, (i+2) % 3
    s = 2*math.sqrt(1+r[i][i]-r[j][j]-r[k][k])
    q = [0, 0, 0, (r[k][j]-r[j][k])/s]
    q[i], q[j], q[k] = s/4, (r[i][j]+r[j][i])/s, (r[i][k]+r[k][i])/s
    return q


def slerp(p, q, t):
    if t == 0:
        return p
    if t == 1:
        return q
    dot = sum(a*b for a, b in zip(p, q))
    if dot < 0:
        dot, q = -dot, [-x for x in q]
    if dot >= 1:
        return p
    theta = math.acos(dot)
    if theta < 1e-7:
        mixed = [(1-t)*a+t*b for a, b in zip(p, q)]
        return [x/math.hypot(*mixed) for x in mixed]
    a, b = math.sin((1-t)*theta)/math.sin(theta), math.sin(t*theta)/math.sin(theta)
    return [a*x+b*y for x, y in zip(p, q)]


class Trajectory:
    def __init__(self, frames):
        self.times = [f["t"] for f in frames]
        if not self.times or not all(map(math.isfinite, self.times)) or any(b <= a for a, b in zip(self.times, self.times[1:])):
            raise ValueError("expected strictly increasing, finite exposure times")
        self.base = [(f["T_we"][3], f.get("ground", 0), -f["T_we"][7]) for f in frames]
        self.q = [quaternion(f["T_we"]) for f in frames]

    def sample(self, stamp, view):
        i = max(0, bisect_right(self.times, stamp)-1)
        j = min(i+1, len(self.times)-1)
        t = (stamp-self.times[i])/(self.times[j]-self.times[i]) if j != i else 0
        t = min(max(0, t), 1)
        base = [(1-t)*a+t*b for a, b in zip(self.base[i], self.base[j])]
        x, y, z, w = slerp(self.q[i], self.q[j], t)
        yaw = math.atan2(2*(x*y+w*z), 1-2*(y*y+z*z))
        s, c = math.sin(yaw), math.cos(yaw)

        def point(offset):
            x, y, z = offset
            return [base[0]+c*x+s*z, base[1]+y, base[2]-s*x+c*z]

        eye, target = ((-12, 8, 0), (8, 0, 0)) if view == "tesla" else ((-3, 4.5, 10), (3, 0.5, 0))
        camera = {"eye": point(eye), "ctr": point(target), "up": [0, 1, 0],
                  "fov": 60, "clip": [0.1, 3000], "dofMode": 0}
        return camera, i if t < 0.5 else j
