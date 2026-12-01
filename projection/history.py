from dataclasses import asdict, dataclass
import json

from projection.render import RenderedFrame


FRAME_SCHEMA = '''
CREATE TABLE IF NOT EXISTS frames (
    frame_id INTEGER PRIMARY KEY AUTOINCREMENT,
    work_id TEXT NOT NULL REFERENCES material_works(work_id),
    course_id TEXT NOT NULL REFERENCES lessons(course_id),
    snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS current_frames (
    work_id TEXT PRIMARY KEY REFERENCES material_works(work_id),
    frame_id INTEGER NOT NULL REFERENCES frames(frame_id)
);
'''


@dataclass(frozen=True)
class FrameRecord:
    frame_id: int
    course_id: str
    rendered: RenderedFrame

    @property
    def work_id(self):
        return self.rendered.work_id

    def payload(self):
        return {'frame_id': self.frame_id, 'course_id': self.course_id, **self.rendered.picture()}


def store_frame(db, course_id, rendered):
    result = db.execute(
        'INSERT INTO frames(work_id, course_id, snapshot) VALUES (?, ?, ?)',
        (rendered.work_id, course_id, json.dumps(asdict(rendered))),
    )
    frame_id = result.lastrowid
    db.execute(
        '''INSERT INTO current_frames(work_id, frame_id) VALUES (?, ?)
           ON CONFLICT(work_id) DO UPDATE SET frame_id = excluded.frame_id''',
        (rendered.work_id, frame_id),
    )
    return FrameRecord(frame_id, course_id, rendered)


def load_frame(db, frame_id):
    # TEXT binding also handles IDs larger than the database integer range.
    row = db.execute(
        'SELECT course_id, snapshot FROM frames WHERE frame_id = ?', (str(frame_id),)
    ).fetchone()
    if row is None:
        raise LookupError('unknown frame')
    return FrameRecord(frame_id, row['course_id'], RenderedFrame.from_snapshot(json.loads(row['snapshot'])))


def read_current_frame(db, work_id):
    row = db.execute(
        'SELECT frame_id FROM current_frames WHERE work_id = ?', (work_id,)
    ).fetchone()
    if row is None:
        raise LookupError('unknown work')
    return load_frame(db, row['frame_id'])
