extends CharacterBody3D

@export var max_hp := 10
@export var body_color := Color(0.45, 0.08, 0.10)

const SPEED := 1.1
const TURN_SPEED := 6.0
const DETECT_RANGE := 6.0
const STOP_RANGE := 0.72
const ATTACK_RANGE := 0.9
const ATTACK_COOLDOWN := 1.2
const ATTACK_DAMAGE := 1
const HIT_WINDOW := Vector2(0.16, 0.30)
const WINDUP_SPEED := 0.2  # скорость замаха; 1.0 = как в клипе
const WINDUP_END := 0.125   # сек в клипе: верхняя точка замаха (кадр 4)
const WINDUP_HOLD := 0.15   # сек: кот замирает наверху перед ударом
const LOCK_HEIGHT := 0.3   # высота точки лока над ногами (центр капсулы)
const OUTLINE_WIDTH := 0.03   # м; при 480x270 это ~1 px
const OUTLINE_YELLOW := Color(1.0, 0.9, 0.1)
const OUTLINE_ORANGE := Color(1.0, 0.5, 0.0)
const OUTLINE_RED := Color(1.0, 0.1, 0.1)
const OUTLINE_ORANGE_AT := 0.6   # доля замаха, с которой жёлтый переходит в оранжевый

# Имена узлов под твою сцену
@onready var model: Node3D = $enemy_Cat
@onready var anim: AnimationPlayer = $enemy_Cat/AnimationPlayer

var hp: int
var knock_vel := Vector3.ZERO
var mats: Array[StandardMaterial3D] = []
var target: Node3D
var is_attacking := false
var cooldown := 0.0
var hit_targets: Array = []
var hitbox: Area3D
var hold_left := 0.0
var outline_mat: StandardMaterial3D
var outline_on := false

func _ready() -> void:
	hp = max_hp
	add_to_group("enemies")
	_recolor()
	outline_mat = _make_outline_mat()
	target = get_tree().get_first_node_in_group("player")
	anim.playback_default_blend_time = 0.1
	anim.animation_finished.connect(_on_animation_finished)
	anim.play("Idle")
	_setup_hitbox()

func get_lock_point() -> Vector3:
	return global_position + Vector3(0, LOCK_HEIGHT, 0)


func _make_outline_mat() -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.albedo_color = Color.WHITE
	m.cull_mode = BaseMaterial3D.CULL_FRONT
	m.grow = true
	m.grow_amount = OUTLINE_WIDTH
	return m

func set_outline(on: bool) -> void:
	if on == outline_on:
		return
	outline_on = on
	for m in mats:
		m.next_pass = outline_mat if on else null
		
func _setup_hitbox() -> void:
	hitbox = Area3D.new()
	hitbox.name = "HitBox"
	hitbox.monitoring = false
	hitbox.collision_mask = 1
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(1.0, 0.8, 1.0)
	shape.shape = box
	hitbox.add_child(shape)
	hitbox.position = Vector3(0, 0.6, 0.9)
	model.add_child(hitbox)

func _recolor() -> void:
	for mi in $enemy_Cat.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for s in m.mesh.get_surface_count():
			var base := m.get_active_material(s) as StandardMaterial3D
			if base == null:
				continue
			var mat := base.duplicate() as StandardMaterial3D
			mat.albedo_color = body_color
			m.set_surface_override_material(s, mat)
			mats.append(mat)

func take_damage(amount: int, from_dir: Vector3) -> void:
	if hp <= 0:
		return
	hp -= amount
	knock_vel = Vector3(from_dir.x, 0, from_dir.z).normalized() * 4.0
	_flash()
	if hp <= 0:
		queue_free()

func _flash() -> void:
	var tw := create_tween().set_parallel(true)
	for m in mats:
		m.albedo_color = Color.WHITE
		tw.tween_property(m, "albedo_color", body_color, 0.15)

func _on_parried() -> void:
	is_attacking = false
	cooldown = ATTACK_COOLDOWN + 0.8  # оглушение: долго не атакует
	var away := Vector3.ZERO
	if target:
		away = global_position - target.global_position
	away.y = 0.0
	knock_vel = away.normalized() * 3.0
	_flash()
	anim.play("Idle")

func _start_attack() -> void:
	is_attacking = true
	hold_left = WINDUP_HOLD
	anim.play("Attack_1")

func _on_animation_finished(anim_name: StringName) -> void:
	if anim_name == "Attack_1":
		is_attacking = false
		cooldown = ATTACK_COOLDOWN

func _physics_process(delta: float) -> void:
	if target == null:
		target = get_tree().get_first_node_in_group("player")
	if not is_on_floor():
		velocity += get_gravity() * delta
	cooldown = max(cooldown - delta, 0.0)

	var dir := Vector3.ZERO
	if not is_attacking and target:
		var to_player := target.global_position - global_position
		to_player.y = 0.0
		var dist := to_player.length()
		if dist < DETECT_RANGE:
			var angle := atan2(to_player.x, to_player.z)
			model.rotation.y = lerp_angle(model.rotation.y, angle, TURN_SPEED * delta)
			if dist <= ATTACK_RANGE and cooldown <= 0.0:
				_start_attack()
			elif dist > STOP_RANGE:
				dir = to_player.normalized()

	velocity.x = dir.x * SPEED + knock_vel.x
	velocity.z = dir.z * SPEED + knock_vel.z
	knock_vel = knock_vel.move_toward(Vector3.ZERO, 20.0 * delta)
	move_and_slide()
	_update_hitbox()
	_update_attack_speed(delta)
	_update_outline_color()

	if not is_attacking:
		var wanted := "Walk" if dir != Vector3.ZERO else "Idle"
		if anim.current_animation != wanted:
			anim.play(wanted)

# Сколько секунд осталось до попадания удара
func _time_to_hit() -> float:
	var pos := anim.current_animation_position
	if pos < WINDUP_END:
		return (WINDUP_END - pos) / WINDUP_SPEED + hold_left + (HIT_WINDOW.x - WINDUP_END)
	return maxf(hold_left, 0.0) + maxf(HIT_WINDOW.x - pos, 0.0)

func _update_outline_color() -> void:
	var c := Color.WHITE
	if is_attacking and anim.current_animation == "Attack_1" \
			and anim.current_animation_position < HIT_WINDOW.x:
		var pw := 0.18
		if target and target.has_method("get_parry_window"):
			pw = target.get_parry_window()
		var t := _time_to_hit()
		if t <= pw:
			c = OUTLINE_RED   # нажми блок сейчас: это парирование
		else:
			# прогресс от начала атаки до открытия окна
			var total := WINDUP_END / WINDUP_SPEED + WINDUP_HOLD + (HIT_WINDOW.x - WINDUP_END) - pw
			var p := clampf(1.0 - (t - pw) / maxf(total, 0.001), 0.0, 1.0)
			if p < OUTLINE_ORANGE_AT:
				c = Color.WHITE.lerp(OUTLINE_YELLOW, p / OUTLINE_ORANGE_AT)
			else:
				c = OUTLINE_YELLOW.lerp(OUTLINE_ORANGE, (p - OUTLINE_ORANGE_AT) / (1.0 - OUTLINE_ORANGE_AT))
	outline_mat.albedo_color = c

func _update_attack_speed(delta: float) -> void:
	if not (is_attacking and anim.current_animation == "Attack_1"):
		anim.speed_scale = 1.0
	elif anim.current_animation_position < WINDUP_END:
		anim.speed_scale = WINDUP_SPEED  # медленный замах
	elif hold_left > 0.0:
		hold_left -= delta
		anim.speed_scale = 0.0           # пауза в верхней точке
	else:
		anim.speed_scale = 1.0           # быстрый удар

func _update_hitbox() -> void:
	var active := false
	if is_attacking and anim.current_animation == "Attack_1":
		var t := anim.current_animation_position
		active = t >= HIT_WINDOW.x and t <= HIT_WINDOW.y

	if active and not hitbox.monitoring:
		hit_targets.clear()
	hitbox.monitoring = active
	if not active:
		return

	for body in hitbox.get_overlapping_bodies():
		if body == self or body in hit_targets:
			continue
		if body.has_method("take_damage"):
			hit_targets.append(body)
			var dir: Vector3 = body.global_position - global_position
			var parried = body.take_damage(ATTACK_DAMAGE, dir)
			if parried == true:
				_on_parried()
