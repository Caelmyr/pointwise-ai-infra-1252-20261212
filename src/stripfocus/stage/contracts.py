"""A review head traverses one raster row with finite stroke remaining."""
from dataclasses import dataclass

from ..roll.contracts import integer, key
from ..storage import InvalidOperation


def approach(raw):
    if raw not in ('east', 'west'):
        raise InvalidOperation('direction must be east or west')
    return raw


@dataclass(frozen=True)
class Setup:
    job: str
    x: int
    y: int
    capacity: int

    @classmethod
    def from_payload(cls, roll, payload):
        start = roll.cell(payload)
        maximum = 2 * max(1, roll.raster.width - 1)
        return cls(key(payload.get('job'), 'job'), start.x, start.y,
                   integer(payload.get('stroke'), 'stroke', 1, maximum))


@dataclass(frozen=True)
class Carriage:
    name: str
    roll: str
    y: int
    origin: int
    head: int
    stroke: int
    remaining: int
    direction: str
    turn: int
    generation: int

    def payload(self):
        return {'job': self.name, 'roll': self.roll, 'y': self.y, 'origin': self.origin, 'head': self.head,
                'stroke': self.stroke, 'remaining': self.remaining, 'direction': self.direction,
                'turn': self.turn, 'generation': self.generation}
