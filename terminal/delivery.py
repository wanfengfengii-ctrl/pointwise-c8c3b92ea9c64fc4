from canvas.erasure import withdraw_material
from projection.publication import publish_current_frame, read_view
from receipts.issuance import issue_first_receipt
from terminal.retry import resolve_retry
from terminal.selections import mark_delivered
from terminal.views import read_claimed_view


def deliver_selection(db, terminal_id, selection_id, frame_id, raw_rect):
    decision = resolve_retry(db, terminal_id, selection_id, frame_id, raw_rect)
    if decision.receipt is not None:
        return decision.receipt
    selection = decision.selection
    claim = read_claimed_view(db, terminal_id, selection.frame_id)
    targets = (cell.cell_id for cell in claim.visible if selection.rect.contains(cell.x, cell.y))
    result = withdraw_material(db, claim.work_id, targets)
    if result.removed:
        frame = publish_current_frame(db, selection.course_id, result.work_id)
    else:
        frame = read_view(db, work_id=result.work_id)
    receipt = issue_first_receipt(db, selection, result, frame.frame_id)
    mark_delivered(db, selection)
    return receipt
