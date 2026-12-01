from dataclasses import dataclass

from receipts.closure_items import ClosureItem, build_closure_item
from receipts.lookup import list_course_receipts
from terminal.selections import list_course_selections


@dataclass(frozen=True)
class WithdrawalSummary:
    completed: tuple[ClosureItem, ...]
    pending: tuple[ClosureItem, ...]

    def payload(self):
        return {
            'completed': [item.payload() for item in self.completed],
            'pending': [item.payload() for item in self.pending],
        }


def build_withdrawal_summary(db, course_id):
    receipts = {receipt.selection_id: receipt for receipt in list_course_receipts(db, course_id)}
    completed = []
    pending = []
    for selection in list_course_selections(db, course_id):
        receipt = receipts.get(selection.selection_id)
        item = build_closure_item(selection, receipt)
        if receipt is None:
            pending.append(item)
        else:
            completed.append(item)
    return WithdrawalSummary(tuple(completed), tuple(pending))
