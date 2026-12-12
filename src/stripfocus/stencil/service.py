"""Normalize a raster in arbitrary core partitions without cutting its evidence."""
from ..roll.contracts import Box, Cell, integer
from ..roll.service import partition
from ..storage import InvalidOperation
from ..tiles.service import read, version
from .contracts import Contrast
from .convolve import members, replay_evidence, sweep


def evaluate(connection, roll, region=None, *, block_width=32, block_height=16):
    region = region if region is not None else roll.raster
    samples = read(connection, roll, region.halo(1).clipped(roll.raster))
    return evaluate_samples(samples, roll.threshold, region, block_width, block_height)


def evaluate_samples(samples, threshold, region, block_width, block_height):
    results = {}
    for block in partition(region, block_width, block_height):
        for value in sweep(samples, block, threshold):
            results[value.cell] = value
    return results


def worker_shape(payload):
    dimensions = (('block_width', 32), ('block_height', 16))
    return tuple(integer(payload.get(name, fallback), name, 1, 4096)
                 for name, fallback in dimensions)


def raster_payload(region, rows):
    return {**region.payload(), 'pixels': rows, 'candidate_count': sum(item['candidate'] for item in rows)}


def chart(connection, roll, payload):
    region = roll.box(payload) if 'width' in payload else roll.raster
    block_width, block_height = worker_shape(payload)
    result = evaluate(connection, roll, region, block_width=block_width, block_height=block_height)
    return raster_payload(region, [result[cell].payload() for cell in region.positions()])


def trace(connection, roll, payload):
    cell = roll.cell(payload)
    region = Box(cell.x, cell.y, 1, 1)
    samples = read(connection, roll, region.halo(1).clipped(roll.raster))
    (score,) = sweep(samples, region, roll.threshold)
    return {**score.payload(), 'support': [item.payload() for item in members(samples, cell)]}


def line_profile(connection, roll, payload):
    row = integer(payload.get('y'), 'y', 0, roll.raster.bottom - 1)
    result = evaluate(connection, roll, Box(0, row, roll.raster.width, 1))
    runs = []
    for entry in result.values():
        kind = 'candidate' if entry.meets_threshold else 'valid' if entry.center and entry.center.clear else 'unusable'
        if runs and runs[-1]['kind'] == kind:
            runs[-1]['stop'] += 1
        else:
            runs.append({'start': entry.cell.x, 'stop': entry.cell.x + 1, 'kind': kind})
    return {'y': row, 'threshold': roll.threshold, 'runs': runs}


def freeze_scores(connection, roll, payload):
    """Save exact source identities beside the checked candidate values."""
    region = roll.raster
    samples = read(connection, roll)
    results = evaluate_samples(samples, roll.threshold, region, *worker_shape(payload))
    rows = []
    for cell in region.positions():
        support = [item.payload() for item in members(samples, cell)]
        rows.append({**results[cell].payload(), 'support': support})
    return raster_payload(region, rows)


def verify_score(connection, roll, command, score):
    cell = roll.cell(command)
    evidence = []
    for item in score['support']:
        sample = version(connection, roll, Cell(item['x'], item['y']), item['revision'])
        if sample is None or sample.payload() != {key: value for key, value in item.items() if key != 'coefficient'}:
            raise InvalidOperation('frozen support lacks its original source revision', 409)
        evidence.append((sample, item['coefficient']))
    archived_center = score['center']
    center = None
    if archived_center is not None:
        center = version(connection, roll, cell, archived_center['revision'])
        if center is None or center.payload() != archived_center:
            raise InvalidOperation('frozen center lacks its original source revision', 409)
    visible_center = next((sample for sample, _ in evidence if sample.cell == cell), None)
    if visible_center != (center if center is not None and center.clear else None):
        raise InvalidOperation('frozen center does not agree with the contributing stencil', 409)
    accumulated = replay_evidence(cell, evidence)
    reconstructed = Contrast(cell, center, accumulated, roll.threshold).payload()
    return {**cell.payload(), **accumulated.payload(), 'source_count': len(evidence),
            'balanced': all(reconstructed[name] == score[name] for name in reconstructed)}


def seam_report(connection, roll, payload):
    """Show candidates whose valid support crosses a column in the worker grid."""
    split = integer(payload.get('split'), 'split', 1, roll.raster.width - 1)
    source = read(connection, roll)
    area = Box(split - 1, 0, 2, roll.raster.height)
    near = evaluate(connection, roll, area)
    result = []
    for cell, score in near.items():
        origins = tuple(members(source, cell))
        west = sum(item.weight for item in origins if item.sample.cell.x < split)
        east = sum(item.weight for item in origins if item.sample.cell.x >= split)
        if west and east:
            result.append({**score.payload(), 'west_weight': west, 'east_weight': east})
    return {'split': split, 'crossing_pixels': result}


def compare_cuts(connection, roll, payload):
    """Compare a worker grid against a single-region normalization."""
    width = integer(payload.get('block_width', 8), 'block_width', 1, 4096)
    height = integer(payload.get('block_height', 8), 'block_height', 1, 4096)
    region = roll.box(payload) if 'width' in payload else roll.raster
    first = evaluate(connection, roll, region, block_width=width, block_height=height)
    whole = evaluate(connection, roll, region, block_width=region.width, block_height=region.height)
    diverged = [cell.payload() for cell, score in first.items() if score != whole[cell]]
    return {**region.payload(), 'centers': len(whole), 'different_centers': diverged,
            'candidate_count': sum(score.meets_threshold for score in whole.values())}
