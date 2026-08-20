#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${GAME_AGENT_PYTHON:-$PROJECT_ROOT/.venv/bin/python}"

if ! command -v godot >/dev/null; then
  echo "VisualProbe requires Godot 4.6 with Forward+ support." >&2
  exit 2
fi
if ! godot --version | grep -q '^4\.6'; then
  echo "VisualProbe requires Godot 4.6." >&2
  exit 2
fi
if [[ ! -x "$PYTHON_BIN" ]] || ! "$PYTHON_BIN" -c 'import PIL, numpy, godot_e2e, jsonschema, mcp' >/dev/null 2>&1; then
  echo "Install visual dependencies with: .venv/bin/pip install -e '.[dev,visual]'" >&2
  exit 2
fi

export PYTHONPATH="$PROJECT_ROOT/orchestrator${PYTHONPATH:+:$PYTHONPATH}"
cd "$PROJECT_ROOT"
mkdir -p artifacts
godot --headless --path examples/visual_probe_fixture \
  --log-file "$PROJECT_ROOT/artifacts/visual-probe-godot-test.log" \
  --script res://tests/visual_probe_test_runner.gd
"$PYTHON_BIN" -m game_agent_harness run scenarios/visual_smoke.yaml
"$PYTHON_BIN" -m game_agent_harness run scenarios/visual_probe_v2.yaml
"$PYTHON_BIN" -m game_agent_harness run scenarios/visual_probe_per_variant_regression.yaml
