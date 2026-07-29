from __future__ import annotations

import json
import re
import shutil
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from .reporting import RunReport


def _safe_name(value: str) -> str:
    sanitized = re.sub(r"[^A-Za-z0-9_.-]+", "-", Path(value).name).strip(".-")
    return sanitized or "artifact"


@dataclass(slots=True)
class ArtifactStore:
    root: Path
    commands_path: Path
    events_path: Path
    states_path: Path
    screenshots_dir: Path
    godot_log_path: Path
    report_json_path: Path
    report_markdown_path: Path

    @classmethod
    def create(cls, base_dir: Path, scenario_name: str, scenario_path: Path) -> ArtifactStore:
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
        run_id = f"{timestamp}-{_safe_name(scenario_name)}-{uuid4().hex[:8]}"
        root = base_dir.resolve() / run_id
        screenshots = root / "screenshots"
        screenshots.mkdir(parents=True, exist_ok=False)
        shutil.copy2(scenario_path, root / "scenario.yaml")
        paths = cls(
            root=root,
            commands_path=root / "commands.jsonl",
            events_path=root / "events.jsonl",
            states_path=root / "states.jsonl",
            screenshots_dir=screenshots,
            godot_log_path=root / "godot.log",
            report_json_path=root / "report.json",
            report_markdown_path=root / "report.md",
        )
        for path in (paths.commands_path, paths.events_path, paths.states_path):
            path.touch()
        return paths

    @staticmethod
    def _append_json(path: Path, value: Mapping[str, object]) -> None:
        with path.open("a", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, sort_keys=True)
            handle.write("\n")

    def record_command(self, command: Mapping[str, object]) -> None:
        self._append_json(self.commands_path, command)

    def record_event(self, event: Mapping[str, object]) -> None:
        self._append_json(self.events_path, event)

    def record_state(self, state: Mapping[str, object]) -> None:
        self._append_json(self.states_path, state)

    def screenshot_path(self, name: str) -> Path:
        filename = _safe_name(name)
        if not filename.lower().endswith(".png"):
            filename += ".png"
        return self.screenshots_dir / filename

    def finalize(
        self,
        report: RunReport,
        *,
        godot_logs: Iterable[Mapping[str, object]] = (),
    ) -> None:
        mode = "a" if self.godot_log_path.exists() else "w"
        with self.godot_log_path.open(mode, encoding="utf-8") as handle:
            for entry in godot_logs:
                handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True))
                handle.write("\n")
        self.report_json_path.write_text(
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        self.report_markdown_path.write_text(report.to_markdown(), encoding="utf-8")
