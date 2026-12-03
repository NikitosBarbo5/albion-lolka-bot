
import json
import os
import urllib.request
import urllib.parse
from pathlib import Path

BASE = "https://gameinfo-ams.albiononline.com/api/gameinfo"
PLAYER_ID = "KfRv44QXTxazKVyJ6AmXNQ"
WEBHOOK = os.environ["LOLKA_WEBHOOK_URL"]
STATE_FILE = Path("state.json")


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
    old_state = {}
    if STATE_FILE.exists():
        old_state = json.loads(STATE_FILE.read_text())

    new_state = dict(old_state)
    found = []

    for event_type in ("kills", "deaths"):
        url = f"{BASE}/players/{PLAYER_ID}/{event_type}"
        events = get_json(url)

        if not isinstance(events, list):
            raise RuntimeError("Unexpected Albion API response")

        ids = [str(e.get("EventId")) for e in events
               if e.get("EventId") is not None]

        key = event_type
        previous = set(old_state.get(key, []))

        if key not in old_state:
            new_state[key] = ids[:10]
            continue

        for event in events:
            event_id = str(event.get("EventId", ""))
            if not event_id or event_id in previous:
                continue

            killer = event.get("Killer", {}).get("Name", "Unknown")
            victim = event.get("Victim", {}).get("Name", "Unknown")
            fame = event.get("TotalVictimKillFame", 0)

            if event_type == "kills":
                title = "⚔️ NikitosBarbo5 совершил убийство!"
            else:
                title = "💀 NikitosBarbo5 погиб!"

            found.append(
                (event_id,
                 f"{title}\n"
                 f"Убийца: {killer}\n"
                 f"Жертва: {victim}\n"
                 f"Fame: {fame:,}\n"
                 f"https://europe.albiononline.com/killboard/kill/{event_id}")
            )

        new_state[key] = list(dict.fromkeys(ids + old_state.get(key, [])))[:10]

    for event_id, message in sorted(found):
        send_message(message)

    STATE_FILE.write_text(
        json.dumps(new_state, ensure_ascii=False, indent=2)
    )

    print("Новых событий:", len(found))


if __name__ == "__main__":
    main()
