"""Let the solver pick the construction instead of me guessing it."""
import sys, itertools, math
sys.path.insert(0,"/home/ivy/projects/oneline")
import numpy as np, trimesh
from cursive import machine, path as P
from cursive.emit import centre_on_bed
from cursive.fill import contour_spiral as CS, solve as SV
from cursive.fill.base import bead_spacing

def build(region, w, spacing, close_first=True, close_last=True,
          blend=True, tail_at="medial", start="outer", per_turn=720):
    """One candidate construction. Every knob here is a choice I made by hand."""
    fam = CS.families(region, w, spacing)
    if fam is None:
        return None
    outer, inner, tail = fam
    outer = [np.asarray(r,float) for r in outer]
    inner = [np.asarray(r,float) for r in inner]
    tail  = [np.asarray(r,float) for r in tail]

    if start == "fermat":
        # BOTH ENDS BURIED. Ivy: "better NOT to start or end on an edge
        # actually. no seams that way." A curve that begins or ends on the
        # outer contour puts a start/stop ON the visible wall -- that IS the
        # seam. Interleave instead: run outward over every other ring, then
        # come back inward over the ones skipped. The outer contour is then
        # traversed in the MIDDLE of the curve, and both ends finish in the
        # interior where nothing shows. This is the actual Fermat construction,
        # and it is also what lets the z-move between layers happen buried.
        rings = outer + tail + list(reversed(inner))
        rings = [r[:-1] if len(r)>2 and np.allclose(r[0],r[-1]) else r for r in rings]
        rings = [r for r in rings if len(r) >= 3]
        if not rings: return None
        out_leg = rings[::2][::-1]          # inner-most outward, every other
        back_leg = rings[1::2]              # and back inward on the rest
        order = out_leg + back_leg
        res=None
        for r in order:
            if res is None: res=np.vstack([r,r[:1]]); continue
            k=int(np.argmin(((r-res[-1])**2).sum(1)))
            res=np.vstack([res, np.roll(r,-k,axis=0)])
        return [res]

    if tail_at == "medial":   order = outer + tail + list(reversed(inner))
    elif tail_at == "end":    order = outer + list(reversed(inner)) + tail
    else:                     order = outer + list(reversed(inner))
    # "you don't have to start and stop on an edge" -- start from the BORE and
    # run outward instead, which reverses which end is free for the next layer
    if start == "inner":
        order = list(reversed(order))
    order = [r[:-1] if len(r)>2 and np.allclose(r[0],r[-1]) else r for r in order]
    order = [r for r in order if len(r) >= 3]
    if not order:
        return None
    if not blend:
        out=None
        for r in order:
            if out is None: out=np.vstack([r,r[:1]]); continue
            k=int(np.argmin(((r-out[-1])**2).sum(1)))
            out=np.vstack([out, np.roll(r,-k,axis=0)])
        return [out]

    out=[]
    body = order
    if close_first:
        out.append(np.vstack([order[0], order[0][:1]])); body = order[1:]
    if close_last and len(body)>1:
        tail_ring = body[-1]; body = body[:-1]
    else:
        tail_ring = None
    if body:
        ref = out[-1][-1] if out else body[0][0]
        res=[CS._resample(r, per_turn, ref) for r in body]
        res=[r for r in res if r is not None]
        if len(res)==1: out.append(np.vstack([res[0],res[0][:1]]))
        elif res:
            t=np.linspace(0,1,per_turn,endpoint=False)[:,None]
            for a,b in zip(res[:-1],res[1:]): out.append(a*(1-t)+b*t)
            out.append(res[-1][:1])
    if tail_ring is not None:
        here = out[-1][-1] if out else tail_ring[0]
        k=int(np.argmin(((tail_ring-here)**2).sum(1)))
        rr=np.roll(tail_ring,-k,axis=0)
        out.append(np.vstack([rr,rr[:1]]))
    return [np.vstack(out)] if out else None

REF="/home/ivy/Desktop/stargate/3D_Models/trilat/trilat_disc_end_791_oneline.gcode"
m=trimesh.load("/home/ivy/Desktop/stargate/3D_Models/trilat/coin_v1.stl")
M=machine.learn(REF); centre_on_bed(m)
w=M.s["outer_width"]; lh=M.s["layer_height"]; sp=bead_spacing(w,lh)
reg=P.layer_region(m, 8*lh+lh*0.5)

variants=[dict(close_first=cf, close_last=cl, blend=bl, tail_at=ta, start=st)
          for cf in (True,False) for cl in (True,False) for bl in (True,False)
          for ta in ("medial","end","drop") for st in ("outer","inner","fermat")]
print(f"{len(variants)} candidates\n")
rows=SV.search(reg,w,sp,build,variants)
print("\nBEST:", rows[0][1])
