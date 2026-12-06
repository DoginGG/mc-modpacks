import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from pack_inspection import inspect_pack, changelog, changes_summary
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
        return inspect_pack(path)

    def test_inspection_and_changelog(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pack.zip"
            old = self.pack(p, {"a.jar": jar("alpha", "1"), "b.jar": jar("beta", "1")})
            new = self.pack(p, {"renamed.jar": jar("alpha", "2"), "c.jar": jar("gamma", "1")})
            notes = changelog(old, new)
            self.assertIn("Dodane mody (1)", notes)
            self.assertIn("Usunięte mody (1)", notes)
            self.assertIn("Zaktualizowane mody (1)", notes)
            self.assertIn("alpha (1) → alpha (2)", notes)
            for files in ({"broken.jar": b"bad"}, {"a.jar": jar("alpha", "1"), "b.jar": jar("alpha", "2")}, {"not-a-jar.txt": b"bad"}):
                with self.assertRaises(ValueError):
                    self.pack(p, files)

    def test_flat_and_wrapped_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pack.zip"
            for prefix, root in (("", "."), ("mods/", "mods"), ("modpack/", "modpack")):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr(prefix + "a.jar", jar("alpha", "1"))
                    z.writestr(prefix + "b.jar", jar("beta", "1"))
                info = inspect_pack(p)
                self.assertEqual(info["root"], root)
                self.assertEqual(len(info["mods"]), 2)
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("a.jar", jar("alpha", "1"))
                z.writestr("mods/b.jar", jar("beta", "1"))
            with self.assertRaises(ValueError):
                inspect_pack(p)

    def test_compatibility_is_not_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pack.zip"
            info = self.pack(p, {"jei.jar": jar("jei", "1", "[1.21, 1.21.1)"), "new.jar": jar("new", "2", "[1.20.1]")})
            self.assertEqual(len(info["mods"]), 2)
            self.assertEqual(info["warnings"], [])

    def test_discord(self):
        result = {"version": "1.1.8", "previous": "1.1.7", "size": 1024,
                  "mc_version": "1.21.1", "loader_version": "21.1.249",
                  "summary": {"before": 75, "after": 76, "added": ["Alpha"], "changed": [], "removed": []},
                  "url": "https://github.com/example", "rollback": ""}
        self.assertIsNone(payload("success", "publish", None, "url"))
        embed = payload("success", "publish", result, "url")["embeds"][0]
        self.assertIn("1.1.8", embed["title"])
        self.assertIn("Minecraft", embed["description"])
        self.assertIn("Dodane mody (+1)", embed["fields"][0]["name"])
        self.assertIn("Alpha", embed["fields"][0]["value"])
        self.assertTrue(embed["fields"][3]["inline"])
        self.assertIn("Aktualizacja dostępna", embed["fields"][-1]["value"])
        self.assertIn("błąd", payload("failure", "publish", None, "url")["embeds"][0]["title"])
        preview = payload("success", "discord-test", None, "url")
        self.assertEqual(preview["allowed_mentions"], {"parse": []})
        self.assertIn("Podgląd testowy", preview["embeds"][0]["description"])
        self.assertNotIn("Aktualizacja dostępna", preview["embeds"][0]["fields"][-1]["value"])
        result["summary"]["added"] = ["x"*200 for _ in range(50)]
        fields = payload("success", "publish", result, "url")["embeds"][0]["fields"]
        self.assertLessEqual(len(fields[0]["value"]), 1024)
        self.assertIn("pełna lista", fields[0]["value"])
