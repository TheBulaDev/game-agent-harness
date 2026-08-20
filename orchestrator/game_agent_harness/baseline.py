from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from .errors import ConfigurationError
from .types import JSONObject

_REQUIRED_METADATA = frozenset(
    {"visual_probe_version", "godot_version", "renderer", "platform", "width", "height", "images"}
)
_MAX_BASELINE_FILE_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class BaselinePackage:
    root: Path
    metadata: JSONObject

    @classmethod
    def load(cls, root: Path) -> BaselinePackage:
        metadata = _read_json(root, Path("metadata.json"))
        missing = _REQUIRED_METADATA.difference(metadata)
        if missing:
            raise ConfigurationError(f"baseline metadata is missing: {', '.join(sorted(missing))}")
        if not isinstance(metadata["images"], dict):
            raise ConfigurationError("baseline metadata images must be an object")
        for key in ("visual_probe_version", "godot_version", "platform"):
            if not isinstance(metadata[key], (str, int)):
                raise ConfigurationError(f"baseline metadata {key} must be a string or integer")
        if not isinstance(metadata["renderer"], dict):
            raise ConfigurationError("baseline metadata renderer must be an object")
        width, height = metadata["width"], metadata["height"]
        if (
            isinstance(width, bool)
            or not isinstance(width, int)
            or width < 1
            or isinstance(height, bool)
            or not isinstance(height, int)
            or height < 1
        ):
            raise ConfigurationError("baseline metadata width and height must be positive integers")
        return cls(root=root, metadata=metadata)

    def image(self, *, target: str, view: str, render_pass: str) -> bytes:
        images = cast(JSONObject, self.metadata["images"])
        key = f"{target}:{view}:{render_pass}"
        relative = images.get(key)
        if not isinstance(relative, str):
            raise ConfigurationError(f"baseline is missing image mapping: {key}")
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or path.suffix.lower() != ".png":
            raise ConfigurationError("baseline image mapping must be a relative PNG path")
        return _read_file(self.root, path, _MAX_BASELINE_FILE_BYTES)

    def validate_capture(
        self, renderer: JSONObject, *, width: int, height: int, image_key: str | None = None
    ) -> None:
        image_metadata = self.metadata.get("image_metadata")
        if image_key is not None and isinstance(image_metadata, dict):
            declared = image_metadata.get(image_key)
            if not isinstance(declared, dict):
                raise ConfigurationError(
                    f"baseline metadata is missing image metadata: {image_key}"
                )
            for key, actual in (
                ("projection", renderer.get("projection")),
                ("source", renderer.get("source")),
            ):
                if declared.get(key) != actual:
                    raise ConfigurationError(
                        f"baseline image metadata does not match capture: {key}"
                    )
        for key, actual in (("renderer", renderer), ("width", width), ("height", height)):
            if self.metadata[key] != actual:
                raise ConfigurationError(f"baseline metadata does not match capture: {key}")


def _read_json(root: Path, relative: Path) -> JSONObject:
    try:
        raw = json.loads(_read_file(root, relative, _MAX_BASELINE_FILE_BYTES).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigurationError("baseline metadata is not valid JSON") from exc
    if not isinstance(raw, dict) or not all(isinstance(key, str) for key in raw):
        raise ConfigurationError("baseline metadata must be an object")
    return cast(JSONObject, raw)


def _read_file(root: Path, relative: Path, maximum: int) -> bytes:
    current = root
    if not root.is_dir() or root.is_symlink():
        raise ConfigurationError("baseline package is unavailable")
    for part in relative.parts[:-1]:
        current = current / part
        if not current.is_dir() or current.is_symlink():
            raise ConfigurationError("baseline path contains an unavailable directory")
    try:
        descriptor = os.open(current / relative.name, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as exc:
        raise ConfigurationError("baseline file is unavailable") from exc
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
            raise ConfigurationError("baseline file is not a bounded regular file")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            data = handle.read(maximum + 1)
        if len(data) > maximum:
            raise ConfigurationError("baseline file exceeds size limit")
        return data
    finally:
        os.close(descriptor)
