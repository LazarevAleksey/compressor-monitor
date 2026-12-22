from unittest.mock import MagicMock
from collector import db
from collector.resend import resend_once


def test_resend_once_success(conn):
    db.insert_comp_events(conn, [(100, 1, 'start'), (101, 2, 'stop')])
    pub = MagicMock()
    pub.publish_event.return_value = True
    sent = resend_once(conn, pub, 100)
    assert sent == 2
    assert len(db.select_unsent(conn, 10)) == 0


def test_resend_once_stop_on_failure(conn):
    db.insert_comp_events(conn, [(100, 1, 'start'), (101, 2, 'stop')])
    pub = MagicMock()
    pub.publish_event.side_effect = [True, False]
    sent = resend_once(conn, pub, 100)
    assert sent == 1
    # второе осталось sent=0
    assert len(db.select_unsent(conn, 10)) == 1