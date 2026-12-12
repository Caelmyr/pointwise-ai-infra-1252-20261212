"""Track actual aligned travel and operator carriage direction."""
from ..maps.service import get as read_map
from ..roll.contracts import integer, key
from ..storage import InvalidOperation
from .contracts import Carriage, Setup, approach
from .motion import envelope, estimate, movement


def install(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS stages (
        job TEXT PRIMARY KEY, roll TEXT NOT NULL REFERENCES rolls (name), y INTEGER NOT NULL,
        origin INTEGER NOT NULL, head INTEGER NOT NULL, stroke INTEGER NOT NULL, remaining INTEGER NOT NULL,
        direction TEXT NOT NULL, turn INTEGER NOT NULL, generation INTEGER NOT NULL,
        FOREIGN KEY (roll, generation) REFERENCES contrast_maps (roll, generation)
    ) WITHOUT ROWID''')


def _carriage(row):
    return Carriage(row['job'], row['roll'], row['y'], row['origin'], row['head'], row['stroke'],
                    row['remaining'], row['direction'], row['turn'], row['generation'])


def fetch(connection, job):
    row = connection.execute('SELECT * FROM stages WHERE job = ?', (key(job, 'job'),)).fetchone()
    if row is None:
        raise InvalidOperation('instrument job was not opened', 404)
    return _carriage(row)


def open_stage(connection, roll, payload):
    setup = Setup.from_payload(roll, payload)
    row = connection.execute('SELECT * FROM stages WHERE job = ?', (setup.job,)).fetchone()
    if row is not None:
        stage = _carriage(row)
        if (stage.roll, stage.origin, stage.y, stage.stroke) != (roll.name, setup.x, setup.y, setup.capacity):
            raise InvalidOperation('job already reserved for a different stroke', 409)
        return stage.payload()
    first = read_map(connection, roll.name)
    connection.execute('INSERT INTO stages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                       (setup.job, roll.name, setup.y, setup.x, setup.x, setup.capacity, setup.capacity,
                        'east', 0, first.generation))
    return fetch(connection, setup.job).payload()


def turn(connection, carriage, direction):
    direction = approach(direction)
    if carriage.direction != direction:
        connection.execute('UPDATE stages SET direction = ?, turn = turn + 1 WHERE job = ?',
                           (direction, carriage.name))
    return fetch(connection, carriage.name)


def repin(connection, carriage, generation):
    """Point a job at an adopted map generation without moving the head."""
    if generation != carriage.generation:
        connection.execute('UPDATE stages SET generation = ? WHERE job = ?',
                           (generation, carriage.name))


def apply_move(connection, carriage, x):
    spent = movement(carriage, x)
    connection.execute('UPDATE stages SET head = ?, remaining = remaining - ? WHERE job = ?',
                       (x, spent, carriage.name))
    return fetch(connection, carriage.name)


def reach(carriage, roll, payload):
    points = payload.get('points', [])
    if not isinstance(points, list) or len(points) > roll.raster.width:
        raise InvalidOperation('points must be a bounded column list')
    proposals = [integer(x, 'column', 0, roll.raster.width - 1) for x in points]
    return {**carriage.payload(), 'range': envelope(carriage, roll.raster.width),
            'travel': estimate(carriage, proposals)}


def forecast(carriage, roll, payload):
    from .motion import compare_orders

    received = payload.get('points')
    if not isinstance(received, list) or not 1 <= len(received) <= roll.raster.width:
        raise InvalidOperation('points must supply a nonempty bounded column list')
    targets = [integer(x, 'column', 0, roll.raster.width - 1) for x in received]
    choices = compare_orders(carriage, targets)
    return {'head': carriage.head, 'remaining': carriage.remaining, 'paths': choices,
            'minimum_stroke': choices[0]['stroke'], 'both_sides_fit': choices[0]['fits']}


def stage_list(connection, roll, payload):
    row = integer(payload['y'], 'y', 0, roll.raster.bottom - 1) if 'y' in payload else None
    records = connection.execute('''SELECT * FROM stages WHERE roll = ? AND (? IS NULL OR y = ?)
        ORDER BY y, job''', (roll.name, row, row))
    return [{**carriage.payload(), 'travelled': carriage.stroke - carriage.remaining}
            for carriage in map(_carriage, records)]


def reconcile_motion(carriage, positions):
    from .motion import consumption

    travelled, endpoint, measures = consumption(carriage.origin, positions)
    implied = carriage.stroke - travelled
    return {'job': carriage.name, 'travelled': travelled, 'physical_endpoint': endpoint,
            'implied_remaining': implied, 'recorded_remaining': carriage.remaining,
            'conserved': implied == carriage.remaining and endpoint == carriage.head, 'segments': measures}


def reprioritize_view(carriage, columns):
    from .motion import breakdown

    return {'head': carriage.head, 'remaining': carriage.remaining,
            'by_side': breakdown(carriage, columns)}
