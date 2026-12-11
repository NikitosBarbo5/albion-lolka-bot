import json
import os
import urllib.request
import urllib.parse
import uuid
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

from card import make_card, fetch_market_prices, safe_count, item_type, item_quality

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
    last_error = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read())
        except Exception as error:
            last_error = error
            if attempt == 3:
                break
            delay = 2 ** (attempt + 1)
            print(f"Ошибка API, повтор через {delay} сек.: {error}")
            time.sleep(delay)
    raise last_error


def get_event_pages(url, known_ids, max_pages=20):
    """Загружает события за текущие сутки до границы текущего источника."""
    known_ids = {str(x) for x in known_ids}
    today = time.strftime("%Y-%m-%d", time.gmtime())
    collected = []

    for page in range(max_pages):
        separator = "&" if "?" in url else "?"
        page_url = (
            f"{url}{separator}"
            + urllib.parse.urlencode({"limit": 51, "offset": page * 51})
        )
        events = get_json(page_url)
        if not isinstance(events, list):
            raise RuntimeError("Unexpected paginated API response")

        stop = False
        for event in events:
            event_id = str(event.get("EventId", ""))
            if not event_id:
                continue

            # Albion TimeStamp is UTC ISO-8601. Never backfill events from
            # previous days, even if the saved state contains old IDs.
            event_day = str(event.get("TimeStamp") or "")[:10]
            if event_day and event_day < today:
                stop = True
                break
            if event_day != today:
                continue

            # known_ids must contain IDs from this feed only. Global duplicate
            # checks happen later and must not stop pagination for other feeds.
            if event_id in known_ids:
                stop = True
                break
            collected.append(event)

        if stop or len(events) < 51:
            break

    print(f"Загружено новых событий из API: {len(collected)}")
    return collected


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


def send_card(message, png_bytes):
    boundary = "----AlbionLolka" + uuid.uuid4().hex
    parts = []

    parts.append(
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="content"\r\n\r\n'
        f"{message}\r\n"
    .encode("utf-8"))

    parts.append(
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="files[0]"; filename="albion-kill.png"\r\n'
        "Content-Type: image/png\r\n\r\n"
        .encode("utf-8") + png_bytes + b"\r\n"
    )

    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    request = urllib.request.Request(
        WEBHOOK,
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body))
        },
        method="POST"
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        print("Lolka image:", response.status)


def send_event(event, message, config, prices=None):
    if config.get("send_images", True):
        try:
            outcome = "death" if "погиб" in message.lower() else "kill"
            png = make_card(event, config.get("guild_name", "B_E_A_R_S"), outcome=outcome, prices=prices)
            send_card(message, png)
            return
        except Exception as error:
            print("Не удалось создать/отправить карточку, отправляю текст:", error)
    send_message(message)


def get_guild_events(base, guild_id):
    params = urllib.parse.urlencode({
        "limit": 51,
        "offset": 0,
        "guildId": guild_id
    })
    return get_json(f"{base}/events?{params}")


def format_ip(player):
    try:
        return f"{int(round(float(player.get('AverageItemPower') or 0)))} IP"
    except (TypeError, ValueError):
        return "— IP"


def format_silver(value):
    if value is None or value <= 0:
        return None
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}".replace(".", ",").rstrip("0").rstrip(",") + "М"
    if value >= 1_000:
        return f"{value / 1_000:.0f}к"
    return f"{int(round(value)):,}".replace(",", " ")


def make_message(event, title):
    killer = event.get("Killer") or {}
    victim = event.get("Victim") or {}
    fame = event.get("TotalVictimKillFame", 0) or 0
    is_death = "погиб" in title.lower()

    # Prices are needed for the victim's loss and also for the killer's
    # equipment shown on the card. Only the victim's items are included in
    # the silver-loss calculation.
    victim_items = [
        item for item in (victim.get("Inventory") or [])
        if isinstance(item, dict) and item_type(item)
    ]
    victim_items.extend(
        item for item in (victim.get("Equipment") or {}).values()
        if isinstance(item, dict) and item_type(item)
    )
    killer_equipment = [
        item for item in (killer.get("Equipment") or {}).values()
        if isinstance(item, dict) and item_type(item)
    ]
    prices = fetch_market_prices(victim_items + killer_equipment)
    silver_value = sum(
        prices.get((item_type(item), item_quality(item)), 0) * safe_count(item)
        for item in victim_items
    )
    silver = format_silver(silver_value)

    killer_name = killer.get("Name") or "Неизвестный игрок"
    victim_name = victim.get("Name") or "Неизвестный игрок"
    if is_death:
        fight_line = (
            f"{victim_name} ({format_ip(victim)}) погиб от "
            f"{killer_name} ({format_ip(killer)})"
        )
        money_line = (
            f"💰 Потерял ~{silver} серебра"
            if silver else "💰 Оценка потери серебра недоступна"
        )
        message = f"{title}\n{fight_line}\n{money_line}"
    else:
        fight_line = (
            f"{killer_name} ({format_ip(killer)}) убил "
            f"{victim_name} ({format_ip(victim)})"
        )
        money_line = (
            f"💰 ~{silver} серебра"
            if silver else "💰 Оценка серебра недоступна"
        )
        message = (
            f"{title}\n{fight_line}\n"
            f"{money_line}     ⭐ {fame:,}".replace(",", " ")
            + " славы"
        )

    return message, prices


def main():
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    print(
        "Режим отслеживания:",
        "только гильдия" if not config.get("players") else "гильдия и отдельные персонажи"
    )

    old_state = {}
    if STATE_FILE.exists():
        old_state = json.loads(STATE_FILE.read_text(encoding="utf-8"))

    base = SERVERS.get(config.get("server", "europe"))
    if not base:
        raise RuntimeError("Unknown Albion server")

    new_state = dict(old_state)
    found = {}

    sent_order = list(dict.fromkeys(
        str(x) for x in old_state.get("sent_events", [])
    ))
    already_sent = set(sent_order)

    for player in config.get("players", []):
        player_id = player["id"]
        for event_type in ("kills", "deaths"):
            key = f"{player_id}_{event_type}"
            previous_ids = old_state.get(
                key, old_state.get(event_type, [])
            )
            already_sent.update(str(x) for x in previous_ids)

    guild_sources = dict(old_state.get("guild_sources", {}))
    for saved_ids in guild_sources.values():
        already_sent.update(str(x) for x in saved_ids)

    # Personal player tracking
    for player in config.get("players", []):
        player_name = player["name"]
        player_id = player["id"]

        for event_type in ("kills", "deaths"):
            if not config.get(f"track_{event_type}", True):
                continue

            key = f"{player_id}_{event_type}"
            previous = set(
                str(x) for x in old_state.get(
                    key, old_state.get(event_type, [])
                )
            )

            player_url = f"{base}/players/{player_id}/{event_type}"
            if key not in old_state and event_type not in old_state:
                events = get_json(player_url)
                if not isinstance(events, list):
                    raise RuntimeError("Unexpected player API response")
                new_state[key] = [
                    str(e["EventId"])
                    for e in events
                    if e.get("EventId") is not None
                ][:10]
                continue

            # Pagination boundary is source-local; global IDs only deduplicate
            # after the feed has been read.
            events = get_event_pages(player_url, previous)

            ids = []
            for event in events:
                event_id = str(event.get("EventId", ""))
                if not event_id:
                    continue
                ids.append(event_id)

                if event_id in previous or event_id in already_sent:
                    continue

                title = (
                    f"✅ {player_name} совершил убийство!"
                    if event_type == "kills"
                    else f"❌ {player_name} погиб!"
                )
                found.setdefault(
                    event_id,
                    (event, *make_message(event, title))
                )

            new_state[key] = list(dict.fromkeys(
                ids + old_state.get(key, old_state.get(event_type, []))
            ))[:10]

    # Guild tracking
    guild_count = 0
    if config.get("track_guilds", False):
        guild_id = config.get("guild_id")
        if not guild_id:
            raise RuntimeError("Guild ID is missing in config.json")

        guild_name = config.get("guild_name", "B_E_A_R_S")
        guild_count = 1
        previous = set(str(x) for x in guild_sources.get(guild_id, []))
        ids = []

        # First run: remember current events without sending old history
        if guild_id not in guild_sources:
            events = get_guild_events(base, guild_id)
            if not isinstance(events, list):
                raise RuntimeError("Unexpected guild API response")
            guild_sources[guild_id] = [
                str(e["EventId"])
                for e in events
                if e.get("EventId") is not None
            ][:100]
        else:
            guild_url = f"{base}/events?guildId={urllib.parse.quote(guild_id)}"
            # Do not let IDs seen in personal feeds stop guild pagination.
            events = get_event_pages(guild_url, previous)
            for event in events:
                event_id = str(event.get("EventId", ""))
                if not event_id:
                    continue
                ids.append(event_id)

                if event_id in previous or event_id in already_sent:
                    continue

                killer = event.get("Killer") or {}
                victim = event.get("Victim") or {}
                killer_guild = str(killer.get("GuildId") or "")
                victim_guild = str(victim.get("GuildId") or "")

                if killer_guild == guild_id and victim_guild == guild_id:
                    title = f"⚔️ Событие между участниками {guild_name}"
                elif killer_guild == guild_id:
                    title = f'✅ "{killer.get("Name") or "Неизвестный игрок"}" совершил убийство!'
                elif victim_guild == guild_id:
                    title = f'❌ "{victim.get("Name") or "Неизвестный игрок"}" погиб!'
                else:
                    continue

                found.setdefault(
                    event_id,
                    (event, *make_message(event, title))
                )

            guild_sources[guild_id] = list(dict.fromkeys(
                ids + guild_sources.get(guild_id, [])
            ))[:100]

        new_state["guild_sources"] = guild_sources

        # The guild events feed is not a reliable source for member deaths:
        # it primarily reports kills made by guild members. Poll each current
        # member's personal deaths feed so deaths outside guild-vs-guild fights
        # are also detected.
        if config.get("track_deaths", True):
            members_url = f"{base}/guilds/{guild_id}/members"
            members = get_json(members_url)
            if not isinstance(members, list):
                raise RuntimeError("Unexpected guild members API response")

            def load_member_deaths(member):
                member_id = str(member.get("Id") or "")
                if not member_id:
                    return None
                member_name = member.get("Name") or "Неизвестный игрок"
                death_url = f"{base}/players/{member_id}/deaths"
                member_events = get_json(death_url)
                if not isinstance(member_events, list):
                    raise RuntimeError(
                        f"Unexpected deaths API response for {member_name}"
                    )
                return member_id, member_name, member_events

            checked_members = 0
            discovered_deaths = 0
            with ThreadPoolExecutor(max_workers=8) as pool:
                futures = [
                    pool.submit(load_member_deaths, member)
                    for member in members
                    if member.get("Id")
                ]
                for future in as_completed(futures):
                    result = future.result()
                    if result is None:
                        continue
                    member_id, member_name, member_events = result
                    checked_members += 1
                    death_key = f"guild_member_deaths_{member_id}"
                    previous_deaths = old_state.get(death_key)
                    previous_ids = set(str(x) for x in (previous_deaths or []))
                    current_ids = []

                    for event in member_events:
                        event_id = str(event.get("EventId") or "")
                        if not event_id:
                            continue
                        current_ids.append(event_id)

                        # On first observation, establish a baseline and do
                        # not flood Lolka with the member's old death history.
                        if previous_deaths is None:
                            continue
                        if event_id in previous_ids or event_id in already_sent:
                            continue

                        event_day = str(event.get("TimeStamp") or "")[:10]
                        if event_day and event_day != time.strftime("%Y-%m-%d", time.gmtime()):
                            continue

                        victim = event.get("Victim") or {}
                        victim_id = str(victim.get("Id") or "")
                        victim_guild = str(victim.get("GuildId") or "")
                        if victim_id and victim_id != member_id:
                            continue
                        if not victim_id and victim_guild != guild_id:
                            continue

                        title = f'❌ "{victim.get("Name") or member_name}" погиб!'
                        found.setdefault(
                            event_id,
                            (event, *make_message(event, title))
                        )
                        discovered_deaths += 1

                    # Keep a rolling window. If an API request fails, its
                    # previous state is untouched and the next poll retries it.
                    new_state[death_key] = list(dict.fromkeys(
                        current_ids + (previous_deaths or [])
                    ))[:20]

            print(
                f"Проверено участников гильдии на смерти: {checked_members}; "
                f"новых смертей найдено: {discovered_deaths}"
            )

    # Send each event once. State is saved only after successful sending.
    for event_id, (event, message, prices) in sorted(found.items()):
        send_event(event, message, config, prices)
        already_sent.add(event_id)
        sent_order.append(event_id)

    new_state["sent_events"] = list(dict.fromkeys(sent_order))[-500:]
    new_state["last_successful_poll_utc"] = time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
    )
    STATE_FILE.write_text(
        json.dumps(new_state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("Новых событий:", len(found))
    print("Отслеживаемых гильдий:", guild_count)
    print("Генерация карточек:", "включена" if config.get("send_images", True) else "выключена")


if __name__ == "__main__":
    main()
