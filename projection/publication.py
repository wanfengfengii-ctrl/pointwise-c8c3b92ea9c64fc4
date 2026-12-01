from canvas.material import read_work_material
from projection.history import load_frame, read_current_frame, store_frame
from projection.render import render_work


def publish_current_frame(db, course_id, work_id):
    material = read_work_material(db, work_id)
    return store_frame(db, course_id, render_work(material))


def read_view(db, *, work_id=None, frame_id=None):
    if (work_id is None) == (frame_id is None):
        raise ValueError('provide one of work_id and frame_id')
    if frame_id is not None:
        return load_frame(db, frame_id)
    return read_current_frame(db, work_id)
