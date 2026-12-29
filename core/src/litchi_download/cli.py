"""CLI adapter over the unified core."""

import argparse
import json
import re
import sys

from . import __version__, aihot, mcp_server, operations, rest_server
from .cookies import SUPPORTED_BROWSERS
from .douyin import normalize_douyin_url
from .downloader import download

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_MAX_STDIN_CHARS = 1_000_000


def _read_aihot_items(stream) -> list:
    raw = stream.read(_MAX_STDIN_CHARS + 1)
    if len(raw) > _MAX_STDIN_CHARS:
        raise aihot.AihotError("invalid_items", "stdin JSON is too large")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise aihot.AihotError(
            "invalid_items", "stdin must be valid JSON (items array or {items: [...]})"
        ) from exc
    if isinstance(data, dict):
        if set(data) != {"items"}:
            raise aihot.AihotError(
                "invalid_items", "JSON object input must contain only the items field"
            )
        data = data["items"]
    if not isinstance(data, list):
        raise aihot.AihotError("invalid_items", "items must be a JSON array")
    return data


def _fail(code: str, exc: Exception, message: str | None = None) -> int:
    if message is None:
        message = _ANSI.sub("", str(exc)).strip()
    error = {"ok": False, "error": {"code": code, "message": message}}
    print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="litchi-download")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version")
    sub.add_parser("capabilities")
    sub.add_parser("health")
    platforms_parser = sub.add_parser("platforms")
    platforms_parser.add_argument("--json", action="store_true", help="emit JSON")
    normalize_parser = sub.add_parser("normalize")
    normalize_parser.add_argument("input")
    formats_parser = sub.add_parser("formats")
    formats_parser.add_argument("url")
    resolve_parser = sub.add_parser("resolve")
    resolve_parser.add_argument("url")
    download_parser = sub.add_parser("download")
    download_parser.add_argument("url")
    download_parser.add_argument("--output", "-o", required=True)
    download_parser.add_argument("--format", default="bestvideo*+bestaudio/best")
    download_parser.add_argument("--merge-output-format", default="mp4")
    download_parser.add_argument("--ffmpeg-location")
    for target in (formats_parser, resolve_parser, download_parser):
        target.add_argument(
            "--cookies-from-browser",
            metavar="BROWSER",
            help=(
                "explicit local browser cookie source (one of: "
                + ", ".join(SUPPORTED_BROWSERS)
                + "); never auto-detected"
            ),
        )
        target.add_argument(
            "--cookies-file",
            metavar="PATH",
            help=(
                "explicit user-selected Netscape cookie file; read only, never "
                "saved or written to task output"
            ),
        )
    sniff_parser = sub.add_parser("sniff")
    sniff_sub = sniff_parser.add_subparsers(dest="sniff_command", required=True)
    sniff_start = sniff_sub.add_parser("start")
    sniff_start.add_argument("--upstream", required=True)
    sniff_start.add_argument("--capture-binary")
    sniff_sub.add_parser("list")
    sniff_sub.add_parser("stop")
    sniff_download = sniff_sub.add_parser("download")
    sniff_download.add_argument("resource_id")
    sniff_download.add_argument("--output", "-o", required=True)
    aihot_parser = sub.add_parser("aihot")
    aihot_sub = aihot_parser.add_subparsers(dest="aihot_command", required=True)
    aihot_push = aihot_sub.add_parser("push")
    aihot_push.add_argument("--dry-run", action="store_true")
    aihot_push.add_argument("--send", action="store_true")
    aihot_push.add_argument("--json", action="store_true")
    mcp_parser = sub.add_parser("mcp")
    mcp_parser.add_argument("--output-dir")
    mcp_parser.add_argument("--allow-network", action="store_true")
    serve_parser = sub.add_parser("serve")
    serve_parser.add_argument("--enable", action="store_true")
    serve_parser.add_argument("--port", type=int)
    serve_parser.add_argument("--output-dir")
    serve_parser.add_argument("--allow-network", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "version":
        print(__version__)
        return 0
    if args.command == "capabilities":
        print(json.dumps(operations.capabilities(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "health":
        print(json.dumps(operations.health(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "platforms":
        payload = operations.platform_matrix()
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            for item in payload["platforms"]:
                probe = item["probe"]
                print(
                    f"{item['id']}\t{item['region']}\tytdlp={item['ytdlp']['support']}"
                    f"\tprobe={probe.get('outcome')}"
                )
        return 0
    if args.command == "normalize":
        try:
            result = normalize_douyin_url(args.input)
        except Exception as exc:  # noqa: BLE001 - CLI boundary converts library errors to JSON
            return _fail("normalize_failed", exc)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "formats":
        try:
            result = operations.list_formats(
                args.url,
                cookies_from_browser=args.cookies_from_browser,
                cookies_file=args.cookies_file,
            )
        except Exception as exc:  # noqa: BLE001 - CLI boundary converts library errors to JSON
            cookie_selected = bool(args.cookies_from_browser or args.cookies_file)
            code, message = operations.error_payload(
                exc, cookie_source_selected=cookie_selected
            )
            return _fail(
                code if code != "operation_failed" else "formats_failed",
                exc,
                message,
            )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "resolve":
        try:
            metadata = operations.resolve_url(
                args.url,
                cookies_from_browser=args.cookies_from_browser,
                cookies_file=args.cookies_file,
            )
        except Exception as exc:  # noqa: BLE001 - CLI boundary converts library errors to JSON
            cookie_selected = bool(args.cookies_from_browser or args.cookies_file)
            code, message = operations.error_payload(
                exc, cookie_source_selected=cookie_selected
            )
            return _fail(code, exc, message)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0
    if args.command == "sniff":
        try:
            if args.sniff_command == "start":
                result = operations.sniff_start(args.upstream)
            elif args.sniff_command == "list":
                result = operations.sniff_list()
            elif args.sniff_command == "stop":
                result = operations.sniff_stop()
            else:
                from . import sniff as sniff_client

                manifest, _ = sniff_client.download_resource(
                    args.resource_id, args.output
                )
                result = manifest
        except Exception as exc:  # noqa: BLE001 - CLI boundary converts library errors to JSON
            return _fail("sniff_failed", exc)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "aihot":
        try:
            if args.dry_run and args.send:
                raise aihot.AihotError(
                    "invalid_arguments", "--dry-run and --send cannot be combined"
                )
            items = _read_aihot_items(sys.stdin)
            result = operations.aihot_push(items, dry_run=not args.send)
        except Exception as exc:  # noqa: BLE001 - CLI boundary converts library errors to JSON
            code, _ = operations.error_payload(exc)
            return _fail(code if code != "operation_failed" else "aihot_failed", exc)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] in {"dry_run", "succeeded"} else 1
    if args.command == "mcp":
        return mcp_server.serve_stdio(args.output_dir, allow_network=args.allow_network)
    if args.command == "serve":
        return rest_server.run(
            args.enable, args.port, args.output_dir, allow_network=args.allow_network
        )
    try:
        manifest, _ = download(
            args.url,
            args.output,
            format_selector=args.format,
            merge_output_format=args.merge_output_format,
            ffmpeg_location=args.ffmpeg_location,
            cookies_from_browser=args.cookies_from_browser,
            cookies_file=args.cookies_file,
        )
    except Exception as exc:  # noqa: BLE001 - CLI boundary converts library errors to JSON
        cookie_selected = bool(args.cookies_from_browser or args.cookies_file)
        code, message = operations.error_payload(
            exc, cookie_source_selected=cookie_selected
        )
        return _fail(code, exc, message)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
