"""Address source records by coordinates, independent of the intake block layout."""
from ..roll.contracts import Cell
from ..storage import InvalidOperation
from .contracts import Sample


def install(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS sample_log (
        roll TEXT NOT NULL REFERENCES rolls (name), y INTEGER NOT NULL, x INTEGER NOT NULL,
        revision INTEGER NOT NULL, intensity INTEGER NOT NULL, clear INTEGER NOT NULL,
        PRIMARY KEY (roll, y, x, revision)
    ) WITHOUT ROWID''')
    connection.execute('''CREATE TABLE IF NOT EXISTS sample_live (
        roll TEXT NOT NULL, y INTEGER NOT NULL, x INTEGER NOT NULL, revision INTEGER NOT NULL,
        PRIMARY KEY (roll, y, x), FOREIGN KEY (roll, y, x, revision)
            REFERENCES sample_log (roll, y, x, revision)
    ) WITHOUT ROWID''')


def from_row(row):
    return Sample(Cell(row['x'], row['y']), row['revision'], row['intensity'], bool(row['clear']))


def save(connection, roll, sample):
    sid = roll, sample.cell.y, sample.cell.x, sample.revision
    exists = connection.execute('''SELECT * FROM sample_log WHERE (roll, y, x, revision) = (?, ?, ?, ?)''',
                                sid).fetchone()
    if exists is not None:
        if from_row(exists) != sample:
            cell = sample.cell
            raise InvalidOperation(f'conflicting revision at ({cell.x},{cell.y})', 409)
        return False
    connection.execute('INSERT INTO sample_log VALUES (?, ?, ?, ?, ?, ?)', (*sid, sample.value, sample.clear))
    connection.execute('''INSERT INTO sample_live VALUES (?, ?, ?, ?)
        ON CONFLICT (roll, y, x) DO UPDATE SET revision = excluded.revision
        WHERE excluded.revision > sample_live.revision''', sid)
    return True


def revisions(connection, roll, cell):
    rows = connection.execute('''SELECT * FROM sample_log WHERE (roll, y, x) = (?, ?, ?)
        ORDER BY revision''', (roll, cell.y, cell.x))
    return list(map(from_row, rows))


def read_box(connection, roll, box):
    rows = connection.execute('''SELECT s.* FROM sample_live AS l JOIN sample_log AS s
        USING (roll, y, x, revision) WHERE l.roll = ? AND l.y >= ? AND l.y < ? AND l.x >= ? AND l.x < ?
        ORDER BY l.y, l.x''', (roll, box.y, box.bottom, box.x, box.right))
    return map(from_row, rows)


def log_range(connection, roll, box):
    rows = connection.execute('''SELECT l.*, s.revision AS live_revision FROM sample_log l
        JOIN sample_live s USING (roll, y, x)
        WHERE l.roll = ? AND l.y >= ? AND l.y < ? AND l.x >= ? AND l.x < ?
        ORDER BY l.y, l.x, l.revision''', (roll, box.y, box.bottom, box.x, box.right))
    return ((from_row(row), row['revision'] == row['live_revision']) for row in rows)


def source_version(connection, roll, cell, revision):
    row = connection.execute('SELECT * FROM sample_log WHERE (roll, y, x, revision) = (?, ?, ?, ?)',
                             (roll, cell.y, cell.x, revision)).fetchone()
    return from_row(row) if row is not None else None
