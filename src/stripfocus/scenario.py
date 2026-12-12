"""Field replay and deterministic ragged-tile probes."""
import hashlib
import math
import random
from time import perf_counter
import tracemalloc

from .console import dispatch, initialize
from .storage import database


def plan(name='silver', width=7, height=1):
    return {'roll': name, 'width': width, 'height': height, 'threshold': 3, 'pitch': 20, 'backlash': 6}


def tile(x, y, width, height, values, *, revision=1, valid=None):
    answer = {'x': x, 'y': y, 'width': width, 'height': height, 'revision': revision, 'values': values}
    if valid is not None:
        answer['valid'] = valid
    return answer


def sources():
    return [tile(2, 0, 2, 1, [999,12], valid=[False, True]),
            tile(0, 0, 2, 1, [6,10]), tile(4, 0, 3, 1, [0,9,0])]


def correction():
    return [tile(2, 0, 1, 1, [0], revision=2)]


def pulse(token, encoder, direction='east', turn=0):
    return {'pulse': token, 'encoder': encoder, 'direction': direction, 'turn': turn,
            'sha256': hashlib.sha256(token.encode()).hexdigest()}


def demo(path, corrected=False):
    with database(path) as connection:
        initialize(connection)

        def call(command, **data):
            return dispatch(connection, command, {'roll': 'silver', 'job': 'review', **data})

        call('register', **plan())
        data = sources()
        call('ingest', tiles=data[:1])
        call('ingest', tiles=data[1:] + data[:1])
        initial = call('freeze', block_width=2, block_height=1)
        call('open-stage', x=0, y=0, stroke=7)
        call('nominate', ticket='prior', x=3, y=0)
        call('pulse', **pulse('photo-3', 60))
        receipt = call('ack', ticket='prior', pulse='photo-3')
        result = {'initial': initial, 'receipt': receipt, 'stage': call('stage'), 'queue': call('queue')}
        if corrected:
            call('ingest', tiles=correction())
            result['deltas'] = call('changes')
            result['corrected'] = call('preview', block_width=1, block_height=1)
            result['travel'] = call('reach', points=[1, 5])
        return result


def pattern(width, height):
    return [((x * 13 + y * 7) % 29) + 10**12 for y in range(height) for x in range(width)], [
        (x + 2 * y) % 7 != 0 for y in range(height) for x in range(width)]


def split(width, height, values, mask, columns, rows):
    chunks = []
    for top in range(0, height, rows):
        for left in range(0, width, columns):
            edge = min(left + columns, width)
            bottom = min(top + rows, height)
            indices = [y * width + x for y in range(top, bottom) for x in range(left, edge)]
            chunks.append(tile(left, top, edge - left, bottom - top, [values[i] for i in indices],
                               valid=[mask[i] for i in indices]))
    return chunks


def folded(width, height, chunks, block_width, block_height):
    with database(':memory:') as connection:
        initialize(connection)
        dispatch(connection, 'register', plan('bench', width, height))
        dispatch(connection, 'ingest', {'roll': 'bench', 'tiles': chunks})
        return dispatch(connection, 'preview', {'roll': 'bench', 'block_width': block_width,
                                                'block_height': block_height})


def fuzz(seed, rounds):
    width, height = 9, 7
    data, mask = pattern(width, height)
    initial = folded(width, height, split(width, height, data, mask, width, height), width, height)
    picker = random.Random(seed)
    for repeat in range(rounds):
        dx, dy = picker.randint(1, width), picker.randint(1, height)
        chunks = split(width, height, data, mask, dx, dy)
        chunks.append(chunks[-1])
        picker.shuffle(chunks)
        if initial != folded(width, height, chunks, dy, dx):
            raise ValueError(f'tile or compute cuts changed exact evidence on attempt {repeat}')
    return {'seed': seed, 'rounds': rounds, 'cells': width * height, 'exact': True}


def bench(width, height, rounds):
    with database(':memory:') as connection:
        initialize(connection)
        dispatch(connection, 'register', plan('bench', width, height))
        rows, valid = pattern(width, height)
        dispatch(connection, 'ingest', {'roll': 'bench', 'tiles': split(width, height, rows, valid, 11, 7)})
        samples = []
        tracemalloc.start()
        try:
            for _ in range(rounds):
                start = perf_counter()
                output = dispatch(connection, 'preview', {'roll': 'bench', 'block_width': 13, 'block_height': 9})
                samples.append(perf_counter() - start)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
    return {'cells': width * height, 'candidate_count': output['candidate_count'], 'rounds': rounds,
            'cells_per_second': round(width * height * rounds / sum(samples)),
            'p95_ms': round(sorted(samples)[math.ceil(rounds * .95) - 1] * 1000, 3), 'peak_bytes': peak}
