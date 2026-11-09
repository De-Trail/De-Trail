"""Check Redis-reader activity, not the availability of external AI providers."""
import json
import time
from pathlib import Path
from app_config import AppConfig

def healthy(config=None):
    config = config or AppConfig()
    try:
        value = json.loads(Path(config.ai_heartbeat_path).read_text(encoding='utf-8'))
        age = time.time()-float(value['timestamp'])
        return 0 <= age <= config.ai_heartbeat_max_age_s
    except (OSError, ValueError, KeyError, TypeError):
        return False

if __name__ == '__main__':
    raise SystemExit(0 if healthy() else 1)
