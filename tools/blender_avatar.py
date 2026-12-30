"""Build a rigged SkinnedMesh + idle-animated GLB from Dhaaga.glb in Blender 4.5.18 LTS.

Usage:
  blender.exe -b --python tools/blender_avatar.py -- --in frontend/public/stage/Dhaaga.glb --out E:/Dhaaga-Saree-Studio/.cache/Dhaaga_rigged.glb
"""

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


BONES = [
    # (name, parent, head_xyz, tail_xyz) in Blender Z-up metres
    ("Hips", None, (0.0, 0.0, 0.90), (0.0, 0.0, 1.00)),
    ("Spine", "Hips", (0.0, 0.0, 1.00), (0.0, 0.0, 1.15)),
    ("Chest", "Spine", (0.0, 0.0, 1.15), (0.0, 0.0, 1.36)),
    ("Neck", "Chest", (0.0, 0.0, 1.36), (0.0, 0.0, 1.44)),
    ("Head", "Neck", (0.0, 0.0, 1.44), (0.0, 0.0, 1.65)),
    ("Shoulder.L", "Chest", (0.03, 0.0, 1.32), (0.14, 0.0, 1.33)),
    ("UpperArm.L", "Shoulder.L", (0.14, 0.0, 1.33), (0.21, 0.01, 1.08)),
    ("Forearm.L", "UpperArm.L", (0.21, 0.01, 1.08), (0.12, -0.14, 0.92)),
    ("Hand.L", "Forearm.L", (0.12, -0.14, 0.92), (0.05, -0.18, 0.90)),
    ("Shoulder.R", "Chest", (-0.03, 0.0, 1.32), (-0.14, 0.0, 1.33)),
    ("UpperArm.R", "Shoulder.R", (-0.14, 0.0, 1.33), (-0.23, 0.01, 1.07)),
    ("Forearm.R", "UpperArm.R", (-0.23, 0.01, 1.07), (-0.25, -0.02, 0.84)),
    ("Hand.R", "Forearm.R", (-0.25, -0.02, 0.84), (-0.25, -0.04, 0.72)),
    ("Thigh.L", "Hips", (0.09, 0.0, 0.88), (0.09, 0.0, 0.48)),
    ("Shin.L", "Thigh.L", (0.09, 0.0, 0.48), (0.09, 0.0, 0.08)),
    ("Foot.L", "Shin.L", (0.09, 0.0, 0.08), (0.09, -0.12, 0.01)),
    ("Thigh.R", "Hips", (-0.09, 0.0, 0.88), (-0.09, 0.0, 0.48)),
    ("Shin.R", "Thigh.R", (-0.09, 0.0, 0.48), (-0.09, 0.0, 0.08)),
    ("Foot.R", "Shin.R", (-0.09, 0.0, 0.08), (-0.09, -0.12, 0.01)),
]


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def create_armature():
    arm_data = bpy.data.armatures.new("DhaagaRigData")
    arm_obj = bpy.data.objects.new("DhaagaRig", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    ebones = {}
    for name, parent, head, tail in BONES:
        b = arm_data.edit_bones.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent and parent in ebones:
            b.parent = ebones[parent]
        ebones[name] = b

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def assign_smooth_weights(mesh_obj, arm_obj):
    """Assign smooth inverse-distance weights to the 19 humanoid bones."""
    # Compute bone midpoints in mesh local space
    inv_mat = mesh_obj.matrix_world.inverted()
    bone_pts = []
    for name, _, head, tail in BONES:
        vg = mesh_obj.vertex_groups.get(name) or mesh_obj.vertex_groups.new(name=name)
        mid = inv_mat @ (arm_obj.matrix_world @ ((Vector(head) + Vector(tail)) * 0.5))
        bone_pts.append((vg, mid))

    for v in mesh_obj.data.vertices:
        dists = []
        for vg, mid in bone_pts:
            d = (v.co - mid).length
            dists.append((d, vg))
        dists.sort(key=lambda x: x[0])
        top = dists[:4]
        weights = [1.0 / ((d + 0.03) ** 2.2) for d, _ in top]
        total = sum(weights) or 1.0
        for w, (_, vg) in zip(weights, top):
            vg.add([v.index], w / total, "REPLACE")

    mod = mesh_obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj


def add_idle_animation(arm_obj):
    """Add subtle 4-second breathing & natural head/shoulder idle motion."""
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 96

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    arm_obj.animation_data_create()
    action = bpy.data.actions.new(name="Idle")
    arm_obj.animation_data.action = action

    chest = arm_obj.pose.bones["Chest"]
    head = arm_obj.pose.bones["Head"]
    chest.rotation_mode = "XYZ"
    head.rotation_mode = "XYZ"

    for frame, t in ((1, 0.0), (24, 0.25), (48, 0.5), (72, 0.75), (96, 1.0)):
        ang = math.sin(t * 2.0 * math.pi)
        chest.rotation_euler = (0.014 * ang, 0.0, 0.0)
        head.rotation_euler = (-0.015 * ang, 0.022 * math.sin(t * math.pi), 0.008 * math.sin(t * 2.0 * math.pi))
        chest.keyframe_insert(data_path="rotation_euler", frame=frame)
        head.keyframe_insert(data_path="rotation_euler", frame=frame)

    for bname, amp in (("Shoulder.L", 0.010), ("Shoulder.R", -0.010), ("Forearm.L", 0.018), ("Forearm.R", 0.018)):
        pb = arm_obj.pose.bones.get(bname)
        if pb:
            pb.rotation_mode = "XYZ"
            for frame, t in ((1, 0.0), (48, 0.5), (96, 1.0)):
                pb.rotation_euler = (amp * math.sin(t * 2.0 * math.pi), 0.0, 0.0)
                pb.keyframe_insert(data_path="rotation_euler", frame=frame)

    bpy.ops.object.mode_set(mode="OBJECT")


def enhance_materials_and_blink(meshes):
    """Improve skin roughness/subsurface, corneal eye reflections, and add Blink shape key."""
    for m in meshes:
        for mat in (m.data.materials or []):
            if not mat or not mat.use_nodes or not mat.node_tree:
                continue
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf:
                continue
            low_name = (m.name + " " + mat.name).lower()
            if any(k in low_name for k in ("porcelain", "head", "skin")):
                if "Roughness" in bsdf.inputs:
                    bsdf.inputs["Roughness"].default_value = 0.56
                if "Specular IOR Level" in bsdf.inputs:
                    bsdf.inputs["Specular IOR Level"].default_value = 0.36
                if "Subsurface Weight" in bsdf.inputs:
                    bsdf.inputs["Subsurface Weight"].default_value = 0.16
            elif "eye" in low_name:
                if "Roughness" in bsdf.inputs:
                    bsdf.inputs["Roughness"].default_value = 0.05
                if "Coat Weight" in bsdf.inputs:
                    bsdf.inputs["Coat Weight"].default_value = 0.65

        if m.name == "Eyes" and len(m.data.vertices) > 0:
            basis = m.shape_key_add(name="Basis", from_mix=False)
            blink = m.shape_key_add(name="Blink", from_mix=False)
            zs = [v.co.z for v in m.data.vertices]
            mid_z = 0.5 * (min(zs) + max(zs))
            for i, v in enumerate(m.data.vertices):
                blink.data[i].co = (v.co.x, v.co.y, mid_z + 0.15 * (v.co.z - mid_z))
            for frame, val in ((1, 0.0), (42, 0.0), (46, 1.0), (50, 0.0), (96, 0.0)):
                blink.value = val
                blink.keyframe_insert(data_path="value", frame=frame)


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="src", type=Path, required=True)
    parser.add_argument("--out", dest="dst", type=Path, required=True)
    args = parser.parse_args(argv)

    clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(args.src))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    arm_obj = create_armature()
    for m in meshes:
        m.parent = arm_obj
        assign_smooth_weights(m, arm_obj)
    enhance_materials_and_blink(meshes)
    add_idle_animation(arm_obj)

    args.dst.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(args.dst),
        export_format="GLB",
        export_skins=True,
        export_animations=True,
        export_apply=False,
        export_materials="EXPORT",
    )
    print(f"Exported rigged GLB to {args.dst} ({args.dst.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
