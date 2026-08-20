# VisualProbe V2

VisualProbe V2 is an opt-in extension of V1. A game selects it only with
`visual_probe.version: 2`; a V1 manifest and all V1 requests keep their original
orthographic behaviour.

## Manifest

`targets.<target>.views` is a map owned by the game. Each view has a declared
projection and an allowed render source. `gameplay` is only a manifest name: the
adapter maps it to its registered camera or deterministic rig. Clients cannot
send NodePath, camera names, method names or host paths.

```json
{"version":2,"targets":{"fixture":{"views":{"front":{"projection":"orthographic","source":"SubViewport"},"gameplay":{"projection":"perspective","source":"deterministic_rig"}},"render_passes":["beauty","silhouette"],"max_resolution":{"width":1280,"height":720}}}}
```

`agent_prepare_visual_capture` continues to require one `projection`; every
requested view must declare that projection. A response image includes its
actual `projection`; renderer metadata contains the approved `source`.

## YAML

```yaml
process_isolation: per_variant
steps:
  - capture_views:
      target: fixture
      views: [gameplay]
      projection: perspective
      render_passes: [beauty]
      resolution: {width: 640, height: 480}
  - assert_geometry:
      target: fixture
      path: /metrics/collision
      unavailable: true
```

`per_variant` starts and closes one Godot process per evaluated variant. The
default is `single_session`, preserving V1 behaviour. Variant artifact paths
remain keyed by their stable sorted parameter identifier.

## Geometry metrics

The required V1 fields remain unchanged. Optional `metrics` has `version: 1`
and the documented groups `landmarks`, `proportions`, `mesh_quality`,
`collision`, `world`, and `state`. Every group carries `status: available` or
`unavailable`; unavailable data is not treated as a successful numeric gate.
Values must be JSON-serializable and bounded by the message limits. Use
`assert_geometry.path` with a JSON Pointer for nested numeric gates.

Baseline `metadata.json` may add `image_metadata` keyed as
`target:view:pass`, with `projection` and `source`, to bind gameplay images to
their approved render source.

## Migration from V1

Keep a V1 manifest unchanged to retain V1. To migrate, set version to 2,
replace the target `views` array with the declared-view map, add `projection` to
each capture step (orthographic for controlled views), and use `perspective`
only for a manifest-declared `gameplay` view. No client camera reference is part
of the migration.
