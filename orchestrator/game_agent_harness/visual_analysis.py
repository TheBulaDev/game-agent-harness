from __future__ import annotations

from dataclasses import asdict, dataclass
from io import BytesIO
from typing import Any, TypeAlias

from .errors import ConfigurationError

BoolMask: TypeAlias = Any

MAX_IMAGE_PIXELS = 4_000_000


@dataclass(frozen=True, slots=True)
class SilhouetteMetrics:
    occupancy: float
    center_x: float
    center_y: float
    width: int
    height: int
    islands: int


@dataclass(frozen=True, slots=True)
class VisualDiff:
    iou: float
    occupancy_delta: float
    center_distance: float
    width_delta: int
    height_delta: int
    contour_mean_distance: float
    contour_max_distance: float

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def silhouette_metrics(png: bytes) -> SilhouetteMetrics:
    array = _mask(png)
    import numpy as np

    count = int(array.sum())
    if not count:
        return SilhouetteMetrics(0.0, 0.0, 0.0, 0, 0, 0)
    ys, xs = np.nonzero(array)
    return SilhouetteMetrics(
        occupancy=count / array.size,
        center_x=float(xs.mean()),
        center_y=float(ys.mean()),
        width=int(xs.max() - xs.min() + 1),
        height=int(ys.max() - ys.min() + 1),
        islands=_islands(array),
    )


def compare_silhouettes(baseline_png: bytes, actual_png: bytes) -> VisualDiff:
    baseline = _mask(baseline_png)
    actual = _mask(actual_png)
    if baseline.shape != actual.shape:
        raise ConfigurationError("silhouette dimensions must match")
    import numpy as np

    union = int(np.logical_or(baseline, actual).sum())
    intersection = int(np.logical_and(baseline, actual).sum())
    baseline_metrics = silhouette_metrics(baseline_png)
    actual_metrics = silhouette_metrics(actual_png)
    contour_mean, contour_max = _contour_distance(baseline, actual)
    return VisualDiff(
        iou=1.0 if union == 0 else intersection / union,
        occupancy_delta=actual_metrics.occupancy - baseline_metrics.occupancy,
        center_distance=(
            (actual_metrics.center_x - baseline_metrics.center_x) ** 2
            + (actual_metrics.center_y - baseline_metrics.center_y) ** 2
        )
        ** 0.5,
        width_delta=actual_metrics.width - baseline_metrics.width,
        height_delta=actual_metrics.height - baseline_metrics.height,
        contour_mean_distance=contour_mean,
        contour_max_distance=contour_max,
    )


def depth_histogram(png: bytes, *, bins: int = 32) -> tuple[float, ...]:
    """Return a normalized histogram for a linear 16-bit depth PNG."""
    if bins < 1:
        raise ConfigurationError("depth histogram bins must be positive")
    try:
        import numpy as np
        from PIL import Image, ImageFile
    except ImportError as exc:
        raise ConfigurationError("visual analysis requires game-agent-harness[visual]") from exc
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    try:
        with Image.open(BytesIO(png)) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ConfigurationError("visual image exceeds pixel limit")
            if image.mode not in {"I;16", "I;16B", "I;16L"}:
                raise ConfigurationError("depth image must be a 16-bit grayscale PNG")
            values = np.asarray(image, dtype=np.uint16)
    except OSError as exc:
        raise ConfigurationError("visual image is not decodable") from exc
    histogram, _ = np.histogram(values, bins=bins, range=(0, 65536))
    total = int(histogram.sum())
    return tuple(float(value / total) if total else 0.0 for value in histogram)


def compare_depth_histograms(baseline_png: bytes, actual_png: bytes, *, bins: int = 32) -> float:
    baseline = depth_histogram(baseline_png, bins=bins)
    actual = depth_histogram(actual_png, bins=bins)
    return sum(abs(left - right) for left, right in zip(baseline, actual, strict=True)) / 2


def pass_oracle(png: bytes, render_pass: str) -> dict[str, float | int | str]:
    """Validate properties that are meaningful for a diagnostic pass only."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        raise ConfigurationError("visual analysis requires game-agent-harness[visual]") from exc
    if render_pass == "depth":
        try:
            histogram = depth_histogram(png)
        except ConfigurationError as exc:
            if "16-bit grayscale" not in str(exc):
                raise
            return {"status": "unavailable", "reason": "depth_png_is_not_16_bit"}
        return {"status": "available", "histogram_bins": len(histogram)}
    if render_pass not in {"normal", "object_id", "wireframe"}:
        return {"status": "unavailable"}
    try:
        with Image.open(BytesIO(png)) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ConfigurationError("visual image exceeds pixel limit")
            values = np.asarray(image.convert("RGB"))
    except OSError as exc:
        raise ConfigurationError("visual image is not decodable") from exc
    non_black = np.any(values > 0, axis=2)
    if not bool(non_black.any()):
        return {"status": "unavailable", "reason": "diagnostic_pass_has_no_pixels"}
    colors, counts = np.unique(values.reshape(-1, 3), axis=0, return_counts=True)
    background = colors[int(counts.argmax())]
    foreground = values[np.any(values != background, axis=2)]
    foreground_colors = (
        colors if len(colors) == 1 else np.unique(foreground.reshape(-1, 3), axis=0)
    )
    if render_pass == "object_id" and len(foreground_colors) != 1:
        raise ConfigurationError("object_id image must contain exactly one target ID color")
    if render_pass == "normal":
        mean = values[non_black].mean(axis=0)
        return {
            "status": "available",
            "mean_red": float(mean[0]),
            "mean_green": float(mean[1]),
            "mean_blue": float(mean[2]),
        }
    return {"status": "available", "edge_pixels": int(non_black.sum())}


def _mask(png: bytes) -> BoolMask:
    try:
        import numpy as np
        from PIL import Image, ImageFile
    except ImportError as exc:
        raise ConfigurationError("visual analysis requires game-agent-harness[visual]") from exc
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    try:
        with Image.open(BytesIO(png)) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ConfigurationError("visual image exceeds pixel limit")
            if "A" in image.getbands():
                alpha = np.asarray(image.getchannel("A"))
                return alpha > 0
            grayscale = np.asarray(image.convert("L"))
    except OSError as exc:
        raise ConfigurationError("visual image is not decodable") from exc
    # The fixture uses a dark opaque clear color; only the white silhouette
    # material is foreground. Treating every non-zero gray value as a mask
    # would turn the background into geometry.
    return grayscale >= 128


def _contour_distance(baseline: BoolMask, actual: BoolMask) -> tuple[float, float]:
    """Symmetric pixel distance between 4-connected mask contours."""
    import numpy as np

    baseline_points = np.argwhere(_contour(baseline))
    actual_points = np.argwhere(_contour(actual))
    if not len(baseline_points) and not len(actual_points):
        return 0.0, 0.0
    if not len(baseline_points) or not len(actual_points):
        return float("inf"), float("inf")
    distances: list[float] = []
    for source, destination in ((baseline_points, actual_points), (actual_points, baseline_points)):
        for point in source:
            squared = ((destination - point) ** 2).sum(axis=1)
            distances.append(float(np.sqrt(squared.min())))
    return float(np.mean(distances)), float(np.max(distances))


def _contour(mask: BoolMask) -> BoolMask:
    import numpy as np

    padded = np.pad(mask, 1, constant_values=False)
    interior = (
        padded[1:-1, 1:-1]
        & padded[:-2, 1:-1]
        & padded[2:, 1:-1]
        & padded[1:-1, :-2]
        & padded[1:-1, 2:]
    )
    return mask & ~interior


def _islands(mask: BoolMask) -> int:
    import numpy as np

    visited = np.zeros(mask.shape, dtype=bool)
    islands = 0
    height, width = mask.shape
    for y, x in zip(*np.nonzero(mask), strict=True):
        if visited[y, x]:
            continue
        islands += 1
        stack = [(int(y), int(x))]
        visited[y, x] = True
        while stack:
            current_y, current_x = stack.pop()
            for next_y, next_x in (
                (current_y - 1, current_x),
                (current_y + 1, current_x),
                (current_y, current_x - 1),
                (current_y, current_x + 1),
            ):
                if (
                    0 <= next_y < height
                    and 0 <= next_x < width
                    and mask[next_y, next_x]
                    and not visited[next_y, next_x]
                ):
                    visited[next_y, next_x] = True
                    stack.append((next_y, next_x))
    return islands
