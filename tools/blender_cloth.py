"""Optional offline Blender GLB mesh relaxation for Dhaaga try-on exports."""

import argparse
import json
import sys
from pathlib import Path

import bpy


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--sway", type=float, default=0.04)
    parser.add_argument("--smooth", type=int, default=2)
    args = parser.parse_args(argv)
    src = Path(args.source).resolve()
    out = Path(args.output).resolve()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    vertices = 0
    for obj in meshes:
        mesh = obj.data
        xs = [v.co.x for v in mesh.vertices]
        ys = [v.co.y for v in mesh.vertices]
        zs = [v.co.z for v in mesh.vertices]
        lo, hi = min(zs), max(zs)
        span = max(1e-5, hi - lo)
        yspan = max(1e-5, max(ys) - min(ys))
        for v in mesh.vertices:
            t = (v.co.z - lo) / span
            if t > 0.55:
                u = (t - 0.55) / 0.45
                v.co.x += args.sway * u * u * (0.5 + (v.co.y - min(ys)) / yspan)
        if args.smooth > 0:
            mod = obj.modifiers.new("Relax", "SMOOTH")
            mod.factor = 0.35
            mod.iterations = args.smooth
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
        mesh.update()
        vertices += len(mesh.vertices)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_apply=True)
    print(
        json.dumps(
            {
                "blender": bpy.app.version_string,
                "objects": len(meshes),
                "vertices": vertices,
                "sway": args.sway,
                "output": str(out),
                "bytes": out.stat().st_size,
            }
        )
    )


if __name__ == "__main__":
    main()
