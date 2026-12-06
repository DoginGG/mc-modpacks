import unittest
import tempfile
import zipfile
from pathlib import Path
from publish_modpack import next_version, validate, update_index, select_zip

class PublisherTests(unittest.TestCase):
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
