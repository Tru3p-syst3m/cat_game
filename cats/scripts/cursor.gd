extends CanvasLayer

const CURSOR_TEX := preload("res://assets/ui/cursor.png")
const CURSOR_SCALE := 0.18
const HOTSPOT := Vector2(0.5, 0.5)   # (0.5, 0.5) = центр картинки

const LOCK_ALPHA := 0.4          # прозрачность "мышиного" курсора при локе
const LOCK_PICK_RADIUS := 24.0   # px вьюпорта: насколько далеко от врага можно кликнуть
const FOLLOW_SPEED := 30.0       # скорость полёта пнгшки к врагу / обратно к мыши

enum State { FREE, LOCKED, RETURNING }

var sprite: Sprite2D   # основной (непрозрачный) курсор
var ghost: Sprite2D    # полупрозрачный, под мышью, виден только при локе
var state := State.FREE
var mouse_pos := Vector2.ZERO
var locked_target: Node3D = null

func _ready() -> void:
	layer = 128
	process_mode = Node.PROCESS_MODE_ALWAYS
	ghost = _make_sprite()
	ghost.modulate.a = LOCK_ALPHA
	ghost.visible = false
	sprite = _make_sprite()
	mouse_pos = get_viewport().get_mouse_position()
	sprite.position = mouse_pos
	ghost.position = mouse_pos
	Input.mouse_mode = Input.MOUSE_MODE_HIDDEN
	Input.use_accumulated_input = false

func _make_sprite() -> Sprite2D:
	var s := Sprite2D.new()
	s.texture = CURSOR_TEX
	s.centered = false
	s.scale = Vector2.ONE * CURSOR_SCALE
	s.offset = -CURSOR_TEX.get_size() * HOTSPOT
	add_child(s)
	return s

func _input(event: InputEvent) -> void:
	if event is InputEventMouseMotion:
		mouse_pos = event.position
		ghost.position = mouse_pos
		if state == State.FREE:
			sprite.position = mouse_pos   # без задержки, как раньше
	elif event.is_action_pressed("lock_target"):
		_toggle_lock()

func _process(delta: float) -> void:
	match state:
		State.LOCKED:
			if not is_instance_valid(locked_target) or locked_target.is_queued_for_deletion():
				_unlock()   # враг умер
				return
			var cam := get_viewport().get_camera_3d()
			if cam == null:
				return
			var goal := cam.unproject_position(locked_target.get_lock_point())
			sprite.position = sprite.position.lerp(goal, 1.0 - exp(-FOLLOW_SPEED * delta))
		State.RETURNING:
			sprite.position = sprite.position.lerp(mouse_pos, 1.0 - exp(-FOLLOW_SPEED * delta))
			if sprite.position.distance_to(mouse_pos) < 1.0:
				sprite.position = mouse_pos
				ghost.visible = false
				state = State.FREE

func _toggle_lock() -> void:
	if state == State.LOCKED:
		_unlock()
		return
	var t := _pick_enemy_under_mouse()
	if t != null:
		locked_target = t
		state = State.LOCKED
		ghost.visible = true

func _unlock() -> void:
	locked_target = null
	state = State.RETURNING

func _pick_enemy_under_mouse() -> Node3D:
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return null
	var best: Node3D = null
	var best_d := LOCK_PICK_RADIUS
	for e: Node3D in get_tree().get_nodes_in_group("enemies"):
		var p: Vector3 = e.get_lock_point()
		if cam.is_position_behind(p):
			continue
		var d := cam.unproject_position(p).distance_to(mouse_pos)
		if d < best_d:
			best_d = d
			best = e
	return best

# Мировая точка залоченного врага или null, если лока нет (для прицеливания кота)
func get_locked_point() -> Variant:
	if state == State.LOCKED and is_instance_valid(locked_target):
		return locked_target.get_lock_point()
	return null
