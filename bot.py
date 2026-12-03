
import json
import os
import urllib.request
from pathlib import Path

BASE = "https://gameinfo-ams.albiononline.com/api/gameinfo"
CONFIG_FILE = Path("config.json")
STATE_FILE = Path("state.json")
WEBHOOK = os.environ["LOLKA_WEBHOOK_URL"]


def get_json(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "Albion-Lolka-Bot"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def send_message(message):
    data = json.dumps({"content": message}).encode("utf-8")
    request = urllib.request.Request(
        WEBHOOK,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        print("Lolka:", response.status)


def main():
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

    old_state = {}
    if STATE_FILE.exists():
        old_state = json.loads(STATE_FILE.read_text(encoding="utf-8"))

    new_state = dict(old_state)
    found = []

    for player in config["players"]:
        player_name = player["name"]
        player_id = player["id"]

        for event_type in ("kills", "deaths"):

            if not config.get(f"track_{event_type}", True):
                continue

            url = f"{BASE}/players/{player_id}/{event_type}"
            events = get_json(url)

            if not isinstance(events, list):
                raise RuntimeError("Unexpected Albion API response")

            key = f"{player_id}_{event_type}"
            previous = set(old_state.get(key, old_state.get(event_type, [])))

            if key not in old_state and event_type not in old_state:
                new_state[key] = [
                    str(e["EventId"]) for e in events
                    if e.get("EventId") is not None
                ][:10]
                continue

            ids = []

            for event in events:
                event_id = str(event.get("EventId", ""))

                if not event_id:
                    continue

                ids.append(event_id)

                if event_id in previous:
                    continue

                killer = event.get("Killer", {}).get("Name", "Unknown")
                victim = event.get("Victim", {}).get("Name", "Unknown")
                fame = event.get("TotalVictimKillFame", 0)

                title = (
                    f"⚔️ {player_name} совершил убийство!"
                    if event_type == "kills"
                    else f"💀 {player_name} погиб!"
                )

                found.append((
                    event_id,
                    f"{title}\n"
                    f"Убийца: {killer}\n"
                    f"Жертва: {victim}\n"
                    f"Fame: {fame:,}\n"
                    f"https://europe.albiononline.com/killboard/kill/{event_id}"
                ))

            new_state[key] = list(dict.fromkeys(
                ids + old_state.get(key, old_state.get(event_type, []))
            ))[:10]

    for event_id, message in sorted(found):
        send_message(message)

    STATE_FILE.write_text(
        json.dumps(new_state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("Новых событий:", len(found))


if __name__ == "__main__":
    main()
