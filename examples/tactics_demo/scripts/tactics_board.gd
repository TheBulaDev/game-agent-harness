extends Node2D

const BOARD_ORIGIN := Vector2(72, 88)
const CELL_SIZE := 64.0
const BOARD_WIDTH := 8
const BOARD_HEIGHT := 6

@onready var controller = $GameController
var selected_unit_id := ""
var status_message := "Select a blue unit"


func _ready() -> void:
	controller.state_changed.connect(_on_state_changed)
	queue_redraw()


func _draw() -> void:
	draw_string(ThemeDB.fallback_font, Vector2(72, 42), "GAME AGENT TACTICS", HORIZONTAL_ALIGNMENT_LEFT, -1, 24, Color("dbeafe"))
	draw_string(ThemeDB.fallback_font, Vector2(72, 70), _status_text(), HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color("94a3b8"))
	for y in range(BOARD_HEIGHT):
		for x in range(BOARD_WIDTH):
			var rect := Rect2(BOARD_ORIGIN + Vector2(x, y) * CELL_SIZE, Vector2.ONE * CELL_SIZE)
			var base := Color("172033") if (x + y) % 2 == 0 else Color("1d2940")
			draw_rect(rect, base, true)
			draw_rect(rect, Color("334155"), false, 1.0)
	for obstacle in controller.OBSTACLES:
		var obstacle_rect := _cell_rect(obstacle).grow(-8)
		draw_rect(obstacle_rect, Color("475569"), true)
		draw_line(obstacle_rect.position, obstacle_rect.end, Color("64748b"), 3.0)
		draw_line(Vector2(obstacle_rect.end.x, obstacle_rect.position.y), Vector2(obstacle_rect.position.x, obstacle_rect.end.y), Color("64748b"), 3.0)
	var ids = controller.units.keys()
	ids.sort()
	for unit_id in ids:
		var unit: Dictionary = controller.units[unit_id]
		var center := _cell_rect(unit["position"]).get_center()
		var color := Color("38bdf8") if unit["team"] == "blue" else Color("fb7185")
		draw_circle(center, 22.0, color)
		if unit_id == selected_unit_id:
			draw_arc(center, 28.0, 0.0, TAU, 32, Color("f8fafc"), 3.0)
		draw_string(ThemeDB.fallback_font, center + Vector2(-18, 5), unit_id.right(1), HORIZONTAL_ALIGNMENT_CENTER, 36, 18, Color("0f172a"))
		for hp_index in range(unit["hp"]):
			draw_circle(center + Vector2(-7 + hp_index * 14, 31), 4.0, Color("facc15"))
	var end_rect := Rect2(Vector2(592, 230), Vector2(104, 52))
	draw_rect(end_rect, Color("2563eb") if controller.active_team == "blue" else Color("334155"), true)
	draw_string(ThemeDB.fallback_font, Vector2(607, 263), "END TURN", HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Color.WHITE)


func _unhandled_input(event: InputEvent) -> void:
	if event is not InputEventMouseButton or not event.pressed or event.button_index != MOUSE_BUTTON_LEFT:
		return
	if Rect2(Vector2(592, 230), Vector2(104, 52)).has_point(event.position):
		_execute("end_turn", {})
		return
	var cell := _screen_to_cell(event.position)
	if cell.is_empty():
		return
	var clicked_id := _unit_at(cell)
	if selected_unit_id.is_empty():
		if not clicked_id.is_empty() and controller.units[clicked_id]["team"] == "blue":
			selected_unit_id = clicked_id
			status_message = "%s selected" % clicked_id
			queue_redraw()
		return
	if not clicked_id.is_empty() and controller.units[clicked_id]["team"] == "blue":
		selected_unit_id = clicked_id
		status_message = "%s selected" % clicked_id
	elif not clicked_id.is_empty():
		_execute("attack_unit", {"unit_id": selected_unit_id, "target_id": clicked_id})
	else:
		_execute("move_unit", {"unit_id": selected_unit_id, "target": cell})


func _execute(action: String, arguments: Dictionary) -> void:
	var response = controller.perform_action(action, arguments)
	if response.get("ok", false):
		status_message = action.replace("_", " ").capitalize()
		selected_unit_id = ""
	else:
		status_message = response["error"]["message"]
	queue_redraw()


func _on_state_changed() -> void:
	if not selected_unit_id.is_empty() and not controller.units.has(selected_unit_id):
		selected_unit_id = ""
	queue_redraw()


func _screen_to_cell(position: Vector2) -> Dictionary:
	var local := position - BOARD_ORIGIN
	var x := int(floor(local.x / CELL_SIZE))
	var y := int(floor(local.y / CELL_SIZE))
	if x < 0 or x >= BOARD_WIDTH or y < 0 or y >= BOARD_HEIGHT:
		return {}
	return {"x": x, "y": y}


func _unit_at(cell: Dictionary) -> String:
	for unit_id in controller.units:
		if controller.units[unit_id]["position"] == cell:
			return unit_id
	return ""


func _cell_rect(cell: Dictionary) -> Rect2:
	return Rect2(BOARD_ORIGIN + Vector2(cell["x"], cell["y"]) * CELL_SIZE, Vector2.ONE * CELL_SIZE)


func _status_text() -> String:
	if controller.phase == "game_over":
		return "%s wins" % controller.result["winner"].capitalize()
	return "%s · %s" % [controller.phase.replace("_", " ").capitalize(), status_message]
