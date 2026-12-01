from canvas.erasure import withdraw_material
from handoffs import policy as policy_module
from handoffs.errors import PendingHandoff
from handoffs.targets import blocking_handoff, resolve_targets, selected_cells
from projection.history import read_current_frame
from projection.publication import publish_current_frame
from receipts.issuance import issue_first_receipt
from terminal.retry import resolve_retry
from terminal.selections import mark_delivered
from terminal.views import read_claimed_view


def _withdraw(db, resolved):
    removed = []
    for work_id in sorted({work_id for work_id, _ in resolved}):
        ids = tuple(cell_id for target_work, cell_id in resolved if target_work == work_id)
        result = withdraw_material(db, work_id, ids)
        removed.extend((work_id, cell) for cell in result.removed)
    return tuple(removed)


def deliver_selection(db, terminal_id, selection_id, frame_id, raw_rect):
    decision = resolve_retry(db, terminal_id, selection_id, frame_id, raw_rect)
    if decision.receipt is not None:
        return decision.receipt
    selection = decision.selection
    claim = read_claimed_view(db, terminal_id, selection.frame_id)
    resolved = resolve_targets(db, selection, claim, selected_cells(claim, selection.rect))
    blocked = blocking_handoff(db, claim.work_id, resolved)
    if blocked is not None and policy_module.HANDOFF_POLICY == 'protect':
        raise PendingHandoff(blocked.handoff_id)
    removed = _withdraw(db, resolved)
    touched = {work_id for work_id, _ in removed}
    frames = {
        work_id: publish_current_frame(db, selection.course_id, work_id).frame_id
        for work_id in touched
    }
    claim_frame = frames.get(claim.work_id, read_current_frame(db, claim.work_id).frame_id)
    receipt = issue_first_receipt(
        db, selection, removed, claim.work_id,
        result_frame_id=claim_frame, result_frames=frames,
    )
    mark_delivered(db, selection)
    return receipt
