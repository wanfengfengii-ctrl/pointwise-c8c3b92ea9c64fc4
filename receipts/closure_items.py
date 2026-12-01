from dataclasses import dataclass

from receipts.issuance import WithdrawalReceipt
from terminal.selections import OfflineSelection


@dataclass(frozen=True)
class ClosureItem:
    selection_id: str
    frame_id: int
    receipt: WithdrawalReceipt | None

    def payload(self):
        result = {'selection_id': self.selection_id, 'frame_id': self.frame_id}
        if self.receipt is not None:
            result['receipt'] = self.receipt.payload()
        return result


def build_closure_item(selection: OfflineSelection, receipt: WithdrawalReceipt | None):
    return ClosureItem(selection.selection_id, selection.frame_id, receipt)
