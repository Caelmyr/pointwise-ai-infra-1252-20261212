"""Run receiver, map and instrument commands against one SQLite transaction."""
from contextlib import contextmanager
import sqlite3


class InvalidOperation(ValueError):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)


@contextmanager
def database(path):
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
        yield connection
    finally:
        connection.close()


@contextmanager
def session(connection, modifying):
    connection.execute('BEGIN IMMEDIATE' if modifying else 'BEGIN')
    try:
        yield
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
