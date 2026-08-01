"""cursive <model.stl> --reference <a-gcode-your-printer-printed> -o out.gcode"""
import argparse
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="cursive",
        description="Print an object as a single continuous extrusion.")
    ap.add_argument("model", help="STL/3MF/OBJ to slice")
    ap.add_argument("-r", "--reference", required=True,
                    help="a gcode file YOUR printer has already printed; its "
                         "start/end blocks and settings are reused verbatim")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--width", type=float, default=None,
                    help="extrusion width (default: the reference's outer wall)")
    ap.add_argument("--brim", type=int, default=0, help="brim loops (default 0)")
    ap.add_argument("--walls", type=int, default=None,
                    help="wall loops before infill starts (default: solid)")
    ap.add_argument("--infill", type=float, default=None,
                    help="concentric infill spacing in mm, e.g. 3.0")
    ap.add_argument("--support", default=None,
                    help='"auto" to GROW an organic tree support from the '
                         'model\'s overhangs, or a mesh holding your own. '
                         'Either way it prints as its own threaded line and is '
                         'never joined to the part.')
    ap.add_argument("--support-angle", type=float, default=40.0)
    ap.add_argument("--pause", default="",
                    help="comma-separated layers to pause at, e.g. for inserting "
                         "a magnet or a ball")
    ap.add_argument("--no-connect", action="store_true",
                    help="do not carry the line across layer changes")
    ap.add_argument("--bed", default="128,128",
                    help="where to centre the part (default 128,128)")
    a = ap.parse_args(argv)

    import trimesh
    from . import learn, layer_preamble, emit, centre_on_bed

    m = trimesh.load(a.model)
    if not m.is_watertight:
        print("warning: mesh is not watertight; slices may be wrong",
              file=sys.stderr)
    sup = None
    sup_layers = None
    if a.support == "auto":
        from .support import generate as grow
        pass          # grown after the machine is learned (needs layer height)
    elif a.support:
        sup = trimesh.load(a.support)
    bx, by = (float(v) for v in a.bed.split(","))
    centre_on_bed(m, bx, by, also=([sup] if sup is not None else ()))

    machine = learn(a.reference)
    pre = layer_preamble(a.reference)
    print(f"learned {machine}")
    print(f"  layer scaffolding: {len(pre)} lines copied from the reference")

    if a.support == "auto":
        from .support import generate as grow
        sup_layers = grow(m, layer=machine.s["layer_height"],
                          angle=a.support_angle, web_max=40.0)
        got = sum(1 for g in sup_layers if g is not None)
        print(f"  grew a tree support: {got} layers of it")

    pauses = tuple(int(x) for x in a.pause.split(",") if x.strip())
    text, st = emit(m, machine, preamble=pre, width=a.width, brim=a.brim,
                    pause_layers=pauses, connect=not a.no_connect, support=sup, support_layers=sup_layers,
                    wall_loops=a.walls, infill_spacing=a.infill)
    open(a.output, "w").write(text)

    vol = st["filament_mm"] * 3.14159 * (machine.s["filament_diameter"] / 2) ** 2
    print(f"wrote {a.output}")
    print(f"  {st['layers']} layers, {st['paths']} part paths, "
          f"{st['support_islands']} support runs")
    print(f"  {st['handoffs']} hand-offs, {st['travels']} travels "
          f"({st['travels']/max(st['layers'],1):.2f} per layer)")
    print(f"  {st['filament_mm']/1000:.2f} m filament = {vol/1000:.1f} cm3")

    if pauses:
        for p in pauses:
            print(f"  PAUSE at layer {p} (z {p*machine.s['layer_height']:.2f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
