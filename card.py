import io
import urllib.parse
import urllib.request
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

# Wide layout leaves room for large, game-like inventory slots.
WIDTH = 1800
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
    name = item.get("Type") or item.get("type") or "Предмет"
    count = item.get("Count", item.get("count", 1)) or 1
    return f"{name} ×{count}" if count and count != 1 else str(name)

def item_icon(item, size=92):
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
        with urllib.request.urlopen(req, timeout=10) as response:
            icon = Image.open(io.BytesIO(response.read())).convert("RGBA")
        icon.thumbnail((size, size))
        return icon
    except Exception as error:
        print(f"Не удалось загрузить иконку {item_type}: {error}")
        return None

def draw_item(draw, image, x, y, item, size=96):
    # Square slot similar to the in-game inventory, with a clear border.
    draw.rounded_rectangle(
        (x, y, x + size, y + size), radius=10,
        fill=(35, 38, 43), outline=(91, 96, 105), width=3
    )
    icon = item_icon(item, size - 8)
    if icon:
        image.alpha_composite(icon, (x + (size-icon.width)//2, y + (size-icon.height)//2))
    else:
        draw.text((x + size//2, y + size//2), "?", font=font(30, True), fill=GOLD, anchor="mm")
    count = (item or {}).get("Count", 1)
    if count and count > 1:
        badge_w = max(30, 14 + len(str(count))*15)
        draw.rounded_rectangle(
            (x + size - badge_w - 3, y + size - 29, x + size - 3, y + size - 3),
            radius=5, fill=(8, 9, 11), outline=(100, 103, 109), width=1
        )
        draw.text((x + size - badge_w//2 - 3, y + size - 16), str(count),
                  font=font(16, True), fill=WHITE, anchor="mm")

def get_gear(player):
    equipment = player.get("Equipment") or {}
    # Positions imitate the character equipment arrangement in Albion.
    slots = [
        ("Head", 1, 0), ("MainHand", 0, 1), ("Armor", 1, 1),
        ("OffHand", 2, 1), ("Shoes", 1, 2), ("Bag", 0, 3),
        ("Mount", 1, 3), ("Cape", 2, 3), ("Potion", 0, 4), ("Food", 2, 4)
    ]
    return [(name, equipment.get(name), col, row) for name, col, row in slots if equipment.get(name)]

def get_participants(event):
    cleaned = []
    for p in event.get("Participants") or []:
        if not isinstance(p, dict):
            continue
        damage = p.get("DamageDone", p.get("damageDone", 0)) or 0
        try:
            damage = float(damage)
        except (TypeError, ValueError):
            damage = 0
        cleaned.append({
            "name": p.get("Name") or p.get("name") or "Unknown",
            "damage": damage,
            "guild": p.get("GuildName") or ""
        })
    if not cleaned:
        for p in event.get("GroupMembers") or []:
            if isinstance(p, dict):
                cleaned.append({
                    "name": p.get("Name") or "Unknown",
                    "damage": 0,
                    "guild": p.get("GuildName") or ""
                })
    cleaned.sort(key=lambda x: x["damage"], reverse=True)
    total = sum(p["damage"] for p in cleaned)
    for p in cleaned:
        p["percent"] = p["damage"] / total * 100 if total else 0
    return cleaned, total

def draw_gear_panel(image, draw, player, x, y, width, title_color):
    name = player.get("Name", "Unknown")
    draw.text((x, y), name, font=font(35, True), fill=title_color)
    draw.text((x, y+48), player.get("GuildName") or "Без гильдии", font=font(19), fill=MUTED)
    gear = get_gear(player)
    cell = 104
    gap = 16
    grid_width = 3*cell + 2*gap
    start_x = x + (width-grid_width)//2
    start_y = y + 100
    slot_names = {
        "Head":"Голова", "MainHand":"Оружие", "Armor":"Броня",
        "OffHand":"Левая рука", "Shoes":"Обувь", "Bag":"Сумка",
        "Mount":"Маунт", "Cape":"Плащ", "Potion":"Зелье", "Food":"Еда"
    }
    for slot, item, col, row in gear:
        sx = start_x + col*(cell+gap)
        sy = start_y + row*(cell+gap)
        draw_item(draw, image, sx, sy, item, cell)
        draw.text((sx+cell//2, sy+cell+3), slot_names.get(slot, slot),
                  font=font(12), fill=MUTED, anchor="mt")

def make_card(event, guild_name="B_E_A_R_S"):
    killer = event.get("Killer") or {}
    victim = event.get("Victim") or {}
    fame = event.get("TotalVictimKillFame", 0) or 0
    participants, total_damage = get_participants(event)
    inventory = [x for x in (victim.get("Inventory") or []) if isinstance(x, dict) and x.get("Type")]

    # Large inventory cells: 10 columns, each item gets a 96px square.
    inv_columns = 10
    inv_cell = 96
    inv_gap_x = 13
    inv_gap_y = 32
    inv_rows = max(1, (len(inventory)+inv_columns-1)//inv_columns)
    participant_height = max(150, len(participants)*58 + 110)
    inventory_height = inv_rows*(inv_cell+inv_gap_y) + 115
    bottom_height = max(participant_height, inventory_height)
    top_height = 730
    height = top_height + bottom_height + 55

    image = Image.new("RGBA", (WIDTH, height), BG+(255,))
    draw = ImageDraw.Draw(image)

    # Three upper columns: killer equipment, event stats, victim equipment.
    draw.rectangle((0, 0, WIDTH, top_height-20), fill=(20, 21, 23))
    third = WIDTH//3
    draw.line((third, 28, third, top_height-45), fill=(58, 60, 64), width=2)
    draw.line((2*third, 28, 2*third, top_height-45), fill=(58, 60, 64), width=2)

    draw_gear_panel(image, draw, killer, 48, 34, third-90, GREEN)
    draw_gear_panel(image, draw, victim, 2*third+42, 34, third-90, RED)

    cx = WIDTH//2
    draw.text((cx, 88), "СЛАВА", font=font(19, True), fill=MUTED, anchor="mm")
    draw.text((cx, 145), f"{int(fame):,}".replace(",", " "), font=font(47, True), fill=GOLD, anchor="mm")
    draw.text((cx, 245), "ИМПАКТ ГРУППЫ", font=font(18, True), fill=MUTED, anchor="mm")
    draw.text((cx, 298), short_number(total_damage), font=font(38, True), fill=WHITE, anchor="mm")
    draw.text((cx, 385), str(event.get("KillArea") or "Место не указано").replace("_", " "),
              font=font(20), fill=MUTED, anchor="mm")
    timestamp = event.get("TimeStamp") or event.get("Timestamp") or ""
    try:
        timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).strftime("%d.%m.%Y %H:%M UTC")
    except Exception:
        pass
    draw.text((cx, 435), timestamp or "Время неизвестно", font=font(17), fill=MUTED, anchor="mm")
    draw.text((cx, 505), guild_name, font=font(25, True), fill=GREEN, anchor="mm")

    # Large, clearly separated IP strip.
    band_y = top_height-92
    draw.rectangle((0, band_y, WIDTH, top_height-20), fill=(31, 33, 37))
    draw.text((55, band_y+23), f"IP УБИЙЦЫ   {float(killer.get('AverageItemPower') or 0):.0f}",
              font=font(25, True), fill=WHITE)
    draw.text((WIDTH-55, band_y+23), f"IP ЖЕРТВЫ   {float(victim.get('AverageItemPower') or 0):.0f}",
              font=font(25, True), fill=WHITE, anchor="ra")
    draw.text((cx, band_y+34), f"СОБЫТИЕ #{event.get('EventId', '—')}",
              font=font(16), fill=MUTED, anchor="mm")

    # Bottom-left: participant impact. Bottom-right: inventory grid like Albion.
    panel_y = top_height
    left_width = 590
    margin = 30
    draw.rounded_rectangle((margin, panel_y, left_width, height-28), radius=16, fill=PANEL)
    draw.rounded_rectangle((left_width+18, panel_y, WIDTH-margin, height-28), radius=16, fill=PANEL)
    draw.text((55, panel_y+25), "УЧАСТНИКИ БОЯ · ИМПАКТ", font=font(23, True), fill=GOLD)
    draw.text((left_width+48, panel_y+25), f"ИНВЕНТАРЬ ЖЕРТВЫ · {len(inventory)} ПРЕДМЕТОВ",
              font=font(23, True), fill=GOLD)

    py = panel_y+82
    if not participants:
        draw.text((55, py), "Данные об участниках не предоставлены API", font=font(17), fill=MUTED)
    for p in participants:
        draw.text((55, py), str(p["name"])[:26], font=font(17, True), fill=WHITE)
        draw.text((left_width-22, py),
                  f"{short_number(p['damage'])}  ·  {p['percent']:.1f}%",
                  font=font(16), fill=GREEN, anchor="ra")
        bx1, bx2, by = 55, left_width-22, py+29
        draw.rounded_rectangle((bx1, by, bx2, by+8), radius=4, fill=(54, 57, 62))
        if total_damage > 0 and p["percent"] > 0:
            end = bx1 + int((bx2-bx1)*min(100, p["percent"])/100)
            draw.rounded_rectangle((bx1, by, max(bx1+2, end), by+8), radius=4, fill=GREEN)
        py += 58

    # Inventory slots are larger and laid out in a uniform grid.
    inv_x0 = left_width+48
    inv_y0 = panel_y+82
    inv_panel_width = WIDTH-margin-(left_width+48)
    grid_width = inv_columns*inv_cell + (inv_columns-1)*inv_gap_x
    # Center the inventory grid inside its panel.
    inv_x0 += max(0, (inv_panel_width-grid_width)//2)
    for i, item in enumerate(inventory):
        col, row = i % inv_columns, i // inv_columns
        x = inv_x0 + col*(inv_cell+inv_gap_x)
        yy = inv_y0 + row*(inv_cell+inv_gap_y)
        draw_item(draw, image, x, yy, item, inv_cell)
        label = item_label(item)
        if len(label) > 16:
            label = label[:15] + "…"
        draw.text((x+inv_cell//2, yy+inv_cell+5), label, font=font(11), fill=MUTED, anchor="mt")

    draw.text((35, height-13),
              "Иконки и предметы — данные Albion API. Рыночные цены пока не рассчитываются.",
              font=font(12), fill=(112, 115, 121), anchor="ls")
    output = io.BytesIO()
    image.convert("RGB").save(output, format="PNG", optimize=True)
    return output.getvalue()
