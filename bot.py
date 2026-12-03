
import json
import os
import urllib.request
import urllib.parse
from pathlib import Path

CONFIG_FILE = Path("config.json")
STATE_FILE = Path("state.json")
WEBHOOK = os.environ["LOLKA_WEBHOOK_URL"]

SERVERS = {
    "europe": "https://gameinfo-ams.albiononline.com/api/gameinfo",
    "americas": "https://gameinfo.albiononline.com/api/gameinfo",
    "asia": "https://gameinfo-sgp.albiononline.com/api/gameinfo"
}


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


def get_guild_events(base, guild_id):
    params = urllib.parse.urlencode({
        "limit": 51,
        "offset": 0,
        "guildId": guild_id
    })
    return get_json(f"{base}/events?{params}")


def make_message(event, title):
    killer = event.get("Killer") or {}
    victim = event.get("Victim") or {}
    fame = event.get("TotalVictimKillFame", 0)
    event_id = event.get("EventId")

    return (
        f"{title}\n"
        f"Убийца: {killer.get('Name', 'Unknown')}\n"
        f"Гильдия убийцы: {killer.get('GuildName', 'Нет')}\n"
        f"Жертва: {victim.get('Name', 'Unknown')}\n"
        f"Гильдия жертвы: {victim.get('GuildName', 'Нет')}\n"
        f"Fame: {fame:,}\n"
        f"https://europe.albiononline.com/killboard/kill/{event_id}"
    )


def main():
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    old_state = {}

    if STATE_FILE.exists():
        old_state = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )

    base = SERVERS.get(config.get("server", "europe"))
    if not base:
        raise RuntimeError("Unknown Albion server")

    new_state = dict(old_state)
    found = {}

    # Отслеживание игроков

    for player in config["players"]:
        player_name = player["name"]
        player_id = player["id"]

        for event_type in ("kills", "deaths"):

            if not config.get(f"track_{event_type}", True):
                continue

            events = get_json(
                f"{base}/players/{player_id}/{event_type}"
            )

            if not isinstance(events, list):
                raise RuntimeError("Unexpected player API response")

            key = f"{player_id}_{event_type}"
            previous = set(
                old_state.get(key, old_state.get(event_type, []))
            )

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

                title = (
                    f"⚔️ {player_name} совершил убийство!"
                    if event_type == "kills"
                    else f"💀 {player_name} погиб!"
                )

                found[event_id] = make_message(event, title)

            new_state[key] = list(dict.fromkeys(
                ids + old_state.get(key, old_state.get(event_type, []))
            ))[:10]

    # Отслеживание гильдии

    guild_count = 0

    if config.get("track_guilds", False):
        guild_id = config["guild_id"]
        guild_name = config.get("guild_name", "B_E_A_R_S")
        guild_count = 1

        events = get_guild_events(base, guild_id)

        if not isinstance(events, list):
            raise RuntimeError("Unexpected guild API response")

        guild_sources = dict(old_state.get("guild_sources", {}))
        previous = set(guild_sources.get(guild_id, []))

        ids = []

        for event in events:
            event_id = str(event.get("EventId", ""))

            if not event_id:
                continue

            ids.append(event_id)

            if event_id in previous:
                continue

            title = f"⚔️ Событие гильдии {guild_name}"

            found.setdefault(
                event_id,
                make_message(event, title)
            )

        guild_sources[guild_id] = list(dict.fromkeys(
            ids + guild_sources.get(guild_id, [])
        ))[:100]

        new_state["guild_sources"] = guild_sources

    # Отправка уведомлений

    for event_id, message in sorted(found.items()):
        send_message(message)

    STATE_FILE.write_text(
        json.dumps(new_state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("Новых событий:", len(found))
    print("Отслеживаемых гильдий:", guild_count)


if __name__ == "__main__":
    main()
