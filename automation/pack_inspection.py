"""Inspect modpack archives without extracting or executing mods."""
import hashlib
import io
import re
import stat
import tomllib
import zipfile
from pathlib import PurePosixPath

def numeric_range_contains(expression, actual):
    """Return True/False for simple numeric Maven ranges, None for ambiguous syntax."""
    def version(s):
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", s):
            raise ValueError
        parts = tuple(map(int, s.split(".")))
        return parts + (0,) * max(0, 8-len(parts))
    try:
        v = version(actual)
        if re.fullmatch(r"\[[0-9.]+\]", expression):
            return v == version(expression[1:-1])
        m = re.fullmatch(r"([\[(])([0-9.]*),\s*([0-9.]*)([\])])", expression)
        if not m:
            return None
        left, low, high, right = m.groups()
        return (not low or v > version(low) or (left == "[" and v == version(low))) and (not high or v < version(high) or (right == "]" and v == version(high)))
    except ValueError:
        return None

def inspect_pack(path, mc_version, loader_version, *, baseline=False, previous=None):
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
                        if "fabric.mod.json" in names or "quilt.mod.json" in names:
                            warnings.append(f"{p.name}: Fabric/Quilt metadata only; verify loader compatibility")
                        else:
                            warnings.append(f"{p.name}: no NeoForge metadata; verify manually")
                        records = [{"modId": "file:" + p.name.casefold(), "displayName": p.name, "version": "unknown"}]
                        dependencies = {}
                    else:
                        parsed = tomllib.loads(jar.read(metadata).decode("utf-8"))
                        records = parsed.get("mods", [])
                        dependencies = parsed.get("dependencies", {})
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
                        for dep in dependencies.get(mid, []):
                            dep_id = dep.get("modId")
                            actual = {"minecraft": mc_version, "neoforge": loader_version}.get(dep_id)
                            required = str(dep.get("versionRange", ""))
                            if actual and dep.get("type", "required") == "required" and dep.get("mandatory", True):
                                compatible = numeric_range_contains(required, actual)
                                if compatible is False:
                                    message = f"{mid} requires {dep_id} {required}; pack uses {actual}"
                                    unchanged = previous is not None and previous.get("mods", {}).get(mid, {}).get("sha256") == sha
                                    if baseline or unchanged:
                                        warnings.append("Existing compatibility mismatch: " + message)
                                    else:
                                        raise ValueError(message)
                                if required and compatible is None:
                                    warnings.append(f"{mid}: verify {dep_id} {required} against {actual} (range not evaluated)")
            except (zipfile.BadZipFile, tomllib.TOMLDecodeError, UnicodeDecodeError, KeyError) as exc:
                raise ValueError(f"Invalid JAR or metadata: {name}: {exc}") from exc
    if len(roots) != 1 or not mods:
        raise ValueError(f"Expected JARs in one directory (ZIP root or folder); found: {sorted(roots)}")
    print(f"Detected mod directory: {next(iter(roots))}; mod IDs: {len(mods)}")
    return {"root": next(iter(roots)), "mods": mods, "warnings": warnings}

def changelog(old, new):
    before, after = old["mods"], new["mods"]
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = sorted(k for k in before.keys() & after.keys() if before[k]["sha256"] != after[k]["sha256"])
    def describe(m):
        return f"{m['name']} ({m['version']})"
    def safe(s):
        return " ".join(str(s).split()).replace("<", "&lt;").replace(">", "&gt;").replace("@", "@\u200b")
    lines = [f"Mods: {len(before)} → {len(after)}"]
    for title, keys, render in (
        ("Added", added, lambda k: describe(after[k])),
        ("Removed", removed, lambda k: describe(before[k])),
        ("Changed", changed, lambda k: f"{describe(before[k])} → {describe(after[k])}"),
    ):
        lines += ["", f"### {title} ({len(keys)})"]
        lines += ["- " + safe(render(k)) for k in keys] or ["- None"]
    if new["warnings"]:
        lines += ["", "### Compatibility warnings (manual review)"]
        lines += ["- " + safe(w) for w in new["warnings"][:100]]
        if len(new["warnings"]) > 100:
            lines += [f"- {len(new['warnings'])-100} additional warnings in Actions logs"]
    return "\n".join(lines)
