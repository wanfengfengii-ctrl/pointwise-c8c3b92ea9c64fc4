from dataclasses import dataclass

from receipts.issuance import WithdrawalReceipt
from terminal.selections import read_selection


@dataclass(frozen=True)
class ReceiptStatus:
    course_id: str
    selection_id: str
    frame_id: int
    receipt: WithdrawalReceipt | None

    def payload(self):
        result = {'course_id': self.course_id, 'selection_id': self.selection_id, 'frame_id': self.frame_id}
        if self.receipt is None:
            return {**result, 'status': 'pending'}
        return {**result, 'status': 'completed', 'receipt': self.receipt.payload()}


def read_first_receipt(db, course_id, selection_id):
    row = db.execute(
        'SELECT * FROM withdrawal_receipts WHERE course_id = ? AND selection_id = ?',
        (course_id, selection_id),
    ).fetchone()
    if row is None:
        return None
    return WithdrawalReceipt.from_row(row)


def lookup_receipt(db, course_id, selection_id):
    selection = read_selection(db, selection_id, course_id=course_id)
    receipt = read_first_receipt(db, course_id, selection_id)
    return ReceiptStatus(course_id, selection_id, selection.frame_id, receipt)


def list_course_receipts(db, course_id):
    rows = db.execute(
        'SELECT * FROM withdrawal_receipts WHERE course_id = ? ORDER BY selection_id', (course_id,)
    )
    return tuple(WithdrawalReceipt.from_row(row) for row in rows)
