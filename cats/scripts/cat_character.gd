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
		_start_block()
	elif event.is_action_released("block"):
		is_blocking = false

func _try_attack() -> void:
	if is_blocking:
		return
	if not is_attacking:
		_start_attack(1)
	elif combo_step == 1:
		combo_queued = true  # нажали во время первого удара, второй пойдёт сразу после него

func _start_block() -> void:
	if is_attacking:
		return
	is_blocking = true
	block_time = 0.0
	anim.play("Block", 0.005, 1.5)

func _start_attack(step: int) -> void:
	is_attacking = true
	combo_step = step
	combo_queued = false

	var input_dir := Input.get_vector("move_left", "move_right", "move_up", "move_down")
	if input_dir.length() > 0.1:
		model.rotation.y = atan2(input_dir.x, input_dir.y)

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
	if not is_on_floor():
		velocity += get_gravity() * delta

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

	if not is_attacking and not is_blocking:
		if direction:
			var target_angle := atan2(direction.x, direction.z)
			model.rotation.y = lerp_angle(model.rotation.y, target_angle, TURN_SPEED * delta)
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
	if is_blocking:
		return block_time <= PARRY_WINDOW  # true = парирование, false = обычный блок
	print("Кот получил урон: ", amount)
	return false
