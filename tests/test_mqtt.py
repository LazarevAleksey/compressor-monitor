from unittest.mock import MagicMock
from collector.mqtt_pub import MqttPublisher


class FakeCfg:
    SG_ID = 'sg3'
    MQTT_HOST = 'localhost'
    MQTT_PORT = 1883
    MQTT_USER = 'u'
    MQTT_PASS = 'p'
    TOPIC_EVENT = 'compressor/sg3/event'
    TOPIC_STATUS = 'compressor/sg3/status'


def test_publish_event_not_connected():
    p = MqttPublisher(FakeCfg)
    assert p.publish_event(1, 100, 1, 'start') is False


def test_publish_event_connected(monkeypatch):
    p = MqttPublisher(FakeCfg)
    p.connected.set()
    info = MagicMock()
    info.is_published.return_value = True
    p.client.publish = MagicMock(return_value=info)
    assert p.publish_event(1, 100, 1, 'start') is True
    args, kwargs = p.client.publish.call_args
    assert args[0] == 'compressor/sg3/event'
    assert kwargs['qos'] == 1
    assert '"comp": 1' in args[1]


def test_publish_snapshot_retain():
    p = MqttPublisher(FakeCfg)
    p.connected.set()
    p.client.publish = MagicMock()
    p.publish_snapshot(0)
    args, kwargs = p.client.publish.call_args
    assert args[0] == 'compressor/sg3/status'
    assert kwargs['retain'] is True