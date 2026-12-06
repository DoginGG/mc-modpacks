import json
import os
import re
import sys
import urllib.request
from pathlib import Path

def payload(status, mode, result, run_url):
    if mode == "discord-test":
        title, description, color = "Dogingowy Update – test", "Webhook działa.", 0x5865F2
    elif status != "success":
        title, description, color = "Dogingowy Update – błąd", "Sprawdź logi. Publikacja lub sprzątanie mogły nie zostać zakończone.", 0xED4245
        if result:
            description += f"\nWersja {result['version']} została już zapisana w index.json."
    elif result:
        title = f"NeoForge Survival {result['version']}"
        size = result["size"] / 1024**2
        description = f"Poprzednia wersja: {result['previous']}\nRozmiar: {size:.1f} MiB\n"
        if result.get("rollback"):
            description += f"Rollback do zawartości {result['rollback']}\n"
        description += "\n" + result["changes"][:3200] + f"\n\n[GitHub Release]({result['url']})"
        color = 0x57F287
    else:
        return None
    description += f"\n[Logi GitHub Actions]({run_url})"
    return {"username": "Dogingowy Update", "allowed_mentions": {"parse": []},
            "embeds": [{"title": title, "description": description[:4096], "color": color}]}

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
