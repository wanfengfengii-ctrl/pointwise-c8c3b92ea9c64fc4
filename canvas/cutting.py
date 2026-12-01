from dataclasses import dataclass

from canvas.grid import require_integer
from canvas.material import read_work_material
from canvas.placement import PiecePlacement, apply_piece_translation, plan_piece_translation
from lesson.storage import ConflictError


@dataclass(frozen=True)
class Arrangement:
    work_id: str
    cut_x: int
    pieces: tuple[PiecePlacement, ...]


def partition_material(cells, cut_x):
    left = []
    right = []
    for cell in cells:
        if cell.x < cut_x:
            left.append(cell)
        else:
            right.append(cell)
    return left, right


def arrange_work(db, work_id, cut_x, dx, dy):
    material = read_work_material(db, work_id)
    require_integer(cut_x, 'cut_x')
    if not 0 < cut_x < material.bounds.width:
        raise ValueError('cut must fall strictly inside the workspace')
    if tuple(piece.piece_id for piece in material.pieces) != ('sheet',):
        raise ConflictError('the work already has a piece arrangement')
    left, right = partition_material(material.cells, cut_x)
    left_placement = PiecePlacement('left', 0, 0)
    right_placement = plan_piece_translation(material.bounds, 'right', right, dx, dy)
    groups = ((left_placement, left), (right_placement, right))
    for placement, cells in groups:
        db.execute(
            'INSERT INTO pieces(work_id, piece_id) VALUES (?, ?)', (work_id, placement.piece_id)
        )
        db.executemany(
            'UPDATE material_cells SET piece_id = ? WHERE work_id = ? AND cell_id = ?',
            ((placement.piece_id, work_id, cell.cell_id) for cell in cells),
        )
        apply_piece_translation(db, work_id, placement)
    db.execute("DELETE FROM pieces WHERE work_id = ? AND piece_id = 'sheet'", (work_id,))
    return Arrangement(work_id, cut_x, (left_placement, right_placement))
