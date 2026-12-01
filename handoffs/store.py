from dataclasses import dataclass
import json

from handoffs.basis import matches_basis
from lesson.sequence import first_sequence


HANDOFF_SCHEMA = '''
CREATE TABLE IF NOT EXISTS handoffs (
    handoff_id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL,
    work_id TEXT NOT NULL,
    demo_id TEXT NOT NULL,
    frame_id INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('prepared', 'confirmed', 'cancelled')),
    basis TEXT NOT NULL,
    confirm_seq INTEGER,
    prepare_payload TEXT NOT NULL,
    confirm_payload TEXT,
    cancel_payload TEXT
);
CREATE TABLE IF NOT EXISTS handoff_transfers (
    handoff_id TEXT NOT NULL REFERENCES handoffs(handoff_id),
    source_cell_id INTEGER NOT NULL,
    demo_cell_id INTEGER NOT NULL,
    PRIMARY KEY (handoff_id, source_cell_id)
);
CREATE INDEX IF NOT EXISTS handoffs_by_work ON handoffs(work_id);
'''


@dataclass(frozen=True)
class Handoff:
    handoff_id: str
    course_id: str
    work_id: str
    demo_id: str
    frame_id: int
    status: str
    basis: dict
    confirm_seq: int | None
    prepare_payload: dict
    confirm_payload: dict | None
    cancel_payload: dict | None

    def current_payload(self):
        if self.confirm_payload is not None:
            return self.confirm_payload
        if self.cancel_payload is not None:
            return self.cancel_payload
        return self.prepare_payload


def handoff_payload(handoff_id, work_id, frame_id, demo_id, status, policy=None):
    if policy is None:
        from handoffs import policy as policy_module
        policy = policy_module.HANDOFF_POLICY
    return {
        'handoff_id': handoff_id, 'work_id': work_id, 'frame_id': frame_id,
        'demo_id': demo_id, 'status': status, 'policy': policy,
    }


def _from_row(row):
    return Handoff(
        row['handoff_id'], row['course_id'], row['work_id'], row['demo_id'],
        row['frame_id'], row['status'], json.loads(row['basis']), row['confirm_seq'],
        json.loads(row['prepare_payload']),
        None if row['confirm_payload'] is None else json.loads(row['confirm_payload']),
        None if row['cancel_payload'] is None else json.loads(row['cancel_payload']),
    )


def find_handoff(db, handoff_id):
    row = db.execute('SELECT * FROM handoffs WHERE handoff_id = ?', (str(handoff_id),)).fetchone()
    return None if row is None else _from_row(row)


def require_handoff(db, handoff_id):
    handoff = find_handoff(db, handoff_id)
    if handoff is None:
        raise LookupError('unknown handoff')
    return handoff


def write_handoff(db, handoff):
    db.execute(
        '''INSERT INTO handoffs
           (handoff_id, course_id, work_id, demo_id, frame_id, status, basis,
            confirm_seq, prepare_payload, confirm_payload, cancel_payload)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (handoff.handoff_id, handoff.course_id, handoff.work_id, handoff.demo_id,
         handoff.frame_id, handoff.status, json.dumps(handoff.basis), handoff.confirm_seq,
         json.dumps(handoff.prepare_payload),
         None if handoff.confirm_payload is None else json.dumps(handoff.confirm_payload),
         None if handoff.cancel_payload is None else json.dumps(handoff.cancel_payload)),
    )


def save_handoff(db, handoff):
    db.execute(
        '''UPDATE handoffs SET status = ?, confirm_seq = ?, prepare_payload = ?,
                  confirm_payload = ?, cancel_payload = ?
           WHERE handoff_id = ?''',
        (handoff.status, handoff.confirm_seq, json.dumps(handoff.prepare_payload),
         None if handoff.confirm_payload is None else json.dumps(handoff.confirm_payload),
         None if handoff.cancel_payload is None else json.dumps(handoff.cancel_payload),
         handoff.handoff_id),
    )


def record_transfer(db, handoff_id, source_cell_id, demo_cell_id):
    db.execute(
        'INSERT INTO handoff_transfers VALUES (?, ?, ?)',
        (handoff_id, source_cell_id, demo_cell_id),
    )


def transferred_demo_cell(db, handoff_id, source_cell_id):
    row = db.execute(
        'SELECT demo_cell_id FROM handoff_transfers WHERE handoff_id = ? AND source_cell_id = ?',
        (handoff_id, source_cell_id),
    ).fetchone()
    return None if row is None else row['demo_cell_id']


def confirmed_for_work(db, work_id):
    """An original is handed over successfully at most once."""
    row = db.execute(
        "SELECT * FROM handoffs WHERE work_id = ? AND status = 'confirmed' ORDER BY handoff_id",
        (work_id,),
    ).fetchone()
    return None if row is None else _from_row(row)


def live_prepared_for_work(db, work_id):
    """The live prepared handoff for a work, ignoring cancelled, confirmed and stale ones."""
    for row in db.execute(
        "SELECT * FROM handoffs WHERE work_id = ? AND status = 'prepared' ORDER BY handoff_id",
        (work_id,),
    ).fetchall():
        handoff = _from_row(row)
        if matches_basis(db, handoff.work_id, handoff.basis):
            return handoff
    return None


def selection_registered_before(db, selection_id, confirm_seq):
    seq = first_sequence(db, 'selection', selection_id)
    return seq is not None and confirm_seq is not None and seq < confirm_seq
