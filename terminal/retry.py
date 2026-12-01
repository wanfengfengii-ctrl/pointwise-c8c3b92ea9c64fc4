from dataclasses import dataclass

from canvas.grid import parse_cell_rect
from lesson.storage import ConflictError
from receipts.issuance import WithdrawalReceipt
from receipts.lookup import read_first_receipt
from terminal.selections import OfflineSelection, read_selection


@dataclass(frozen=True)
class DeliveryDecision:
    selection: OfflineSelection
    receipt: WithdrawalReceipt | None


def check_delivery_parameters(selection, frame_id, raw_rect):
    rect = parse_cell_rect(raw_rect)
    if frame_id != selection.frame_id or rect != selection.rect:
        raise ConflictError('selection parameters differ from the original order')


def resolve_retry(db, terminal_id, selection_id, frame_id, raw_rect):
    selection = read_selection(db, selection_id, terminal_id=terminal_id)
    check_delivery_parameters(selection, frame_id, raw_rect)
    receipt = read_first_receipt(db, selection.course_id, selection.selection_id)
    return DeliveryDecision(selection, receipt)
