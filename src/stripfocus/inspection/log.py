"""Keep nominated source scores and the photograph accepted for a physical cell."""
import json
from sqlite3 import IntegrityError

from ..storage import InvalidOperation
from .contracts import Nomination


def install(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS nominations (
        job TEXT NOT NULL REFERENCES stages (job), name TEXT NOT NULL, generation INTEGER NOT NULL,
        turn INTEGER NOT NULL, direction TEXT NOT NULL, score TEXT NOT NULL, receipt TEXT,
        PRIMARY KEY (job, name)
    ) WITHOUT ROWID''')
    connection.execute('''CREATE TABLE IF NOT EXISTS accepted_photos (
        ordinal INTEGER PRIMARY KEY, job TEXT NOT NULL, ticket TEXT NOT NULL,
        column INTEGER NOT NULL, pulse TEXT NOT NULL,
        UNIQUE (job, column), UNIQUE (job, pulse),
        FOREIGN KEY (job, ticket) REFERENCES nominations (job, name),
        FOREIGN KEY (job, pulse) REFERENCES exposure_pulses (job, token)
    )''')
    connection.execute('''CREATE INDEX IF NOT EXISTS photos_by_order
        ON accepted_photos (job, ordinal)''')
    connection.execute('''CREATE TABLE IF NOT EXISTS adoptions (
        job TEXT NOT NULL REFERENCES stages (job), name TEXT NOT NULL, record TEXT NOT NULL,
        PRIMARY KEY (job, name)
    ) WITHOUT ROWID''')


def decode(row):
    return Nomination(row['job'], row['name'], json.loads(row['score']), row['generation'],
                      row['turn'], row['direction'], json.loads(row['receipt']) if row['receipt'] else None)


def get(connection, job, name):
    row = connection.execute('SELECT * FROM nominations WHERE (job, name) = (?, ?)', (job, name)).fetchone()
    return decode(row) if row else None


def add(connection, carriage, name, score):
    connection.execute('''INSERT INTO nominations (job, name, generation, turn, direction, score)
        VALUES (?, ?, ?, ?, ?, ?)''', (carriage.name, name, carriage.generation, carriage.turn,
                                      carriage.direction, json.dumps(score)))
    return get(connection, carriage.name, name)


def complete(connection, entry, pulse, status):
    try:
        connection.execute('INSERT INTO accepted_photos (job, ticket, column, pulse) VALUES (?, ?, ?, ?)',
                           (entry.job, entry.name, entry.score['x'], pulse.token))
    except IntegrityError as exc:
        raise InvalidOperation('column or pulse already confirms a photograph', 409) from exc
    connection.execute('UPDATE nominations SET receipt = ? WHERE (job, name) = (?, ?)',
                       (json.dumps(status), entry.job, entry.name))
    return status


def applied(connection, job):
    rows = connection.execute('''SELECT n.* FROM accepted_photos p JOIN nominations n
        ON n.job = p.job AND n.name = p.ticket WHERE p.job = ? ORDER BY p.ordinal''', (job,))
    return [entry.payload() for entry in map(decode, rows)]


def completed_columns(connection, job):
    return {row['column'] for row in connection.execute('SELECT column FROM accepted_photos WHERE job = ?', (job,))}


def get_adoption(connection, job, name):
    row = connection.execute('SELECT record FROM adoptions WHERE (job, name) = (?, ?)', (job, name)).fetchone()
    return json.loads(row['record']) if row else None


def add_adoption(connection, job, name, record):
    connection.execute('INSERT INTO adoptions VALUES (?, ?, ?)',
                       (job, name, json.dumps(record, sort_keys=True)))
    return record
