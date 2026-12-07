"""Trace a short SVG brush route through a field of unoriented edge tangents."""
from math import atan2, cos, sin


def turn_toward(heading, tangent, weight):
    delta = tangent - heading
    shortest = atan2(sin(2 * delta), cos(2 * delta)) / 2
    return heading + max(-.55, min(.55, shortest)) * weight


def trace_stroke(x, y, heading, length, flow, steps=4):
    route = [(x, y)]
    step = length / (2 * steps)
    for direction in (-1, 1):
        px, py, angle = x, y, heading
        for _ in range(steps):
            mx = px + direction * step * cos(angle) / 2
            my = py + direction * step * sin(angle) / 2
            tangent, weight = flow(mx, my)
            angle = turn_toward(angle, tangent, weight)
            px += direction * step * cos(angle)
            py += direction * step * sin(angle)
            if direction < 0:
                route.insert(0, (px, py))
            else:
                route.append((px, py))
    return route
