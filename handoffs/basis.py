"""Fixing and checking the right piece presented at prepare time."""

from canvas.material import read_work_material


def right_piece_rows(db, work_id):
    material = read_work_material(db, work_id)
    placement = {piece.piece_id: piece for piece in material.pieces}
    if 'right' not in placement:
        raise ValueError('the work has not been arranged with a right piece')
    return material, placement['right'], tuple(
        cell for cell in material.cells if cell.piece_id == 'right'
    )


def right_basis(db, work_id):
    material, right, cells = right_piece_rows(db, work_id)
    rows = [
        {
            'stroke_id': cell.stroke_id, 'local_x': cell.local_x, 'local_y': cell.local_y,
            'layer': cell.layer, 'paint_order': cell.paint_order,
        }
        for cell in cells
    ]
    rows.sort(key=lambda row: (
        row['local_y'], row['local_x'], row['stroke_id'], row['layer'], row['paint_order'],
    ))
    return {'dx': right.dx, 'dy': right.dy, 'cells': rows}


def matches_basis(db, work_id, basis):
    try:
        current = right_basis(db, work_id)
    except (ValueError, LookupError):
        return False
    return current == basis
