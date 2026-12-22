from collector import db


def test_init_schema(conn):
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = {r[0] for r in cur.fetchall()}
    assert 'events' in tables
    assert 'comp_events' in tables


def test_insert_event(conn):
    db.insert_event(conn, 1000, 5)
    row = db.get_latest_event(conn)
    assert row == (1000, 5)


def test_insert_comp_events_and_select_unsent(conn):
    ids = db.insert_comp_events(conn, [(100, 1, 'start'), (101, 2, 'load')])
    assert ids == [1, 2]
    rows = db.select_unsent(conn, 10)
    assert len(rows) == 2
    assert rows[0][1:] == (100, 1, 'start')
    assert rows[1][1:] == (101, 2, 'load')


def test_mark_sent(conn):
    db.insert_comp_events(conn, [(100, 1, 'start')])
    assert len(db.select_unsent(conn, 10)) == 1
    db.mark_sent(conn, 1)
    assert len(db.select_unsent(conn, 10)) == 0


def test_select_unsent_order_and_limit(conn):
    db.insert_comp_events(conn, [(200, 1, 'start'), (100, 2, 'stop'), (150, 3, 'load')])
    rows = db.select_unsent(conn, 2)
    assert [r[1] for r in rows] == [100, 150]