#!/usr/bin/env python3
"""How fast does the bead width change, per mm travelled?

    python3 examples/width_rate.py       # compares two files, edit the pair

Ivy: *"we should make width variations have to be gradual. no sudden tapers.
that's an almost pen lift and it reads badly."*

The instrument note that matters: measure the change across the MEAN of the two
segments it sits between. Dividing by the NEXT segment alone inflates the rate
about fifteen-fold whenever a 4 mm move is followed by a 0.12 mm one, which is
common after arc fitting -- and that artifact is exactly why the slew limiter
looked like it had not taken when it had.
"""
import re, math, sys, numpy as np
def rates(F, want=1):
    x=y=None; layer=-1; curw=None; S=[]
    for s in open(F):
        s=s.strip()
        if s.startswith("; CHANGE_LAYER"): layer+=1
        if s.startswith("; LINE_WIDTH:"): curw=float(s.split(":")[1])
        if not s.startswith(("G0","G1","G2","G3")): continue
        d=dict(re.findall(r'([XYZEFIJ])(-?[\d.]+)', s))
        nx=float(d['X']) if 'X' in d else x
        ny=float(d['Y']) if 'Y' in d else y
        if 'E' in d and float(d['E'])>0 and None not in (x,y,nx,ny) and layer==want and curw:
            if s.startswith(("G2","G3")):
                i,j=float(d.get('I',0)),float(d.get('J',0)); r=math.hypot(i,j)
                cx,cy=x+i,y+j; a0=math.atan2(y-cy,x-cx); a1=math.atan2(ny-cy,nx-cx); da=a1-a0
                if s.startswith("G2"):
                    while da>0: da-=2*math.pi
                else:
                    while da<0: da+=2*math.pi
                dist=abs(da)*r
            else: dist=math.hypot(nx-x,ny-y)
            S.append((dist,curw))
        if nx is not None: x=nx
        if ny is not None: y=ny
    # the change happens across the MEAN of the two segments it sits between --
    # dividing by the next segment alone inflates the rate ~15x when a 4 mm
    # move is followed by a 0.12 mm one. That artifact is why the first
    # "after" measurement looked like the limit had not taken.
    r=[]; j=[]
    for k in range(len(S)-1):
        dw=abs(S[k+1][1]-S[k][1]); span=(S[k][0]+S[k+1][0])/2
        r.append(dw/max(span,1e-4)); j.append(dw)
    return np.array(r), np.array(j)

for name,F in (("BEFORE  coin_clamp0","/home/ivy/Desktop/stargate/3D_Models/trilat/coin_clamp0.gcode"),
               ("AFTER   coin_slew  ","/home/ivy/Desktop/stargate/3D_Models/trilat/coin_slew.gcode")):
    r,j=rates(F)
    print(f"{name}  layer 1")
    print(f"    width-change rate   p95 {np.percentile(r,95):.4f}   max {r.max():.4f} mm/mm")
    print(f"    single-step jump    p95 {np.percentile(j,95):.4f}   max {j.max():.4f} mm")
    print(f"    steps over 0.10 mm/mm: {(r>0.10).sum()}      over 0.10 mm: {(j>0.10).sum()}\n")
