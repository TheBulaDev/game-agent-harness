from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .types import JSONObject


@dataclass(slots=True)
class RunReport:
    scenario: str
    result: str
    duration_seconds: float
    artifact_dir: str
    failed_step: int | None = None
    error: str | None = None
    expected: Any = None
    actual: Any = None
    last_state: JSONObject | None = None
    visual_metrics: list[dict[str, object]] | None = None
    visual_diffs: list[dict[str, object]] | None = None
    variants: list[dict[str, object]] | None = None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        for key in ("visual_metrics", "visual_diffs", "variants"):
            if result[key] is None:
                del result[key]
        return result

    def to_markdown(self) -> str:
        lines = [
            f"# Scenario report: {self.scenario}",
            "",
            f"- Result: `{self.result}`",
            f"- Duration: `{self.duration_seconds:.3f}s`",
            f"- Artifacts: `{self.artifact_dir}`",
        ]
        if self.failed_step is not None:
            lines.append(f"- Failed step: `{self.failed_step}`")
        if self.error:
            lines.extend(("", "## Failure", "", self.error))
        if self.expected is not None or self.actual is not None:
            lines.extend(
                (
                    "",
                    "## Assertion",
                    "",
                    f"- Expected: `{self.expected!r}`",
                    f"- Actual: `{self.actual!r}`",
                )
            )
        if self.visual_diffs:
            lines.extend(("", "## Visual comparisons", ""))
            for diff in self.visual_diffs:
                lines.append(
                    f"- `{diff.get('target')}` `{diff.get('view')}`: IoU `{diff.get('iou')}`"
                )
        if self.variants:
            lines.extend(("", "## Variants", ""))
            lines.append(f"- Evaluated: `{len(self.variants)}`")
        return "\n".join(lines) + "\n"
