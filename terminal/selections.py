from dataclasses import dataclass
import json

from canvas.grid import CellRect, parse_cell_rect
from lesson.sequence import next_sequence
from lesson.storage import ConflictError
from terminal.views import read_claimed_view


SELECTION_SCHEMA = '''
CREATE TABLE IF NOT EXISTS selections (
    selection_id TEXT PRIMARY KEY,
    terminal_id TEXT NOT NULL,
    course_id TEXT NOT NULL REFERENCES lessons(course_id),
    frame_id INTEGER NOT NULL,
    rect TEXT NOT NULL,
    delivered INTEGER NOT NULL DEFAULT 0 CHECK(delivered IN (0, 1)),
    FOREIGN KEY (terminal_id, frame_id) REFERENCES terminal_views(terminal_id, frame_id),
    UNIQUE (course_id, selection_id)
);
CREATE INDEX IF NOT EXISTS selections_by_course ON selections(course_id, selection_id);
'''


@dataclass(frozen=True)
class OfflineSelection:
    selection_id: str
    terminal_id: str
    course_id: str
    frame_id: int
    rect: CellRect
    delivered: bool

    def payload(self):
        return {
            'selection_id': self.selection_id, 'course_id': self.course_id,
            'frame_id': self.frame_id, 'rect': self.rect.coordinates(),
            'status': 'completed' if self.delivered else 'pending',
        }


def _selection_from_row(row):
    return OfflineSelection(
        row['selection_id'], row['terminal_id'], row['course_id'], row['frame_id'],
        parse_cell_rect(json.loads(row['rect'])), bool(row['delivered']),
    )


def _find_selection(db, selection_id):
    return db.execute('SELECT * FROM selections WHERE selection_id = ?', (selection_id,)).fetchone()


def save_offline_selection(db, terminal_id, selection_id, frame_id, raw_rect):
    rect = parse_cell_rect(raw_rect)
    existing = _find_selection(db, selection_id)
    if existing is not None:
        selection = _selection_from_row(existing)
        if (selection.terminal_id, selection.frame_id, selection.rect) != (terminal_id, frame_id, rect):
            raise ConflictError('selection number is already bound to other parameters')
        return selection
    claim = read_claimed_view(db, terminal_id, frame_id)
    next_sequence(db, 'selection', selection_id)
    db.execute(
        '''INSERT INTO selections(selection_id, terminal_id, course_id, frame_id, rect)
           VALUES (?, ?, ?, ?, ?)''',
        (selection_id, terminal_id, claim.course_id, frame_id, json.dumps(rect.coordinates())),
    )
    return OfflineSelection(selection_id, terminal_id, claim.course_id, frame_id, rect, False)


def read_selection(db, selection_id, *, terminal_id=None, course_id=None):
    row = _find_selection(db, selection_id)
    if row is None:
        raise LookupError('unknown selection')
    if terminal_id is not None and row['terminal_id'] != terminal_id:
        raise LookupError('unknown selection for this terminal')
    if course_id is not None and row['course_id'] != course_id:
        raise LookupError('unknown selection for this course')
    return _selection_from_row(row)


def list_course_selections(db, course_id):
    rows = db.execute(
        'SELECT * FROM selections WHERE course_id = ? ORDER BY selection_id', (course_id,)
    )
    return tuple(_selection_from_row(row) for row in rows)


def mark_delivered(db, selection):
    result = db.execute(
        'UPDATE selections SET delivered = 1 WHERE selection_id = ? AND delivered = 0',
        (selection.selection_id,),
    )
    if result.rowcount != 1:
        raise ConflictError('selection is no longer pending')
