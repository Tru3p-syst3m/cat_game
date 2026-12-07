import bpy
import bmesh
import math
from mathutils import Vector, Matrix


# ============================================================
# НАСТРОЙКИ — меняй здесь, остальное трогать не нужно
# ============================================================
BUILD_MODEL = True       # True — пересобрать модель (части котика пересоздаются)
CLEAN_SCENE = False      # True — удалить ВСЁ в сцене перед сборкой (камеры, свет и т.д.)

# Какие анимации пересоздать при запуске. Порядок не важен.
# Пустой кортеж () — анимации не трогать.
ANIMATIONS = ("Idle", "Walk", "Attack_1", "Attack_2", "Block", "Dash")

# ============================================================
# КОНСТАНТЫ
# ============================================================
PARTS = ("Cat_Body", "Cat_Head", "Ear_Left", "Ear_Right", "Hand_Left", "Hand_Right")
CAT_PART_NAMES = PARTS + ("CAT_ROOT",)
REST_POSE_KEY = "cat_rest_pose"


# ============================================================
# УТИЛИТЫ АНИМАЦИИ (бывший anim_utils.py)
# ============================================================
def save_rest_pose():
    """Сохраняет текущую позу как эталон. Вызывается автоматически после сборки модели."""
    data = {}
    for name in PARTS:
        obj = bpy.data.objects.get(name)
        if not obj:
            continue
        data[name] = {
            "location": tuple(obj.location),
            "rotation_euler": tuple(obj.rotation_euler),
            "scale": tuple(obj.scale),
        }
    bpy.context.scene[REST_POSE_KEY] = data
    print(f"Эталонная поза сохранена ({len(data)} частей).")


def reset_cat_pose():
    """Возвращает все части в эталонную позу. NLA-треки глушатся, но не удаляются."""
    rest = bpy.context.scene.get(REST_POSE_KEY)
    if rest is None:
        print("ВНИМАНИЕ: эталон не сохранён. Сохраняю текущую позу как эталон.")
        save_rest_pose()
        rest = bpy.context.scene[REST_POSE_KEY]

    for name in PARTS:
        obj = bpy.data.objects.get(name)
        if not obj:
            continue
        ad = obj.animation_data
        if ad:
            ad.action = None
            for track in ad.nla_tracks:
                track.mute = True
        pose = rest.get(name)
        if not pose:
            continue
        obj.location = pose["location"]
        obj.rotation_euler = pose["rotation_euler"]
        obj.scale = pose["scale"]


def save_to_nla(anim_name):
    """Упаковывает активные экшены в NLA-треки с перезаписью по имени.
    Треки создаются приглушёнными; для экспорта в Godot используйте Animation Mode = 'Actions'."""
    for name in PARTS:
        obj = bpy.data.objects.get(name)
        if not obj or not obj.animation_data:
            continue
        ad = obj.animation_data
        action = ad.action
        if action is None:
            continue

        # Blender 4.4+ slotted actions: запоминаем слот до очистки активного экшена
        slot = getattr(ad, "action_slot", None)

        # Удаляем старый трек с этим именем — освобождает прежний экшен из стрипа
        for track in list(ad.nla_tracks):
            if track.name == anim_name:
                ad.nla_tracks.remove(track)

        # Удаляем старый экшен с этим именем, если он никем не используется
        full = f"{anim_name}_{name}"
        old = bpy.data.actions.get(full)
        if old is not None and old is not action and old.users == 0:
            bpy.data.actions.remove(old)

        action.name = full

        track = ad.nla_tracks.new()
        track.name = anim_name
        strip = track.strips.new(name=anim_name, start=1, action=action)
        strip.name = anim_name

        # Явно назначаем слот на стрип (Blender 4.4+)
        if slot is not None and hasattr(strip, "action_slot"):
            try:
                strip.action_slot = slot
            except (TypeError, AttributeError, RuntimeError):
                pass

        track.mute = True
        ad.action = None

    print(f"Анимация '{anim_name}' сохранена в NLA.")


# ============================================================
# СБОРКА МОДЕЛИ (бывший cat_model.py)
# ============================================================
def create_material(name, color):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Roughness'].default_value = 0.9
    out = nodes.new(type='ShaderNodeOutputMaterial')
    mat.node_tree.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat


def create_capsule_body(radius, cyl_height, dome_height, segments=12):
    mesh = bpy.data.meshes.new("BodyMesh")
    obj = bpy.data.objects.new("Cat_Body", mesh)
    bpy.context.collection.objects.link(obj)

    bm = bmesh.new()

    verts_bottom = [
        bm.verts.new((radius * math.cos(2 * math.pi * i / segments),
                      radius * math.sin(2 * math.pi * i / segments), 0.0))
        for i in range(segments)
    ]
    verts_top = [
        bm.verts.new((radius * math.cos(2 * math.pi * i / segments),
                      radius * math.sin(2 * math.pi * i / segments), cyl_height))
        for i in range(segments)
    ]

    dome_rings = []
    for r_idx in range(1, 4):
        phi = (math.pi / 2.0) * (r_idx / 3.0)
        z = cyl_height + dome_height * math.sin(phi)
        r = radius * math.cos(phi)
        ring = [
            bm.verts.new((r * math.cos(2 * math.pi * i / segments),
                          r * math.sin(2 * math.pi * i / segments), z))
            for i in range(segments)
        ]
        dome_rings.append(ring)

    top_vert = bm.verts.new((0.0, 0.0, cyl_height + dome_height))

    for i in range(segments):
        n = (i + 1) % segments
        bm.faces.new((verts_bottom[i], verts_bottom[n], verts_top[n], verts_top[i]))
        bm.faces.new((verts_top[i], verts_top[n], dome_rings[0][n], dome_rings[0][i]))

    for r_idx in range(len(dome_rings) - 1):
        ring1 = dome_rings[r_idx]
        ring2 = dome_rings[r_idx + 1]
        for i in range(segments):
            n = (i + 1) % segments
            bm.faces.new((ring1[i], ring1[n], ring2[n], ring2[i]))

    for i in range(segments):
        n = (i + 1) % segments
        bm.faces.new((dome_rings[-1][i], dome_rings[-1][n], top_vert))

    bm.faces.new(verts_bottom)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    bm.to_mesh(mesh)
    bm.free()
    return obj


def build_model():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    if CLEAN_SCENE:
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False)
    else:
        for name in CAT_PART_NAMES:
            obj = bpy.data.objects.get(name)
            if obj:
                bpy.data.objects.remove(obj, do_unlink=True)

    # Уборка orphan-данных от предыдущей сборки — иначе появятся .001
    for name in ("BodyMesh", "Cat_Head_Mesh", "Ear_Left_Mesh", "Ear_Right_Mesh",
                 "Hand_Left_Mesh", "Hand_Right_Mesh"):
        old = bpy.data.meshes.get(name)
        if old and old.users == 0:
            bpy.data.meshes.remove(old)
    for name in ("Head_Mat", "Body_Mat"):
        old = bpy.data.materials.get(name)
        if old and old.users == 0:
            bpy.data.materials.remove(old)

    # --- Материалы ---
    mat_head = create_material("Head_Mat", (0.15, 0.1, 0.05, 1.0))
    mat_body = create_material("Body_Mat", (0.05, 0.02, 0.1, 1.0))

    # --- Тело ---
    body = create_capsule_body(radius=0.6, cyl_height=1.25, dome_height=0.6)
    body.data.materials.append(mat_body)

    # --- Голова ---
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=16, ring_count=10, radius=0.95, location=(0, 0, 2.85),
    )
    head = bpy.context.active_object
    head.name = "Cat_Head"
    head.data.name = "Cat_Head_Mesh"
    head.scale = (1.15, 1.0, 0.9)
    head.data.materials.append(mat_head)

    # --- Уши ---
    bpy.ops.mesh.primitive_cone_add(
        vertices=4, radius1=0.55, depth=1.1, location=(-0.6, 0, 3.6),
    )
    ear_l = bpy.context.active_object
    ear_l.name = "Ear_Left"
    ear_l.data.name = "Ear_Left_Mesh"
    ear_l.rotation_euler = (0.0, math.radians(-20), math.radians(-25))
    ear_l.scale = (1.2, 0.6, 1.0)
    ear_l.data.materials.append(mat_head)

    bpy.ops.mesh.primitive_cone_add(
        vertices=4, radius1=0.55, depth=1.1, location=(0.6, 0, 3.6),
    )
    ear_r = bpy.context.active_object
    ear_r.name = "Ear_Right"
    ear_r.data.name = "Ear_Right_Mesh"
    ear_r.rotation_euler = (0.0, math.radians(20), math.radians(25))
    ear_r.scale = (1.2, 0.6, 1.0)
    ear_r.data.materials.append(mat_head)

    # --- Ручки (гранёные шарики) ---
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=5, ring_count=4, radius=0.25, location=(-1.0, 0, 0.9),
    )
    arm_l = bpy.context.active_object
    arm_l.name = "Hand_Left"
    arm_l.data.name = "Hand_Left_Mesh"
    arm_l.data.materials.append(mat_body)

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=5, ring_count=4, radius=0.25, location=(1.0, 0, 0.9),
    )
    arm_r = bpy.context.active_object
    arm_r.name = "Hand_Right"
    arm_r.data.name = "Hand_Right_Mesh"
    arm_r.data.materials.append(mat_body)

    mesh_objects = [body, head, ear_l, ear_r, arm_l, arm_r]

    # --- Flat shading ---
    bpy.ops.object.select_all(action='DESELECT')
    for obj in mesh_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.shade_flat()

    # --- Нормализация до 1 метра ---
    min_z, max_z = float('inf'), float('-inf')
    for obj in mesh_objects:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_z = min(min_z, wc.z)
            max_z = max(max_z, wc.z)

    current_height = max_z - min_z
    scale_factor = 1.0 / current_height
    print(f"Текущая высота: {current_height:.4f} м | Коэф: {scale_factor:.4f}")

    S = Matrix.Scale(scale_factor, 4)
    for obj in mesh_objects:
        obj.matrix_world = S @ obj.matrix_world

    bpy.ops.object.select_all(action='DESELECT')
    for obj in mesh_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Страховка: гарантированно на пол (Z = 0)
    min_z_final = min(
        (obj.matrix_world @ Vector(c)).z
        for obj in mesh_objects for c in obj.bound_box
    )
    if abs(min_z_final) > 1e-6:
        for obj in mesh_objects:
            obj.location.z -= min_z_final
        bpy.ops.object.select_all(action='DESELECT')
        for obj in mesh_objects:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.transform_apply(location=True)

    min_z, max_z = float('inf'), float('-inf')
    for obj in mesh_objects:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_z = min(min_z, wc.z)
            max_z = max(max_z, wc.z)
    print(f"Высота: {max_z - min_z:.4f} м | Низ на Z = {min_z:+.6f}")

    # --- Origins ---
    def set_origin_to_world(obj, world_point):
        bpy.context.view_layer.objects.active = obj
        old = obj.matrix_world.translation.copy()
        delta = Vector(world_point) - old
        obj.data.transform(Matrix.Translation(-delta))
        obj.location = world_point

    def set_origin_to_bottom(obj):
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        cx = (min(c.x for c in corners) + max(c.x for c in corners)) / 2.0
        cy = (min(c.y for c in corners) + max(c.y for c in corners)) / 2.0
        cz = min(c.z for c in corners)
        set_origin_to_world(obj, (cx, cy, cz))

    def set_origin_to_center(obj):
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        center = sum(corners, Vector()) / 8.0
        set_origin_to_world(obj, center)

    set_origin_to_bottom(body)
    set_origin_to_center(head)
    set_origin_to_bottom(ear_l)
    set_origin_to_bottom(ear_r)
    set_origin_to_center(arm_l)
    set_origin_to_center(arm_r)

    # --- Родитель + разворот ---
    bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = "CAT_ROOT"
    root.empty_display_size = 0.2

    for obj in mesh_objects:
        obj.parent = root
        obj.matrix_parent_inverse = root.matrix_world.inverted()

    # Разворот на 180° вокруг Z: в glTF (+Y up) forward = -Z.
    root.rotation_euler = (0.0, 0.0, math.radians(180))
    bpy.context.view_layer.update()

    # Запекаем поворот в геометрию детей, root сбрасываем в нули
    for obj in mesh_objects:
        mw = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = mw

    root.rotation_euler = (0.0, 0.0, 0.0)

    bpy.ops.object.select_all(action='DESELECT')
    for obj in mesh_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    for obj in mesh_objects:
        obj.parent = root
        obj.matrix_parent_inverse = root.matrix_world.inverted()

    # Эталонная поза нужна всем анимациям — сохраняем сразу после сборки
    save_rest_pose()
    print("Котик готов.")


# ============================================================
# ОБЩИЕ ХЕЛПЕРЫ ДЛЯ АНИМАЦИЙ
# ============================================================
def _get_cat_objects():
    names = ("Cat_Body", "Cat_Head", "Ear_Left", "Ear_Right", "Hand_Left", "Hand_Right")
    objs = [bpy.data.objects.get(n) for n in names]
    if any(o is None for o in objs):
        missing = [n for n, o in zip(names, objs) if o is None]
        raise RuntimeError(f"Не найдены части котика: {missing}. Включи BUILD_MODEL = True.")
    return objs


def _begin_animation(total_frames, fps=24):
    """Общая подготовка: сброс позы, парентинг ушей, настройка сцены.
    Возвращает (body, head, ear_l, ear_r, arm_l, arm_r)."""
    reset_cat_pose()

    body, head, ear_l, ear_r, arm_l, arm_r = _get_cat_objects()

    for ear in (ear_l, ear_r):
        if ear.parent != head:
            ear.parent = head
            ear.matrix_parent_inverse = head.matrix_world.inverted()

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = fps

    return body, head, ear_l, ear_r, arm_l, arm_r


def _finish_animation(anim_name):
    bpy.context.scene.frame_set(1)
    save_to_nla(anim_name)
    print(f"✅ '{anim_name}' готов и упакован в NLA.")


def _smooth(t):
    return t * t * (3.0 - 2.0 * t)


def _orbit_pos(angle_deg, radius):
    rad = math.radians(angle_deg)
    return radius * math.sin(rad), -radius * math.cos(rad)


# ============================================================
# АНИМАЦИЯ: IDLE
# ============================================================
def build_idle():
    body, head, ear_l, ear_r, arm_l, arm_r = _begin_animation(total_frames=49)
    scene = bpy.context.scene

    rest = scene[REST_POSE_KEY]
    head_base = Vector(rest["Cat_Head"]["location"])
    arm_l_base = Vector(rest["Hand_Left"]["location"])
    arm_r_base = Vector(rest["Hand_Right"]["location"])

    CYCLE = 48
    TOTAL_FRAMES = CYCLE + 1

    prefs = bpy.context.preferences.edit
    old_interp = prefs.keyframe_new_interpolation_type
    prefs.keyframe_new_interpolation_type = 'LINEAR'

    try:
        for frame in range(1, TOTAL_FRAMES + 1):
            scene.frame_set(frame)
            t = ((frame - 1) / CYCLE) * 2.0 * math.pi

            # 1. Тело: дыхание
            breath = (1.0 - math.cos(t)) * 0.5
            body.scale = (1.0 + breath * 0.025, 1.0 + breath * 0.025, 1.0 + breath * 0.015)
            body.rotation_euler = (math.radians(-1.5) * breath, 0.0, 0.0)
            body.keyframe_insert(data_path="scale", frame=frame)
            body.keyframe_insert(data_path="rotation_euler", frame=frame)

            # 2. Голова: поднимается на вдохе с задержкой, чуть кивает
            head_breath = (1.0 - math.cos(t - 0.5)) * 0.5
            head.location.z = head_base.z + head_breath * 0.012
            head.rotation_euler = (
                math.radians(2.0) * head_breath,
                math.sin(t) * math.radians(1.5),
                0.0,
            )
            head.keyframe_insert(data_path="location", index=2, frame=frame)
            head.keyframe_insert(data_path="rotation_euler", frame=frame)

            # 3. Уши: покачивание от дыхания
            ear_sway = math.sin(t - 0.6) * math.radians(2)
            ear_l.rotation_euler.x = ear_sway
            ear_r.rotation_euler.x = ear_sway
            ear_l.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)
            ear_r.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)

            # 4. Ручки: невесомое парение
            float_z = (1.0 - math.cos(t - 0.3)) * 0.014
            sway_y = math.sin(t) * 0.012
            arm_l.location = (arm_l_base.x, arm_l_base.y + sway_y, arm_l_base.z + float_z)
            arm_r.location = (arm_r_base.x, arm_r_base.y - sway_y, arm_r_base.z + float_z)
            arm_l.keyframe_insert(data_path="location", frame=frame)
            arm_r.keyframe_insert(data_path="location", frame=frame)
    finally:
        prefs.keyframe_new_interpolation_type = old_interp

    _finish_animation("Idle")


# ============================================================
# АНИМАЦИЯ: WALK
# ============================================================
def build_walk():
    body, head, ear_l, ear_r, arm_l, arm_r = _begin_animation(total_frames=25)
    scene = bpy.context.scene

    rest = scene[REST_POSE_KEY]
    head_base = Vector(rest["Cat_Head"]["location"])
    arm_l_base = Vector(rest["Hand_Left"]["location"])
    arm_r_base = Vector(rest["Hand_Right"]["location"])

    CYCLE = 24
    TOTAL_FRAMES = CYCLE + 1

    prefs = bpy.context.preferences.edit
    old_interp = prefs.keyframe_new_interpolation_type
    prefs.keyframe_new_interpolation_type = 'LINEAR'

    try:
        for frame in range(1, TOTAL_FRAMES + 1):
            scene.frame_set(frame)
            t = ((frame - 1) / CYCLE) * 2.0 * math.pi

            # 1. ТЕЛО: ровная спина, легкий перенос веса и умеренный баунс
            waddle = math.sin(t) * math.radians(1)
            twist = math.sin(t) * math.radians(5)
            bounce = (1.0 - math.cos(2.0 * t)) * 0.012
            squash = math.cos(2.0 * t) * 0.02

            body.rotation_euler = (0.0, waddle, twist)
            body.location.z = bounce
            body.scale = (1.0 + squash, 1.0 + squash, 1.0 - squash)
            body.keyframe_insert(data_path="rotation_euler", frame=frame)
            body.keyframe_insert(data_path="location", index=2, frame=frame)
            body.keyframe_insert(data_path="scale", frame=frame)

            # 2. ГОЛОВА: идет плавно, легкое запоздание по вертикали
            head_bounce = (1.0 - math.cos(2.0 * t - 0.4)) * 0.014
            head_tilt = -math.sin(t) * math.radians(2.5)

            head.location.z = head_base.z + head_bounce
            head.rotation_euler = (0.0, head_tilt, -twist * 0.4)
            head.keyframe_insert(data_path="location", index=2, frame=frame)
            head.keyframe_insert(data_path="rotation_euler", frame=frame)

            # 3. УШИ: микро-движение от инерции шага
            ear_flop = math.sin(2.0 * t - 0.6) * math.radians(3)
            ear_l.rotation_euler.x = ear_flop
            ear_r.rotation_euler.x = ear_flop
            ear_l.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)
            ear_r.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)

            # 4. РУЧКИ: идеально симметричный ход по Y
            swing_l = math.sin(t) * 0.11
            swing_r = -math.sin(t) * 0.11

            arm_l.location = (arm_l_base.x, arm_l_base.y + swing_l, arm_l_base.z)
            arm_r.location = (arm_r_base.x, arm_r_base.y + swing_r, arm_r_base.z)
            arm_l.keyframe_insert(data_path="location", frame=frame)
            arm_r.keyframe_insert(data_path="location", frame=frame)
    finally:
        prefs.keyframe_new_interpolation_type = old_interp

    _finish_animation("Walk")


# ============================================================
# АНИМАЦИЯ: ATTACK_1 (замах + рубящий слэш)
# ============================================================
def build_attack_1():
    body, head, ear_l, ear_r, arm_l, arm_r = _begin_animation(total_frames=14)
    scene = bpy.context.scene

    base_radius = abs(arm_r.location.x)
    arm_z = min(arm_l.location.z, arm_r.location.z)
    head_z = head.location.z

    total_frames = 14
    for frame in range(1, total_frames + 1):
        scene.frame_set(frame)

        if frame <= 4:
            # ФАЗА 1: Замах высоко вверх и вправо-назад
            p = _smooth((frame - 1) / 3.0)

            body_rot_z = math.radians(-28) * p
            body_rot_x = math.radians(-10) * p
            body_z = -0.02 * p
            squash = 0.06 * p

            head_x = 0.015 * p
            head_y = 0.045 * p
            head_dz = -0.022 * p
            head_rot = (math.radians(-6) * p, math.radians(-5) * p, math.radians(15) * p)

            r_angle = -90.0 - 45.0 * p
            r_rad = base_radius * (1.0 + 0.12 * p)
            r_z = arm_z + 0.22 * p
            # ПОВОРОТ ЛАПКИ: меч направлен вверх-назад для замаха
            r_rot = (math.radians(-135) * p, math.radians(-35) * p, math.radians(-30) * p)

            l_angle = 90.0 - 30.0 * p
            l_rad = base_radius
            l_z = arm_z - 0.04 * p

            ear_rot_x = math.radians(-20) * p

        elif frame <= 7:
            # ФАЗА 2: Резкий рубящий слэш наискосок
            p = (frame - 4) / 3.0
            p_fast = 1.0 - (1.0 - p) ** 2

            body_rot_z = math.radians(-28) + math.radians(70) * p_fast
            body_rot_x = math.radians(-10) + math.radians(24) * p_fast
            body_z = -0.02 + 0.02 * math.sin(p * math.pi)
            squash = 0.06 - 0.10 * p_fast

            head_x = 0.015 - 0.045 * p_fast
            head_y = 0.045 - 0.135 * p_fast
            head_dz = -0.022 + 0.015 * math.sin(p * math.pi) - 0.01 * p_fast
            head_rot = (math.radians(10) * p_fast, math.radians(6) * p_fast, math.radians(-18) * p_fast)

            r_angle = -135.0 + 195.0 * p_fast
            r_rad = base_radius * (1.12 + 0.25 * math.sin(p_fast * math.pi))
            r_z = (arm_z + 0.22) - 0.30 * p_fast
            # ПОВОРОТ ЛАПКИ: меч рубит вниз-вперёд по диагонали
            r_rot = (
                math.radians(-135) + math.radians(220) * p_fast,
                math.radians(-35) + math.radians(75) * p_fast,
                math.radians(-30) + math.radians(135) * p_fast,
            )

            l_angle = 60.0 + 85.0 * p_fast
            l_rad = base_radius * 1.1
            l_z = arm_z + 0.06 * p_fast

            ear_rot_x = math.radians(-20) + math.radians(30) * p_fast

        else:
            # ФАЗА 3: Восстановление в исходную стойку
            p = _smooth((frame - 7) / 7.0)
            inv = 1.0 - p

            body_rot_z = math.radians(42) * inv
            body_rot_x = math.radians(14) * inv
            body_z = 0.0
            squash = -0.04 * inv

            head_x = -0.03 * inv
            head_y = -0.09 * inv
            head_dz = -0.01 * inv
            head_rot = (math.radians(10) * inv, math.radians(6) * inv, math.radians(-18) * inv)

            r_angle = -90.0 + 150.0 * inv
            r_rad = base_radius * (1.0 + 0.12 * inv)
            r_z = arm_z - 0.08 * inv
            r_rot = (math.radians(85) * inv, math.radians(40) * inv, math.radians(105) * inv)

            l_angle = 90.0 + 55.0 * inv
            l_rad = base_radius * (1.0 + 0.1 * inv)
            l_z = arm_z + 0.06 * inv

            ear_rot_x = math.radians(10) * inv

        r_x, r_y = _orbit_pos(r_angle, r_rad)
        l_x, l_y = _orbit_pos(l_angle, l_rad)

        body.location.z = body_z
        body.rotation_euler = (body_rot_x, 0.0, body_rot_z)
        body.scale = (1.0 + squash, 1.0 + squash, 1.0 - squash)

        head.location = (head_x, head_y, head_z + head_dz)
        head.rotation_euler = head_rot

        ear_l.rotation_euler.x = ear_rot_x
        ear_r.rotation_euler.x = ear_rot_x

        arm_r.location = (r_x, r_y, r_z)
        arm_r.rotation_euler = r_rot

        arm_l.location = (l_x, l_y, l_z)

        for obj in [body, head, arm_l, arm_r]:
            obj.keyframe_insert(data_path="location", frame=frame)
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        body.keyframe_insert(data_path="scale", frame=frame)
        ear_l.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)
        ear_r.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)

    _finish_animation("Attack_1")


# ============================================================
# АНИМАЦИЯ: ATTACK_2 (подхват снизу + восходящий слэш)
# ============================================================
def build_attack_2():
    body, head, ear_l, ear_r, arm_l, arm_r = _begin_animation(total_frames=14)
    scene = bpy.context.scene

    base_radius = abs(arm_r.location.x)
    arm_z = min(arm_l.location.z, arm_r.location.z)
    head_z = head.location.z

    total_frames = 14
    for frame in range(1, total_frames + 1):
        scene.frame_set(frame)

        if frame <= 3:
            # ФАЗА 1: Короткий подхват снизу-слева (стыкуется с концом слэша Attack_1)
            p = _smooth((frame - 1) / 2.0)

            body_rot_z = math.radians(38) * p
            body_rot_x = math.radians(8) * p
            body_z = -0.025 * p
            squash = 0.06 * p

            # Голова скручена влево (-X) и слегка опущена перед рывком вверх
            head_x = -0.025 * p
            head_y = -0.03 * p
            head_dz = -0.025 * p
            head_rot = (math.radians(5) * p, math.radians(5) * p, math.radians(-16) * p)

            # Правая рука отводится в левый нижний угол (+75° по орбите, ниже уровня пояса)
            r_angle = -90.0 + 165.0 * p  # итого +75° (слева-спереди)
            r_rad = base_radius * (1.0 + 0.15 * p)
            r_z = arm_z - 0.11 * p
            # Меч развёрнут лезвием вверх-направо для восходящего удара
            r_rot = (math.radians(75) * p, math.radians(45) * p, math.radians(115) * p)

            # Левая рука отведена назад-влево
            l_angle = 90.0 + 50.0 * p
            l_rad = base_radius * 1.1
            l_z = arm_z + 0.05 * p

            ear_rot_x = math.radians(-15) * p

        elif frame <= 7:
            # ФАЗА 2: Резкий восходящий слэш (снизу-слева вверх-направо)
            p = (frame - 3) / 4.0
            p_fast = 1.0 - (1.0 - p) ** 2

            # Тело раскручивается слева (+38°) вправо (-35°)
            body_rot_z = math.radians(38) - math.radians(73) * p_fast
            body_rot_x = math.radians(8) + math.radians(6) * math.sin(p * math.pi)
            # На восходящем ударе корпус слегка выпрыгивает вверх (+0.025)
            body_z = -0.025 + 0.05 * p_fast
            squash = 0.06 - 0.11 * p_fast

            # Голова подаётся вперёд (-Y) и провожает удар вправо (+X)
            head_x = -0.025 + 0.055 * p_fast
            head_y = -0.03 - 0.06 * math.sin(p_fast * math.pi * 0.8)  # подача вперёд до -0.09
            head_dz = -0.025 + 0.055 * p_fast
            head_rot = (math.radians(-6) * p_fast, math.radians(-6) * p_fast, math.radians(18) * p_fast)

            # Рука пролетает по орбите с +75° через 0° (перед носом) до -125° и взлетает вверх (+0.20)
            r_angle = 75.0 - 200.0 * p_fast
            r_rad = base_radius * (1.15 + 0.25 * math.sin(p_fast * math.pi))
            r_z = (arm_z - 0.11) + 0.31 * p_fast
            r_rot = (
                math.radians(75) - math.radians(125) * p_fast,
                math.radians(45) - math.radians(80) * p_fast,
                math.radians(115) - math.radians(155) * p_fast,
            )

            # Левая рука уходит вперёд-влево для противовеса
            l_angle = 140.0 - 80.0 * p_fast
            l_rad = base_radius * 1.05
            l_z = arm_z - 0.04 * p_fast

            ear_rot_x = math.radians(-15) + math.radians(28) * p_fast

        else:
            # ФАЗА 3: Плавный возврат в исходную стойку (кадры 8-14)
            p = _smooth((frame - 7) / 7.0)
            inv = 1.0 - p

            body_rot_z = math.radians(-35) * inv
            body_rot_x = math.radians(8) * inv
            body_z = 0.025 * inv
            squash = -0.05 * inv

            head_x = 0.03 * inv
            head_y = -0.05 * inv
            head_dz = 0.03 * inv
            head_rot = (math.radians(-6) * inv, math.radians(-6) * inv, math.radians(18) * inv)

            r_angle = -90.0 - 35.0 * inv
            r_rad = base_radius * (1.0 + 0.15 * inv)
            r_z = arm_z + 0.20 * inv
            r_rot = (math.radians(-50) * inv, math.radians(-35) * inv, math.radians(-40) * inv)

            l_angle = 90.0 - 30.0 * inv
            l_rad = base_radius * (1.0 + 0.05 * inv)
            l_z = arm_z - 0.04 * inv

            ear_rot_x = math.radians(13) * inv

        r_x, r_y = _orbit_pos(r_angle, r_rad)
        l_x, l_y = _orbit_pos(l_angle, l_rad)

        body.location.z = body_z
        body.rotation_euler = (body_rot_x, 0.0, body_rot_z)
        body.scale = (1.0 + squash, 1.0 + squash, 1.0 - squash)

        head.location = (head_x, head_y, head_z + head_dz)
        head.rotation_euler = head_rot

        ear_l.rotation_euler.x = ear_rot_x
        ear_r.rotation_euler.x = ear_rot_x

        arm_r.location = (r_x, r_y, r_z)
        arm_r.rotation_euler = r_rot

        arm_l.location = (l_x, l_y, l_z)

        for obj in [body, head, arm_l, arm_r]:
            obj.keyframe_insert(data_path="location", frame=frame)
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        body.keyframe_insert(data_path="scale", frame=frame)
        ear_l.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)
        ear_r.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)

    _finish_animation("Attack_2")

# ============================================================
# АНИМАЦИЯ: BLOCK (стойка защиты, держится пока зажата кнопка)
# ============================================================
def build_block():
    body, head, ear_l, ear_r, arm_l, arm_r = _begin_animation(total_frames=8)
    scene = bpy.context.scene

    arm_z = min(arm_l.location.z, arm_r.location.z)
    head_z = head.location.z

    # ---- НАСТРОЙКИ ПОЗЫ (меняй здесь) ----
    GRIP_POS = (-0.20, -0.36, arm_z + 0.1)  # где рукоять (правая лапа): правее и ниже груди
    TILT_DEG = 60.0                           # наклон лезвия от вертикали; верх уходит влево (+X). -40 = вправо
    GRAB_DIST = 0.20                          # на каком расстоянии от рукояти левая лапа держит лезвие
    GRAB_BACK = 0.02                          # насколько левая лапа сзади лезвия (+Y = назад к телу)

    # Меч: лезвие вертикально, плоская сторона смотрит вперёд (-Y),
    # затем наклон вокруг оси Y (верх уходит влево)
    q_upright = Matrix.Rotation(math.radians(90), 4, 'Z') @ Matrix.Rotation(math.radians(-90), 4, 'X')
    M = Matrix.Rotation(math.radians(TILT_DEG), 4, 'Y') @ q_upright
    q_end = M.to_quaternion()
    q_start = Matrix.Identity(4).to_quaternion()

    # Направление лезвия от рукояти к острию в конечной позе
    blade_dir = M @ Vector((0.0, -1.0, 0.0))
    left_target = (
        GRIP_POS[0] + blade_dir.x * GRAB_DIST,
        GRIP_POS[1] + blade_dir.y * GRAB_DIST + GRAB_BACK,
        GRIP_POS[2] + blade_dir.z * GRAB_DIST,
    )

    rest_r = tuple(arm_r.location)
    rest_l = tuple(arm_l.location)

    def lerp3(a, b, t):
        return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))

    for frame in range(1, 9):
        scene.frame_set(frame)

        # Кадры 1-4: поза собирается. Кадры 4-8: поза одинаковая, клип "замирает" в защите.
        p = _smooth(min((frame - 1) / 3.0, 1.0))

        body.location.z = -0.03 * p
        body.rotation_euler = (math.radians(8) * p, 0.0, 0.0)
        body.scale = (1.0, 1.0, 1.0)

        head.location = (0.0, 0.0, head_z - 0.02 * p)
        head.rotation_euler = (math.radians(-6) * p, 0.0, 0.0)

        ear_l.rotation_euler.x = math.radians(-10) * p
        ear_r.rotation_euler.x = math.radians(-10) * p

        # Правая лапа держит рукоять, меч наклонён
        arm_r.location = lerp3(rest_r, GRIP_POS, p)
        arm_r.rotation_euler = q_start.slerp(q_end, p).to_euler('XYZ')

        # Левая лапа упирается в лезвие сзади, ниже головы
        arm_l.location = lerp3(rest_l, left_target, p)
        arm_l.rotation_euler = (0.0, 0.0, 0.0)

        for obj in [body, head, arm_l, arm_r]:
            obj.keyframe_insert(data_path="location", frame=frame)
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        body.keyframe_insert(data_path="scale", frame=frame)
        ear_l.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)
        ear_r.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)

    _finish_animation("Block")

# ============================================================
# АНИМАЦИЯ: DASH (тело наклоняется вперёд, голова догоняет с запозданием)
# ============================================================
def build_dash():
    body, head, ear_l, ear_r, arm_l, arm_r = _begin_animation(total_frames=8)
    scene = bpy.context.scene

    head_z = head.location.z
    rest_l = tuple(arm_l.location)
    rest_r = tuple(arm_r.location)

    # ---- НАСТРОЙКИ (меняй здесь) ----
    # По одному значению на кадр 1..8. Кадр 1 и кадр 8 = обычная стойка.
    LEAN_DEG     = (0, 15, 23, 23, 18, 7, 3, 0)                 # наклон тела вперёд (-Y)
    CROUCH       = (0.0, 0.02, 0.04, 0.04, 0.03, 0.02, 0.01, 0.0)  # тело чуть приседает
    ARM_BACK     = (0.0, 0.03, 0.08, 0.10, 0.08, 0.04, 0.01, 0.0)  # лапы отлетают назад (+Y)
    EAR_BACK_DEG = (0, 15, 30, 35, 28, 15, 5, 0)                 # уши прижаты назад
    HEAD_LAG  = 1    # на сколько кадров голова запаздывает за телом (попробуй 2 для более "мультяшного" эффекта)
    HEAD_TILT = 0.05  # какую долю наклона тела повторяет сама голова

    lean = [math.radians(d) for d in LEAN_DEG]

    for i in range(8):
        frame = i + 1
        scene.frame_set(frame)

        a = lean[i]                      # наклон тела сейчас
        ah = lean[max(i - HEAD_LAG, 0)]  # голова "видит" наклон тела из прошлого, отсюда и запаздывание

        # Тело: origin внизу, поэтому просто вращаем вокруг X
        body.location.z = -CROUCH[i]
        body.rotation_euler = (a, 0.0, 0.0)
        body.scale = (1.0, 1.0, 1.0)

        # Голова и лапы не дети тела, поэтому сажаем их на наклонённое тело вручную
        head.location = (0.0, -head_z * math.sin(ah), head_z * math.cos(ah) - CROUCH[i])
        head.rotation_euler = (ah * HEAD_TILT, 0.0, 0.0)

        ear_l.rotation_euler.x = math.radians(-EAR_BACK_DEG[i])
        ear_r.rotation_euler.x = math.radians(-EAR_BACK_DEG[i])

        for arm, rest in ((arm_l, rest_l), (arm_r, rest_r)):
            arm.location = (
                rest[0],
                rest[1] - rest[2] * math.sin(a) + ARM_BACK[i],
                rest[2] * math.cos(a) - CROUCH[i],
            )
            arm.rotation_euler = (0.0, 0.0, 0.0)

        for obj in (body, head, arm_l, arm_r):
            obj.keyframe_insert(data_path="location", frame=frame)
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        body.keyframe_insert(data_path="scale", frame=frame)
        ear_l.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)
        ear_r.keyframe_insert(data_path="rotation_euler", index=0, frame=frame)

    _finish_animation("Dash")


# ============================================================
# ЗАПУСК
# ============================================================
ANIMATION_BUILDERS = {
    "Idle": build_idle,
    "Walk": build_walk,
    "Attack_1": build_attack_1,
    "Attack_2": build_attack_2,
    "Block": build_block,
    "Dash": build_dash,
}


def main():
    if BUILD_MODEL:
        build_model()

    for name in ANIMATIONS:
        builder = ANIMATION_BUILDERS.get(name)
        if builder is None:
            print(f"Неизвестная анимация: {name}")
            continue
        builder()

    bpy.context.scene.frame_set(1)
    print("✅ Всё готово.")


main()