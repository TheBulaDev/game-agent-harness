extends Node

const PROTOCOL_VERSION := "0.1.0"

func agent_get_manifest() -> Dictionary:
	return {"protocol_version": PROTOCOL_VERSION, "visual_probe": _probe().manifest()}

func agent_prepare_visual_capture(request: Dictionary) -> Dictionary:
	return _probe().prepare_capture(request)

func agent_read_visual_capture() -> Dictionary:
	return _probe().read_capture()

func agent_inspect_geometry(request: Dictionary) -> Dictionary:
	return _probe().inspect_geometry(request)

func agent_apply_visual_variant(request: Dictionary) -> Dictionary:
	return _probe().apply_variant(request)

func agent_restore_visual_variant(request: Dictionary) -> Dictionary:
	return _probe().restore_variant(request.get("token", ""))

# Called only by the local automation server when a client disconnects.
func agent_cleanup_visual_probe() -> void:
	_probe().cleanup()

func _probe():
	return get_node_or_null("/root/Main/VisualProbeAdapter")
