import sqlite3


SCHEMA_EVENTS = '''CREATE TABLE IF NOT EXISTS events (
    ts INTEGER, state INTEGER, sent INTEGER DEFAULT 0
)'''
SCHEMA_EVENTS_IDX = 'CREATE INDEX IF NOT EXISTS idx_ts ON events(ts)'

SCHEMA_COMP_EVENTS = '''CREATE TABLE IF NOT EXISTS comp_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    comp INTEGER NOT NULL,
    event TEXT NOT NULL,
    sent INTEGER NOT NULL DEFAULT 0
)'''
SCHEMA_COMP_IDX1 = 'CREATE INDEX IF NOT EXISTS idx_comp_ts ON comp_events(comp, ts)'
SCHEMA_COMP_IDX2 = 'CREATE INDEX IF NOT EXISTS idx_sent ON comp_events(sent) WHERE sent = 0'


def connect(db_path):
    conn = sqlite3.connect(db_path, check_same_thread=False)
    init_schema(conn)
    return conn


def init_schema(conn):
    conn.execute(SCHEMA_EVENTS)
    conn.execute(SCHEMA_EVENTS_IDX)
    conn.execute(SCHEMA_COMP_EVENTS)
    conn.execute(SCHEMA_COMP_IDX1)
    conn.execute(SCHEMA_COMP_IDX2)
    conn.commit()


def insert_event(conn, ts, state):
    conn.execute("INSERT INTO events (ts, state) VALUES (?, ?)", (ts, state))
    conn.commit()


def insert_comp_events(conn, events):
    """events: список (ts, comp, event). Возвращает список вставленных id."""
    if not events:
        return []
    cur = conn.execute("SELECT COALESCE(MAX(id), 0) FROM comp_events")
    before = cur.fetchone()[0]
    conn.executemany(
        "INSERT INTO comp_events (ts, comp, event, sent) VALUES (?, ?, ?, 0)",
        events
    )
    conn.commit()
    cur = conn.execute(
        "SELECT id FROM comp_events WHERE id > ? ORDER BY id", (before,)
    )
    return [r[0] for r in cur.fetchall()]


def select_unsent(conn, limit):
    cur = conn.execute(
        "SELECT id, ts, comp, event FROM comp_events "
        "WHERE sent=0 ORDER BY ts LIMIT ?", (limit,)
    )
    return cur.fetchall()


def mark_sent(conn, row_id):
    conn.execute("UPDATE comp_events SET sent=1 WHERE id=?", (row_id,))
    conn.commit()


def get_latest_event(conn):
    cur = conn.execute("SELECT ts, state FROM events ORDER BY ts DESC LIMIT 1")
    return cur.fetchone()