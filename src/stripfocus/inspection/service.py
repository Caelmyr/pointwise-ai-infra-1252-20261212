"""Allocate candidate exposures and consume them after a real pulse is saved."""
from ..maps.service import get as select_map
from ..optics.service import fetch as read_pulse
from ..roll.contracts import key
from ..stage.service import apply_move, movement
from ..storage import InvalidOperation
from .contracts import Request
from .log import add, applied, complete, completed_columns, get, install


def nominate(connection, roll, carriage, payload):
    request = Request.from_payload(roll, payload)
    old = get(connection, carriage.name, request.ticket)
    if old is not None:
        if (old.score['x'], old.score['y']) != (request.cell.x, request.cell.y):
            raise InvalidOperation('ticket is already bound to a different coordinate', 409)
        return old.payload()
    if request.cell.y != carriage.y:
        raise InvalidOperation('instrument carriage is on a different row', 409)
    if request.cell.x in completed_columns(connection, carriage.name):
        raise InvalidOperation('column was already photographed in this job', 409)
    selected = select_map(connection, roll.name, carriage.generation).candidate(request.cell)
    if selected is None:
        raise InvalidOperation('no candidate at the requested pinned-map cell', 409)
    movement(carriage, request.cell.x)
    return add(connection, carriage, request.ticket, selected).payload()


def read(connection, carriage, payload):
    name = key(payload.get('ticket'), 'ticket')
    item = get(connection, carriage.name, name)
    if item is None:
        raise InvalidOperation('ticket was not issued for this job', 404)
    return item


def acknowledge(connection, roll, carriage, payload):
    item = read(connection, carriage, payload)
    token = key(payload.get('pulse'), 'pulse')
    if item.receipt is not None:
        if item.receipt['pulse']['pulse'] != token:
            raise InvalidOperation('completed intake cannot be replaced', 409)
        return item.receipt
    if item.turn != carriage.turn or item.generation != carriage.generation:
        raise InvalidOperation('nomination is from an earlier approach or map', 409)
    pulse = read_pulse(connection, carriage.name, token)
    updated = apply_move(connection, carriage, item.score['x'])
    receipt = {'job': carriage.name, 'ticket': item.name, 'target': item.score, 'pulse': pulse.payload(),
               'generation': item.generation, 'remaining': updated.remaining, 'head': updated.head}
    return complete(connection, item, pulse, receipt)


def traffic(connection, roll, carriage):
    exposure_map = select_map(connection, roll.name, carriage.generation)
    completed = completed_columns(connection, carriage.name)
    start = carriage.y * roll.raster.width
    end = start + roll.raster.width
    result = []
    for score in exposure_map.chart['pixels'][start:end]:
        if not score['candidate'] or score['x'] in completed:
            continue
        try:
            cost = movement(carriage, score['x'])
        except InvalidOperation as error:
            result.append({'target': score, 'available': False, 'reason': str(error)})
        else:
            result.append({'target': score, 'available': True, 'cost': cost})
    return {'generation': carriage.generation, 'job': carriage.name, 'points': result}


def work_order(connection, roll, carriage, _payload):
    from ..optics.service import nominal_encoder

    queue = traffic(connection, roll, carriage)['points']
    available = sorted((item for item in queue if item['available']), key=lambda entry: entry['cost'])
    for item in available:
        item['encoder'] = nominal_encoder(roll, item['target']['x'], carriage.direction)
    return {'job': carriage.name, 'turn': carriage.turn, 'direction': carriage.direction,
            'reachable': available, 'deferred': [item for item in queue if not item['available']]}


def reconcile(connection, roll, carriage, payload):
    from ..optics.service import diagnose

    item = read(connection, carriage, payload)
    token = payload.get('pulse', item.receipt['pulse']['pulse'] if item.receipt else None)
    signal = diagnose(connection, roll, carriage, {'pulse': token, 'x': item.score['x']})
    signal['nomination_active'] = carriage.turn == item.turn and carriage.generation == item.generation
    return {'ticket': item.name, 'score': item.score, 'capture': signal, 'already_applied': bool(item.receipt)}


def motion_log(connection, roll, carriage, _payload):
    from ..stage.service import reconcile_motion

    receipts = applied(connection, carriage.name)
    state = reconcile_motion(carriage, [entry['target']['x'] for entry in receipts])
    return {**state, 'instrument_row': carriage.y, 'roll': roll.name,
            'tickets': [receipt['ticket'] for receipt in receipts]}


def condition_report(connection, roll, carriage, _payload):
    """Attribute unread columns to geometry and actual prior photos."""
    from ..stage.service import reprioritize_view

    work = traffic(connection, roll, carriage)['points']
    state = reprioritize_view(carriage, [item['target']['x'] for item in work])
    return {'job': carriage.name, 'generation': carriage.generation,
            'completed': sorted(completed_columns(connection, carriage.name)), **state}
