import os
from flask import Flask, render_template, request, jsonify, session
import sqlite3, hashlib, time

app = Flask(__name__)
app.secret_key = 'change-me-to-random-string'

DB = '/root/Mon_ku/compressor.db'

USERS = {
    'admin': hashlib.sha256(b'admin123').hexdigest(),
    'operator': hashlib.sha256(b'operator123').hexdigest()
}

def _run(state, i):
    return (state >> i) & 1


def _load(state, i):
    return (state >> (8 + i)) & 1


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u = request.form['username']
        p = hashlib.sha256(request.form['password'].encode()).hexdigest()
        if u in USERS and USERS[u] == p:
            session['user'] = u
            session['role'] = 'admin' if u == 'admin' else 'operator'
            return jsonify({'ok': True})
        return jsonify({'ok': False}), 401
    return render_template('login.html')

@app.route('/')
def index():
    if 'user' not in session:
        return render_template('login.html')
    return render_template('index.html', role=session['role'])

@app.route('/api/current')
def current():
    conn = get_db()
    row = conn.execute("SELECT ts, state FROM events ORDER BY ts DESC LIMIT 1").fetchone()
    if not row:
        conn.close()
        return jsonify({'ts': 0, 'states': [], 'stale': True, 'comm_lost': False, 'last_poll': 0})
    state = row['state']
    now = int(time.time())
    age = now - row['ts']
    comm_lost = (state == -1)

    last_starts = {c: None for c in range(1, 9)}
    last_stops = {c: None for c in range(1, 9)}
    for c in range(1, 9):
        r = conn.execute(
            "SELECT MAX(ts) AS ts FROM comp_events WHERE comp=? AND event='start'",
            (c,)
        ).fetchone()
        if r and r['ts']:
            last_starts[c] = r['ts']
        r2 = conn.execute(
            "SELECT MAX(ts) AS ts FROM comp_events WHERE comp=? AND event='stop'",
            (c,)
        ).fetchone()
        if r2 and r2['ts']:
            last_stops[c] = r2['ts']
    conn.close()

    last_poll = 0
    try:
        with open('/tmp/collector_heartbeat') as f:
            last_poll = int(f.read().strip())
    except Exception:
        pass
    poll_age = now - last_poll if last_poll else None

    if comm_lost:
        states = []
    else:
        states = []
        for i in range(8):
            run = _run(state, i)
            loaded = _load(state, i)
            ls = last_starts[i + 1]
            lstop = last_stops[i + 1]
            run_sec = (now - ls) if (run == 1 and ls) else None
            stop_sec = (now - lstop) if (run == 0 and lstop) else None
            states.append({
                'id': i + 1, 'run': run, 'loaded': loaded,
                'fault': (run == 0 and loaded == 1),
                'last_start': ls,
                'last_stop': lstop,
                'run_sec': run_sec,
                'stop_sec': stop_sec
            })

    return jsonify({
        'ts': row['ts'],
        'age_sec': age,
        'stale': age > 10,
        'comm_lost': comm_lost,
        'last_poll': last_poll,
        'poll_age_sec': poll_age,
        'states': states
    })

@app.route('/archive')
def archive():
    if 'user' not in session:
        return render_template('login.html')
    return render_template('archive.html')

@app.route('/api/archive')
def api_archive():
    comp = int(request.args.get('comp', 1))
    days = int(request.args.get('days', 7))
    since = int(time.time()) - days * 86400
    conn = get_db()
    rows = conn.execute(
        "SELECT ts, state FROM events WHERE ts >= ? ORDER BY ts DESC LIMIT 5000",
        (since,)
    ).fetchall()
    conn.close()
    result = []
    for r in rows:
        run = _run(r['state'], comp - 1)
        loaded = _load(r['state'], comp - 1)
        result.append({'ts': r['ts'], 'run': run, 'loaded': loaded})
    return jsonify(result)

@app.route('/api/timeline')
def api_timeline():
    start = request.args.get('start', type=int)
    end = request.args.get('end', type=int)
    if start is not None and end is not None:
        since, until = start, end
    else:
        days = int(request.args.get('days', 1))
        since = int(time.time()) - days * 86400
        until = int(time.time()) + 86400

    conn = get_db()
    rows = conn.execute(
        "SELECT ts, state FROM events WHERE ts >= ? AND ts <= ? ORDER BY ts ASC",
        (since, until)
    ).fetchall()
    conn.close()
    if not rows:
        return jsonify({'start': 0, 'end': 0, 'series': []})

    t_start = rows[0]['ts']
    t_end = rows[-1]['ts']

    series = []
    for c in range(8):
        segs = []
        for i in range(len(rows)):
            ts = rows[i]['ts']
            st = rows[i]['state']
            t_next = rows[i+1]['ts'] if i+1 < len(rows) else t_end
            if st == -1:
                # разрыв: закрываем предыдущий сегмент на ts (если он был)
                if segs and segs[-1][1] > ts:
                    segs[-1][1] = ts
                continue
            run = _run(st, c)
            load = _load(st, c)
            if run == 0 and load == 1:
                seg_state = 'fault'
            else:
                seg_state = 'load' if (run and load) else ('run' if run else 'off')
            if t_next > ts:
                if segs and segs[-1][2] == seg_state and segs[-1][1] == ts:
                    segs[-1][1] = t_next
                else:
                    segs.append([ts, t_next, seg_state])
        series.append({'comp': c+1, 'segs': segs})
    return jsonify({'start': t_start, 'end': t_end, 'series': series})


@app.route('/api/events')
def api_events():
    comp = request.args.get('comp', 'all')
    etype = request.args.get('type', 'all')
    page = max(int(request.args.get('page', 1)), 1)
    page_size = min(max(int(request.args.get('page_size', 50)), 1), 200)

    start = request.args.get('start', type=int)
    end = request.args.get('end', type=int)
    if start is not None and end is not None:
        since, until = start, end
    else:
        days = int(request.args.get('days', 1))
        since = int(time.time()) - days * 86400
        until = int(time.time()) + 86400

    base = "FROM comp_events WHERE ts >= ? AND ts <= ?"
    params = [since, until]
    if comp != 'all':
        base += " AND comp = ?"
        params.append(int(comp))
    if etype != 'all':
        base += " AND event = ?"
        params.append(etype)

    conn = get_db()
    total = conn.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT ts, comp, event {base} ORDER BY ts DESC LIMIT ? OFFSET ?",
        params + [page_size, (page - 1) * page_size]
    ).fetchall()
    conn.close()

    pages = (total + page_size - 1) // page_size if total > 0 else 1
    return jsonify({
        'items': [{'ts': r['ts'], 'comp': r['comp'], 'event': r['event']} for r in rows],
        'total': total,
        'page': page,
        'page_size': page_size,
        'pages': pages
    })


@app.route('/api/state')
def api_state():
    conn = sqlite3.connect(DB)
    row = conn.execute(
        "SELECT ts, state FROM events ORDER BY ts DESC LIMIT 1"
    ).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "no data"}), 404
    ts, state = row
    age = int(time.time()) - ts
    return jsonify({
        "ts": ts,
        "age_sec": age,
        "state": state,
        "stale": age > 10,        # данные старше 10 с — устарели
        "comm_lost": state == -1  # маркер потери связи
    })


@app.route('/api/summary')
def api_summary():
    start = request.args.get('start', type=int)
    end = request.args.get('end', type=int)
    if start is not None and end is not None:
        since, until = start, end
    else:
        days = int(request.args.get('days', 1))
        since = int(time.time()) - days * 86400
        until = int(time.time()) + 86400

    conn = get_db()
    rows = conn.execute(
        "SELECT ts, state FROM events WHERE ts >= ? AND ts <= ? ORDER BY ts ASC",
        (since, until)
    ).fetchall()
    # количество start за период по каждому компрессору
    starts_map = {}
    for c in range(1, 9):
        cnt = conn.execute(
            "SELECT COUNT(*) FROM comp_events WHERE comp=? AND event='start' AND ts >= ? AND ts <= ?",
            (c, since, until)
        ).fetchone()[0]
        starts_map[c] = cnt
    conn.close()
    if not rows:
        return jsonify({'period_sec': 0, 'items': []})

    if start is not None and end is not None:
        t_start, t_end = start, end
    else:
        t_start, t_end = rows[0]['ts'], rows[-1]['ts']

    period = t_end - t_start
    items = []
    for c in range(8):
        acc = {'off': 0, 'run': 0, 'load': 0, 'fault': 0}
        for i in range(len(rows)):
            ts = rows[i]['ts']
            st = rows[i]['state']
            t_next = rows[i+1]['ts'] if i+1 < len(rows) else t_end
            if st == -1:
                continue
            dur = t_next - ts
            if dur <= 0:
                continue
            run = _run(st, c)
            load = _load(st, c)
            if run == 0 and load == 1:
                acc['fault'] += dur
            elif run and load:
                acc['load'] += dur
            elif run:
                acc['run'] += dur
            else:
                acc['off'] += dur

        working = acc['run'] + acc['load']
        load_factor = round(acc['load'] / working * 100, 1) if working > 0 else 0.0
        items.append({'comp': c + 1, **acc, 'load_factor': load_factor, 'starts': starts_map[c + 1]})

    return jsonify({
        'period_sec': period,
        'start': t_start,
        'end': t_end,
        'items': items
    })

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
