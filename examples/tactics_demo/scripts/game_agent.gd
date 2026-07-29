extends Node

const PROTOCOL_VERSION := "0.1.0"
const GAME_ID := "tactics-demo"


func agent_get_manifest() -> Dictionary:
	return {
		"protocol_version": PROTOCOL_VERSION,
		"game_id": GAME_ID,
		"state_schema": {
			"type": "object",
			"required": ["session_id", "revision", "phase", "active_team", "board", "units", "result"],
		},
		"actions": {
			"move_unit": {
				"type": "object",
				"required": ["unit_id", "target"],
				"additionalProperties": false,
			},
			"attack_unit": {
				"type": "object",
				"required": ["unit_id", "target_id"],
				"additionalProperties": false,
			},
			"end_turn": {
				"type": "object",
				"maxProperties": 0,
			},
		},
	}


func agent_reset(options: Dictionary) -> Dictionary:
	var controller = _controller()
	if controller == null:
		return _unavailable()
	return controller.reset_game(options)


func agent_get_state() -> Dictionary:
	var controller = _controller()
	if controller == null:
		return _unavailable()
	return controller.get_state()


func agent_list_actions() -> Dictionary:
	var controller = _controller()
	if controller == null:
		return _unavailable()
	return controller.list_actions()


func agent_perform_action(request: Dictionary) -> Dictionary:
	var controller = _controller()
	if controller == null:
		return _unavailable()
	var required := ["request_id", "expected_revision", "action", "arguments"]
	if request.size() != required.size():
		return _response_error(controller, "", "invalid_arguments", "action request has invalid fields", controller.events.size())
	for key in required:
		if not request.has(key):
			return _response_error(controller, "", "invalid_arguments", "missing request field: %s" % key, controller.events.size())
	var request_id = request["request_id"]
	if typeof(request_id) != TYPE_STRING or not _is_integral_number(request["expected_revision"]) or typeof(request["action"]) != TYPE_STRING or not request["arguments"] is Dictionary:
		return _response_error(controller, str(request_id), "invalid_arguments", "action request has invalid field types", controller.events.size())
	request["expected_revision"] = int(request["expected_revision"])
	var after_sequence: int = controller.events[-1]["sequence"] if not controller.events.is_empty() else 0
	if request["expected_revision"] != controller.revision:
		return _response_error(controller, request_id, "stale_revision", "expected_revision does not match current revision", after_sequence)
	var action_result: Dictionary = controller.perform_action(request["action"], request["arguments"])
	if not action_result.get("ok", false):
		var error: Dictionary = action_result["error"]
		return _response_error(controller, request_id, error["code"], error["message"], after_sequence)
	return {
		"request_id": request_id,
		"ok": true,
		"revision": controller.revision,
		"state": controller.get_state(),
		"events": controller.get_events(after_sequence),
	}


func agent_get_events(after_sequence) -> Dictionary:
	var controller = _controller()
	if controller == null:
		return _unavailable()
	if not _is_integral_number(after_sequence):
		return {
			"ok": false,
			"error": {"code": "invalid_arguments", "message": "after_sequence must be an integer"},
		}
	return {
		"revision": controller.revision,
		"events": controller.get_events(int(after_sequence)),
	}


func _controller():
	if not OS.get_cmdline_user_args().has("--e2e"):
		return null
	return get_node_or_null("/root/Main/GameController")


func _response_error(controller, request_id: String, code: String, message: String, after_sequence: int) -> Dictionary:
	return {
		"request_id": request_id,
		"ok": false,
		"revision": controller.revision,
		"state": controller.get_state(),
		"events": controller.get_events(after_sequence),
		"error": {"code": code, "message": message},
	}


func _unavailable() -> Dictionary:
	return {
		"ok": false,
		"error": {
			"code": "not_allowed",
			"message": "Game Agent API is available only in an --e2e session after the main scene is ready",
		},
	}


func _is_integral_number(value) -> bool:
	if typeof(value) == TYPE_INT:
		return true
	if typeof(value) != TYPE_FLOAT:
		return false
	return is_equal_approx(value, round(value))
