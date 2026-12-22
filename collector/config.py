import os


def load_env(path):
    cfg = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            k, _, v = line.partition('=')
            cfg[k.strip()] = v.strip()
    return cfg


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, 'config.env')
CFG = load_env(CONFIG_PATH)

MQTT_HOST = CFG['MQTT_HOST']
MQTT_PORT = int(CFG['MQTT_PORT'])
MQTT_USER = CFG['MQTT_USER']
MQTT_PASS = CFG['MQTT_PASS']
TOPIC_EVENT = CFG['MQTT_TOPIC_EVENT']
TOPIC_STATUS = CFG['MQTT_TOPIC_STATUS']
SG_ID = CFG['SG_ID']
RESEND_INTERVAL = int(CFG['RESEND_INTERVAL'])
RESEND_LIMIT = int(CFG['RESEND_LIMIT'])
SNAPSHOT_INTERVAL = int(CFG['SNAPSHOT_INTERVAL'])

DB = os.path.join(BASE_DIR, 'compressor.db')
HEARTBEAT_PATH = '/tmp/collector_heartbeat'