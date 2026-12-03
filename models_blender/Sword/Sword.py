import bpy
import math
import bmesh
from mathutils import Vector, Matrix

# Очистка сцены
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

def create_material(name, color, metallic=0.0, roughness=0.8):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    mat.node_tree.links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

mat_blade = create_material("Blade_Mat", (0.7, 0.7, 0.75, 1.0), metallic=0.8, roughness=0.4)
mat_guard = create_material("Guard_Mat", (0.8, 0.6, 0.2, 1.0), metallic=0.6, roughness=0.5)
mat_grip = create_material("Grip_Mat", (0.25, 0.1, 0.05, 1.0), metallic=0.0, roughness=0.9)

sword_parts = []

# 1. Лезвие
mesh = bpy.data.meshes.new("BladeMesh")
blade = bpy.data.objects.new("Blade", mesh)
bpy.context.collection.objects.link(blade)
bm = bmesh.new()

v0 = bm.verts.new((-0.175,  0,     0.9))
v1 = bm.verts.new(( 0,      0.049, 0.9))
v2 = bm.verts.new(( 0.175,  0,     0.9))
v3 = bm.verts.new(( 0,     -0.049, 0.9))

v4 = bm.verts.new((-0.175,  0,     2.6))
v5 = bm.verts.new(( 0,      0.049, 2.6))
v6 = bm.verts.new(( 0.175,  0,     2.6))
v7 = bm.verts.new(( 0,     -0.049, 2.6))

bm.faces.new((v0, v1, v5, v4))
bm.faces.new((v1, v2, v6, v5))
bm.faces.new((v2, v3, v7, v6))
bm.faces.new((v3, v0, v4, v7))
bm.faces.new((v0, v1, v2, v3))
bm.faces.new((v4, v5, v6, v7))

bm.to_mesh(mesh)
bm.free()
blade.data.materials.append(mat_blade)
sword_parts.append(blade)

# 2. Кончик лезвия
bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=0.175, depth=0.5, location=(0, 0, 2.85))
tip = bpy.context.active_object
tip.scale = (1.0, 0.28, 1.0)
tip.data.materials.append(mat_blade)
sword_parts.append(tip)

# 3. Гарда
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.95))
guard = bpy.context.active_object
guard.scale = (0.8, 0.2, 0.1)
guard.data.materials.append(mat_guard)
sword_parts.append(guard)

# 4. Рукоять (центр на Z = 0.6)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.12, depth=0.6, location=(0, 0, 0.6))
grip = bpy.context.active_object
grip.data.materials.append(mat_grip)
sword_parts.append(grip)

# 5. Навершие
bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.18, location=(0, 0, 0.18))
pommel = bpy.context.active_object
pommel.data.materials.append(mat_guard)
sword_parts.append(pommel)

# Объединение в один объект
bpy.ops.object.select_all(action='DESELECT')
for part in sword_parts:
    part.select_set(True)
    
bpy.context.view_layer.objects.active = grip
bpy.ops.object.join()

final_sword = bpy.context.active_object
final_sword.name = "Cat_Sword"

# Масштабируем до 0.55 м
TARGET_SWORD_LENGTH = 0.55
world_verts = [final_sword.matrix_world @ v.co for v in final_sword.data.vertices]
current_length = max(v.z for v in world_verts) - min(v.z for v in world_verts)
scale_factor = TARGET_SWORD_LENGTH / current_length

final_sword.scale = (scale_factor, scale_factor, scale_factor)

# Поворачиваем меч лезвием вперёд (вдоль -Y в Blender = -Z в Godot)
# Пивот остаётся ровно в центре рукояти!
final_sword.rotation_euler = (math.radians(90), math.radians(90), 0)

# Применяем масштаб и поворот (оси меча теперь согласованы с лапкой котика)
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

# Ставим в мировой ноль (0, 0, 0), чтобы при экспорте в Godot он встал ровно в лапку
final_sword.location = (0, 0, 0)

bpy.ops.object.shade_flat()
print("✅ Меч ориентирован вперёд и готов к экспорту в Godot!")

