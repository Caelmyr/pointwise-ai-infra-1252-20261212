"""Carry integer evidence until the final contrast comparison."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Weighted:
    intensity: int = 0
    weight: int = 0
    members: int = 0

    def accumulate(self, other, multiplier):
        return Weighted(self.intensity + multiplier * other.intensity,
                        self.weight + multiplier * other.weight, self.members + other.members)

    def payload(self):
        return {'weighted_sum': self.intensity, 'weight': self.weight, 'support_count': self.members}


@dataclass(frozen=True)
class Witness:
    sample: object
    weight: int

    def payload(self):
        return {**self.sample.payload(), 'coefficient': self.weight}


@dataclass(frozen=True)
class Contrast:
    cell: object
    center: object | None
    totals: Weighted
    threshold: int

    def residual_numerator(self):
        if self.center is None or not self.center.clear:
            return None
        return self.center.value * self.totals.weight - self.totals.intensity

    @property
    def meets_threshold(self):
        numerator = self.residual_numerator()
        return numerator is not None and numerator >= self.threshold * self.totals.weight

    def payload(self):
        numerator = self.residual_numerator()
        return {**self.cell.payload(), **self.totals.payload(), 'candidate': self.meets_threshold,
                'center': self.center.payload() if self.center is not None else None,
                'contrast': str(Fraction(numerator, self.totals.weight)) if numerator is not None else None}
