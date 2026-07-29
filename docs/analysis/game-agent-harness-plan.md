# Technical Plan: Game Agent Harness with Tactics Demo

## Goal

Implement an internal harness that lets Codex use CLI and pytest to launch a Godot game, inspect structured state, list and perform domain actions, wait for events, capture screenshots, and save diagnostic artifacts.

## Fixed decisions

- Godot 4.6.3 and GDScript.
- Python 3.11+.
- `godot-e2e` 1.2.x for process control, transport, input, and screenshots.
- Own deterministic tactics demo; external projects are inspiration only.
- CLI and pytest are the agent interface.
- No MCP, automatic code repair, multimodal evaluation, Unity, or Unreal in MVP.
- No remote CI configuration because this directory is not a Git repository.

## Repository structure

- `examples/tactics_demo/`: self-contained Godot project.
- `orchestrator/`: installable `game_agent_harness` Python package.
- `protocol/`: JSON Schemas for manifest, state, action response, and events.
- `scenarios/`: smoke, full domain, and UI scenarios.
- `tests/`: Python unit and integration tests.
- `scripts/verify.sh`: local verification entry point.

## Demo rules

- Board: 8x6 with fixed central obstacles.
- Teams: two blue and two red units.
- Unit: 2 HP, move range 3, attack range 1, damage 1.
- Phases: `blue_turn`, `red_turn`, `game_over`.
- Actions: `move_unit`, `attack_unit`, `end_turn`.
- Victory: eliminate both enemy units.
- Red AI processes units by ID, selects the closest target with ID tie-break, attacks when adjacent, otherwise follows the shortest legal path and then attacks if possible.
- AI runs through deferred frame-based work after `end_turn`.
- Domain controller is the sole source of truth. UI and agent adapter invoke the same controller.
- UI is drawn using Godot primitives; no external art.

## Game Agent API

Create an autoload at `/root/GameAgent`, enabled only during `--e2e` sessions:

```text
agent_get_manifest() -> Dictionary
agent_reset(options: Dictionary) -> Dictionary
agent_get_state() -> Dictionary
agent_list_actions() -> Dictionary
agent_perform_action(request: Dictionary) -> Dictionary
agent_get_events(after_sequence: int) -> Dictionary
```

Protocol version is `0.1.0`.

- State: `session_id`, `revision`, `phase`, `active_team`, board, units, and result.
- Action request: `request_id`, `expected_revision`, `action`, and `arguments`.
- Response: `ok`, current `revision`, state, new events, optional error.
- Event: `sequence`, `revision`, `type`, and `data`.
- Keep the latest 256 events.
- Values must be directly JSON serializable.
- Failed actions do not increment revision.

Stable errors:

```text
invalid_action
invalid_arguments
stale_revision
not_allowed
unit_not_found
target_not_reachable
target_out_of_range
game_over
```

## Python runner

`GameAgentSession` launches via `GodotE2E.launch`, waits for `/root/GameAgent`, validates the manifest, resets, executes scenario steps, and closes the process in `finally`.

Commands:

```bash
python -m game_agent_harness run scenarios/tactics_full.yaml
python -m game_agent_harness soak scenarios/tactics_smoke.yaml --runs 100
```

Supported YAML steps:

- `reset` with seed.
- `perform` with action and arguments.
- `wait_event` with event type and timeout.
- `assert_state` using JSON Pointer and `equals`, `exists`, or `contains`.
- `capture` with output name.
- UI input steps needed by `tactics_ui.yaml`.

Exit codes:

- 0: pass.
- 1: scenario/assertion failure.
- 2: process, transport, contract, or configuration failure.

## Artifacts

Each run creates:

```text
artifacts/<run-id>/
  scenario.yaml
  commands.jsonl
  events.jsonl
  states.jsonl
  screenshots/
  godot.log
  report.json
  report.md
```

Reports contain duration, result, failed step, expected and actual values, last state, and artifact paths.

## Verification

- Headless Godot domain tests: reset determinism, movement, obstacles, attack, defeat, game over, deterministic AI.
- Python tests: schemas, scenario parsing, JSON Pointer assertions, error classification, reports and artifacts.
- Integration: domain scenario, real mouse input, invalid action/arguments, stale revision, event timeout, process termination, screenshot.
- Soak: at least 99 of 100 runs pass and no orphan Godot processes remain.
- `scripts/verify.sh` runs Godot tests, Python tests, and one integration scenario.

## Security and compatibility

- Runtime API is available only in an e2e session.
- Use localhost, random port, and the session token supplied by `godot-e2e`.
- Do not expose generic node method calls through CLI.
- Validate all action arguments.
- Do not record secrets or paths outside the workspace.
- Keep the Python package and vendored Godot addon on the same pinned `godot-e2e` release.
- Preserve the Apache-2.0 notice for `godot-e2e`.
- Do not copy code or art from the reference demo projects.
