from dataclasses import dataclass

from canvas.grid import GridBounds


CANVAS_SCHEMA = '''
CREATE TABLE IF NOT EXISTS material_works (
    work_id TEXT PRIMARY KEY,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pieces (
    work_id TEXT NOT NULL REFERENCES material_works(work_id),
    piece_id TEXT NOT NULL,
    dx TEXT NOT NULL DEFAULT '0',
    dy TEXT NOT NULL DEFAULT '0',
    PRIMARY KEY (work_id, piece_id)
);
CREATE TABLE IF NOT EXISTS strokes (
    work_id TEXT NOT NULL REFERENCES material_works(work_id),
    stroke_id TEXT NOT NULL,
    layer TEXT NOT NULL,
    paint_order INTEGER NOT NULL,
    PRIMARY KEY (work_id, stroke_id),
    UNIQUE (work_id, paint_order)
);
CREATE TABLE IF NOT EXISTS material_cells (
    cell_id INTEGER PRIMARY KEY AUTOINCREMENT,
    work_id TEXT NOT NULL,
    piece_id TEXT NOT NULL,
    stroke_id TEXT NOT NULL,
    local_x INTEGER NOT NULL,
    local_y INTEGER NOT NULL,
    FOREIGN KEY (work_id, piece_id) REFERENCES pieces(work_id, piece_id),
    FOREIGN KEY (work_id, stroke_id) REFERENCES strokes(work_id, stroke_id)
);
CREATE INDEX IF NOT EXISTS cells_by_work ON material_cells(work_id, piece_id);
'''


@dataclass(frozen=True)
class MaterialCell:
    cell_id: int
    piece_id: str
    stroke_id: str
    local_x: int
    local_y: int
    x: int
    y: int
    layer: int
    paint_order: int

    def piece_order(self):
        return self.piece_id, self.local_y, self.local_x, self.cell_id


@dataclass(frozen=True)
class MaterialPiece:
    piece_id: str
    dx: int
    dy: int


@dataclass(frozen=True)
class WorkMaterial:
    work_id: str
    bounds: GridBounds
    pieces: tuple[MaterialPiece, ...]
    cells: tuple[MaterialCell, ...]


def create_material_work(db, work_id, bounds):
    db.execute(
        'INSERT INTO material_works(work_id, width, height) VALUES (?, ?, ?)',
        (work_id, bounds.width, bounds.height),
    )
    db.execute('INSERT INTO pieces(work_id, piece_id) VALUES (?, ?)', (work_id, 'sheet'))


def read_work_bounds(db, work_id):
    row = db.execute(
        'SELECT width, height FROM material_works WHERE work_id = ?', (work_id,)
    ).fetchone()
    if row is None:
        raise LookupError('unknown work')
    return GridBounds(row['width'], row['height'])


def read_work_material(db, work_id):
    bounds = read_work_bounds(db, work_id)
    pieces = tuple(
        MaterialPiece(row['piece_id'], int(row['dx']), int(row['dy']))
        for row in db.execute(
            'SELECT piece_id, dx, dy FROM pieces WHERE work_id = ? ORDER BY piece_id',
            (work_id,),
        )
    )
    placement = {piece.piece_id: piece for piece in pieces}
    rows = db.execute(
        '''SELECT c.cell_id, c.piece_id, c.stroke_id, c.local_x, c.local_y,
                  s.layer, s.paint_order
           FROM material_cells AS c JOIN strokes AS s USING (work_id, stroke_id)
           WHERE c.work_id = ? ORDER BY c.cell_id''',
        (work_id,),
    )
    cells = []
    for row in rows:
        piece = placement[row['piece_id']]
        cells.append(MaterialCell(
            cell_id=row['cell_id'], piece_id=piece.piece_id, stroke_id=row['stroke_id'],
            local_x=row['local_x'], local_y=row['local_y'],
            x=row['local_x'] + piece.dx, y=row['local_y'] + piece.dy,
            layer=int(row['layer']), paint_order=row['paint_order'],
        ))
    return WorkMaterial(work_id, bounds, pieces, tuple(cells))


def copy_snapshot_material(db, work_id, bounds, cells):
    create_material_work(db, work_id, bounds)
    strokes = {cell.stroke_id: (cell.layer, cell.paint_order) for cell in cells}
    db.executemany(
        'INSERT INTO strokes(work_id, stroke_id, layer, paint_order) VALUES (?, ?, ?, ?)',
        ((work_id, stroke, str(layer), order) for stroke, (layer, order) in strokes.items()),
    )
    # Flatten positions into one sheet. Insertion order preserves the source tie
    # among cells from the same stroke that now share a position.
    ordered = sorted(cells, key=MaterialCell.piece_order)
    db.executemany(
        '''INSERT INTO material_cells(work_id, piece_id, stroke_id, local_x, local_y)
           VALUES (?, 'sheet', ?, ?, ?)''',
        ((work_id, cell.stroke_id, cell.x, cell.y) for cell in ordered),
    )


def create_snapshot_work(db, work_id, bounds, cells, piece_id, dx, dy):
    """Create a work that starts as a single piece carrying the given cells.

    Positions stay local to the piece; the supplied placement reproduces the
    source frame. Returns each source cell paired with its new cell row id.
    """
    db.execute(
        'INSERT INTO material_works(work_id, width, height) VALUES (?, ?, ?)',
        (work_id, bounds.width, bounds.height),
    )
    db.execute(
        'INSERT INTO pieces(work_id, piece_id, dx, dy) VALUES (?, ?, ?, ?)',
        (work_id, piece_id, str(dx), str(dy)),
    )
    strokes = {cell.stroke_id: (cell.layer, cell.paint_order) for cell in cells}
    db.executemany(
        'INSERT INTO strokes(work_id, stroke_id, layer, paint_order) VALUES (?, ?, ?, ?)',
        ((work_id, stroke, str(layer), order) for stroke, (layer, order) in strokes.items()),
    )
    inserted = []
    for cell in sorted(cells, key=MaterialCell.piece_order):
        result = db.execute(
            '''INSERT INTO material_cells(work_id, piece_id, stroke_id, local_x, local_y)
               VALUES (?, ?, ?, ?, ?)''',
            (work_id, piece_id, cell.stroke_id, cell.local_x, cell.local_y),
        )
        inserted.append((cell, result.lastrowid))
    return tuple(inserted)
