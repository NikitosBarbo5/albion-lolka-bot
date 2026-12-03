import json
import os
import urllib.request

from card import make_card
from bot import send_card, make_message

PLAYER_ID = "KfRv44QXTxazKVyJ6AmXNQ"
API_URL = (
    "https://gameinfo-ams.albiononline.com/api/gameinfo/"
    f"players/{PLAYER_ID}/deaths"
)

if not os.environ.get("LOLKA_WEBHOOK_URL"):
    raise RuntimeError("LOLKA_WEBHOOK_URL is missing")

request = urllib.request.Request(
    API_URL,
    headers={"User-Agent": "Albion-Lolka-Bot"}
)
with urllib.request.urlopen(request, timeout=30) as response:
    deaths = json.loads(response.read())

if not isinstance(deaths, list) or not deaths:
    raise RuntimeError("Albion API did not return any recent deaths")

# The API returns the player's newest deaths first.
event = deaths[0]
event_id = event.get("EventId")
if not event_id:
    raise RuntimeError("The newest death has no EventId")

victim = event.get("Victim") or {}
killer = event.get("Killer") or {}
print(
    "Тестируем последнюю смерть:",
    event_id,
    "|",
    victim.get("Name", "Unknown"),
    "<-",
    killer.get("Name", "Unknown"),
    "| Fame:",
    event.get("TotalVictimKillFame", 0),
)

title = "❌ Участник B_E_A_R_S погиб!"
message, prices = make_message(event, title)
png = make_card(event, "B_E_A_R_S", outcome="death", prices=prices)

send_card(
    "🧪 ТЕСТ СМЕРТИ · ТЕСТОВЫЙ ПОВТОР, НЕ НОВОЕ СОБЫТИЕ\n"
    + message,
    png,
)
print("Карточка последней смерти отправлена в Lolka.")
