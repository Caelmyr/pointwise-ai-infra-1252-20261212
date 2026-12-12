"""Accept overlapping worker shards and materialize the canonical source raster."""
from ..roll.contracts import Cell, objects
from ..storage import InvalidOperation
from .contracts import Tile
from .journal import install, read_box, revisions, save


def ingest(connection, roll, payload):
    incoming = objects(payload.get('tiles'), 'tiles')
    if not incoming or len(incoming) > 32768:
        raise InvalidOperation('request needs from 1 to 32768 tiles')
    written = total = masked = 0
    for raw in incoming:
        tile = Tile.parse(roll, raw)
        for sample in tile.samples:
            written += save(connection, roll.name, sample)
            masked += not sample.clear
        total += len(tile.samples)
    return {'stored': written, 'seen': total, 'replayed': total - written, 'masked': masked}


def read(connection, roll, region=None):
    region = roll.raster if region is None else region
    return {sample.cell: sample for sample in read_box(connection, roll.name, region)}


def history(connection, roll, payload):
    cell = roll.cell(payload)
    records = revisions(connection, roll.name, cell)
    return {**cell.payload(), 'versions': [sample.payload() for sample in records],
            'current': records[-1].payload() if records else None}


def source_coverage(connection, roll, region):
    data = read(connection, roll, region)
    rows = []
    for y in range(region.y, region.bottom):
        spans = []
        for x in range(region.x, region.right):
            entry = data.get(Cell(x, y))
            status = 'missing' if entry is None else 'clear' if entry.clear else 'masked'
            if spans and spans[-1]['status'] == status:
                spans[-1]['stop'] += 1
            else:
                spans.append({'start': x, 'stop': x + 1, 'status': status})
        rows.append({'y': y, 'spans': spans})
    return {**region.payload(), 'lines': rows}


def intake_report(connection, roll, payload):
    from .journal import log_range

    region = roll.box(payload) if 'width' in payload else roll.raster
    count = current_clear = current_masked = 0
    schedule = {}
    for sample, active in log_range(connection, roll.name, region):
        count += 1
        record = schedule.setdefault(sample.revision, {'stored': 0, 'live': 0})
        record['stored'] += 1
        if active:
            record['live'] += 1
            current_clear += sample.clear
            current_masked += not sample.clear
    return {**region.payload(), 'stored': count, 'clear': current_clear, 'masked': current_masked,
            'unobserved': region.width * region.height - current_clear - current_masked,
            'revisions': [{'revision': level, **record} for level, record in sorted(schedule.items())]}


def version(connection, roll, cell, revision):
    from .journal import source_version

    return source_version(connection, roll.name, cell, revision)


def row_strip(connection, roll, payload):
    """Export calibrated raw codes with missing and masked explicitly distinct."""
    from ..roll.contracts import Box, integer

    line = integer(payload.get('y'), 'y', 0, roll.raster.bottom - 1)
    start = integer(payload.get('start', 0), 'start', 0, roll.raster.width - 1)
    stop = integer(payload.get('stop', roll.raster.width), 'stop', start + 1, roll.raster.width)
    area = Box(start, line, stop - start, 1)
    records = read(connection, roll, area)
    scanned = []
    for cell in area.positions():
        sample = records.get(cell)
        scanned.append({'x': cell.x, 'source': sample.payload() if sample is not None else None,
                        'use': sample is not None and sample.clear})
    return {'y': line, 'start': start, 'stop': stop, 'samples': scanned}
