from __future__ import annotations

import json
import os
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
    visual_dir: Path
    godot_log_path: Path
    report_json_path: Path
    report_markdown_path: Path

    @classmethod
    def create(cls, base_dir: Path, scenario_name: str, scenario_path: Path) -> ArtifactStore:
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
        run_id = f"{timestamp}-{_safe_name(scenario_name)}-{uuid4().hex[:8]}"
        root = base_dir.resolve() / run_id
        screenshots = root / "screenshots"
        visual = root / "visual"
        screenshots.mkdir(parents=True, exist_ok=False)
        visual.mkdir()
        shutil.copy2(scenario_path, root / "scenario.yaml")
        paths = cls(
            root=root,
            commands_path=root / "commands.jsonl",
            events_path=root / "events.jsonl",
            states_path=root / "states.jsonl",
            screenshots_dir=screenshots,
            visual_dir=visual,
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

    def visual_path(self, name: str) -> Path:
        filename = _safe_name(name)
        if not filename.lower().endswith(".png"):
            filename += ".png"
        return self.visual_dir / filename

    def write_visual_png(self, name: str, png: bytes) -> Path:
        path = self.visual_path(name)
        return self._write_png(path, png)

    def visual_artifact_path(
        self,
        *,
        target: str,
        view: str,
        render_pass: str,
        variant_id: str | None = None,
    ) -> Path:
        directory = self.visual_dir / "targets" / _safe_name(target)
        if variant_id is not None:
            directory = directory / "variants" / _safe_name(variant_id)
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{_safe_name(view)}-{_safe_name(render_pass)}.png"

    def write_visual_artifact_png(
        self,
        *,
        target: str,
        view: str,
        render_pass: str,
        png: bytes,
        variant_id: str | None = None,
    ) -> Path:
        return self._write_png(
            self.visual_artifact_path(
                target=target,
                view=view,
                render_pass=render_pass,
                variant_id=variant_id,
            ),
            png,
        )

    def write_contact_sheet(self) -> Path | None:
        """Build a stable visual index without altering source render artifacts."""
        files = sorted(self.visual_dir.rglob("*.png"))
        files = [path for path in files if path.is_file() and not path.is_symlink()]
        if not files:
            return None
        try:
            from PIL import Image, ImageDraw
        except ImportError as exc:
            raise RuntimeError("contact sheet requires game-agent-harness[visual]") from exc
        tiles: list[tuple[object, str]] = []
        tile_width = 0
        tile_height = 0
        for path in files:
            with Image.open(path) as image:
                converted = image.convert("RGB")
                tiles.append((converted.copy(), str(path.relative_to(self.visual_dir))))
                tile_width = max(tile_width, converted.width)
                tile_height = max(tile_height, converted.height)
        label_height = 20
        columns = min(4, len(tiles))
        rows = (len(tiles) + columns - 1) // columns
        sheet = Image.new(
            "RGB",
            (columns * tile_width, rows * (tile_height + label_height)),
            "black",
        )
        draw = ImageDraw.Draw(sheet)
        for index, (tile, label) in enumerate(tiles):
            x = (index % columns) * tile_width
            y = (index // columns) * (tile_height + label_height)
            sheet.paste(tile, (x, y))
            draw.text((x + 2, y + tile_height + 2), label, fill="white")
        output = self.visual_dir / "contact-sheet.png"
        temporary = output.with_suffix(".png.tmp")
        try:
            sheet.save(temporary, format="PNG")
            os.replace(temporary, output)
        finally:
            temporary.unlink(missing_ok=True)
        return output

    @staticmethod
    def _write_png(path: Path, png: bytes) -> Path:
        temporary = path.with_suffix(path.suffix + ".tmp")
        try:
            with temporary.open("xb") as handle:
                handle.write(png)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return path

    def write_json(self, name: str, value: Mapping[str, object]) -> Path:
        path = self.root / f"{_safe_name(name)}.json"
        temporary = path.with_suffix(".json.tmp")
        try:
            with temporary.open("x", encoding="utf-8") as handle:
                json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2)
                handle.write("\n")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return path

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
