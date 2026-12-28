import json
import uuid
import logging
import threading
import time
import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from .modbus import get_run, get_load
from . import config

log = logging.getLogger('collector.mqtt')


class MqttPublisher:
    def __init__(self, cfg=config):
        self.cfg = cfg
        self.connected = threading.Event()
        self.lock = threading.Lock()
        self.client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=f"{cfg.SG_ID}-collector-{uuid.uuid4().hex[:8]}"
        )
        self.client.username_pw_set(cfg.MQTT_USER, cfg.MQTT_PASS)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.reconnect_delay_set(min_delay=5, max_delay=60)

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            log.info("MQTT подключён")
            self.connected.set()
        else:
            log.error(f"MQTT ошибка подключения: {reason_code}")
            self.connected.clear()

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        log.warning(f"MQTT отключён: {reason_code}")
        self.connected.clear()
            
    def start(self):
        self.client.loop_start()
        try:
            self.client.connect(self.cfg.MQTT_HOST, self.cfg.MQTT_PORT, keepalive=60)
        except Exception as e:
            log.error(f"MQTT connect error: {e}")
    

    def publish_event(self, row_id, ts, comp, event):
        if not self.connected.is_set():
            return False
        payload = json.dumps({
            "id": row_id, "ts": ts, "sg": self.cfg.SG_ID,
            "comp": comp, "event": event
        }, ensure_ascii=False)
        with self.lock:
            info = self.client.publish(self.cfg.TOPIC_EVENT, payload, qos=1)
        try:
            info.wait_for_publish(timeout=5)
        except Exception as e:
            log.warning(f"publish wait error: {e}")
            return False
        return info.is_published()

    def publish_snapshot(self, state):
        if not self.connected.is_set():
            return
        comps = [
            {"id": i + 1,
             "on": bool(get_run(state, i)),
             "loaded": bool(get_load(state, i))}
            for i in range(8)
        ]
        payload = json.dumps({
            "ts": int(time.time()),
            "sg": self.cfg.SG_ID,
            "compressors": comps
        }, ensure_ascii=False)
        with self.lock:
            self.client.publish(self.cfg.TOPIC_STATUS, payload, qos=1, retain=True)

    def publish_comm(self, status):
        if not self.connected.is_set():
            return
        payload = json.dumps({
            # "ts": int(__import__('time').time()),
            "ts": int(time.time()),
            "sg": self.cfg.SG_ID,
            "status": status
        }, ensure_ascii=False)
        with self.lock:
            self.client.publish(f"compressor/{self.cfg.SG_ID}/comm", payload, qos=1)