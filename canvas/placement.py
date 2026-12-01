from dataclasses import dataclass

from canvas.grid import require_integer


@dataclass(frozen=True)
class PiecePlacement:
    piece_id: str
    dx: int
    dy: int


def plan_piece_translation(bounds, piece_id, cells, dx, dy):
    require_integer(dx, 'dx')
    require_integer(dy, 'dy')
    for cell in cells:
        x = cell.local_x + dx
        y = cell.local_y + dy
        if not bounds.contains(x, y):
            raise ValueError(f'piece {piece_id} would move material outside the workspace')
    return PiecePlacement(piece_id, dx, dy)


def apply_piece_translation(db, work_id, placement):
    result = db.execute(
        'UPDATE pieces SET dx = ?, dy = ? WHERE work_id = ? AND piece_id = ?',
        (str(placement.dx), str(placement.dy), work_id, placement.piece_id),
    )
    if result.rowcount != 1:
        raise LookupError('unknown piece')
