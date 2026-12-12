"""Map bytes remain available by generation even after a new one is published."""
import json

from ..storage import InvalidOperation
from .contracts import ExposureMap, canonical, signature


def install(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS contrast_maps (
        roll TEXT NOT NULL REFERENCES rolls (name), generation INTEGER NOT NULL,
        result TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY (roll, generation)
    ) WITHOUT ROWID''')
    connection.execute('''CREATE TABLE IF NOT EXISTS map_heads (
        roll TEXT PRIMARY KEY, generation INTEGER NOT NULL,
        FOREIGN KEY (roll, generation) REFERENCES contrast_maps (roll, generation)
    ) WITHOUT ROWID''')


def restore(row):
    return ExposureMap(row['roll'], row['generation'], json.loads(row['result']), row['sha256'])


def get(connection, roll, generation=None):
    if generation is None:
        row = connection.execute('''SELECT m.* FROM map_heads h JOIN contrast_maps m
            USING (roll, generation) WHERE h.roll = ?''', (roll,)).fetchone()
    else:
        row = connection.execute('SELECT * FROM contrast_maps WHERE (roll, generation) = (?, ?)',
                                 (roll, generation)).fetchone()
    if row is None:
        raise InvalidOperation('contrast map has not been published', 404)
    return restore(row)


def publish(connection, roll, chart):
    sha256 = signature(chart)
    head = connection.execute('''SELECT m.generation, m.sha256 FROM map_heads h JOIN contrast_maps m
        USING (roll, generation) WHERE h.roll = ?''', (roll,)).fetchone()
    if head is not None and head['sha256'] == sha256:
        return get(connection, roll, head['generation'])
    generation = 1 if head is None else head['generation'] + 1
    connection.execute('INSERT INTO contrast_maps VALUES (?, ?, ?, ?)', (roll, generation, canonical(chart), sha256))
    connection.execute('''INSERT INTO map_heads VALUES (?, ?) ON CONFLICT (roll)
        DO UPDATE SET generation = excluded.generation''', (roll, generation))
    return ExposureMap(roll, generation, chart, sha256)


def compare_generations(connection, roll, left, right):
    old = get(connection, roll, left)
    revised = get(connection, roll, right)
    return old, revised


def assert_signature(exposure):
    if signature(exposure.chart) != exposure.sha256:
        raise InvalidOperation('published map digest does not match the saved raster', 409)
