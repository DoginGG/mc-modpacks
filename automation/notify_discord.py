import json
import os
import re
import sys
import urllib.request
from pathlib import Path

def section_value(items, limit=900):
    if not items:
        return "—"
    lines = []
    for item in items:
        line = "• " + item
        if len("\n".join(lines + [line])) > limit:
            break
        lines.append(line)
    remaining = len(items) - len(lines)
    if remaining:
        lines.append(f"*… i jeszcze {remaining} — pełna lista w GitHub Release*")
    return "\n".join(lines)

def release_embed(result, run_url, preview=False):
    summary = result["summary"]
    size = f"{result['size'] / 1024**2:.1f}".replace(".", ",") + " MiB"
    description = f"Minecraft **{result['mc_version']}** • NeoForge **{result['loader_version']}**"
    if preview:
        description = "🧪 **Podgląd testowy — nie opublikowano aktualizacji**\n\n" + description
    if result.get("rollback"):
        description += f"\n↩️ Przywrócono zawartość wersji **{result['rollback']}**"
    fields = []
    for emoji, label, key in (("🟢", "Dodane mody", "added"), ("🔵", "Zaktualizowane mody", "changed"), ("🔴", "Usunięte mody", "removed")):
        items = summary[key]
        count = f"+{len(items)}" if key == "added" and items else str(len(items))
        fields.append({"name": f"{emoji} {label} ({count})", "value": section_value(items), "inline": False})
    fields.extend([
        {"name": "Rozmiar paczki", "value": f"**{size}**", "inline": True},
        {"name": "Poprzednia wersja", "value": f"**{result['previous']}**", "inline": True},
        {"name": "Liczba modów (ID)", "value": f"**{summary['before']} → {summary['after']}**", "inline": True},
        {"name": "━━━━━━━━━━━━━━━━━━━━", "value": ("🧪 Wiadomość przykładowa" if preview else "✅ **Aktualizacja dostępna w DogingowymLauncherze**") + f"\n[GitHub Release]({result['url']}) • [Logi GitHub Actions]({run_url})", "inline": False},
    ])
    return {"title": f"NeoForge Survival {result['version']}", "description": description,
            "color": 0x5865F2 if preview else 0x57F287, "fields": fields}

def payload(status, mode, result, run_url):
    if mode == "discord-test":
        result = {"version": "1.1.7", "previous": "1.1.6", "size": 126972894,
                  "mc_version": "1.21.1", "loader_version": "21.1.249", "rollback": "",
                  "summary": {"before": 69, "after": 75, "added": ["Create More Recipes", "Create: Copycats+", "Create: Dragons Plus", "Create: Enchantment Industry", "Create: New Age", "Create Crafts & Additions"], "changed": [], "removed": []},
                  "url": "https://github.com/DoginGG/mc-modpacks/releases/tag/neoforge-survival-1.1.7"}
        embed = release_embed(result, run_url, preview=True)
    elif status != "success":
        description = "Sprawdź logi. Publikacja lub sprzątanie mogły nie zostać zakończone."
        if result:
            description += f"\nWersja {result['version']} została już zapisana w index.json."
        embed = {"title": "Dogingowy Update – błąd", "description": description + f"\n[Logi GitHub Actions]({run_url})", "color": 0xED4245}
    elif result:
        embed = release_embed(result, run_url)
    else:
        return None
    return {"username": "Dogingowy Update", "allowed_mentions": {"parse": []}, "embeds": [embed]}

def main():
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "")
    if not webhook:
        print("Discord webhook not configured; notification skipped.")
        if os.environ.get("MODE") == "discord-test":
            sys.exit(1)
        return
    if not re.fullmatch(r"https://(?:discord\.com|discordapp\.com)/api/webhooks/[0-9]+/[A-Za-z0-9_-]+", webhook):
        print("Invalid Discord webhook URL; notification skipped.")
        sys.exit(1)
    p = Path(os.environ["PUBLISH_RESULT"])
    result = json.loads(p.read_text()) if p.exists() else None
    message = payload(os.environ["PUBLISH_STATUS"], os.environ["MODE"], result, os.environ["RUN_URL"])
    if message is None:
        print("No publication; notification skipped.")
        return
    request = urllib.request.Request(webhook, data=json.dumps(message).encode(), headers={"Content-Type": "application/json", "User-Agent": "DogingowyUpdate/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError("Unexpected status")
        print("Discord notification sent.")
    except Exception:
        print("Discord notification failed; check webhook configuration.")
        sys.exit(1)

if __name__ == "__main__":
    main()
