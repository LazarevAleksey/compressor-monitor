import logging
from . import db

log = logging.getLogger('collector.resend')


def resend_once(conn, publisher, limit):
    """Один проход досылки. Возвращает число отправленных."""
    rows = db.select_unsent(conn, limit)
    sent = 0
    for row_id, ts, comp, event in rows:
        if publisher.publish_event(row_id, ts, comp, event):
            db.mark_sent(conn, row_id)
            sent += 1
        else:
            break
    return sent


def resend_loop(conn, publisher, interval, limit, stop_flag):
    while not stop_flag.is_set():
        try:
            resend_once(conn, publisher, limit)
        except Exception as e:
            log.error(f"resend error: {e}")
        stop_flag.wait(interval)