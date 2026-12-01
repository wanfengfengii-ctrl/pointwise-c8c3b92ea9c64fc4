from dataclasses import dataclass


@dataclass(frozen=True)
class RemovedCell:
    cell_id: int
    piece_id: str


@dataclass(frozen=True)
class ErasureResult:
    work_id: str
    removed: tuple[RemovedCell, ...]


def withdraw_material(db, work_id, cell_ids):
    removed = []
    for cell_id in sorted(set(cell_ids)):
        row = db.execute(
            'SELECT piece_id FROM material_cells WHERE work_id = ? AND cell_id = ?',
            (work_id, cell_id),
        ).fetchone()
        if row is None:
            continue
        db.execute(
            'DELETE FROM material_cells WHERE work_id = ? AND cell_id = ?', (work_id, cell_id)
        )
        removed.append(RemovedCell(cell_id, row['piece_id']))
    return ErasureResult(work_id, tuple(removed))
