"""Inspect modpack archives without extracting or executing mods."""
import hashlib
import io
import re
import stat
import tomllib
import zipfile
from pathlib import PurePosixPath

def inspect_pack(path):
    mods, warnings, roots, seen = {}, [], set(), set()
    with zipfile.ZipFile(path) as outer:
        for entry in outer.infolist():
            name = entry.filename.replace(chr(92), "/")
            p = PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", name):
                raise ValueError(f"Unsafe archive path: {name}")
            key = str(p).casefold()
            if key in seen:
                raise ValueError(f"Duplicate archive path: {name}")
            seen.add(key)
            if stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError(f"Symlink not allowed: {name}")
            if entry.is_dir() or p.suffix.lower() != ".jar":
                continue
            roots.add(str(p.parent))
            if entry.file_size > 512 * 1024 * 1024:
                raise ValueError(f"JAR exceeds inspection limit: {name}")
            raw = outer.read(entry)
            sha = hashlib.sha256(raw).hexdigest()
            try:
                with zipfile.ZipFile(io.BytesIO(raw)) as jar:
                    if jar.testzip() is not None:
                        raise ValueError(f"Corrupt JAR: {name}")
                    names = set(jar.namelist())
                    metadata = next((x for x in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml") if x in names), None)
                    if metadata is None:
                        warnings.append(f"{p.name}: brak metadanych NeoForge; nazwa pliku użyta w changelogu")
                        records = [{"modId": "file:" + p.name.casefold(), "displayName": p.name, "version": "unknown"}]

                    else:
                        parsed = tomllib.loads(jar.read(metadata).decode("utf-8"))
                        records = parsed.get("mods", [])

                        if not records:
                            raise ValueError(f"No mod IDs in {metadata}: {name}")
                    for record in records:
                        mid = str(record["modId"])
                        version = str(record.get("version", "unknown"))
                        if version.startswith("$"):
                            version = "unknown"
                        if mid in mods:
                            raise ValueError(f"Duplicate mod ID {mid}: {mods[mid]['file']} and {p.name}")
                        mods[mid] = {"name": str(record.get("displayName", mid)), "version": version, "file": p.name, "sha256": sha}
            except (zipfile.BadZipFile, tomllib.TOMLDecodeError, UnicodeDecodeError, KeyError) as exc:
                raise ValueError(f"Invalid JAR or metadata: {name}: {exc}") from exc
    if len(roots) != 1 or not mods:
        raise ValueError(f"Expected JARs in one directory (ZIP root or folder); found: {sorted(roots)}")
    print(f"Detected mod directory: {next(iter(roots))}; mod IDs: {len(mods)}")
    return {"root": next(iter(roots)), "mods": mods, "warnings": warnings}

def changes_summary(old, new):
    before, after = old["mods"], new["mods"]
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = sorted(k for k in before.keys() & after.keys() if before[k]["sha256"] != after[k]["sha256"])
    def safe(s):
        return " ".join(str(s).split()).replace("<", "&lt;").replace(">", "&gt;").replace("@", "@\u200b")
    def describe(m):
        version = m["version"]
        return safe(m["name"] + (f" ({version})" if version != "unknown" else ""))
    return {"before": len(before), "after": len(after),
            "added": [describe(after[k]) for k in added],
            "removed": [describe(before[k]) for k in removed],
            "changed": [f"{describe(before[k])} → {describe(after[k])}" if before[k]["version"] != after[k]["version"] else f"{describe(after[k])} — zmieniony plik JAR" for k in changed]}

def changelog(old, new):
    summary = changes_summary(old, new)
    lines = [f"Identyfikatory modów: {summary['before']} → {summary['after']}"]
    for title, key in (("Dodane mody", "added"), ("Zaktualizowane mody", "changed"), ("Usunięte mody", "removed")):
        items = summary[key]
        lines += ["", f"### {title} ({len(items)})"]
        lines += ["- " + item for item in items] or ["- Brak"]
    return "\n".join(lines)
