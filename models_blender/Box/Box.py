import bpy

# --- 1. Очистка сцены и старых данных ---
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

for mesh in bpy.data.meshes:
    bpy.data.meshes.remove(mesh)
for mat in bpy.data.materials:
    bpy.data.materials.remove(mat)

# --- 2. Создание материалов ---
def create_material(name, color, roughness=0.9):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Roughness'].default_value = roughness
    return mat

mat_wall = create_material("Wall_Mat", (0.3, 0.3, 0.35, 1.0)) # Темно-серый
mat_floor = create_material("Floor_Mat", (0.8, 0.8, 0.8, 1.0)) # Светло-серый

# --- 3. Параметры комнаты (в метрах) ---
room_size = 5.5
wall_height = 2.5
wall_thick = 0.2
floor_thick = 0.2

# --- 4. Создание пола ---
# Верхняя грань пола находится ровно на Z = 0.0
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -floor_thick / 2))
floor = bpy.context.active_object
floor.name = "Floor-col"  # Суффикс -col автоматически создаст коллизию в Godot
floor.scale = (room_size, room_size, floor_thick)
floor.data.materials.append(mat_floor)

# --- 5. Создание стен (встык, без пересечения углов) ---
# Задняя стена (полная ширина)
bpy.ops.mesh.primitive_cube_add(
    size=1, 
    location=(0, (room_size / 2) - (wall_thick / 2), wall_height / 2)
)
wall_back = bpy.context.active_object
wall_back.name = "Wall_Back-col"
wall_back.scale = (room_size, wall_thick, wall_height)
wall_back.data.materials.append(mat_wall)

# Длина боковых стен уменьшена на толщину задней стены, чтобы не было наложения
side_wall_length = room_size - wall_thick
side_wall_y_offset = -wall_thick / 2

# Левая стена
bpy.ops.mesh.primitive_cube_add(
    size=1, 
    location=(-(room_size / 2) + (wall_thick / 2), side_wall_y_offset, wall_height / 2)
)
wall_left = bpy.context.active_object
wall_left.name = "Wall_Left-col"
wall_left.scale = (wall_thick, side_wall_length, wall_height)
wall_left.data.materials.append(mat_wall)

# Правая стена
bpy.ops.mesh.primitive_cube_add(
    size=1, 
    location=((room_size / 2) - (wall_thick / 2), side_wall_y_offset, wall_height / 2)
)
wall_right = bpy.context.active_object
wall_right.name = "Wall_Right-col"
wall_right.scale = (wall_thick, side_wall_length, wall_height)
wall_right.data.materials.append(mat_wall)

# --- 6. Применение масштаба и Flat Shading ---
meshes = [floor, wall_back, wall_left, wall_right]

bpy.ops.object.select_all(action='DESELECT')
for obj in meshes:
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_flat()

# Сбрасываем Scale в (1, 1, 1) для корректной физики в Godot
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

# --- 7. Сборка в единый корень ---
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0))
root = bpy.context.active_object
root.name = "ROOM_ROOT"
root.empty_display_size = 0.5

for obj in meshes:
    obj.parent = root
    obj.matrix_parent_inverse = root.matrix_world.inverted()

print(f"✅ Комната {room_size}x{room_size}x{wall_height}м готова к экспорту в GLB!")
