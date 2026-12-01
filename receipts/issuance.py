from collections import Counter
from dataclasses import asdict, dataclass
import json


RECEIPT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS withdrawal_receipts (
    course_id TEXT NOT NULL,
    selection_id TEXT NOT NULL,
    original_frame_id INTEGER NOT NULL REFERENCES frames(frame_id),
    result_frame_id INTEGER REFERENCES frames(frame_id),
    result_frames TEXT,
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
class WorkPieceCount:
    work_id: str
    piece_id: str
    cells: int


@dataclass(frozen=True)
class WithdrawalReceipt:
    course_id: str
    selection_id: str
    original_frame_id: int
    items: tuple
    result_frame_id: int | None = None
    result_frames: dict | None = None

    def total(self):
        return sum(item.cells for item in self.items)

    def payload(self):
        base = {
            'course_id': self.course_id, 'selection_id': self.selection_id,
            'original_frame_id': self.original_frame_id, 'total': self.total(),
            'items': [asdict(item) for item in self.items],
        }
        if self.result_frames is not None:
            return {**base, 'result_frames': self.result_frames}
        return {**base, 'result_frame_id': self.result_frame_id}

    @classmethod
    def from_row(cls, row):
        items = json.loads(row['items'])
        if row['result_frames'] is None:
            return cls(
                row['course_id'], row['selection_id'], row['original_frame_id'],
                tuple(PieceCount(**item) for item in items), result_frame_id=row['result_frame_id'],
            )
        return cls(
            row['course_id'], row['selection_id'], row['original_frame_id'],
            tuple(WorkPieceCount(**item) for item in items),
            result_frames=json.loads(row['result_frames']),
        )


def issue_first_receipt(db, selection, removals, claim_work_id, result_frame_id, result_frames=None):
    """Record the one fixed first receipt for a selection.

    ``removals`` is a tuple of ``(work_id, RemovedCell)``. When removals stay
    inside the claimed work, or there are none, the original single-work
    receipt shape is kept. Cross-work removals list every piece by work and
    express the result through ``result_frames``.
    """
    works = {work_id for work_id, _ in removals}
    if works and works != {claim_work_id}:
        counts = Counter((work_id, cell.piece_id) for work_id, cell in removals)
        items = tuple(
            WorkPieceCount(work_id, piece_id, count)
            for (work_id, piece_id), count in sorted(counts.items())
        )
        receipt = WithdrawalReceipt(
            selection.course_id, selection.selection_id, selection.frame_id, items,
            result_frames=dict(result_frames),
        )
    else:
        counts = Counter(cell.piece_id for _, cell in removals)
        items = tuple(PieceCount(piece_id, count) for piece_id, count in sorted(counts.items()))
        receipt = WithdrawalReceipt(
            selection.course_id, selection.selection_id, selection.frame_id, items,
            result_frame_id=result_frame_id,
        )
    db.execute(
        '''INSERT INTO withdrawal_receipts
           (course_id, selection_id, original_frame_id, result_frame_id, result_frames, items)
           VALUES (?, ?, ?, ?, ?, ?)''',
        (receipt.course_id, receipt.selection_id, receipt.original_frame_id,
         receipt.result_frame_id,
         None if receipt.result_frames is None else json.dumps(receipt.result_frames),
         json.dumps([asdict(item) for item in receipt.items])),
    )
    return receipt
