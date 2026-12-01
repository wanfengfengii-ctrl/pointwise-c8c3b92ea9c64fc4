from dataclasses import dataclass

from canvas.grid import normalize_cells, require_integer
from canvas.material import read_work_bounds
from lesson.storage import ConflictError


@dataclass(frozen=True)
class PaintedStroke:
    work_id: str
    stroke_id: str
    piece_id: str
    cell_count: int


def record_stroke(db, work_id, stroke_id, raw_cells, layer):
    bounds = read_work_bounds(db, work_id)
    cells = normalize_cells(raw_cells, bounds)
    require_integer(layer, 'layer')
    if db.execute(
        'SELECT 1 FROM strokes WHERE work_id = ? AND stroke_id = ?', (work_id, stroke_id)
    ).fetchone():
        raise ConflictError('stroke number already exists in this work')
    order = db.execute(
        'SELECT COALESCE(MAX(paint_order), 0) + 1 FROM strokes WHERE work_id = ?', (work_id,)
    ).fetchone()[0]
    sheet = db.execute(
        "SELECT 1 FROM pieces WHERE work_id = ? AND piece_id = 'sheet'", (work_id,)
    ).fetchone()
    piece_id = 'sheet' if sheet else 'new'
    if sheet is None:
        db.execute(
            "INSERT INTO pieces(work_id, piece_id) VALUES (?, 'new') "
            'ON CONFLICT(work_id, piece_id) DO NOTHING', (work_id,),
        )
    db.execute(
        'INSERT INTO strokes(work_id, stroke_id, layer, paint_order) VALUES (?, ?, ?, ?)',
        (work_id, stroke_id, str(layer), order),
    )
    db.executemany(
        '''INSERT INTO material_cells(work_id, piece_id, stroke_id, local_x, local_y)
           VALUES (?, ?, ?, ?, ?)''',
        ((work_id, piece_id, stroke_id, x, y) for x, y in cells),
    )
    return PaintedStroke(work_id, stroke_id, piece_id, len(cells))
