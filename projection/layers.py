from canvas.material import MaterialCell


def visible_cell_order(cell: MaterialCell):
    return cell.layer, cell.paint_order, cell.piece_order()


def choose_visible_cell(previous: MaterialCell | None, candidate: MaterialCell):
    if previous is None or visible_cell_order(previous) < visible_cell_order(candidate):
        return candidate
    return previous
