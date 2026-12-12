"""An inspected map freezes versioned optical evidence for one roll."""
from dataclasses import dataclass
import hashlib
import json


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def signature(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True)
class ExposureMap:
    roll: str
    generation: int
    chart: dict
    sha256: str

    def candidate(self, cell):
        width = self.chart['width']
        score = self.chart['pixels'][cell.y * width + cell.x]
        return score if score['candidate'] else None

    def payload(self):
        return {'roll': self.roll, 'generation': self.generation, 'sha256': self.sha256, **self.chart}

    def summary(self):
        return {'roll': self.roll, 'generation': self.generation, 'sha256': self.sha256,
                'candidate_count': self.chart['candidate_count']}


def support_summary(pixels):
    sources = {}
    columns = set()
    for pixel in pixels:
        columns.add(pixel['x'])
        for member in pixel['support']:
            area = (member['x'], member['y'], member['revision'])
            multiplicity, weight = sources.get(area, (0, 0))
            sources[area] = multiplicity + 1, weight + member['coefficient']
    return {'candidate_columns': len(columns), 'distinct_samples': len(sources),
            'samples': [{'x': x, 'y': y, 'revision': rev, 'centers': used, 'coefficient_total': amount}
                        for (x, y, rev), (used, amount) in sorted(sources.items())]}
