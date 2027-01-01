"""Stdio MCP adapter over the unified core operations (no network listener)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, aihot, operations
from .operations import OperationError

SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_LINE_BYTES = 65536


def _object_schema(properties: dict, required: list[str] | None = None) -> dict:
    schema = {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
    }
    if required:
        schema["required"] = required
    return schema


_URL_PROP = {
    "type": "string",
    "minLength": 1,
    "maxLength": operations.MAX_URL_LENGTH,
    "description": "http(s) URL to resolve or download",
}

TOOLS: list[dict] = [
    {
        "name": "resolve_url",
        "description": (
            "Collect public video metadata, including Douyin share links, without "
            "downloading. Returns title, uploader, duration, statistics, thumbnail, "
            "subtitle tracks and formats. Requires --allow-network."
        ),
        "inputSchema": _object_schema(
            {
                "url": _URL_PROP,
                "includeMediaUrls": {
                    "type": "boolean",
                    "default": False,
                    "description": (
                        "Include temporary, potentially sensitive formats[].mediaUrl "
                        "for media analysis. watermark=false is a candidate, not proof."
                    ),
                },
            },
            ["url"],
        ),
    },
    {
        "name": "list_formats",
        "description": "List normalized available formats for a URL.",
        "inputSchema": _object_schema({"url": _URL_PROP}, ["url"]),
    },
    {
        "name": "download",
        "description": "Start an async download job into the server-configured output root.",
        "inputSchema": _object_schema(
            {
                "url": _URL_PROP,
                "format": {
                    "type": "string",
                    "maxLength": operations.MAX_FORMAT_LENGTH,
                    "description": "Optional yt-dlp format selector",
                },
            },
            ["url"],
        ),
    },
    {
        "name": "job_status",
        "description": "Get the status (and manifest on success) of a download job.",
        "inputSchema": _object_schema(
            {
                "jobId": {
                    "type": "string",
                    "pattern": "^[A-Za-z0-9_-]{1,64}$",
                }
            },
            ["jobId"],
        ),
    },
    {
        "name": "cancel_job",
        "description": "Request cancellation of a queued or running download job.",
        "inputSchema": _object_schema(
            {
                "jobId": {
                    "type": "string",
                    "pattern": "^[A-Za-z0-9_-]{1,64}$",
                }
            },
            ["jobId"],
        ),
    },
    {
        "name": "platform_matrix",
        "description": "Return the 15-platform capability registry and recorded probe results.",
        "inputSchema": _object_schema({}),
    },
    {
        "name": "sniff_start",
        "description": (
            "Start the loopback-only capture session for the operator-configured "
            "loopback upstream (LITCHI_CAPTURE_UPSTREAM); rejected when unconfigured."
        ),
        "inputSchema": _object_schema({}),
    },
    {
        "name": "sniff_list",
        "description": "List captured resources of the active loopback capture session.",
        "inputSchema": _object_schema({}),
    },
    {
        "name": "sniff_stop",
        "description": "Stop the loopback capture session and release ports and capture store.",
        "inputSchema": _object_schema({}),
    },
    {
        "name": "push_to_aihot",
        "description": (
            "Validate and map items (title/url/publishedAt/author) for AIHOT. "
            "MCP is dry-run only (dryRun must be true); a real push is an explicit "
            "CLI action (`aihot push --send`). Destination and sourceId/sourceName "
            "are fixed by the server and cannot be chosen by the caller."
        ),
        "inputSchema": _object_schema(
            {
                "items": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": aihot.MAX_ITEMS_PER_PUSH,
                    "items": _object_schema(
                        {
                            "title": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 500,
                            },
                            "url": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": operations.MAX_URL_LENGTH,
                            },
                            "publishedAt": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 64,
                            },
                            "author": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 200,
                            },
                        },
                        ["title", "url"],
                    ),
                },
                "dryRun": {
                    "type": "boolean",
                    "default": True,
                    "description": "Must be true; MCP is dry-run only (default true)",
                },
            },
            ["items"],
        ),
    },
    {
        "name": "health",
        "description": "Return adapter/engine capabilities and dependency versions.",
        "inputSchema": _object_schema({}),
    },
]

_TOOLS_BY_NAME = {tool["name"]: tool for tool in TOOLS}


def _response(request_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _rpc_error(request_id, code: int, message: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def _validate_object(prefix: str, value, schema: dict) -> None:
    if not isinstance(value, dict):
        label = (
            f"{prefix} must be an object" if prefix else "arguments must be an object"
        )
        raise OperationError("invalid_arguments", label)
    properties = schema.get("properties", {})
    extra = set(value) - set(properties)
    if extra:
        where = f"{prefix}: " if prefix else ""
        raise OperationError(
            "invalid_arguments",
            f"{where}unexpected argument(s): {', '.join(sorted(extra))}",
        )
    for name in schema.get("required", []):
        if name not in value:
            where = f"{prefix}: " if prefix else ""
            raise OperationError(
                "invalid_arguments", f"{where}missing argument: {name}"
            )
    for name, item in value.items():
        child = f"{prefix}.{name}" if prefix else name
        _validate_value(child, item, properties[name])


def _validate_value(name: str, value, schema: dict) -> None:
    kind = schema.get("type")
    if kind == "string":
        if not isinstance(value, str):
            raise OperationError("invalid_arguments", f"{name} must be a string")
        min_length = schema.get("minLength")
        if min_length and len(value) < min_length:
            raise OperationError("invalid_arguments", f"{name} is too short")
        max_length = schema.get("maxLength")
        if max_length and len(value) > max_length:
            raise OperationError("invalid_arguments", f"{name} is too long")
    elif kind == "boolean":
        if not isinstance(value, bool):
            raise OperationError("invalid_arguments", f"{name} must be a boolean")
    elif kind == "array":
        if not isinstance(value, list):
            raise OperationError("invalid_arguments", f"{name} must be an array")
        min_items = schema.get("minItems")
        if min_items is not None and len(value) < min_items:
            raise OperationError("invalid_arguments", f"{name} has too few items")
        max_items = schema.get("maxItems")
        if max_items is not None and len(value) > max_items:
            raise OperationError("invalid_arguments", f"{name} has too many items")
        items_schema = schema.get("items")
        if items_schema:
            for index, item in enumerate(value):
                _validate_value(f"{name}[{index}]", item, items_schema)
    elif kind == "object":
        _validate_object(name, value, schema)


def _validate_arguments(tool: dict, arguments) -> dict:
    if arguments is None:
        arguments = {}
    _validate_object("", arguments, tool["inputSchema"])
    return arguments


def _tool_error(exc: Exception) -> dict:
    code, message = operations.error_payload(exc)
    payload = {"ok": False, "error": {"code": code, "message": message}}
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "isError": True,
    }


_NETWORK_TOOLS = {"resolve_url", "list_formats", "download"}


def _call_tool(
    name: str, arguments, jobs: operations.JobManager, *, allow_network: bool = False
) -> dict:
    tool = _TOOLS_BY_NAME.get(name)
    if tool is None:
        return _tool_error(OperationError("unknown_tool", f"unknown tool: {name}"))
    try:
        args = _validate_arguments(tool, arguments)
        if name in _NETWORK_TOOLS and not allow_network:
            raise OperationError(
                "network_disabled", operations.NETWORK_DISABLED_MESSAGE
            )
        if name == "resolve_url":
            result = operations.resolve_url(
                args["url"], include_media_urls=args.get("includeMediaUrls", False)
            )
        elif name == "list_formats":
            result = operations.list_formats(args["url"])
        elif name == "download":
            result = jobs.submit_download(args["url"], args.get("format"))
        elif name == "job_status":
            result = jobs.job_status(args["jobId"])
        elif name == "cancel_job":
            result = jobs.cancel_job(args["jobId"])
        elif name == "platform_matrix":
            result = operations.platform_matrix()
        elif name == "sniff_start":
            result = operations.sniff_start_configured()
        elif name == "sniff_list":
            result = operations.sniff_list()
        elif name == "sniff_stop":
            result = operations.sniff_stop()
        elif name == "push_to_aihot":
            if args.get("dryRun", True) is not True:
                raise OperationError(
                    "aihot_dry_run_only",
                    "MCP push_to_aihot is dry-run only; use the CLI "
                    "`aihot push --send` for an explicit manual send",
                )
            result = operations.aihot_push(args["items"], dry_run=True)
        else:
            result = operations.health()
            result["mcp"]["networkEnabled"] = allow_network
    except Exception as exc:  # noqa: BLE001 - MCP boundary returns structured tool errors
        return _tool_error(exc)
    response = {
        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
        "isError": False,
    }
    if isinstance(result, dict):
        response["structuredContent"] = result
    return response


def handle_message(
    message, jobs: operations.JobManager, *, allow_network: bool = False
) -> dict | None:
    if not isinstance(message, dict):
        return _rpc_error(None, -32600, "invalid request")
    method = message.get("method")
    if not isinstance(method, str):
        return _rpc_error(None, -32600, "invalid request")
    has_id = "id" in message
    request_id = message.get("id")
    if not has_id or method.startswith("notifications/"):
        return None
    if method == "initialize":
        params = (
            message.get("params") if isinstance(message.get("params"), dict) else {}
        )
        requested = params.get("protocolVersion")
        version = (
            requested if requested in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
        )
        return _response(
            request_id,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "litchi-download", "version": __version__},
            },
        )
    if method == "ping":
        return _response(request_id, {}) if has_id else None
    if method == "tools/list":
        return _response(request_id, {"tools": TOOLS}) if has_id else None
    if method == "tools/call":
        params = message.get("params")
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return _rpc_error(request_id, -32602, "invalid params") if has_id else None
        result = _call_tool(
            params["name"],
            params.get("arguments"),
            jobs,
            allow_network=allow_network,
        )
        return _response(request_id, result) if has_id else None
    if not has_id:
        return None
    return _rpc_error(request_id, -32601, "method not found")


def serve_stdio(
    output_root: str | Path | None = None,
    *,
    allow_network: bool = False,
    stdin=None,
    stdout=None,
) -> int:
    jobs = operations.JobManager(output_root, allow_network=allow_network)
    inp = stdin if stdin is not None else sys.stdin
    out = stdout if stdout is not None else sys.stdout
    for raw in inp:
        line = raw.strip()
        if not line:
            continue
        if len(line.encode("utf-8")) > MAX_LINE_BYTES:
            reply = _rpc_error(None, -32600, "request too large")
        else:
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                reply = _rpc_error(None, -32700, "parse error")
            else:
                reply = handle_message(message, jobs, allow_network=allow_network)
        if reply is not None:
            out.write(json.dumps(reply, ensure_ascii=False) + "\n")
            out.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="litchi-download-mcp")
    parser.add_argument("--output-dir", help="server-controlled download root")
    parser.add_argument(
        "--allow-network",
        action="store_true",
        help="explicitly allow URL resolve/format/download egress (disabled by default)",
    )
    args = parser.parse_args(argv)
    try:
        return serve_stdio(args.output_dir, allow_network=args.allow_network)
    except KeyboardInterrupt:
        return 0
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
