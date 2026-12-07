extends CanvasLayer

const CURSOR_TEX := preload("res://assets/ui/cursor.png")
const CURSOR_SCALE := 0.18
const HOTSPOT := Vector2(0.5, 0.5)   # (0.5, 0.5) = центр картинки

var sprite: Sprite2D

func _ready() -> void:
	layer = 128
	process_mode = Node.PROCESS_MODE_ALWAYS
	sprite = Sprite2D.new()
	sprite.texture = CURSOR_TEX
	sprite.centered = false
	sprite.scale = Vector2.ONE * CURSOR_SCALE
	sprite.offset = -CURSOR_TEX.get_size() * HOTSPOT
	add_child(sprite)
	Input.mouse_mode = Input.MOUSE_MODE_HIDDEN
	Input.use_accumulated_input = false

func _input(event: InputEvent) -> void:
	if event is InputEventMouseMotion:
		sprite.position = event.position
