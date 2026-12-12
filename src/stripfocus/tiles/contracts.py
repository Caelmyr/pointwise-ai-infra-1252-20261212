"""Workers can publish negative evidence explicitly as a masked cell."""
from dataclasses import dataclass

from ..roll.contracts import Cell, integer
from ..storage import InvalidOperation


@dataclass(frozen=True)
class Sample:
    cell: Cell
    revision: int
    value: int
    clear: bool

    def payload(self):
        return {**self.cell.payload(), 'revision': self.revision, 'value': self.value,
                'clear': self.clear}


@dataclass(frozen=True)
class Tile:
    core: object
    samples: tuple[Sample, ...]

    @classmethod
    def parse(cls, roll, payload):
        region = roll.box(payload)
        values = payload.get('values')
        valid = payload.get('valid')
        count = region.width * region.height
        if not isinstance(values, list) or len(values) != count:
            raise InvalidOperation('values length must match the tile area')
        if valid is None:
            valid = [True] * count
        if (not isinstance(valid, list) or len(valid) != count or
                any(type(entry) is not bool for entry in valid)):
            raise InvalidOperation('valid must contain one boolean per source cell')
        revision = integer(payload.get('revision'), 'revision')
        members = []
        for cell, value, clear in zip(region.positions(), values, valid):
            level = integer(value, 'intensity', 0, 2**53 - 1)
            members.append(Sample(cell, revision, level, clear))
        return cls(region, tuple(members))
