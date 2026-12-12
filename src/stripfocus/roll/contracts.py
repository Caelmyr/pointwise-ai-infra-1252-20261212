"""Source cells use absolute raster columns and rows."""
from dataclasses import dataclass
import re

from ..storage import InvalidOperation


def integer(value, field, minimum=0, maximum=2**31 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise InvalidOperation(f'{field} must be an integer in [{minimum},{maximum}]')
    return value


def key(value, field):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', value):
        raise InvalidOperation(f'invalid {field} identifier')
    return value


def objects(value, field):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise InvalidOperation(f'{field} must be a list of objects')
    return value


@dataclass(frozen=True, order=True)
class Cell:
    x: int
    y: int

    def payload(self):
        return {'x': self.x, 'y': self.y}


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self):
        return self.x + self.width

    @property
    def bottom(self):
        return self.y + self.height

    def __contains__(self, cell):
        return self.x <= cell.x < self.right and self.y <= cell.y < self.bottom

    def positions(self):
        for y in range(self.y, self.bottom):
            for x in range(self.x, self.right):
                yield Cell(x, y)

    def payload(self):
        return {'x': self.x, 'y': self.y, 'width': self.width, 'height': self.height}

    def clipped(self, bounds):
        left, top = max(self.x, bounds.x), max(self.y, bounds.y)
        right, bottom = min(self.right, bounds.right), min(self.bottom, bounds.bottom)
        if left < right and top < bottom:
            return Box(left, top, right - left, bottom - top)
        return None

    def halo(self, distance):
        return Box(self.x - distance, self.y - distance,
                   self.width + 2 * distance, self.height + 2 * distance)


@dataclass(frozen=True)
class Roll:
    name: str
    raster: Box
    threshold: int
    pitch: int
    backlash: int

    @classmethod
    def parse(cls, payload):
        name = key(payload.get('roll'), 'roll')
        width = integer(payload.get('width'), 'width', 1, 4096)
        height = integer(payload.get('height'), 'height', 1, 4096)
        if width * height > 32768:
            raise InvalidOperation('a roll inspection window may contain at most 32768 cells')
        threshold = integer(payload.get('threshold'), 'threshold', 1, 65535)
        pitch = integer(payload.get('pitch'), 'pitch', 1, 1000000)
        backlash = integer(payload.get('backlash'), 'backlash', 0, pitch - 1)
        return cls(name, Box(0, 0, width, height), threshold, pitch, backlash)

    def box(self, payload):
        x = integer(payload.get('x'), 'x', 0, self.raster.right - 1)
        y = integer(payload.get('y'), 'y', 0, self.raster.bottom - 1)
        width = integer(payload.get('width'), 'width', 1, self.raster.right - x)
        height = integer(payload.get('height'), 'height', 1, self.raster.bottom - y)
        return Box(x, y, width, height)

    def cell(self, payload):
        x = integer(payload.get('x'), 'x', 0, self.raster.right - 1)
        y = integer(payload.get('y'), 'y', 0, self.raster.bottom - 1)
        return Cell(x, y)

    def payload(self):
        return {'roll': self.name, 'width': self.raster.width, 'height': self.raster.height,
                'threshold': self.threshold, 'pitch': self.pitch, 'backlash': self.backlash}
