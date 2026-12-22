import time
from . import config


def write_heartbeat(ts=None):
    ts = int(ts if ts is not None else time.time())
    try:
        with open(config.HEARTBEAT_PATH, 'w') as f:
            f.write(str(ts))
    except Exception:
        pass