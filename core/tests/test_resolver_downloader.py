import functools
import http.server
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from litchi_download.downloader import download, merge_audio_video
from litchi_download.manifest import build_manifest, sha256_file, write_manifest
from litchi_download.resolver import resolve

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise AssertionError(f"command failed: {' '.join(cmd)}\n{result.stderr}")


class ManifestGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="litchi-manifest-guard-")
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _build(self, out: Path, file: Path):
        return build_manifest(
            source={"originalUrl": "http://127.0.0.1:1/x"},
            output_dir=out,
            files=[file],
            engine={"name": "yt-dlp", "version": "test"},
            ffmpeg={"available": False, "version": None},
        )

    def test_build_manifest_rejects_case_variants(self):
        for index, name in enumerate(
            ("manifest.json", "Manifest.json", "MANIFEST.JSON", "mAnIfEsT.JsOn")
        ):
            out = self.root / f"variant-{index}"
            out.mkdir()
            media = out / name
            media.write_bytes(b"media-bytes")
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    self._build(out, media)
                self.assertEqual(media.read_bytes(), b"media-bytes")

    def test_write_manifest_rejects_case_variant_media_file(self):
        out = self.root / "write-guard"
        out.mkdir()
        media = out / "Manifest.json"
        media.write_bytes(b"media-bytes")
        with self.assertRaises(ValueError):
            write_manifest(out, {"schemaVersion": "test"})
        self.assertEqual(media.read_bytes(), b"media-bytes")

    def test_write_manifest_allows_exact_manifest_filename(self):
        out = self.root / "write-exact"
        out.mkdir()
        written = write_manifest(out, {"schemaVersion": "test"})
        self.assertEqual(written, out.resolve() / "manifest.json")
        self.assertEqual(
            json.loads(written.read_text(encoding="utf-8")), {"schemaVersion": "test"}
        )


@unittest.skipUnless(FFMPEG, "ffmpeg is required for synthetic media fixtures")
class ResolverDownloaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="litchi-p1-test-")
        cls.fixture_dir = Path(cls.tmp.name) / "media"
        cls.fixture_dir.mkdir()
        cls.clip = cls.fixture_dir / "clip.mp4"
        cls.video = cls.fixture_dir / "video.mp4"
        cls.audio = cls.fixture_dir / "audio.m4a"
        _run(
            [
                FFMPEG,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=320x240:rate=15:duration=1",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=1",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                str(cls.clip),
            ]
        )
        _run(
            [
                FFMPEG,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=160x120:rate=10:duration=1",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(cls.video),
            ]
        )
        _run(
            [
                FFMPEG,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=1",
                "-c:a",
                "aac",
                "-vn",
                str(cls.audio),
            ]
        )
        handler = functools.partial(_QuietHandler, directory=str(cls.fixture_dir))
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def test_resolve_local_fixture_metadata(self):
        url = f"{self.base_url}/clip.mp4"
        meta = resolve(url)
        schema = json.loads(
            (CONTRACTS / "metadata.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(set(meta), set(schema["properties"]))
        self.assertTrue(set(schema["required"]) <= set(meta))
        self.assertEqual(meta["schemaVersion"], "1.0")
        self.assertEqual(meta["platform"], "generic")
        self.assertEqual(meta["extractor"], "Generic")
        self.assertEqual(meta["id"], "clip")
        self.assertEqual(meta["title"], "clip")
        self.assertEqual(meta["url"], url)
        self.assertEqual(meta["originalUrl"], url)
        self.assertEqual(meta["engine"]["name"], "yt-dlp")
        self.assertTrue(meta["engine"]["version"])
        self.assertGreaterEqual(len(meta["formats"]), 1)
        format_schema = schema["properties"]["formats"]["items"]
        for fmt in meta["formats"]:
            self.assertEqual(set(fmt), set(format_schema["properties"]))

    def test_download_local_fixture_writes_manifest(self):
        url = f"{self.base_url}/clip.mp4"
        out = Path(self.tmp.name) / "out"
        manifest, manifest_path = download(url, out, ffmpeg_location=FFMPEG)
        schema = json.loads(
            (CONTRACTS / "manifest.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(set(manifest), set(schema["properties"]))
        self.assertTrue(set(schema["required"]) <= set(manifest))
        self.assertEqual(manifest_path, out.resolve() / "manifest.json")
        self.assertEqual(
            json.loads(manifest_path.read_text(encoding="utf-8")), manifest
        )
        self.assertEqual(manifest["status"], "succeeded")
        self.assertEqual(manifest["source"]["platform"], "generic")
        self.assertEqual(manifest["source"]["id"], "clip")
        self.assertEqual(manifest["source"]["originalUrl"], url)
        self.assertEqual(manifest["engine"]["name"], "yt-dlp")
        self.assertTrue(manifest["engine"]["version"])
        self.assertTrue(manifest["ffmpeg"]["available"])
        self.assertTrue(manifest["ffmpeg"]["version"])
        self.assertEqual(len(manifest["files"]), 1)
        entry = manifest["files"][0]
        self.assertEqual(
            set(entry), set(schema["properties"]["files"]["items"]["properties"])
        )
        downloaded = out.resolve() / entry["path"]
        self.assertTrue(downloaded.is_file())
        self.assertEqual(entry["sizeBytes"], downloaded.stat().st_size)
        self.assertEqual(entry["sha256"], sha256_file(downloaded))
        self.assertEqual(entry["sha256"], sha256_file(self.clip))

    def test_download_local_fixture_with_explicit_cookie_file_is_read_only(self):
        url = f"{self.base_url}/clip.mp4"
        out = Path(self.tmp.name) / "out-cookie-file"
        cookie_file = Path(self.tmp.name) / "cookies.txt"
        cookie_bytes = (
            b"# Netscape HTTP Cookie File\n"
            b"127.0.0.1\tFALSE\t/\tFALSE\t0\tprivate\tSECRET-COOKIE-VALUE\n"
        )
        cookie_file.write_bytes(cookie_bytes)
        manifest, manifest_path = download(
            url,
            out,
            ffmpeg_location=FFMPEG,
            cookies_file=str(cookie_file),
        )
        self.assertEqual(manifest["status"], "succeeded")
        self.assertEqual(cookie_file.read_bytes(), cookie_bytes)
        combined = manifest_path.read_text(encoding="utf-8") + json.dumps(manifest)
        self.assertNotIn("SECRET-COOKIE-VALUE", combined)
        self.assertNotIn(str(cookie_file), combined)

    @unittest.skipUnless(FFPROBE, "ffprobe is required to verify merged streams")
    def test_manifest_rejects_output_named_manifest_json(self):
        out = Path(self.tmp.name) / "reserved-name"
        out.mkdir()
        collision = out / "manifest.json"
        collision.write_bytes(b"not a manifest")
        with self.assertRaises(ValueError):
            build_manifest(
                source={"originalUrl": "http://127.0.0.1:1/x"},
                output_dir=out,
                files=[collision],
                engine={"name": "yt-dlp", "version": "test"},
                ffmpeg={"available": False, "version": None},
            )

    def test_merge_audio_video_with_ffmpeg(self):
        merged = Path(self.tmp.name) / "merged" / "merged.mp4"
        result = merge_audio_video(
            self.video, self.audio, merged, ffmpeg_location=FFMPEG
        )
        self.assertEqual(result, merged.resolve())
        probe = subprocess.run(
            [
                FFPROBE,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type:format=duration",
                "-of",
                "json",
                str(result),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(probe.returncode, 0, probe.stderr)
        data = json.loads(probe.stdout)
        stream_types = {stream["codec_type"] for stream in data["streams"]}
        self.assertEqual(stream_types, {"video", "audio"})
        self.assertGreater(float(data["format"]["duration"]), 0.5)


if __name__ == "__main__":
    unittest.main()
