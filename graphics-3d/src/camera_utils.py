"""Camera framing helpers for generated land-layout scenes."""

import itertools
import math
import numbers


INSPECTION_VIEW_DIRECTIONS = {
    "top": (0.0, 0.0, 1.0),
    "isometric": (1.0, -1.0, 0.8),
    "side": (1.0, 0.0, 0.0),
}


def inspection_camera_views(bounds, margin=1.15, aspect_ratio=4 / 3):
    """Return orthographic camera poses that frame every scene-bound corner."""
    try:
        if len(bounds) != 2 or any(len(point) != 3 for point in bounds):
            raise ValueError
        normalized_bounds = tuple(
            tuple(float(value) for value in point) for point in bounds
        )
    except (TypeError, ValueError) as error:
        raise ValueError(
            "bounds must contain finite minimum and maximum XYZ points"
        ) from error
    if any(
        not isinstance(value, numbers.Real)
        or isinstance(value, bool)
        or not math.isfinite(float(value))
        for point in bounds
        for value in point
    ):
        raise ValueError("bounds must contain finite minimum and maximum XYZ points")
    if any(bounds[0][axis] > bounds[1][axis] for axis in range(3)):
        raise ValueError("bounds minimum must not exceed bounds maximum")
    if (
        not isinstance(margin, numbers.Real)
        or isinstance(margin, bool)
        or not math.isfinite(float(margin))
        or margin <= 1
    ):
        raise ValueError("margin must be finite and greater than 1")
    if (
        not isinstance(aspect_ratio, numbers.Real)
        or isinstance(aspect_ratio, bool)
        or not math.isfinite(float(aspect_ratio))
        or aspect_ratio <= 0
    ):
        raise ValueError("aspect_ratio must be positive and finite")

    minimum, maximum = normalized_bounds
    target = tuple((minimum[axis] + maximum[axis]) / 2 for axis in range(3))
    corners = list(
        itertools.product(
            (minimum[0], maximum[0]),
            (minimum[1], maximum[1]),
            (minimum[2], maximum[2]),
        )
    )
    diagonal = math.sqrt(
        sum((maximum[axis] - minimum[axis]) ** 2 for axis in range(3))
    )
    distance = max(diagonal * 2, 1.0)
    views = {}

    for name, direction in INSPECTION_VIEW_DIRECTIONS.items():
        length = math.sqrt(sum(component * component for component in direction))
        forward = tuple(component / length for component in direction)
        reference_up = (
            (0.0, 1.0, 0.0)
            if abs(forward[2]) > 0.99
            else (0.0, 0.0, 1.0)
        )
        right_raw = (
            forward[1] * reference_up[2] - forward[2] * reference_up[1],
            forward[2] * reference_up[0] - forward[0] * reference_up[2],
            forward[0] * reference_up[1] - forward[1] * reference_up[0],
        )
        right_length = math.sqrt(sum(value * value for value in right_raw))
        right = tuple(value / right_length for value in right_raw)
        up = (
            right[1] * forward[2] - right[2] * forward[1],
            right[2] * forward[0] - right[0] * forward[2],
            right[0] * forward[1] - right[1] * forward[0],
        )
        projected = []
        for corner in corners:
            relative = tuple(corner[axis] - target[axis] for axis in range(3))
            projected.append(
                (
                    sum(relative[axis] * right[axis] for axis in range(3)),
                    sum(relative[axis] * up[axis] for axis in range(3)),
                )
            )
        projected_width = max(point[0] for point in projected) - min(
            point[0] for point in projected
        )
        projected_height = max(point[1] for point in projected) - min(
            point[1] for point in projected
        )
        ortho_scale = max(projected_width, projected_height * aspect_ratio, 1e-6)
        ortho_scale *= margin
        position = tuple(
            target[axis] + forward[axis] * distance for axis in range(3)
        )
        views[name] = {
            "target": target,
            "direction": forward,
            "position": position,
            "distance": distance,
            "ortho_scale": ortho_scale,
            "aspect_ratio": float(aspect_ratio),
        }

    return views
