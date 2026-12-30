"""Offline Blender 4.5 cloth bake for Dhaaga drape GLBs.

Usage:
    blender.exe -b --python tools/blender_drape.py -- --out-dir models/drapes

Bakes cloth settling for nivi/seedha/atpoure and builds distinct nine-yard
nauvari panels, exporting static UV-preserving GLBs for optional use by
studio/tailor.py. No runtime Blender dependency is introduced.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy

FABRICS = ("Body", "Wrap", "Pallu")
COLLIDERS = ("Porcelain", "Blouse", "Head", "Hair")
PIN_FRACTION = {"Body": 0.06, "Wrap": 0.08, "Pallu": 0.05}


def setup(source):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))
    return {o.name: o for o in bpy.data.objects if o.type == "MESH"}


def zrange(obj):
    zs = [v.co.z for v in obj.data.vertices]
    return min(zs), max(zs)


def pin_top(obj, fraction):
    if fraction <= 0:
        return None
    lo, hi = zrange(obj)
    group = obj.vertex_groups.new(name="DhaagaPin")
    pinned = 0
    for v in obj.data.vertices:
        if v.co.z >= hi - fraction * max(1e-5, hi - lo):
            group.add([v.index], 1.0, "REPLACE")
            pinned += 1
    if not pinned:
        bpy.data.vertex_groups.remove(group)
        return None
    return group


def add_collision(obj):
    mod = obj.modifiers.new("DhaagaCollision", "COLLISION")
    obj.collision.thickness_outer = 0.006
    obj.collision.damping = 0.25
    obj.collision.cloth_friction = 8.0
    return mod


def add_cloth(obj, group, quality=5):
    mod = obj.modifiers.new("DhaagaCloth", "CLOTH")
    s = mod.settings
    s.quality = quality
    s.mass = 0.12
    s.tension_stiffness = 18.0
    s.compression_stiffness = 18.0
    s.shear_stiffness = 10.0
    s.bending_stiffness = 0.8
    s.air_damping = 1.5
    s.vertex_group_mass = group.name if group else ""
    c = mod.collision_settings
    c.collision_quality = 4
    c.distance_min = 0.008
    c.use_self_collision = False
    return mod


def apply_sim(objects, frames, blend):
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.fps = 24
    for frame in range(1, frames + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        original = [v.co.copy() for v in obj.data.vertices]
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        if len(mesh.vertices) != len(original):
            evaluated.to_mesh_clear()
            continue
        for i, base in enumerate(original):
            sim = mesh.vertices[i].co
            obj.data.vertices[i].co = base + blend * (sim - base)
        evaluated.to_mesh_clear()
        obj.data.update()
        for mod in list(obj.modifiers):
            if mod.type in {"CLOTH", "COLLISION"}:
                obj.modifiers.remove(mod)


def pre_style(objects, style):
    if style == "seedha":
        for name in ("Pallu", "Wrap"):
            obj = objects.get(name)
            if obj:
                for v in obj.data.vertices:
                    v.co.x = -v.co.x
                    v.co.y = -v.co.y - 0.008
                obj.data.update()
    elif style == "atpoure":
        obj = objects.get("Pallu")
        if obj:
            lo, hi = zrange(obj)
            for v in obj.data.vertices:
                t = (v.co.z - lo) / max(1e-5, hi - lo)
                v.co.x *= 0.62 - 0.12 * t
                v.co.x += 0.035 * t
                v.co.z += 0.03 * (1 - t)
            obj.data.update()
    elif style in ("madisar", "dhoti_modern"):
        # 9-yard / dhoti-pleat lower skirt + right-shoulder / front pallu drape
        build_nauvari(objects)
        if style == "madisar":
            for name in ("Pallu", "Wrap"):
                obj = objects.get(name)
                if obj:
                    for v in obj.data.vertices:
                        v.co.x = -v.co.x
                    obj.data.update()
    elif style in ("coorgi", "kappulu"):
        # Kodagu / Kappulu: back-tucked pleats + right-shoulder pinned pallu
        for name in ("Pallu", "Wrap"):
            obj = objects.get(name)
            if obj:
                for v in obj.data.vertices:
                    v.co.x = -v.co.x * 0.92
                    v.co.y -= 0.012
                obj.data.update()
    elif style in ("mekhela", "mundum"):
        # Two-piece lower skirt + diagonal upper chador/neriyathum
        wrap = objects.get("Wrap")
        if wrap:
            for v in wrap.data.vertices:
                v.co.z += 0.025
                v.co.x *= 0.95
            wrap.data.update()
        pallu = objects.get("Pallu")
        if pallu:
            for v in pallu.data.vertices:
                v.co.y -= 0.018
            pallu.data.update()
    elif style in ("kunbi", "santhali"):
        # Shorter calf/knee-length hem for Goan Kunbi & Santhali Panchi Parhan
        body = objects.get("Body")
        if body:
            lo, hi = zrange(body)
            for v in body.data.vertices:
                t = (hi - v.co.z) / max(1e-5, hi - lo)
                v.co.z = hi - t * (hi - lo) * 0.78
            body.data.update()
    elif style in ("rajrani", "surti"):
        # Seedha-pallu front-draped styles with flared front pallu
        for name in ("Pallu", "Wrap"):
            obj = objects.get(name)
            if obj:
                for v in obj.data.vertices:
                    v.co.x = -v.co.x * (1.06 if style == "rajrani" else 0.94)
                    v.co.y = -v.co.y - 0.01
                obj.data.update()
    elif style == "pant_style":
        # Slimmer contemporary lower silhouette + crisp narrow pallu
        body = objects.get("Body")
        if body:
            for v in body.data.vertices:
                v.co.x *= 0.88
                v.co.y *= 0.90
            body.data.update()
        pallu = objects.get("Pallu")
        if pallu:
            for v in pallu.data.vertices:
                v.co.x *= 0.75
            pallu.data.update()


def grid_mesh(name, nu, nv, fn, material):
    verts = []
    uvs = []
    for j in range(nv + 1):
        v = j / nv
        for i in range(nu + 1):
            u = i / nu
            verts.append(fn(u, v))
            uvs.append((u, v))
    faces = []
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            faces.append((a, a + 1, a + nu + 2, a + nu + 1))
    mesh = bpy.data.meshes.new(name + "-nauvari")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            uv.data[li].uv = uvs[vi]
    if material:
        mesh.materials.append(material)
    return mesh


def build_nauvari(objects):
    def body(u, v):
        theta = u * 2 * math.pi + 0.1 * v
        front = math.atan2(math.sin(theta + math.pi / 2), math.cos(theta + math.pi / 2))
        fan = math.exp(-((front / 0.55) ** 2)) * 0.042 * math.sin(14 * theta) * math.sin(math.pi * v)
        r = 0.205 + 0.115 * v + 0.011 * math.sin(18 * theta + 4 * v) + fan
        return (r * math.cos(theta), r * math.sin(theta) * 0.86, 1.015 - 1.0 * v)

    def wrap(u, v):
        cx = -0.185 + 0.355 * v
        cz = 0.945 + 0.43 * v
        cy = -0.155 - 0.015 * math.sin(math.pi * v)
        across = u - 0.5
        px = cx + across * 0.16
        pz = cz + across * 0.075
        py = cy - 0.035 * math.cos(across * math.pi) + 0.008 * math.sin(u * 26 + v * 4)
        return (px, py, pz)

    def pallu(u, v):
        x = 0.12 + 0.145 * u + 0.045 * math.sin(v * math.pi) + 0.01 * math.sin(u * 24 - 2 * v)
        y = -0.065 + 0.275 * v + 0.028 * math.sin(u * 18 - 3 * v)
        z = 1.395 - 1.17 * v - 0.045 * u + 0.012 * math.sin(u * 22 - 3 * v)
        return (x, y, z)

    specs = {"Body": (48, 56, body), "Wrap": (18, 44, wrap), "Pallu": (28, 64, pallu)}
    for name, (nu, nv, fn) in specs.items():
        obj = objects.get(name)
        if not obj:
            continue
        material = obj.data.materials[0] if obj.data.materials else None
        old = obj.data
        fresh = grid_mesh(name + "-nauvari", nu, nv, fn, material)
        obj.data = fresh
        bpy.data.meshes.remove(old)
        fresh.name = name


def validate(objects):
    total = 0
    for name, obj in objects.items():
        if name == "Pallu" and len(obj.data.uv_layers) != 1:
            raise ValueError("Pallu lost UVs")
        if name not in FABRICS and name not in COLLIDERS:
            continue
        for v in obj.data.vertices:
            if not all(math.isfinite(c) for c in v.co):
                raise ValueError(name + " has non-finite vertices")
            if abs(v.co.x) > 1.5 or abs(v.co.y) > 1.5 or v.co.z < -0.2 or v.co.z > 2.2:
                raise ValueError(name + " baked outside expected bounds")
            total += 1
    return total


def bake_style(style, source, out_dir, frames, blend):
    objects = setup(source)
    if style == "nauvari":
        build_nauvari(objects)
    else:
        pre_style(objects, style)
    for name in COLLIDERS:
        if name in objects:
            add_collision(objects[name])
    if "Body" in objects:
        add_collision(objects["Body"])
    simulated = []
    for name in FABRICS:
        obj = objects.get(name)
        if not obj:
            continue
        group = pin_top(obj, PIN_FRACTION[name])
        add_cloth(obj, group)
        simulated.append(obj)
    apply_sim(simulated, frames, blend)
    vertices = validate(objects)
    out = out_dir / (style + ".glb")
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    return {
        "style": style,
        "objects": len(objects),
        "vertices": vertices,
        "bytes": out.stat().st_size,
        "output": str(out),
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[1] / "frontend" / "public" / "stage" / "Dhaaga.glb"))
    parser.add_argument("--out-dir", default=str(Path(__file__).resolve().parents[1] / "models" / "drapes"))
    parser.add_argument("--styles", default="nivi,seedha,atpoure,nauvari")
    parser.add_argument("--frames", type=int, default=36)
    parser.add_argument("--blend", type=float, default=0.55)
    args = parser.parse_args(argv)
    source = Path(args.source).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for style in [s.strip() for s in args.styles.split(",") if s.strip()]:
        results.append(bake_style(style, source, out_dir, args.frames, args.blend))
    print(json.dumps({"blender": bpy.app.version_string, "frames": args.frames, "blend": args.blend, "drapes": results}, indent=2))


if __name__ == "__main__":
    main()
