import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from pack_inspection import inspect_pack, changelog

REPO = "DoginGG/mc-modpacks"
PACK = "neoforge-survival"
UPLOAD = "upload-neoforge-survival"
INDEX = Path("index.json")
STATE = Path("automation/publisher-state.json")

def gh(*args):
    return subprocess.check_output(["gh", *args], text=True).strip()

def git(*args):
    subprocess.run(["git", *args], check=True)

def releases():
    return json.loads(gh("api", "--paginate", "--slurp",
        f"repos/{REPO}/releases?per_page=100"))

def find_release(tag):
    return next((r for page in releases() for r in page if r["tag_name"] == tag), None)

def next_version(version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid version")
    a,b,c = map(int, version.split("."))
    return f"{a}.{b}.{c+1}"

def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def validate(path):
    with zipfile.ZipFile(path) as z:
        files = [x for x in z.infolist() if not x.is_dir()]
        if not files:
            raise ValueError("Empty ZIP")
        for x in z.infolist():
            p = PurePosixPath(x.filename.replace(chr(92), "/"))
            if p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", str(p)):
                raise ValueError("Unsafe ZIP path")
        if z.testzip() is not None:
            raise ValueError("Corrupt ZIP")

def get_pack(data):
    matches = [p for p in data["packs"] if p["id"] == PACK]
    if len(matches) != 1:
        raise ValueError("Expected exactly one pack")
    return matches[0]

def update_index(data, version):
    p = get_pack(data)
    p["latest"] = version
    p["zip_url"] = f"https://github.com/{REPO}/releases/download/{PACK}-{version}/{PACK}-{version}.zip"

def select_zip(assets):
    matches = [a for a in assets if a["name"].lower().endswith(".zip") and a["state"] == "uploaded"]
    if len(matches) > 1:
        raise ValueError("Multiple ZIP assets; leave exactly one ZIP in UPLOAD")
    return matches[0] if matches else None

def setup():
    r = find_release(UPLOAD)
    if r:
        if not r["draft"]:
            raise ValueError("Upload release must remain a draft")
        return
    gh("release", "create", UPLOAD, "--repo", REPO, "--draft", "--target", "main",
       "--title", "UPLOAD - NeoForge Survival", "--notes",
       "Keep as draft. Upload one ZIP (any filename) and save draft. ZIP is removed automatically after successful publication or duplicate verification.")

def download(asset, path):
    with open(path, "wb") as f:
        subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
            f"repos/{REPO}/releases/assets/{asset['id']}"], stdout=f, check=True)

def cleanup_upload(mode, draft_id, asset):
    if mode != "publish":
        print("Dry run: upload retained")
        return
    current = find_release(UPLOAD)
    if not current or not current["draft"] or current["id"] != draft_id:
        raise ValueError("Upload draft changed; refusing cleanup")
    matches = [a for a in current["assets"] if a["id"] == asset["id"]]
    if not matches:
        print("Upload asset already removed")
        return
    if len(matches) != 1 or matches[0]["name"] != asset["name"] or matches[0]["state"] != "uploaded":
        raise ValueError("Upload asset changed; refusing cleanup")
    gh("api", "--method", "DELETE", f"repos/{REPO}/releases/assets/{asset['id']}")
    print("Removed processed upload:", asset["name"])

def report_result(result):
    path = os.environ.get("PUBLISH_RESULT")
    if path:
        Path(path).write_text(json.dumps(result, ensure_ascii=False))

def rollback_asset(version, current):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid rollback version")
    if tuple(map(int, version.split("."))) >= tuple(map(int, current.split("."))):
        raise ValueError("Rollback must target an older version")
    tag = f"{PACK}-{version}"
    release = find_release(tag)
    if not release or release["draft"]:
        raise ValueError("Rollback release not found or not published")
    assets = [a for a in release["assets"] if a["name"] == tag + ".zip" and a["state"] == "uploaded"]
    if len(assets) != 1:
        raise ValueError("Rollback ZIP missing")
    return assets[0]

def main(mode, rollback_version="", server_ready=False):
    if mode == "setup":
        setup()
        return
    if mode not in ("test", "publish", "rollback"):
        raise ValueError("Unknown mode")
    data = json.loads(INDEX.read_text())
    pack = get_pack(data)
    r = find_release(UPLOAD)
    if r and not r["draft"]:
        raise ValueError("Upload release must remain a draft")
    upload = select_zip(r["assets"]) if r else None
    if mode == "rollback":
        if not server_ready:
            raise ValueError("Confirm that the Minecraft server is ready for the older pack")
        if upload:
            raise ValueError("Pending UPLOAD ZIP; clear it before rollback")
        asset = rollback_asset(rollback_version, pack["latest"])
    else:
        if not r:
            print("No upload draft. Run setup first.")
            return
        print("Upload assets:", [(a["name"], a["state"]) for a in r["assets"]])
        asset = upload
        if asset is None:
            print("No ZIP uploaded")
            return
    print("Selected ZIP:", asset["name"])
    version = next_version(pack["latest"])
    tag = f"{PACK}-{version}"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / (tag + ".zip")
        download(asset, path)
        validate(path)
        sha = digest(path)
        current_tag = f"{PACK}-{pack['latest']}"
        expected_url = f"https://github.com/{REPO}/releases/download/{current_tag}/{current_tag}.zip"
        if pack["zip_url"] != expected_url:
            raise ValueError("Current index URL differs from expected release")
        old = find_release(current_tag)
        if not old or old["draft"]:
            raise ValueError("Cannot verify current release")
        old_assets = [a for a in old["assets"] if a["name"] == current_tag + ".zip" and a["state"] == "uploaded"]
        if len(old_assets) != 1:
            raise ValueError("Cannot verify current ZIP")
        previous = Path(tmp) / "previous.zip"
        download(old_assets[0], previous)
        if digest(previous) == sha:
            print("Identical to current ZIP; no publication")
            if mode != "rollback":
                cleanup_upload(mode, r["id"], asset)
            return
        old_info = inspect_pack(previous, pack.get("mc_version", ""), pack.get("loader_version", ""), baseline=True)
        new_info = inspect_pack(path, pack.get("mc_version", ""), pack.get("loader_version", ""), previous=old_info, baseline=(mode == "rollback"))
        if old_info["root"] != new_info["root"]:
            raise ValueError(f"Mods directory changed: {old_info['root']} → {new_info['root']}")
        changes = changelog(old_info, new_info)
        print(changes)
        for warning in new_info["warnings"]:
            print("WARNING:", warning)
        previous.unlink()
        print(f"Validated {asset['size']} bytes; next version {version}; SHA256 {sha}")
        if mode == "test":
            print("Dry run: no changes")
            return
        existing = find_release(tag)
        marker = f"SHA256: {sha}"
        notes = marker + "\n\n" + (f"Rollback from {pack['latest']} to contents of {rollback_version}\n\n" if mode == "rollback" else "") + changes
        if len(notes) > 110000:
            notes = notes[:109900] + "\n\nChangelog truncated; see Actions logs."
        notes_file = Path(tmp) / "notes.md"
        notes_file.write_text(notes, encoding="utf-8")
        if existing:
            if marker not in (existing.get("body") or ""):
                raise ValueError("Release tag already exists with different content")
            if existing["draft"]:
                raise ValueError("Existing target release is draft; inspect manually")
            published = existing
        else:
            gh("release", "create", tag, str(path), "--repo", REPO, "--target", "main",
               "--title", f"NeoForge Survival {version}", "--notes-file", str(notes_file), "--latest=false")
            published = find_release(tag)
        if not published or published["draft"]:
            raise ValueError("Publication not verified")
        matches = [a for a in published["assets"] if a["name"] == path.name and a["state"] == "uploaded"]
        if len(matches) != 1:
            raise ValueError("Published asset missing")
        check = Path(tmp) / "published.zip"
        download(matches[0], check)
        if digest(check) != sha:
            raise ValueError("Published ZIP hash mismatch")
        update_index(data, version)
        INDEX.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        STATE.write_text(json.dumps({"asset_id": asset["id"], "sha256": sha, "version": version}, indent=2) + "\n")
        git("config", "user.name", "github-actions[bot]")
        git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
        git("add", str(INDEX), str(STATE))
        git("commit", "-m", f"Publish {tag}")
        git("push", "origin", "HEAD:main")
        git("fetch", "origin", "main")
        remote = json.loads(subprocess.check_output(["git", "show", "FETCH_HEAD:index.json"], text=True))
        if get_pack(remote) != get_pack(data):
            raise ValueError("Remote index differs from published index; upload retained")
        report_result({"version": version, "previous": current_tag.removeprefix(PACK + "-"), "size": asset["size"], "changes": changes[:5000], "rollback": rollback_version if mode == "rollback" else "", "url": f"https://github.com/{REPO}/releases/tag/{tag}"})
        if mode == "publish":
            cleanup_upload(mode, r["id"], asset)

if __name__ == "__main__":
    main(sys.argv[1], os.environ.get("ROLLBACK_VERSION", ""), os.environ.get("SERVER_READY", "").lower() == "true")
