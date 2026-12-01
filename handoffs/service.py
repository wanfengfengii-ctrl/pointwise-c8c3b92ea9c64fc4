from dataclasses import replace

from canvas.material import read_work_material
from handoffs.basis import matches_basis, right_basis
from handoffs.store import (
    Handoff, confirmed_for_work, find_handoff, handoff_payload, live_prepared_for_work,
    require_handoff, save_handoff, write_handoff,
)
from handoffs.transfer import transfer_right_piece
from lesson.session import find_work_course
from lesson.sequence import next_sequence
from lesson.storage import ConflictError
from projection.history import load_frame


def _require_original_work(db, work_id):
    row = db.execute('SELECT kind FROM works WHERE work_id = ?', (work_id,)).fetchone()
    if row is None:
        raise LookupError('unknown work')
    if row['kind'] != 'original':
        raise ConflictError('handoff requires a course original')
    return row


def _current_frame_id(db, work_id):
    row = db.execute('SELECT frame_id FROM current_frames WHERE work_id = ?', (work_id,)).fetchone()
    if row is None:
        raise LookupError('unknown work')
    return row['frame_id']


def _require_demo_available(db, demo_id):
    if demo_id.startswith('original:'):
        raise ConflictError('work number is reserved for course originals')
    if db.execute('SELECT 1 FROM works WHERE work_id = ?', (demo_id,)).fetchone():
        raise ConflictError('demo work number already exists')


def prepare_handoff(db, handoff_id, work_id, frame_id, demo_id):
    _require_original_work(db, work_id)
    existing = find_handoff(db, handoff_id)
    if existing is not None:
        if (existing.work_id, existing.frame_id, existing.demo_id) != (work_id, frame_id, demo_id):
            raise ConflictError('handoff number is already bound to other parameters')
        return existing.prepare_payload
    frame = load_frame(db, frame_id)
    if frame.work_id != work_id:
        raise ConflictError('the frame does not belong to this original')
    if confirmed_for_work(db, work_id) is not None:
        raise ConflictError('this original has already been handed over')
    if live_prepared_for_work(db, work_id) is not None:
        raise ConflictError('this original already has a prepared handoff')
    if frame_id != _current_frame_id(db, work_id):
        raise ConflictError('prepare requires the current frame of the original')
    _require_demo_available(db, demo_id)
    course_id = find_work_course(db, work_id, original_only=True)
    if 'right' not in {
        piece.piece_id for piece in read_work_material(db, work_id).pieces
    }:
        raise ConflictError('the original has no right piece to hand over')
    basis = right_basis(db, work_id)
    payload = handoff_payload(handoff_id, work_id, frame_id, demo_id, 'prepared')
    handoff = Handoff(handoff_id, course_id, work_id, demo_id, frame_id, 'prepared',
                      basis, None, payload, None, None)
    write_handoff(db, handoff)
    return payload


def status_handoff(db, handoff_id):
    handoff = require_handoff(db, handoff_id)
    if handoff.status == 'prepared' and not matches_basis(db, handoff.work_id, handoff.basis):
        return {**handoff.prepare_payload, 'status': 'stale'}
    return handoff.current_payload()


def cancel_handoff(db, handoff_id):
    handoff = require_handoff(db, handoff_id)
    if handoff.confirm_payload is not None:
        raise ConflictError('a confirmed handoff cannot be cancelled')
    if handoff.cancel_payload is not None:
        return handoff.cancel_payload
    payload = handoff_payload(handoff.handoff_id, handoff.work_id, handoff.frame_id,
                              handoff.demo_id, 'cancelled')
    save_handoff(db, replace(handoff, status='cancelled', cancel_payload=payload))
    return payload


def confirm_handoff(db, handoff_id):
    handoff = require_handoff(db, handoff_id)
    if handoff.confirm_payload is not None:
        return handoff.confirm_payload
    if handoff.cancel_payload is not None:
        raise ConflictError('a cancelled handoff cannot be confirmed')
    if not matches_basis(db, handoff.work_id, handoff.basis):
        raise ConflictError('the right piece changed since prepare')
    _require_demo_available(db, handoff.demo_id)
    result_frames = transfer_right_piece(db, handoff)
    confirm_seq = next_sequence(db, 'handoff', handoff.handoff_id)
    payload = {**handoff_payload(handoff.handoff_id, handoff.work_id, handoff.frame_id,
                                 handoff.demo_id, 'confirmed'), 'result_frames': result_frames}
    save_handoff(db, replace(handoff, status='confirmed', confirm_seq=confirm_seq,
                                      confirm_payload=payload))
    return payload
