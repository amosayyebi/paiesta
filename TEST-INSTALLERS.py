import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import ocr_install
import search_install
import install_core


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


class FirstUseInstallerTests(unittest.TestCase):
    def _model_folder(self, directory):
        folder = Path(directory) / "models"
        folder.mkdir()
        (folder / "tiny-Q4_K_M.gguf").write_bytes(b"GGUF" + b"\0" * 2048)
        return folder

    def test_model_source_menu_choices(self):
        with patch("builtins.input", side_effect=["3"]):
            self.assertEqual(install_core.choose_model_source("auto", None, True), ("skip", None))
        with patch("builtins.input", side_effect=["2"]):
            self.assertEqual(install_core.choose_model_source("auto", None, True), ("auto", None))
        with patch("builtins.input", side_effect=[""]):
            self.assertEqual(install_core.choose_model_source("auto", None, True), ("skip", None))

    def test_model_source_menu_use_my_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = self._model_folder(directory)
            with patch("builtins.input", side_effect=["1", str(folder)]):
                profile, source = install_core.choose_model_source("auto", None, True)
            self.assertEqual(profile, "existing")
            self.assertEqual(source, folder.resolve())

    def test_model_source_invalid_folder_reprompts(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = self._model_folder(directory)
            missing = Path(directory) / "missing"
            with patch("builtins.input", side_effect=["1", str(missing), str(folder)]):
                profile, source = install_core.choose_model_source("auto", None, True)
            self.assertEqual(profile, "existing")
            self.assertEqual(source, folder.resolve())

    def test_model_source_accepts_typed_folder_and_noninteractive(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = self._model_folder(directory)
            with patch("builtins.input", side_effect=[str(folder)]):
                self.assertEqual(install_core.choose_model_source("auto", None, True),
                                 ("existing", folder.resolve()))
        self.assertEqual(install_core.choose_model_source("auto", None, False), ("skip", None))
        self.assertEqual(install_core.choose_model_source("existing", Path("x"), True), ("existing", Path("x")))

    def test_copy_model_file_is_atomic_and_retries_partial(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.gguf"
            source.write_bytes(b"GGUF" + b"x" * 4096)
            target = root / "models" / "repo" / "source.gguf"
            install_core.copy_model_file(source, target)
            self.assertEqual(target.read_bytes(), source.read_bytes())
            self.assertFalse((target.parent / "source.gguf.partial").exists())
            target.write_bytes(b"GGUF")  # simulate an interrupted copy
            install_core.copy_model_file(source, target)
            self.assertEqual(target.read_bytes(), source.read_bytes())

    def test_optional_provision_failure_does_not_raise(self):
        ok, error = install_core.provision_optional("OCR", lambda root: None, Path("."))
        self.assertTrue(ok)
        self.assertIsNone(error)
        def failing(root):
            raise RuntimeError("missing dependency")
        ok, error = install_core.provision_optional("OCR", failing, Path("."))
        self.assertFalse(ok)
        self.assertEqual(error, "missing dependency")


class QtControlDeploymentTests(unittest.TestCase):
    def test_deploy_qt_control_copies_runtime_files_and_skips_source(self):
        with tempfile.TemporaryDirectory() as directory:
            pkg = Path(directory) / "package"
            qt = pkg / "qt-control"
            (qt / "platforms").mkdir(parents=True)
            (qt / "src" / "ui").mkdir(parents=True)
            (qt / "tests").mkdir(parents=True)
            (qt / "paiesta-control.exe").write_bytes(b"MZ")
            (qt / "Qt6Core.dll").write_bytes(b"dll")
            (qt / "platforms" / "qwindows.dll").write_bytes(b"plugin")
            (qt / "src" / "ui" / "main.cpp").write_text("int main(){}", encoding="utf-8")
            (qt / "tests" / "tst_core.cpp").write_text("// test", encoding="utf-8")
            (qt / "CMakeLists.txt").write_text("cmake", encoding="utf-8")
            root = Path(directory) / "root"
            root.mkdir()
            with patch.object(install_core, "PACKAGE", pkg):
                copied = install_core.deploy_qt_control(root)
            dest = root / "qt-control"
            self.assertTrue((dest / "paiesta-control.exe").is_file())
            self.assertTrue((dest / "Qt6Core.dll").is_file())
            self.assertTrue((dest / "platforms" / "qwindows.dll").is_file())
            self.assertFalse((dest / "src").exists())
            self.assertFalse((dest / "tests").exists())
            self.assertFalse((dest / "CMakeLists.txt").exists())
            self.assertEqual(copied, 3)

    def test_deploy_qt_control_is_a_noop_without_exe(self):
        with tempfile.TemporaryDirectory() as directory:
            pkg = Path(directory) / "package"
            pkg.mkdir()
            root = Path(directory) / "root"
            root.mkdir()
            with patch.object(install_core, "PACKAGE", pkg):
                self.assertEqual(install_core.deploy_qt_control(root), 0)
            self.assertFalse((root / "qt-control").exists())

    def test_open_control_vbs_launches_qt_control_with_root(self):
        vbs = (Path(__file__).resolve().parent / "payload" / "core" / "OPEN-CONTROL.vbs").read_text(encoding="utf-8")
        self.assertIn("qt-control\\paiesta-control.exe", vbs)
        self.assertIn("--root", vbs)
        self.assertIn("Launch-Control.ps1", vbs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
