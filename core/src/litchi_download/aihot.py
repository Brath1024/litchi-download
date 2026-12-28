"""AIHOT external ingest client: dry-run default, local queue, rate limits."""

from __future__ import annotations

import http.client
import json
import math
import os
import socket
import ssl
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__, state

STATE_DIR_ENV = state.STATE_DIR_ENV
BASE_URL_ENV = "LITCHI_AIHOT_BASE_URL"
TOKEN_ENV = "LITCHI_AIHOT_INGEST_TOKEN"
RATE_LIMIT_ENV = "LITCHI_AIHOT_RATE_LIMIT"
MAX_RETRIES_ENV = "LITCHI_AIHOT_MAX_RETRIES"
BACKOFF_MS_ENV = "LITCHI_AIHOT_BACKOFF_MS"
TIMEOUT_S_ENV = "LITCHI_AIHOT_TIMEOUT_S"
QUEUE_FILE = "aihot-queue.json"
QUEUE_LOCK_FILE = "aihot-queue.lock"
ENDPOINT_PATH = "/api/ingest/items"
SOURCE_ID = "litchi-download"
SOURCE_NAME = "litchi-download"
MAX_BATCH_SIZE = 50
MAX_ITEMS_PER_PUSH = 500
MAX_QUEUE_BATCHES = 100
MAX_QUEUE_ITEMS = 1000
DEFAULT_RATE_LIMIT = 10
RATE_WINDOW_S = 60.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_BACKOFF_MS = 500
DEFAULT_TIMEOUT_S = 10.0
MAX_RETRY_DELAY_S = 5.0
MAX_RESPONSE_BYTES = 65536
ITEM_KEYS = {"title", "url", "publishedAt", "author"}
_TITLE_MAX = 500
_URL_MAX = 2048
_PUBLISHED_AT_MAX = 64
_AUTHOR_MAX = 200


class AihotError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class _NotSent(Exception):
    pass


class _Ambiguous(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _state_dir() -> Path:
    try:
        return state.state_dir()
    except state.StateError as exc:
        raise AihotError(exc.code, str(exc)) from exc


def _queue_path() -> Path:
    return _state_dir() / QUEUE_FILE


def _acquire_queue_lock() -> int:
    try:
        return state.lock_exclusive(_state_dir() / QUEUE_LOCK_FILE)
    except state.StateError as exc:
        raise AihotError(exc.code, str(exc)) from exc
    except OSError as exc:
        raise AihotError(
            "invalid_state_dir", f"could not lock local queue: {exc}"
        ) from exc


def _release_queue_lock(fd: int) -> None:
    state.unlock(fd)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _env_int(name: str, default: int, low: int, high: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise AihotError(
            "invalid_config", f"{name} must be an integer in {low}..{high}"
        ) from exc
    if not low <= value <= high:
        raise AihotError("invalid_config", f"{name} must be in {low}..{high}")
    return value


def _timeout_from_env() -> float:
    raw = os.environ.get(TIMEOUT_S_ENV)
    if raw is None or not raw.strip():
        return DEFAULT_TIMEOUT_S
    try:
        value = float(raw.strip())
    except ValueError as exc:
        raise AihotError(
            "invalid_config", f"{TIMEOUT_S_ENV} must be a number in 1..60"
        ) from exc
    if not math.isfinite(value) or not 1.0 <= value <= 60.0:
        raise AihotError("invalid_config", f"{TIMEOUT_S_ENV} must be in 1..60")
    return value


def _validate_control_free(value: str, *, max_len: int) -> bool:
    return (
        bool(value)
        and len(value) <= max_len
        and not any(ord(char) < 0x20 or ord(char) == 0x7F for char in value)
    )


def _validate_item_url(url: str, index: int) -> str:
    if not _validate_control_free(url, max_len=_URL_MAX):
        raise AihotError("invalid_items", f"items[{index}].url is invalid")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise AihotError("invalid_items", f"items[{index}].url is malformed") from exc
    if parts.scheme.lower() not in {"http", "https"}:
        raise AihotError("invalid_items", f"items[{index}].url must be http or https")
    if not parts.hostname:
        raise AihotError("invalid_items", f"items[{index}].url must include a host")
    if parts.username or parts.password:
        raise AihotError(
            "invalid_items", f"items[{index}].url must not contain credentials"
        )
    if port is not None and not (0 < port < 65536):
        raise AihotError("invalid_items", f"items[{index}].url port is out of range")
    return url.strip()


def _map_item(item, index: int) -> dict:
    if not isinstance(item, dict):
        raise AihotError("invalid_items", f"items[{index}] must be an object")
    extra = set(item) - ITEM_KEYS
    if extra:
        raise AihotError(
            "invalid_items",
            f"items[{index}] has unsupported field(s): {', '.join(sorted(extra))}",
        )
    title = item.get("title")
    if not isinstance(title, str) or not title.strip():
        raise AihotError("invalid_items", f"items[{index}].title is required")
    title = title.strip()
    if not _validate_control_free(title, max_len=_TITLE_MAX):
        raise AihotError("invalid_items", f"items[{index}].title is invalid")
    url = item.get("url")
    if not isinstance(url, str) or not url.strip():
        raise AihotError("invalid_items", f"items[{index}].url is required")
    mapped = {"title": title, "url": _validate_item_url(url.strip(), index)}
    for key, limit in (("publishedAt", _PUBLISHED_AT_MAX), ("author", _AUTHOR_MAX)):
        value = item.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            raise AihotError("invalid_items", f"items[{index}].{key} must be a string")
        value = value.strip()
        if not value:
            continue
        if not _validate_control_free(value, max_len=limit):
            raise AihotError("invalid_items", f"items[{index}].{key} is invalid")
        mapped[key] = value
    return mapped


def _normalize_items(items) -> list[dict]:
    if not isinstance(items, list) or not items:
        raise AihotError("invalid_items", "items must be a non-empty array")
    if len(items) > MAX_ITEMS_PER_PUSH:
        raise AihotError(
            "invalid_items",
            f"items exceeds {MAX_ITEMS_PER_PUSH} items per push",
        )
    return [_map_item(item, index) for index, item in enumerate(items)]


def _payload(items: list[dict]) -> dict:
    return {"sourceId": SOURCE_ID, "sourceName": SOURCE_NAME, "items": items}


def _validate_base_url() -> str:
    raw = os.environ.get(BASE_URL_ENV)
    if raw is None or not raw.strip():
        raise AihotError(
            "invalid_config", f"{BASE_URL_ENV} must be set to the AIHOT base URL"
        )
    raw = raw.strip()
    if not _validate_control_free(raw, max_len=512):
        raise AihotError("invalid_config", f"{BASE_URL_ENV} is invalid")
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError as exc:
        raise AihotError("invalid_config", f"{BASE_URL_ENV} is malformed") from exc
    if parts.scheme.lower() not in {"http", "https"}:
        raise AihotError("invalid_config", f"{BASE_URL_ENV} must be http or https")
    if not parts.hostname:
        raise AihotError("invalid_config", f"{BASE_URL_ENV} must include a host")
    if parts.username or parts.password:
        raise AihotError(
            "invalid_config", f"{BASE_URL_ENV} must not contain credentials"
        )
    if port is not None and not (0 < port < 65536):
        raise AihotError("invalid_config", f"{BASE_URL_ENV} port is out of range")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise AihotError(
            "invalid_config",
            f"{BASE_URL_ENV} must be an origin without path, query, or fragment",
        )
    return raw.rstrip("/")


def _validate_token() -> str:
    token = os.environ.get(TOKEN_ENV, "")
    if (
        not isinstance(token, str)
        or len(token) < 16
        or any(
            char.isspace() or ord(char) < 0x20 or ord(char) == 0x7F for char in token
        )
    ):
        raise AihotError(
            "invalid_config",
            f"{TOKEN_ENV} must be set to at least 16 non-whitespace characters",
        )
    return token


def _default_queue() -> dict:
    return {"version": 1, "requestTimestamps": [], "batches": []}


def _valid_item(value) -> bool:
    if not isinstance(value, dict):
        return False
    if set(value) - ITEM_KEYS:
        return False
    title, url = value.get("title"), value.get("url")
    if not isinstance(title, str) or not _validate_control_free(
        title, max_len=_TITLE_MAX
    ):
        return False
    if not isinstance(url, str) or not _validate_control_free(url, max_len=_URL_MAX):
        return False
    for key, limit in (("publishedAt", _PUBLISHED_AT_MAX), ("author", _AUTHOR_MAX)):
        if key in value and (
            not isinstance(value[key], str)
            or not _validate_control_free(value[key], max_len=limit)
        ):
            return False
    return True


def _load_queue() -> dict:
    path = _queue_path()
    try:
        path.lstat()
    except FileNotFoundError:
        return _default_queue()
    except OSError as exc:
        raise AihotError(
            "queue_corrupt", f"local AIHOT queue is unreadable: {QUEUE_FILE}"
        ) from exc
    try:
        data = json.loads(state.read_private_text(path))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, state.StateError) as exc:
        raise AihotError(
            "queue_corrupt", f"local AIHOT queue is unreadable: {QUEUE_FILE}"
        ) from exc
    if not isinstance(data, dict) or data.get("version") != 1:
        raise AihotError("queue_corrupt", "local AIHOT queue has an invalid format")
    timestamps = data.get("requestTimestamps")
    batches = data.get("batches")
    if not isinstance(timestamps, list) or not isinstance(batches, list):
        raise AihotError("queue_corrupt", "local AIHOT queue has an invalid format")
    if len(timestamps) > 1000 or len(batches) > MAX_QUEUE_BATCHES:
        raise AihotError("queue_corrupt", "local AIHOT queue exceeds its limits")
    clean_timestamps = []
    for value in timestamps:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise AihotError(
                "queue_corrupt", "local AIHOT queue has invalid timestamps"
            )
        if not math.isfinite(value):
            raise AihotError(
                "queue_corrupt", "local AIHOT queue has invalid timestamps"
            )
        clean_timestamps.append(float(value))
    clean_batches = []
    total_items = 0
    for entry in batches:
        if not isinstance(entry, dict):
            raise AihotError("queue_corrupt", "local AIHOT queue has an invalid batch")
        items = entry.get("items")
        if (
            not isinstance(entry.get("id"), str)
            or not entry["id"]
            or entry.get("state") not in {"pending", "unknown"}
            or not isinstance(items, list)
            or not items
            or len(items) > MAX_BATCH_SIZE
            or not all(_valid_item(item) for item in items)
        ):
            raise AihotError("queue_corrupt", "local AIHOT queue has an invalid batch")
        attempts = entry.get("attempts", 0)
        if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 0:
            raise AihotError("queue_corrupt", "local AIHOT queue has invalid attempts")
        total_items += len(items)
        if total_items > MAX_QUEUE_ITEMS:
            raise AihotError("queue_corrupt", "local AIHOT queue exceeds its limits")
        clean_batches.append(
            {
                "id": entry["id"],
                "state": entry["state"],
                "items": items,
                "attempts": attempts,
                "createdAt": entry.get("createdAt") or _now(),
                "updatedAt": entry.get("updatedAt") or _now(),
                "lastError": entry.get("lastError"),
            }
        )
    return {
        "version": 1,
        "requestTimestamps": clean_timestamps,
        "batches": clean_batches,
    }


def _save_queue(queue: dict) -> None:
    path = _queue_path()
    state.atomic_write_private(
        path, json.dumps(queue, ensure_ascii=False, indent=2) + "\n"
    )


def _post_ingest(endpoint: str, token: str, payload: dict, timeout: float):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": f"litchi-download/{__version__}",
        },
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            return (
                response.status,
                dict(response.headers),
                response.read(MAX_RESPONSE_BYTES),
            )
    except urllib.error.HTTPError as exc:
        try:
            data = exc.read(MAX_RESPONSE_BYTES)
        except Exception:  # noqa: BLE001 - error response body is best effort
            data = b""
        return exc.code, dict(exc.headers or {}), data
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (ConnectionRefusedError, socket.gaierror, ssl.SSLError)):
            raise _NotSent(type(reason).__name__) from exc
        raise _Ambiguous(type(reason).__name__) from exc
    except (TimeoutError, http.client.HTTPException, OSError) as exc:
        raise _Ambiguous(type(exc).__name__) from exc


def _parse_retry_after(headers: dict) -> float | None:
    raw = headers.get("Retry-After")
    if raw is None:
        return None
    try:
        value = float(str(raw).strip())
    except ValueError:
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return value


def _dry_run_result(items: list[dict], batches: list[list[dict]]) -> dict:
    return {
        "status": "dry_run",
        "dryRun": True,
        "sourceId": SOURCE_ID,
        "sourceName": SOURCE_NAME,
        "maxBatchSize": MAX_BATCH_SIZE,
        "batches": [
            {
                "index": index,
                "itemCount": len(chunk),
                "payload": _payload(chunk),
            }
            for index, chunk in enumerate(batches)
        ],
        "summary": {
            "totalItems": len(items),
            "batchCount": len(batches),
            "requestsAttempted": 0,
            "created": 0,
        },
        "note": "dry-run only: nothing was queued or sent",
    }


def push(items, *, dry_run: bool = True) -> dict:
    """Validate/map items and either preview payloads (dry-run, default) or push.

    Destination and token come only from local environment variables; the
    caller cannot choose sourceId/sourceName, base URL, token, or queue path.
    """
    if not isinstance(dry_run, bool):
        raise AihotError("invalid_arguments", "dry_run must be a boolean")
    mapped = _normalize_items(items)
    batches = [
        mapped[index : index + MAX_BATCH_SIZE]
        for index in range(0, len(mapped), MAX_BATCH_SIZE)
    ]
    if dry_run:
        return _dry_run_result(mapped, batches)

    base_url = _validate_base_url()
    token = _validate_token()
    rate_limit = _env_int(RATE_LIMIT_ENV, DEFAULT_RATE_LIMIT, 1, 60)
    max_retries = _env_int(MAX_RETRIES_ENV, DEFAULT_MAX_RETRIES, 0, 5)
    backoff_ms = _env_int(BACKOFF_MS_ENV, DEFAULT_BACKOFF_MS, 0, 10000)
    timeout = _timeout_from_env()
    lock_fd = _acquire_queue_lock()
    try:
        return _push_locked(
            mapped,
            batches,
            base_url,
            token,
            rate_limit,
            max_retries,
            backoff_ms,
            timeout,
        )
    finally:
        _release_queue_lock(lock_fd)


def _push_locked(
    mapped, batches, base_url, token, rate_limit, max_retries, backoff_ms, timeout
) -> dict:
    endpoint = base_url + ENDPOINT_PATH

    queue = _load_queue()
    existing_items = sum(len(entry["items"]) for entry in queue["batches"])
    if (
        len(queue["batches"]) + len(batches) > MAX_QUEUE_BATCHES
        or existing_items + len(mapped) > MAX_QUEUE_ITEMS
    ):
        raise AihotError(
            "queue_full",
            f"local AIHOT queue limit reached ({MAX_QUEUE_BATCHES} batches / {MAX_QUEUE_ITEMS} items)",
        )

    now = _now()
    input_ids = []
    for chunk in batches:
        entry = {
            "id": uuid.uuid4().hex,
            "state": "pending",
            "items": chunk,
            "attempts": 0,
            "createdAt": now,
            "updatedAt": now,
            "lastError": None,
        }
        queue["batches"].append(entry)
        input_ids.append(entry["id"])
    _save_queue(queue)

    by_id = {entry["id"]: entry for entry in queue["batches"]}
    pending_ids = [
        entry["id"] for entry in queue["batches"] if entry["state"] == "pending"
    ]
    reports: dict[str, dict] = {}
    created_total = 0
    requests_sent = 0
    failed_batches = 0
    succeeded_batches = 0
    stop_reason = None
    retry_after_seconds = None

    for batch_id in pending_ids:
        if stop_reason is not None:
            break
        entry = by_id.get(batch_id)
        if entry is None or entry["state"] != "pending":
            continue
        retries = 0
        while entry["state"] == "pending":
            now_ts = time.time()
            recent = [
                stamp
                for stamp in queue["requestTimestamps"]
                if now_ts - stamp < RATE_WINDOW_S
            ]
            queue["requestTimestamps"] = recent
            if len(recent) >= rate_limit:
                retry_after_seconds = max(
                    1, math.ceil(recent[0] + RATE_WINDOW_S - now_ts)
                )
                entry["lastError"] = "rate_limited"
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "pending",
                    "attempts": entry["attempts"],
                    "error": {
                        "code": "rate_limited",
                        "message": "local rate limit reached; batch kept in queue",
                    },
                    "retryAfterSeconds": retry_after_seconds,
                }
                stop_reason = "rate_limited"
                break

            queue["requestTimestamps"].append(now_ts)
            entry["attempts"] += 1
            entry["updatedAt"] = _now()
            requests_sent += 1
            _save_queue(queue)
            try:
                status, headers, raw = _post_ingest(
                    endpoint, token, _payload(entry["items"]), timeout
                )
            except _NotSent:
                entry["lastError"] = "transient_error"
                if retries < max_retries:
                    wait = min(backoff_ms * (2**retries) / 1000.0, MAX_RETRY_DELAY_S)
                    retries += 1
                    _save_queue(queue)
                    if wait > 0:
                        time.sleep(wait)
                    continue
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "pending",
                    "attempts": entry["attempts"],
                    "error": {
                        "code": "transient_error",
                        "message": "request was not sent; batch kept in queue",
                    },
                }
                stop_reason = "transient"
                break
            except _Ambiguous:
                entry["state"] = "unknown"
                entry["lastError"] = "unknown_commit_state"
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "unknown",
                    "attempts": entry["attempts"],
                    "error": {
                        "code": "unknown_commit_state",
                        "message": (
                            "network failure after the request may have reached "
                            "the server. Commit state is unknown; the batch is "
                            "not resent automatically."
                        ),
                    },
                }
                stop_reason = "unknown"
                break

            if status == 200:
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    parsed = None
                if (
                    isinstance(parsed, dict)
                    and parsed.get("ok") is True
                    and isinstance(parsed.get("created"), int)
                    and not isinstance(parsed.get("created"), bool)
                    and parsed["created"] >= 0
                ):
                    created = parsed["created"]
                    created_total += created
                    succeeded_batches += 1
                    queue["batches"] = [
                        item for item in queue["batches"] if item["id"] != batch_id
                    ]
                    _save_queue(queue)
                    reports[batch_id] = {
                        "id": batch_id,
                        "itemCount": len(entry["items"]),
                        "state": "succeeded",
                        "attempts": entry["attempts"],
                        "created": created,
                        "httpStatus": 200,
                    }
                    break
                entry["state"] = "unknown"
                entry["lastError"] = "unknown_commit_state"
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "unknown",
                    "attempts": entry["attempts"],
                    "httpStatus": 200,
                    "error": {
                        "code": "unknown_commit_state",
                        "message": (
                            "server returned HTTP 200 without a valid "
                            "{ok: true, created: int} body; commit state is unknown "
                            "and the batch is not resent automatically."
                        ),
                    },
                }
                stop_reason = "unknown"
                break

            if status == 429:
                retry_after = _parse_retry_after(headers)
                wait = (
                    retry_after
                    if retry_after is not None
                    else min(backoff_ms * (2**retries) / 1000.0, MAX_RETRY_DELAY_S)
                )
                if wait > MAX_RETRY_DELAY_S:
                    retry_after_seconds = max(1, math.ceil(wait))
                    entry["lastError"] = "rate_limited"
                    entry["updatedAt"] = _now()
                    _save_queue(queue)
                    reports[batch_id] = {
                        "id": batch_id,
                        "itemCount": len(entry["items"]),
                        "state": "pending",
                        "attempts": entry["attempts"],
                        "httpStatus": 429,
                        "error": {
                            "code": "rate_limited",
                            "message": "server busy; batch kept in queue",
                        },
                        "retryAfterSeconds": retry_after_seconds,
                    }
                    stop_reason = "rate_limited"
                    break
                if retries < max_retries:
                    retries += 1
                    entry["lastError"] = "rate_limited"
                    _save_queue(queue)
                    if wait > 0:
                        time.sleep(wait)
                    continue
                entry["lastError"] = "rate_limited"
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "pending",
                    "attempts": entry["attempts"],
                    "httpStatus": 429,
                    "error": {
                        "code": "rate_limited",
                        "message": "server busy; retries exhausted, batch kept in queue",
                    },
                }
                stop_reason = "rate_limited"
                break

            if 500 <= status <= 599:
                if retries < max_retries:
                    wait = min(backoff_ms * (2**retries) / 1000.0, MAX_RETRY_DELAY_S)
                    retries += 1
                    entry["lastError"] = "server_error"
                    _save_queue(queue)
                    if wait > 0:
                        time.sleep(wait)
                    continue
                entry["state"] = "unknown"
                entry["lastError"] = "unknown_commit_state"
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "unknown",
                    "attempts": entry["attempts"],
                    "httpStatus": status,
                    "error": {
                        "code": "unknown_commit_state",
                        "message": (
                            f"server returned HTTP {status} after retries; commit "
                            "state is unknown and the batch is not resent automatically."
                        ),
                    },
                }
                stop_reason = "unknown"
                break

            if 300 <= status <= 399:
                entry["lastError"] = "redirect_not_allowed"
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "pending",
                    "attempts": entry["attempts"],
                    "httpStatus": status,
                    "error": {
                        "code": "redirect_not_allowed",
                        "message": "redirect refused; batch kept in queue",
                    },
                }
                stop_reason = "redirect"
                break

            if status in (401, 403):
                entry["lastError"] = "unauthorized"
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "pending",
                    "attempts": entry["attempts"],
                    "httpStatus": status,
                    "error": {
                        "code": "unauthorized",
                        "message": "ingest token rejected; batch kept in queue",
                    },
                }
                stop_reason = "unauthorized"
                break

            if status == 409:
                entry["lastError"] = "source_paused"
                entry["updatedAt"] = _now()
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "pending",
                    "attempts": entry["attempts"],
                    "httpStatus": 409,
                    "error": {
                        "code": "source_paused",
                        "message": "source is paused in AIHOT; batch kept in queue",
                    },
                }
                stop_reason = "paused"
                break

            if status in (400, 413, 422):
                failed_batches += 1
                queue["batches"] = [
                    item for item in queue["batches"] if item["id"] != batch_id
                ]
                _save_queue(queue)
                reports[batch_id] = {
                    "id": batch_id,
                    "itemCount": len(entry["items"]),
                    "state": "failed",
                    "attempts": entry["attempts"],
                    "httpStatus": status,
                    "error": {
                        "code": "rejected",
                        "message": f"AIHOT rejected the batch with HTTP {status}",
                    },
                }
                stop_reason = "rejected"
                break

            entry["lastError"] = "http_error"
            entry["updatedAt"] = _now()
            _save_queue(queue)
            reports[batch_id] = {
                "id": batch_id,
                "itemCount": len(entry["items"]),
                "state": "pending",
                "attempts": entry["attempts"],
                "httpStatus": status,
                "error": {
                    "code": "http_error",
                    "message": f"unexpected HTTP {status}; batch kept in queue",
                },
            }
            stop_reason = "http_error"
            break

    _save_queue(queue)
    pending_batches = [
        entry for entry in queue["batches"] if entry["state"] == "pending"
    ]
    unknown_batches = [
        entry for entry in queue["batches"] if entry["state"] == "unknown"
    ]
    for entry in pending_batches:
        reports.setdefault(
            entry["id"],
            {
                "id": entry["id"],
                "itemCount": len(entry["items"]),
                "state": "pending",
                "attempts": entry["attempts"],
                "error": {
                    "code": entry.get("lastError") or "pending",
                    "message": "queued; not sent in this run",
                },
            },
        )
    ordered_reports = []
    for entry_id in [*input_ids, *[b["id"] for b in pending_batches]]:
        report = reports.get(entry_id)
        if report is not None and report not in ordered_reports:
            ordered_reports.append(report)
    for report in reports.values():
        if report not in ordered_reports:
            ordered_reports.append(report)

    pending_left = len(pending_batches)
    unknown_left = len(unknown_batches)
    if succeeded_batches > 0:
        status = (
            "partial"
            if (pending_left or unknown_left or failed_batches)
            else "succeeded"
        )
    elif stop_reason == "unknown":
        status = "unknown"
    elif stop_reason == "rate_limited" or retry_after_seconds is not None:
        status = "rate_limited"
    elif failed_batches and not pending_left:
        status = "failed"
    elif pending_left:
        status = "pending"
    elif unknown_left:
        status = "unknown"
    else:
        status = "failed"

    result = {
        "status": status,
        "dryRun": False,
        "sourceId": SOURCE_ID,
        "sourceName": SOURCE_NAME,
        "batches": ordered_reports,
        "summary": {
            "totalItems": len(mapped),
            "batchCount": len(batches),
            "requestsAttempted": requests_sent,
            "created": created_total,
            "succeededBatches": succeeded_batches,
            "failedBatches": failed_batches,
            "pendingBatches": pending_left,
            "unknownBatches": unknown_left,
        },
        "queue": {
            "pendingBatches": pending_left,
            "pendingItems": sum(len(entry["items"]) for entry in pending_batches),
            "unknownBatches": unknown_left,
            "unknownItems": sum(len(entry["items"]) for entry in unknown_batches),
        },
        "unknown": [
            {
                "id": entry["id"],
                "itemCount": len(entry["items"]),
                "attempts": entry["attempts"],
                "lastError": entry.get("lastError"),
            }
            for entry in unknown_batches
        ],
    }
    if retry_after_seconds is not None:
        result["retryAfterSeconds"] = retry_after_seconds
    if stop_reason is not None:
        result["stoppedReason"] = stop_reason
    return result
