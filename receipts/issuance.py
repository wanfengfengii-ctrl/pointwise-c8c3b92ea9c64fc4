from collections import Counter
from dataclasses import asdict, dataclass
import json

from canvas.erasure import ErasureResult


RECEIPT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS withdrawal_receipts (
    course_id TEXT NOT NULL,
    selection_id TEXT NOT NULL,
    original_frame_id INTEGER NOT NULL REFERENCES frames(frame_id),
    result_frame_id INTEGER NOT NULL REFERENCES frames(frame_id),
    items TEXT NOT NULL,
    PRIMARY KEY (course_id, selection_id),
    FOREIGN KEY (course_id, selection_id) REFERENCES selections(course_id, selection_id)
);
'''


@dataclass(frozen=True)
class PieceCount:
    piece_id: str
    cells: int


@dataclass(frozen=True)
class WithdrawalReceipt:
    course_id: str
    selection_id: str
    original_frame_id: int
    result_frame_id: int
    items: tuple[PieceCount, ...]

    def payload(self):
        return {
            'course_id': self.course_id, 'selection_id': self.selection_id,
            'original_frame_id': self.original_frame_id, 'result_frame_id': self.result_frame_id,
            'total': sum(item.cells for item in self.items),
            'items': [asdict(item) for item in self.items],
        }

    @classmethod
    def from_row(cls, row):
        items = tuple(PieceCount(**item) for item in json.loads(row['items']))
        return cls(row['course_id'], row['selection_id'], row['original_frame_id'], row['result_frame_id'], items)


def count_removed_by_piece(result: ErasureResult):
    counts = Counter(cell.piece_id for cell in result.removed)
    return tuple(PieceCount(piece_id, count) for piece_id, count in sorted(counts.items()))


def issue_first_receipt(db, selection, result, result_frame_id):
    receipt = WithdrawalReceipt(
        selection.course_id, selection.selection_id, selection.frame_id, result_frame_id,
        count_removed_by_piece(result),
    )
    db.execute(
        '''INSERT INTO withdrawal_receipts
           (course_id, selection_id, original_frame_id, result_frame_id, items)
           VALUES (?, ?, ?, ?, ?)''',
        (receipt.course_id, receipt.selection_id, receipt.original_frame_id, receipt.result_frame_id,
         json.dumps([asdict(item) for item in receipt.items])),
    )
    return receipt
