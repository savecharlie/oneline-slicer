"""How long a gcode actually takes, and where the time goes.

Print time is not path length divided by speed. It is limited by
ACCELERATION. A 3 mm segment commanded at 200 mm/s on a machine that
accelerates at 10 m/s^2 never gets near 200 -- it ramps up, ramps down, and
peaks around 170. A 0.6 mm segment peaks near 77. Short segments are pure tax.

That is the real reason a continuous bead is fast, and it is not the one people
assume. The saving is not the travel distance avoided; it is that we are not
constantly decelerating to zero and climbing back. Every seam, retraction and
fragment start in a normal slice is a full stop and a full re-accelerate.

This is a trapezoidal planner: for each move, work out the fastest it can
actually go given how fast it entered, how fast it must leave, and how much
room it has to accelerate. It is the same model Marlin and Klipper use, minus
lookahead beyond one segment, so it is a slight OVER-estimate of achievable
speed and therefore a slight UNDER-estimate of time -- which is the safe
direction when the claim being tested is "we are faster".
"""
import re

import numpy as np


def parse(path):
    """(points, feed mm/s, extruding) per move."""
    x = y = z = None
    feed = 100.0
    out = []
    for l in open(path):
        if not l.startswith(("G1 ", "G0 ")):
            continue
        mf = re.search(r"F([\d.]+)", l)
        if mf:
            feed = float(mf.group(1)) / 60.0
        mx, my = re.search(r"X([-\d.]+)", l), re.search(r"Y([-\d.]+)", l)
        mz = re.search(r"Z([-\d.]+)", l)
        me = re.search(r"E([-\d.]+)", l)
        px, py, pz = x, y, z
        if mx:
            x = float(mx.group(1))
        if my:
            y = float(my.group(1))
        if mz:
            z = float(mz.group(1))
        if px is None or py is None or x is None or y is None:
            continue
        if not mx and not my:
            continue
        d = float(np.hypot(x - px, y - py))
        if d < 1e-9:
            continue
        ext = bool(me) and float(me.group(1)) > 0
        out.append((px, py, x, y, d, feed, ext))
    return out


def simulate(moves, accel=10000.0, jd=0.05, vmax=None):
    """Trapezoidal time, and how much of it is spent below commanded speed.

    `accel` mm/s^2 (A1 default is around 10000 for outer walls, higher for
    travel), `jd` junction deviation in mm -- the cornering allowance that sets
    how much speed survives a direction change.
    """
    t = 0.0
    v = 0.0
    at_speed = 0.0
    total = 0.0
    peak_sum = 0.0
    for i, (ax, ay, bx, by, d, f, ext) in enumerate(moves):
        f = min(f, vmax) if vmax else f
        # exit speed: what the corner into the next move permits
        if i + 1 < len(moves):
            nx0, ny0, nx1, ny1 = moves[i + 1][:4]
            u = np.array([bx - ax, by - ay]) / max(d, 1e-9)
            n = np.array([nx1 - nx0, ny1 - ny0])
            ln = float(np.hypot(*n))
            if ln > 1e-9:
                cos = float(np.clip(u @ (n / ln), -1, 1))
                # Marlin-style junction deviation
                sin_half = np.sqrt(max((1 - cos) / 2, 0))
                v_exit = (np.sqrt(accel * jd * (1 - sin_half)
                                  / max(sin_half, 1e-6))
                          if sin_half > 1e-6 else f)
                v_exit = min(v_exit, f)
            else:
                v_exit = 0.0
        else:
            v_exit = 0.0
        # fastest reachable given entry, exit and distance
        v_peak = np.sqrt(max((2 * accel * d + v * v + v_exit * v_exit) / 2, 0))
        v_peak = min(v_peak, f)
        d_acc = max((v_peak ** 2 - v ** 2) / (2 * accel), 0)
        d_dec = max((v_peak ** 2 - v_exit ** 2) / (2 * accel), 0)
        d_flat = max(d - d_acc - d_dec, 0)
        t += ((v_peak - v) / accel + (v_peak - v_exit) / accel
              + d_flat / max(v_peak, 1e-9))
        at_speed += d_flat
        total += d
        peak_sum += v_peak * d
        v = v_exit
    return dict(seconds=t, minutes=t / 60.0, path_mm=total,
                at_speed_frac=at_speed / max(total, 1e-9),
                mean_peak=peak_sum / max(total, 1e-9))
