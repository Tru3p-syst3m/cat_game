extends CharacterBody3D

const SPEED = 1.5
const TURN_SPEED = 7.0
const ATTACK_MOVE_MULT = 0.25
const LUNGE_SPEED = 1.8
# Окна удара в секундах внутри клипа (фазы "слэша" из скриптов Blender)
const HIT_WINDOWS := {
	"Attack_1": Vector2(0.10, 0.30),
	"Attack_2": Vector2(0.10, 0.28),
}
const ATTACK_DAMAGE := 1
const BLOCK_SPEED_MULT := 0.4
const PARRY_WINDOW := 0.18  # сек с момента нажатия блока, в которые удар станет парированием
const BLOCK_COOLDOWN := 0.5
const BLOCK_CANCEL_UNTIL := {  # до какой секунды клипа удар можно отменить в блок
	"Attack_1": 0.10,
	"Attack_2": 0.06,
}
const DASH_SPEED := 4.5       # м/с в начале дэша; дистанция ≈ 2/3 * DASH_SPEED * DASH_DURATION ≈ 1 м
const DASH_DURATION := 0.31   # сек
const DASH_COOLDOWN := 0.7    # сек, считается от начала дэша
const DASH_IFRAMES := 0.25    # сек неуязвимости с начала дэша
const FOV_RANGE := 1.2      # м: ближе этого враги в поле зрения подсвечиваются
const FOV_ANGLE := 120.0    # градусов, полный угол обзора

@onready var model: Node3D = $Cat
@onready var anim: AnimationPlayer = $Cat/AnimationPlayer

var hitbox: Area3D
var hit_targets: Array = []
var is_attacking := false
var combo_step := 0
var combo_queued := false
var lunge_velocity := Vector3.ZERO
var is_blocking := false
var block_time := 0.0
var block_cooldown_left := 0.0
var block_wanted := false
var block_parried := false
var is_dashing := false
var dash_time := 0.0
var dash_cooldown_left := 0.0
var dash_dir := Vector3.ZERO
var squash_tween: Tween

func _ready() -> void:
	add_to_group("player")
	anim.playback_default_blend_time = 0.1
	anim.animation_finished.connect(_on_animation_finished)
	anim.play("Idle")
	_setup_hitbox()

func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("attack"):
		_try_attack()
	elif event.is_action_pressed("block"):
		block_wanted = true
		_start_block()
	elif event.is_action_pressed("dash"):
		_try_dash()
	elif event.is_action_released("block"):
		block_wanted = false
		_end_block()

# Направление от кота к точке под курсором на плоскости пола.
# Vector3.ZERO, если считать не из чего (нет камеры, курсор над самим котом).
func _get_aim_dir() -> Vector3:
	var locked = Cursor.get_locked_point()   # null, если лока нет
	if locked != null:
		var to_lock: Vector3 = locked - global_position
		to_lock.y = 0.0
		if to_lock.length() < 0.05:
			return Vector3.ZERO
		return to_lock.normalized()
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return Vector3.ZERO
	var mouse := get_viewport().get_mouse_position()
	var ray_from := cam.project_ray_origin(mouse)
	var ray_dir := cam.project_ray_normal(mouse)
	var hit = Plane(Vector3.UP, global_position.y).intersects_ray(ray_from, ray_dir)
	if hit == null:
		return Vector3.ZERO
	var d: Vector3 = hit - global_position
	d.y = 0.0
	if d.length() < 0.2:  # курсор почти на коте, чтобы не дёргался разворот
		return Vector3.ZERO
	return d.normalized()

func _try_attack() -> void:
	if is_blocking or is_dashing:
		return
	if not is_attacking:
		_start_attack(1)
	elif combo_step == 1:
		combo_queued = true  # нажали во время первого удара, второй пойдёт сразу после него

func _start_block(can_parry := true) -> void:
	if is_blocking or is_dashing or block_cooldown_left > 0.0:
		return
	if is_attacking:
		if anim.current_animation_position >= BLOCK_CANCEL_UNTIL.get(anim.current_animation, 0.0):
			return  # удар уже пошёл, отменить нельзя
		_cancel_attack()
	is_blocking = true
	block_parried = false
	block_time = 0.0 if can_parry else PARRY_WINDOW + 1.0
	anim.play("Block", 0.005, 1.5)

func _end_block() -> void:
	if not is_blocking:
		return
	is_blocking = false
	block_cooldown_left = 0.0 if block_parried else BLOCK_COOLDOWN

func _cancel_attack() -> void:
	is_attacking = false
	combo_step = 0
	combo_queued = false
	lunge_velocity = Vector3.ZERO
	hitbox.monitoring = false

func _try_dash() -> void:
	if is_dashing or dash_cooldown_left > 0.0:
		return
	_start_dash()

func _start_dash() -> void:
	# дэш отменяет атаку и блок
	_cancel_attack()
	_end_block()

	var input_dir := Input.get_vector("move_left", "move_right", "move_up", "move_down")
	if input_dir.length() > 0.1:
		dash_dir = Vector3(input_dir.x, 0, input_dir.y).normalized()
	else:
		dash_dir = Vector3(sin(model.rotation.y), 0, cos(model.rotation.y))  # без ввода дэш вперёд
		# TODO (на потом): режим "дэш в сторону курсора", переключать через настройки.
		# Сейчас дэш идёт по направлению движения (WASD), а без ввода туда, куда смотрит кот.
		# var aim := _get_aim_dir()
		# if aim != Vector3.ZERO:
		#     dash_dir = aim
	model.rotation.y = atan2(dash_dir.x, dash_dir.z)

	is_dashing = true
	dash_time = 0.0
	dash_cooldown_left = DASH_COOLDOWN

	# клип растягиваем/сжимаем так, чтобы он длился ровно DASH_DURATION
	var clip := anim.get_animation("Dash")
	anim.play("Dash", 0.02, clip.length / DASH_DURATION)
	_play_dash_squash()

func _play_dash_squash() -> void:
	if squash_tween:
		squash_tween.kill()
	model.scale = Vector3.ONE
	squash_tween = create_tween()
	# вытягиваемся по направлению дэша, к концу сплющиваемся, потом пружинистый возврат
	squash_tween.tween_property(model, "scale", Vector3(0.88, 0.9, 1.25), DASH_DURATION * 0.25).set_ease(Tween.EASE_OUT)
	squash_tween.tween_property(model, "scale", Vector3(1.1, 0.88, 0.95), DASH_DURATION * 0.75)
	squash_tween.tween_property(model, "scale", Vector3.ONE, 0.12).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)

func _end_dash() -> void:
	is_dashing = false
	dash_time = 0.0

func _start_attack(step: int) -> void:
	is_attacking = true
	combo_step = step
	combo_queued = false

	var aim := _get_aim_dir()
	if aim != Vector3.ZERO:
		model.rotation.y = atan2(aim.x, aim.z)  # удар и выпад идут к курсору

	var forward := Vector3(sin(model.rotation.y), 0, cos(model.rotation.y))
	lunge_velocity = forward * LUNGE_SPEED

	anim.play("Attack_%d" % step)

func _on_animation_finished(anim_name: StringName) -> void:
	if not String(anim_name).begins_with("Attack"):
		return
	if anim_name == "Attack_1" and combo_queued:
		_start_attack(2)
	else:
		is_attacking = false
		combo_step = 0
		combo_queued = false

func _physics_process(delta: float) -> void:
	dash_cooldown_left = max(dash_cooldown_left - delta, 0.0)
	block_cooldown_left = max(block_cooldown_left - delta, 0.0)
	_update_enemy_outline()
	
	if not is_on_floor():
		velocity += get_gravity() * delta

	if is_dashing:
		dash_time += delta
		var k := dash_time / DASH_DURATION
		var dash_speed := DASH_SPEED * (1.0 - k * k)  # быстрый старт, плавное затухание
		velocity.x = dash_dir.x * dash_speed
		velocity.z = dash_dir.z * dash_speed
		if dash_time >= DASH_DURATION:
			_end_dash()
		move_and_slide()
		return
	var input_dir := Input.get_vector("move_left", "move_right", "move_up", "move_down")
	var direction := Vector3(input_dir.x, 0, input_dir.y).normalized()

	lunge_velocity = lunge_velocity.move_toward(Vector3.ZERO, 10.0 * delta)
	var current_speed := SPEED
	if is_attacking:
		current_speed *= ATTACK_MOVE_MULT
	elif is_blocking:
		current_speed *= BLOCK_SPEED_MULT
	var target := direction * current_speed + lunge_velocity
	velocity.x = target.x
	velocity.z = target.z
	if is_blocking:
		block_time += delta
	elif block_wanted:
		_start_block(false)  # кнопку держат с момента, когда блок был недоступен

		# Поворот к курсору. Во время удара направление зафиксировано на момент замаха.
	if not is_attacking:
		var aim := _get_aim_dir()
		if aim != Vector3.ZERO:
			var aim_angle := atan2(aim.x, aim.z)
			model.rotation.y = lerp_angle(model.rotation.y, aim_angle, TURN_SPEED * delta)

	if not is_attacking and not is_blocking:
		var wanted := "Walk" if direction else "Idle"
		if anim.current_animation != wanted:
			anim.play(wanted)

	_update_hitbox()
	move_and_slide()
	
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
	hitbox.position = Vector3(0, 0.6, 0.9) # перед котиком, по +Z (как forward в скрипте)
	model.add_child(hitbox) # под Cat, поэтому поворачивается вместе с моделью

func _update_hitbox() -> void:
	var active := false
	if is_attacking and HIT_WINDOWS.has(anim.current_animation):
		var w: Vector2 = HIT_WINDOWS[anim.current_animation]
		var t := anim.current_animation_position
		active = t >= w.x and t <= w.y

	if active and not hitbox.monitoring:
		hit_targets.clear() # новый замах, новые цели

	hitbox.monitoring = active
	if not active:
		return

	for body in hitbox.get_overlapping_bodies():
		if body == self or body in hit_targets:
			continue
		if body.has_method("take_damage"):
			hit_targets.append(body)
			var dir: Vector3 = body.global_position - global_position
			body.take_damage(ATTACK_DAMAGE, dir)
			
func take_damage(amount: int, from_dir: Vector3) -> bool:
	if is_dashing and dash_time <= DASH_IFRAMES:
		return false
	if is_blocking:
		if block_time <= PARRY_WINDOW:
			block_parried = true
			return true
		return false
	print("Кот получил урон: ", amount)
	return false

func _update_enemy_outline() -> void:
	var forward := Vector3(sin(model.rotation.y), 0, cos(model.rotation.y))
	var min_dot := cos(deg_to_rad(FOV_ANGLE * 0.5))
	for e in get_tree().get_nodes_in_group("enemies"):
		var to_e: Vector3 = e.global_position - global_position
		to_e.y = 0.0
		var dist := to_e.length()
		var seen := dist <= FOV_RANGE and (dist < 0.01 or forward.dot(to_e / dist) >= min_dot)
		e.set_outline(seen)

func get_parry_window() -> float:
	return PARRY_WINDOW
