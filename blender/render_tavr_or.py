"""Blender 4.5 Headless Studio Render: SurgGate-RT 6-DOF Surgical Robot Arm + TAVR Catheter + Cutaway Heart on OR Table."""

import math
from pathlib import Path
import bpy
from mathutils import Vector

# Reset scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 48
scene.cycles.use_denoising = True
scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.render.filepath = str(Path(__file__).resolve().parents[1] / "docs/media/surggate_or_render.png")

# Dark obsidian OR world
world = bpy.data.worlds.new("OR_World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.012, 0.018, 0.032, 1.0)
bg.inputs[1].default_value = 0.6


def make_mat(name, color, metallic=0.0, roughness=0.4, emission=None, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 2.8
    return mat


mat_table = make_mat("OR_Table", (0.04, 0.06, 0.09), metallic=0.35, roughness=0.35)
mat_drape = make_mat("Sterile_Drape", (0.03, 0.16, 0.22), metallic=0.0, roughness=0.75)
mat_white = make_mat("Robot_White", (0.86, 0.90, 0.94), metallic=0.2, roughness=0.22)
mat_titanium = make_mat("Titanium", (0.45, 0.50, 0.56), metallic=0.9, roughness=0.2)
mat_carbon = make_mat("Carbon", (0.07, 0.09, 0.12), metallic=0.3, roughness=0.32)
mat_cyan_led = make_mat("Cyan_LED", (0.2, 0.75, 0.98), emission=(0.15, 0.75, 1.0))
mat_amber_led = make_mat("Amber_LED", (0.96, 0.62, 0.04), emission=(0.98, 0.60, 0.05))
mat_catheter = make_mat("Blue_Catheter", (0.10, 0.35, 0.92), metallic=0.15, roughness=0.25)
mat_heart = make_mat("Myocardium", (0.48, 0.06, 0.08), metallic=0.0, roughness=0.32)
mat_aorta = make_mat("Aorta_Glass", (0.65, 0.09, 0.11), metallic=0.0, roughness=0.22, alpha=0.45)
mat_stent = make_mat("Cobalt_Stent", (0.88, 0.92, 0.96), metallic=0.95, roughness=0.12)
mat_balloon = make_mat("Balloon", (0.22, 0.74, 0.97), metallic=0.0, roughness=0.12, emission=(0.08, 0.45, 0.85), alpha=0.55)


def add_cyl(name, p1, p2, radius, mat):
    v1, v2 = Vector(p1), Vector(p2)
    mid = (v1 + v2) / 2.0
    diff = v2 - v1
    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=radius, depth=diff.length, location=mid)
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = diff.to_track_quat("Z", "Y")
    obj.data.materials.append(mat)
    return obj


def add_curve_tube(name, pts, radius, mat):
    curve_data = bpy.data.curves.new(name=name + "_Curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = radius
    curve_data.bevel_resolution = 8
    spline = curve_data.splines.new("POLY")
    spline.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        spline.points[i].co = (p[0], p[1], p[2], 1.0)
    obj = bpy.data.objects.new(name, curve_data)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


# 1. Surgical Operating Table & Sterile Drape Surface
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.0, 0.0, -0.35), scale=(7.5, 4.2, 0.35))
bpy.context.active_object.data.materials.append(mat_table)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.5, 0.0, -0.14), scale=(5.2, 3.0, 0.08))
bpy.context.active_object.data.materials.append(mat_drape)

# 2. Full 6-DOF Articulated Surgical Robot Arm (Base -> Shoulder -> Elbow -> Wrist -> TAVR Delivery Handle)
add_cyl("Robot_Pedestal", (-2.6, -0.4, -0.15), (-2.6, -0.4, 0.55), 0.38, mat_white)
add_cyl("Robot_Turret_LED", (-2.6, -0.4, 0.55), (-2.6, -0.4, 0.63), 0.39, mat_cyan_led)
add_cyl("Robot_UpperArm", (-2.6, -0.4, 0.62), (-1.75, -0.15, 1.85), 0.16, mat_white)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22, location=(-1.75, -0.15, 1.85))
bpy.context.active_object.data.materials.append(mat_titanium)
add_cyl("Robot_Forearm", (-1.75, -0.15, 1.85), (-0.55, 0.05, 1.35), 0.13, mat_carbon)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.17, location=(-0.55, 0.05, 1.35))
bpy.context.active_object.data.materials.append(mat_titanium)

# Proximal TAVR Delivery Handle Actuator (held by robotic wrist)
add_cyl("Delivery_Handle", (-0.65, 0.05, 1.35), (0.25, 0.05, 1.05), 0.12, mat_white)
add_cyl("Handle_FlexRing", (-0.15, 0.05, 1.18), (-0.05, 0.05, 1.15), 0.135, mat_cyan_led)

# 3. Anatomical Beating Heart & Translucent Aortic Arch on Sterile Field
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=0.82, location=(1.75, 0.0, 0.65))
heart = bpy.context.active_object
heart.scale = (0.95, 0.85, 1.18)
heart.rotation_euler = (0.0, 0.25, 0.15)
heart.data.materials.append(mat_heart)

# Translucent Aortic Arch exiting top of heart
aorta_pts = [
    (1.70, 0.0, 1.25),
    (1.55, 0.0, 1.85),
    (1.15, 0.0, 2.10),
    (0.75, 0.0, 1.75),
    (0.65, 0.0, 0.65),
]
add_curve_tube("Aortic_Arch", aorta_pts, 0.22, mat_aorta)

# 4. Blue Transfemoral Delivery Catheter routed from Robotic Handle -> Aortic Arch -> Aortic Valve
cath_pts = [
    (0.25, 0.05, 1.05),
    (0.65, 0.02, 1.15),
    (0.75, 0.0, 1.75),
    (1.15, 0.0, 2.10),
    (1.55, 0.0, 1.85),
    (1.70, 0.0, 1.25),
]
add_curve_tube("TAVR_Catheter", cath_pts, 0.065, mat_catheter)

# 5. Cobalt-Chromium Stent-Valve + Inflating Balloon + QNX Virtual-Fixture Halo at Aortic Annulus
add_cyl("Stent_Valve", (1.70, 0.0, 1.02), (1.70, 0.0, 1.44), 0.21, mat_stent)
add_cyl("Deploy_Balloon", (1.70, 0.0, 0.96), (1.70, 0.0, 1.50), 0.17, mat_balloon)
bpy.ops.mesh.primitive_torus_add(major_radius=0.29, minor_radius=0.025, location=(1.70, 0.0, 1.28))
bpy.context.active_object.data.materials.append(mat_amber_led)

# 6. Studio 3-Point Medical Lighting & Camera
def add_light(name, loc, energy, color=(1, 1, 1), size=3.0):
    ld = bpy.data.lights.new(name=name, type="AREA")
    ld.energy = energy
    ld.color = color
    ld.size = size
    obj = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = (Vector((0.0, 0.0, 0.9)) - Vector(loc)).to_track_quat("-Z", "Y")


add_light("Key_Light", (2.5, -5.0, 5.5), 650, (1.0, 0.98, 0.95), 4.0)
add_light("Rim_Light", (-4.5, 4.0, 4.0), 420, (0.45, 0.82, 1.0), 3.5)
add_light("Fill_Light", (4.5, -2.5, 2.0), 220, (1.0, 0.75, 0.75), 3.0)

cam_data = bpy.data.cameras.new("MainCam")
cam_data.lens = 42
cam_obj = bpy.data.objects.new("MainCam", cam_data)
bpy.context.collection.objects.link(cam_obj)
cam_obj.location = (0.0, -5.8, 2.45)
cam_obj.rotation_mode = "QUATERNION"
cam_obj.rotation_quaternion = (Vector((-0.25, 0.0, 0.95)) - cam_obj.location).to_track_quat("-Z", "Y")
scene.camera = cam_obj

bpy.ops.render.render(write_still=True)
print("Rendered SurgGate-RT Blender 4.5 OR illustration successfully!")
