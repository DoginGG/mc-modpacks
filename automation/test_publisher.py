import unittest
from unittest.mock import patch
import json
import io
import publish_modpack as publisher
import tempfile
import zipfile
from pathlib import Path
from publish_modpack import next_version, validate, update_index, select_zip

class PublisherTests(unittest.TestCase):
    def test_cleanup_guard(self):
        asset = {"id": 123, "name": "pack.zip", "state": "uploaded"}
        draft = {"id": 5, "draft": True, "assets": [asset]}
        with patch.object(publisher, "find_release", return_value=draft), patch.object(publisher, "gh") as gh:
            publisher.cleanup_upload("test", 5, asset)
            gh.assert_not_called()
            publisher.cleanup_upload("publish", 5, asset)
            gh.assert_called_once_with("api", "--method", "DELETE", "repos/DoginGG/mc-modpacks/releases/assets/123")
        for changed in (dict(draft, draft=False), dict(draft, id=6), dict(draft, assets=[dict(asset, name="changed.zip")])):
            with patch.object(publisher, "find_release", return_value=changed), patch.object(publisher, "gh") as gh:
                with self.assertRaises(ValueError):
                    publisher.cleanup_upload("publish", 5, asset)
                gh.assert_not_called()
        with patch.object(publisher, "find_release", return_value=dict(draft, assets=[dict(asset, id=124)])), patch.object(publisher, "gh") as gh:
            publisher.cleanup_upload("publish", 5, asset)
            gh.assert_not_called()

    def test_main_duplicate_and_failure(self):
        upload = {"id": 123, "name": "pack.zip", "state": "uploaded", "size": 1}
        old = {"id": 456, "name": "neoforge-survival-1.1.6.zip", "state": "uploaded"}
        draft = {"id": 5, "draft": True, "assets": [upload]}
        current = {"draft": False, "assets": [old]}
        data = {"packs": [{"id": publisher.PACK, "latest": "1.1.6", "zip_url": "https://github.com/DoginGG/mc-modpacks/releases/download/neoforge-survival-1.1.6/neoforge-survival-1.1.6.zip"}]}
        def download(asset, path):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr(zipfile.ZipInfo("mods/test.jar"), "same")
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "index.json"
            index.write_text(json.dumps(data))
            with patch.object(publisher, "INDEX", index), patch.object(publisher, "find_release", side_effect=lambda tag: draft if tag == publisher.UPLOAD else current), patch.object(publisher, "download", side_effect=download), patch.object(publisher, "gh") as gh:
                publisher.main("test")
                gh.assert_not_called()
                publisher.main("publish")
                gh.assert_called_once_with("api", "--method", "DELETE", "repos/DoginGG/mc-modpacks/releases/assets/123")
                self.assertEqual(json.loads(index.read_text()), data)
                gh.reset_mock()
                with patch.object(publisher, "validate", side_effect=ValueError("broken ZIP")):
                    with self.assertRaises(ValueError):
                        publisher.main("publish")
                gh.assert_not_called()
                with patch.object(publisher, "download", side_effect=OSError("download failed")):
                    with self.assertRaises(OSError):
                        publisher.main("publish")
                gh.assert_not_called()

    def test_publish_cleanup_only_after_remote_index(self):
        upload = {"id": 123, "name": "new.zip", "state": "uploaded", "size": 1}
        old = {"id": 456, "name": "neoforge-survival-1.1.6.zip", "state": "uploaded"}
        published = {"id": 789, "name": "neoforge-survival-1.1.7.zip", "state": "uploaded"}
        draft = {"id": 5, "draft": True, "assets": [upload]}
        current = {"draft": False, "assets": [old]}
        target = {"draft": False, "assets": [published]}
        data = {"packs": [{"id": publisher.PACK, "latest": "1.1.6", "zip_url": "https://github.com/DoginGG/mc-modpacks/releases/download/neoforge-survival-1.1.6/neoforge-survival-1.1.6.zip"}]}
        def download(asset, path):
            with zipfile.ZipFile(path, "w") as z:
                inner = io.BytesIO()
                with zipfile.ZipFile(inner, "w") as jar:
                    jar.writestr(zipfile.ZipInfo("META-INF/neoforge.mods.toml"), '[[mods]]\nmodId="test"\nversion="1"\n')
                    jar.writestr(zipfile.ZipInfo("data.txt"), "old" if asset["id"] == 456 else "new")
                z.writestr(zipfile.ZipInfo("mods/test.jar"), inner.getvalue())
        for failure in ("push", "remote", None):
            with tempfile.TemporaryDirectory() as tmp:
                index = Path(tmp) / "index.json"
                index.write_text(json.dumps(data))
                state = Path(tmp) / "state.json"
                def git(*args):
                    if failure == "push" and args[0] == "push":
                        raise RuntimeError("push failed")
                def remote(*args, **kwargs):
                    return json.dumps(data) if failure == "remote" else index.read_text()
                with patch.object(publisher, "INDEX", index), patch.object(publisher, "STATE", state), patch.object(publisher, "find_release", side_effect=[draft, current, None, target]), patch.object(publisher, "download", side_effect=download), patch.object(publisher, "gh"), patch.object(publisher, "git", side_effect=git), patch.object(publisher.subprocess, "check_output", side_effect=remote), patch.object(publisher, "cleanup_upload") as cleanup:
                    if failure:
                        with self.assertRaises((ValueError, RuntimeError)):
                            publisher.main("publish")
                        cleanup.assert_not_called()
                    else:
                        publisher.main("publish")
                        cleanup.assert_called_once_with("publish", 5, upload)
                        self.assertEqual(publisher.get_pack(json.loads(index.read_text()))["latest"], "1.1.7")

    def test_rollback_asset(self):
        asset = {"id": 123, "name": "neoforge-survival-1.1.5.zip", "state": "uploaded"}
        with patch.object(publisher, "find_release", return_value={"draft": False, "assets": [asset]}):
            self.assertEqual(publisher.rollback_asset("1.1.5", "1.1.6"), asset)
            for version in ("1.1.6", "1.2.0", "bad"):
                with self.assertRaises(ValueError):
                    publisher.rollback_asset(version, "1.1.6")

    def test_select_zip(self):
        for name in ("neoforge-survival.zip", "neoforge-survival-1.1.7.zip", "MyPack.ZIP"):
            asset = {"name": name, "state": "uploaded"}
            self.assertEqual(select_zip([asset]), asset)
        self.assertIsNone(select_zip([{"name": "notes.txt", "state": "uploaded"}]))
        self.assertIsNone(select_zip([{"name": "pack.zip", "state": "new"}]))
        with self.assertRaises(ValueError):
            select_zip([{"name": "old.zip", "state": "uploaded"}, {"name": "new.zip", "state": "uploaded"}])

    def test_version(self):
        self.assertEqual(next_version("1.1.6"), "1.1.7")
        self.assertEqual(next_version("1.1.9"), "1.1.10")
        with self.assertRaises(ValueError):
            next_version("invalid")

    def test_index(self):
        data = {"packs": [{"id": "neoforge-survival", "latest": "1.1.6", "loader_version": "21.1.249"}, {"id": "other", "latest": "2.0.0"}]}
        update_index(data, "1.1.7")
        self.assertEqual(data["packs"][0]["latest"], "1.1.7")
        self.assertTrue(data["packs"][0]["zip_url"].endswith("/neoforge-survival-1.1.7.zip"))
        self.assertEqual(data["packs"][0]["loader_version"], "21.1.249")
        self.assertEqual(data["packs"][1]["latest"], "2.0.0")

    def test_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pack.zip"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("mods/example.jar", "test")
            validate(p)
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("../bad", "test")
            with self.assertRaises(ValueError):
                validate(p)
            p.write_bytes(b"bad")
            with self.assertRaises(zipfile.BadZipFile):
                validate(p)

if __name__ == "__main__":
    unittest.main()
