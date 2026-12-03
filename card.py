import io
import urllib.parse
import urllib.request
import time
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

WIDTH = 1800
BG = (18, 19, 22)
PANEL = (29, 31, 35)
PANEL_ALT = (24, 26, 29)
BORDER = (67, 70, 76)
MUTED = (151, 155, 163)
GOLD = (218, 183, 104)
RED = (203, 104, 100)
GREEN = (153, 190, 113)
WHITE = (239, 239, 237)
SLOT = (37, 40, 45)

def font(size, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for path in paths:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()

def number(value):
    try:
        return f"{int(float(value or 0)):,}".replace(",", " ")
    except (TypeError, ValueError):
        return "—"

def compact(value):
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return "—"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f}M".rstrip("0").rstrip(".")
    if value >= 1_000:
        return f"{value / 1_000:.0f}K"
    return number(value)

def item_type(item):
    if not isinstance(item, dict):
        return None
    return item.get("Type") or item.get("type")

# Cache successful item icons for the lifetime of this run. Repeated items
# (for example, identical gear in both panels and loot) need only one request.
_ICON_CACHE = {}

def item_icon(item, size=104):
    kind = item_type(item)
    if not kind:
        return None
    quality = item.get("Quality") or item.get("quality") or 1
    cache_key = (str(kind), str(quality))
    cached = _ICON_CACHE.get(cache_key)
    if cached is not None:
        icon = cached.copy()
        icon.thumbnail((size, size))
        return icon

    url = "https://render.albiononline.com/v1/item/" + urllib.parse.quote(str(kind), safe="@_")
    url += "?" + urllib.parse.urlencode({"quality": quality})
    last_error = None

    # Render service occasionally responds slowly or drops a request.
    # Retry transient failures before drawing an empty slot.
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Albion-Lolka-Bot",
                    "Accept": "image/png,image/*;q=0.9,*/*;q=0.8",
                },
            )
            with urllib.request.urlopen(req, timeout=20) as response:
                raw = response.read()
            icon = Image.open(io.BytesIO(raw)).convert("RGBA")
            icon = ImageEnhance.Sharpness(icon).enhance(1.18)
            _ICON_CACHE[cache_key] = icon.copy()
            icon.thumbnail((size, size), Image.Resampling.LANCZOS)
            return icon
        except Exception as error:
            last_error = error
            if attempt < 2:
                delay = 1 + attempt * 2
                print(f"Повтор загрузки иконки {kind} через {delay} сек.: {error}")
                time.sleep(delay)

    print(f"Не удалось загрузить иконку {kind} после 3 попыток: {last_error}")
    return None

def draw_slot(image, draw, x, y, item, size=112, show_price=True, price_override=None):
    # Deep beveled frame inspired by Albion's inventory slots.
    draw.rounded_rectangle((x, y, x + size, y + size), radius=10,
                           fill=(10, 12, 15), outline=(126, 111, 78), width=2)
    draw.rounded_rectangle((x+3, y+3, x+size-3, y+size-3), radius=8,
                           fill=(25, 28, 33), outline=(65, 69, 76), width=2)
    draw.line((x+10, y+5, x+size-10, y+5), fill=(91, 83, 66), width=1)
    icon = item_icon(item, size - 8)
    if icon:
        image.alpha_composite(icon, (x + (size-icon.width)//2, y + (size-icon.height)//2))
    else:
        draw.text((x + size//2, y + size//2), "—", font=font(30, True),
                  fill=MUTED, anchor="mm")
    try:
        count = int((item or {}).get("Count", 1) or 1)
    except (TypeError, ValueError):
        count = 1
    if count > 1:
        draw.rounded_rectangle((x+size-42, y+size-27, x+size-4, y+size-4),
                               radius=4, fill=(8, 9, 11))
        draw.text((x+size-23, y+size-15), str(count), font=font(13, True),
                  fill=WHITE, anchor="mm")
    # Never trust MarketValue/EstimatedPrice from the kill event: those values
    # can be stale or calculated on another server. Only show our matched AODP quote.
    price = price_override
    # Put the price below the icon, never over the item artwork.
    if show_price and price is not None and price > 0:
        label = compact(price)
        draw.text((x+size//2, y+size+2), label, font=font(12, True),
                  fill=GOLD, anchor="mt")

# Stable paper-doll positions: empty slots stay empty, so equipment never shifts.
GEAR_POSITIONS = {
    "Bag": (0, 0), "Head": (1, 0), "Cape": (2, 0),
    "MainHand": (0, 1), "Armor": (1, 1), "OffHand": (2, 1),
    "Potion": (0, 2), "Shoes": (1, 2), "Food": (2, 2),
    "Mount": (1, 3),
}
GEAR_LABELS = {
    "Head": "ГОЛОВА", "MainHand": "ОРУЖИЕ", "Armor": "БРОНЯ",
    "OffHand": "ЛЕВАЯ РУКА", "Bag": "СУМКА", "Shoes": "ОБУВЬ",
    "Cape": "ПЛАЩ", "Potion": "ЗЕЛЬЕ", "Mount": "Т/С", "Food": "ЕДА",
}

def draw_panel_shadow(image, bounds, radius=18, blur=18, alpha=115):
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    x1, y1, x2, y2 = bounds
    shadow_draw.rounded_rectangle(
        (x1+2, y1+7, x2+2, y2+7),
        radius=radius, fill=(0, 0, 0, alpha)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    image.alpha_composite(shadow)


def gear_value(player):
    total = 0
    equipment = player.get("Equipment") or {}
    for item in equipment.values():
        if isinstance(item, dict):
            price = item.get("MarketValue") or item.get("EstimatedPrice") or item.get("Price") or 0
            try:
                total += float(price)
            except (TypeError, ValueError):
                pass
    return total

def draw_gear_panel(image, draw, player, x, y, panel_width, side, prices):
    accent = GREEN if side == "killer" else RED
    tint = (29, 37, 31) if side == "killer" else (42, 30, 31)
    draw.rounded_rectangle(
        (x + 4, y + 2, x + panel_width - 4, y + 742),
        radius=18, fill=tint, outline=accent, width=3
    )
    draw.rounded_rectangle(
        (x + 11, y + 9, x + panel_width - 11, y + 735),
        radius=14, outline=(77, 80, 78), width=1
    )
    draw.rounded_rectangle(
        (x + 18, y + 14, x + panel_width - 18, y + 19),
        radius=2, fill=accent
    )
    name = player.get("Name") or "Неизвестный игрок"
    guild = player.get("GuildName") or "Без гильдии"
    alliance = player.get("AllianceName") or ""
    title = f"{name}"
    draw.text((x + panel_width//2, y+17), title, font=font(31, True),
              fill=WHITE, anchor="mt", stroke_width=1, stroke_fill=(0, 0, 0))
    guild_text = f"[{alliance}] {guild}" if alliance else guild
    draw.text((x + panel_width//2, y+57), guild_text, font=font(16),
              fill=MUTED, anchor="mt")
    role_text = "УБИЙЦА" if side == "killer" else "ПОГИБШИЙ"
    pill_w = 116
    pill_x = x + (panel_width-pill_w)//2
    draw.rounded_rectangle((pill_x, y+82, pill_x+pill_w, y+108),
                           radius=12, fill=(17, 20, 22), outline=accent, width=1)
    draw.text((x + panel_width//2, y+95), role_text, font=font(12, True),
              fill=accent, anchor="mm")

    cell, gap = 112, 12
    row_step = cell + 32
    grid_w = 3*cell + 2*gap
    start_x = x + (panel_width-grid_w)//2
    start_y = y + 116
    equipment = player.get("Equipment") or {}
    for slot, (col, row) in GEAR_POSITIONS.items():
        sx = start_x + col*(cell+gap)
        sy = start_y + row*row_step
        item = equipment.get(slot)
        if item:
            unit_price = prices.get((item_type(item), item_quality(item)))
            slot_price = unit_price * safe_count(item) if unit_price is not None else None
            draw_slot(image, draw, sx, sy, item, cell, show_price=True, price_override=slot_price)
        else:
            draw.rounded_rectangle((sx, sy, sx+cell, sy+cell), radius=7,
                                   fill=(27, 29, 33), outline=(51, 54, 60), width=1)
        draw.text((sx+cell//2, sy+cell+18), GEAR_LABELS[slot],
                  font=font(10, True), fill=MUTED, anchor="mt")

    ip = player.get("AverageItemPower") or 0
    price = sum(
        prices.get((item_type(item), item_quality(item)), 0) * safe_count(item)
        for item in equipment.values()
        if isinstance(item, dict) and item_type(item)
    )
    footer_y = start_y + 4*row_step + 10
    draw.text((x+panel_width//2, footer_y), f"IP  {number(ip)}",
              font=font(23, True), fill=WHITE, anchor="mt")
    draw.text((x+panel_width//2, footer_y+36),
              f"ЦЕНА СБОРКИ  {compact(price) if price else '—'}",
              font=font(17, True), fill=GOLD, anchor="mt")

def get_participants(event):
    result = []
    for p in event.get("Participants") or []:
        if not isinstance(p, dict):
            continue
        damage = p.get("DamageDone", p.get("damageDone", 0)) or 0
        fame = p.get("KillFame", p.get("Fame", p.get("VictimKillFame", 0))) or 0
        try:
            damage = float(damage)
        except (TypeError, ValueError):
            damage = 0
        try:
            fame = float(fame)
        except (TypeError, ValueError):
            fame = 0
        result.append({
            "name": p.get("Name") or p.get("name") or "Unknown",
            "guild": p.get("GuildName") or "",
            "damage": damage,
            "fame": fame,
        })
    if not result:
        for p in event.get("GroupMembers") or []:
            if isinstance(p, dict):
                result.append({
                    "name": p.get("Name") or "Unknown",
                    "guild": p.get("GuildName") or "",
                    "damage": 0, "fame": 0,
                })
    result.sort(key=lambda p: p["damage"], reverse=True)
    total = sum(p["damage"] for p in result)
    for p in result:
        p["percent"] = p["damage"] / total * 100 if total else 0
    return result, total

def event_time(event):
    stamp = event.get("TimeStamp") or event.get("Timestamp") or ""
    try:
        dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        return dt.strftime("%d %b. %H:%M")
    except Exception:
        return str(stamp) or "Время неизвестно"


PRICE_API = "https://europe.albion-online-data.com/api/v2/stats/prices"
PRICE_CITIES = "Caerleon,Martlock,Lymhurst,Bridgewatch,Fort Sterling,Thetford,Brecilien"

def safe_count(item):
    try:
        return max(1, int(item.get("Count") or 1))
    except (TypeError, ValueError):
        return 1

def item_quality(item):
    try:
        return int(item.get("Quality") or item.get("quality") or 1)
    except (TypeError, ValueError):
        return 1

def fetch_market_prices(items):
    """Get fresh Europe sell listings, matched by exact item ID and quality."""
    import gzip
    import json
    from datetime import timezone

    ids = sorted({
        str(item_type(item)).strip()
        for item in items
        if isinstance(item, dict) and item_type(item)
    })
    prices = {}
    # Use the lowest fresh sell listing across player cities: this is the
    # current replacement cost, not a buy bid or a stale kill-event estimate.
    for offset in range(0, len(ids), 50):
        batch = ids[offset:offset + 50]
        url = (
            PRICE_API + "/" + urllib.parse.quote(",".join(batch), safe=",@_")
            + ".json?" + urllib.parse.urlencode({
                "locations": PRICE_CITIES,
                "qualities": "1,2,3,4,5",
            })
        )
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Albion-Lolka-Bot",
                    "Accept-Encoding": "gzip",
                },
            )
            with urllib.request.urlopen(request, timeout=25) as response:
                raw = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                rows = json.loads(raw.decode("utf-8"))

            for row in rows if isinstance(rows, list) else []:
                item_id = row.get("item_id")
                try:
                    quality = int(row.get("quality") or 1)
                    price = float(row.get("sell_price_min") or 0)
                except (TypeError, ValueError):
                    continue
                stamp = row.get("sell_price_min_date") or ""
                if not item_id or price <= 0 or not stamp:
                    continue
                try:
                    seen = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                    if seen.tzinfo is None:
                        seen = seen.replace(tzinfo=timezone.utc)
                    age_seconds = (datetime.now(timezone.utc) - seen.astimezone(timezone.utc)).total_seconds()
                    if age_seconds < -300 or age_seconds > 24 * 60 * 60:
                        continue
                except Exception:
                    continue

                key = (str(item_id), quality)
                # Cheapest current listing among the queried cities. Do not
                # substitute another enchantment, quality, or item tier.
                if key not in prices or price < prices[key]:
                    prices[key] = price
        except Exception as error:
            print("Ошибка получения цен AODP:", error)

    return prices

def event_is_kill(event, guild_name, outcome=None):
    if outcome in ("kill", "death"):
        return outcome == "kill"
    killer = event.get("Killer") or {}
    return str(killer.get("GuildName") or "").casefold() == str(guild_name).casefold()

def make_card(event, guild_name="B_E_A_R_S", outcome=None, prices=None):
    victim = event.get("Victim") or {}
    killer = event.get("Killer") or {}
    fame = event.get("TotalVictimKillFame", 0) or 0
    participants, total_damage = get_participants(event)
    inventory = [item for item in (victim.get("Inventory") or [])
                 if isinstance(item, dict) and item_type(item)]
    equipment_items = [
        item for player in (victim, killer)
        for item in (player.get("Equipment") or {}).values()
        if isinstance(item, dict) and item_type(item)
    ]
    if prices is None:
        prices = fetch_market_prices(inventory + equipment_items)
    inventory.sort(
        key=lambda item: prices.get((item_type(item), item_quality(item)), 0) * safe_count(item),
        reverse=True
    )

    top_y, top_h = 24, 770
    bottom_y = top_y + top_h + 18
    left_w = 555
    right_x = 575
    right_w = WIDTH - right_x - 25
    loot_cols, loot_cell, loot_gap = 10, 92, 12
    loot_rows = max(1, (len(inventory)+loot_cols-1)//loot_cols)
    loot_row_h = loot_cell + 42
    participants_h = max(180, 110 + len(participants)*64)
    loot_h = 100 + loot_rows*loot_row_h
    bottom_h = max(participants_h, loot_h)
    height = bottom_y + bottom_h + 52

    # Subtle vertical gradient gives the card depth without reducing contrast.
    image = Image.new("RGBA", (WIDTH, height), BG+(255,))
    gradient_draw = ImageDraw.Draw(image)
    for yy in range(height):
        t = yy / max(1, height-1)
        shade = int(8 * (1-t))
        color = (BG[0]+shade, BG[1]+shade, BG[2]+shade, 255)
        gradient_draw.line((0, yy, WIDTH, yy), fill=color)
    draw = ImageDraw.Draw(image)

    # Upper row: killer left, combat summary in the middle, victim right.
    draw_panel_shadow(image, (24, top_y, WIDTH-24, top_y+top_h), radius=20, blur=22, alpha=145)
    draw.rounded_rectangle((24, top_y, WIDTH-24, top_y+top_h),
                           radius=20, fill=PANEL_ALT, outline=(116, 99, 65), width=2)
    draw.rounded_rectangle((30, top_y+6, WIDTH-30, top_y+top_h-6),
                           radius=16, outline=(48, 51, 56), width=1)
    draw.line((55, top_y+3, WIDTH-55, top_y+3), fill=(125, 105, 68), width=2)
    draw.line((575, top_y+22, 575, top_y+top_h-22), fill=BORDER, width=2)
    draw.line((1225, top_y+22, 1225, top_y+top_h-22), fill=BORDER, width=2)

    is_kill = event_is_kill(event, guild_name, outcome)
    result_label = "УБИЙСТВО" if is_kill else "СМЕРТЬ"
    result_color = GREEN if is_kill else RED

    # Very subtle watermark in the center panel: crossed swords for a kill,
    # skull for a death. Composite it before text so all information stays clear.
    watermark = Image.new("RGBA", (WIDTH, height), (0, 0, 0, 0))
    wd = ImageDraw.Draw(watermark)
    mark = result_color + (24,)
    if is_kill:
        # Crossed swords.
        wd.line((815, top_y+270, 985, top_y+440), fill=mark, width=22)
        wd.line((985, top_y+270, 815, top_y+440), fill=mark, width=22)
        wd.line((790, top_y+245, 835, top_y+290), fill=mark, width=16)
        wd.line((965, top_y+420, 1010, top_y+465), fill=mark, width=16)
        wd.line((965, top_y+245, 1010, top_y+290), fill=mark, width=16)
        wd.line((790, top_y+420, 835, top_y+465), fill=mark, width=16)
    else:
        # Skull silhouette with eye sockets and nose.
        wd.ellipse((815, top_y+265, 985, top_y+435), fill=mark)
        wd.rounded_rectangle((845, top_y+375, 955, top_y+465),
                             radius=24, fill=mark)
        wd.ellipse((845, top_y+320, 885, top_y+365), fill=(18, 19, 22, 0))
        wd.ellipse((915, top_y+320, 955, top_y+365), fill=(18, 19, 22, 0))
        wd.polygon([(900, top_y+365), (884, top_y+390), (916, top_y+390)],
                   fill=(18, 19, 22, 0))
        for tooth_x in (865, 890, 915, 940):
            wd.line((tooth_x, top_y+410, tooth_x, top_y+455),
                    fill=(18, 19, 22, 0), width=5)
    image.alpha_composite(watermark)

    # Keep guild members on the left and opponents on the right, including deaths.
    guild_key = str(guild_name).casefold()
    killer_is_guild = str(killer.get("GuildName") or "").casefold() == guild_key
    victim_is_guild = str(victim.get("GuildName") or "").casefold() == guild_key

    if victim_is_guild and not killer_is_guild:
        left_player, right_player = victim, killer
        left_side, right_side = "guild", "enemy"
    else:
        left_player, right_player = killer, victim
        left_side = "guild" if killer_is_guild else "enemy"
        right_side = "guild" if victim_is_guild else "enemy"

    # Position is based on guild membership; color is based on combat role.
    left_role = "killer" if left_player is killer else "victim"
    right_role = "killer" if right_player is killer else "victim"
    draw_panel_shadow(image, (35, top_y+12, 560, top_y+754), radius=18, blur=14, alpha=90)
    draw_panel_shadow(image, (1240, top_y+12, 1765, top_y+754), radius=18, blur=14, alpha=90)
    draw_gear_panel(image, draw, left_player, 35, top_y+12, 525, left_role, prices)
    draw_gear_panel(image, draw, right_player, 1240, top_y+12, 525, right_role, prices)

    cx = 900
    draw.rounded_rectangle((790, top_y+39, 1010, top_y+111), radius=18,
                           fill=(18, 21, 24), outline=result_color, width=2)
    draw.text((cx, top_y+76), result_label, font=font(37, True),
              fill=result_color, anchor="mm")
    # Kill events do not expose the character's currency balance.
    # Estimate the bag's value from the actual inventory and observed Europe market prices.
    victim_equipment = [
        item for item in (victim.get("Equipment") or {}).values()
        if isinstance(item, dict) and item_type(item)
    ]
    bag_contents = inventory + victim_equipment
    bag_value = sum(
        prices.get((item_type(item), item_quality(item)), 0) * safe_count(item)
        for item in bag_contents
    )
    priced_items = sum(
        1 for item in bag_contents
        if prices.get((item_type(item), item_quality(item))) is not None
    )
    draw.rounded_rectangle((760, top_y+127, 1040, top_y+245), radius=16,
                           fill=(31, 33, 36), outline=(82, 75, 59), width=1)
    draw.text((cx, top_y+150), "СУМКА + ЭКИПИРОВКА", font=font(15, True),
              fill=MUTED, anchor="mm")
    bag_label = ("~" + compact(bag_value)) if bag_value else "Нет рыночных цен"
    draw.text((cx, top_y+190), bag_label,
              font=font(37 if bag_value else 19, True), fill=GOLD, anchor="mm")
    coverage = f"Оценено предметов: {priced_items}/{len(bag_contents)}"
    draw.text((cx, top_y+224), coverage, font=font(11),
              fill=MUTED, anchor="mm")
    draw.rounded_rectangle((760, top_y+260, 1040, top_y+363), radius=16,
                           fill=(31, 33, 36), outline=(65, 69, 76), width=1)
    draw.text((cx, top_y+283), "СЛАВА", font=font(14, True),
              fill=MUTED, anchor="mm")
    draw.text((cx, top_y+326), number(fame), font=font(43, True),
              fill=WHITE, anchor="mm")
    draw.rounded_rectangle((760, top_y+382, 1040, top_y+477), radius=16,
                           fill=(29, 38, 31), outline=(87, 125, 79), width=2)
    draw.line((780, top_y+387, 1020, top_y+387), fill=(128, 158, 105), width=2)
    draw.text((cx, top_y+416), guild_name, font=font(25, True),
              fill=GREEN, anchor="mm")
    draw.text((cx, top_y+455), "GUILD", font=font(12, True),
              fill=MUTED, anchor="mm")
    count = event.get("numberOfParticipants") or len(participants) or 0
    draw.rounded_rectangle((760, top_y+493, 1040, top_y+728), radius=16,
                           fill=(27, 30, 34), outline=(65, 69, 76), width=1)
    draw.text((cx, top_y+520), "ТИП СОБЫТИЯ", font=font(13, True),
              fill=MUTED, anchor="mm")
    group_type = "Трио" if count == 3 else (f"{count} участн." if count else "Убийство")
    draw.text((cx, top_y+555), group_type, font=font(24, True),
              fill=WHITE, anchor="mm")
    draw.line((790, top_y+581, 1010, top_y+581), fill=(65, 69, 76), width=1)
    draw.text((cx, top_y+610), event_time(event), font=font(18, True),
              fill=GOLD, anchor="mm")
    location = str(event.get("KillArea") or "Локация неизвестна").replace("_", " ")
    draw.text((cx, top_y+650), location, font=font(16), fill=MUTED, anchor="mm")
    draw.text((cx, top_y+695), f"СОБЫТИЕ  #{event.get('EventId', '—')}",
              font=font(13, True), fill=(123, 127, 135), anchor="mm")

    # Bottom-left: group contribution. Bottom-right: dropped loot grid.
    draw_panel_shadow(image, (24, bottom_y, 555, height-28), radius=16, blur=16, alpha=105)
    draw_panel_shadow(image, (575, bottom_y, WIDTH-24, height-28), radius=16, blur=16, alpha=105)
    draw.rounded_rectangle((24, bottom_y, 555, height-28), radius=16,
                           fill=PANEL, outline=(91, 83, 65), width=2)
    draw.rounded_rectangle((575, bottom_y, WIDTH-24, height-28), radius=16,
                           fill=PANEL, outline=(91, 83, 65), width=2)
    draw.line((45, bottom_y+62, 535, bottom_y+62), fill=(76, 72, 62), width=1)
    draw.line((596, bottom_y+62, WIDTH-45, bottom_y+62), fill=(76, 72, 62), width=1)
    draw.text((48, bottom_y+24), f"УЧАСТНИКИ ГРУППЫ · {len(participants)}",
              font=font(21, True), fill=GOLD)
    loot_total = sum(prices.get((item_type(item), item_quality(item)), 0) * safe_count(item) for item in inventory)
    loot_total_text = compact(loot_total) if loot_total else "нет цен"
    draw.text((605, bottom_y+24), f"ДОБЫЧА · {len(inventory)} ПРЕДМ.  ·  ~{loot_total_text} СЕРЕБРА",
              font=font(20, True), fill=GOLD)

    py = bottom_y+78
    if not participants:
        draw.text((48, py), "Состав группы не передан API",
                  font=font(16), fill=MUTED)
    for p in participants:
        draw.text((48, py), p["name"][:24], font=font(16, True), fill=WHITE)
        guild = p["guild"][:25] if p["guild"] else ""
        draw.text((48, py+23), guild, font=font(12), fill=MUTED)
        impact = f"{number(p['damage'])}  ·  {p['percent']:.1f}%"
        draw.text((530, py+4), impact, font=font(14, True),
                  fill=GREEN, anchor="ra")
        py += 64

    loot_x0, loot_y0 = 605, bottom_y+76
    for i, item in enumerate(inventory):
        col, row = i % loot_cols, i // loot_cols
        x = loot_x0 + col*(loot_cell+loot_gap)
        y = loot_y0 + row*loot_row_h
        unit_price = prices.get((item_type(item), item_quality(item)))
        try:
            total_price = unit_price * safe_count(item) if unit_price else None
        except (TypeError, ValueError):
            total_price = unit_price
        draw_slot(image, draw, x, y, item, loot_cell, show_price=True, price_override=total_price)
        label = item_type(item) or "Предмет"
        if len(label) > 15:
            label = label[:14] + "…"
        draw.text((x+loot_cell//2, y+loot_cell+19), label,
                  font=font(9), fill=MUTED, anchor="mt")

    draw.text((28, height-10),
              "Цены: свежие (до 24 ч.) sell listings AODP Europe; минимум по городам. Точное совпадение предмета и качества; без подстановки устаревших цен.",
              font=font(11), fill=(112, 115, 121), anchor="ls")
    # Final light sharpening helps small UI text and downloaded item art survive
    # Telegram/Lolka image resizing while keeping the original layout intact.
    final_image = image.convert("RGB").filter(
        ImageFilter.UnsharpMask(radius=1.2, percent=115, threshold=3)
    )
    output = io.BytesIO()
    final_image.save(output, format="PNG", optimize=True)
    return output.getvalue()
