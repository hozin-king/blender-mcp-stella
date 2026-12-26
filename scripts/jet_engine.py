"""Mesin jet cutaway prosedural untuk Blender headless (bpy).

Jalankan:
  blender -b --python scripts/jet_engine.py -- --out output/frames \
      --start 1 --end 72 --width 540 --height 960 --engine eevee

Semua bentuk dibuat dari kode (tanpa aset luar): kipas depan, 3 tahap
kompresor, poros, turbin emas, casing separuh terbuka (cutaway),
dudukan, lantai, dinding latar, kamera mengorbit pelan.
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="output/frames")
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--end", type=int, default=72)
    p.add_argument("--width", type=int, default=540)
    p.add_argument("--height", type=int, default=960)
    p.add_argument("--engine", default="eevee", choices=["eevee", "cycles"])
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--save-blend", default="")
    return p.parse_args(argv)


def mat(name, color, metallic=0.9, roughness=0.35, emission=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        for key in ("Emission Color", "Emission"):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (*emission, 1.0)
                break
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 2.0
    return m


def link(obj, material=None, parent=None):
    if material:
        obj.data.materials.append(material)
    if parent:
        obj.parent = parent
    return obj


def cyl(name, radius, depth, loc, material, parent=None, vertices=48):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=depth, location=loc,
        rotation=(0, math.radians(90), 0))  # sumbu Z -> X
    obj = bpy.context.object
    obj.name = name
    return link(obj, material, parent)


def cone(name, r1, r2, depth, loc, material, parent=None):
    bpy.ops.mesh.primitive_cone_add(
        vertices=48, radius1=r1, radius2=r2, depth=depth, location=loc,
        rotation=(0, math.radians(90), 0))
    obj = bpy.context.object
    obj.name = name
    return link(obj, material, parent)


def torus(name, major, minor, loc, material, parent=None):
    bpy.ops.mesh.primitive_torus_add(
        major_segments=64, minor_segments=16, major_radius=major,
        minor_radius=minor, location=loc, rotation=(0, math.radians(90), 0))
    obj = bpy.context.object
    obj.name = name
    return link(obj, material, parent)


def box(name, dims, loc, material, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return link(obj, material)


def blade_mesh(name, r0, r1, chord, twist0, twist1, thick=0.018):
    """Satu bilah terpuntir: penampang di r0 dan r1, sumbu radial = Z lokal."""
    def section(r, twist):
        c, s = math.cos(twist), math.sin(twist)
        pts = [(-chord / 2, -thick / 2), (chord / 2, -thick / 2),
               (chord / 2, thick / 2), (-chord / 2, thick / 2)]
        # chord di bidang X-Y lokal, dipuntir mengelilingi Z
        return [(x * c - y * s, x * s + y * c, r) for x, y in pts]
    verts = section(r0, twist0) + section(r1, twist1)
    faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1),
             (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def blade_ring(name, x, count, r0, r1, chord, material, parent,
               twist=0.7):
    me = blade_mesh(name + "Mesh", r0, r1, chord, twist, twist * 0.45)
    for i in range(count):
        obj = bpy.data.objects.new(f"{name}_{i:02d}", me)
        bpy.context.collection.objects.link(obj)
        obj.location = (x, 0, 0)
        obj.rotation_euler = (2 * math.pi * i / count, 0, 0)
        link(obj, material if i == 0 else None, parent)


def half_shell(name, profile, material, segments=40):
    """Casing separuh atas (cutaway) dari profil (x, radius)."""
    verts, faces = [], []
    for x, r in profile:
        for i in range(segments + 1):
            a = -0.58 * math.pi + 1.16 * math.pi * i / segments  # separuh belakang (+y): isi terbuka ke kamera
            verts.append((x, r * math.cos(a), r * math.sin(a)))
    ring = segments + 1
    for j in range(len(profile) - 1):
        for i in range(segments):
            a = j * ring + i
            faces.append((a, a + ring, a + ring + 1, a + 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    mod = obj.modifiers.new("Tebal", "SOLIDIFY")
    mod.thickness = 0.05
    for poly in me.polygons:
        poly.use_smooth = True
    return link(obj, material)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    baja = mat("Baja", (0.55, 0.58, 0.62), 1.0, 0.28)
    baja_gelap = mat("BajaGelap", (0.16, 0.17, 0.19), 0.9, 0.42)
    casing = mat("Casing", (0.30, 0.33, 0.38), 0.95, 0.32)
    emas = mat("EmasTurbin", (0.85, 0.55, 0.18), 1.0, 0.25)
    tembaga = mat("Tembaga", (0.72, 0.35, 0.16), 1.0, 0.3)
    lantai_m = mat("Lantai", (0.10, 0.11, 0.13), 0.2, 0.55)
    dinding_m = mat("Dinding", (0.20, 0.23, 0.28), 0.1, 0.8)
    aksen = mat("AksenBiru", (0.05, 0.25, 0.6), 0.4, 0.4,
                emission=(0.1, 0.4, 1.0))

    # --- Rotor (berputar): kipas + kompresor + poros + turbin ---
    rotor = bpy.data.objects.new("Rotor", None)
    bpy.context.collection.objects.link(rotor)

    blade_ring("Kipas", -1.55, 22, 0.28, 1.08, 0.34, baja, rotor, twist=0.85)
    cone("Spinner", 0.30, 0.02, 0.75, (-1.95, 0, 0), baja_gelap, rotor)
    cyl("HubKipas", 0.30, 0.35, (-1.55, 0, 0), baja_gelap, rotor)
    for i, (x, r) in enumerate([(-1.05, 0.78), (-0.62, 0.66), (-0.22, 0.55)]):
        cyl(f"DiskKompresor{i}", r * 0.55, 0.16, (x, 0, 0), baja_gelap, rotor)
        blade_ring(f"Kompresor{i}", x, 28, r * 0.5, r, 0.20, baja, rotor,
                   twist=0.6)
    cyl("Poros", 0.13, 3.6, (0.15, 0, 0), tembaga, rotor)
    for i, (x, r) in enumerate([(1.05, 0.62), (1.45, 0.72)]):
        cyl(f"DiskTurbin{i}", r * 0.55, 0.18, (x, 0, 0), baja_gelap, rotor)
        blade_ring(f"Turbin{i}", x, 30, r * 0.5, r, 0.18, emas, rotor,
                   twist=-0.65)
    cone("KerucutBuang", 0.42, 0.05, 1.0, (2.15, 0, 0), baja, rotor)

    # --- Stator / casing cutaway ---
    half_shell("CasingAtas",
               [(-1.95, 1.18), (-1.55, 1.22), (-0.6, 1.02), (0.4, 0.92),
                (1.3, 0.98), (1.95, 1.05)], casing)
    torus("BibirIntake", 1.16, 0.09, (-1.92, 0, 0), baja)
    torus("RingBelakang", 1.0, 0.06, (1.92, 0, 0), baja_gelap)
    for x, r in [(-1.05, 0.86), (-0.62, 0.74), (-0.22, 0.63), (1.25, 0.80)]:
        torus(f"RingStator{x}", r, 0.035, (x, 0, 0), baja_gelap)
    # pipa bahan bakar + kabel aksen di sisi casing
    for i, z in enumerate((0.95, 0.78)):
        cyl(f"Pipa{i}", 0.045, 2.6, (0.1, 0.58, z), tembaga if i else aksen,
            vertices=20)

    # --- Dudukan + lantai + dinding ---
    box("AlasDudukan", (3.4, 1.5, 0.16), (0, 0, -1.95), baja_gelap)
    for x in (-1.1, 1.1):
        box(f"Kaki{x}", (0.22, 0.9, 1.15), (x, 0, -1.32), baja_gelap)
        box(f"Lengan{x}", (0.18, 0.18, 0.85), (x, 0, -0.95), baja,
            rot=(0, math.radians(18 if x < 0 else -18), 0))
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -2.05))
    link(bpy.context.object, lantai_m).name = "Lantai"
    box("Dinding", (16, 0.3, 9), (0, 5.2, 1.2), dinding_m)
    for x in (-4.5, -1.5, 1.5, 4.5):
        box(f"PanelDinding{x}", (0.06, 0.06, 8.4), (x, 5.0, 1.2), baja_gelap)
    bpy.ops.object.text_add(location=(-1.15, 4.95, 2.9),
                            rotation=(math.radians(90), 0, 0))
    teks = bpy.context.object
    teks.name = "TeksDinding"
    teks.data.body = "HOZIN"
    teks.data.size = 0.85
    teks.data.extrude = 0.04
    teks.data.materials.append(mat("TeksPutih", (0.9, 0.92, 0.95), 0.1, 0.5))

    # --- Cahaya + dunia ---
    world = bpy.data.worlds.new("Dunia")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (
        0.035, 0.045, 0.07, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.7

    def light(name, kind, loc, energy, color=(1, 1, 1), size=4):
        data = bpy.data.lights.new(name, kind)
        data.energy = energy
        data.color = color
        if kind == "AREA":
            data.size = size
        obj = bpy.data.objects.new(name, data)
        bpy.context.collection.objects.link(obj)
        obj.location = loc
        return obj

    key = light("KeyLight", "AREA", (-5, -6, 6), 900, size=6)
    key.rotation_euler = (Vector((0, 0, 0)) - key.location).to_track_quat(
        "-Z", "Y").to_euler()
    light("RimBiru", "POINT", (5, 3, 3.5), 260, color=(0.35, 0.55, 1.0))
    light("IsiDepan", "POINT", (-4, -5, 0.5), 320, color=(1.0, 0.9, 0.8))

    # --- Kamera mengorbit + animasi rotor ---
    target = bpy.data.objects.new("TargetKamera", None)
    bpy.context.collection.objects.link(target)
    target.location = (0.1, 0, -0.15)
    cam_data = bpy.data.cameras.new("Kamera")
    cam_data.lens = 38
    cam = bpy.data.objects.new("Kamera", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    con = cam.constraints.new("TRACK_TO")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"

    scene.frame_start, scene.frame_end = 1, 72
    scene.render.fps = 24
    for frame, sudut, jarak, tinggi in [(1, -42, 9.3, 2.2),
                                        (36, -30, 8.5, 1.4),
                                        (72, -17, 9.1, 2.6)]:
        a = math.radians(sudut)
        cam.location = (jarak * math.sin(a), -jarak * math.cos(a), tinggi)
        cam.keyframe_insert("location", frame=frame)
    rotor.rotation_euler = (0, 0, 0)
    rotor.keyframe_insert("rotation_euler", frame=1)
    rotor.rotation_euler = (math.radians(720), 0, 0)
    rotor.keyframe_insert("rotation_euler", frame=72)
    for obj in (cam, rotor):
        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
    return scene


def main():
    args = parse_args()
    scene = build()
    r = scene.render
    if args.engine == "cycles":
        r.engine = "CYCLES"
        scene.cycles.samples = args.samples
        scene.cycles.device = "CPU"
        scene.cycles.use_denoising = False
    else:
        for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                r.engine = engine
                break
            except TypeError:
                continue
        if hasattr(scene, "eevee"):
            scene.eevee.taa_render_samples = max(4, args.samples)
    r.resolution_x, r.resolution_y = args.width, args.height
    r.resolution_percentage = 100
    r.image_settings.file_format = "PNG"
    os.makedirs(args.out, exist_ok=True)
    r.filepath = os.path.join(os.path.abspath(args.out), "frame_")
    scene.frame_start, scene.frame_end = args.start, args.end
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save_blend))
    bpy.ops.render.render(animation=True)
    print(f"SELESAI render {args.start}-{args.end} -> {args.out}")


if __name__ == "__main__":
    main()
