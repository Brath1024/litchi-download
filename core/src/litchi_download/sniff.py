"""CLI-side control client for the loopback-only Go capture service (P3)."""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import secrets
import select
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from . import state as state_store
from .manifest import build_manifest, write_manifest

STATE_DIR_ENV = state_store.STATE_DIR_ENV
CAPTURE_UPSTREAM_ENV = "LITCHI_CAPTURE_UPSTREAM"
MANIFEST_NAME = "manifest.json"
BINARY_ENV = "LITCHI_CAPTURE_BIN"
STATE_FILE = "sniff-session.json"
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}
READY_TIMEOUT_S = 5.0
CONTROL_TIMEOUT_S = 5.0
STOP_TIMEOUT_S = 5.0
RESOURCE_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_CHILDREN: dict[int, subprocess.Popen] = {}


class SniffError(RuntimeError):
    pass


def _state_dir() -> Path:
    try:
        return state_store.state_dir()
    except state_store.StateError as exc:
        raise SniffError(str(exc)) from exc


def _state_path() -> Path:
    return _state_dir() / STATE_FILE


def _normalize_upstream(raw: str) -> str:
    try:
        parts = urlsplit(raw)
    except ValueError as exc:
        raise SniffError(
            "upstream must be an explicit loopback http:// origin with a port"
        ) from exc
    if parts.scheme != "http" or not parts.netloc:
        raise SniffError(
            "upstream must be an explicit loopback http:// origin with a port"
        )
    if parts.username or parts.password:
        raise SniffError("upstream must not contain credentials")
    try:
        port = parts.port
    except ValueError as exc:
        raise SniffError("upstream port is invalid") from exc
    if port is None:
        raise SniffError("upstream must include an explicit port")
    host = (parts.hostname or "").lower()
    if host not in LOOPBACK_HOSTS:
        raise SniffError(
            "upstream host must be loopback (127.0.0.1, ::1, or localhost)"
        )
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise SniffError(
            "upstream must be a loopback origin without path, query, or fragment"
        )
    return f"http://{parts.netloc.lower()}"


def _capture_binary(explicit: str | None) -> str:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env_value = os.environ.get(BINARY_ENV)
    if env_value:
        candidates.append(Path(env_value).expanduser())
    repo_root = Path(__file__).resolve().parents[3]
    candidates.append(repo_root / "capture" / "bin" / "litchi-capture")
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise SniffError(
        "litchi-capture binary not found; build it with "
        "`cd capture && go build -o bin/litchi-capture ./cmd/litchi-capture` "
        f"or set {BINARY_ENV}"
    )


def _public_session(state: dict) -> dict:
    return {key: value for key, value in state.items() if key != "token"}


def _write_state(session: dict) -> None:
    state_store.atomic_write_private(
        _state_path(), json.dumps(session, ensure_ascii=False, indent=2) + "\n"
    )


def _load_state() -> dict:
    path = _state_path()
    try:
        path.lstat()
    except FileNotFoundError:
        raise SniffError(
            "no active sniff session; run `sniff start --upstream http://127.0.0.1:<port>` first"
        ) from None
    except OSError as exc:
        raise SniffError(
            "sniff session state is unreadable; stop or remove it and start again"
        ) from exc
    try:
        session = json.loads(state_store.read_private_text(path))
    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        state_store.StateError,
    ) as exc:
        raise SniffError(
            "sniff session state is unreadable; stop or remove it and start again"
        ) from exc
    if (
        not isinstance(session, dict)
        or isinstance(session.get("controlPort"), bool)
        or not isinstance(session.get("controlPort"), int)
        or not isinstance(session.get("token"), str)
        or len(session["token"]) < 32
        or session.get("controlUrl") != f"http://127.0.0.1:{session['controlPort']}"
    ):
        raise SniffError(
            "sniff session state is incomplete; stop or remove it and start again"
        )
    return session


def _port_open(port) -> bool:
    if not isinstance(port, int) or port <= 0:
        return False
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


def _store_present(state: dict) -> bool:
    store_dir = state.get("storeDir")
    return bool(store_dir) and Path(store_dir).exists()


def _read_ready_line(proc: subprocess.Popen, timeout: float) -> str:
    fd = proc.stdout.fileno()
    buf = b""
    deadline = time.monotonic() + timeout
    while b"\n" not in buf:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise SniffError("timed out waiting for capture service ready line")
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready:
            raise SniffError("timed out waiting for capture service ready line")
        chunk = os.read(fd, 4096)
        if not chunk:
            break
        buf += chunk
        if len(buf) > 65536:
            raise SniffError("capture service ready line is too large")
    first_line = buf.decode("utf-8", "replace").splitlines()
    return first_line[0] if first_line else ""


def _child_failure(proc: subprocess.Popen) -> str:
    try:
        _, err = proc.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill()
        _, err = proc.communicate(timeout=2)
    text = err.decode("utf-8", "replace").strip()
    message = text
    try:
        payload = json.loads(text.splitlines()[-1])
        message = payload["error"]["message"]
    except (IndexError, KeyError, TypeError, json.JSONDecodeError):
        pass
    return f"capture service failed to start: {message or 'no ready line'}"


def _terminate(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)
    for stream in (proc.stdout, proc.stderr):
        if stream is not None:
            stream.close()


def start(upstream: str, capture_binary: str | None = None) -> dict:
    upstream = _normalize_upstream(upstream)
    state_path = _state_path()
    if state_path.exists():
        try:
            existing = _load_state()
        except SniffError:
            existing = None
        if existing and _port_open(existing.get("controlPort")):
            raise SniffError("a sniff session is already running; stop it first")
        state_path.unlink(missing_ok=True)

    binary = _capture_binary(capture_binary)
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env["LITCHI_CAPTURE_TOKEN"] = token
    proc = subprocess.Popen(
        [
            binary,
            "--enable",
            "--upstream",
            upstream,
            "--control-port",
            "0",
            "--data-port",
            "0",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    try:
        ready_line = _read_ready_line(proc, READY_TIMEOUT_S)
        ready = json.loads(ready_line) if ready_line else {}
        if ready.get("event") != "ready" or ready.get("service") != "litchi-capture":
            raise SniffError(_child_failure(proc))
    except Exception as exc:
        _terminate(proc)
        if isinstance(exc, SniffError):
            raise
        raise SniffError(f"capture service failed to start: {exc}") from exc

    control_port = ready["controlPort"]
    data_port = ready["dataPort"]
    state = {
        "service": ready["service"],
        "version": ready.get("version"),
        "pid": ready.get("pid"),
        "controlHost": "127.0.0.1",
        "controlPort": control_port,
        "controlUrl": f"http://127.0.0.1:{control_port}",
        "dataHost": "127.0.0.1",
        "dataPort": data_port,
        "dataUrl": f"http://127.0.0.1:{data_port}",
        "proxyUrl": f"http://127.0.0.1:{data_port}",
        "upstream": ready.get("upstream", upstream),
        "storeDir": ready.get("storeDir"),
        "token": token,
        "startedAt": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    try:
        _write_state(state)
    except (OSError, state_store.StateError, SniffError) as exc:
        _terminate(proc)
        raise SniffError(f"could not write sniff session state: {exc}") from exc
    if isinstance(state["pid"], int):
        _CHILDREN[state["pid"]] = proc
    return {"status": "running", **_public_session(state)}


def _control_request(
    state: dict, method: str, path: str, timeout: float = CONTROL_TIMEOUT_S
) -> bytes:
    req = urllib.request.Request(
        state["controlUrl"] + path,
        method=method,
        headers={"Authorization": f"Bearer {state['token']}"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        message = f"HTTP {exc.code}"
        try:
            payload = json.loads(exc.read().decode("utf-8"))
            message = payload.get("error", {}).get("message") or message
        except (OSError, json.JSONDecodeError, AttributeError):
            pass
        raise SniffError(f"capture control request failed: {message}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SniffError(
            "capture service is not reachable; the session may have stopped"
        ) from exc


def list_resources() -> dict:
    state = _load_state()
    payload = json.loads(
        _control_request(state, "GET", "/api/resources").decode("utf-8")
    )
    return {
        "session": _public_session(state),
        "resources": payload.get("resources", []),
        "stats": payload.get("stats", {}),
        "limits": payload.get("limits", {}),
    }


def _reap_child(pid) -> None:
    if not isinstance(pid, int) or pid <= 1:
        return
    try:
        os.waitpid(pid, os.WNOHANG)
    except (ChildProcessError, OSError):
        pass
    proc = _CHILDREN.pop(pid, None)
    if proc is not None:
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()
        proc.poll()


def stop() -> dict:
    state = _load_state()
    ports = {"control": state["controlPort"], "data": state.get("dataPort")}
    try:
        _control_request(state, "POST", "/api/shutdown")
    except SniffError:
        if any(
            _port_open(port)
            for port in ports.values()
            if isinstance(port, int) and port > 0
        ):
            raise
    deadline = time.monotonic() + STOP_TIMEOUT_S
    released = False
    while time.monotonic() < deadline:
        if not any(_port_open(port) for port in ports.values()) and not _store_present(
            state
        ):
            released = True
            break
        time.sleep(0.05)
    if not released:
        pid = state.get("pid")
        if isinstance(pid, int) and pid > 1:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if not any(
                _port_open(port) for port in ports.values()
            ) and not _store_present(state):
                released = True
                break
            time.sleep(0.05)
    ports_released = {name: not _port_open(port) for name, port in ports.items()}
    store_removed = not _store_present(state)
    if not released or not all(ports_released.values()) or not store_removed:
        raise SniffError(
            "capture service did not release its ports and capture store; "
            "session state kept for retry"
        )
    state_path = _state_path()
    state_path.unlink(missing_ok=True)
    _reap_child(state.get("pid"))
    return {
        "status": "stopped",
        "pid": state.get("pid"),
        "portsReleased": ports_released,
        "storeRemoved": store_removed,
        "stateRemoved": not state_path.exists(),
    }


def _safe_filename(record: dict) -> str:
    base = posixpath.basename(record.get("path") or "")
    base = base.lstrip(".")
    base = SAFE_NAME_RE.sub("_", base)[:80].strip("._")
    if not base or base in {".", ".."} or base.lower() == MANIFEST_NAME:
        base = f"{record.get('id', 'resource')}.bin"
    return base


def download_resource(resource_id: str, output_dir: str | Path) -> tuple[dict, Path]:
    if not RESOURCE_ID_RE.fullmatch(resource_id):
        raise SniffError("invalid resource id")
    state = _load_state()
    raw_record = _control_request(state, "GET", f"/api/resources/{resource_id}")
    record = json.loads(raw_record.decode("utf-8"))
    content = _control_request(state, "GET", f"/api/resources/{resource_id}/content")
    if len(content) != record.get("sizeBytes"):
        raise SniffError("captured resource size does not match service metadata")
    if hashlib.sha256(content).hexdigest() != record.get("sha256"):
        raise SniffError("captured resource failed SHA-256 verification")

    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    name = _safe_filename(record)
    target = out / name
    if target.name.lower() == MANIFEST_NAME:
        raise SniffError("captured resource name collides with manifest.json")
    target.write_bytes(content)

    source_url = state["upstream"].rstrip("/") + (record.get("path") or "")
    manifest = build_manifest(
        source={
            "originalUrl": source_url,
            "webpageUrl": source_url,
            "platform": "local-capture",
            "extractor": "litchi-capture",
            "id": record.get("id"),
            "title": name,
            "uploader": None,
            "durationSeconds": None,
            "watermark": None,
        },
        output_dir=out,
        files=[target],
        engine={
            "name": "litchi-capture",
            "version": state.get("version") or "unknown",
        },
        ffmpeg={
            "available": False,
            "version": None,
            "mergeRequested": False,
            "mergeOutputFormat": "none",
        },
    )
    manifest_path = write_manifest(out, manifest)
    return manifest, manifest_path
