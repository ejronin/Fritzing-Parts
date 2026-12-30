import math

BREADBOARD_PITCH_MM = 2.54
GEOMETRY_TOLERANCE_MM = 0.02

def grid_position(origin, steps):
    return round(origin + steps * BREADBOARD_PITCH_MM, 8)

def require_grid(points):
    if not points:
        raise ValueError("No connector positions")

    x0, y0 = points[0][:2]

    for point in points:
        x, y = point[:2]
        dx, dy = x - x0, y - y0

        ex = dx - round(dx / BREADBOARD_PITCH_MM) * BREADBOARD_PITCH_MM
        ey = dy - round(dy / BREADBOARD_PITCH_MM) * BREADBOARD_PITCH_MM

        if math.hypot(ex, ey) > GEOMETRY_TOLERANCE_MM:
            raise ValueError(f"Off-grid connector: {point}")

    return points

def radial_led_positions(center_x, insertion_y):
    half = BREADBOARD_PITCH_MM / 2

    return require_grid([
        (center_x - half, insertion_y, 1.2, 2),
        (center_x + half, insertion_y, 1.2, 2)
    ])


def axial_positions(width, height):
    """Formable axial leads centered on the breadboard grid."""
    span = math.ceil(
        (width - 4) / BREADBOARD_PITCH_MM
    ) * BREADBOARD_PITCH_MM

    left = (width - span) / 2
    right = left + span

    if left < 1 or right > width - 1:
        raise ValueError("Insufficient axial component canvas")

    return require_grid([
        (left, height / 2, 2, 2),
        (right, height / 2, 2, 2)
    ])
