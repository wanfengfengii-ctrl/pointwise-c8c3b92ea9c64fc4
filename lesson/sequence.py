"""A monotonic order shared by selection registration and handoff confirmation."""

SEQUENCE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS event_sequence (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    ref TEXT NOT NULL
);
'''


def next_sequence(db, kind, ref):
    result = db.execute('INSERT INTO event_sequence(kind, ref) VALUES (?, ?)', (kind, str(ref)))
    return result.lastrowid


def first_sequence(db, kind, ref):
    row = db.execute(
        'SELECT MIN(seq) AS seq FROM event_sequence WHERE kind = ? AND ref = ?',
        (kind, str(ref)),
    ).fetchone()
    return None if row is None else row['seq']
