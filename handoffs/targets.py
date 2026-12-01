"""How a selection's fixed original targets resolve to actual works."""

from handoffs.store import (
    confirmed_for_work, live_prepared_for_work, selection_registered_before,
    transferred_demo_cell,
)


def selected_cells(claim, rect):
    return tuple(cell for cell in claim.visible if rect.contains(cell.x, cell.y))


def _cell_exists(db, work_id, cell_id):
    return db.execute(
        'SELECT 1 FROM material_cells WHERE work_id = ? AND cell_id = ?', (work_id, cell_id)
    ).fetchone() is not None


def resolve_targets(db, selection, claim, cells):
    """Pair each selected fixed-frame cell with the work and row it now lives in.

    A selection registered before its claimed original was confirmed follows its
    original material into the delivered right piece. Later selections only see
    surviving material inside the claimed work.
    """
    confirmed = confirmed_for_work(db, claim.work_id)
    follow_transfer = (
        confirmed is not None
        and selection_registered_before(db, selection.selection_id, confirmed.confirm_seq)
    )
    resolved = []
    for cell in cells:
        if follow_transfer:
            demo_cell = transferred_demo_cell(db, confirmed.handoff_id, cell.cell_id)
            if demo_cell is not None:
                if _cell_exists(db, confirmed.demo_id, demo_cell):
                    resolved.append((confirmed.demo_id, demo_cell))
                continue
        if _cell_exists(db, claim.work_id, cell.cell_id):
            resolved.append((claim.work_id, cell.cell_id))
    return tuple(resolved)


def blocking_handoff(db, claim_work_id, resolved):
    """The live prepared handoff whose right piece this order would withdraw from."""
    handoff = live_prepared_for_work(db, claim_work_id)
    if handoff is None:
        return None
    for work_id, cell_id in resolved:
        if work_id != claim_work_id:
            continue
        row = db.execute(
            'SELECT piece_id FROM material_cells WHERE work_id = ? AND cell_id = ?',
            (work_id, cell_id),
        ).fetchone()
        if row is not None and row['piece_id'] == 'right':
            return handoff
    return None
