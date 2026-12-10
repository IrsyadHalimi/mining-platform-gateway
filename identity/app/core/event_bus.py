import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import redis

log = logging.getLogger("event_bus")

EVENT_PREFIX = "mining:events:"
EVENT_HISTORY_KEY = "mining:events:history"
MAX_HISTORY = 100


def get_redis_url() -> str:
    return os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")


def publish_event(event_type: str, source: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    channel = f"{EVENT_PREFIX}{event_type}"
    envelope: Dict[str, Any] = {
        "event_id": f"evt-{uuid.uuid4().hex[:12]}",
        "event_type": event_type,
        "channel": channel,
        "source": source,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }
    raw = json.dumps(envelope, default=str)
    client = None
    try:
        client = redis.Redis.from_url(
            get_redis_url(),
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )
        client.publish(channel, raw)
        client.lpush(EVENT_HISTORY_KEY, raw)
        client.ltrim(EVENT_HISTORY_KEY, 0, MAX_HISTORY - 1)
        log.info("[%s] Published %s (%s)", source, event_type, envelope["event_id"])
        return envelope
    except Exception as exc:
        log.warning("[%s] Redis Pub/Sub publish skipped for %s: %s", source, event_type, exc)
        return None
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


def start_event_subscriber(
    event_types: List[str],
    handler: Callable[[str, Dict[str, Any]], None],
    stop_event: threading.Event,
    service_name: str,
) -> threading.Thread:
    channels = [f"{EVENT_PREFIX}{et}" for et in event_types]

    def _run() -> None:
        while not stop_event.is_set():
            client = None
            pubsub = None
            try:
                client = redis.Redis.from_url(
                    get_redis_url(),
                    decode_responses=True,
                    socket_connect_timeout=2.0,
                    socket_timeout=2.0,
                )
                pubsub = client.pubsub(ignore_subscribe_messages=True)
                pubsub.subscribe(*channels)
                log.info("[%s] Subscribed to Redis Pub/Sub: %s", service_name, ", ".join(channels))

                while not stop_event.is_set():
                    try:
                        msg = pubsub.get_message(timeout=1.0)
                    except redis.TimeoutError:
                        continue
                    if not msg or msg.get("type") != "message":
                        continue
                    data_str = msg.get("data")
                    if not isinstance(data_str, str):
                        continue
                    try:
                        envelope = json.loads(data_str)
                        etype = envelope.get("event_type") or str(msg.get("channel", "")).replace(EVENT_PREFIX, "", 1)
                        handler(etype, envelope)
                    except Exception as exc:
                        log.exception("[%s] Error handling event on %s: %s", service_name, msg.get("channel"), exc)
            except Exception as exc:
                if not stop_event.is_set():
                    log.warning("[%s] Redis subscriber reconnecting in 2s (%s)", service_name, exc)
                    stop_event.wait(2.0)
            finally:
                if pubsub is not None:
                    try:
                        pubsub.close()
                    except Exception:
                        pass
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass

    t = threading.Thread(target=_run, name=f"redis-sub-{service_name}", daemon=True)
    t.start()
    return t
