from dataclasses import asdict, dataclass
import json

from projection.publication import read_view
from projection.render import VisibleCell


TERMINAL_VIEW_SCHEMA = '''
CREATE TABLE IF NOT EXISTS terminal_views (
    terminal_id TEXT NOT NULL,
    frame_id INTEGER NOT NULL REFERENCES frames(frame_id),
    course_id TEXT NOT NULL REFERENCES lessons(course_id),
    work_id TEXT NOT NULL REFERENCES works(work_id),
    picture TEXT NOT NULL,
    visible TEXT NOT NULL,
    PRIMARY KEY (terminal_id, frame_id)
);
'''


@dataclass(frozen=True)
class ClaimedView:
    terminal_id: str
    frame_id: int
    course_id: str
    work_id: str
    picture: dict
    visible: tuple[VisibleCell, ...]


def claim_view(db, terminal_id, *, work_id=None, frame_id=None):
    frame = read_view(db, work_id=work_id, frame_id=frame_id)
    claim = ClaimedView(
        terminal_id, frame.frame_id, frame.course_id, frame.work_id,
        frame.payload(), frame.rendered.visible,
    )
    db.execute(
        '''INSERT INTO terminal_views(terminal_id, frame_id, course_id, work_id, picture, visible)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(terminal_id, frame_id) DO NOTHING''',
        (terminal_id, claim.frame_id, claim.course_id, claim.work_id, json.dumps(claim.picture),
         json.dumps([asdict(cell) for cell in claim.visible])),
    )
    return claim


def read_claimed_view(db, terminal_id, frame_id):
    row = db.execute(
        '''SELECT course_id, work_id, picture, visible FROM terminal_views
           WHERE terminal_id = ? AND frame_id = ?''', (terminal_id, str(frame_id)),
    ).fetchone()
    if row is None:
        raise PermissionError('the terminal has not claimed this frame')
    return ClaimedView(
        terminal_id, frame_id, row['course_id'], row['work_id'], json.loads(row['picture']),
        tuple(VisibleCell(**cell) for cell in json.loads(row['visible'])),
    )
