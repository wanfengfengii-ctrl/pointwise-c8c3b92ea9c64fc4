from canvas.material import create_snapshot_work
from canvas.erasure import withdraw_material
from handoffs.basis import right_piece_rows
from handoffs.store import record_transfer
from lesson.session import register_work
from projection.publication import publish_current_frame


def transfer_right_piece(db, handoff):
    """Move the prepared right piece into a new demo work.

    The original loses exactly its right-piece material, including cells hidden
    under a higher stroke, and no longer lists an empty right piece. The demo work starts from that same piece, keeping
    the original placement and stroke metadata, so its current frame shows the
    right piece at the arranged position. An empty right piece is still created.
    """
    material, placement, right_cells = right_piece_rows(db, handoff.work_id)
    withdraw_material(db, handoff.work_id, tuple(cell.cell_id for cell in right_cells))
    db.execute("DELETE FROM pieces WHERE work_id = ? AND piece_id = 'right'",
               (handoff.work_id,))
    original_frame = publish_current_frame(db, handoff.course_id, handoff.work_id)
    register_work(db, handoff.course_id, handoff.demo_id, 'demo')
    inserted = create_snapshot_work(
        db, handoff.demo_id, material.bounds, right_cells,
        piece_id='right', dx=placement.dx, dy=placement.dy,
    )
    demo_frame = publish_current_frame(db, handoff.course_id, handoff.demo_id)
    for source_cell, demo_cell_id in inserted:
        record_transfer(db, handoff.handoff_id, source_cell.cell_id, demo_cell_id)
    return {handoff.work_id: original_frame.frame_id, handoff.demo_id: demo_frame.frame_id}
