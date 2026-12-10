import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import ocr_install
import search_install


class InstallerTests(unittest.TestCase):
    def test_tesseract_language_listing(self):
        output = 'List of available languages in "..." (2):\neng\nfas\n'
        with patch.object(ocr_install.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=output, stderr="")):
            self.assertEqual(ocr_install._languages(Path("tesseract.exe"), Path("tessdata")), {"eng", "fas"})

    def test_native_searxng_archive_extracts_expected_installer(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zf:
            required = [
                "scripts/install.ps1", "scripts/extract-source.py", "scripts/apply-windows-patch.ps1",
                "scripts/run.ps1", "scripts/run_broker.ps1", "scripts/api-pool.ps1",
                "scripts/start.ps1", "scripts/stop.ps1", "scripts/check.ps1",
                "api_pool/app.py", "api_pool/requirements.txt", "patches/api_pool.py",
                "config/settings.example.yml", "LICENSE", "README.md",
            ]
            for name in required:
                zf.writestr("searxng-windows-test/" + name, "fixture")
            zf.writestr("searxng-windows-test/padding.txt", "x" * 2048)

        class Response(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.close()

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(search_install.urllib.request, "urlopen", return_value=Response(archive.getvalue())):
                source = search_install._download_deployment_source(Path(directory))
            self.assertTrue((source / "scripts" / "install.ps1").is_file())

    def test_searxng_settings_must_be_loopback_and_json(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "settings.yml"
            settings.write_text('server:\n  bind_address: "127.0.0.1"\n  port: 8888\nformats:\n  - html\n  - json\n', encoding="utf-8")
            search_install._validate_settings(settings)
            settings.write_text('server:\n  bind_address: "0.0.0.0"\n  port: 8888\nformats:\n  - html\n', encoding="utf-8")
            with self.assertRaises(RuntimeError):
                search_install._validate_settings(settings)

    def test_search_port_busy_probe(self):
        class FakeSocket:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
        with patch.object(search_install.socket, "create_connection", return_value=FakeSocket()):
            self.assertTrue(search_install._port_busy())
        with patch.object(search_install.socket, "create_connection", side_effect=OSError("closed")):
            self.assertFalse(search_install._port_busy())

    def test_upstream_source_url_is_pinned(self):
        with tempfile.TemporaryDirectory() as directory:
            installer = Path(directory) / "install.ps1"
            installer.write_text(search_install.UPSTREAM_MOVING_URL, encoding="utf-8")
            search_install._pin_upstream_source(installer)
            pinned = installer.read_text(encoding="utf-8-sig")
            self.assertIn(search_install.SEARXNG_SOURCE_COMMIT, pinned)
            self.assertNotIn("refs/heads/master", pinned)

    def test_zip_path_traversal_is_rejected(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("../outside.txt", "bad")
        class Response(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.close()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(search_install.urllib.request, "urlopen", return_value=Response(archive.getvalue())):
                with self.assertRaises(RuntimeError):
                    search_install._download_deployment_source(Path(directory))


if __name__ == "__main__":
    unittest.main(verbosity=2)
