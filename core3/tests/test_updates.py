import ast
import io
from contextlib import closing
import json
import sqlite3
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import update_manager as updater


class Updates(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.target = self.base / "installed"
        self.files = {
            "VERSION": b"3.1.0\n", "team/server.py": b"VERSION = '3.1.0'\n",
            "web/index.html": b"new web", "local-core/VERSION": b"2.2.0\n",
            "local-core/scripts/core_api.py": b"VERSION = '2.2.0'\n",
            "local-core/workspace-ui/index.html": b"new local",
            "local-core/mcp/general.py": b"ROOT = r'__PAYESTA_ROOT__'\n",
            "local-core/models/models.ini": b"new defaults",
        }
        self.manifest = {"version": "3.1.0", "files": {name: updater.digest(value) for name, value in self.files.items()}}
        self.files["MANIFEST.json"] = json.dumps(self.manifest).encode()

    def put(self, root, name, content):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def old_legacy(self, root):
        for name, content in {"VERSION": b"2.1.1\n", "mcp/general.py": b"old core", "scripts/old.py": b"old script",
                              "models/models.ini": b"custom model", "models/test.gguf": b"weights",
                              "installation.json": b"custom install", ".venv-mcp1/marker": b"venv",
                              "opencode.json": b"custom config"}.items():
            self.put(root, name, content)
        return self.database(root)

    def database(self, root):
        path = root / "data" / "core.sqlite"
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as database, database:
            database.execute("CREATE TABLE messages(text)")
            database.execute("INSERT INTO messages VALUES ('old message')")
        return path

    def archive(self, kind):
        path = self.base / ("package.zip" if kind == "zip" else "package.tar.gz")
        if kind == "zip":
            with zipfile.ZipFile(path, "w") as archive:
                for name, value in self.files.items():
                    archive.writestr("paiesta-3.1.0/" + name, value)
        else:
            with tarfile.open(path, "w:gz") as archive:
                for name, value in self.files.items():
                    info = tarfile.TarInfo("paiesta-3.1.0/" + name)
                    info.size = len(value)
                    archive.addfile(info, io.BytesIO(value))
        return path

    def test_legacy_source_install_and_rollback(self):
        root = self.target / "payload/core"
        db = self.old_legacy(root)
        before = db.read_bytes()
        plan = updater.plan(self.target, self.manifest, self.files)[2]
        self.assertEqual(plan["edition"], "legacy")
        self.assertFalse((root / updater.STATE).exists())
        result = updater.apply(self.target, self.manifest, self.files)
        self.assertEqual(updater.current_version(root), "3.1.0")
        self.assertEqual(ast.literal_eval(ast.parse((root / "mcp/general.py").read_text()).body[0].value), str(root))
        self.assertEqual((root / "models/models.ini").read_bytes(), b"custom model")
        self.assertEqual((root / "models/test.gguf").read_bytes(), b"weights")
        self.assertEqual((root / ".venv-mcp1/marker").read_bytes(), b"venv")
        self.assertEqual((root / "installation.json").read_bytes(), b"custom install")
        self.assertEqual((root / "opencode.json").read_bytes(), b"custom config")
        self.assertEqual((root / "collaboration/local-core/models/models.ini").read_bytes(), b"new defaults")
        self.assertEqual(db.read_bytes(), before)
        self.assertIn("data/core.sqlite", result["snapshots"])
        updater.rollback(self.target)
        self.assertEqual((root / "mcp/general.py").read_bytes(), b"old core")
        self.assertEqual(updater.current_version(root), "2.1.1")
        self.assertEqual(db.read_bytes(), before)

    def test_portable_full_source_upgrade(self):
        self.put(self.target, "VERSION", b"3.0.0\n")
        self.put(self.target, "team/server.py", b"old server")
        self.put(self.target, "local-core/models/models.ini", b"custom model")
        database_path = self.database(self.target)
        extracted = self.base / "extracted"
        for name, value in self.files.items():
            self.put(extracted, name, value)
        self.put(extracted, "data/private.txt", b"not part of release")
        manifest, files = updater.package_files(extracted, updater.digest(self.files["MANIFEST.json"]))
        updater.apply(self.target, manifest, files)
        self.assertFalse((self.target / "data/private.txt").exists())
        self.assertEqual((self.target / "local-core/models/models.ini").read_bytes(), b"custom model")
        with closing(sqlite3.connect(database_path)) as database, database:
            database.execute("INSERT INTO messages VALUES ('new message')")
        updater.rollback(self.target)
        with closing(sqlite3.connect(database_path)) as database:
            self.assertEqual(database.execute("SELECT text FROM messages").fetchall(), [("old message",), ("new message",)])

    def test_both_archive_formats_and_fresh_install(self):
        for kind in ("zip", "tar"):
            with self.subTest(kind=kind):
                path = self.archive(kind)
                manifest, files = updater.package_files(path, updater.digest(path.read_bytes()))
                root = self.base / kind
                updater.apply(root, manifest, files)
                self.assertEqual((root / "web/index.html").read_bytes(), b"new web")
                updater.rollback(root)
                self.assertFalse((root / "VERSION").exists())
                self.assertEqual(updater.identify(root)[1], "new")
                with self.assertRaisesRegex(ValueError, "digest mismatch"):
                    updater.package_files(path, "0" * 64)

    def test_failed_install_recovers_previous_files(self):
        self.old_legacy(self.target)
        original = updater.atomic_write
        def fail_once(path, content, mode=None):
            if path == self.target / "mcp/general.py" and b"ROOT" in content:
                raise OSError("simulated write failure")
            return original(path, content, mode)
        with patch.object(updater, "atomic_write", side_effect=fail_once):
            with self.assertRaisesRegex(OSError, "simulated"):
                updater.apply(self.target, self.manifest, self.files)
        self.assertEqual(updater.current_version(self.target), "2.1.1")
        self.assertEqual((self.target / "mcp/general.py").read_bytes(), b"old core")
        self.assertFalse((self.target / updater.STATE / "pending.json").exists())

    def test_running_service_blocks_install(self):
        self.old_legacy(self.target)
        with updater.lock_file(self.target / "data/core.lock"):
            with self.assertRaisesRegex(ValueError, "running"):
                updater.apply(self.target, self.manifest, self.files)

    def test_signed_index(self):
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
            from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        except ImportError:
            self.skipTest("cryptography is optional")
        key = Ed25519PrivateKey.generate()
        payload = json.dumps({"version": "3.1.0", "channel": "stable"}).encode()
        index = self.put(self.base, "index.json", payload)
        signature = self.put(self.base, "index.sig", key.sign(payload))
        public = self.put(self.base, "public.pem", key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
        self.assertEqual(updater.trust_index(index, signature, public)["version"], "3.1.0")
        index.write_bytes(payload + b" ")
        with self.assertRaisesRegex(ValueError, "signature is invalid"):
            updater.trust_index(index, signature, public)
