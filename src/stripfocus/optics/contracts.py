"""Independent encoder evidence for a strobe captured by the optical head."""
from dataclasses import dataclass
import re

from ..roll.contracts import integer, key
from ..stage.contracts import approach
from ..storage import InvalidOperation


@dataclass(frozen=True)
class Exposure:
    token: str
    direction: str
    encoder: int
    turn: int
    checksum: str

    @classmethod
    def from_payload(cls, payload):
        token = key(payload.get('pulse'), 'pulse')
        direction = approach(payload.get('direction'))
        encoder = integer(payload.get('encoder'), 'encoder', 0, 2**63 - 1)
        turn = integer(payload.get('turn'), 'turn')
        sha = payload.get('sha256')
        if not isinstance(sha, str) or not re.fullmatch(r'[a-f0-9]{64}', sha):
            raise InvalidOperation('sha256 must be 64 lowercase hexadecimal digits')
        return cls(token, direction, encoder, turn, sha)

    def payload(self):
        return {'pulse': self.token, 'direction': self.direction, 'encoder': self.encoder,
                'turn': self.turn, 'sha256': self.checksum}
