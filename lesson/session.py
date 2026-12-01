from canvas.material import copy_snapshot_material, create_material_work
from canvas.strokes import record_stroke
from lesson.storage import ConflictError
from lesson.templates import require_template
from projection.history import load_frame
from projection.publication import publish_current_frame


LESSON_SCHEMA = '''
CREATE TABLE IF NOT EXISTS lessons (
    course_id TEXT PRIMARY KEY,
    template_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('open', 'closed'))
);
CREATE TABLE IF NOT EXISTS works (
    work_id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL REFERENCES lessons(course_id),
    kind TEXT NOT NULL CHECK(kind IN ('original', 'demo'))
);
CREATE UNIQUE INDEX IF NOT EXISTS original_by_course
    ON works(course_id) WHERE kind = 'original';
'''


def _lesson_record(db, course_id):
    return db.execute(
        '''SELECT l.course_id, l.template_id, w.work_id, l.status
           FROM lessons AS l JOIN works AS w USING (course_id)
           WHERE l.course_id = ? AND w.kind = 'original' ''',
        (course_id,),
    ).fetchone()


def read_lesson(db, course_id):
    row = _lesson_record(db, course_id)
    if row is None:
        raise LookupError('unknown course')
    return dict(row)


def _register_work(db, course_id, work_id, kind):
    if db.execute('SELECT 1 FROM works WHERE work_id = ?', (work_id,)).fetchone():
        raise ConflictError('work number already exists')
    db.execute('INSERT INTO works VALUES (?, ?, ?)', (work_id, course_id, kind))


def open_lesson(db, classroom_data, course_id, template_id):
    template = require_template(classroom_data, template_id)
    existing = _lesson_record(db, course_id)
    if existing is not None:
        return dict(existing)
    work_id = f'original:{course_id}'
    db.execute('INSERT INTO lessons VALUES (?, ?, ?)', (course_id, template_id, 'open'))
    _register_work(db, course_id, work_id, 'original')
    create_material_work(db, work_id, template.bounds)
    for stroke in template.strokes:
        record_stroke(db, work_id, stroke.stroke_id, stroke.cells, stroke.layer)
    publish_current_frame(db, course_id, work_id)
    return read_lesson(db, course_id)


def find_work_course(db, work_id, *, original_only=False):
    row = db.execute('SELECT course_id, kind FROM works WHERE work_id = ?', (work_id,)).fetchone()
    if row is None:
        raise LookupError('unknown work')
    if original_only and row['kind'] != 'original':
        raise ValueError('arrangement requires a course original')
    return row['course_id']


def create_demo(db, frame_id, demo_id):
    source = load_frame(db, frame_id)
    if demo_id.startswith('original:'):
        raise ConflictError('work number is reserved for course originals')
    _register_work(db, source.course_id, demo_id, 'demo')
    copy_snapshot_material(db, demo_id, source.rendered.bounds, source.rendered.materials)
    return publish_current_frame(db, source.course_id, demo_id)
