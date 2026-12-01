from contextlib import contextmanager
import sqlite3


class ConflictError(Exception):
    """The requested operation conflicts with existing classroom state."""


def open_store(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
    except BaseException:
        db.close()
        raise
    return db


def initialize_store(db):
    from canvas.material import CANVAS_SCHEMA
    from handoffs.store import HANDOFF_SCHEMA
    from lesson.closure import CLOSURE_SCHEMA
    from lesson.sequence import SEQUENCE_SCHEMA
    from lesson.session import LESSON_SCHEMA
    from projection.history import FRAME_SCHEMA
    from receipts.issuance import RECEIPT_SCHEMA
    from terminal.selections import SELECTION_SCHEMA
    from terminal.views import TERMINAL_VIEW_SCHEMA

    schemas = (LESSON_SCHEMA, CANVAS_SCHEMA, FRAME_SCHEMA, TERMINAL_VIEW_SCHEMA,
               SELECTION_SCHEMA, RECEIPT_SCHEMA, CLOSURE_SCHEMA, SEQUENCE_SCHEMA,
               HANDOFF_SCHEMA)
    try:
        db.executescript('BEGIN IMMEDIATE;\n' + '\n'.join(schemas) + '\nCOMMIT;')
    except BaseException:
        if db.in_transaction:
            db.rollback()
        raise


@contextmanager
def _transaction(db, begin):
    db.execute(begin)
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise


def read_transaction(db):
    return _transaction(db, 'BEGIN')


def write_transaction(db):
    return _transaction(db, 'BEGIN IMMEDIATE')
