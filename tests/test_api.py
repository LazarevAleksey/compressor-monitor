import sys, os, sqlite3
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'local_ui'))
import app as ui_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = str(tmp_path / 'test.db')
    conn = sqlite3.connect(db_path)
    conn.execute('''CREATE TABLE events (ts INTEGER, state INTEGER, sent INTEGER DEFAULT 0)''')
    conn.execute('''CREATE TABLE comp_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, comp INTEGER,
        event TEXT, sent INTEGER DEFAULT 0)''')
    conn.execute("INSERT INTO events (ts, state) VALUES (?, ?)", (1000, 1))
    conn.commit()
    conn.close()
    monkeypatch.setattr(ui_app, 'DB', db_path)
    ui_app.app.config['TESTING'] = True
    with ui_app.app.test_client() as c:
        yield c


def test_api_current(client):
    r = client.get('/api/current')
    assert r.status_code == 200
    d = r.get_json()
    assert d['states'][0]['run'] == 1
    assert 'stale' in d and 'comm_lost' in d


def test_api_current_comm_lost(client):
    import sqlite3
    conn = sqlite3.connect(ui_app.DB)
    conn.execute("INSERT INTO events (ts, state) VALUES (?, ?)", (2000, -1))
    conn.commit()
    conn.close()

    r = client.get('/api/current')
    d = r.get_json()
    assert d['comm_lost'] is True
    assert d['states'] == []


@pytest.fixture
def client_with_data(tmp_path, monkeypatch):
    db_path = str(tmp_path / 'test.db')
    conn = sqlite3.connect(db_path)
    conn.execute('''CREATE TABLE events (ts INTEGER, state INTEGER, sent INTEGER DEFAULT 0)''')
    conn.execute('''CREATE TABLE comp_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, comp INTEGER,
        event TEXT, sent INTEGER DEFAULT 0)''')
    # 3 события состояния: t=1000 (комп1 вкл), t=2000 (комп1 выкл), t=3000 (комп1 вкл+загружен)
    conn.executemany("INSERT INTO events (ts, state) VALUES (?, ?)", [
        (1000, 1),              # компр.1 run (бит0)
        (2000, 0),              # всё выкл
        (3000, 1 | (1 << 8)),   # компр.1 run + load (бит0 + бит8)
    ])
    conn.executemany(
        "INSERT INTO comp_events (ts, comp, event, sent) VALUES (?, ?, ?, 0)",
        [
            (1000, 1, 'start'),
            (2000, 1, 'stop'),
            (3000, 1, 'start'),
            (3000, 1, 'load'),
        ]
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(ui_app, 'DB', db_path)
    ui_app.app.config['TESTING'] = True
    with ui_app.app.test_client() as c:
        yield c


def test_api_timeline_start_end(client_with_data):
    r = client_with_data.get('/api/timeline?start=1000&end=3000')
    assert r.status_code == 200
    d = r.get_json()
    assert d['start'] == 1000
    assert d['end'] == 3000
    assert len(d['series']) == 8
    comp1 = d['series'][0]
    # сегменты: [1000,2000,'run'], [2000,3000,'off'], [3000,3000,'load'] — последний нулевой длины не попадёт
    assert comp1['segs'][0] == [1000, 2000, 'run']
    assert comp1['segs'][1] == [2000, 3000, 'off']


def test_api_timeline_days_fallback(client_with_data):
    r = client_with_data.get('/api/timeline?days=1')
    assert r.status_code == 200
    d = r.get_json()
    # данные 1970 года, days=1 — не попадут, но эндпоинт должен ответить без ошибки
    assert 'series' in d

def test_api_events_start_end(client_with_data):
    r = client_with_data.get('/api/events?start=1000&end=2000')
    assert r.status_code == 200
    d = r.get_json()
    items = d['items']
    ts_list = sorted(e['ts'] for e in items)
    assert ts_list == [1000, 2000]
# def test_api_events_start_end(client_with_data):
    # r = client_with_data.get('/api/events?start=1000&end=2000')
    # assert r.status_code == 200
    # d = r.get_json()
    # события с ts 1000 и 2000 (start, stop)
    # ts_list = sorted(e['ts'] for e in d)
    # assert ts_list == [1000, 2000]

def test_api_events_filter_comp_and_type(client_with_data):
    r = client_with_data.get('/api/events?start=0&end=4000&comp=1&type=start')
    d = r.get_json()
    items = d['items']
    assert all(e['comp'] == 1 and e['event'] == 'start' for e in items)
    assert len(items) == 2
    
# def test_api_events_filter_comp_and_type(client_with_data):
    # r = client_with_data.get('/api/events?start=0&end=4000&comp=1&type=start')
    # d = r.get_json()
    # assert all(e['comp'] == 1 and e['event'] == 'start' for e in d)
    # assert len(d) == 2
    
    
def test_api_timeline_comm_lost_skipped(client_with_data):
    # добавить state=-1 в середину
    import sqlite3
    conn = sqlite3.connect(ui_app.DB)
    conn.execute("INSERT INTO events (ts, state) VALUES (?, ?)", (2500, -1))
    conn.commit()
    conn.close()

    r = client_with_data.get('/api/timeline?start=1000&end=3000')
    d = r.get_json()
    comp1 = d['series'][0]
    # сегмент [2000,3000,'off'] должен быть разбит на [2000,2500,'off'] и [2500..?]
    # или пропущен — зависит от реализации
    assert all(seg[2] != 'load' or seg[0] < 2500 for seg in comp1['segs'])
    
    
def test_api_summary(client_with_data):
    r = client_with_data.get('/api/summary?start=1000&end=3000')
    assert r.status_code == 200
    d = r.get_json()
    assert d['period_sec'] == 2000
    it1 = d['items'][0]  # компр.1
    # 1000-2000: run (1000s); 2000-3000: off (1000s); на 3000 — run+load нулевой длины
    assert it1['run'] == 1000
    assert it1['off'] == 1000
    assert it1['load'] == 0
    assert it1['fault'] == 0
    
def test_api_summary_load_factor(client_with_data):
    r = client_with_data.get('/api/summary?start=1000&end=3000')
    d = r.get_json()
    it1 = d['items'][0]
    
    assert it1['load_factor'] == 0.0

    # отдельный тест: load только
    # (можно добавить данные с state = 1<<8 на весь период)
    
def test_api_current_last_start(client_with_data):
    r = client_with_data.get('/api/current')
    d = r.get_json()
    comp1 = d['states'][0]
    assert comp1['last_start'] == 3000  # последний start в фикстуре


def test_api_events_pagination(client_with_data):
    r = client_with_data.get('/api/events?start=0&end=4000&page=1&page_size=2')
    d = r.get_json()
    assert d['total'] >= 4
    assert len(d['items']) == 2
    assert d['page'] == 1
    assert d['pages'] >= 2

    r2 = client_with_data.get('/api/events?start=0&end=4000&page=2&page_size=2')
    d2 = r2.get_json()
    assert d2['page'] == 2
    assert len(d2['items']) == 2


def test_api_summary_starts(client_with_data):
    r = client_with_data.get('/api/summary?start=0&end=4000')
    d = r.get_json()
    comp1 = d['items'][0]
    assert comp1['starts'] == 2  # start в 1000 и 3000