"""A nomination is a pinned map score, separate from an actual photograph."""
from dataclasses import dataclass

from ..roll.contracts import key


@dataclass(frozen=True)
class Request:
    ticket: str
    cell: object

    @classmethod
    def from_payload(cls, roll, payload):
        return cls(key(payload.get('ticket'), 'ticket'), roll.cell(payload))


@dataclass(frozen=True)
class Nomination:
    job: str
    name: str
    score: dict
    generation: int
    turn: int
    direction: str
    receipt: dict | None

    def payload(self):
        return {'job': self.job, 'ticket': self.name, 'generation': self.generation,
                'turn': self.turn, 'direction': self.direction, 'target': self.score, 'receipt': self.receipt}
