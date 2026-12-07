"""Color-matched SVG brush passes for the gaps in the gallery grounds."""
import json
from pathlib import Path


def coverage_strokes(slug):
    path = Path(__file__).with_name('canvas-coverage-strokes.json')
    data = json.loads(path.read_text())
    for x0, y0, x1, y1, width, color in data[slug]:
        yield f'M{x0} {y0}L{x1} {y1}', color, width
