from dataclasses import dataclass


def require_integer(value, field):
    if type(value) is not int:
        raise ValueError(f'{field} must be an integer')
    return value


@dataclass(frozen=True)
class GridBounds:
    width: int
    height: int

    def __post_init__(self):
        require_integer(self.width, 'width')
        require_integer(self.height, 'height')
        if self.width <= 0 or self.height <= 0:
            raise ValueError('grid dimensions must be positive')

    def contains(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


@dataclass(frozen=True)
class CellRect:
    left: int
    top: int
    right: int
    bottom: int

    def contains(self, x, y):
        return self.left <= x < self.right and self.top <= y < self.bottom

    def coordinates(self):
        return [self.left, self.top, self.right, self.bottom]


def normalize_cells(raw_cells, bounds):
    if not isinstance(raw_cells, (list, tuple)) or not raw_cells:
        raise ValueError('a stroke must contain at least one cell')
    cells = set()
    for pair in raw_cells:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError('each cell must be an [x, y] pair')
        x = require_integer(pair[0], 'x')
        y = require_integer(pair[1], 'y')
        if not bounds.contains(x, y):
            raise ValueError(f'cell ({x}, {y}) is outside the workspace')
        cells.add((x, y))
    return tuple(sorted(cells, key=lambda cell: (cell[1], cell[0])))


def parse_cell_rect(raw):
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        raise ValueError('rect must contain four integer endpoints')
    rect = CellRect(*(require_integer(value, 'rectangle endpoint') for value in raw))
    if rect.left >= rect.right or rect.top >= rect.bottom:
        raise ValueError('rectangle width and height must be positive')
    return rect
