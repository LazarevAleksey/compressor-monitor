import json
import logging
import os
import threading
import time
from pymodbus.client.sync import ModbusSerialClient
from . import config, db, heartbeat, modbus
from .mqtt_pub import MqttPublisher
from .resend import resend_loop

DEBOUNCE_SEC = 2
KEEPALIVE_SEC = 60
COMM_FAIL_THRESHOLD = 10
POLL_INTERVAL = 1
ERROR_SLEEP = 2
ISERROR_SLEEP = 0.5


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s',
        handlers=[
            logging.FileHandler(os.path.join(config.BASE_DIR, 'collector.log')),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger('collector')


def run():
    log = setup_logging()
    client = ModbusSerialClient(method='rtu', port='/dev/ttyUSB0',
                                baudrate=9600, timeout=1)
    client.connect()

    conn = db.connect(config.DB)
    publisher = MqttPublisher()
    publisher.start()

    stop_flag = threading.Event()
    threading.Thread(
        target=resend_loop,
        args=(conn, publisher, config.RESEND_INTERVAL, config.RESEND_LIMIT, stop_flag),
        daemon=True
    ).start()

    last_state = None
    candidate = None
    candidate_since = 0
    last_keepalive = 0
    comm_fail_count = 0
    last_snap = 0

    log.info("Коллектор запущен")

    while True:
        try:
            rr = client.read_discrete_inputs(0, 16, unit=1)
            if rr.isError():
                comm_fail_count += 1
                if comm_fail_count == COMM_FAIL_THRESHOLD:
                    ts = int(time.time())
                    db.insert_event(conn, ts, -1)
                    log.warning("Потеря связи с WP8026ADAM")
                    publisher.publish_comm("lost")
                time.sleep(ISERROR_SLEEP)
                continue

            bits = rr.bits[:16]
            state = modbus.bits_to_state(bits)
            now = time.time()
            heartbeat.write_heartbeat(now)

            # Восстановление связи
            if comm_fail_count >= COMM_FAIL_THRESHOLD:
                ts = int(time.time())
                db.insert_event(conn, ts, state)
                log.info("Связь с WP8026ADAM восстановлена")
                publisher.publish_comm("restored")
            comm_fail_count = 0

            if last_state is None:
                db.insert_event(conn, int(now), state)
                last_state = state
                last_keepalive = now
            elif state != last_state:
                if state != candidate:
                    candidate = state
                    candidate_since = now
                elif now - candidate_since >= DEBOUNCE_SEC:
                    ts = int(now)
                    db.insert_event(conn, ts, state)
                    evs = modbus.gen_events(last_state, state, ts)
                    if evs:
                        new_ids = db.insert_comp_events(conn, evs)
                        cur = conn.execute(
                            f"SELECT id, ts, comp, event FROM comp_events "
                            f"WHERE id IN ({','.join('?' * len(new_ids))}) ORDER BY ts",
                            new_ids
                        )
                        for row_id, rts, rcomp, revent in cur.fetchall():
                            if publisher.publish_event(row_id, rts, rcomp, revent):
                                db.mark_sent(conn, row_id)
                    last_state = state
                    candidate = None
            else:
                candidate = None

            if now - last_keepalive >= KEEPALIVE_SEC:
                db.insert_event(conn, int(now), state)
                last_keepalive = now

            if now - last_snap >= config.SNAPSHOT_INTERVAL:
                publisher.publish_snapshot(last_state)
                last_snap = now

        except Exception as e:
            comm_fail_count += 1
            if comm_fail_count == COMM_FAIL_THRESHOLD:
                ts = int(time.time())
                db.insert_event(conn, ts, -1)
                log.warning("Потеря связи с WP8026ADAM")
                publisher.publish_comm("lost")
            log.error(f"Ошибка опроса: {e}")
            client.close()
            time.sleep(ERROR_SLEEP)
            client.connect()

        time.sleep(POLL_INTERVAL)