from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .errors import HarnessError
from .runner import ScenarioRunner
from .scenario import load_scenario


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="game-agent-harness")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("run", "soak"):
        child = subparsers.add_parser(command)
        child.add_argument("scenario", type=Path)
        child.add_argument("--artifacts", type=Path, default=Path("artifacts"))
        child.add_argument("--godot-path")
        if command == "soak":
            child.add_argument("--runs", type=int, default=100)
            child.add_argument("--minimum-pass-rate", type=float, default=0.99)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        scenario = load_scenario(args.scenario)
    except HarnessError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return exc.exit_code

    runner = ScenarioRunner(artifact_dir=args.artifacts, godot_path=args.godot_path)
    if args.command == "run":
        try:
            result = runner.run(scenario)
        except OSError as exc:
            print(f"artifact error: {exc}", file=sys.stderr)
            return 2
        print(f"{result.report.result}: {result.artifact_store.root}")
        if result.report.error:
            print(result.report.error, file=sys.stderr)
        return result.exit_code

    if args.runs < 1:
        print("--runs must be positive", file=sys.stderr)
        return 2
    if not 0.0 <= args.minimum_pass_rate <= 1.0:
        print("--minimum-pass-rate must be between 0 and 1", file=sys.stderr)
        return 2

    passed = 0
    for run_number in range(1, args.runs + 1):
        try:
            result = runner.run(scenario)
        except OSError as exc:
            print(f"artifact error: {exc}", file=sys.stderr)
            return 2
        passed += result.report.result == "passed"
        print(f"[{run_number}/{args.runs}] {result.report.result}: {result.artifact_store.root}")
        if result.report.result == "error":
            return 2
    rate = passed / args.runs
    print(f"soak: {passed}/{args.runs} passed ({rate:.1%})")
    return 0 if rate >= args.minimum_pass_rate else 1
