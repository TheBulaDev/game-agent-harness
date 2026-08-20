extends SceneTree

const CommandHandler = preload("res://addons/godot_e2e/command_handler.gd")

func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var handler = CommandHandler.new(null)
	assert(handler.execute({"id": 1, "action": "set_property"})["error"] == "visual_probe_action_not_allowed")
	assert(handler.execute({"id": 2, "action": "call_method", "path": "/root/Other", "method": "x"})["error"] == "visual_probe_action_not_allowed")
	assert(handler.execute({"id": 3, "action": "change_scene", "scene_path": "res://other.tscn"})["error"] == "visual_probe_action_not_allowed")
	assert(handler.execute({"id": 4, "action": "screenshot", "save_path": "/tmp/client.png"})["error"] == "visual_probe_action_not_allowed")
	assert(handler.execute({"id": 5, "action": "batch", "commands": []})["error"] == "visual_probe_action_not_allowed")
	assert(handler.execute({"id": 6, "action": "call_method", "path": "/root/GameAgent", "method": "agent_capture_visual"})["error"] == "visual_probe_action_not_allowed")
	var packed_scene: PackedScene = load("res://main.tscn")
	var scene: Node = packed_scene.instantiate()
	root.add_child(scene)
	await process_frame
	var probe = scene.get_node("VisualProbeAdapter")
	var manifest: Dictionary = probe.manifest()
	assert(manifest["targets"].has("fixture"))
	assert(manifest["targets"]["fixture"]["render_passes"].size() == 6)
	assert(manifest["version"] == 2)
	assert(manifest["targets"]["fixture"]["views"].has("gameplay"))
	assert(probe.prepare_capture({"target": "fixture", "views": ["unknown"], "render_passes": ["beauty"], "resolution": {"width": 16, "height": 16}, "projection": "perspective"})["error"]["code"] == "unsupported_view")
	assert(probe.prepare_capture({"target": "fixture", "views": ["gameplay"], "render_passes": ["beauty"], "resolution": {"width": 16, "height": 16}, "projection": "orthographic"})["error"]["code"] == "invalid_visual_request")
	assert(probe.prepare_capture({"target": "fixture", "views": ["gameplay"], "render_passes": ["beauty"], "resolution": {"width": 16, "height": 16}, "projection": "perspective", "camera_path": "/root/Camera"})["error"]["code"] == "invalid_visual_request")
	assert(probe.prepare_capture({"target": "fixture", "views": ["front"], "render_passes": ["beauty"], "resolution": {"width": 1281, "height": 16}, "projection": "orthographic"})["error"]["code"] == "invalid_visual_request")
	var geometry: Dictionary = probe.inspect_geometry({"target": "fixture"})
	assert(geometry["ok"])
	assert(geometry["geometry_snapshot"]["triangles"] > 0)
	assert(geometry["geometry_snapshot"]["metrics"]["collision"]["status"] == "unavailable")
	var target: Node3D = scene.get_node("VisualProbeFixture")
	var original_scale := target.scale.y
	var original_yaw := target.rotation.y
	var applied: Dictionary = probe.apply_variant({"target": "fixture", "values": {"height_scale": 1.2, "yaw": 0.5}})
	assert(applied["ok"])
	assert(is_equal_approx(target.scale.y, 1.2))
	var restored: Dictionary = probe.restore_variant(applied["token"])
	assert(restored["ok"])
	assert(is_equal_approx(target.scale.y, original_scale))
	assert(is_equal_approx(target.rotation.y, original_yaw))
	var second: Dictionary = probe.apply_variant({"target": "fixture", "values": {"height_scale": 1.1}})
	assert(second["ok"])
	probe.cleanup()
	assert(is_equal_approx(target.scale.y, original_scale))
	assert(is_equal_approx(target.rotation.y, original_yaw))
	quit(0)
