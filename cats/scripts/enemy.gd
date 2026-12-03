extends CharacterBody3D

@export var max_hp := 10
@export var base_color := Color(0.9, 0.3, 0.3)

@onready var mesh: MeshInstance3D = $MeshInstance3D

var hp: int
var knock_vel := Vector3.ZERO
var mat: StandardMaterial3D

func _ready() -> void:
	hp = max_hp
	mat = StandardMaterial3D.new()
	mat.albedo_color = base_color
	mesh.material_override = mat

func take_damage(amount: int, from_dir: Vector3) -> void:
	if hp <= 0:
		return
	hp -= amount
	knock_vel = Vector3(from_dir.x, 0, from_dir.z).normalized() * 4.0
	_flash()
	if hp <= 0:
		queue_free()

func _flash() -> void:
	mat.albedo_color = Color.WHITE
	var tw := create_tween()
	tw.tween_property(mat, "albedo_color", base_color, 0.15)

func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity += get_gravity() * delta
	velocity.x = knock_vel.x
	velocity.z = knock_vel.z
	knock_vel = knock_vel.move_toward(Vector3.ZERO, 20.0 * delta)
	move_and_slide()
