import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from pack_inspection import inspect_pack, changelog, numeric_range_contains
from notify_discord import payload

def jar(modid, version, requirement="[1.21.1,1.22)"):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("META-INF/neoforge.mods.toml", f'[[mods]]\nmodId="{modid}"\nversion="{version}"\n[[dependencies.{modid}]]\nmodId="minecraft"\ntype="required"\nversionRange="{requirement}"\n')
    return b.getvalue()

class InspectionTests(unittest.TestCase):
    def pack(self, path, files):
        with zipfile.ZipFile(path, "w") as z:
            for name, value in files.items():
                z.writestr("mods/" + name, value)
        return inspect_pack(path, "1.21.1", "21.1.249")

    def test_ranges(self):
        self.assertTrue(numeric_range_contains("[1.21.1,1.22)", "1.21.1"))
        self.assertFalse(numeric_range_contains("[1.21.1,1.22)", "1.22"))
        self.assertTrue(numeric_range_contains("[21.1.0,)", "21.1.249"))
        self.assertFalse(numeric_range_contains("[1.20.1]", "1.21.1"))
        self.assertIsNone(numeric_range_contains("anything", "1.21.1"))

    def test_inspection_and_changelog(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pack.zip"
            old = self.pack(p, {"a.jar": jar("alpha", "1"), "b.jar": jar("beta", "1")})
            new = self.pack(p, {"renamed.jar": jar("alpha", "2"), "c.jar": jar("gamma", "1")})
            notes = changelog(old, new)
            self.assertIn("Added (1)", notes)
            self.assertIn("Removed (1)", notes)
            self.assertIn("Changed (1)", notes)
            self.assertIn("alpha (1) → alpha (2)", notes)
            for files in ({"broken.jar": b"bad"}, {"a.jar": jar("alpha", "1"), "b.jar": jar("alpha", "2")}, {"bad.jar": jar("alpha", "1", "[1.20.1]")}, {"not-a-jar.txt": b"bad"}):
                with self.assertRaises(ValueError):
                    self.pack(p, files)

    def test_flat_and_wrapped_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pack.zip"
            for prefix, root in (("", "."), ("mods/", "mods"), ("modpack/", "modpack")):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr(prefix + "a.jar", jar("alpha", "1"))
                    z.writestr(prefix + "b.jar", jar("beta", "1"))
                info = inspect_pack(p, "1.21.1", "21.1.249")
                self.assertEqual(info["root"], root)
                self.assertEqual(len(info["mods"]), 2)
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("a.jar", jar("alpha", "1"))
                z.writestr("mods/b.jar", jar("beta", "1"))
            with self.assertRaises(ValueError):
                inspect_pack(p, "1.21.1", "21.1.249")

    def test_existing_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pack.zip"
            def write(raw):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("jei.jar", raw)
            raw = jar("jei", "1", "[1.21, 1.21.1)")
            write(raw)
            old = inspect_pack(p, "1.21.1", "21.1.249", baseline=True)
            self.assertTrue(old["warnings"])
            self.assertTrue(inspect_pack(p, "1.21.1", "21.1.249", previous=old)["warnings"])
            write(jar("jei", "2", "[1.21, 1.21.1)"))
            with self.assertRaises(ValueError):
                inspect_pack(p, "1.21.1", "21.1.249", previous=old)
            write(jar("new", "1", "[1.20.1]"))
            with self.assertRaises(ValueError):
                inspect_pack(p, "1.21.1", "21.1.249", previous=old)

    def test_discord(self):
        result = {"version": "1.1.7", "previous": "1.1.6", "size": 1024, "changes": "Added alpha", "url": "https://github.com/example", "rollback": ""}
        self.assertIsNone(payload("success", "publish", None, "url"))
        self.assertIn("1.1.7", payload("success", "publish", result, "url")["embeds"][0]["title"])
        self.assertIn("błąd", payload("failure", "publish", None, "url")["embeds"][0]["title"])
        self.assertEqual(payload("success", "discord-test", None, "url")["allowed_mentions"], {"parse": []})
