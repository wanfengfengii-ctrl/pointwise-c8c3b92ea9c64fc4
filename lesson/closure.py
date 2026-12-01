from dataclasses import dataclass
import json

from lesson.session import read_lesson
from receipts.summary import build_withdrawal_summary


CLOSURE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS closures (
    course_id TEXT PRIMARY KEY REFERENCES lessons(course_id),
    summary TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class LessonClosure:
    course_id: str
    summary: dict

    def payload(self):
        return {'course_id': self.course_id, 'status': 'closed', **self.summary}


def read_closure(db, course_id):
    row = db.execute('SELECT summary FROM closures WHERE course_id = ?', (course_id,)).fetchone()
    if row is None:
        return None
    return LessonClosure(course_id, json.loads(row['summary']))


def close_lesson(db, course_id):
    read_lesson(db, course_id)
    existing = read_closure(db, course_id)
    if existing is not None:
        return existing
    summary = build_withdrawal_summary(db, course_id).payload()
    db.execute('INSERT INTO closures VALUES (?, ?)', (course_id, json.dumps(summary)))
    db.execute("UPDATE lessons SET status = 'closed' WHERE course_id = ?", (course_id,))
    return LessonClosure(course_id, summary)
