extends SceneTree

const Controller = preload("res://scripts/tactics_game_controller.gd")

var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var controller = Controller.new()
	root.add_child(controller)
	await process_frame
	_test_reset_determinism(controller)
	_test_movement_validation(controller)
	_test_attack_and_victory(controller)
	await _test_deterministic_ai(controller)
	controller.queue_free()
	if failures.is_empty():
		print("Godot domain tests: PASS")
		quit(0)
	else:
		for failure in failures:
			push_error(failure)
		print("Godot domain tests: FAIL (%d)" % failures.size())
		quit(1)


func _test_reset_determinism(controller) -> void:
	controller.reset_game({"seed": 0})
	var first: Dictionary = controller.get_state()
	controller.perform_action("move_unit", {
		"unit_id": "blue_1",
		"target": {"x": 2, "y": 1},
	})
	controller.reset_game({"seed": 0})
	_expect(controller.get_state() == first, "reset must restore an identical state")


func _test_movement_validation(controller) -> void:
	controller.reset_game({"seed": 0})
	var initial_revision: int = controller.revision
	var blocked: Dictionary = controller.perform_action("move_unit", {
		"unit_id": "blue_1",
		"target": {"x": 3, "y": 2},
	})
	_expect(not blocked["ok"] and blocked["error"]["code"] == "target_not_reachable", "movement must reject obstacles")
	_expect(controller.revision == initial_revision, "failed movement must not increment revision")
	var moved: Dictionary = controller.perform_action("move_unit", {
		"unit_id": "blue_1",
		"target": {"x": 2, "y": 1},
	})
	_expect(moved["ok"], "legal movement must succeed")
	_expect(controller.units["blue_1"]["position"] == {"x": 2, "y": 1}, "legal movement must update position")


func _test_attack_and_victory(controller) -> void:
	controller.reset_game({"seed": 0})
	controller.units["blue_1"]["position"] = {"x": 6, "y": 1}
	var first_hit: Dictionary = controller.perform_action("attack_unit", {
		"unit_id": "blue_1",
		"target_id": "red_1",
	})
	_expect(first_hit["ok"] and controller.units["red_1"]["hp"] == 1, "attack must reduce HP")
	controller.perform_action("attack_unit", {"unit_id": "blue_1", "target_id": "red_1"})
	_expect(not controller.units.has("red_1"), "second attack must defeat a 2 HP unit")
	controller.units["blue_1"]["position"] = {"x": 6, "y": 4}
	controller.perform_action("attack_unit", {"unit_id": "blue_1", "target_id": "red_2"})
	controller.perform_action("attack_unit", {"unit_id": "blue_1", "target_id": "red_2"})
	_expect(controller.phase == "game_over", "defeating the last enemy must end the game")
	_expect(controller.result == {"winner": "blue"}, "blue must be reported as winner")


func _test_deterministic_ai(controller) -> void:
	controller.reset_game({"seed": 0})
	var end_turn: Dictionary = controller.perform_action("end_turn", {})
	_expect(end_turn["ok"] and controller.phase == "red_turn", "end_turn must enter red phase synchronously")
	await process_frame
	await process_frame
	var first_state: Dictionary = controller.get_state()
	var first_events: Array = controller.get_events(0)
	controller.reset_game({"seed": 0})
	controller.perform_action("end_turn", {})
	await process_frame
	await process_frame
	_expect(controller.get_state() == first_state, "AI result must be deterministic")
	var completed := false
	for event in first_events:
		if event["type"] == "opponent_turn_completed":
			completed = true
	_expect(completed, "AI must emit opponent_turn_completed")


func _expect(condition: bool, message: String) -> void:
	if not condition:
		failures.append(message)

