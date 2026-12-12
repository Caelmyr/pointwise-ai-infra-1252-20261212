"""Separable stencil with exactly one normalization across both axes."""
from ..roll.contracts import Cell
from .contracts import Contrast, Weighted, Witness

KERNEL = ((-1, 1), (0, 2), (1, 1))


def horizontal(samples, x, y):
    row = Weighted()
    for offset, coefficient in KERNEL:
        eye = samples.get(Cell(x + offset, y))
        if eye is not None and eye.clear:
            row = row.accumulate(Weighted(eye.value, 1, 1), coefficient)
    return row


def sweep(samples, box, threshold):
    # The extra rows are candidates' source halos and do not emit scores.
    row_totals = {(x, y): horizontal(samples, x, y)
                  for y in range(box.y - 1, box.bottom + 1) for x in range(box.x, box.right)}
    for location in box.positions():
        totals = Weighted()
        for offset, coefficient in KERNEL:
            totals = totals.accumulate(row_totals[location.x, location.y + offset], coefficient)
        yield Contrast(location, samples.get(location), totals, threshold)


def members(samples, cell):
    for dy, cy in KERNEL:
        for dx, cx in KERNEL:
            sample = samples.get(Cell(cell.x + dx, cell.y + dy))
            if sample is not None and sample.clear:
                yield Witness(sample, cx * cy)


def replay_evidence(center, sources):
    """Check persisted source coordinates independently of the live raster head."""
    from ..storage import InvalidOperation

    coefficients = {Cell(center.x + dx, center.y + dy): cx * cy for dy, cy in KERNEL for dx, cx in KERNEL}
    totals = Weighted()
    seen = set()
    for current, coefficient in sources:
        if not current.clear or current.cell in seen or coefficients.get(current.cell) != coefficient:
            raise InvalidOperation('frozen support is inconsistent with the raster stencil', 409)
        seen.add(current.cell)
        totals = totals.accumulate(Weighted(current.value, 1, 1), coefficient)
    return totals
