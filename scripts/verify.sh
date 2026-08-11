#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ -z "${GAME_AGENT_PYTHON:-}" ]]; then
  if [[ -x "$PROJECT_ROOT/.venv/bin/python" ]]; then
    GAME_AGENT_PYTHON="$PROJECT_ROOT/.venv/bin/python"
  else
    GAME_AGENT_PYTHON="python3"
  fi
fi

export PYTHONPATH="$PROJECT_ROOT/orchestrator${PYTHONPATH:+:$PYTHONPATH}"

cd "$PROJECT_ROOT"
mkdir -p artifacts

if ! "$GAME_AGENT_PYTHON" -c "import godot_e2e, jsonschema, mcp, pytest, yaml" >/dev/null 2>&1; then
  echo "Missing Python dependencies for $GAME_AGENT_PYTHON." >&2
  echo "Install them with: python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'" >&2
  exit 2
fi

godot --headless \
  --path examples/tactics_demo \
  --log-file "$PROJECT_ROOT/artifacts/godot-domain-tests.log" \
  --script res://tests/domain_test_runner.gd

"$GAME_AGENT_PYTHON" -m pytest
"$GAME_AGENT_PYTHON" -m ruff check .
"$GAME_AGENT_PYTHON" -m mypy
"$GAME_AGENT_PYTHON" -m game_agent_harness run scenarios/tactics_smoke.yaml
