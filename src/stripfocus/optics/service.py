"""Ingest actual pulses and inspect their geometry independently of a proposal."""
from ..roll.contracts import integer, key
from ..storage import InvalidOperation
from .contracts import Exposure
from .encoder import aligned_column, alignment, nominal_encoder


def install(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS exposure_pulses (
        job TEXT NOT NULL REFERENCES stages (job), token TEXT NOT NULL, direction TEXT NOT NULL,
        encoder INTEGER NOT NULL, turn INTEGER NOT NULL, checksum TEXT NOT NULL,
        PRIMARY KEY (job, token)
    ) WITHOUT ROWID''')
    connection.execute('''CREATE INDEX IF NOT EXISTS exposure_by_turn
        ON exposure_pulses (job, turn, token)''')


def _decode(row):
    return Exposure(row['token'], row['direction'], row['encoder'], row['turn'], row['checksum'])


def fetch(connection, job, token):
    token = key(token, 'pulse')
    row = connection.execute('SELECT * FROM exposure_pulses WHERE (job, token) = (?, ?)',
                             (job, token)).fetchone()
    if row is None:
        raise InvalidOperation('instrument pulse is not on file', 404)
    return _decode(row)


def capture(connection, roll, carriage, payload):
    signal = Exposure.from_payload(payload)
    row = connection.execute('SELECT * FROM exposure_pulses WHERE (job, token) = (?, ?)',
                             (carriage.name, signal.token)).fetchone()
    if row is not None and _decode(row) != signal:
        raise InvalidOperation('same pulse name describes a different capture', 409)
    connection.execute('INSERT OR IGNORE INTO exposure_pulses VALUES (?, ?, ?, ?, ?, ?)',
                       (carriage.name, signal.token, signal.direction, signal.encoder, signal.turn, signal.checksum))
    return {**signal.payload(), **alignment(roll, carriage, signal)}


def diagnose(connection, roll, carriage, payload):
    signal = fetch(connection, carriage.name, payload.get('pulse'))
    result = alignment(roll, carriage, signal)
    if 'x' in payload:
        x = integer(payload['x'], 'x', 0, roll.raster.width - 1)
        result['nominal_target'] = nominal_encoder(roll, x, carriage.direction)
        if x != result['column']:
            result['problems'].append('target-mismatch')
    return {**signal.payload(), **result}


def history(connection, roll, carriage, payload):
    turn = integer(payload.get('turn', carriage.turn), 'turn')
    rows = connection.execute('''SELECT * FROM exposure_pulses WHERE (job, turn) = (?, ?) ORDER BY token''',
                              (carriage.name, turn))
    shots = [{**signal.payload(), 'column': aligned_column(roll, signal)} for signal in map(_decode, rows)]
    return {'job': carriage.name, 'turn': turn, 'captures': shots}


def fiducial(connection, roll, carriage, payload):
    from .encoder import pair_measurement

    east = fetch(connection, carriage.name, payload.get('east_pulse'))
    west = fetch(connection, carriage.name, payload.get('west_pulse'))
    return {'job': carriage.name, 'east': east.payload(), 'west': west.payload(),
            **pair_measurement(roll, east, west)}


def nominal_line(roll, carriage, payload):
    low = integer(payload.get('start', 0), 'start', 0, roll.raster.width - 1)
    high = integer(payload.get('stop', roll.raster.width), 'stop', low + 1, roll.raster.width)
    values = []
    for x in range(low, high):
        east = nominal_encoder(roll, x, 'east')
        west = nominal_encoder(roll, x, 'west')
        values.append({'x': x, 'east': east, 'west': west})
    return {'job': carriage.name, 'y': carriage.y, 'start': low, 'stop': high, 'marks': values}


def histogram(connection, roll, carriage, payload):
    turn = integer(payload.get('turn', carriage.turn), 'turn')
    capture_list = history(connection, roll, carriage, {'turn': turn})['captures']
    bins = {}
    problems = []
    for capture in capture_list:
        column = capture['column']
        if column is None:
            problems.append(capture['pulse'])
            continue
        directions = bins.setdefault(column, {'east': 0, 'west': 0})
        directions[capture['direction']] += 1
    return {'job': carriage.name, 'turn': turn, 'off_raster': problems,
            'coverage': [{'x': x, **values} for x, values in sorted(bins.items())]}


def residual_report(connection, roll, carriage, payload):
    from .encoder import sensor_error

    target = integer(payload.get('x'), 'x', 0, roll.raster.width - 1)
    selected = integer(payload.get('turn', carriage.turn), 'turn')
    saved = history(connection, roll, carriage, {'turn': selected})['captures']
    entries = []
    for reading in saved:
        local = sensor_error(roll, reading['encoder'], reading['direction'], target)
        entries.append({'pulse': reading['pulse'], 'direction': reading['direction'], **local})
    return {'target': target, 'turn': selected, 'readings': entries}
