class_name TacticsGameController
extends Node

signal state_changed

const BOARD_WIDTH := 8
const BOARD_HEIGHT := 6
const MOVE_RANGE := 3
const ATTACK_RANGE := 1
const DAMAGE := 1
const MAX_EVENTS := 256
const OBSTACLES := [
	{"x": 3, "y": 2},
	{"x": 4, "y": 2},
	{"x": 3, "y": 3},
	{"x": 4, "y": 3},
]

var session_id := "seed-0"
var revision := 0
var phase := "blue_turn"
var active_team := "blue"
var result = null
var units: Dictionary = {}
var events: Array = []
var _event_sequence := 0


func _ready() -> void:
	reset_game({"seed": 0})


func reset_game(options: Dictionary = {}) -> Dictionary:
	var seed_value = options.get("seed", 0)
	if not _is_integral_number(seed_value):
		return _failure("invalid_arguments", "seed must be an integer")
	seed_value = int(seed_value)
	session_id = "seed-%d" % seed_value
	revision = 0
	phase = "blue_turn"
	active_team = "blue"
	result = null
	events = []
	_event_sequence = 0
	units = {
		"blue_1": _unit("blue_1", "blue", 0, 1),
		"blue_2": _unit("blue_2", "blue", 0, 4),
		"red_1": _unit("red_1", "red", 7, 1),
		"red_2": _unit("red_2", "red", 7, 4),
	}
	_emit_event("game_reset", {"seed": seed_value})
	state_changed.emit()
	return {"ok": true, "state": get_state()}


func get_state() -> Dictionary:
	var serialized_units: Array = []
	var ids := units.keys()
	ids.sort()
	for unit_id in ids:
		serialized_units.append(units[unit_id].duplicate(true))
	return {
		"session_id": session_id,
		"revision": revision,
		"phase": phase,
		"active_team": active_team,
		"board": {
			"width": BOARD_WIDTH,
			"height": BOARD_HEIGHT,
			"obstacles": OBSTACLES.duplicate(true),
		},
		"units": serialized_units,
		"result": result,
	}


func list_actions() -> Dictionary:
	if phase == "game_over":
		return {"revision": revision, "actions": []}
	var actions: Array = [{"action": "end_turn", "arguments": {}}]
	var ids := units.keys()
	ids.sort()
	for unit_id in ids:
		var unit: Dictionary = units[unit_id]
		if unit["team"] != active_team:
			continue
		var targets: Array = []
		for cell in _reachable_cells(unit):
			targets.append(cell)
		if not targets.is_empty():
			actions.append({
				"action": "move_unit",
				"arguments": {"unit_id": unit_id, "targets": targets},
			})
		for target_id in ids:
			var target: Dictionary = units[target_id]
			if target["team"] != active_team and _distance(unit, target) <= ATTACK_RANGE:
				actions.append({
					"action": "attack_unit",
					"arguments": {"unit_id": unit_id, "target_id": target_id},
				})
	return {"revision": revision, "actions": actions}


func perform_action(action: String, arguments: Dictionary) -> Dictionary:
	if phase == "game_over":
		return _failure("game_over", "the game has already ended")
	if active_team != "blue":
		return _failure("not_allowed", "actions are disabled during the opponent turn")
	match action:
		"move_unit":
			return _move_unit(arguments)
		"attack_unit":
			return _attack_unit(arguments)
		"end_turn":
			if not arguments.is_empty():
				return _failure("invalid_arguments", "end_turn takes no arguments")
			return _end_blue_turn()
		_:
			return _failure("invalid_action", "unknown action: %s" % action)


func get_events(after_sequence) -> Array:
	if not _is_integral_number(after_sequence):
		return []
	after_sequence = int(after_sequence)
	var selected: Array = []
	for event in events:
		if event["sequence"] > after_sequence:
			selected.append(event.duplicate(true))
	return selected


func _move_unit(arguments: Dictionary) -> Dictionary:
	if not _has_exact_keys(arguments, ["unit_id", "target"]):
		return _failure("invalid_arguments", "move_unit requires unit_id and target")
	var unit_id = arguments.get("unit_id")
	var target = arguments.get("target")
	if typeof(unit_id) != TYPE_STRING or not _is_cell(target):
		return _failure("invalid_arguments", "unit_id and integer target coordinates are required")
	if not units.has(unit_id):
		return _failure("unit_not_found", "unit not found: %s" % unit_id)
	var unit: Dictionary = units[unit_id]
	if unit["team"] != active_team:
		return _failure("not_allowed", "unit does not belong to the active team")
	var normalized := {"x": int(target["x"]), "y": int(target["y"])}
	var reachable := false
	for cell in _reachable_cells(unit):
		if cell == normalized:
			reachable = true
			break
	if not reachable:
		return _failure("target_not_reachable", "target is not reachable")
	unit["position"] = normalized
	revision += 1
	_emit_event("unit_moved", {"unit_id": unit_id, "target": normalized})
	state_changed.emit()
	return {"ok": true}


func _attack_unit(arguments: Dictionary) -> Dictionary:
	if not _has_exact_keys(arguments, ["unit_id", "target_id"]):
		return _failure("invalid_arguments", "attack_unit requires unit_id and target_id")
	var unit_id = arguments.get("unit_id")
	var target_id = arguments.get("target_id")
	if typeof(unit_id) != TYPE_STRING or typeof(target_id) != TYPE_STRING:
		return _failure("invalid_arguments", "unit_id and target_id must be strings")
	if not units.has(unit_id) or not units.has(target_id):
		return _failure("unit_not_found", "attacker or target does not exist")
	var attacker: Dictionary = units[unit_id]
	var target: Dictionary = units[target_id]
	if attacker["team"] != active_team or target["team"] == active_team:
		return _failure("not_allowed", "invalid attacker or target team")
	if _distance(attacker, target) > ATTACK_RANGE:
		return _failure("target_out_of_range", "target is outside attack range")
	_apply_attack(unit_id, target_id)
	return {"ok": true}


func _end_blue_turn() -> Dictionary:
	phase = "red_turn"
	active_team = "red"
	revision += 1
	_emit_event("opponent_turn_started", {})
	state_changed.emit()
	call_deferred("_run_red_turn")
	return {"ok": true}


func _run_red_turn() -> void:
	if phase != "red_turn":
		return
	var red_ids: Array = []
	for unit_id in units:
		if units[unit_id]["team"] == "red":
			red_ids.append(unit_id)
	red_ids.sort()
	for red_id in red_ids:
		if not units.has(red_id) or phase == "game_over":
			continue
		var target_id := _nearest_enemy_id(units[red_id], "blue")
		if target_id.is_empty():
			break
		if _distance(units[red_id], units[target_id]) <= ATTACK_RANGE:
			_apply_attack(red_id, target_id)
		else:
			var step := _best_ai_destination(units[red_id], units[target_id])
			if not step.is_empty():
				units[red_id]["position"] = step
				revision += 1
				_emit_event("unit_moved", {"unit_id": red_id, "target": step})
				state_changed.emit()
			if units.has(target_id) and _distance(units[red_id], units[target_id]) <= ATTACK_RANGE:
				_apply_attack(red_id, target_id)
	if phase != "game_over":
		phase = "blue_turn"
		active_team = "blue"
		revision += 1
		_emit_event("opponent_turn_completed", {})
		state_changed.emit()


func _apply_attack(attacker_id: String, target_id: String) -> void:
	units[target_id]["hp"] -= DAMAGE
	revision += 1
	_emit_event("unit_attacked", {
		"unit_id": attacker_id,
		"target_id": target_id,
		"damage": DAMAGE,
		"remaining_hp": units[target_id]["hp"],
	})
	if units[target_id]["hp"] <= 0:
		var defeated_team: String = units[target_id]["team"]
		units.erase(target_id)
		_emit_event("unit_defeated", {"unit_id": target_id})
		if _team_unit_count(defeated_team) == 0:
			phase = "game_over"
			active_team = ""
			result = {"winner": "red" if defeated_team == "blue" else "blue"}
			_emit_event("game_over", result)
	state_changed.emit()


func _reachable_cells(unit: Dictionary) -> Array:
	var start: Dictionary = unit["position"]
	var frontier: Array = [start]
	var distances := {_cell_key(start): 0}
	var cells: Array = []
	while not frontier.is_empty():
		var current: Dictionary = frontier.pop_front()
		var current_distance: int = distances[_cell_key(current)]
		if current_distance >= MOVE_RANGE:
			continue
		for neighbor in _neighbors(current):
			var key := _cell_key(neighbor)
			if distances.has(key) or _is_blocked(neighbor, unit["id"]):
				continue
			distances[key] = current_distance + 1
			frontier.append(neighbor)
			cells.append(neighbor)
	cells.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return a["y"] < b["y"] or (a["y"] == b["y"] and a["x"] < b["x"])
	)
	return cells


func _best_ai_destination(unit: Dictionary, target: Dictionary) -> Dictionary:
	var candidates := _reachable_cells(unit)
	var best: Dictionary = {}
	var best_distance := 1_000_000
	for cell in candidates:
		var distance: int = absi(cell["x"] - target["position"]["x"]) + absi(cell["y"] - target["position"]["y"])
		if distance < best_distance:
			best_distance = distance
			best = cell
	return best


func _nearest_enemy_id(unit: Dictionary, enemy_team: String) -> String:
	var best_id := ""
	var best_distance := 1_000_000
	var ids := units.keys()
	ids.sort()
	for candidate_id in ids:
		var candidate: Dictionary = units[candidate_id]
		if candidate["team"] != enemy_team:
			continue
		var distance := _distance(unit, candidate)
		if distance < best_distance:
			best_distance = distance
			best_id = candidate_id
	return best_id


func _neighbors(cell: Dictionary) -> Array:
	var result_cells: Array = []
	for offset in [{"x": 1, "y": 0}, {"x": -1, "y": 0}, {"x": 0, "y": 1}, {"x": 0, "y": -1}]:
		var next := {"x": cell["x"] + offset["x"], "y": cell["y"] + offset["y"]}
		if next["x"] >= 0 and next["x"] < BOARD_WIDTH and next["y"] >= 0 and next["y"] < BOARD_HEIGHT:
			result_cells.append(next)
	return result_cells


func _is_blocked(cell: Dictionary, ignored_unit_id: String = "") -> bool:
	for obstacle in OBSTACLES:
		if obstacle == cell:
			return true
	for unit_id in units:
		if unit_id != ignored_unit_id and units[unit_id]["position"] == cell:
			return true
	return false


func _distance(first: Dictionary, second: Dictionary) -> int:
	return absi(first["position"]["x"] - second["position"]["x"]) + absi(first["position"]["y"] - second["position"]["y"])


func _team_unit_count(team: String) -> int:
	var count := 0
	for unit in units.values():
		if unit["team"] == team:
			count += 1
	return count


func _emit_event(type: String, data: Dictionary) -> void:
	_event_sequence += 1
	events.append({
		"sequence": _event_sequence,
		"revision": revision,
		"type": type,
		"data": data.duplicate(true),
	})
	while events.size() > MAX_EVENTS:
		events.pop_front()


func _failure(code: String, message: String) -> Dictionary:
	return {"ok": false, "error": {"code": code, "message": message}}


func _unit(id: String, team: String, x: int, y: int) -> Dictionary:
	return {
		"id": id,
		"team": team,
		"hp": 2,
		"move_range": MOVE_RANGE,
		"attack_range": ATTACK_RANGE,
		"damage": DAMAGE,
		"position": {"x": x, "y": y},
	}


func _is_cell(value) -> bool:
	return value is Dictionary and value.size() == 2 and value.has("x") and value.has("y") and _is_integral_number(value["x"]) and _is_integral_number(value["y"])


func _is_integral_number(value) -> bool:
	if typeof(value) == TYPE_INT:
		return true
	if typeof(value) != TYPE_FLOAT:
		return false
	return is_equal_approx(value, round(value))


func _has_exact_keys(value: Dictionary, expected: Array) -> bool:
	if value.size() != expected.size():
		return false
	for key in expected:
		if not value.has(key):
			return false
	return true


func _cell_key(cell: Dictionary) -> String:
	return "%d,%d" % [cell["x"], cell["y"]]
