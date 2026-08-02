#!/usr/bin/env python3
"""The whole part as one noodle, in 3D, scrubbable.

Ivy: *"can you make a viewer that understands our code and turn it into a model
you can watch print its line in 3d with controls that let you pan thru it as the
noodle. Not locked to layers like orca."*

Orca's preview is layer-sliced: you scrub a Z index and see a slab. That is the
wrong instrument for a slicer whose whole claim is that there is ONE bead, since
the thing you want to check is exactly the thing a layer view cuts up. Here the
slider walks the BEAD -- start of the print to end of the print, straight
through the layer changes -- so a stop, a jump or a spoke shows up as a break in
a single continuous noodle rather than as something you have to infer across
eighteen pictures.

Arcs are sampled, not chorded: a G2/G3 drawn as its chord is a straight line
through the part, and three separate measurements were wrong tonight because of
exactly that.

Self-contained HTML, no network. Canvas 2D with a hand-rolled projection rather
than three.js, because a CDN import would make the file useless offline.
"""
import json
import math
import pathlib
import re
import sys


def parse(path, arc_step=0.15):
    """[(x, y, z, feature, width)] for every extruding move, arcs sampled.

    Width is carried because the bead is not one width any more -- it breathes
    from 0.27 mm where it rides alongside something already laid to 0.87 mm
    where the passes spread. Drawing it as a hairline hides exactly the thing
    that stopped the walls standing proud.
    """
    pts = []
    x = y = z = None
    feat = "Outer wall"
    lw = 0.6
    for ln in open(path):
        if ln.startswith("; FEATURE:"):
            feat = ln.split(":", 1)[1].strip()
            continue
        if ln.startswith("; LINE_WIDTH:"):
            try:
                lw = float(ln.split(":", 1)[1])
            except ValueError:
                pass
            continue
        m = re.match(r"^(G[123])\s+X(-?[\d.]+)\s+Y(-?[\d.]+)"
                     r"(?:\s+Z(-?[\d.]+))?(?:\s+I(-?[\d.]+)\s+J(-?[\d.]+))?", ln)
        if not m:
            m2 = re.match(r"^G1\s+Z(-?[\d.]+)", ln)
            if m2:
                z = float(m2.group(1))
            continue
        g, nx, ny = m.group(1), float(m.group(2)), float(m.group(3))
        if m.group(4):
            z = float(m.group(4))
        if " E" not in ln:                 # travel: breaks the noodle
            x, y = nx, ny
            if pts:
                pts.append(None)
            continue
        if g in ("G2", "G3") and m.group(5) and x is not None:
            cx, cy = x + float(m.group(5)), y + float(m.group(6))
            r = math.hypot(x - cx, y - cy)
            b0 = math.atan2(y - cy, x - cx)
            b1 = math.atan2(ny - cy, nx - cx)
            db = b1 - b0
            if g == "G3" and db <= 0:
                db += 2 * math.pi
            if g == "G2" and db >= 0:
                db -= 2 * math.pi
            n = max(2, int(abs(db) * r / arc_step))
            for i in range(1, n + 1):
                a = b0 + db * i / n
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a),
                            z or 0.0, feat, lw))
        else:
            pts.append((nx, ny, z or 0.0, feat, lw))
        x, y = nx, ny
    return [p for p in pts if p is not None or True]


HTML = """<canvas id=c></canvas>
<div id=ui>
<div id=hdr>cursive &mdash; the whole part as one bead</div>
<div id=stat></div>
<input id=s type=range min=1 value=1 step=1>
<div id=hint>drag to orbit &middot; wheel to zoom &middot; the slider walks the BEAD, not layers &middot; true extrusion width &middot; G gold &middot; H ghost other layers</div>
</div>
<style>
html,body{margin:0;height:100%;background:#0b0d10;overflow:hidden;
 font:13px ui-monospace,Menlo,monospace;color:#c8d2dc}
#c{display:block;width:100vw;height:100vh}
#ui{position:fixed;left:0;right:0;bottom:0;padding:12px 18px 14px;
 background:linear-gradient(transparent,#0b0d10dd 40%)}
#hdr{font-size:15px;color:#eaf2fa;margin-bottom:2px}
#stat{color:#8fa3b6;margin-bottom:8px}
#hint{color:#5d6b7a;margin-top:6px;font-size:12px}
input[type=range]{width:100%;accent-color:#3fa9f5}
@media (prefers-color-scheme: light){html,body{background:#0b0d10}}
</style>
<script>
const P = __DATA__, FEAT = __FEAT__, W = __WID__;
const c = document.getElementById('c'), g = c.getContext('2d');
const s = document.getElementById('s'), stat = document.getElementById('stat');
s.max = P.length; s.value = P.length;

// yaw spins about the part's Z; tilt is the ELEVATION of the camera --
// 0 is straight down on the plate, 90 is a side view at bed level. The first
// version mixed the two into one rotation and came out upside down.
let yaw = 0.6, tilt = 35 * Math.PI/180, zoom = 1, ox = 0, oy = 0;
let GOLD = false, GHOST = false;

let cx=0, cy=0, cz=0, span=1, zlo=0, zhi=1;
{ let mnx=1e9,mny=1e9,mnz=1e9,mxx=-1e9,mxy=-1e9,mxz=-1e9;
  for (const p of P){ if(!p) continue;
    mnx=Math.min(mnx,p[0]);mxx=Math.max(mxx,p[0]);
    mny=Math.min(mny,p[1]);mxy=Math.max(mxy,p[1]);
    mnz=Math.min(mnz,p[2]);mxz=Math.max(mxz,p[2]); }
  cx=(mnx+mxx)/2; cy=(mny+mxy)/2; cz=(mnz+mxz)/2;
  zlo=mnz; zhi=Math.max(mxz,mnz+1e-6);
  span=Math.max(mxx-mnx, mxy-mny, 1); }

function scale(){ return (Math.min(c.width,c.height)*0.80/span)*zoom; }

// world -> camera. Rotate about Z by yaw, then tilt the camera down by `tilt`.
function cam(p){
  const X=p[0]-cx, Y=p[1]-cy, Z=p[2]-cz;
  const a=Math.cos(yaw), b=Math.sin(yaw);
  const x1= X*a - Y*b, y1= X*b + Y*a;
  const ct=Math.cos(tilt), st=Math.sin(tilt);
  // SCREEN-UP = y1*cos + Z*sin, and the sign on Z is the whole bug: with a
  // minus there, a side view mapped higher layers DOWNWARD and the part came
  // out upside down. Check it at the ends -- tilt 0 (straight down) gives
  // up = y1, tilt 90 (bed level) gives up = Z, which is what a side view is.
  return [x1, y1*ct + Z*st, -y1*st + Z*ct];
}
function proj(p){
  const v=cam(p), k=scale();
  return [c.width/2 + v[0]*k + ox, c.height/2 - v[1]*k + oy, v[2]];
}

// light from up and over the left shoulder, in CAMERA space
const L=[-0.45,0.55,0.70];
function shade(dx,dy,dz,t,zn){
  // a tube's brightness depends on how square-on the light hits its AXIS:
  // parallel to the light is dim, perpendicular is lit. That is what makes a
  // noodle read as round instead of as a flat ribbon.
  const m=Math.hypot(dx,dy,dz)||1;
  const d=Math.abs((dx*L[0]+dy*L[1]+dz*L[2])/m);
  const diff=Math.sqrt(1-d*d);              // 1 when perpendicular to the light
  const spec=Math.pow(diff,26);             // the shiny streak
  const depth=0.55+0.45*zn;                 // lower layers sit back and darken
  let r,gg,bb;
  if(GOLD){ r=214; gg=168; bb=64; } else { r=158; gg=92; bb=226; }
  const amb=0.22;
  const f=(amb+0.85*diff)*depth;
  return `rgb(${Math.min(255,(r*f+235*spec)|0)},${Math.min(255,(gg*f+230*spec)|0)},${Math.min(255,(bb*f+245*spec)|0)})`;
}

function plate(){
  // The build plate, drawn first so everything sits ON something. Without a
  // ground plane an orbiting wireframe has no up, which is most of why the
  // camera felt wrong even after the projection was right.
  const pad=6, k=scale();
  const x0=-(span/2)-pad, x1=(span/2)+pad;
  const step=10;
  g.lineWidth=1;
  for (let gx=Math.ceil(x0/step)*step; gx<=x1; gx+=step){
    const a=proj([cx+gx, cy+x0, zlo]), b=proj([cx+gx, cy+x1, zlo]);
    g.strokeStyle = Math.abs(gx)<1e-6 ? '#2b3b4d' : '#18222c';
    g.beginPath(); g.moveTo(a[0],a[1]); g.lineTo(b[0],b[1]); g.stroke();
  }
  for (let gy=Math.ceil(x0/step)*step; gy<=x1; gy+=step){
    const a=proj([cx+x0, cy+gy, zlo]), b=proj([cx+x1, cy+gy, zlo]);
    g.strokeStyle = Math.abs(gy)<1e-6 ? '#2b3b4d' : '#18222c';
    g.beginPath(); g.moveTo(a[0],a[1]); g.lineTo(b[0],b[1]); g.stroke();
  }
  // outline
  const cs=[[x0,x0],[x1,x0],[x1,x1],[x0,x1]].map(q=>proj([cx+q[0],cy+q[1],zlo]));
  g.strokeStyle='#31485e'; g.lineWidth=1.6; g.beginPath();
  cs.forEach((q,i)=>i?g.lineTo(q[0],q[1]):g.moveTo(q[0],q[1]));
  g.closePath(); g.stroke();
}

function draw(){
  c.width=innerWidth; c.height=innerHeight;
  g.fillStyle='#0a0b0f'; g.fillRect(0,0,c.width,c.height);
  const n=+s.value, k=scale();
  const cur=P[n-1];
  const curZ = cur ? cur[2] : 0;
  plate();
  g.lineCap='round'; g.lineJoin='round';
  let prev=null, prevW=null;
  for (let i=0;i<n;i++){
    const p=P[i];
    if(!p){ prev=null; continue; }
    const q=proj(p);
    if(prev && prevW){
      const v=cam(p), u=prevW;
      const zn=(p[2]-zlo)/(zhi-zlo);
      // GHOST: everything that is not the layer the bead is on right now drops
      // to a faint outline, so you can follow one layer's path through a solid
      // part without losing where it sits in the whole thing.
      const onLayer = Math.abs(p[2]-curZ) < 1e-4;
      if(GHOST && !onLayer){
        g.lineWidth=1;
        g.strokeStyle='rgba(120,140,165,0.10)';
      } else {
        g.lineWidth=Math.max(1.1, W[i]*k);
        g.strokeStyle=shade(v[0]-u[0], v[1]-u[1], v[2]-u[2], i/P.length, zn);
      }
      g.beginPath(); g.moveTo(prev[0],prev[1]); g.lineTo(q[0],q[1]); g.stroke();
    }
    prev=q; prevW=cam(p);
  }
  if(prev){ g.fillStyle='#fff'; g.beginPath(); g.arc(prev[0],prev[1],4,0,7); g.fill(); }
  const p=P[n-1];
  stat.textContent=`bead ${n.toLocaleString()} / ${P.length.toLocaleString()}`
    +(p?`   z ${p[2].toFixed(2)} mm   width ${W[n-1].toFixed(2)} mm`:'')
    +`   tilt ${(tilt*180/Math.PI)|0}\u00b0`+(GHOST?'   [ghost]':'');
}
s.oninput=draw;
let drag=null;
c.onpointerdown=e=>{drag=[e.clientX,e.clientY,yaw,tilt];c.setPointerCapture(e.pointerId)};
c.onpointerup=()=>drag=null;
c.onpointermove=e=>{ if(!drag) return;
  yaw = drag[2] + (e.clientX-drag[0])*0.008;
  // drag DOWN to lie the part flat toward a side view; drag UP to look down on
  // it. That is the way round every CAD program does it.
  // Fixing the projection flipped what "down" means: dragging DOWN now has to
  // DECREASE tilt to lie the part over toward a side view.
  tilt = Math.max(0, Math.min(Math.PI/2, drag[3] - (e.clientY-drag[1])*0.006));
  draw(); };
c.onwheel=e=>{e.preventDefault(); zoom*=e.deltaY<0?1.12:0.89; draw()};
addEventListener('keydown',e=>{ if(e.key==='g'||e.key==='G'){GOLD=!GOLD;draw();}
  if(e.key==='h'||e.key==='H'){GHOST=!GHOST;draw();} });
addEventListener('resize',draw);
draw();
</script>
"""


def main(gcode, out):
    pts = parse(gcode)
    data = [[round(p[0], 3), round(p[1], 3), round(p[2], 3)] if p else None
            for p in pts]
    feat = [0 if (p and "wall" in p[3].lower()) else 1 for p in pts]
    wid = [round(p[4], 3) if p else 0.6 for p in pts]
    html = (HTML.replace("__DATA__", json.dumps(data))
                .replace("__FEAT__", json.dumps(feat))
                .replace("__WID__", json.dumps(wid)))
    pathlib.Path(out).write_text(html)
    print(f"{len(pts)} bead points -> {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2
         else "/home/ivy/Downloads/cursive_noodle.html")
