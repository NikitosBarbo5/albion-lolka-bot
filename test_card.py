import os
from card import make_card
from bot import send_card

if not os.environ.get("LOLKA_WEBHOOK_URL"):
    raise RuntimeError("LOLKA_WEBHOOK_URL is missing")

event = {
    "EventId": 999999999,
    "TimeStamp": "2026-12-03T12:00:00Z",
    "KillArea": "OPEN_WORLD",
    "TotalVictimKillFame": 371492,
    "Killer": {
        "Name": "AlbionTest_Killer",
        "GuildName": "B_E_A_R_S",
        "AverageItemPower": 1232,
        "Equipment": {
            "MainHand": {"Type": "T8_2H_CLAYMORE", "Quality": 2},
            "Head": {"Type": "T8帽子"},
            "Armor": {"Type": "T8_ARMOR_PLATE_SET1"},
            "Shoes": {"Type": "T8_SHOES_PLATE_SET1"},
            "Cape": {"Type": "T7_CAPE"}
        }
    },
    "Victim": {
        "Name": "AlbionTest_Victim",
        "GuildName": "Test Guild",
        "AverageItemPower": 1297,
        "Equipment": {
            "MainHand": {"Type": "T8_2H_AXE"},
            "Head": {"Type": "T8_HEAD_LEATHER_SET1"},
            "Armor": {"Type": "T8_ARMOR_LEATHER_SET1"},
            "Shoes": {"Type": "T8_SHOES_LEATHER_SET1"}
        },
        "Inventory": [
            {"Type": "T8_BAG", "Count": 1},
            {"Type": "T7_POTION_HEAL", "Count": 5},
            {"Type": "T8_MEAL_OMELETTE", "Count": 3}
        ]
    },
    "Participants": [
        {"Name": "AlbionTest_Killer", "GuildName": "B_E_A_R_S", "DamageDone": 4485},
        {"Name": "GuildMate_One", "GuildName": "B_E_A_R_S", "DamageDone": 2500},
        {"Name": "GuildMate_Two", "GuildName": "B_E_A_R_S", "DamageDone": 1200}
    ]
}

png = make_card(event, "B_E_A_R_S")
send_card("🧪 ТЕСТ КАРТОЧКИ — это тестовое событие, не реальное убийство.", png)
print("Тестовая карточка отправлена.")
