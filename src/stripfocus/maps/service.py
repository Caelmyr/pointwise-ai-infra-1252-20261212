"""Prepare a stable inspection map or compare current inputs to its frozen scores."""
from ..roll.contracts import integer
from ..stencil.service import freeze_scores, verify_score
from .index import get, install, publish


def freeze(connection, roll, payload):
    options = {name: payload[name] for name in ('block_width', 'block_height') if name in payload}
    result = freeze_scores(connection, roll, options)
    return publish(connection, roll.name, result).summary()


def retrieve(connection, roll, payload):
    generation = integer(payload['generation'], 'generation', 1) if 'generation' in payload else None
    return get(connection, roll.name, generation).payload()


def inventory(connection, roll, _payload):
    items = connection.execute('''SELECT m.generation, m.sha256, m.generation = h.generation AS active
        FROM contrast_maps AS m JOIN map_heads AS h USING (roll)
        WHERE m.roll = ? ORDER BY m.generation''', (roll.name,))
    return [{'generation': row['generation'], 'sha256': row['sha256'], 'current': bool(row['active'])} for row in items]


def changes(connection, roll, payload):
    generation = integer(payload['generation'], 'generation', 1) if 'generation' in payload else None
    old = get(connection, roll.name, generation)
    latest = freeze_scores(connection, roll, {})
    events = []
    for before, after in zip(old.chart['pixels'], latest['pixels'], strict=True):
        if before != after:
            state = 'entered' if after['candidate'] and not before['candidate'] else (
                'left' if before['candidate'] and not after['candidate'] else 'updated')
            events.append({'x': after['x'], 'y': after['y'], 'state': state,
                           'previous': before['contrast'], 'current': after['contrast'],
                           'previous_weight': before['weight'], 'current_weight': after['weight']})
    return {'compared_to': old.generation, 'changes': events, 'candidates': latest['candidate_count']}


def examine(connection, roll, payload):
    from .index import assert_signature

    cell = roll.cell(payload)
    number = integer(payload['generation'], 'generation', 1) if 'generation' in payload else None
    saved = get(connection, roll.name, number)
    assert_signature(saved)
    offset = cell.y * roll.raster.width + cell.x
    pixel = saved.chart['pixels'][offset]
    return {'generation': saved.generation, 'sha256': saved.sha256, 'pixel': pixel,
            'reconciliation': verify_score(connection, roll, payload, pixel)}


def delta(connection, roll, payload):
    from .index import compare_generations

    left = integer(payload.get('before'), 'before', 1)
    right = integer(payload.get('after'), 'after', 1)
    old, new = compare_generations(connection, roll.name, left, right)
    region = roll.box(payload) if 'width' in payload else roll.raster
    shifted = []
    for cell in region.positions():
        offset = cell.y * roll.raster.width + cell.x
        before, after = old.chart['pixels'][offset], new.chart['pixels'][offset]
        if before == after:
            continue
        old_support = {(item['x'], item['y'], item['revision']) for item in before['support']}
        new_support = {(item['x'], item['y'], item['revision']) for item in after['support']}
        shifted.append({**cell.payload(), 'before_candidate': before['candidate'], 'after_candidate': after['candidate'],
                        'removed_support': sorted(old_support - new_support),
                        'added_support': sorted(new_support - old_support),
                        'old_contrast': before['contrast'], 'new_contrast': after['contrast']})
    return {'before': left, 'after': right, 'changed': shifted}


def footprint(connection, roll, payload):
    """Tell the lab which original samples contributed to shortlisted centers."""
    from .contracts import support_summary

    generation = integer(payload['generation'], 'generation', 1) if 'generation' in payload else None
    evidence = get(connection, roll.name, generation)
    region = roll.box(payload) if 'width' in payload else roll.raster
    candidates = []
    for center in region.positions():
        entry = evidence.candidate(center)
        if entry is not None:
            candidates.append(entry)
    return {'generation': evidence.generation, **region.payload(), 'candidates': len(candidates),
            **support_summary(candidates)}


def frontier_diff(connection, roll, number, y, frontier):
    """Diagnose candidate changes to either side of an actual stage frontier."""
    report = changes(connection, roll, {'generation': number})
    behind, at, ahead = [], [], []
    for event in report['changes']:
        if event['y'] != y or event['state'] == 'updated':
            continue
        x = event['x']
        collection = behind if x < frontier else ahead if x > frontier else at
        collection.append(event)
    return {'generation': number, 'y': y, 'frontier': frontier,
            'behind': behind, 'at': at, 'ahead': ahead}
