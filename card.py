import io
import json
import urllib.parse
import urllib.request
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

WIDTH = 1400
BG = (17, 18, 20)
PANEL = (27, 29, 33)
MUTED = (155, 158, 165)
GOLD = (218, 183, 104)
RED = (190, 92, 92)
GREEN = (164, 196, 105)
WHITE = (239, 239, 237)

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

def short_number(value):
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return "—"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return f"{value:,.0f}".replace(",", " ")

def item_label(item):
    if not isinstance(item, dict):
        return "—"
    name = item.get("Type") or item.get("type") or "Предмет"
    count = item.get("Count", item.get("count", 1)) or 1
    return f"{name} ×{count}" if count and count != 1 else str(name)

def item_icon(item, size=58):
    if not isinstance(item, dict):
        return None
    item_type = item.get("Type") or item.get("type")
    if not item_type:
        return None
    quality = item.get("Quality") or item.get("quality")
    url = "https://render.albiononline.com/v1/item/" + urllib.parse.quote(str(item_type), safe="@_")
    params = {}
    if quality:
        params["quality"] = str(quality)
    if params:
        url += "?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Albion-Lolka-Bot"})
        with urllib.request.urlopen(req, timeout=8) as response:
            icon = Image.open(io.BytesIO(response.read())).convert("RGBA")
        icon.thumbnail((size, size))
        return icon
    except Exception:
        return None

def draw_item(draw, image, x, y, item, size=62):
    draw.rounded_rectangle((x, y, x + size, y + size), radius=9, fill=(39, 42, 47), outline=(79, 83, 91), width=2)
    icon = item_icon(item, size - 8)
    if icon:
        image.alpha_composite(icon, (x + (size - icon.width)//2, y + (size - icon.height)//2))
    else:
        tier = str((item or {}).get("Type", "ITEM")).split("_")[0]
        draw.text((x + size//2, y + size//2), tier[:5], font=font(12, True), fill=GOLD, anchor="mm")
    count = (item or {}).get("Count", 1)
    if count and count > 1:
        draw.rounded_rectangle((x + size - 28, y + size - 19, x + size - 3, y + size - 3), radius=4, fill=(10, 10, 12))
        draw.text((x + size - 15, y + size - 11), str(count), font=font(11, True), fill=WHITE, anchor="mm")

def get_gear(player):
    equipment = player.get("Equipment") or {}
    keys = ["MainHand", "OffHand", "Head", "Armor", "Shoes", "Bag", "Cape", "Mount", "Potion", "Food"]
    return [(key, equipment.get(key)) for key in keys if equipment.get(key)]

def get_participants(event):
    participants = event.get("Participants") or []
    cleaned = []
    for p in participants:
        if not isinstance(p, dict):
            continue
        name = p.get("Name") or p.get("name") or "Unknown"
        damage = p.get("DamageDone", p.get("damageDone", 0)) or 0
        try:
            damage = float(damage)
        except (TypeError, ValueError):
            damage = 0
        cleaned.append({"name": name, "damage": damage, "guild": p.get("GuildName") or ""})
    if not cleaned:
        for p in event.get("GroupMembers") or []:
            if isinstance(p, dict):
                cleaned.append({"name": p.get("Name") or "Unknown", "damage": 0, "guild": p.get("GuildName") or ""})
    cleaned.sort(key=lambda x: x["damage"], reverse=True)
    total = sum(p["damage"] for p in cleaned)
    for p in cleaned:
        p["percent"] = (p["damage"] / total * 100) if total > 0 else 0
    return cleaned, total

def make_card(event, guild_name="B_E_A_R_S"):
    killer = event.get("Killer") or {}
    victim = event.get("Victim") or {}
    fame = event.get("TotalVictimKillFame", 0) or 0
    participants, total_damage = get_participants(event)
    inventory = [x for x in (victim.get("Inventory") or []) if isinstance(x, dict) and x.get("Type")]
    killer_gear = get_gear(killer)
    victim_gear = get_gear(victim)

    # Height grows to fit all participants and inventory entries without silently dropping data.
    participant_rows = max(1, len(participants))
    inv_rows = max(1, (len(inventory) + 7) // 8)
    height = max(1050, 690 + participant_rows * 34, 690 + inv_rows * 112)
    image = Image.new("RGBA", (WIDTH, height), BG + (255,))
    draw = ImageDraw.Draw(image)

    draw.rectangle((0, 0, WIDTH, 410), fill=(20, 21, 23))
    draw.line((WIDTH//3, 25, WIDTH//3, 390), fill=(58, 60, 64), width=2)
    draw.line((2*WIDTH//3, 25, 2*WIDTH//3, 390), fill=(58, 60, 64), width=2)

    # Killer and victim headers
    draw.text((55, 38), killer.get("Name", "Unknown"), font=font(34, True), fill=GREEN)
    draw.text((55, 83), killer.get("GuildName") or "Без гильдии", font=font(18), fill=MUTED)
    draw.text((WIDTH-55, 38), victim.get("Name", "Unknown"), font=font(34, True), fill=RED, anchor="ra")
    draw.text((WIDTH-55, 83), victim.get("GuildName") or "Без гильдии", font=font(18), fill=MUTED, anchor="ra")

    def gear_grid(items, left):
        for i, (slot, item) in enumerate(items[:10]):
            col, row = i % 3, i // 3
            x = left + col * 104
            y = 132 + row * 91
            draw_item(draw, image, x, y, item, 68)
            draw.text((x + 34, y + 71), slot, font=font(10), fill=MUTED, anchor="mt")
    gear_grid(killer_gear, 55)
    gear_grid(victim_gear, WIDTH - 55 - 3*104 + 36)

    # Center stats
    cx = WIDTH // 2
    draw.text((cx, 65), "FAME", font=font(16, True), fill=MUTED, anchor="mm")
    draw.text((cx, 112), f"{int(fame):,}".replace(",", " "), font=font(39, True), fill=GOLD, anchor="mm")
    draw.text((cx, 185), "УРОН УЧАСТНИКОВ", font=font(15, True), fill=MUTED, anchor="mm")
    draw.text((cx, 228), short_number(total_damage), font=font(32, True), fill=WHITE, anchor="mm")
    area = event.get("KillArea") or "Место не указано"
    draw.text((cx, 290), str(area).replace("_", " "), font=font(16), fill=MUTED, anchor="mm")
    timestamp = event.get("TimeStamp") or event.get("Timestamp") or ""
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        timestamp = dt.strftime("%d.%m.%Y %H:%M UTC")
    except Exception:
        pass
    draw.text((cx, 330), timestamp or "Время неизвестно", font=font(14), fill=MUTED, anchor="mm")
    draw.text((cx, 365), guild_name, font=font(17, True), fill=GREEN, anchor="mm")

    # IP summary band
    draw.rectangle((0, 410, WIDTH, 482), fill=(30, 32, 36))
    kip = (killer.get("AverageItemPower") or 0)
    vip = (victim.get("AverageItemPower") or 0)
    draw.text((55, 430), f"IP УБИЙЦЫ   {float(kip):.0f}", font=font(22, True), fill=WHITE)
    draw.text((WIDTH-55, 430), f"IP ЖЕРТВЫ   {float(vip):.0f}", font=font(22, True), fill=WHITE, anchor="ra")
    draw.text((WIDTH//2, 447), f"СОБЫТИЕ #{event.get('EventId', '—')}", font=font(14), fill=MUTED, anchor="mm")

    # Participants lower-left; inventory lower-right
    top = 510
    left_w = 650
    draw.rounded_rectangle((28, top, left_w, height-28), radius=14, fill=PANEL)
    draw.rounded_rectangle((left_w+18, top, WIDTH-28, height-28), radius=14, fill=PANEL)
    draw.text((55, top+24), "УЧАСТНИКИ БОЯ · ИМПАКТ", font=font(22, True), fill=GOLD)
    draw.text((left_w+45, top+24), f"ИНВЕНТАРЬ ЖЕРТВЫ · {len(inventory)} ПРЕДМ.", font=font(21, True), fill=GOLD)

    y = top + 72
    if not participants:
        draw.text((55, y), "Данные об участниках не предоставлены API", font=font(16), fill=MUTED)
    for p in participants:
        name = str(p["name"])[:28]
        draw.text((55, y), name, font=font(16, True), fill=WHITE)
        damage_text = f"{short_number(p['damage'])} урона  ·  {p['percent']:.1f}%"
        draw.text((left_w-22, y), damage_text, font=font(15), fill=GREEN, anchor="ra")
        bar_x1, bar_x2 = 55, left_w-22
        bar_y = y + 25
        draw.rounded_rectangle((bar_x1, bar_y, bar_x2, bar_y+7), radius=4, fill=(54, 57, 62))
        if total_damage > 0:
            end = bar_x1 + int((bar_x2-bar_x1) * min(100, p["percent"]) / 100)
            if end > bar_x1:
                draw.rounded_rectangle((bar_x1, bar_y, end, bar_y+7), radius=4, fill=GREEN)
        y += 42

    # Render every inventory item in rows, with labels but no invented market prices.
    inv_x0 = left_w + 45
    inv_y0 = top + 72
    for i, item in enumerate(inventory):
        col, row = i % 8, i // 8
        x = inv_x0 + col * 82
        yy = inv_y0 + row * 108
        draw_item(draw, image, x, yy, item, 62)
        label = item_label(item)
        if len(label) > 13:
            label = label[:12] + "…"
        draw.text((x+31, yy+67), label, font=font(9), fill=MUTED, anchor="mt")

    draw.text((55, height-18), "Данные предметов и импакта — из Albion API. Рыночные цены пока не рассчитываются.", font=font(11), fill=(112, 115, 121), anchor="ls")
    output = io.BytesIO()
    image.convert("RGB").save(output, format="PNG", optimize=True)
    return output.getvalue()
