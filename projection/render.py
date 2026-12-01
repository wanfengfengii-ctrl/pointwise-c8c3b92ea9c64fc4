from dataclasses import asdict, dataclass

from canvas.grid import GridBounds
from canvas.material import MaterialCell, MaterialPiece, WorkMaterial
from projection.layers import choose_visible_cell


@dataclass(frozen=True)
class VisibleCell:
    x: int
    y: int
    stroke_id: str
    layer: int
    piece_id: str
    cell_id: int

    def public_cell(self):
        return {
            'x': self.x, 'y': self.y, 'stroke_id': self.stroke_id,
            'layer': self.layer, 'piece_id': self.piece_id,
        }


@dataclass(frozen=True)
class RenderedFrame:
    work_id: str
    bounds: GridBounds
    pieces: tuple[MaterialPiece, ...]
    materials: tuple[MaterialCell, ...]
    visible: tuple[VisibleCell, ...]

    def picture(self):
        return {
            'work_id': self.work_id,
            'width': self.bounds.width,
            'height': self.bounds.height,
            'pieces': [asdict(piece) for piece in self.pieces],
            'cells': [cell.public_cell() for cell in self.visible],
        }

    @classmethod
    def from_snapshot(cls, data):
        return cls(
            work_id=data['work_id'], bounds=GridBounds(**data['bounds']),
            pieces=tuple(MaterialPiece(**piece) for piece in data['pieces']),
            materials=tuple(MaterialCell(**cell) for cell in data['materials']),
            visible=tuple(VisibleCell(**cell) for cell in data['visible']),
        )


def render_work(material: WorkMaterial):
    by_position = {}
    for cell in material.cells:
        position = (cell.y, cell.x)
        by_position[position] = choose_visible_cell(by_position.get(position), cell)
    visible = tuple(
        VisibleCell(cell.x, cell.y, cell.stroke_id, cell.layer, cell.piece_id, cell.cell_id)
        for _, cell in sorted(by_position.items())
    )
    return RenderedFrame(material.work_id, material.bounds, material.pieces, material.cells, visible)
