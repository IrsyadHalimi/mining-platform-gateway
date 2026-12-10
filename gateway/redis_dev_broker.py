"""
Lightweight RESP2 Redis-Compatible Pub/Sub Dev Broker for Local Windows Development.

Why this exists:
- Every microservice uses the official `redis` Python client (`redis://127.0.0.1:6379/0`).
- In Linux / Oracle Cloud production (`01-setup-server.sh`), real `redis-server` runs on 127.0.0.1:6379.
- On Windows dev machines without Docker/WSL/Memurai installed, `platform_ctl.py` automatically
  starts this RESP2-compatible broker on 127.0.0.1:6379 ONLY if port 6379 is not already open.
  Zero code changes are required between Windows local dev and real Redis in production!
"""

import asyncio
import fnmatch
import logging
import os
import sys
import time
from collections import defaultdict, deque
from typing import Dict, List, Optional, Set, Tuple

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [redis-dev-broker] %(message)s")
log = logging.getLogger("redis-dev-broker")


def _encode_simple(s: str) -> bytes:
    return f"+{s}\r\n".encode("utf-8")


def _encode_error(msg: str) -> bytes:
    return f"-ERR {msg}\r\n".encode("utf-8")


def _encode_int(n: int) -> bytes:
    return f":{n}\r\n".encode("utf-8")


def _encode_bulk(data: Optional[bytes]) -> bytes:
    if data is None:
        return b"$-1\r\n"
    return f"${len(data)}\r\n".encode("ascii") + data + b"\r\n"


def _encode_array(items: List[bytes]) -> bytes:
    return f"*{len(items)}\r\n".encode("ascii") + b"".join(items)


async def _read_resp_command(reader: asyncio.StreamReader) -> Optional[List[bytes]]:
    line = await reader.readline()
    if not line:
        return None
    line = line.rstrip(b"\r\n")
    if not line:
        return []
    if line.startswith(b"*"):
        count = int(line[1:])
        parts: List[bytes] = []
        for _ in range(count):
            hdr = await reader.readline()
            if not hdr or not hdr.startswith(b"$"):
                return None
            length = int(hdr[1:].rstrip(b"\r\n"))
            if length == -1:
                parts.append(b"")
            else:
                data = await reader.readexactly(length + 2)
                parts.append(data[:-2])
        return parts
    # Inline command fallback (e.g. "PING\r\n")
    return line.split()


class RedisDevBroker:
    def __init__(self) -> None:
        self.channels: Dict[bytes, Set[asyncio.StreamWriter]] = defaultdict(set)
        self.patterns: Dict[bytes, Set[asyncio.StreamWriter]] = defaultdict(set)
        self.lists: Dict[bytes, deque] = defaultdict(deque)
        self.kv: Dict[bytes, Tuple[bytes, Optional[float]]] = {}
        self.clients: Set[asyncio.StreamWriter] = set()
        self.published_total: int = 0
        self.started_at: float = time.time()

    def _safe_write(self, writer: asyncio.StreamWriter, payload: bytes) -> bool:
        try:
            if writer.is_closing():
                return False
            writer.write(payload)
            return True
        except Exception:
            return False

    def _cleanup_client(self, writer: asyncio.StreamWriter, sub_ch: Set[bytes], sub_pat: Set[bytes]) -> None:
        self.clients.discard(writer)
        for ch in sub_ch:
            self.channels[ch].discard(writer)
            if not self.channels[ch]:
                self.channels.pop(ch, None)
        for pat in sub_pat:
            self.patterns[pat].discard(writer)
            if not self.patterns[pat]:
                self.patterns.pop(pat, None)

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.clients.add(writer)
        sub_channels: Set[bytes] = set()
        sub_patterns: Set[bytes] = set()
        try:
            while True:
                cmd = await _read_resp_command(reader)
                if cmd is None:
                    break
                if not cmd:
                    continue

                op = cmd[0].upper()

                if op == b"PING":
                    if sub_channels or sub_patterns:
                        arg = cmd[1] if len(cmd) > 1 else b""
                        writer.write(_encode_array([_encode_bulk(b"pong"), _encode_bulk(arg)]))
                    else:
                        writer.write(_encode_bulk(cmd[1]) if len(cmd) > 1 else _encode_simple("PONG"))
                    await writer.drain()

                elif op == b"QUIT":
                    writer.write(_encode_simple("OK"))
                    await writer.drain()
                    break

                elif op in (b"CLIENT", b"SELECT"):
                    writer.write(_encode_simple("OK"))
                    await writer.drain()

                elif op == b"HELLO":
                    proto = cmd[1] if len(cmd) > 1 else b"2"
                    if proto == b"3":
                        # RESP3 map response
                        pairs = [
                            _encode_bulk(b"server"), _encode_bulk(b"redis"),
                            _encode_bulk(b"version"), _encode_bulk(b"7.2.0"),
                            _encode_bulk(b"proto"), _encode_int(3),
                            _encode_bulk(b"id"), _encode_int(id(writer) & 0xFFFF),
                            _encode_bulk(b"mode"), _encode_bulk(b"standalone"),
                            _encode_bulk(b"role"), _encode_bulk(b"master"),
                            _encode_bulk(b"modules"), _encode_array([]),
                        ]
                        writer.write(b"%7\r\n" + b"".join(pairs))
                    else:
                        # RESP2 flat key-value array response
                        items = [
                            _encode_bulk(b"server"), _encode_bulk(b"redis"),
                            _encode_bulk(b"version"), _encode_bulk(b"7.2.0"),
                            _encode_bulk(b"proto"), _encode_int(2),
                            _encode_bulk(b"id"), _encode_int(id(writer) & 0xFFFF),
                            _encode_bulk(b"mode"), _encode_bulk(b"standalone"),
                            _encode_bulk(b"role"), _encode_bulk(b"master"),
                            _encode_bulk(b"modules"), _encode_array([]),
                        ]
                        writer.write(_encode_array(items))
                    await writer.drain()

                elif op == b"INFO":
                    uptime = int(time.time() - self.started_at)
                    info = (
                        f"# Server\r\nredis_version:7.0.0-mining-dev-broker\r\nuptime_in_seconds:{uptime}\r\n"
                        f"# Clients\r\nconnected_clients:{len(self.clients)}\r\n"
                        f"# Stats\r\npubsub_channels:{len(self.channels)}\r\npubsub_patterns:{len(self.patterns)}\r\n"
                        f"total_published_events:{self.published_total}\r\n"
                    ).encode("utf-8")
                    writer.write(_encode_bulk(info))
                    await writer.drain()

                elif op == b"SUBSCRIBE":
                    for ch in cmd[1:]:
                        sub_channels.add(ch)
                        self.channels[ch].add(writer)
                        total_subs = len(sub_channels) + len(sub_patterns)
                        writer.write(
                            _encode_array([_encode_bulk(b"subscribe"), _encode_bulk(ch), _encode_int(total_subs)])
                        )
                    await writer.drain()

                elif op == b"UNSUBSCRIBE":
                    targets = cmd[1:] if len(cmd) > 1 else list(sub_channels)
                    for ch in targets:
                        sub_channels.discard(ch)
                        self.channels[ch].discard(writer)
                        total_subs = len(sub_channels) + len(sub_patterns)
                        writer.write(
                            _encode_array([_encode_bulk(b"unsubscribe"), _encode_bulk(ch), _encode_int(total_subs)])
                        )
                    await writer.drain()

                elif op == b"PSUBSCRIBE":
                    for pat in cmd[1:]:
                        sub_patterns.add(pat)
                        self.patterns[pat].add(writer)
                        total_subs = len(sub_channels) + len(sub_patterns)
                        writer.write(
                            _encode_array([_encode_bulk(b"psubscribe"), _encode_bulk(pat), _encode_int(total_subs)])
                        )
                    await writer.drain()

                elif op == b"PUNSUBSCRIBE":
                    targets = cmd[1:] if len(cmd) > 1 else list(sub_patterns)
                    for pat in targets:
                        sub_patterns.discard(pat)
                        self.patterns[pat].discard(writer)
                        total_subs = len(sub_channels) + len(sub_patterns)
                        writer.write(
                            _encode_array([_encode_bulk(b"punsubscribe"), _encode_bulk(pat), _encode_int(total_subs)])
                        )
                    await writer.drain()

                elif op == b"PUBLISH" and len(cmd) >= 3:
                    ch, msg = cmd[1], cmd[2]
                    delivered = 0
                    self.published_total += 1
                    frame = _encode_array([_encode_bulk(b"message"), _encode_bulk(ch), _encode_bulk(msg)])
                    for w in list(self.channels.get(ch, ())):
                        if self._safe_write(w, frame):
                            delivered += 1
                            try:
                                await asyncio.wait_for(w.drain(), timeout=0.5)
                            except Exception:
                                pass

                    ch_str = ch.decode("utf-8", errors="ignore")
                    for pat, writers in list(self.patterns.items()):
                        pat_str = pat.decode("utf-8", errors="ignore")
                        if fnmatch.fnmatchcase(ch_str, pat_str):
                            pframe = _encode_array(
                                [_encode_bulk(b"pmessage"), _encode_bulk(pat), _encode_bulk(ch), _encode_bulk(msg)]
                            )
                            for w in list(writers):
                                if self._safe_write(w, pframe):
                                    delivered += 1
                                    try:
                                        await asyncio.wait_for(w.drain(), timeout=0.5)
                                    except Exception:
                                        pass

                    writer.write(_encode_int(delivered))
                    await writer.drain()

                elif op == b"LPUSH" and len(cmd) >= 3:
                    key = cmd[1]
                    dq = self.lists[key]
                    for val in cmd[2:]:
                        dq.appendleft(val)
                    writer.write(_encode_int(len(dq)))
                    await writer.drain()

                elif op == b"LTRIM" and len(cmd) >= 4:
                    key = cmd[1]
                    start, stop = int(cmd[2]), int(cmd[3])
                    arr = list(self.lists.get(key, ()))
                    n = len(arr)
                    if start < 0:
                        start = max(0, n + start)
                    if stop < 0:
                        stop = n + stop
                    trimmed = arr[start : stop + 1] if start <= stop and start < n else []
                    self.lists[key] = deque(trimmed)
                    writer.write(_encode_simple("OK"))
                    await writer.drain()

                elif op == b"LRANGE" and len(cmd) >= 4:
                    key = cmd[1]
                    start, stop = int(cmd[2]), int(cmd[3])
                    arr = list(self.lists.get(key, ()))
                    n = len(arr)
                    if start < 0:
                        start = max(0, n + start)
                    if stop < 0:
                        stop = n + stop
                    sliced = arr[start : stop + 1] if start <= stop and start < n else []
                    writer.write(_encode_array([_encode_bulk(x) for x in sliced]))
                    await writer.drain()

                elif op == b"LLEN" and len(cmd) >= 2:
                    writer.write(_encode_int(len(self.lists.get(cmd[1], ()))))
                    await writer.drain()

                elif op == b"SET" and len(cmd) >= 3:
                    exp = None
                    if len(cmd) >= 5 and cmd[3].upper() == b"EX":
                        exp = time.time() + int(cmd[4])
                    self.kv[cmd[1]] = (cmd[2], exp)
                    writer.write(_encode_simple("OK"))
                    await writer.drain()

                elif op == b"GET" and len(cmd) >= 2:
                    item = self.kv.get(cmd[1])
                    if item and (item[1] is None or item[1] > time.time()):
                        writer.write(_encode_bulk(item[0]))
                    else:
                        self.kv.pop(cmd[1], None)
                        writer.write(_encode_bulk(None))
                    await writer.drain()

                elif op == b"DEL" and len(cmd) >= 2:
                    cnt = sum(1 for k in cmd[1:] if self.kv.pop(k, None) is not None or self.lists.pop(k, None) is not None)
                    writer.write(_encode_int(cnt))
                    await writer.drain()

                else:
                    writer.write(_encode_simple("OK"))
                    await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
            pass
        except Exception as exc:
            log.warning("Client error: %s", exc)
        finally:
            self._cleanup_client(writer, sub_channels, sub_patterns)
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass


async def main() -> None:
    host = os.getenv("REDIS_BROKER_HOST", "127.0.0.1")
    port = int(os.getenv("REDIS_BROKER_PORT", "6379"))
    broker = RedisDevBroker()
    server = await asyncio.start_server(broker.handle_client, host, port)
    log.info("RESP2 Redis Pub/Sub Dev Broker listening on %s:%d", host, port)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
