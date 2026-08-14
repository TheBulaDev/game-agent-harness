class_name VisualProbeAdapter
extends Node

const VIEWS := ["front", "back", "left", "right", "top"]
const PASSES := ["beauty", "silhouette", "depth", "normal", "object_id", "wireframe"]
const MARGIN := 1.15
var _tokens := {}
var _next_token := 1
var _viewport: SubViewport
var _capture_root: Node3D
var _capture_camera: Camera3D
var _capture_clone: Node3D
var _pending_capture := {}
var _pending_pairs: Array[Dictionary] = []
var _pending_index := 0

func _ready() -> void:
	_viewport = SubViewport.new()
	_viewport.size = Vector2i(1280, 720)
	_viewport.transparent_bg = false
	_viewport.own_world_3d = true
	_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(_viewport)
	_capture_root = Node3D.new()
	_viewport.add_child(_capture_root)
	var target: Node3D = get_node("../VisualProbeFixture")
	_capture_clone = target.duplicate(Node.DUPLICATE_USE_INSTANTIATION)
	_capture_root.add_child(_capture_clone)
	_capture_camera = Camera3D.new()
	_viewport.add_child(_capture_camera)
	_capture_camera.make_current()
	var light := DirectionalLight3D.new()
	light.rotation_degrees = Vector3(-45, -30, 0)
	light.light_energy = 1.2
	_viewport.add_child(light)

func manifest() -> Dictionary:
	return {"version": 1, "targets": {"fixture": {"views": VIEWS, "render_passes": PASSES, "max_resolution": {"width": 1280, "height": 720}, "variants": {"height_scale": {"type": "number", "default": 1.0, "minimum": 0.5, "maximum": 2.0}, "yaw": {"type": "number", "default": 0.0, "minimum": -3.14159, "maximum": 3.14159}}}}}

func capture(request: Dictionary) -> Dictionary:
	var prepared := prepare_capture(request)
	if not prepared.get("ok", false): return prepared
	return _error("visual_capture_failed", "synchronous capture is disabled; use prepare/read")

func prepare_capture(request: Dictionary) -> Dictionary:
	if request.get("target") != "fixture": return _error("unknown_visual_target", "target is not registered")
	if request.get("projection") != "orthographic": return _error("visual_capture_failed", "orthographic projection is required")
	var resolution = request.get("resolution", {})
	if not resolution is Dictionary or resolution.get("width", 0) <= 0 or resolution.get("height", 0) <= 0: return _error("visual_capture_failed", "invalid resolution")
	for view in request.get("views", []): if not VIEWS.has(view): return _error("unsupported_view", str(view))
	for pass_name in request.get("render_passes", []): if not PASSES.has(pass_name): return _error("unsupported_render_pass", str(pass_name))
	var target: Node3D = get_node("../VisualProbeFixture")
	_viewport.size = Vector2i(resolution["width"], resolution["height"])
	_capture_clone.transform = target.transform
	_capture_clone.scale = target.scale * Vector3(1.0, 1.01, 1.0)
	var bounds := _bounds(_capture_clone)
	_pending_capture = {"width": _viewport.size.x, "height": _viewport.size.y, "bounds": bounds}
	_pending_pairs = []
	for view in request["views"]:
		for pass_name in request["render_passes"]:
			_pending_pairs.append({"view": view, "render_pass": pass_name})
	_pending_index = 0
	_apply_pending_pair()
	return {"ok": true, "count": _pending_pairs.size()}

func read_capture() -> Dictionary:
	if _pending_pairs.is_empty() or _pending_index >= _pending_pairs.size():
		return _error("visual_capture_failed", "no capture is pending")
	var pair: Dictionary = _pending_pairs[_pending_index]
	var image := _viewport.get_texture().get_image()
	if pair["render_pass"] == "depth": image.convert(Image.FORMAT_RH)
	var png := image.save_png_to_buffer()
	if png.is_empty(): return _error("visual_capture_failed", "PNG encoding failed")
	var result := {"key": "%s-%s" % [pair["view"], pair["render_pass"]], "view": pair["view"], "render_pass": pair["render_pass"], "width": _pending_capture["width"], "height": _pending_capture["height"], "png_base64": Marshalls.raw_to_base64(png)}
	_pending_index += 1
	if _pending_index < _pending_pairs.size(): _apply_pending_pair()
	var version_info := Engine.get_version_info()
	var godot_version := "%d.%d.%d" % [version_info["major"], version_info["minor"], version_info["patch"]]
	return {"ok": true, "images": [result], "renderer": {"projection": "orthographic", "source": "SubViewport", "godot_version": godot_version, "platform": OS.get_name()}}

func _apply_pending_pair() -> void:
	var pair: Dictionary = _pending_pairs[_pending_index]
	_camera(_capture_camera, _pending_capture["bounds"], pair["view"], _viewport.size)
	_material(_capture_clone, pair["render_pass"])

func inspect_geometry(request: Dictionary) -> Dictionary:
	if request.get("target") != "fixture": return _error("unknown_visual_target", "target is not registered")
	var target: Node3D = get_node("../VisualProbeFixture")
	var snapshot := {"status":"available", "aabb": _aabb(_bounds(target)), "instances":0, "surfaces":0, "materials":0, "vertices":0, "triangles":0, "warnings":[]}
	var material_ids := {}
	for mesh_instance in _meshes(target):
		snapshot["instances"] += 1
		var mesh = mesh_instance.mesh
		if mesh == null: continue
		for surface in mesh.get_surface_count():
			snapshot["surfaces"] += 1
			var arrays = mesh.surface_get_arrays(surface)
			var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			snapshot["vertices"] += vertices.size()
			var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
			snapshot["triangles"] += int(indices.size() / 3) if not indices.is_empty() else int(vertices.size() / 3)
			if arrays[Mesh.ARRAY_NORMAL].is_empty(): snapshot["warnings"].append("surface_has_no_normals")
			var material = mesh_instance.get_active_material(surface)
			if material != null: material_ids[material.get_instance_id()] = true
	snapshot["materials"] = material_ids.size()
	return {"ok": true, "geometry_snapshot": snapshot}

func apply_variant(request: Dictionary) -> Dictionary:
	if request.get("target") != "fixture" or not request.get("values") is Dictionary: return _error("invalid_visual_variant", "invalid variant")
	var target: Node3D = get_node("../VisualProbeFixture")
	var saved = {"scale_y": target.scale.y, "rotation_y": target.rotation.y}
	for key in request["values"]:
		var value = request["values"][key]
		if typeof(value) != TYPE_FLOAT and typeof(value) != TYPE_INT: return _error("invalid_visual_variant", "variant must be numeric")
		if key == "height_scale" and (value < 0.5 or value > 2.0): return _error("invalid_visual_variant", "height_scale out of range")
		if key == "yaw" and (value < -3.14159 or value > 3.14159): return _error("invalid_visual_variant", "yaw out of range")
		if key == "height_scale": target.scale.y = value
		elif key == "yaw": target.rotation.y = value
		else: return _error("invalid_visual_variant", "unknown variant")
	var token = "variant-%d" % _next_token
	_next_token += 1
	_tokens[token] = saved
	return {"ok": true, "token": token}

func restore_variant(token: String) -> Dictionary:
	if not _tokens.has(token): return _error("invalid_visual_variant", "unknown token")
	var target: Node3D = get_node("../VisualProbeFixture")
	var saved = _tokens[token]
	target.scale.y = saved["scale_y"]
	target.rotation.y = saved["rotation_y"]
	_tokens.erase(token)
	return {"ok": true}

func _material(root: Node, pass_name: String) -> void:
	for instance in _meshes(root):
		if pass_name == "beauty": instance.material_override = null
		else: instance.material_override = _pass_material(pass_name)

func _pass_material(pass_name: String) -> Material:
	var shader := Shader.new()
	var fragment := ""
	if pass_name == "silhouette": fragment = "ALBEDO=vec3(1.0);"
	elif pass_name == "depth": fragment = "float d=FRAGCOORD.z; ALBEDO=vec3(d);"
	elif pass_name == "normal": fragment = "ALBEDO=NORMAL*0.5+0.5;"
	elif pass_name == "object_id": fragment = "ALBEDO=vec3(0.15,0.55,0.9);"
	else: fragment = "ALBEDO=vec3(1.0,0.7,0.1);"
	shader.code = "shader_type spatial; render_mode unshaded%s; void fragment(){%s}" % [", wireframe" if pass_name == "wireframe" else "", fragment]
	var material := ShaderMaterial.new()
	material.shader = shader
	return material

func _meshes(root: Node) -> Array[MeshInstance3D]:
	var result: Array[MeshInstance3D] = []
	if root is MeshInstance3D: result.append(root)
	for child in root.get_children(): result.append_array(_meshes(child))
	return result

func _bounds(root: Node3D) -> AABB:
	var result := AABB()
	var initialized := false
	for instance in _meshes(root):
		if instance.mesh == null: continue
		for corner in _corners(instance.mesh.get_aabb()):
			var point = root.to_local(instance.to_global(corner))
			result = AABB(point, Vector3.ZERO) if not initialized else result.expand(point)
			initialized = true
	return result

func _corners(bounds: AABB) -> Array[Vector3]:
	var result: Array[Vector3] = []
	for x in [0.0, bounds.size.x]: for y in [0.0, bounds.size.y]: for z in [0.0, bounds.size.z]: result.append(bounds.position + Vector3(x,y,z))
	return result

func _camera(camera: Camera3D, bounds: AABB, view: String, size: Vector2i) -> void:
	var center = bounds.get_center()
	var direction: Vector3 = {"front":Vector3(0,0,1),"back":Vector3(0,0,-1),"left":Vector3(-1,0,0),"right":Vector3(1,0,0),"top":Vector3(0,1,0)}[view]
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = max(bounds.size.y, bounds.size.x / (float(size.x) / float(size.y))) * MARGIN
	camera.position = center + direction * max(bounds.size.length(), 1.0) * 2.0
	camera.look_at(center, Vector3.FORWARD if view == "top" else Vector3.UP)

func _aabb(bounds: AABB) -> Dictionary:
	return {"position": {"x":bounds.position.x,"y":bounds.position.y,"z":bounds.position.z}, "size": {"x":bounds.size.x,"y":bounds.size.y,"z":bounds.size.z}}

func _error(code: String, message: String) -> Dictionary:
	return {"ok": false, "error": {"code": code, "message": message}}
