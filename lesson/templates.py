from dataclasses import dataclass
import json
from pathlib import Path
import re

from canvas.grid import GridBounds, normalize_cells, require_integer


DATA_PATH = Path(__file__).resolve().parent.parent / 'data' / 'classroom.json'
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]*')


def require_identifier(value, field):
    if not isinstance(value, str) or IDENTIFIER.fullmatch(value) is None:
        raise ValueError(f'{field} must be a nonempty identifier')
    return value


@dataclass(frozen=True)
class TemplateStroke:
    stroke_id: str
    layer: int
    cells: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class LessonTemplate:
    template_id: str
    bounds: GridBounds
    strokes: tuple[TemplateStroke, ...]


@dataclass(frozen=True)
class ClassroomData:
    templates: dict[str, LessonTemplate]
    steps: tuple[dict, ...]


def load_classroom_data(path=DATA_PATH):
    document = json.loads(Path(path).read_text(encoding='utf-8'))
    templates = {}
    for template_id, raw in document['templates'].items():
        require_identifier(template_id, 'template_id')
        bounds = GridBounds(raw['width'], raw['height'])
        strokes = []
        used = set()
        for stroke in raw['strokes']:
            stroke_id = require_identifier(stroke['stroke_id'], 'stroke_id')
            if stroke_id in used:
                raise ValueError(f'template {template_id} repeats stroke {stroke_id}')
            used.add(stroke_id)
            layer = require_integer(stroke['layer'], 'layer')
            strokes.append(TemplateStroke(stroke_id, layer, normalize_cells(stroke['cells'], bounds)))
        templates[template_id] = LessonTemplate(template_id, bounds, tuple(strokes))
    return ClassroomData(templates, tuple(document['steps']))


def require_template(data, template_id):
    if template_id not in data.templates:
        raise LookupError('unknown template')
    return data.templates[template_id]
