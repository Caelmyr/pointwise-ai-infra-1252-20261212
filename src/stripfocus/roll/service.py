"""Register roll geometry and allocate reproducible analysis windows."""
from ..storage import InvalidOperation
from .contracts import Box, Roll, integer, key
from .windows import partition, plan


def install(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS rolls (
        name TEXT PRIMARY KEY, width INTEGER NOT NULL, height INTEGER NOT NULL,
        threshold INTEGER NOT NULL, pitch INTEGER NOT NULL, backlash INTEGER NOT NULL
    ) WITHOUT ROWID''')


def _restore(row):
    return Roll(row['name'], Box(0, 0, row['width'], row['height']), row['threshold'], row['pitch'], row['backlash'])


def register(connection, payload):
    record = Roll.parse(payload)
    saved = connection.execute('SELECT * FROM rolls WHERE name = ?', (record.name,)).fetchone()
    if saved is not None and _restore(saved) != record:
        raise InvalidOperation('roll already has a different scanning setup', 409)
    connection.execute('INSERT OR IGNORE INTO rolls VALUES (?, ?, ?, ?, ?, ?)',
                       (record.name, record.raster.width, record.raster.height, record.threshold,
                        record.pitch, record.backlash))
    return record.payload()


def get(connection, name):
    row = connection.execute('SELECT * FROM rolls WHERE name = ?', (key(name, 'roll'),)).fetchone()
    if row is None:
        raise InvalidOperation('roll is not registered', 404)
    return _restore(row)


def block_plan(roll, payload):
    width = integer(payload.get('block_width', 32), 'block_width', 1, 4096)
    height = integer(payload.get('block_height', 16), 'block_height', 1, 4096)
    blocks = plan(roll.raster, width, height)
    return {'roll': roll.name, 'blocks': blocks, 'total_apron_cells': sum(item['apron_cells'] for item in blocks)}


def process_range(roll, payload):
    from .windows import affected_cores

    region = roll.box(payload)
    width = integer(payload.get('block_width', 32), 'block_width', 1, 4096)
    height = integer(payload.get('block_height', 16), 'block_height', 1, 4096)
    affected = affected_cores(region, roll.raster, partition(roll.raster, width, height))
    return {'roll': roll.name, 'source': region.payload(), 'affected_blocks': affected}


def guard_window(roll, payload):
    from .windows import alignment_window

    center = roll.cell(payload)
    guard = integer(payload.get('guard', 1), 'guard', 0, 16)
    return {'roll': roll.name, **alignment_window(roll.raster, center, guard)}


def grid_address(roll, payload):
    """Resolve a physical point to its analysis core and its owning row-major slot."""
    cell = roll.cell(payload)
    width = integer(payload.get('block_width', 32), 'block_width', 1, 4096)
    height = integer(payload.get('block_height', 16), 'block_height', 1, 4096)
    column, within_x = divmod(cell.x, width)
    line, within_y = divmod(cell.y, height)
    across = (roll.raster.width + width - 1) // width
    lower_x, lower_y = column * width, line * height
    core = Box(lower_x, lower_y, min(width, roll.raster.right - lower_x),
               min(height, roll.raster.bottom - lower_y))
    return {'roll': roll.name, 'cell': cell.payload(), 'block_index': line * across + column,
            'within_block': within_y * core.width + within_x, 'core': core.payload(),
            'apron': core.halo(1).clipped(roll.raster).payload()}
