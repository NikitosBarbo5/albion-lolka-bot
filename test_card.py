import json
import os
import urllib.request

from card import make_card
from bot import send_card

PLAYER_ID = "KfRv44QXTxazKVyJ6AmXNQ"
API_URL = (
    "https://gameinfo-ams.albiononline.com/api/gameinfo/"
    f"players/{PLAYER_ID}/kills"
)

if not os.environ.get("LOLKA_WEBHOOK_URL"):
    raise RuntimeError("LOLKA_WEBHOOK_URL is missing")

request = urllib.request.Request(
    API_URL,
    headers={"User-Agent": "Albion-Lolka-Bot"}
)
with urllib.request.urlopen(request, timeout=30) as response:
    kills = json.loads(response.read())

if not isinstance(kills, list) or not kills:
    raise RuntimeError("Albion API did not return any recent kills")

# The API returns the player's newest kills first.
event = kills[0]
event_id = event.get("EventId")
if not event_id:
    raise RuntimeError("The newest kill has no EventId")

print(
    "Тестируем последнее убийство:",
    event_id,
    "|",
    (event.get("Killer") or {}).get("Name", "Unknown"),
    "->",
    (event.get("Victim") or {}).get("Name", "Unknown"),
    "| Fame:",
    event.get("TotalVictimKillFame", 0),
)

png = make_card(event, "B_E_A_R_S", outcome="kill")
send_card(
    f"🧪 ТЕСТ КАРТОЧКИ ПО ПОСЛЕДНЕМУ УБИЙСТВУ · Event #{event_id}\n"
    "Тестовый повтор события, не новое убийство.",
    png,
)
print("Карточка последнего убийства отправлена в Lolka.")
