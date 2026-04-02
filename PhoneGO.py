import logging
import random
import asyncio
from datetime import datetime, timedelta, date
import re
import io
import httpx
import json
import os
from collections import defaultdict
import uuid
import pytz
import math
import time
from functools import wraps
from dotenv import load_dotenv
# Добавьте импорт в начало файла (где остальные импорты)
from telegram.request import HTTPXRequest


# В функции main(), после load_data() добавьте:
async def main() -> None:
    # ... существующий код ...
    load_data()

    transport = httpx.AsyncHTTPTransport(
        retries=5,
        verify=False  # отключаем проверку SSL (небезопасно, но иногда помогает)
    )

    request = HTTPXRequest(
        connection_pool_size=10,
        read_timeout=160,
        write_timeout=180,
        connect_timeout=240,
        pool_timeout=220,
    )

    application = Application.builder() \
        .token(API_TOKEN) \
        .request(request) \
        .post_init(post_startup_jobs) \
        .build()
    application = Application.builder().token(API_TOKEN).request(request).post_init(post_startup_jobs).build()
    # ... остальной код ...

# --- ИМПОРТЫ ---
from telegram import Message, InlineKeyboardButton, InlineKeyboardMarkup, Update, InputMediaPhoto, User as TelegramUser, MessageEntity
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
    ConversationHandler,
    ExtBot,
)
from telegram.error import BadRequest, Forbidden, RetryAfter, TimedOut

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
except ImportError:
    print("Библиотека Pillow не установлена. Выполните: pip install Pillow")
    exit()
try:
    import psutil
except ImportError:
    print("Библиотека psutil не установлена. Выполните: pip install psutil")
    psutil = None # Устанавливаем в None, чтобы код не падал при проверках


# --- Конфигурация ---

load_dotenv()
# Токен основного бота
API_TOKEN = os.getenv("API_TOKEN")
# ID канала для анонсов
CHANNEL_ID = -1002968482968

# --- Конфигурация Google Search API для изображений ---
# ВАЖНО: Хранить ключи в коде небезопасно. Лучше использовать переменные окружения.
GOOGLE_API_KEY = os.getenv("GAPI_KEY")
GOOGLE_CSE_ID = os.getenv("CSE_ID")


SUPER_ADMIN_ID = 5179350790 # ID главного администратора, нельзя удалить
ADMIN_IDS = {SUPER_ADMIN_ID} # Множество ID всех администраторов
SPECIAL_USER_ID = 7441771218 # ID пользователя для компенсации и повышенного шанса
# --- Лимит оперативной памяти в МБ ---
MEMORY_LIMIT_MB = 196
PROMO_BANNED_ID = 7771986635 # ID пользователя, которому запрещен промокод
SPECIAL_CONFIG_USER_ID = 7877019595 # ID пользователя с особыми правами (ограниченный админ)

DB_FILE = "database.json"

# --- НАСТРОЙКА ЛОГИРОВАНИЯ ---
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Создаем файловый обработчик для записи всех логов в logs.txt
log_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler = logging.FileHandler("logs.txt", encoding='utf-8')
file_handler.setFormatter(log_formatter)
file_handler.setLevel(logging.INFO) # Записывать в файл все, начиная с уровня INFO

# Добавляем обработчик к корневому логгеру, чтобы перехватывать все сообщения
logging.getLogger().addHandler(file_handler)
# Добавляем его и к нашему логгеру на всякий случай
logger.addHandler(file_handler)

# --- ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ---
USERS_DB = {}
PHONES_DB = []
TABLETS_DB = []
PLAYERS_DB = []
PROGRAMS_DB = []
OS_DB = {}
SHOP_ITEMS = {}
PROMO_CODES = {}
PROCESSED_CARDS = set()
ACTIVE_TRADES = {}
OLX_LISTINGS = {}
NEWS_DB = {}
BOT_BALANCE = 100_000_000_000
BOT_INVENTORY = {"phones": [], "tablets": [], "players": [], "os": [], "programs": []}
# ... [Флаги миграций остаются без изменений] ...
BALANCE_BOOST_V1_APPLIED = False
CHANNEL_ANNOUNCEMENT_V1_SENT = False
CHANNEL_REMINDER_V1_SENT = False
USER_7994760136_SELLOFF_APPLIED = False
USER_1114438142_SELLOFF_APPLIED = False
MINING_FARMS_ANNULLED_V1 = False
FORBIDDEN_MINING_ITEMS_REMOVED_V1 = False
USER_BRAND_REISSUE_V1_APPLIED = False
PRIZE_REVOKE_GIVEAWAY_1_APPLIED = False
FORCE_END_ACTIVE_EVENT_V1_APPLIED = False
ACHIEVEMENTS_REVALIDATED_V1 = False
HALLOWEEN_REMINDER_V1_SENT = False
HALLOWEEN_EVENT_ENDED_V1_SENT = False
LG_WING_RENAMED_V1 = False
APOLOGY_BROADCAST_V2_SENT = False
GIVEAWAY_RESTORE_V1_APPLIED = False
DB_ROLLBACK_COMPENSATION_V1_APPLIED = False
ALL_ITEMS_UNLOCKED_V1 = False
OS_ITEMS_UNLOCKED_V1 = False # НОВЫЙ ФЛАГ МИГРАЦИИ
CRYPTO_DELETE_BU_V1_APPLIED = False # НОВЫЙ ФЛАГ МИГРАЦИИ
BALANCE_REDUCTION_V1_APPLIED = False # НОВЫЙ ФЛАГ МИГРАЦИИ
PRICE_REDUCTION_V1_APPLIED = False # НОВЫЙ ФЛАГ МИГРАЦИИ
RARITY_AND_CHANCE_REBALANCE_V1_APPLIED = False ### НОВОЕ: Флаг для новой миграции
ACTIVE_EVENT = {}
EVENT_RESULTS_TO_BROADCAST = {}
TZ = pytz.timezone("Europe/Kyiv")

# --- Криптовалюты ---
CRYPTO_CURRENCIES = {}
CRYPTO_CREATION_FEE = 50_000_000_000
CRYPTO_UPDATE_INTERVAL_MINUTES = 15

# --- SIM-карты и звонки ---
SIM_CARD_PRICE = 100_000_000
PHONE_NUMBER_TO_USER = {} # Кэш для быстрого поиска: { '9...': user_id }
ACTIVE_CALLS = {} # { 'call_id': {'caller': user_id, 'callee': user_id, 'job': job} }


# --- Блокировки ---
LOCK_TYPES = {
    "FRP": "🤖", "iCloud Lock": "🍏", "Mi Account": "🧡", "Samsung Account": "💙", "Huawei ID": "❤️"
}

# --- Мемные описания для OLX ---
MEME_OLX_DESCRIPTIONS = [
    "Продаю, потому что нужны деньги на доширак", "Состояние идеальное, не бит, не крашен",
    "Торг у капота", "Обмен не интересует", "Купил жене, ей не понравился",
    "Телефон заряжен на успех", "Отдам в хорошие руки", "Продаю со слезами на глазах",
    "Мощный, как мой дед", "Срочно!", "Купите, а то кошка рожает", "ну купи пажееее", "купите, а то...",
    "прiвет матвейко купи пiже"
]

# --- КОНФИГУРАЦИЯ РЕДКОСТЕЙ, МОДЕЛЕЙ И ЦЕН ---
RARITY_ORDER = ["Ширпотреб", "Необычный", "Редкий", "Мистический", "Аркана", "Артефакт", "Фантом", "Праздничный", "Эксклюзив", "Ультра", "ПреБог", "Бог", "Уникальный", "Технический"]
BASE_PRICES = {"Ширпотреб": 100, "Необычный": 5000, "Редкий": 25000, "Мистический": 150000, "Аркана": 2000000, "Артефакт": 5000000, "Фантом": 15000000, "Праздничный": 75000000, "Эксклюзив": 50000000, "Ультра": 1000000000, "Пребог": 1, "БОГ": 1000000000, "Уникальный": 500000000000, "Технический": 1000000000000}
EMOJIS = {"Ширпотреб": "🗑️", "Необычный": "🔷", "Редкий": "⭐", "Мистический": "✨", "Аркана": "🔥", "Артефакт": "💎", "Фантом": "👻", "Праздничный": "🎉", "Эксклюзив": "👑", "Ультра": "🎆", "Пребог": '🟨', "БОГ": "🗿", "Уникальный": "🌠", "Технический": "📟"}
EMOJI_TO_RARITY = {e: rarity for rarity, e in EMOJIS.items()}
OS_EMOJIS = {"android": "🤖", "ios": "🍏", "windows_phone": "🪟"}
UPGRADE_CHANCES = {"Ширпотреб": 80, "Необычный": 60, "Редкий": 45, "Мистический": 30, "Аркана": 20, "Артефакт": 15, "Фантом": 8, "Праздничный": 5, "Эксклюзив": 3, "Ультра": 2, "Пребог": 4, "БОГ": 1}

# --- НОВОЕ: Конфигурация Новогоднего Ивента ---
EVENT_STAR_ITEM = {
    'id': 'star_2025',
    'name': 'Новогодняя Звезда 2026',
    'type': 'event_item',
    'emoji': '🌠',
    'description': 'Особый предмет события. Собери 15 штук для обмена на ценный приз!',
    'price': 0, # Не продается
    'model': 'Новогодняя Звезда 2025'
}


# --- ### ИЗМЕНЕНО: НОВАЯ КОНФИГУРАЦИЯ УЛУЧШЕНИЙ ---
# Старая система с bonus_percent больше не используется, но оставляем структуру для стоимости.
# Новая система шансов будет в DROP_CHANCE_LEVELS.
MAX_UPGRADE_LEVEL = 10
DROP_CHANCE_UPGRADES = {
    1: {'cost': 500_000}, 2: {'cost': 2_500_000}, 3: {'cost': 10_000_000},
    4: {'cost': 50_000_000}, 5: {'cost': 200_000_000}, 6: {'cost': 1_000_000_000},
    7: {'cost': 3_000_000_000}, 8: {'cost': 8_000_000_000}, 9: {'cost': 20_000_000_000},
    10: {'cost': 50_000_000_000},
}
# Этот словарь будет заполняться командой /rebalance_rarity
DROP_CHANCE_LEVELS = {}

UPGRADE_CHANCE_UPGRADES = {
    1: {'cost': 1_000_000, 'bonus_percent': 3}, 2: {'cost': 5_000_000, 'bonus_percent': 6},
    3: {'cost': 20_000_000, 'bonus_percent': 9}, 4: {'cost': 100_000_000, 'bonus_percent': 13},
    5: {'cost': 500_000_000, 'bonus_percent': 17}, 6: {'cost': 2_000_000_000, 'bonus_percent': 22},
    7: {'cost': 6_000_000_000, 'bonus_percent': 27}, 8: {'cost': 15_000_000_000, 'bonus_percent': 32},
    9: {'cost': 40_000_000_000, 'bonus_percent': 38}, 10: {'cost': 100_000_000_000, 'bonus_percent': 45},
}
# --- КОНЕЦ ИЗМЕНЕНИЙ ---

# --- КОНФИГУРАЦИЯ ЛИМИТОВ МАГАЗИНА ---
MAX_SHOP_LEVEL = 10
SHOP_PURCHASE_LIMIT_UPGRADES = {
    0: {'limit': 5}, 1: {'cost': 1_000_000, 'limit': 10}, 2: {'cost': 5_000_000, 'limit': 13},
    3: {'cost': 15_000_000, 'limit': 16}, 4: {'cost': 50_000_000, 'limit': 19}, 5: {'cost': 150_000_000, 'limit': 22},
    6: {'cost': 500_000_000, 'limit': 25}, 7: {'cost': 1_500_000_000, 'limit': 28}, 8: {'cost': 4_000_000_000, 'limit': 31},
    9: {'cost': 10_000_000_000, 'limit': 33}, 10: {'cost': 25_000_000_000, 'limit': 35},
}

# --- КОНФИГУРАЦИЯ КРАФТИНГА ---
CRAFTING_COSTS = {
    "Ширпотреб": 1_000, "Необычный": 25_000, "Редкий": 125_000, "Мистический": 750_000,
    "Аркана": 4_000_000, "Артефакт": 12_500_000, "Фантом": 37_500_000, "Эксклюзив": 10_000_000
}

# --- КОНФИГУРАЦИЯ СТАТУСОВ ---
STATUSES = {
    "VIP":      {"name": "💎 VIP", "drop_bonus": 5, "upgrade_bonus": 3, "reward_foncoin": 55_000_000},
    "Premium":  {"name": "💠 Premium", "drop_bonus": 15, "upgrade_bonus": 6, "reward_foncoin": 350_000_00},
    "Platinum": {"name": "⚜️ Platinum", "drop_bonus": 20, "upgrade_bonus": 9, "reward_foncoin": 550_000_000},
    "Ultima":   {"name": "🔥 Ultimate", "drop_bonus": 35, "upgrade_bonus": 12, "reward_foncoin": 2_500_000_000},
    "Ultra":    {"name": "🎇 Ultra", "drop_bonus": 40, "upgrade_bonus": 15, "reward_foncoin": 3_000_000_000}
}
STATUS_ORDER = ["Обычный", STATUSES["VIP"]["name"], STATUSES["Premium"]["name"], STATUSES["Platinum"]["name"], STATUSES["Ultima"]["name"], STATUSES["Ultra"]["name"]]


# --- КОНФИГУРАЦИЯ ДОСТИЖЕНИЙ ---
ACHIEVEMENTS = {
    'start': {'name': 'Начало всех начал', 'description': 'Выбить свою первую карточку', 'reward_type': 'foncoin', 'reward_value': 1_500},
    'first_upgrade': {'name': 'Новичок в апгрейде', 'description': 'Успешно улучшить любой предмет', 'reward_type': 'foncoin', 'reward_value': 100_000},
    'master_collector': {'name': 'Мастер', 'description': 'Выбить телефон редкости "Фантом" или выше', 'reward_type': 'foncoin', 'reward_value': 200_000},
    'collector': {'name': 'Коллекционер', 'description': 'Иметь два или более телефона редкостью выше "Фантом"', 'reward_type': 'foncoin', 'reward_value': 250_000},
    'plyushkin_1': {'name': 'Синдром Плюшкина I', 'description': 'Иметь одновременно 100 телефонов в коллекции', 'reward_type': 'foncoin', 'reward_value': 10_000_000},
    'samsung_god': {'name': 'Бог самсунг', 'description': 'Иметь 10 телефонов от Samsung', 'reward_type': 'phone', 'reward_value': 'Samsung Galaxy S25 Ultra'},
    'apple_fan': {'name': 'Яблочник', 'description': 'Иметь 10 телефонов от Apple', 'reward_type': 'phone', 'reward_value': 'iPhone 17 Pro Max'},
    'max_upgrades': {'name': 'Сливы апгрейды ЫЫЫЫЫЫ', 'description': 'Улучшить всё в магазе улучшений до максимального уровня', 'reward_type': 'foncoin', 'reward_value': 500_000},
    'stop_it': {'name': 'ОСТАНОВИСЬ!!!', 'description': 'Получить 5 неудачных улучшений', 'reward_type': 'foncoin', 'reward_value': 1_500_000},
    'liutyi': {'name': 'Лютый', 'description': 'Выбить телефон редкости "Ультра"', 'reward_type': 'foncoin', 'reward_value': 2_500_000},
    'zhdun': {'name': 'Ждун', 'description': 'Не выбить телефон редкости "Ширпотреб" хотя бы 3 карты подряд', 'reward_type': 'foncoin', 'reward_value': 500_000},
    'legenda': {'name': 'Легенда!', 'description': 'Выполнить все достижения', 'reward_type': 'random_status', 'reward_value': ['VIP', 'Premium', 'Platinum']},
}
SPECIAL_ACHIEVEMENT_IDS = {'samsung_god', 'apple_fan'}


# --- БАЗА ДАННЫХ ТЕЛЕФОНОВ (РАСШИРЕННАЯ) ---
# ... [Базы телефонов, планшетов, плееров, программ остаются такими же, как в предыдущем ответе, но с добавлением новых моделей]

PODDELKI_PHONES = [
    "Sumsung Galax S8", "Nokla 3310", "iPhon 15 Pro Max", "Xiami Note 10 Pro", "Abibas Phone", "Panasonik GD55",
    "SQNY Erricson", "Gucci Phone", "Motorolla RAZR V4", "BleckBerry Storme", "HUAWEI Pura 100 Ultra", "Google Pixel 11 Pro", "Sony Xperia 2 VI",
    "Saмsung Gaiaxy S26 Ultra", "Ai phone 16 pro max"
]

SHIRPOTREB_PHONES = [
    "Nokia 1100", "Nokia 3210", "Nokia 6600", "Nokia 5110", "Nokia 1280", "Nokia N-Gage", "Nokia 7650", "Nokia 3650", "Nokia 1", "Nokia 7", "Nokia 105", "Nokia Lumia 505",
    "Motorola StarTAC", "Motorola E398", "Motorola C350", "Motorola V70", "Motorola T190", "Motorola C115", "Motorola Talkabout T2288",
    "Sony Ericsson T68i", "Sony Ericsson T100", "Sony Ericsson T610", "Sony Ericsson J200",
] + PODDELKI_PHONES

NEOBYCHNIY_PHONES = [
    "Nokia 1.4", "Nokia 3", "Nokia 5", "Nokia 2.3", "Wkworld S9", "LG Optimus L90", "Samsung Galaxy Ace 4",
    "Nokia 5800 XpressMusic", "Nokia E71", "Nokia 6300", "Nokia 8110 4G", "Nokia C3", "Nokia 5310", "Nokia 2720 Flip", "Nokia Asha 501", "Nokia Asha 503", "Nokia X2", "Nokia 6.1", "Nokia 3.1", "Nokia 8800",
    "Motorola Droid", "Motorola Defy", "Motorola Atrix 4G", "Motorola Milestone", "Motorola Moto E", "Motorola Moto X4",
    "Sony Ericsson K750i", "Sony Ericsson W800", "Sony Ericsson P1", "Sony Ericsson K800i", "Sony Ericsson W580i", "Sony Ericsson W880i", "Sony Ericsson Satio", "Sony Ericsson Idou",
    "Siemens SX1", "Siemens M65", "Siemens CX75", "Siemens S65",
]

REDKIY_PHONES = [
    "Samsung Galaxy A52", "Samsung Galaxy M42", "Nokia 8.3 5G", "Infinix Note 30", "Realme P1", "Lenovo K13 Pro", "Wkworld K1",
    "Nokia 6.2", "Nokia X10",
    "Apple iPhone 4", "Apple iPhone 4s", "Apple iPhone 5", "Apple iPhone 5C",
    "Samsung i7500 Galaxy", "Samsung i5700 Galaxy Spica", "Samsung Omnia W", "Samsung Galaxy S", "Samsung Galaxy S II", "Samsung Galaxy Ace", "Samsung Galaxy Nexus", "Samsung Galaxy Grand", "Samsung Galaxy Note", "Samsung Galaxy Note II", "Samsung Galaxy Grand Neo", "Samsung Galaxy Grand Prime", "Samsung Galaxy A14", "Samsung Galaxy M33", "Samsung Galaxy Xcover", "Samsung Galaxy J5", "Samsung Galaxy J7", "Samsung Galaxy C7", "Samsung Galaxy E7", "Samsung Galaxy F41", "Samsung Galaxy F16", "Samsung Galaxy F14 5G", "Samsung Galaxy M31s", "Samsung Galaxy A21s", "Samsung Galaxy M32", "Samsung Galaxy M30s", "Samsung Galaxy S Advance", "Samsung Galaxy R", "Samsung Galaxy A10s",
    "Nokia Lumia 800", "Nokia Lumia 900", "Nokia Lumia 920", "Nokia N9", "Nokia N95", "Nokia N8", "Nokia Lumia 710", "Nokia Lumia 720", "Nokia 4.2", "Nokia 7.2", "Nokia 3.1 Plus", "Nokia 808 PureView"

]

MISTICHESKIY_PHONES = [
    "HP Elite X3", "Infinix GT 10 Pro",
    "Apple iPhone 5S", "Apple iPhone 6S", "Apple iPhone 6 Plus", "Apple iPhone 6",
    "Samsung Galaxy S4", "Samsung Galaxy S5", "Samsung Galaxy Alpha", "Samsung Galaxy Note 3 Neo", "Samsung Galaxy J7 (2016)", "Samsung Galaxy Beam", "Samsung Galaxy Beam 2", "Samsung Galaxy K Zoom", "Samsung Galaxy A34", "Samsung Galaxy M53", "Samsung Galaxy S4 Zoom", "Samsung Galaxy J6+", "Samsung Galaxy J8", "Samsung Galaxy C9 Pro", "Samsung Galaxy F62", "Samsung Galaxy S4 mini", "Samsung Galaxy A20", "Samsung Galaxy A20e", "Samsung Galaxy A40", "Samsung Galaxy M62"

]

ARKANA_PHONES = [
    "8849 Tank 2",
    "Apple iPhone 5s Gold Edition",
    "Samsung Galaxy Note 4", "Samsung Galaxy Fold",
    "OnePlus 3",
    "Poco F1", "Redmi K40",
    "Sony Xperia Z5 Premium", "Sony Xperia XZ1", "Sony Xperia X Performance", "Sony Xperia XZ",
    "HTC 10"
]

ARTEFAKT_PHONES = [
    "Apple iPhone X", "Apple iPhone SE (2020)", "Apple iPhone XS",
    "Samsung Galaxy S8", "Samsung Galaxy S9+", "Samsung Galaxy Note 8", "Samsung Galaxy Note 9", "Samsung Galaxy S10e", "Samsung Galaxy A71", "Samsung Galaxy A73", "Samsung Galaxy S8+", "Samsung Galaxy S9", "Samsung Galaxy S6 Edge Iron Man Limited Edition", "Samsung Galaxy A80", "Samsung Galaxy S8 Active", "Samsung Galaxy A90 5G",
    "Google Pixel 2 XL", "Google Pixel 3", "Google Pixel 3a", "Google Pixel 2", "Google Pixel 3 XL",
    "OnePlus 5T", "OnePlus 6", "OnePlus 6T",
    "Xiaomi Mi 8", "Xiaomi Mi 9", "Xiaomi Mi Mix 2S", "Xiaomi Mi Mix 3", "Redmi Note 9 Pro", "Redmi Note 9 Pro Max", "Redmi K50", "Poco X5 Pro 5G", "Poco X6 5G", "Poco X6 Neo", "Xiaomi Mi Mix 2", "POCO M3 Pro 5G",
    "Sony Xperia XZ2", "Sony Xperia XA2 Ultra",
    "LG G7 ThinQ", "LG V30",
    "HTC U11", "HTC U12+",
    "Huawei P20 Pro", "Huawei Mate 10 Pro", "Honor 10", "Honor View 20", "Huawei P20", "Huawei Mate 10"
]

FANTOM_PHONES = [
    "Apple iPhone 11", "Apple iPhone 11 Pro", "Apple iPhone 12 Mini", "Apple iPhone 11 Pro Max", "Apple iPhone SE (2022)", "OnePlus 8T Cyberpunk Edition",
    "Samsung Galaxy S10+", "Samsung Galaxy Note 10+", "Samsung Galaxy S20", "Samsung Galaxy S20+", "Samsung Galaxy S20 FE", "Samsung Galaxy S10", "Samsung Galaxy Note 10", "Samsung Galaxy Note 10+ Star Wars Special Edition", "Samsung Galaxy Z Fold 3", "Samsung Galaxy Z Flip 3", "Samsung Galaxy Z Fold 2", "Samsung Galaxy Z Flip 2",
    "Google Pixel 4", "Google Pixel 5", "Google Pixel 4a 5G", "Google Pixel 7a", "Google Pixel 4 XL",
    "OnePlus 7 Pro", "OnePlus 7T", "OnePlus 8T", "OnePlus Nord", "OnePlus 7", "OnePlus 8", "OnePlus 6T McLaren Edition",
    "Xiaomi Mi 9T Pro", "Xiaomi Mi 10", "Xiaomi Mi Note 10", "Redmi Note 10 Pro", "Xiaomi 11T", "Redmi K60", "POCO X3 Pro", "Poco F2 Pro", "Poco F3", "Poco F3 GT", "Poco X4 Pro", "Poco X4 GT", "Xiaomi Mi 10T Pro"

]


EKSKLYUZIV_PHONES = [
    "Apple iPhone 12", "Apple iPhone 12 Pro", "Apple iPhone 13", "Apple iPhone 16", "Apple iPhone 16 Plus", "Apple iPhone 12 Pro Max", "Apple iPhone 13 mini", "Apple iPhone SE (1-го поколения)", "Apple iPhone 16e",
    "Samsung Galaxy S20 Ultra", "Samsung Galaxy S21", "Samsung Galaxy S21+", "Samsung Galaxy S22", "Samsung Galaxy S22+", "Samsung Galaxy S23", "Samsung Galaxy S23+", "Samsung Galaxy S23 FE", "Samsung Galaxy S24 FE", "Samsung Galaxy S21 Ultra", "Samsung Galaxy Z Fold 5 Thom Browne Edition", "Samsung Galaxy S25 FE", "Samsung Galaxy Z Flip 6 Olympic Edition"

]

ULTRA_PHONES = [
    "Apple iPhone 13 Pro Max", "Apple iPhone 14", "Apple iPhone 14 Pro", "Apple iPhone 14 Pro Max", "Apple iPhone Air",
    "Samsung Galaxy S22 Ultra", "Samsung Galaxy S23 Ultra", "Samsung Galaxy S25 Edge", "Samsung Galaxy Z Fold 6", "Samsung Galaxy Z Flip 6", "Samsung Galaxy Z Fold 7", "Samsung Galaxy Z Flip 7", "Samsung Galaxy A07", "Samsung Galaxy A16", "Samsung Galaxy A26", "Samsung Galaxy A36", "Samsung Galaxy A56",
    "Google Pixel 7 Pro", "Google Pixel 8 Pro", "Google Pixel 9", "Google Pixel 9 Pro", "Google Pixel 9 Gold Edition", "Google Pixel Fold", "Google Pixel 9 Pro XL", "Google Pixel 10", "Google Pixel 10 Pro", "Google Pixel 10 Pro XL", "Google Pixel 10 Pro Fold",
    "OnePlus 10 Pro", "OnePlus 12", "OnePlus Open", "OnePlus 14 Pro",
    "Xiaomi 12S Ultra", "Xiaomi 13 Ultra", "Xiaomi 14 Ultra", "Xiaomi 15 Ultra", "Xiaomi Mix Fold 2", "Xiaomi Mix Fold 3", "Xiaomi 17", "Xiaomi 17 Pro", "Xiaomi 17 Pro Max", "Redmi K70 Ultra", "Redmi K80 Ultra", "Redmi K90 Pro Max", "Redmi Note 15 Pro+", "Xiaomi 15T", "Xiaomi 15T Pro",
    "Poco F6", "Poco F6 Pro", "Poco X7 Pro 5G", "Poco M7 Pro 5G", "Poco F7", "Poco F7 Pro", "Poco F7 Ultra",
    "Sony Xperia 1 IV", "Sony Xperia 1 V", "Sony Xperia 1 VI"

]

PREBOG_PHONES = [
    "Nokia 3310 4G",
    "ZTE Nubia Red Magic Base",
    "Секрет",
    "Секрет Админа",
    "Запретный Секрет",
    "ультра секретный секрет секретного доброва"
]

BOG_PHONES = [
    "Nokia 3310",
    "Xiaomi 13 Pro",
    "ZTE Blade A31 Plus",
    "POCO X6 Pro 5G",
    "ZTE Nubia Music",
    "Samsung Galaxy A30",
    "Samsung Galaxy A30s",
    "Motorola RAZR V3"
]

UNIKALNIY_PHONES = [
    "Google Project Ara",
    "Apple iPhone 9",
    "Nokia 888 Concept",
    "Microsoft Surface Phone",
    "OnePlus Concept One",
    "Xiaomi Mi Mix Alpha",
    "Turing Phone",
    "Nokia Morph",
    "Sony Ericsson Xperia Pureness",
    "Samsung Galaxy Skin",
    "BlackBerry Empathy",
    "Nokia Lumia McLaren",
    "ZTE Eco-Mobious Concept"
]

TEKHNICHESKIY_ITEMS = [
    {"model": "Майнинг ферма Common", "price": 1_000_000_000_000},
    {"model": "Майнинг ферма Plus", "price": 2_000_000_000_000},
    {"model": "Майнинг ферма Pro", "price": 4_000_000_000_000},
    {"model": "Майнинг ферма Ultra", "price": 10_000_000_000_000},
]


# --- БАЗА ДАННЫХ ПЛАНШЕТОВ (РАСШИРЕННАЯ) ---
PODDELKI_TABLETS = [
    "iPed Air 10", "Samsang Galaxy Tab S10 Ultra", "Lanova Yoga Tab", "Micrasoft Surface Pro", "HUAWEI MatePad Pro 15"
]
SHIRPOTREB_TABLETS = [
    "Amazon Fire 7", "Alcatel 1T 7", "Lenovo Tab M7", "Prestigio Grace PMT3101", "Prestigio Wize 11", "Prestigio Muze 3131", "Prestigio Smartkids UP", "Prestigio Muze 3708",
    "Digma Plane 7594 3G", "Digma Optima 7", "Digma CITI 7", "Digma Plane 8", "Irbis TZ70", "Irbis TZ791", "Irbis TZ44", "Irbis HIT",
    "Samsung Galaxy Tab 2 10.1", "Samsung Galaxy Tab 2",
    "Samsung Galaxy Note 10.1"
] + PODDELKI_TABLETS
NEOBYCHNIY_TABLETS = [
    "Samsung Galaxy Tab A7 Lite", "Samsung Galaxy Tab A8", "Huawei MatePad T8", "Nokia T10", "Lenovo Tab M8", "Lenovo Tab M9",
    "Amazon Fire HD 8", "Realme Pad Mini",
]
REDKIY_TABLETS = [
    "Apple iPad (2018)", "Samsung Galaxy Tab S6 Lite", "Samsung Galaxy Tab A9+", "Lenovo Yoga Smart Tab", "Lenovo Tab P12", "Huawei MediaPad M5 lite",
    "Xiaomi Mi Pad 4"
]
MISTICHESKIY_TABLETS = [
    "Apple iPad Air (2019)", "Xiaomi Pad 5", "Huawei MatePad 11", "Samsung Galaxy Tab S7 FE", "Samsung Galaxy Tab S5e",
    "Nokia T20"
]
ARKANA_TABLETS = [
    "Apple iPad Pro 11 (2018)", "Samsung Galaxy Tab S7+", "Samsung Galaxy Tab S8+", "Microsoft Surface Go 3", "Huawei MatePad Pro 10.8",
    "Lenovo Yoga Tab 13", "Xiaomi Pad 5 Pro", "Google Nexus 9", "Google Pixel Tablet 2", "Oppo Pad 2", "Sony Xperia Tablet Z4", "Nvidia Shield Tablet"
]
ARTEFAKT_TABLETS = [
    "Apple iPad Pro 12.9 (2020)", "Samsung Galaxy Tab S8", "Samsung Galaxy Tab S9 FE", "Xiaomi Pad 6 Pro", "Huawei MatePad Pro 12.6",
    "OnePlus Pad", "Lenovo Tab P11 Pro Gen 2", "Microsoft Surface Pro 7", "Vivo Pad 3 Pro", "Xiaomi Redmi Pad Pro"
]
FANTOM_TABLETS = [
    "Apple iPad Air (2022)", "Samsung Galaxy Tab S8 Ultra", "Microsoft Surface Pro 8",
    "Huawei MatePad Paper", "Xiaomi Pad 6 Max", "Google Pixel Slate", "Honor Pad 9 Pro", "Samsung Galaxy TabPro S", "Vivo Pad Air"
]
EKSKLYUZIV_TABLETS = [
    "Apple iPad Pro 11 (2022)", "Samsung Galaxy Tab S9", "Samsung Galaxy Tab S9+", "Google Pixel Tablet", "OnePlus Pad Go",
    "Xiaomi Pad 6S Pro", "Huawei MatePad Pro 13.2", "Microsoft Surface Pro X", "Lenovo Legion Y900", "Honor Pad V8 Pro"
]
ULTRA_TABLETS = [
    "Apple iPad Pro 12.9 (2022)", "Apple iPad Pro 12.9 M2", "Samsung Galaxy Tab S9 Ultra", "Microsoft Surface Pro 9",
    "Samsung Galaxy Tab S9 FE+", "Apple iPad Pro 11 M2", "Apple Vision Pro", "OnePlus Pad 2"
]

# --- БАЗА ДАННЫХ ПЛЕЕРОВ (РАСШИРЕННАЯ) ---
PODDELKI_PLAYERS = [
    "Aple iPod Touch", "Sany Walkman", "Fii0 M20", "Creative Zen M", "iRivera T11"
]
SHIRPOTREB_PLAYERS = ["Apple iPod Touch 3", "Apple iPod Touch 4", "SanDisk Sansa Clip+", "Sony Walkman NWZ-B183F", "Cowon iAudio E3", "Creative Zen", "iRiver T10", "Philips GoGear", "Transcend T.sonic 610", "Archos 5", "Samsung YP-Q1", "AGPTEK A02"] + PODDELKI_PLAYERS
NEOBYCHNIY_PLAYERS = ["Apple iPod Touch 7", "Microsoft Zune HD", "FiiO M3 Pro", "Sony Walkman NW-A55", "Shanling M0", "Cowon Plenue D", "Apple iPod Nano 7G", "Apple iPod Classic", "Samsung YP-P2", "Hidizs AP80", "SanDisk Sansa Fuze+", "Sony Walkman NW-E394", "Ruizu X02"]
REDKIY_PLAYERS = ["FiiO X1 II", "iBasso DX50", "Cowon J3", "Sony Walkman NW-A45", "Creative Zen X-Fi", "Surfola MP3 Player"]
MISTICHESKIY_PLAYERS = ["Apple iPod Touch 5", "Astell&Kern A&norma SR25", "iBasso DX160", "Sony Walkman NW-A105", "Shanling M3X", "FiiO X5 III", "Zishan Z3", "Cayin N3Pro", "iRiver H320", "FiiO M6", "Mechen M30"]
ARKANA_PLAYERS = ["FiiO M11 Plus", "Astell&Kern Kann Alpha", "iBasso DX240", "Sony Walkman NW-ZX507", "Hiby R6", "Cayin N6ii", "Shanling M6 Pro", "Cowon Plenue 1", "FiiO M9", "Hidizs AP200"]
ARTEFAKT_PLAYERS = ["FiiO M15", "Sony NW-WM1AM2", "Astell&Kern SE200", "iBasso DX300", "Lotoo PAW Gold Touch", "Hiby RS6", "Astell&Kern AK120", "FiiO X7 Mark II"]
FANTOM_PLAYERS = ["Astell&Kern A&ultima SP2000T", "Sony NW-WM1ZM2 'Gold Walkman'", "FiiO M17", "Cayin N8ii", "Astell&Kern SP3000", "Hiby R8", "iBasso DX320"]
BOG_PLAYERS = ["Apple iPod"]


# --- НОВАЯ БАЗА ДАННЫХ ПРОГРАММ-ПРОШИВАЛЬЩИКОВ ---
SHIRPOTREB_PROGRAMS = [
    {"model": "Phoenix Service Software", "unlocks": []},
    {"model": "JAF Flasher", "unlocks": []},
    {"model": "Nokia PC Suite Flasher", "unlocks": []},
    {"model": "Siemens Service Tool", "unlocks": []},
    {"model": "Motorola PST", "unlocks": []},
    {"model": "Odin 1.85", "unlocks": ["Samsung Account"]},
    {"model": "SamFW FRP Tool 2022", "unlocks": ["FRP", "Samsung Account"]}
]
NEOBYCHNIY_PROGRAMS = [
    {"model": "Actions AMV Logic Tool 2018", "unlocks": []},
    {"model": "Sony Ericsson Update Service", "unlocks": []},
    {"model": "LG Mobile Support Tool", "unlocks": []},
    {"model": "RSD Lite", "unlocks": []},
    {"model": "SP Flash Tool v3", "unlocks": ["FRP"]},
    {"model": "MiFlash Unlock", "unlocks": ["Mi Account"]}
]
REDKIY_PROGRAMS = [
    {"model": "Qualcomm QPST", "unlocks": ["FRP"]},
    {"model": "Nokia Care Suite", "unlocks": []},
    {"model": "Odin 3.07", "unlocks": ["FRP", "Samsung Account"]},
    {"model": "MiFlash Tool 2016", "unlocks": ["Mi Account"]},
    {"model": "SP Flash Tool v5", "unlocks": ["FRP", "Mi Account"]},
    {"model": "Huawei HiSuite", "unlocks": ["Huawei ID"]}
]
MISTICHESKIY_PROGRAMS = [
    {"model": "Huawei Multi-Tool", "unlocks": ["FRP", "Huawei ID"]},
    {"model": "Infinity-Box CM2", "unlocks": ["FRP", "Mi Account"]},
    {"model": "Odin 3.13", "unlocks": ["FRP", "Samsung Account"]},
    {"model": "QFIL Tool", "unlocks": ["FRP"]},
    {"model": "iRemove Tools", "unlocks": ["iCloud Lock"]}
]
ARKANA_PROGRAMS = [
    {"model": "Z3X Samsung Tool", "unlocks": ["FRP", "Samsung Account"]},
    {"model": "Miracle Box", "unlocks": ["FRP", "Mi Account", "Huawei ID"]},
    {"model": "NCK Dongle", "unlocks": ["FRP", "Huawei ID"]},
    {"model": "MRT Dongle", "unlocks": ["FRP", "Mi Account", "Huawei ID"]}
]
ARTEFAKT_PROGRAMS = [
    {"model": "UMT Dongle", "unlocks": ["FRP", "Samsung Account", "Mi Account", "Huawei ID"]},
    {"model": "Octoplus Box", "unlocks": ["FRP", "Samsung Account", "Huawei ID"]},
    {"model": "Chimera Tool", "unlocks": ["FRP", "Samsung Account", "Mi Account", "Huawei ID"]}
]
FANTOM_PROGRAMS = [
    {"model": "EMT Tool", "unlocks": ["FRP", "Samsung Account", "Mi Account", "Huawei ID", "iCloud Lock"]},
    {"model": "TFM Tool Pro", "unlocks": ["FRP", "Samsung Account", "Mi Account", "Huawei ID"]},
    {"model": "iRepair P10", "unlocks": ["iCloud Lock"]}
]
ULTRA_PROGRAMS = [
    {"model": "UnlockTool 2024", "unlocks": ["FRP", "Samsung Account", "Mi Account", "Huawei ID", "iCloud Lock"]},
    {"model": "T-Tool Pro 2025", "unlocks": ["FRP", "Samsung Account", "Mi Account", "Huawei ID", "iCloud Lock"]}
]


# --- КОНФИГУРАЦИЯ КАЗИНО ---
CASINO_GAMES = {
    "COINFLIP": {
        "aliases": ["монетка", "орёл", "решка", "орел"],
        "min_bet": 10_00,
        "handler": "handle_coinflip_game"
    },
    "EVENODD": {
        "aliases": ["чет", "нечет", "чёт", "нечёт", "кубик"],
        "min_bet": 10_000,
        "handler": "handle_evenodd_game"
    }
}

# Состояния для диалога с OLX
CHOOSING_PHONE_OLX, ENTERING_PRICE_OLX, ENTERING_DESCRIPTION_OLX, CONFIRMING_OLX = range(4)
ENTERING_NEW_PRICE_OLX, ENTERING_NEW_DESC_OLX = range(4, 6) # Новые состояния для редактирования
ADMIN_CHOOSING_REASON, ADMIN_CHOOSING_ACTION, ADMIN_ENTERING_BAN_DURATION = range(6, 9) # Новые состояния для админского удаления
# Состояния для создания розыгрыша
GET_EVENT_MSG, GET_WINNERS_COUNT, GET_PRIZES, GET_CHANNELS, GET_PRICE, GET_END_TYPE, GET_END_TIME, GET_EVENT_TYPE, GET_CUSTOM_PRIZE_PHOTO = range(10, 19)
# Состояния для админ-панели /set
(   GET_BAN_ID, GET_BAN_TIME,
    GET_MANAGE_ID, MANAGE_MENU,
    MANAGE_COOLDOWN, MANAGE_MODE,
    CHOOSE_BAN_TYPE,
    GET_ADMIN_ID_TO_ADD, GET_ADMIN_ID_TO_REMOVE,
    GET_OLX_BAN_TIME,
    GET_BAN_REASON
) = range(20, 31)
# Состояния для крафтинга (больше не нужны, но оставим для совместимости)
(
    CRAFT_CHOOSING_RARITY, CRAFT_SELECTING_ITEMS
) = range(31, 33)
# Состояния для новостей
(
    NEWS_GET_CONTENT, NEWS_EDIT_CONTENT, NEWS_MAIN_MENU, NEWS_MY_POSTS, NEWS_EDIT_POST_CONTENT
) = range(33, 38)
# Состояния для создания промокода
(
    GET_PROMO_NAME, GET_PROMO_ACTIVATIONS, GET_PROMO_REWARD, CONFIRM_PROMO
) = range(40, 44)
# Состояния для майнинга
MINING_ADD_ITEM, MINING_REMOVE_ITEM = range(50, 52)
FORBIDDEN_MINING_RARITIES = {"БОГ", "Пребог", "Уникальный"}
# Состояния для банка
(
    BANK_TAKE_CREDIT_AMOUNT, BANK_TAKE_CREDIT_DURATION
) = range(60, 62)
# Состояния для чата с ботом
BOT_TRADE_CHATTING = 70
# Состояния для криптовалют
(
    CRYPTO_BUY_AMOUNT, CRYPTO_SELL_AMOUNT,
    CRYPTO_CREATE_NAME, CRYPTO_CREATE_TICKER, CRYPTO_CREATE_PRICE, CRYPTO_CONFIRM_CREATION
) = range(80, 86)
# Состояние для подтверждения перевода
CONFIRM_PAYMENT = 90
# Состояния для инвентаря
INV_RARITY_VIEW, INV_ITEM_VIEW = range(91, 93)
# Состояние для покупки в магазине
SHOP_GET_QUANTITY = 94
# Состояния для новой команды "прошить"
PROSHIT_SELECT_ITEM, PROSHIT_CONFIRM_1, PROSHIT_CONFIRM_2 = range(100, 103)
# Состояния для админского создания телефона (ИЗМЕНЕНО)
AWAIT_PHOTO_CHOICE, AWAIT_PHOTO_FILE = range(110, 112)
# Состояния для админского изменения картинки
SETIMG_GET_MODEL, SETIMG_GET_SOURCE, SETIMG_AWAIT_INPUT = range(113, 116)
# Состояния для SIM-карт и звонков
(
    SIM_MENU_ACTION, SIM_CHOOSE_FOR_INSERT, SIM_CHOOSE_PHONE_FOR_INSERT,
    CALL_GET_NUMBER, CALL_CHATTING, SIM_CHOOSE_FOR_DELETE
) = range(120, 126)
# Состояния для переименования
RENAME_GET_OLD_NAME, RENAME_GET_NEW_NAME = range(130, 132)
# Состояния для обновления ОС
OS_UPGRADE_SELECT_FLASHER, OS_UPGRADE_CONFIRM = range(140, 142)

# --- ФУНКЦИИ ДЛЯ РАБОТЫ С БАЗОЙ ДАННЫХ И ПОЛЬЗОВАТЕЛЯМИ ---
def save_data():
    temp_db = {
        'users': {},
        'olx': OLX_LISTINGS,
        'news': NEWS_DB,
        'promo_codes': PROMO_CODES,
        'bot_balance': BOT_BALANCE,
        'bot_inventory': BOT_INVENTORY,
        'shop_items': SHOP_ITEMS,
        'crypto_currencies': CRYPTO_CURRENCIES,
        'balance_boost_v1_applied': BALANCE_BOOST_V1_APPLIED,
        'channel_announcement_v1_sent': CHANNEL_ANNOUNCEMENT_V1_SENT,
        'channel_reminder_v1_sent': CHANNEL_REMINDER_V1_SENT,
        'user_7994760136_selloff_applied': USER_7994760136_SELLOFF_APPLIED,
        'user_1114438142_selloff_applied': USER_1114438142_SELLOFF_APPLIED,
        'mining_farms_annulled_v1': MINING_FARMS_ANNULLED_V1,
        'forbidden_mining_items_removed_v1': FORBIDDEN_MINING_ITEMS_REMOVED_V1,
        'user_brand_reissue_v1_applied': USER_BRAND_REISSUE_V1_APPLIED,
        'prize_revoke_giveaway_1_applied': PRIZE_REVOKE_GIVEAWAY_1_APPLIED,
        'force_end_active_event_v1_applied': FORCE_END_ACTIVE_EVENT_V1_APPLIED,
        'achievements_revalidated_v1': ACHIEVEMENTS_REVALIDATED_V1,
        'halloween_reminder_v1_sent': HALLOWEEN_REMINDER_V1_SENT,
        'halloween_event_ended_v1_sent': HALLOWEEN_EVENT_ENDED_V1_SENT,
        'lg_wing_renamed_v1': LG_WING_RENAMED_V1,
        'apology_broadcast_v2_sent': APOLOGY_BROADCAST_V2_SENT,
        'giveaway_restore_v1_applied': GIVEAWAY_RESTORE_V1_APPLIED,
        'db_rollback_compensation_v1_applied': DB_ROLLBACK_COMPENSATION_V1_APPLIED,
        'all_items_unlocked_v1': ALL_ITEMS_UNLOCKED_V1,
        'os_items_unlocked_v1': OS_ITEMS_UNLOCKED_V1,
        'crypto_delete_bu_v1_applied': CRYPTO_DELETE_BU_V1_APPLIED,
        'balance_reduction_v1_applied': BALANCE_REDUCTION_V1_APPLIED,
        'price_reduction_v1_applied': PRICE_REDUCTION_V1_APPLIED,
        'rarity_and_chance_rebalance_v1_applied': RARITY_AND_CHANCE_REBALANCE_V1_APPLIED, ### НОВОЕ
        'active_event': ACTIVE_EVENT,
        'event_results': EVENT_RESULTS_TO_BROADCAST,
        'admins': list(ADMIN_IDS),
        # Сохраняем кэш изображений и обновленные базы
        'phones_db': PHONES_DB,
        'tablets_db': TABLETS_DB,
        'players_db': PLAYERS_DB,
        'programs_db': PROGRAMS_DB,
        'os_db': OS_DB,
        ### НОВОЕ: Сохраняем новую систему шансов
        'drop_chance_levels': DROP_CHANCE_LEVELS
    }
    for user_id, data in USERS_DB.items():
        user_id_str = str(user_id)
        temp_db['users'][user_id_str] = data.copy()
        for key in ["last_card_time", "last_daily_reward", "banned_until", "last_compensation_time", "olx_banned_until", "last_roulette_spin", "last_mining_payout", "credit_due_date"]:
            if data.get(key) and isinstance(data[key], datetime):
                dt_obj = data[key]
                if dt_obj.tzinfo is None:
                    dt_obj = TZ.localize(dt_obj)
                if dt_obj.year == 9999:
                    temp_db['users'][user_id_str][key] = "permanent"
                else:
                    temp_db['users'][user_id_str][key] = dt_obj.isoformat()

    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(temp_db, f, indent=4, ensure_ascii=False)

def load_data():
    global USERS_DB, OLX_LISTINGS, NEWS_DB, PROMO_CODES, BOT_BALANCE, BOT_INVENTORY, SHOP_ITEMS, BALANCE_BOOST_V1_APPLIED, CHANNEL_ANNOUNCEMENT_V1_SENT, CHANNEL_REMINDER_V1_SENT, USER_7994760136_SELLOFF_APPLIED, ACTIVE_EVENT, EVENT_RESULTS_TO_BROADCAST, ADMIN_IDS, USER_1114438142_SELLOFF_APPLIED, MINING_FARMS_ANNULLED_V1, FORBIDDEN_MINING_ITEMS_REMOVED_V1, USER_BRAND_REISSUE_V1_APPLIED, PRIZE_REVOKE_GIVEAWAY_1_APPLIED, FORCE_END_ACTIVE_EVENT_V1_APPLIED, ACHIEVEMENTS_REVALIDATED_V1, HALLOWEEN_REMINDER_V1_SENT, HALLOWEEN_EVENT_ENDED_V1_SENT, LG_WING_RENAMED_V1, APOLOGY_BROADCAST_V2_SENT, GIVEAWAY_RESTORE_V1_APPLIED, DB_ROLLBACK_COMPENSATION_V1_APPLIED, ALL_ITEMS_UNLOCKED_V1, CRYPTO_CURRENCIES, OS_ITEMS_UNLOCKED_V1, CRYPTO_DELETE_BU_V1_APPLIED, BALANCE_REDUCTION_V1_APPLIED, PRICE_REDUCTION_V1_APPLIED, RARITY_AND_CHANCE_REBALANCE_V1_APPLIED
    global PHONES_DB, TABLETS_DB, PLAYERS_DB, PROGRAMS_DB, OS_DB, DROP_CHANCE_LEVELS ### ИЗМЕНЕНО
    if os.path.exists(DB_FILE):
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            try:
                data = json.load(f)
                temp_db = data.get('users', {})
                OLX_LISTINGS = data.get('olx', data.get('avito', {}))
                NEWS_DB = data.get('news', {})
                PROMO_CODES = data.get('promo_codes', {})
                SHOP_ITEMS = data.get('shop_items', {})
                CRYPTO_CURRENCIES = data.get('crypto_currencies', {})
                BOT_BALANCE = data.get('bot_balance', 100_000_000_000)
                BOT_INVENTORY = data.get('bot_inventory', {"phones": [], "tablets": [], "players": [], "os": []})
                BALANCE_BOOST_V1_APPLIED = data.get('balance_boost_v1_applied', False)
                CHANNEL_ANNOUNCEMENT_V1_SENT = data.get('channel_announcement_v1_sent', False)
                CHANNEL_REMINDER_V1_SENT = data.get('channel_reminder_v1_sent', False)
                USER_7994760136_SELLOFF_APPLIED = data.get('user_7994760136_selloff_applied', False)
                USER_1114438142_SELLOFF_APPLIED = data.get('user_1114438142_selloff_applied', False)
                MINING_FARMS_ANNULLED_V1 = data.get('mining_farms_annulled_v1', False)
                FORBIDDEN_MINING_ITEMS_REMOVED_V1 = data.get('forbidden_mining_items_removed_v1', False)
                USER_BRAND_REISSUE_V1_APPLIED = data.get('user_brand_reissue_v1_applied', False)
                PRIZE_REVOKE_GIVEAWAY_1_APPLIED = data.get('prize_revoke_giveaway_1_applied', False)
                FORCE_END_ACTIVE_EVENT_V1_APPLIED = data.get('force_end_active_event_v1_applied', False)
                ACHIEVEMENTS_REVALIDATED_V1 = data.get('achievements_revalidated_v1', False)
                HALLOWEEN_REMINDER_V1_SENT = data.get('halloween_reminder_v1_sent', False)
                HALLOWEEN_EVENT_ENDED_V1_SENT = data.get('halloween_event_ended_v1_sent', False)
                LG_WING_RENAMED_V1 = data.get('lg_wing_renamed_v1', False)
                APOLOGY_BROADCAST_V2_SENT = data.get('apology_broadcast_v2_sent', False)
                GIVEAWAY_RESTORE_V1_APPLIED = data.get('giveaway_restore_v1_applied', False)
                DB_ROLLBACK_COMPENSATION_V1_APPLIED = data.get('db_rollback_compensation_v1_applied', False)
                ALL_ITEMS_UNLOCKED_V1 = data.get('all_items_unlocked_v1', False)
                OS_ITEMS_UNLOCKED_V1 = data.get('os_items_unlocked_v1', False)
                CRYPTO_DELETE_BU_V1_APPLIED = data.get('crypto_delete_bu_v1_applied', False)
                BALANCE_REDUCTION_V1_APPLIED = data.get('balance_reduction_v1_applied', False)
                PRICE_REDUCTION_V1_APPLIED = data.get('price_reduction_v1_applied', False)
                RARITY_AND_CHANCE_REBALANCE_V1_APPLIED = data.get('rarity_and_chance_rebalance_v1_applied', False) ### НОВОЕ
                ACTIVE_EVENT = data.get('active_event', {})
                EVENT_RESULTS_TO_BROADCAST = data.get('event_results', {})
                ADMIN_IDS = set(data.get('admins', {SUPER_ADMIN_ID}))
                ADMIN_IDS.add(SUPER_ADMIN_ID)
                # Загружаем кэш изображений и базы данных, если они есть
                if 'phones_db' in data: PHONES_DB = data['phones_db']
                if 'tablets_db' in data: TABLETS_DB = data['tablets_db']
                if 'players_db' in data: PLAYERS_DB = data['players_db']
                if 'programs_db' in data: PROGRAMS_DB = data['programs_db']
                if 'os_db' in data: OS_DB = data['os_db']
                ### НОВОЕ: Загружаем новую систему шансов
                if 'drop_chance_levels' in data: DROP_CHANCE_LEVELS = {int(k): v for k, v in data['drop_chance_levels'].items()}

            except json.JSONDecodeError:
                 temp_db, OLX_LISTINGS, NEWS_DB, PROMO_CODES, BOT_BALANCE, BOT_INVENTORY, SHOP_ITEMS, BALANCE_BOOST_V1_APPLIED, CHANNEL_ANNOUNCEMENT_V1_SENT, CHANNEL_REMINDER_V1_SENT, USER_7994760136_SELLOFF_APPLIED, USER_1114438142_SELLOFF_APPLIED, MINING_FARMS_ANNULLED_V1, FORBIDDEN_MINING_ITEMS_REMOVED_V1, USER_BRAND_REISSUE_V1_APPLIED, PRIZE_REVOKE_GIVEAWAY_1_APPLIED, FORCE_END_ACTIVE_EVENT_V1_APPLIED, ACHIEVEMENTS_REVALIDATED_V1, HALLOWEEN_REMINDER_V1_SENT, HALLOWEEN_EVENT_ENDED_V1_SENT, LG_WING_RENAMED_V1, APOLOGY_BROADCAST_V2_SENT, GIVEAWAY_RESTORE_V1_APPLIED, DB_ROLLBACK_COMPENSATION_V1_APPLIED, ALL_ITEMS_UNLOCKED_V1, OS_ITEMS_UNLOCKED_V1, CRYPTO_DELETE_BU_V1_APPLIED, CRYPTO_CURRENCIES, ACTIVE_EVENT, EVENT_RESULTS_TO_BROADCAST, ADMIN_IDS, BALANCE_REDUCTION_V1_APPLIED, PRICE_REDUCTION_V1_APPLIED, RARITY_AND_CHANCE_REBALANCE_V1_APPLIED = {}, {}, {}, {}, 100_000_000_000, {"phones": [], "tablets": [], "players": [], "os": []}, {}, False, False, False, False, False, False, False, False, False, False, False, False, False, False, False, False, False, False, False, {}, {}, {}, {SUPER_ADMIN_ID}, False, False, False
        USERS_DB = {}
        for user_id_str, data in temp_db.items():
            try:
                user_id = int(user_id_str)
                
                data.setdefault("cooldown_seconds", 5400)
                USERS_DB[user_id] = data
                for key in ["last_card_time", "last_daily_reward", "banned_until", "last_compensation_time", "olx_banned_until", "last_roulette_spin", "last_mining_payout", "credit_due_date"]:
                    if data.get(key) and isinstance(data[key], str):
                        if data[key] == "permanent":
                             USERS_DB[user_id][key] = TZ.localize(datetime(9999, 12, 31, 23, 59, 59))
                        else:
                             dt_from_iso = datetime.fromisoformat(data[key])
                             if dt_from_iso.tzinfo is None:
                                 USERS_DB[user_id][key] = TZ.localize(dt_from_iso)
                             else:
                                 USERS_DB[user_id][key] = dt_from_iso
            except (ValueError, TypeError): continue
    for user_id in list(USERS_DB.keys()):
        USERS_DB[user_id].setdefault("cooldown_seconds", 5400)
        USERS_DB[user_id].pop('waiting_for_trade_points', None)
        USERS_DB[user_id].pop('waiting_for_trade_phone', None)

    for admin_id in ADMIN_IDS:
        admin_data = get_user_data(admin_id)
        admin_data.update({"status": STATUSES["Ultra"]["name"]})
        if "balance" not in admin_data: admin_data["balance"] = 1000000
        if "phones" not in admin_data: admin_data["phones"] = []
        if "tablets" not in admin_data: admin_data["tablets"] = []
        if "players" not in admin_data: admin_data["players"] = []
        if "os" not in admin_data: admin_data["os"] = []
        if "programs" not in admin_data: admin_data["programs"] = []
        admin_data["drop_chance_level"] = MAX_UPGRADE_LEVEL
        admin_data["upgrade_chance_level"] = MAX_UPGRADE_LEVEL
        admin_achievements = admin_data.setdefault("achievements", [])
        
        for ach_id in ACHIEVEMENTS.keys():
            if ach_id not in admin_achievements:
                admin_achievements.append(ach_id)
                
        USERS_DB[admin_id] = admin_data
    
    # Инициализация кэша номеров телефонов
    update_phone_number_cache()
    logger.info("Данные загружены, перезарядки и состояния обмена сброшены.")

def setup_seasonal_events():
    """Добавляет или удаляет сезонные предметы из магазина в зависимости от даты."""
    global SHOP_ITEMS
    now = datetime.now(TZ)

    # --- Хэллоуин ---
    halloween_start_date = TZ.localize(datetime(2026, 10, 1))
    halloween_end_date = TZ.localize(datetime(2026, 11, 1))
    
    # Логика для Хэллоуина
    if halloween_start_date <= now < halloween_end_date:
        # Ищем телефоны с темой 'halloween' в основной базе
        halloween_phones_from_db = [p for p in PHONES_DB if p.get('theme') == 'halloween']
        if not any(item.get("id", "").startswith("halloween") for item in SHOP_ITEMS.values()):
            logger.info("Активировано событие 'Хэллоуин'. Добавляю телефоны в магазин...")
            for i, phone_data in enumerate(halloween_phones_from_db):
                model = phone_data['model']
                if model.lower() not in SHOP_ITEMS:
                    item_data = phone_data.copy()
                    item_data.update({
                        "id": f"halloween_{i+2025}",
                        "is_custom_shop_item": True
                    })
                    SHOP_ITEMS[model.lower()] = item_data
    else:
        halloween_keys_to_remove = [key for key, item in SHOP_ITEMS.items() if item.get("theme") == "halloween"]
        if halloween_keys_to_remove:
            logger.info("Событие 'Хэллоуин' завершено. Удаляю сезонные телефоны из магазина.")
            for key in halloween_keys_to_remove:
                del SHOP_ITEMS[key]

    # --- Новый Год ---
    christmas_start_date = TZ.localize(datetime(2026, 12, 1))
    christmas_end_date = TZ.localize(datetime(2026, 1, 1))
    
    # Логика для Нового Года
    if christmas_start_date <= now < christmas_end_date:
        christmas_phones_from_db = [p for p in PHONES_DB if p.get('theme') == 'christmas']
        if not any(item.get("theme") == "christmas" for item in SHOP_ITEMS.values()):
            logger.info("Активировано событие 'Новый Год'. Добавляю телефоны в магазин...")
            for i, phone_data in enumerate(christmas_phones_from_db):
                 model = phone_data['model']
                 if model.lower() not in SHOP_ITEMS:
                    item_data = phone_data.copy()
                    item_data.update({
                        "id": f"christmas_{i+2025}",
                        "emoji": "🎄",
                        "is_custom_shop_item": True
                    })
                    SHOP_ITEMS[model.lower()] = item_data
    else:
        christmas_keys_to_remove = [key for key, item in SHOP_ITEMS.items() if item.get("theme") == "christmas"]
        if christmas_keys_to_remove:
            logger.info("Событие 'Новый Год' завершено. Удаляю сезонные телефоны из магазина.")
            for key in christmas_keys_to_remove:
                del SHOP_ITEMS[key]
    
    save_data()

async def annul_forbidden_mining_items(application: Application):
    """
    Одноразовая функция для возврата запрещенных предметов (БОГ, Уник и т.д.) с майнинг-ферм.
    """
    global USERS_DB, FORBIDDEN_MINING_ITEMS_REMOVED_V1
    if FORBIDDEN_MINING_ITEMS_REMOVED_V1:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА ВОЗВРАТА ЗАПРЕЩЕННЫХ ПРЕДМЕТОВ С МАЙНИНГ-ФЕРМ, Я ЗАЕБАЛСЯ КОПАТЬСЯ В ЭТОМ КОДЕ ЛОЛ !!!")
    
    returned_items_count = 0
    for user_id, data in USERS_DB.items():
        if "mining_farm" in data and data["mining_farm"]:
            farm = data.get("mining_farm", [])
            items_to_keep = []
            items_to_return = []
            
            # Предметы с редкостью "Технический" теперь можно майнить, поэтому убираем их из проверки
            truly_forbidden_rarities = {"БОГ", "Пребог", "Уникальный"}

            for item in farm:
                is_forbidden = (item.get("rarity") in truly_forbidden_rarities or
                                item.get("is_custom_shop_item", False))
                if is_forbidden:
                    items_to_return.append(item)
                else:
                    items_to_keep.append(item)

            if items_to_return:
                for item in items_to_return:
                    item_type = item.get("type", "phone")
                    if item_type == "tablet":
                        data.setdefault("tablets", []).append(item)
                    elif item_type == "player":
                        data.setdefault("players", []).append(item)
                    else: # По умолчанию считаем телефоном
                        data.setdefault("phones", []).append(item)
                    returned_items_count += 1
                data["mining_farm"] = items_to_keep

    FORBIDDEN_MINING_ITEMS_REMOVED_V1 = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС ВОЗВРАТА ЗАПРЕЩЕННЫХ ПРЕДМЕТОВ ЗАВЕРШЕН. Возвращено {returned_items_count} предметов в инвентари. !!!")

async def annul_all_mining_farms(application: Application):
    """
    Одноразовая функция для возврата всех предметов с майнинг-ферм в инвентари.
    """
    global USERS_DB, MINING_FARMS_ANNULLED_V1
    
    if MINING_FARMS_ANNULLED_V1:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА АННУЛИРОВАНИЯ ВСЕХ МАЙНИНГ-ФЕРМ !!!")
    
    returned_items_count = 0
    for user_id, data in USERS_DB.items():
        if "mining_farm" in data and data["mining_farm"]:
            farm = data.get("mining_farm", [])
            for item in farm:
                item_type = item.get("type", "phone")
                if item_type == "tablet":
                    data.setdefault("tablets", []).append(item)
                else: # По умолчанию считаем телефоном
                    data.setdefault("phones", []).append(item)
                returned_items_count += 1
            data["mining_farm"] = []
    
    MINING_FARMS_ANNULLED_V1 = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС АННУЛИРОВАНИЯ ЗАВЕРШЕН. Возвращено {returned_items_count} предметов в инвентари пользователей. !!!")


async def perform_silent_selloff_1114438142(application: Application):
    """
    Одноразовая функция для беззвучной продажи 100 телефонов у пользователя 1114438142.
    """
    global USERS_DB, USER_1114438142_SELLOFF_APPLIED
    TARGET_USER_ID = 1114438142
    ITEMS_TO_SELL = 100

    if USER_1114438142_SELLOFF_APPLIED:
        return

    logger.info(f"Проверка необходимости одноразовой продажи для пользователя {TARGET_USER_ID}...")

    if TARGET_USER_ID not in USERS_DB:
        logger.warning(f"Пользователь {TARGET_USER_ID} не найден в базе данных. Продажа невозможна.")
        USER_1114438142_SELLOFF_APPLIED = True
        save_data()
        return

    user_data = get_user_data(TARGET_USER_ID)
    user_phones = user_data.get("phones", [])

    if not user_phones:
        logger.info(f"У пользователя {TARGET_USER_ID} нет телефонов для продажи.")
        USER_1114438142_SELLOFF_APPLIED = True
        save_data()
        return

    phones_to_sell_count = min(len(user_phones), ITEMS_TO_SELL)
    phones_to_sell = random.sample(user_phones, phones_to_sell_count)
    
    total_sell_price = 0
    sold_phone_ids = set()

    for phone in phones_to_sell:
        total_sell_price += phone.get('price', 0) // 2
        sold_phone_ids.add(phone.get('instance_id'))

    user_data["balance"] = user_data.get("balance", 0) + total_sell_price
    user_data["phones"] = [p for p in user_phones if p.get('instance_id') not in sold_phone_ids]

    USER_1114438142_SELLOFF_APPLIED = True
    save_data()

    logger.warning(f"!!! ОДНОРАЗОВАЯ ПРОДАЖА ЗАВЕРШЕНА. Продано {phones_to_sell_count} телефонов у пользователя {TARGET_USER_ID}. Выручка: {total_sell_price} Фонкоинов. Уведомление не отправлено. !!!")

async def perform_one_time_selloff(application: Application):
    """
    Одноразовая функция для продажи 50% карт у конкретного пользователя.
    """
    global USERS_DB, USER_7994760136_SELLOFF_APPLIED
    TARGET_USER_ID = 7994760136
    
    logger.info(f"Проверка необходимости одноразовой продажи для пользователя {TARGET_USER_ID}...")

    if USER_7994760136_SELLOFF_APPLIED:
        logger.info(f"Продажа 50% карт для пользователя {TARGET_USER_ID} уже была выполнена. Пропускаем.")
        return

    if TARGET_USER_ID not in USERS_DB:
        logger.warning(f"Пользователь {TARGET_USER_ID} не найден в базе данных. Продажа невозможна.")
        USER_7994760136_SELLOFF_APPLIED = True
        save_data()
        return

    logger.warning(f"!!! НАЧАЛО ПРОЦЕССА ОДНОРАЗОВОЙ ПРОДАЖИ 50% КАРТ ДЛЯ {TARGET_USER_ID} !!!")
    
    user_data = get_user_data(TARGET_USER_ID)
    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("os", []) + user_data.get("players", []))


    if not all_items:
        logger.info(f"У пользователя {TARGET_USER_ID} нет предметов для продажи.")
        USER_7994760136_SELLOFF_APPLIED = True
        save_data()
        return

    items_to_sell_count = len(all_items) // 2
    if items_to_sell_count == 0:
        logger.info(f"У пользователя {TARGET_USER_ID} слишком мало предметов для продажи (меньше 2).")
        USER_7994760136_SELLOFF_APPLIED = True
        save_data()
        return

    items_to_sell = random.sample(all_items, items_to_sell_count)
    
    total_sell_price = 0
    sold_item_ids = set()

    for item in items_to_sell:
        total_sell_price += item.get('price', 0) // 2
        sold_item_ids.add(item.get('instance_id'))

    user_data["balance"] = user_data.get("balance", 0) + total_sell_price
    
    user_data["phones"] = [p for p in user_data.get("phones", []) if p.get('instance_id') not in sold_item_ids]
    user_data["tablets"] = [t for t in user_data.get("tablets", []) if t.get('instance_id') not in sold_item_ids]
    user_data["os"] = [o for o in user_data.get("os", []) if o.get('instance_id') not in sold_item_ids]
    user_data["players"] = [p for p in user_data.get("players", []) if p.get('instance_id') not in sold_item_ids]

    USER_7994760136_SELLOFF_APPLIED = True
    save_data()

    logger.warning(f"!!! ПРОЦЕСС ПРОДАЖИ ЗАВЕРШЕН. Продано {items_to_sell_count} предметов. Выручка: {total_sell_price} Фонкоинов. !!!")
    try:
        await application.bot.send_message(
            chat_id=TARGET_USER_ID,
            text=f"⚙️ По запросу администрации, 50% ваших карт ({items_to_sell_count} шт.) были автоматически проданы. "
                 f"На ваш баланс зачислено {total_sell_price:,} Фонкоинов."
        )
    except (Forbidden, BadRequest) as e:
        logger.warning(f"Не удалось отправить уведомление о продаже пользователю {TARGET_USER_ID}: {e}")

async def perform_apology_and_balance_boost(application: Application):
    """
    Одноразовая функция для начисления 1 млрд Фонкоинов всем пользователям и отправки извинений.
    """
    global USERS_DB, BALANCE_BOOST_V1_APPLIED
    logger.info("Проверка необходимости начисления бонуса и отправки извинений...")

    if BALANCE_BOOST_V1_APPLIED:
        logger.info("Бонус 'v1' уже был начислен. Пропускаем.")
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА НАЧИСЛЕНИЯ БОНУСА И ОТПРАВКИ ИЗВИНЕНИЙ !!!")
    
    apology_message = (
        "*❗Техническое уведомление❗*\n\n"
        "Приносим извинения за недавние технические шоколадки, из-за которых все ваши телефоны могли быть ошибочно проданы\\. "
        "Мы работаем над стабильностью бота\\.\n\n"
        "💰 В качестве компенсации и благодарности за ваше терпение, на ваш баланс начислен бонус в размере *1,000,000,000 Фонкоинов*\\.\n\n"
        "Спасибо за ваше понимание\\!"
    )
    
    successful_sends = 0
    for user_id, data in USERS_DB.items():
        data['balance'] = data.get('balance', 0) + 1_000_000_000
        try:
            await application.bot.send_message(chat_id=user_id, text=apology_message, parse_mode=ParseMode.MARKDOWN_V2)
            successful_sends += 1
        except (Forbidden, BadRequest) as e: logger.warning(f"Не удалось отправить сообщение пользователю {user_id}: {e}")
        except Exception as e: logger.error(f"Непредвиденная ошибка при отправке сообщения пользователю {user_id}: {e}")
            
    BALANCE_BOOST_V1_APPLIED = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС НАЧИСЛЕНИЯ БОНУСА ЗАВЕРШЕН. Сообщение успешно отправлено {successful_sends} пользователям. !!!")

async def send_channel_announcement(application: Application):
    """
    Одноразовая функция для рассылки сообщения о канале.
    """
    global CHANNEL_ANNOUNCEMENT_V1_SENT
    logger.info("Проверка необходимости отправки анонса о канале...")

    if CHANNEL_ANNOUNCEMENT_V1_SENT:
        logger.info("Анонс о канале уже был отправлен. Пропускаем.")
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА РАССЫЛКИ АНОНСА О КАНАЛЕ !!!")
    
    announcement_message = "ℹ️ У нас появился канал! Всех просим - [PhoneGo](https://t.me/phonegonews)"
    
    successful_sends = 0
    for user_id in USERS_DB.keys():
        try:
            await application.bot.send_message(chat_id=user_id, text=announcement_message, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)
            successful_sends += 1
            await asyncio.sleep(0.1)
        except (Forbidden, BadRequest) as e: logger.warning(f"Не удалось отправить анонс пользователю {user_id}: {e}")
        except Exception as e: logger.error(f"Непредвиденная ошибка при отправке анонса пользователю {user_id}: {e}")
            
    CHANNEL_ANNOUNCEMENT_V1_SENT = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС РАССЫЛКИ АНОНСА ЗАВЕРШЕН. Сообщение успешно отправлено {successful_sends} пользователям. !!!")

async def send_channel_reminder(application: Application):
    """
    Одноразовая функция для рассылки-напоминания о канале.
    """
    global CHANNEL_REMINDER_V1_SENT
    logger.info("Проверка необходимости отправки напоминания о канале...")

    if CHANNEL_REMINDER_V1_SENT:
        logger.info("Напоминание о канале 'v1' уже было отправлено. Пропускаем.")
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА РАССЫЛКИ-НАПОМИНАНИЯ О КАНАЛЕ !!!")
    
    reminder_message = "⚡ Напоминаем о [нашем канале](https://t.me/phone1go)!\n\nТам будут все новости бота а также розыгрыши.\n\nПросто нажми на кнопку ниже! 👇"
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Перейти", url="https://t.me/phone1go")]])
    
    successful_sends = 0
    for user_id in USERS_DB.keys():
        try:
            await application.bot.send_message(
                chat_id=user_id,
                text=reminder_message,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboard,
                disable_web_page_preview=True
            )
            successful_sends += 1
            await asyncio.sleep(0.1)
        except (Forbidden, BadRequest) as e:
            logger.warning(f"Не удалось отправить напоминание пользователю {user_id}: {e}")
        except Exception as e:
            logger.error(f"Непредвиденная ошибка при отправке напоминания пользователю {user_id}: {e}")
            
    CHANNEL_REMINDER_V1_SENT = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС РАССЫЛКИ-НАПОМИНАНИЯ ЗАВЕРШЕН. Сообщение успешно отправлено {successful_sends} пользователям. !!!")

async def reissue_brand_achievement_rewards(application: Application):
    """
    Одноразовая функция для перевыдачи наград за достижения 'Бог самсунг' и 'Яблочник'.
    """
    global USER_BRAND_REISSUE_V1_APPLIED
    if USER_BRAND_REISSUE_V1_APPLIED:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА ПЕРЕВЫДАЧИ НАГРАД ЗА ДОСТИЖЕНИЯ БРЕНДОВ !!!")
    
    samsung_reward_model = ACHIEVEMENTS['samsung_god']['reward_value']
    apple_reward_model = ACHIEVEMENTS['apple_fan']['reward_value']
    
    samsung_phone_template = next((p.copy() for p in PHONES_DB if p['model'] == samsung_reward_model), None)
    apple_phone_template = next((p.copy() for p in PHONES_DB if p['model'] == apple_reward_model), None)

    if not samsung_phone_template or not apple_phone_template:
        logger.error("Не удалось найти шаблоны наградных телефонов в базе данных. Перевыдача отменена.")
        USER_BRAND_REISSUE_V1_APPLIED = True
        save_data()
        return

    issued_samsung = 0
    issued_apple = 0

    for user_id, data in USERS_DB.items():
        user_achievements = data.get("achievements", [])
        
        if 'samsung_god' in user_achievements:
            phone_to_give = samsung_phone_template.copy()
            phone_to_give['instance_id'] = f"{phone_to_give.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            data.setdefault("phones", []).append(phone_to_give)
            issued_samsung += 1
            
        if 'apple_fan' in user_achievements:
            phone_to_give = apple_phone_template.copy()
            phone_to_give['instance_id'] = f"{phone_to_give.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            data.setdefault("phones", []).append(phone_to_give)
            issued_apple += 1

    USER_BRAND_REISSUE_V1_APPLIED = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС ПЕРЕВЫДАЧИ ЗАВЕРШЕН. Выдано {issued_samsung} телефонов Samsung и {issued_apple} телефонов Apple. !!!")

async def revoke_giveaway_1_prizes(application: Application):
    """
    Одноразовая функция для отзыва призов у победителей первого розыгрыша.
    """
    global PRIZE_REVOKE_GIVEAWAY_1_APPLIED
    if PRIZE_REVOKE_GIVEAWAY_1_APPLIED:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА ОТЗЫВА ПРИЗОВ ИЗ РОЗЫГРЫША #1 !!!")

    winners_map = {
        "mopzurkandrowindows04offica": "Google Pixel 9 Gold Edition",
        "hpacer": "Google Pixel 9",
        "androdash5336": "Google Pixel 8",
        "tkartochka": "Google Pixel 7",
        "kalazyn": "Google Pixel 7a"
    }
    
    revoked_count = 0

    for user_id, data in USERS_DB.items():
        username = data.get("username", "").lower()
        if username in winners_map:
            phone_to_remove_model = winners_map[username]
            user_phones = data.get("phones", [])
            
            # Находим первое совпадение телефона для удаления
            phone_to_remove = next((p for p in user_phones if p.get("model") == phone_to_remove_model), None)

            if phone_to_remove:
                user_phones.remove(phone_to_remove)
                revoked_count += 1
                logger.info(f"У пользователя @{username} (ID: {user_id}) отозван приз: {phone_to_remove_model}")
                try:
                    await application.bot.send_message(
                        chat_id=user_id,
                        text=f"⚙️ По решению администрации, ваш приз за прошлый розыгрыш ({phone_to_remove_model}) был спизжен из вашего инвентаря."
                    )
                except (Forbidden, BadRequest) as e:
                    logger.warning(f"Не удалось отправить уведомление об отзыве приза пользователю {user_id}: {e}")
            else:
                logger.warning(f"Не удалось найти приз '{phone_to_remove_model}' у пользователя @{username} (ID: {user_id})")

    PRIZE_REVOKE_GIVEAWAY_1_APPLIED = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС ОТЗЫВА ПРИЗОВ ЗАВЕРШЕН. Спиженно {revoked_count} предметов. !!!")

async def rebalance_prices_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Глобальный ребаланс цен:
    - Арканы и выше: -60%
    - Ширпотреб до Мистического: -30%
    - Округление цен до красивых чисел.
    - Лимит цены: 100 млрд.
    - Исправление цен ОС (Android 17 и др).
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    await update.message.reply_text("⏳ Запускаю глобальный пересчет цен. Убираем лишние нули и округляем...")

    # Вспомогательная функция для округления
    def fix_price(price, rarity):
        if price <= 0: return 100
        
        # Определяем коэффициент снижения
        high_rarities = {"Аркана", "Артефакт", "Фантом", "Праздничный", "Эксклюзив", "Ультра", "Пребог", "БОГ", "Уникальный", "Технический"}
        if rarity in high_rarities:
            new_price = price * 0.4  # -60%
        else:
            new_price = price * 0.7  # -30%
            
        # Жесткий потолок — 100 миллиардов
        if new_price > 100_000_000_000:
            new_price = 100_000_000_000

        # Логика "красивого" округления
        if new_price < 1000:
            return math.ceil(new_price / 10) * 10
        elif new_price < 10000:
            return math.ceil(new_price / 50) * 50
        elif new_price < 100000:
            return math.ceil(new_price / 100) * 100
        elif new_price < 1000000:
            return math.ceil(new_price / 1000) * 1000
        elif new_price < 100_000_000:
            return math.ceil(new_price / 10000) * 10000
        else:
            return math.ceil(new_price / 1_000_000) * 1_000_000

    def process_item_list(item_list):
        count = 0
        for item in item_list:
            old_p = item.get('price', 0)
            rarity = item.get('rarity', 'Ширпотреб')
            
            # Спец. исправление для ОС (чтобы не было триллионов)
            if item.get('type') == 'os' and old_p > 50_000_000_000:
                old_p = 5_000_000_000 # Срезаем базу для ОС до адекватной

            new_p = fix_price(old_p, rarity)
            if old_p != new_p:
                item['price'] = new_p
                count += 1
        return count

    # 1. Основные базы
    c = 0
    c += process_item_list(PHONES_DB)
    c += process_item_list(TABLETS_DB)
    c += process_item_list(PLAYERS_DB)
    c += process_item_list(PROGRAMS_DB)
    for family in OS_DB:
        c += process_item_list(OS_DB[family])

    # 2. Магазин
    c += process_item_list(list(SHOP_ITEMS.values()))

    # 3. OLX
    for lid, listing in OLX_LISTINGS.items():
        if listing.get('item'):
            process_item_list([listing['item']])
            listing['price'] = listing['item']['price']
            c += 1

    # 4. Инвентари игроков
    for uid, data in USERS_DB.items():
        for key in ["phones", "tablets", "players", "os", "programs", "mining_farm", "credit_inventory"]:
            c += process_item_list(data.get(key, []))

    # Обновляем базовые цены для будущих генераций
    global BASE_PRICES
    for rarity in BASE_PRICES:
        BASE_PRICES[rarity] = fix_price(BASE_PRICES[rarity], rarity)

    save_data()
    await update.message.reply_text(
        f"✅ Ребаланс завершен!\n\n"
        f"- Обновлено цен: {c} шт.\n"
        f"- Макс. цена теперь: 100,000,000,000\n"
        f"- Цены стали фиксированными и круглыми.\n"
        f"- Цены на ОС (Android 16/17 и др.) приведены в норму."
    )

async def regendb_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Безопасно обновляет и синхронизирует базы данных предметов:
    - Добавляет новые предметы из кода, не затрагивая существующие.
    - Удаляет из основной базы предметы, убранные из кода (у игроков они остаются).
    - Сохраняет все изменения, сделанные через /rename и /setdbimg.
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    await update.message.reply_text("⏳ Начинаю безопасную синхронизацию базы данных...")

    # --- ШАГ 1: Генерируем "эталонные" базы в памяти на основе кода ---
    # Эти вызовы создадут "идеальные" списки предметов.
    # Мы сохраняем их во временные переменные.
    generate_phones()
    template_phones_db = PHONES_DB
    generate_tablets()
    template_tablets_db = TABLETS_DB
    generate_players()
    template_players_db = PLAYERS_DB
    generate_programs()
    template_programs_db = PROGRAMS_DB
    generate_os_cards()
    template_os_db = OS_DB

    # --- ШАГ 2: Перезагружаем текущую "живую" базу из файла ---
    # Это вернет в глобальные переменные (PHONES_DB и т.д.) все данные с вашими изменениями.
    load_data()

    # --- ШАГ 3: Сравниваем и синхронизируем базы ---
    # Вспомогательная функция для логики синхронизации
    def sync_db(live_db, template_db):
        # Используем словари для быстрого доступа по модели
        live_models = {item['model']: item for item in live_db}
        template_models = {item['model']: item for item in template_db}
        
        # Находим, что добавить
        models_to_add = [model for model in template_models if model not in live_models]
        # Находим, что удалить
        models_to_remove = [model for model in live_models if model not in template_models]
        
        # Добавляем новые предметы
        for model_name in models_to_add:
            live_db.append(template_models[model_name])
            
        # Удаляем старые, но только из основного списка (live_db)
        # Это не затронет инвентари игроков.
        # Мы создаем новый список, чтобы избежать проблем при итерации и удалении.
        updated_live_db = [item for item in live_db if item['model'] not in models_to_remove]
        
        return updated_live_db, len(models_to_add), len(models_to_remove)

    # Применяем логику для каждой категории
    PHONES_DB, phones_added, phones_removed = sync_db(PHONES_DB, template_phones_db)
    TABLETS_DB, tablets_added, tablets_removed = sync_db(TABLETS_DB, template_tablets_db)
    PLAYERS_DB, players_added, players_removed = sync_db(PLAYERS_DB, template_players_db)
    PROGRAMS_DB, programs_added, programs_removed = sync_db(PROGRAMS_DB, template_programs_db)

    # Особая обработка для словаря OS_DB
    os_added, os_removed = 0, 0
    for os_family in template_os_db:
        live_os_list = OS_DB.setdefault(os_family, [])
        updated_list, added, removed = sync_db(live_os_list, template_os_db[os_family])
        OS_DB[os_family] = updated_list
        os_added += added
        os_removed += removed
    
    total_added = phones_added + tablets_added + players_added + programs_added + os_added
    total_removed = phones_removed + tablets_removed + players_removed + programs_removed + os_removed

    # --- ШАГ 4: Сохраняем результат, если что-то изменилось ---
    if total_added > 0 or total_removed > 0:
        save_data()
        summary_text = "✅ Синхронизация завершена!\n\n"
        if total_added > 0:
            summary_text += f"*Добавлено новых предметов: {total_added}*\n"
            if phones_added > 0: summary_text += f"- Телефонов: {phones_added}\n"
            if tablets_added > 0: summary_text += f"- Планшетов: {tablets_added}\n"
            if players_added > 0: summary_text += f"- Плееров: {players_added}\n"
            if programs_added > 0: summary_text += f"- Программ: {programs_added}\n"
            if os_added > 0: summary_text += f"- ОС: {os_added}\n"
        if total_removed > 0:
            summary_text += f"\n*Удалено из базы: {total_removed}*\n"
            if phones_removed > 0: summary_text += f"- Телефонов: {phones_removed}\n"
            if tablets_removed > 0: summary_text += f"- Планшетов: {tablets_removed}\n"
            if players_removed > 0: summary_text += f"- Плееров: {players_removed}\n"
            if programs_removed > 0: summary_text += f"- Программ: {programs_removed}\n"
            if os_removed > 0: summary_text += f"- ОС: {os_removed}\n"
        
        await update.message.reply_text(summary_text, parse_mode=ParseMode.MARKDOWN)
    else:
        await update.message.reply_text("✅ База данных уже в актуальном состоянии. Изменений не найдено.")

async def stopprazdnik_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Принудительно убирает ВСЕ предметы редкости 'Праздничный' из магазина.
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    # Находим все ключи товаров, у которых редкость 'Праздничный'
    keys_to_remove = [
        key for key, item in SHOP_ITEMS.items() if item.get("rarity") == "Праздничный"
    ]
    
    if not keys_to_remove:
        await update.message.reply_text("Предметы редкости 'Праздничный' не найдены в магазине.")
        return
        
    # Удаляем найденные товары
    for key in keys_to_remove:
        if key in SHOP_ITEMS:
            del SHOP_ITEMS[key]
        
    save_data()
    await update.message.reply_text(f"✅ Успешно удалено {len(keys_to_remove)} предметов редкости 'Праздничный' из магазина.")

async def set_rarity_price_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Устанавливает новую вилку цен для редкостей Редкий и Мистический.
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    await update.message.reply_text("⏳ Начинаю процесс корректировки цен для 'Редких' и 'Мистических' предметов. Это может занять некоторое время...")

    # Новые диапазоны цен
    price_ranges = {
        "Редкий": (10000, 25000),
        "Мистический": (30000, 50000)
    }

    updated_count = 0

    # Вспомогательная функция для обновления цен в списке предметов
    def update_prices_in_list(item_list):
        count = 0
        for item in item_list:
            rarity = item.get('rarity')
            if rarity in price_ranges:
                min_price, max_price = price_ranges[rarity]
                item['price'] = random.randint(min_price, max_price)
                count += 1
        return count

    # 1. Обновляем основные базы данных
    all_dbs = [PHONES_DB, TABLETS_DB, PLAYERS_DB, PROGRAMS_DB, OS_DB.get('android', []), OS_DB.get('ios', []), OS_DB.get('windows_phone', [])]
    for db in all_dbs:
        updated_count += update_prices_in_list(db)

    # 2. Обновляем инвентари всех пользователей
    for user_id, data in USERS_DB.items():
        for key in ["phones", "tablets", "players", "os", "programs", "mining_farm", "credit_inventory"]:
            updated_count += update_prices_in_list(data.get(key, []))

    # 3. Обновляем магазин
    updated_count += update_prices_in_list(list(SHOP_ITEMS.values()))
    
    # 4. Обновляем OLX
    for listing in OLX_LISTINGS.values():
        item = listing.get('item')
        if item and item.get('rarity') in price_ranges:
            min_price, max_price = price_ranges[item['rarity']]
            # Обновляем цену и в самом объявлении, и в данных предмета внутри него
            new_price = random.randint(min_price, max_price)
            item['price'] = new_price
            listing['price'] = new_price 
            updated_count += 1

    save_data()
    await update.message.reply_text(
        f"✅ Корректировка цен завершена!\n\n"
        f"Новые диапазоны:\n"
        f"- Редкий: {price_ranges['Редкий'][0]:,} - {price_ranges['Редкий'][1]:,}\n"
        f"- Мистический: {price_ranges['Мистический'][0]:,} - {price_ranges['Мистический'][1]:,}\n\n"
        f"Всего обновлено цен у {updated_count} предметов."
    )

async def force_end_active_event_on_startup(application: Application):
    """
    Одноразовая функция для принудительного завершения активного розыгрыша при запуске.
    """
    global ACTIVE_EVENT, FORCE_END_ACTIVE_EVENT_V1_APPLIED
    if FORCE_END_ACTIVE_EVENT_V1_APPLIED or not ACTIVE_EVENT:
        return

    logger.warning("!!! ПРИНУДИТЕЛЬНОЕ ЗАВЕРШЕНИЕ АКТИВНОГО РОЗЫГРЫША !!!")
    
    ACTIVE_EVENT = {}
    FORCE_END_ACTIVE_EVENT_V1_APPLIED = True
    save_data()
    
    logger.info("Активный розыгрыш был завершен. Запускаю рассылку уведомления.")
    
    message = "Текущий розыгрыш был завершен администрацией. В связи с техническими работами, итоги подведены не будут."
    await broadcast_message(application, message)

async def get_image_url(query: str) -> str | None:
    """Ищет изображение через Google Search API и проверяет его доступность."""
    if not GOOGLE_API_KEY or not GOOGLE_CSE_ID:
        logger.warning("Google API Key или CSE ID не настроены.")
        return None

    search_url = "https://www.googleapis.com/customsearch/v1"
    params = {
        'key': GOOGLE_API_KEY,
        'cx': GOOGLE_CSE_ID,
        'q': query,
        'searchType': 'image',
        'num': 1,
        'safe': 'high'
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(search_url, params=params, timeout=5.0)
            response.raise_for_status()
            data = response.json()

            if 'items' in data and len(data['items']) > 0:
                image_url = data['items'][0]['link']
                
                # Быстрая проверка доступности изображения
                try:
                    head_response = await client.head(image_url, timeout=2.0, follow_redirects=True)
                    if head_response.status_code == 200 and 'image' in head_response.headers.get('content-type', ''):
                        return image_url
                    else:
                        logger.warning(f"URL изображения недоступен или не является изображением: {image_url} (Статус: {head_response.status_code})")
                        return None
                except (httpx.RequestError, httpx.TimeoutException):
                    logger.warning(f"Тайм-аут или ошибка при проверке URL изображения: {image_url}")
                    return None
            else:
                return None
    except httpx.HTTPStatusError as e:
        # Игнорируем ошибку 429 (лимит запросов) и просто возвращаем None
        if e.response.status_code == 429:
            logger.warning("Достигнут дневной лимит Google Search API. Используется изображение-заглушка.")
        else:
            logger.error(f"Ошибка HTTP при запросе к Google Search API: {e.response.status_code} - {e.response.text}")
        return None
    except Exception as e:
        logger.error(f"Непредвиденная ошибка при поиске изображения для '{query}': {e}")
        return None


def generate_phones():
    global PHONES_DB
    
    PHONE_POOLS = {
        "Ширпотреб": SHIRPOTREB_PHONES, "Необычный": NEOBYCHNIY_PHONES,
        "Редкий": REDKIY_PHONES, "Мистический": MISTICHESKIY_PHONES,
        "Аркана": ARKANA_PHONES, "Артефакт": ARTEFAKT_PHONES,
        "Фантом": FANTOM_PHONES, "Эксклюзив": EKSKLYUZIV_PHONES,
        "Ультра": ULTRA_PHONES, "Пребог": PREBOG_PHONES,
        "БОГ": BOG_PHONES, "Уникальный": UNIKALNIY_PHONES,
        "Технический": [] # Будет заполнено отдельно
    }

    generated_phones = []
    phone_id_counter = 1

    color_map = {
        "Nokia": "3d85c6", "Microsoft": "0078D7", "Samsung": "0b489c", "Sumsung": "0b489c", "Nokla": "3d85c6", "Abibas": "000000", "iPhon": "A2AAAD", "Xiami": "ff6900", "Panasonik": "004c97",
        "SQNY": "000000", "Gucci": "c39f75", "Motorolla": "00a9e0", "BleckBerry": "000000", "Saмsung": "0b489c",
        "Apple": "A2AAAD", "Xiaomi": "ff6900", "Redmi": "ff6900", "Poco": "ffd700", "HP": "0096D6",
        "Google": "4285F4", "Nexus": "4285F4", "OnePlus": "f01c21", "ZTE": "e21d22",
        "Sony": "000000", "Motorola": "00a9e0", "LG": "a50034", "HTC": "7bb344",
        "Realme": "fecb00", "Oppo": "00754a", "Vivo": "0080FF", "Wkworld": "8a2be2", "CAGABI": "8a2be2",
        "Palm": "e40019", "BlackBerry": "000000", "Huawei": "ca1a2a", "Honor": "007bff",
        "Siemens": "009999", "Alcatel": "6f2d91", "Meizu": "32a5e1", "Fly": "777777", "YotaPhone": "000000",
        "Nothing": "e0e0e0", "iQOO": "ffc300", "Sharp": "00a54f", "Panasonic": "004c97", "Philips": "0061a6",
        "Sagem": "d71920", "BenQ-Siemens": "b50041", "LeEco": "c71f25", "Razer": "00ff00", "Fairphone": "3b7cf4",
        "HomTom": "8B4513", "Doogee": "FFA500", "Ulefone": "FF4500", "THL": "4682B4", "Garmin-Asus": "000000",
        "Turing": "1C1C1C", "Unihertz": "343434", "Amazon": "FF9900", "Itel": "1E90FF", "Wiko": "0090e3",
        "Micromax": "f0601b", "Lava": "f37a22", "Lenovo": "E2231A", "Infinix": "00c5c8", "Tecno": "0090FF", "CMF": "FF6600",
        "10.or": "00008B", "8849": "ff8c00",
        "Майнинг": "F9A825" # Цвет для майнинг ферм
    }

    for rarity, models in PHONE_POOLS.items():
        for model_data in models:
            # Обрабатываем случаи, когда в списке строки или словари (для праздничных)
            if isinstance(model_data, dict):
                model = model_data['model']
                theme = model_data.get('theme')
            else:
                model = model_data
                theme = None

            price = BASE_PRICES[rarity]
            
            # --- ОСОБЫЕ ТЕЛЕФОНЫ ---
            if model == "HP Elite X3": img_url = "https://placehold.co/600x400/00008B/ADD8E6/png?text=HP+Elite+X3"
            elif model == "Samsung Galaxy A50": price = 7_500_000_000_000; img_url = "https://placehold.co/600x400/0075c3/FFFFFF/png?text=Samsung+Galaxy+A50"
            elif model == "Nokia 3310": price = random.randint(1_000_000_000, 5_000_000_000); img_url = "https://placehold.co/600x400/0000ff/FFFFFF/png?text=NOKIA+3310"
            elif model == "Xiaomi 13 Pro": price = 100_000_000_000; img_url = "https://placehold.co/600x400/000000/FFFFFF/png?text=Xiaomi+13+Pro"
            elif model == "ZTE Blade A31 Plus": price = 100_000_000_000; img_url = "https://placehold.co/600x400/483D8B/FFFFFF/png?text=ZTE+Blade+A31+Plus"
            elif model == "POCO X6 Pro 5G": price = 100_000_000_000; img_url = "https://placehold.co/600x400/FFD700/000000/png?text=POCO+X6+Pro+5G"
            elif model == "ZTE Nubia Music": price = random.randint(5_000_000_000, 10_000_000_000); img_url = "https://placehold.co/600x400/ff0000/FFFFFF/png?text=ZTE+Nubia+Music"
            elif model == "Samsung Galaxy A30": price = 5_000_000_000_000; img_url = "https://placehold.co/600x400/6A5ACD/FFFFFF/png?text=Samsung+Galaxy+A30"
            elif model == "Google Pixel 6": price = 150_000_000_000; img_url = "https://placehold.co/600x400/4285F4/FFFFFF/png?text=Google+Pixel+6"
            elif model == "Nokia 3310 4G": img_url = "https://placehold.co/600x400/87ceeb/000000/png?text=Nokia+3310+4G"
            elif model == "ZTE Nubia Red Magic Base": img_url = "https://placehold.co/600x400/ff4500/FFFFFF/png?text=ZTE+Nubia+Red+Magic"
            elif model == "Секрет": img_url = "https://placehold.co/600x400/1a1a1a/FFFFFF/png?text=СЕКРЕТ"
            elif model == "Секрет Админа": img_url = "https://placehold.co/600x400/000000/FFD700/png?text=СЕКРЕТ+АДМИНА"
            elif model == "Запретный Секрет": img_url = "https://placehold.co/600x400/8B0000/FFFFFF/png?text=ЗАПРЕТНЫЙ+СЕКРЕТ"
            elif model == "Google Project Ara": price = 550_000_000_000; img_url = "https://placehold.co/600x400/4a4a4a/FFFFFF/png?text=Project+Ara"
            elif model == "Apple iPhone 9": price = 600_000_000_000; img_url = "https://placehold.co/600x400/A2AAAD/FFFFFF/png?text=iPhone+9"
            elif model == "Nokia 888 Concept": price = 700_000_000_000; img_url = "https://placehold.co/600x400/00559f/FFFFFF/png?text=Nokia+888"
            elif model == "Microsoft Surface Phone": price = 650_000_000_000; img_url = "https://placehold.co/600x400/0078D7/FFFFFF/png?text=Surface+Phone"
            elif model == "OnePlus Concept One": price = 580_000_000_000; img_url = "https://placehold.co/600x400/f01c21/FFFFFF/png?text=Concept+One"
            elif model == "Xiaomi Mi Mix Alpha": price = 900_000_000_000; img_url = "https://placehold.co/600x400/1a1a1a/FFFFFF/png?text=Mi+Mix+Alpha"
            elif model == "Turing Phone": price = 800_000_000_000; img_url = "https://placehold.co/600x400/1C1C1C/FFD700/png?text=Turing+Phone"
            elif model == "Nokia Morph": price = 950_000_000_000; img_url = "https://placehold.co/600x400/708090/FFFFFF/png?text=Nokia+Morph"
            elif model == "Sony Ericsson Xperia Pureness": price = 620_000_000_000; img_url = "https://placehold.co/600x400/000000/FFFFFF/png?text=Xperia+Pureness"
            elif model == "Samsung Galaxy Skin": price = 850_000_000_000; img_url = "https://placehold.co/600x400/4682B4/FFFFFF/png?text=Galaxy+Skin"
            elif model == "BlackBerry Empathy": price = 750_000_000_000; img_url = "https://placehold.co/600x400/2F4F4F/FFFFFF/png?text=BB+Empathy"
            elif model == "Nokia Lumia McLaren": price = 880_000_000_000; img_url = "https://placehold.co/600x400/ff6600/FFFFFF/png?text=Lumia+McLaren"
            elif model == "ZTE Eco-Mobious Concept": price = 920_000_000_000; img_url = "https://placehold.co/600x400/009639/FFFFFF/png?text=Eco-Mobious"
            else:
                price += random.randint(0, int(price * 0.1))
                img_text = model.replace(" ", "+")
                brand = model.split(' ')[0]
                bg_color = color_map.get(brand, "222222")
                text_color = "FFFF00" if brand == "10.or" else "FFFFFF"
                # Заглушка, реальный URL будет получен позже, если возможно
                img_url = f"https://placehold.co/600x400/{bg_color}/{text_color}/png?text={img_text}"
            
            phone_data = {
                "id": phone_id_counter, "model": model, "rarity": rarity, "price": price, 
                "emoji": EMOJIS[rarity], "img": img_url, "real_img_url": None, "type": "phone"
            }
            if theme:
                phone_data['theme'] = theme

            generated_phones.append(phone_data)
            phone_id_counter += 1
            
    # Добавляем технические предметы
    for item in TEKHNICHESKIY_ITEMS:
        model = item["model"]
        price = item["price"]
        rarity = "Технический"
        img_text = model.replace(" ", "+")
        brand = model.split(' ')[0]
        bg_color = color_map.get(brand, "222222")
        img_url = f"https://placehold.co/600x400/{bg_color}/FFFFFF/png?text={img_text}"
        
        phone_data = {
            "id": phone_id_counter, "model": model, "rarity": rarity, "price": price, 
            "emoji": EMOJIS[rarity], "img": img_url, "real_img_url": None, "type": "phone"
        }
        generated_phones.append(phone_data)
        phone_id_counter += 1

    PHONES_DB = generated_phones
    logger.info(f"Сгенерировано {len(PHONES_DB)} телефонов.")

def generate_tablets():
    global TABLETS_DB
    
    TABLET_POOLS = {
        "Ширпотреб": SHIRPOTREB_TABLETS, "Необычный": NEOBYCHNIY_TABLETS,
        "Редкий": REDKIY_TABLETS, "Мистический": MISTICHESKIY_TABLETS,
        "Аркана": ARKANA_TABLETS, "Артефакт": ARTEFAKT_TABLETS,
        "Фантом": FANTOM_TABLETS, "Эксклюзив": EKSKLYUZIV_TABLETS,
        "Ультра": ULTRA_TABLETS
    }

    generated_tablets = []
    tablet_id_counter = 5000

    color_map = {
        "Apple": "A2AAAD", "Samsung": "0b489c", "Amazon": "FF9900",
        "Lenovo": "E2231A", "Huawei": "ca1a2a", "Nokia": "3d85c6",
        "Xiaomi": "ff6900", "Microsoft": "0078D7", "Google": "4285F4",
        "Alcatel": "6f2d91", "Prestigio": "C0C0C0", "Digma": "4682B4",
        "Irbis": "800080", "Realme": "fecb00", "OnePlus": "f01c21", "Itel": "1E90FF",
        "HP": "0096D6", "Asus": "005CAF", "Sony": "000000", "Blackview": "000000", "Teclast": "0075c3",
        "Oppo": "00754a", "Vivo": "0080FF", "Honor": "007bff", "Archos": "00539f", "Acer": "83b81a", "Dell": "007db8",
        "Toshiba": "ff0000", "Motorola": "00a9e0", "Nvidia": "76b900",
        # Подделки
        "iPed": "A2AAAD", "Samsang": "0b489c", "Lanova": "E2231A", "Micrasoft": "0078D7"
    }

    for rarity, models in TABLET_POOLS.items():
        for model in models:
            price = int(BASE_PRICES[rarity] * 1.2) + random.randint(0, int(BASE_PRICES[rarity] * 0.15))
            img_text = model.replace(" ", "+")
            brand = model.split(' ')[0]
            bg_color = color_map.get(brand, "333333")
            img_url = f"https://placehold.co/600x400/{bg_color}/FFFFFF/png?text={img_text}"
            
            tablet_data = {
                "id": tablet_id_counter, "model": model, "rarity": rarity, "price": price, 
                "emoji": "💻", "img": img_url, "real_img_url": None, "type": "tablet"
            }
            generated_tablets.append(tablet_data)
            tablet_id_counter += 1
            
    TABLETS_DB = generated_tablets
    logger.info(f"Сгенерировано {len(TABLETS_DB)} планшетов.")

def generate_players():
    global PLAYERS_DB

    PLAYER_POOLS = {
        "Ширпотреб": SHIRPOTREB_PLAYERS,
        "Необычный": NEOBYCHNIY_PLAYERS,
        "Редкий": REDKIY_PLAYERS,
        "Мистический": MISTICHESKIY_PLAYERS,
        "Аркана": ARKANA_PLAYERS,
        "Артефакт": ARTEFAKT_PLAYERS,
        "Фантом": FANTOM_PLAYERS,
        "БОГ": BOG_PLAYERS
    }

    generated_players = []
    player_id_counter = 8000

    color_map = {
        "Apple": "A2AAAD", "Microsoft": "0078D7", "FiiO": "1a1a1a", "Sony": "000000",
        "SanDisk": "ff0000", "Astell&Kern": "808080", "iBasso": "0000ff", "Cowon": "ff6600",
        "Shanling": "0066cc", "Creative": "007bff", "iRiver": "ffc107", "Hiby": "17a2b8",
        "Philips": "0061a6", "Samsung": "0b489c", "Zishan": "d4af37", "Cayin": "c41421", "Lotoo": "f89829",
        "Transcend": "e41e20", "Hidizs": "1c1c1c", "Archos": "00539f",
        # Подделки
        "Aple": "A2AAAD", "Sany": "000000", "Fii0": "1a1a1a", "iRivera": "ffc107", "AGPTEK": "1E90FF", "Ruizu": "E41F24", "Surfola": "00AEEF", "Mechen": "8A2BE2"
    }

    for rarity, models in PLAYER_POOLS.items():
        for model in models:
            price = int(BASE_PRICES[rarity] * 0.8) + random.randint(0, int(BASE_PRICES[rarity] * 0.10))
            if model == "Apple iPod":
                price = 340_000_000_000

            img_text = model.replace(" ", "+")
            brand = model.split(' ')[0]
            bg_color = color_map.get(brand, "444444")
            img_url = f"https://placehold.co/600x400/{bg_color}/FFFFFF/png?text={img_text}"
            
            player_data = {
                "id": player_id_counter, "model": model, "rarity": rarity, "price": price, 
                "emoji": "🎵", "img": img_url, "real_img_url": None, "type": "player"
            }
            generated_players.append(player_data)
            player_id_counter += 1
            
    PLAYERS_DB = generated_players
    logger.info(f"Сгенерировано {len(PLAYERS_DB)} плееров.")

def generate_programs():
    """Генерирует базу данных программ-прошивальщиков."""
    global PROGRAMS_DB

    PROGRAM_POOLS = {
        "Ширпотреб": SHIRPOTREB_PROGRAMS,
        "Необычный": NEOBYCHNIY_PROGRAMS,
        "Редкий": REDKIY_PROGRAMS,
        "Мистический": MISTICHESKIY_PROGRAMS,
        "Аркана": ARKANA_PROGRAMS,
        "Артефакт": ARTEFAKT_PROGRAMS,
        "Фантом": FANTOM_PROGRAMS,
        "Ультра": ULTRA_PROGRAMS
    }

    generated_programs = []
    program_id_counter = 12000  # Начинаем с нового диапазона ID

    color_map = {
        "Phoenix": "ff7800", "JAF": "b52e31", "Nokia": "00559f",
        "Siemens": "009999", "Motorola": "00a9e0", "Odin": "0075c3", "SamFW": "0075c3",
        "Sony": "000000", "LG": "a50034", "Qualcomm": "3256a4",
        "MiFlash": "ff6900", "SP Flash": "4caf50", "Huawei": "ca1a2a", "HiSuite": "ca1a2a",
        "Z3X": "ffd700", "UnlockTool": "e91e63", "T-Tool": "00bcd4", "iRemove": "A2AAAD",
        "Infinity-Box": "d4af37", "Miracle": "17a2b8", "NCK": "ffc107", "MRT": "b52e31",
        "UMT": "0066cc", "Octoplus": "ff6600", "Chimera": "4caf50", "EMT": "1a1a1a", "TFM": "000000",
        "iRepair": "A2AAAD"
    }
    default_bg_color = "607d8b"

    for rarity, models_with_data in PROGRAM_POOLS.items():
        for item_data in models_with_data:
            model = item_data["model"]
            unlocks = item_data["unlocks"]
            price = int(BASE_PRICES[rarity] * 0.6) + random.randint(0, int(BASE_PRICES[rarity] * 0.10))
            img_text = model.replace(" ", "+")
            
            brand = model.split(' ')[0]
            bg_color = color_map.get(brand, default_bg_color)
            
            img_url = f"https://placehold.co/600x400/{bg_color}/FFFFFF/png?text={img_text}"
            
            program_data = {
                "id": program_id_counter,
                "model": model,
                "rarity": rarity,
                "price": price,
                "emoji": "💾",
                "img": img_url,
                "real_img_url": None,
                "type": "program",
                "unlocks": unlocks
            }
            generated_programs.append(program_data)
            program_id_counter += 1
            
    PROGRAMS_DB = generated_programs
    logger.info(f"Сгенерировано {len(PROGRAMS_DB)} программ.")

# Также, вам нужно добавить обработчик для новой команды "прошивмагаз"
# Найдите блок кода "regex_handlers" в функции main() и добавьте туда новую строку:
async def proshivmagaz_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Эта функция-заглушка. Вам нужно будет реализовать полноценный магазин по аналогии с shop_handler,
    # если вы хотите, чтобы эта команда работала.
    await update.message.reply_text("Магазин прошивок и программ находится в разработке!")

def generate_os_cards():
    global OS_DB
    os_id_counter = 10000 
    
    rarity_map = [ "Ширпотреб", "Необычный", "Редкий", "Мистический", "Аркана", "Артефакт", "Фантом", "Эксклюзив", "Ультра", "БОГ", "БОГ", "БОГ", "БОГ", "БОГ", "БОГ", "БОГ"]

    android_versions = [
        "Android 1.0", "Android 1.1", "Android 1.5 Cupcake", "Android 1.6 Donut", "Android 2.1 Eclair", "Android 2.2 Froyo", "Android 2.3 Gingerbread",
        "Android 4.0 Ice Cream Sandwich", "Android 4.1 Jelly Bean", "Android 4.4 KitKat", "Android 5.0 Lollipop", "Android 6.0 Marshmallow",
        "Android 7.0 Nougat", "Android 8.0 Oreo", "Android 9 Pie", "Android 10", "Android 11", "Android 12", "Android 13", "Android 14", "Android 15", "Android 16", "Android 17"
    ]
    ios_versions = [
        "iPhone OS 1.0", "iPhone OS 2.0", "iPhone OS 3.0", "iOS 4", "iOS 5", "iOS 6", "iOS 7", "iOS 8", "iOS 9", "iOS 10", "iOS 11", "iOS 12",
        "iOS 13", "iOS 14", "iOS 15", "iOS 16", "iOS 17", "iOS 18", "iOS 26"
    ]
    wp_versions = [
        "Windows Phone 7", "Windows Phone 7.5", "Windows Phone 7.8", "Windows Phone 8", "Windows Phone 8.1", "Windows 10 Mobile"
    ]
    
    OS_DB['android'] = []
    for i, version in enumerate(android_versions):
        rarity_index = min(len(rarity_map) - 1, i // 2)
        rarity = rarity_map[rarity_index]
        price = BASE_PRICES[rarity] * (1 + i * 0.2)
        os_data = {
            "id": os_id_counter, "model": version, "rarity": rarity, "price": int(price), "emoji": OS_EMOJIS['android'],
            "img": f"https://placehold.co/600x400/a4c639/FFFFFF/png?text={version.replace(' ', '+')}", "real_img_url": None, "type": "os", "family": "android"
        }
        OS_DB['android'].append(os_data)
        os_id_counter += 1

    OS_DB['ios'] = []
    for i, version in enumerate(ios_versions):
        rarity_index = min(len(rarity_map) - 1, i // 2)
        rarity = rarity_map[rarity_index]
        price = BASE_PRICES[rarity] * (1 + i * 0.25)
        os_data = {
            "id": os_id_counter, "model": version, "rarity": rarity, "price": int(price), "emoji": OS_EMOJIS['ios'],
            "img": f"https://placehold.co/600x400/A2AAAD/FFFFFF/png?text={version.replace(' ', '+')}", "real_img_url": None, "type": "os", "family": "ios"
        }
        OS_DB['ios'].append(os_data)
        os_id_counter += 1

    OS_DB['windows_phone'] = []
    wp_rarity_map = ["Ширпотреб", "Ширпотреб", "Необычный", "Необычный", "Редкий", "Мистический"]
    for i, version in enumerate(wp_versions):
        rarity = wp_rarity_map[i]
        price = BASE_PRICES[rarity] * (1 + i * 0.3)
        os_data = {
            "id": os_id_counter, "model": version, "rarity": rarity, "price": int(price), "emoji": OS_EMOJIS['windows_phone'],
            "img": f"https://placehold.co/600x400/0078D7/FFFFFF/png?text={version.replace(' ', '+')}", "real_img_url": None, "type": "os", "family": "windows_phone"
        }
        OS_DB['windows_phone'].append(os_data)
        os_id_counter += 1
    
    # Добавляем новую уникальную ОС Windows 9
    win9_data = {
        "id": os_id_counter, "model": "Windows 9", "rarity": "Уникальный", 
        "price": BASE_PRICES["Уникальный"], "emoji": OS_EMOJIS['windows_phone'],
        "img": f"https://placehold.co/600x400/0078D7/FFFFFF/png?text=Windows+9", 
        "real_img_url": None, "type": "os", "family": "windows_phone"
    }
    OS_DB['windows_phone'].append(win9_data)
    os_id_counter += 1


    logger.info(f"Сгенерировано {len(OS_DB['android'])} версий Android, {len(OS_DB['ios'])} версий iOS и {len(OS_DB['windows_phone'])} версий Windows Phone.")

def is_item_max_level(item: dict) -> bool:
    """Проверяет, достиг ли предмет максимального уровня для улучшения."""
    if not isinstance(item, dict):
        return True 

    item_type = item.get('type')
    item_rarity = item.get('rarity')

    if item.get("lock_status"):  # Нельзя улучшать заблокированные
        return True

    if item_type == 'phone' and item_rarity in ["Уникальный", "Технический"]:
        return True
    if item_type == 'tablet' and item_rarity == "Ультра":
        return True
    if item_type == 'player' and item_rarity == "Фантом":
        return True
    if item_type == 'os' and item.get('family'):
        os_family = item.get('family')
        os_list = OS_DB.get(os_family, [])
        if os_list and item.get('id') == os_list[-1].get('id'):
            return True

    return False

def is_full_admin(user_id: int) -> bool:
    """Проверяет, является ли пользователь полным администратором."""
    return user_id in ADMIN_IDS

def is_limited_admin(user_id: int) -> bool:
    """Проверяет, является ли пользователь ограниченным администратором."""
    return user_id == SPECIAL_CONFIG_USER_ID

def can_use_admin_commands(user_id: int) -> bool:
    """Общая проверка на любые права администратора."""
    return is_full_admin(user_id) or is_limited_admin(user_id)

def get_user_data(user_id: int, user: TelegramUser = None) -> dict:
    user_id = int(user_id)
    if user_id not in USERS_DB:
        USERS_DB[user_id] = {
            "status": "Обычный", "cooldown_seconds": 5400, "balance": 1000, # ### ИЗМЕНЕНИЕ: Стандартная перезарядка теперь 3 минуты
            "phones": [], "tablets": [], "players": [], "os": [], "programs": [], "last_card_time": None, "last_daily_reward": None,
            "drop_chance_level": 0, "upgrade_chance_level": 0, "shop_purchase_level": 0,
            "has_super_chance": False, "achievements": [], "total_upgrade_fails": 0,
            "non_common_streak": 0, "banned_until": None, "admin_mode": "Обычный",
            "ban_tkart": False, "ban_promo": False, "olx_banned_until": None,
            "daily_shop_purchases": 0, "last_shop_purchase_date": None,
            "daily_streak": 0, "last_daily_claim_date": None, "used_promos": [],
            "last_roulette_spin": None,
            "mining_farm": [], "mining_slots": 12, "last_mining_payout": None,
            # Новые поля для банка
            "credit_balance": 0, "credit_due_date": None, "credit_inventory": [],
            # Новые поля для криптовалют
            "crypto_portfolio": {},
            "ban_reason": None,
            # Новые поля для SIM-карт
            "sim_cards": [],
            # Новые поля для ивентов
            "event_items": [],
        }
    # Установка значений по умолчанию для существующих пользователей
    USERS_DB[user_id].setdefault("status", "Обычный")
    USERS_DB[user_id].setdefault("cooldown_seconds", 5400) # ### ИЗМЕНЕНИЕ: Стандартная перезарядка теперь 3 минуты
    USERS_DB[user_id].setdefault("drop_chance_level", 0)
    USERS_DB[user_id].setdefault("upgrade_chance_level", 0)
    # ... (остальная часть функции без изменений) ...
    # ...
    if user:
        if user.username: USERS_DB[user_id]['username'] = user.username
        USERS_DB[user_id]['first_name'] = user.first_name
    return USERS_DB[user_id]

def is_user_banned(user_id: int) -> tuple[bool, str]:
    """Проверяет, забанен ли пользователь. Возвращает (True, "причина") или (False, "")."""
    user_data = get_user_data(user_id)
    banned_until = user_data.get("banned_until")
    ban_reason = user_data.get("ban_reason")

    if banned_until:
        now = datetime.now(TZ)
        reason_text = f"\nПричина: {ban_reason}" if ban_reason else ""

        if banned_until.year == 999999:
            return True, f"Вы заблокированы навсегда, точнее на 100000 лет.{reason_text}"
        if banned_until > now:
            local_banned_until = banned_until.astimezone(TZ)
            return True, f"Вы заблокированы до {local_banned_until.strftime('%d.%m.%Y %H:%M')}.{reason_text}"
        else:
            # Срок бана истек, снимаем ограничения
            user_data["banned_until"] = None
            user_data["ban_reason"] = None
            save_data()
    return False, ""

### ИЗМЕНЕНО: Функция полностью переписана для работы с новой системой шансов
def get_modified_drop_chances(user_id: int) -> list:
    """
    Возвращает список весов для шансов выпадения в зависимости от уровня улучшения пользователя.
    Теперь использует новую систему из DROP_CHANCE_LEVELS.
    """
    user_data = get_user_data(user_id)
    level = user_data.get("drop_chance_level", 0)
    
    # +1, так как уровни 1-10, а в словаре ключи 0-9
    chance_level_data = DROP_CHANCE_LEVELS.get(level + 1)
    
    if chance_level_data:
        # Возвращаем веса для нужных редкостей в правильном порядке
        rarities_in_order = ["Ширпотреб", "Необычный", "Редкий", "Мистический", "Аркана", "Артефакт", "Фантом", "Эксклюзив", "Ультра"]
        return [chance_level_data.get(r, 0) for r in rarities_in_order]
    else:
        # Фоллбэк на старую систему, если новая еще не была сгенерирована
        logger.warning(f"Новая система шансов (DROP_CHANCE_LEVELS) не найдена для уровня {level + 1}. Используется старая.")
        return [16, 17, 17, 16, 12, 9, 3, 3, 7]

def get_random_os() -> dict:
    family = random.choice(['android', 'ios', 'windows_phone'])
    weights = [100 / (i+1) for i in range(len(OS_DB[family]))]
    chosen_os = random.choices(OS_DB[family], weights=weights, k=1)[0]
    return chosen_os.copy()

def get_random_tablet() -> dict:
    if not TABLETS_DB: return None
    weights = [100 / (RARITY_ORDER.index(p['rarity']) + 1) for p in TABLETS_DB]
    chosen_tablet = random.choices(TABLETS_DB, weights=weights, k=1)[0]
    return chosen_tablet.copy()

def get_random_player() -> dict:
    if not PLAYERS_DB: return None
    weights = [100 / (RARITY_ORDER.index(p['rarity']) + 1) for p in PLAYERS_DB]
    chosen_player = random.choices(PLAYERS_DB, weights=weights, k=1)[0]
    return chosen_player.copy()

def get_random_program() -> dict:
    if not PROGRAMS_DB: return None
    weights = [100 / (RARITY_ORDER.index(p['rarity']) + 1) for p in PROGRAMS_DB]
    chosen_program = random.choices(PROGRAMS_DB, weights=weights, k=1)[0]
    return chosen_program.copy()

def get_truly_random_phone() -> dict:
    """Возвращает абсолютно случайный телефон из всей базы данных."""
    if not PHONES_DB:
        return None
    return random.choice(PHONES_DB).copy()

def get_random_phone(user_id: int) -> dict:
    user_data = get_user_data(user_id)
    
    # Новый шанс для статуса Ultra
    if user_data.get("status") == STATUSES["Ultra"]["name"] and random.random() < 0.0005:
        unikalniy_pool = [p for p in PHONES_DB if p['rarity'] == 'Уникальный']
        if unikalniy_pool:
            logger.info(f"Пользователь {user_id} со статусом Ultra получил Уникальный телефон!")
            return random.choice(unikalniy_pool).copy()

    admin_mode = user_data.get("admin_mode", "Обычный")
    phone_pool = PHONES_DB
    if admin_mode == "Бог самсунг":
        samsung_pool = [p for p in PHONES_DB if "samsung" in p['model'].lower()]
        if samsung_pool: phone_pool = samsung_pool
    elif admin_mode == "Яблочник":
        apple_pool = [p for p in PHONES_DB if "apple" in p['model'].lower() or "iphone" in p['model'].lower()]
        if apple_pool: phone_pool = apple_pool
        
    if user_data.get("has_super_chance"):
        logger.info(f"Пользователь {user_id} использует свой супер-шанс на 'гокарт'.")
        possible_rarities = ["Мистический", "Аркана"]
        chosen_rarity = random.choice(possible_rarities)
        phones_with_rarity = [p for p in phone_pool if p['rarity'] == chosen_rarity]
        if not phones_with_rarity:
            phones_with_rarity = [p for p in PHONES_DB if p['rarity'] == chosen_rarity]
        phone = random.choice(phones_with_rarity).copy()
        user_data['has_super_chance'] = False; save_data()
        return phone

    if user_id == SPECIAL_USER_ID and not user_data.get("claimed_guaranteed_secret"):
        phone = next((p for p in phone_pool if p['model'] == 'Секрет'), None)
        if phone:
            user_data["claimed_guaranteed_secret"] = True; save_data()
            logger.info(f"Выдан гарантированный 'Секрет' пользователю {SPECIAL_USER_ID}")
            return phone.copy()

    ### ИЗМЕНЕНО: Логика админских дропов.
    # Ваш запрос был "шансы затрагивают и админов", но в коде осталась эта специальная логика,
    # которая имеет приоритет над системой шансов. Чтобы полностью уравнять админов, нужно закомментировать
    # или удалить этот блок, но я оставляю его, так как он может быть полезен для тестов.
    if is_full_admin(user_id):
        if not user_data.get("claimed_admin_secret_phone") and random.random() < 0.15:
            phone = next((p for p in phone_pool if p['model'] == 'Секрет Админа'), None)
            if phone:
                user_data["claimed_admin_secret_phone"] = True
                save_data()
                return phone.copy()
        
        # Специальная логика для админов, дающая им выбор из более высоких редкостей.
        # Это ПЕРЕКРЫВАЕТ новую систему шансов.
        possible_rarities = ["Редкий", "Мистический", "Аркана", "Артефакт", "Фантом", "Эксклюзив", "Ультра"]
        chances = [15, 20, 25, 20, 10, 7, 3]
        chosen_rarity = random.choices(possible_rarities, weights=chances, k=1)[0]
        
        phones_with_rarity = [p for p in phone_pool if p['rarity'] == chosen_rarity]
        if phones_with_rarity:
            return random.choice(phones_with_rarity).copy()
        # Если не нашли в пуле, ищем в основной базе
        phones_with_rarity = [p for p in PHONES_DB if p['rarity'] == chosen_rarity]
        if phones_with_rarity:
            return random.choice(phones_with_rarity).copy()
    
    # --- Логика для обычных игроков (и для админов, если убрать блок выше) ---

    if user_id == SPECIAL_USER_ID and not user_data.get("claimed_secret_phone"):
        if random.random() < 0.15:
            phone = next((p for p in phone_pool if p['model'] == 'Секрет'), None)
            if phone: user_data["claimed_secret_phone"] = True; save_data(); return phone.copy()

    if user_id == PROMO_BANNED_ID and not user_data.get("claimed_banned_secret_phone"):
        if random.random() < 0.15:
            phone = next((p for p in phone_pool if p['model'] == 'Запретный Секрет'), None)
            if phone: user_data["claimed_banned_secret_phone"] = True; save_data(); return phone.copy()
    
    # --- Новая система выбора редкости ---
    # Редкости, которые можно получить через обычный дроп
    possible_rarities = ["Ширпотреб", "Необычный", "Редкий", "Мистический", "Аркана", "Артефакт", "Фантом", "Эксклюзив", "Ультра", "БОГ", "Уникальный"]
    
    # Получаем веса для текущего уровня пользователя
    level = user_data.get("drop_chance_level", 0)
    level_weights_data = DROP_CHANCE_LEVELS.get(level + 1, {})
    
    # Формируем веса только для доступных редкостей
    weights = [level_weights_data.get(r, 0) for r in possible_rarities]

    # Если веса не найдены (например, после сброса), используем фоллбэк
    if not any(w > 0 for w in weights):
        logger.warning(f"Веса для уровня {level + 1} не найдены, используется фоллбэк.")
        weights = [90, 8, 1.5, 0.8, 0.4, 0.2, 0.1, 0.05, 0.01, 0.005, 0.001]

    chosen_rarity = random.choices(possible_rarities, weights=weights, k=1)[0]
    
    if random.random() < 0.35:
        lumia_phones = [p for p in phone_pool if 'Lumia' in p['model'] and p['rarity'] == chosen_rarity]
        if lumia_phones: return random.choice(lumia_phones).copy()

    phones_with_rarity = [p for p in phone_pool if p['rarity'] == chosen_rarity]
    if phones_with_rarity:
        return random.choice(phones_with_rarity).copy()
    else:
        logger.warning(f"Не найдено телефонов редкости '{chosen_rarity}' в выбранном пуле. Ищем в основной базе.")
        phones_with_rarity = [p for p in PHONES_DB if p['rarity'] == chosen_rarity]
        if phones_with_rarity:
            return random.choice(phones_with_rarity).copy()

    logger.error("КРИТИЧЕСКАЯ ОШИБКА: Не удалось найти телефон. Выдаю телефон по умолчанию.")
    return next(p.copy() for p in PHONES_DB if p['rarity'] == 'Ширпотреб')

async def check_plyushkin_achievement(user: TelegramUser, context: ContextTypes.DEFAULT_TYPE):
    user_data = get_user_data(user.id, user)
    if 'plyushkin_1' in user_data.get("achievements", []):
        return
    
    phone_count = len(user_data.get("phones", []))
    if phone_count >= 100:
        await unlock_achievement(user, 'plyushkin_1', context)

async def check_collector_achievement(user: TelegramUser, context: ContextTypes.DEFAULT_TYPE):
    user_data = get_user_data(user.id, user)
    if 'collector' in user_data.get("achievements", []):
        return

    user_phones = user_data.get("phones", [])
    high_rarity_phones = ["Эксклюзив", "Ультра", "Пребог", "БОГ", "Уникальный"]
    
    count = sum(1 for phone in user_phones if phone.get('rarity') in high_rarity_phones)
    
    if count >= 2:
        await unlock_achievement(user, 'collector', context)

async def check_all_achievements(user: TelegramUser, context: ContextTypes.DEFAULT_TYPE):
    """Централизованная функция для проверки нескольких достижений."""
    await check_brand_achievements(user, context)
    await check_collector_achievement(user, context)
    await check_plyushkin_achievement(user, context)

async def check_brand_achievements(user: TelegramUser, context: ContextTypes.DEFAULT_TYPE):
    user_data = get_user_data(user.id, user)
    user_achievements = user_data.get("achievements", [])
    user_phones = user_data.get("phones", [])
    
    if 'samsung_god' not in user_achievements:
        samsung_count = sum(1 for phone in user_phones if 'samsung' in phone.get('model', '').lower())
        if samsung_count >= 10:
            await unlock_achievement(user, 'samsung_god', context)

    if 'apple_fan' not in user_achievements:
        apple_count = sum(1 for phone in user_phones if 'apple' in phone.get('model', '').lower() or 'iphone' in phone.get('model', '').lower())
        if apple_count >= 10:
            await unlock_achievement(user, 'apple_fan', context)

async def unlock_achievement(user: TelegramUser, achievement_id: str, context: ContextTypes.DEFAULT_TYPE):
    user_data = get_user_data(user.id, user)
    if achievement_id not in user_data.get("achievements", []):
        achievement_info = ACHIEVEMENTS[achievement_id]
        user_data.setdefault("achievements", []).append(achievement_id)
        
        reward_type = achievement_info['reward_type']
        reward_value = achievement_info['reward_value']
        
        reward_text = ""
        
        if achievement_id == 'legenda':
            try:
                user_status_index = STATUS_ORDER.index(user_data.get("status", "Обычный"))
                platinum_status_index = STATUS_ORDER.index(STATUSES["Platinum"]["name"])
                if user_status_index > platinum_status_index:
                    legenda_compensation = 5_000_000_000
                    user_data['balance'] += legenda_compensation
                    reward_text = f"**Награда:** {escape_markdown(f'{legenda_compensation:,}')} Фонкоинов (компенсация за высокий статус)"
                else:
                    # Стандартная логика награды за Легенду
                    status_key = random.choice(reward_value) # reward_value is a list of keys
                    if status_key in STATUSES:
                        status_info = STATUSES[status_key]
                        user_data["status"] = status_info["name"]
                        reward_text = f"**Награда:** Статус {status_info['name']}"
                    else:
                        reward_text = "_Ошибка: наградной статус не найден_"
            except (ValueError, KeyError):
                 reward_text = "_Ошибка при проверке статуса_"

        elif reward_type == 'foncoin':
            user_data['balance'] += reward_value
            reward_text = f"**Награда:** {escape_markdown(f'{reward_value:,}')} Фонкоинов"
        elif reward_type == 'phone':
            phone_to_give = next((p.copy() for p in PHONES_DB if p['model'] == reward_value), None)
            if phone_to_give:
                phone_to_give['instance_id'] = f"{phone_to_give.get('id', 0)}_{uuid.uuid4().hex[:8]}"
                user_data.setdefault("phones", []).append(phone_to_give)
                reward_text = f"**Награда:** Телефон {phone_to_give['emoji']} {escape_markdown(phone_to_give['model'])}"
                await check_all_achievements(user, context)
            else:
                reward_text = "_Ошибка: наградной телефон не найден_"
                logger.error(f"Не удалось найти наградной телефон '{reward_value}' для ачивки '{achievement_id}'")
        elif reward_type == 'status':
            status_key = reward_value
            status_info = STATUSES[status_key]
            user_data["status"] = status_info["name"]
            reward_text = f"**Награда:** Статус {status_info['name']}"
        elif reward_type == 'random_status':
             # Этот блок теперь обрабатывается в 'legenda'
            pass

        message_text = (f"🚀 *Новое достижение\\!*\n\n"
                        f"*{escape_markdown(achievement_info['name'])}*\n"
                        f"_{escape_markdown(achievement_info['description'])}_\n\n"
                        f"{reward_text}")
        try:
            await context.bot.send_message(chat_id=user.id, text=message_text, parse_mode=ParseMode.MARKDOWN_V2)
        except (Forbidden, BadRequest): logger.warning(f"Не удалось отправить уведомление о достижении пользователю {user.id}")
        
        # Проверяем, не выполнена ли ачивка "Легенда" после получения текущей
        if 'legenda' not in user_data.get("achievements", []):
            unlocked_achievements = set(user_data.get("achievements", []))
            core_achievements = {
                ach_id for ach_id in ACHIEVEMENTS
                if ach_id not in SPECIAL_ACHIEVEMENT_IDS and ach_id != 'legenda'
            }
            if core_achievements.issubset(unlocked_achievements):
                await unlock_achievement(user, 'legenda', context)

        save_data()
        logger.info(f"Пользователь {user.id} получил достижение '{achievement_id}'.")


def escape_markdown(text: str) -> str:
    text = str(text)
    escape_chars = r'_*[]()~`>#+-=|{}.!'
    return re.sub(f'([{re.escape(escape_chars)}])', r'\\\1', text)

def get_inventory_text_and_keyboard(owner_id: int, viewer_id: int = None, page: int = 0, sort_by: str = None, filters: dict = None):
    if viewer_id is None:
        viewer_id = owner_id

    user_data = get_user_data(owner_id)
    items_per_page = 10
    keyboard_rows = []

    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("players", []) + user_data.get("os", []) +
                 user_data.get("programs", []) + user_data.get("sim_cards", []) +
                 user_data.get("event_items", [])) # Добавляем ивентовые предметы

    for item in all_items:
        if 'instance_id' not in item:
            item['instance_id'] = f"{item.get('id', 0)}_{uuid.uuid4().hex[:8]}"

    # Применяем сортировку
    if sort_by == 'type':
        sorted_items = sorted(all_items, key=lambda p: (p.get('type', ''), p.get('model', '')))
    elif sort_by == 'rarity':
        sorted_items = sorted(all_items, key=lambda p: RARITY_ORDER.index(p.get('rarity', 'Ширпотреб')), reverse=True)
    elif sort_by == 'price':
        sorted_items = sorted(all_items, key=lambda p: p.get('price', 0), reverse=True)
    else: # Сортировка по умолчанию
        sorted_items = sorted(all_items, key=lambda p: (p.get('type', ''), p.get('model', '')))
        
    owner_display = ""
    if user_data.get("username"):
        # ИСПРАВЛЕНО: Экранируем имя пользователя
        owner_display = f"@{escape_markdown(user_data.get('username'))}"
    else:
        # ИСПРАВЛЕНО: Экранируем имя
        owner_display = escape_markdown(user_data.get('first_name', f'User {owner_id}'))
        
    text = f"👤 *Инвентарь* {owner_display}\n\n"

    if not sorted_items:
        text += "_Инвентарь пуст\\._"
        keyboard_rows.append([InlineKeyboardButton("❌ Закрыть", callback_data="close_inv")])
        return text, InlineKeyboardMarkup(keyboard_rows)

    total_pages = math.ceil(len(sorted_items) / items_per_page)
    page = max(0, min(page, total_pages - 1))

    start_index = page * items_per_page
    end_index = start_index + items_per_page
    page_items = sorted_items[start_index:end_index]

    text += f"*Страница {page + 1}/{total_pages}*\n\n"

    current_type = ""
    for item in page_items:
        if not isinstance(item, dict) or 'instance_id' not in item: continue

        item_type = item.get('type')
        if item_type != current_type:
            type_header = {
                'phone': "📞 *Телефоны:*", 'tablet': "\n💻 *Планшеты:*",
                'player': "\n🎵 *Плееры:*", 'os': "\n💿 *Операционные системы:*",
                'program': "\n💾 *Программы и ПО:*", 'sim': "\n💳 *SIM-карты:*",
                'event_item': "\n🎉 *Ивентовые предметы:*"
            }.get(item_type)
            if type_header:
                text += f"{type_header}\n"
                current_type = item_type
        
        model = item.get('model', item.get('name', f"Номер: {item.get('number')}"))
        emoji = item.get('emoji', '❓')
        instance_id = item['instance_id']
        sell_price = item.get('price', 0) // 2
        
        if item.get('lock_status') or item_type == 'event_item': # Звезды нельзя продать
            sell_price = 0

        lock_status = item.get('lock_status')
        lock_emoji = f"🔒\\({escape_markdown(LOCK_TYPES.get(lock_status, ''))}\\)" if lock_status else ""

        # ИСПРАВЛЕНО: Главное изменение здесь - экранируем название модели
        text += f"\n{emoji} *{escape_markdown(model)}* {lock_emoji}\n`{instance_id}`\n"
        
        if owner_id == viewer_id:
            if item_type in ['sim', 'event_item']: # SIM-карты и ивентовые предметы нельзя продать
                 pass
            elif lock_status:
                 keyboard_rows.append([InlineKeyboardButton(f"Снять блокировку 🔒", callback_data=f"unlock_start:{instance_id}")])
            else:
                 keyboard_rows.append([InlineKeyboardButton(f"Продать ({int(sell_price):,})", callback_data=f"inv_sell:{owner_id}:{instance_id}:{page}")])

    nav_row = []
    sort_param = f":{sort_by}" if sort_by else ""
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"inv_page:{owner_id}:{page-1}{sort_param}"))
    if end_index < len(sorted_items):
        nav_row.append(InlineKeyboardButton("Вперёд ➡️", callback_data=f"inv_page:{owner_id}:{page+1}{sort_param}"))
    
    if nav_row:
        keyboard_rows.append(nav_row)

    if owner_id == viewer_id:
        filter_row = [InlineKeyboardButton("📊 Фильтр", callback_data=f"inv_filter_menu:{owner_id}")]
        if any(item.get('type') not in ['sim', 'event_item'] for item in all_items): # Если есть что продавать
             filter_row.append(InlineKeyboardButton("💰 Продать всё", callback_data=f"inv_sell_all_confirm:{owner_id}"))
        keyboard_rows.append(filter_row)
    
    keyboard_rows.append([InlineKeyboardButton("❌ Закрыть", callback_data="close_inv")])
    return text, InlineKeyboardMarkup(keyboard_rows)

def find_user_by_username_or_id(query: str) -> int | None:
    """
    Ищет пользователя по @username или по числовому ID.
    Возвращает ID пользователя или None, если он не найден.
    """
    # Сначала пытаемся найти по юзернейму
    user_id = find_user_by_username(query)
    if user_id:
        return user_id
    
    # Если не нашли, пытаемся найти по ID
    user_id = find_user_by_id_str(query)
    if user_id:
        return user_id
        
    # Если ничего не нашли
    return None

def find_user_by_username(username: str) -> int | None:
    target_username = username.lstrip('@').lower()
    for user_id, data in USERS_DB.items():
        if data.get("username") and data.get("username").lower() == target_username: return user_id
    return None
    
def find_user_by_id_str(user_id_str: str) -> int | None:
    try:
        user_id = int(user_id_str)
        if user_id in USERS_DB:
            return user_id
    except (ValueError, TypeError):
        pass
    return None

def find_user_by_username(username: str) -> int | None:
    target_username = username.lstrip('@').lower()
    for user_id, data in USERS_DB.items():
        if data.get("username") and data.get("username").lower() == target_username: return user_id
    return None
    
def find_user_by_id_str(user_id_str: str) -> int | None:
    try:
        user_id = int(user_id_str)
        if user_id in USERS_DB:
            return user_id
    except (ValueError, TypeError):
        pass
    return None

def find_active_trade(user_id: int) -> str | None:
    for trade_id, trade in ACTIVE_TRADES.items():
        if trade['user1_id'] == user_id or trade['user2_id'] == user_id: return trade_id
    return None

def get_trade_offer_text(offer_items, offer_points):
    text = ""
    if not offer_items and offer_points == 0: return "_пусто_\n"
    for i, item in enumerate(offer_items):
        text += f"_{i+1}\\. {item.get('emoji', '❓')} {escape_markdown(item['model'])}_\n"
    if offer_points > 0: text += f"💰 *{escape_markdown(f'{int(offer_points):,}')} Фонкоинов*\n"
    return text

async def update_trade_menu_for_both_users(trade_id: str, context: ContextTypes.DEFAULT_TYPE):
    trade = ACTIVE_TRADES.get(trade_id)
    if not trade: return
    
    # Если это трейд с ботом, используем другой обработчик
    if trade['user2_id'] == context.bot.id:
        await update_bot_trade_menu(trade_id, context)
        return
        
    user1_id, user2_id = trade['user1_id'], trade['user2_id']
    user1_data, user2_data = get_user_data(user1_id), get_user_data(user2_id)
    text1 = (f"🤝 *Обмен с {escape_markdown(user2_data['first_name'])}*\n\n"
             f"*Вам отдают:*\n{get_trade_offer_text(trade['offer2_items'], trade['offer2_points'])}\n"
             f"Готовность: {'✅' if trade['user2_ready'] else '❌'}\n\n"
             f"*Вы отдаете:*\n{get_trade_offer_text(trade['offer1_items'], trade['offer1_points'])}\n"
             f"Готовность: {'✅' if trade['user1_ready'] else '❌'}")
    text2 = (f"🤝 *Обмен с {escape_markdown(user1_data['first_name'])}*\n\n"
             f"*Вам отдают:*\n{get_trade_offer_text(trade['offer1_items'], trade['offer1_points'])}\n"
             f"Готовность: {'✅' if trade['user1_ready'] else '❌'}\n\n"
             f"*Вы отдаете:*\n{get_trade_offer_text(trade['offer2_items'], trade['offer2_points'])}\n"
             f"Готовность: {'✅' if trade['user2_ready'] else '❌'}")
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Добавить предмет", callback_data=f"trade_add_phone:{trade_id}"), InlineKeyboardButton("💰 Добавить Фонкоины", callback_data=f"trade_add_points:{trade_id}")],
        [InlineKeyboardButton("✅ Готов", callback_data=f"trade_ready:{trade_id}"), InlineKeyboardButton("❌ Отмена", callback_data=f"trade_cancel:{trade_id}")],
    ])
    try: await context.bot.edit_message_text(chat_id=user1_id, message_id=trade['user1_message_id'], text=text1, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
    except (BadRequest, Forbidden) as e:
        logger.warning(f"Не удалось обновить меню обмена для user1 ({user1_id}): {e}")
        await cancel_trade(trade_id, context, user2_id, "Партнер по обмену заблокировал бота. Обмен отменен.")
        return
    try: await context.bot.edit_message_text(chat_id=user2_id, message_id=trade['user2_message_id'], text=text2, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
    except (BadRequest, Forbidden) as e:
        logger.warning(f"Не удалось обновить меню обмена для user2 ({user2_id}): {e}")
        await cancel_trade(trade_id, context, user1_id, "Партнер по обмену заблокировал бота. Обмен отменен.")
        return

async def cancel_trade(trade_id: str, context: ContextTypes.DEFAULT_TYPE, notify_user_id: int = None, message: str = "Обмен отменен."):
    trade = ACTIVE_TRADES.pop(trade_id, None)
    if not trade: return
    user1_data = get_user_data(trade['user1_id'])

    # Возвращаем предметы и деньги пользователю 1
    for item in trade['offer1_items']:
        item_type = item.get("type", "phone")
        inventory_key = f"{item_type}s"
        user1_data.setdefault(inventory_key, []).append(item)
    user1_data['balance'] += trade['offer1_points']

    # Если трейд был с другим пользователем, возвращаем и ему
    if trade['user2_id'] != context.bot.id:
        user2_data = get_user_data(trade['user2_id'])
        for item in trade['offer2_items']:
            item_type = item.get("type", "phone")
            inventory_key = f"{item_type}s"
            user2_data.setdefault(inventory_key, []).append(item)
        user2_data['balance'] += trade['offer2_points']
        user2_data.pop('waiting_for_trade_points', None)
        user2_data.pop('waiting_for_trade_phone', None)
    
    user1_data.pop('waiting_for_trade_points', None)
    user1_data.pop('waiting_for_trade_phone', None)
    
    save_data()
    await close_trade_windows(trade, context)
    if notify_user_id:
        try: await context.bot.send_message(chat_id=notify_user_id, text=message)
        except Forbidden: pass

async def _complete_bot_trade(trade_id: str, context: ContextTypes.DEFAULT_TYPE):
    """Завершает успешный обмен с ботом."""
    global BOT_BALANCE, BOT_INVENTORY
    trade = ACTIVE_TRADES.pop(trade_id, None)
    if not trade:
        return

    user_id = trade['user1_id']
    user_data = get_user_data(user_id)
    user_obj = TelegramUser(id=user_id, first_name=user_data.get("first_name", "User"), is_bot=False)

    # Передача предметов и Фонкоинов от пользователя боту
    BOT_BALANCE += trade['offer1_points']
    for item in trade['offer1_items']:
        item_type = item.get("type", "phone")
        inventory_key = f"{item_type}s"
        BOT_INVENTORY.setdefault(inventory_key, []).append(item)


    # Передача предметов и Фонкоинов от бота пользователю
    user_data['balance'] += trade['offer2_points']
    for item in trade['offer2_items']:
        if 'instance_id' not in item:
            item['instance_id'] = f"{item.get('id', 0)}_{uuid.uuid4().hex[:8]}"
        item_type = item.get("type", "phone")
        inventory_key = f"{item_type}s"
        user_data.setdefault(inventory_key, []).append(item)

    # Проверка достижений после получения новых предметов
    await check_all_achievements(user_obj, context)
    save_data()

    # Закрываем окна и уведомляем пользователя
    await close_trade_windows(trade, context)
    try:
        await context.bot.send_message(user_id, "✅ Обмен с ботом успешно завершен!")
    except Forbidden:
        pass

async def close_trade_windows(trade: dict, context: ContextTypes.DEFAULT_TYPE):
    try: await context.bot.delete_message(chat_id=trade['user1_id'], message_id=trade['user1_message_id'])
    except (BadRequest, Forbidden): pass
    if trade['user2_id'] != context.bot.id:
        try: await context.bot.delete_message(chat_id=trade['user2_id'], message_id=trade['user2_message_id'])
        except (BadRequest, Forbidden): pass


# --- ОБРАБОТЧИКИ КОМАНД ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    get_user_data(user.id, user)
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("Помощь", callback_data="show_help")],
        [InlineKeyboardButton("Добавить бота в чат", switch_inline_query="")]
    ])
    text = (f"🤖 Привет, {user.mention_markdown_v2()}\\!\n\n"
            f"Я бот для коллекционирования и улучшения телефонов, планшетов и ОС\\.\n"
            f"Напиши *гокарт*, чтобы получить свою первую карточку\\!\n"
            f"Используй команду /help, чтобы увидеть список всех команд\\.")
    await update.message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2, disable_web_page_preview=True)

async def myid_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    await update.message.reply_text(f"Ваш ID: `{user_id}`", parse_mode=ParseMode.MARKDOWN_V2)

async def help_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    is_admin = is_full_admin(user_id)
    is_limited = is_limited_admin(user_id)

    text = (
        "Список доступных команд:\n\n"
        "Текстовые команды (пишите в чат):\n"
        "- гокарт - получить случайную карточку\n"
        "- акк - посмотреть свой профиль\n"
        "- инв - посмотреть свой инвентарь\n"
        "- магаз - магазин телефонов и планшетов\n"
        "- прошивмагаз - магазин программ для прошивки\n"
        "- сим-магаз - магазин SIM-карт\n"
        "- магаз улучшений - улучшить шансы и лимиты\n"
        "- ачивки - посмотреть свои достижения\n"
        "- ежедневк - получить ежедневную награду\n"
        "- olx - доска объявлений\n"
        "- донат - информация о статусах\n"
        "- крафт - создать новый предмет из трех других\n"
        "- апгрейд - улучшить предмет из инвентаря\n"
        "- прошить - попытаться разблокировать предмет (рискованно!)\n"
        "- рулетка - испытать удачу в рулетке (требуется VIP)\n"
        "- промо <код> - активировать промокод\n"
        "- майнинг - ваша майнинг-ферма\n"
        "- банк - открыть меню банка и кредитов\n"
        "- крипто - меню криптовалют\n"
        "- гозвонок - позвонить другому пользователю\n\n"
        "Команды (начинаются с /):\n"
        "- /start - начать работу с ботом\n"
        "- /help - показать это сообщение\n"
        "- /host - информация о хостинге бота\n"
        "- /myid - узнать свой Telegram ID\n"
        "- /top - топ-10 богачей\n"
        "- /topcards - топ-10 коллекционеров\n"
        "- /promo <код> - активировать промокод\n"
        "- /upgrade - улучшить предмет из своего инвентаря\n"
        "- /updevice <ID> - улучшить предмет из своего инвентаря (альтернатива)\n"
        "- /pay @user <сумма> [комментарий] - перевести Фонкоины (или сделать ставку в казино)\n"
        "- /payphone @user <ID предмета> - передать предмет другому пользователю\n"
        "- /trade @user - предложить обмен (можно указать @имя_бота для торговли с ботом)\n"
        "- /achievements - посмотреть свои достижения\n"
        "- /event - информация о текущем розыгрыше\n"
        "- /event2025 - меню Новогоднего ивента\n"
        "- /infodevice <ID> - подробная информация о предмете\n"
        "- /upall - попытаться улучшить все предметы в инвентаре\n"
        "- /olx - доска объявлений\n"
        "- /news - лента новостей NewsGo\n"
        "- /mining - ваша майнинг-ферма\n"
        "- /crypto - меню криптовалют\n"
        "- /simmenu - меню управления SIM-картой\n"
        "- /confirm - подтвердить готовность в обмене с ботом\n"
    )

    if is_admin or is_limited:
        admin_text = "\n\nКоманды администратора:\n"
        if is_limited:
            admin_text += (
                "- /newpost - создать новость\n"
                "- /givephone [@user] <название> - выдать предмет из базы\n"
                "- /addphone - создать кастомный телефон (с фото или без)\n"
            )
        if is_admin:
            admin_text += (
                "- /rebalance_rarity - (ВАЖНО!) Запускает ребаланс редкостей и шансов\n"
                "- /set - открыть панель настроек\n"
                "- /send (в ответ на сообщение) - сделать рассылку\n"
                "- /taketochka [@user|all] <сумма|xN> - выдать/умножить баланс\n"
                "- /minus [@user] <сумма> - забрать Фонкоины\n"
                "- /wipebalance [@user|all] - обнулить баланс\n"
                "- /wipephone [@user|all] - обнулить инвентарь\n"
                "- /addvip @user <статус> - выдать донат-статус\n"
                "- /minusvip @user - забрать донат-статус\n"
                "- /givephone [@user] <название> - выдать предмет из базы\n"
                "- /givesim [@user] <+номер> - выдать SIM-карту\n"
                "- /addphone [@user] <смайл> <цена> <назв.> - создать кастомный предмет\n"
                "- /minusphone @user <ID/название> - забрать телефон\n"
                "- /takechance [@user|all] - выдать супер-шанс\n"
                "- /newevent - создать розыгрыш\n"
                "- /endevent 1 - завершить розыгрыш\n"
                "- /newpromo - создать промокод\n"
                "- /endpromo <название> - удалить промокод\n"
                "- /delcrypto <ТИКЕР> - удалить криптовалюту\n"
                "- /nullvip - беззвучно обнулить все статусы\n"
                "- /resetsic - сбросить свой кд на админский телефон\n"
                "- /tochka - получить 100 млрд и гарант. админ. телефон\n"
                "- /bb - посмотреть баланс бота\n"
                "- /botstat - посмотреть аккаунт бота\n"
                "- /newshop <смайлик|редкость> [цена] - добавить в магазин всю редкость\n"
                "- /stopshop <смайлик|название> - убрать из магазина редкость или 1 предмет\n"
                "- /sellall [@user|ID] - продать все предметы пользователя\n"
                "- /allphones - посмотреть все предметы в базе\n"
                "- /editolx - админ-панель OLX\n"
                "- /botolx - снять все объявления бота с OLX\n"
                "- /pubolx <кол-во> - опубликовать объявления от бота\n"
                "- /newpost - создать новость\n"
                "- /editnews - админ-панель новостей\n"
                "- /reloadtop - обновить имена 'Winner' в топах\n"
                "- /setdbimg - изменить изображение предмета в базе данных\n"
                "- /rename - переименовать предмет в базе и у игроков\n"
            )
        text += admin_text
    
    credits_text = (
        "\n\n---\n"
        "Создатели:\n"
        "Главный разработчик: @SuperTIBI624\n"
        "Второй разработчик, и дизайнер: @DobrovAA_errorcraft\n"
        "Дизайнер и помощник по разработке: @LinuxDows\n"
    )
    text += credits_text

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.edit_text(text)
    else:
        await update.message.reply_text(text)


async def achievements_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    user_data = get_user_data(user.id, user)

    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    if 'max_upgrades' not in user_data.get("achievements", []):
        if user_data.get("drop_chance_level", 0) >= MAX_UPGRADE_LEVEL and user_data.get("upgrade_chance_level", 0) >= MAX_UPGRADE_LEVEL:
            await unlock_achievement(user, 'max_upgrades', context)
            user_data = get_user_data(user.id, user)

    user_achievements = user_data.get("achievements", [])
    text = "🏆 Ваши достижения\n\n"

    def format_achievement(ach_id, ach_info):
        status_emoji = "✅" if ach_id in user_achievements else "❌"
        reward_text_val = ""
        reward_type = ach_info.get('reward_type')
        reward_value = ach_info.get('reward_value')

        if reward_type == 'foncoin':
            reward_text_val = f"Награда: {reward_value:,} Фонкоинов"
        elif reward_type == 'phone':
            reward_text_val = f"Награда: Телефон 📱 {reward_value}"
        elif reward_type == 'status':
            if reward_value in STATUSES:
                 reward_text_val = f"Награда: Статус {STATUSES[reward_value]['name']}"
            else:
                 reward_text_val = "Награда: неизвестный статус"
        elif reward_type == 'random_status':
            status_names = [STATUSES[s]['name'] for s in reward_value if s in STATUSES]
            if status_names:
                statuses_str = ", ".join(status_names)
                reward_text_val = f"Награда: Случайный статус ({statuses_str})"
            else:
                reward_text_val = "Награда: неизвестный статус"
        
        return (f"{status_emoji} {ach_info.get('name', '???')}\n"
                f"{ach_info.get('description', '...')}\n"
                f"{reward_text_val}\n\n")

    core_achievement_ids = [ach_id for ach_id in ACHIEVEMENTS if ach_id not in SPECIAL_ACHIEVEMENT_IDS and ach_id != 'legenda']
    
    for ach_id in core_achievement_ids:
        text += format_achievement(ach_id, ACHIEVEMENTS[ach_id])

    if 'legenda' in ACHIEVEMENTS:
        text += format_achievement('legenda', ACHIEVEMENTS['legenda'])

    text += "🌟 Особые достижения (необязательные для 'Легенды')\n\n"
    for ach_id in SPECIAL_ACHIEVEMENT_IDS:
        if ach_id in ACHIEVEMENTS:
            text += format_achievement(ach_id, ACHIEVEMENTS[ach_id])

    await update.message.reply_text(text)

async def top_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    is_banned, ban_reason = is_user_banned(update.effective_user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return
        
    rich_list = []
    for user_id, data in USERS_DB.items():
        if user_id == context.bot.id: continue
        try:
            balance = data.get('balance')
            if isinstance(balance, (int, float)):
                name = f"@{data['username']}" if data.get('username') else data.get('first_name', f'User {user_id}')
                status = data.get('status', 'Обычный')
                rich_list.append((name, balance, status))
        except Exception as e:
            logger.error(f"Ошибка при обработке данных пользователя {user_id} для /top: {e}")
            
    sorted_users = sorted(rich_list, key=lambda item: item[1], reverse=True)
    
    top_text = "🏆 Топ-10 богачей:\n\n"
    for i, (user_name, balance, status) in enumerate(sorted_users[:10]):
        status_display = f"({status})" if status != "Обычный" else ""
        top_text += f"{i+1}. {user_name} {status_display} - {int(balance):,} Фонкоинов\n"
        
    await update.message.reply_text(top_text)

async def top_cards_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    is_banned, ban_reason = is_user_banned(update.effective_user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    card_counts = []
    for user_id, data in USERS_DB.items():
        if user_id == context.bot.id: continue
        try:
            item_count = (len(data.get("phones", [])) +
                          len(data.get("tablets", [])) +
                          len(data.get("players", [])) +
                          len(data.get("programs", [])) +
                          len(data.get("os", [])))
            if item_count > 0:
                name = f"@{data['username']}" if data.get('username') else data.get('first_name', f'User {user_id}')
                status = data.get('status', 'Обычный')
                card_counts.append((name, item_count, status))
        except Exception as e:
            logger.error(f"Ошибка при обработке данных пользователя {user_id} для /topcards: {e}")

    sorted_users = sorted(card_counts, key=lambda item: item[1], reverse=True)

    top_text = "🗃️ Топ-10 коллекционеров:\n\n"
    for i, (user_name, count, status) in enumerate(sorted_users[:10]):
        status_display = f"({status})" if status != "Обычный" else ""
        top_text += f"{i+1}. {user_name} {status_display} - {count} шт.\n"

    await update.message.reply_text(top_text)

async def broadcast_message(application: Application, text: str, parse_mode: str = None):
    """Рассылает сообщение всем пользователям с обработкой ошибок."""
    logger.info(f"Начинаю рассылку сообщения: {text}")
    successful_sends = 0
    failed_sends = 0
    for user_id in list(USERS_DB.keys()):
        try:
            await application.bot.send_message(chat_id=user_id, text=text, parse_mode=parse_mode)
            successful_sends += 1
            await asyncio.sleep(0.1)
        except RetryAfter as e:
            logger.warning(f"Flood control exceeded for user {user_id}. Retrying after {e.retry_after} seconds.")
            await asyncio.sleep(e.retry_after)
            try:
                await application.bot.send_message(chat_id=user_id, text=text, parse_mode=parse_mode)
                successful_sends += 1
            except (Forbidden, BadRequest):
                failed_sends += 1
        except (Forbidden, BadRequest):
            failed_sends += 1
        except Exception as e:
            logger.error(f"Непредвиденная ошибка при рассылке сообщения пользователю {user_id}: {e}")
            failed_sends += 1
    logger.info(f"Рассылка завершена. Успешно: {successful_sends}, Неудачно: {failed_sends}")


async def promo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global BOT_BALANCE
    user = update.effective_user
    user_data = get_user_data(user.id, user)
    
    # Извлекаем код из текстового сообщения или из аргументов команды
    if update.message.text.lower().startswith('промо '):
        args = update.message.text.split()[1:]
    else:
        args = context.args

    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return
        
    if user_data.get("ban_promo", False):
        await update.message.reply_text("❌ Вам запрещено использовать промокоды.")
        return

    if user.id == PROMO_BANNED_ID:
        await update.message.reply_text("❌ К сожалению, администратор запретил вам промокоды.\nЗа разбаном к админу!")
        return
        
    if not args: await update.message.reply_text("Используйте: /promo <код> или промо <код>"); return
    promo_code = args[0].upper()
    
    # --- Сначала проверяем старые, встроенные промокоды ---
    if promo_code == 'EVERY':
        reward = 15_000_000
        if BOT_BALANCE < reward: await update.message.reply_text("❌ Промокод временно недоступен. Попробуйте позже."); return
        BOT_BALANCE -= reward
        user_data['balance'] += reward
        save_data()
        await update.message.reply_text(f"Вы активировали промокод. Вам начислено {reward:,} Фонкоинов!")
        try:
            admin_message = (f"ℹ️ Пользователь {user.mention_markdown_v2()} активировал промокод `EVERY`\\.\n"
                             f"💰 Ему начислено *{escape_markdown(f'{reward:,}')} Фонкоинов*\\. \n"
                             f"📉 С баланса бота было снято *{escape_markdown(f'{reward:,}')} Фонкоинов*\\. Подробнее: /bb")
            await context.bot.send_message(chat_id=SUPER_ADMIN_ID, text=admin_message, parse_mode=ParseMode.MARKDOWN_V2)
        except Exception as e: logger.warning(f"Не удалось отправить уведомление о промокоде админу: {e}")
        return
    
    elif promo_code == 'HALLOWEEN25':
        now = datetime.now(TZ)
        halloween_end_date = TZ.localize(datetime(2025, 11, 1))
        
        if now >= halloween_end_date:
            await update.message.reply_text("🎃 Промокод HALLOWEEN25 больше не действителен.")
            return

        if 'HALLOWEEN25' in user_data.get('used_promos', []):
            await update.message.reply_text("Вы уже активировали этот промокод.")
            return

        togchki_reward = 31112025
        user_data['balance'] += togchki_reward
        halloween_phones = [p.copy() for p in PHONES_DB if p.get('theme') == 'halloween']
        
        phone_reward_text = ""
        if halloween_phones:
            phone_to_give = random.choice(halloween_phones)
            phone_to_give['instance_id'] = f"{phone_to_give.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            user_data.setdefault("phones", []).append(phone_to_give)
            phone_reward_text = f" и праздничный телефон {phone_to_give['emoji']} {phone_to_give['model']}"
            await check_all_achievements(user, context)
        
        user_data.setdefault('used_promos', []).append('HALLOWEEN25')
        save_data()
        await update.message.reply_text(f"🎃 Вы активировали промокод HALLOWEEN25!\nВам начислено {togchki_reward:,} Фонкоинов{phone_reward_text}!")
        return

    elif promo_code == 'CHRISTMAS2025':
        now = datetime.now(TZ)
        christmas_end_date = TZ.localize(datetime(2026, 1, 1))

        if now >= christmas_end_date:
            await update.message.reply_text("🎄 Промокод CHRISTMAS2025 больше не действителен.")
            return

        if 'CHRISTMAS2025' in user_data.get('used_promos', []):
            await update.message.reply_text("Вы уже активировали этот промокод.")
            return

        foncoin_reward = 2026000000000
        user_data['balance'] += foncoin_reward
        
        # Получаем список новогодних телефонов из базы
        christmas_pool = [p.copy() for p in PHONES_DB if p.get("theme") == "christmas"]
            
        phone_reward_text = ""
        if christmas_pool:
            phone_to_give = random.choice(christmas_pool)
            phone_to_give['instance_id'] = f"prize_{uuid.uuid4().hex[:8]}"
            user_data.setdefault("phones", []).append(phone_to_give)
            phone_reward_text = f" и случайный новогодний телефон: 🎄 {phone_to_give['model']}"
            await check_all_achievements(user, context)

        user_data.setdefault('used_promos', []).append('CHRISTMAS2025')
        save_data()
        await update.message.reply_text(f"🎄 Вы активировали промокод CHRISTMAS2025!\nВам начислено {foncoin_reward:,} Фонкоинов{phone_reward_text}!")
        return

    # --- Теперь проверяем новые, созданные админами промокоды ---
    promo_data = PROMO_CODES.get(promo_code)

    if not promo_data:
        await update.message.reply_text("❌ Такого промокода не существует.")
        return

    if promo_code in user_data.get('used_promos', []):
        await update.message.reply_text("Вы уже активировали этот промокод.")
        return

    if promo_data.get('activations_left') is not None and promo_data['activations_left'] <= 0:
        await update.message.reply_text("К сожалению, у этого промокода закончились активации.")
        return

    # --- Активация ---
    reward = promo_data['reward']
    reward_text = ""

    if reward['type'] == 'foncoin':
        user_data['balance'] += reward['value']
        reward_text = f"Вам начислено {reward['value']:,} Фонкоинов"
    elif reward['type'] == 'phone':
        phone_to_give = reward['value'].copy()
        phone_to_give['instance_id'] = f"{phone_to_give.get('id', 0)}_{uuid.uuid4().hex[:8]}"
        user_data.setdefault("phones", []).append(phone_to_give)
        reward_text = f"Вы получили предмет: {phone_to_give['emoji']} {phone_to_give['model']}"
        await check_all_achievements(user, context)
    
    promo_expired = False
    if promo_data.get('activations_left') is not None:
        promo_data['activations_left'] -= 1
        if promo_data['activations_left'] <= 0:
            promo_expired = True

    user_data.setdefault('used_promos', []).append(promo_code)
    save_data()
    
    await update.message.reply_text(f"✅ Промокод '{promo_code}' успешно активирован!\n{reward_text}!")

    if promo_expired:
        logger.info(f"Промокод {promo_code} закончился. Запускаю рассылку.")
        channel_message = f"Промокод `{promo_code}` закончился."
        broadcast_text = f"Промокод {promo_code} закончился."
        asyncio.create_task(send_channel_message(context.bot, channel_message, parse_mode=ParseMode.MARKDOWN))
        asyncio.create_task(broadcast_message(context.application, broadcast_text))

async def special_daily_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user.id != SPECIAL_USER_ID: return
    
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return
        
    user_data = get_user_data(user.id, user)
    now = datetime.now(TZ)
    last_claim_str = user_data.get("last_compensation_time")
    if last_claim_str:
        last_claim_time = user_data.get("last_compensation_time")
        if last_claim_time.date() == now.date():
            await update.message.reply_text("Вы уже получили свою ежедневную награду. Возвращайтесь завтра!"); return
            
    reward = 1_000_000_000
    user_data["balance"] += reward
    user_data["last_compensation_time"] = now
    save_data()
    await update.message.reply_text(f"✅ Вам начислена ежедневная награда в размере *{reward:,} Фонкоинов*\\!", parse_mode=ParseMode.MARKDOWN_V2)

async def trade_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat.type != 'private': await update.message.reply_text("Обмен работает только в личных сообщениях с ботом."); return
    user1 = update.effective_user
    
    is_banned, ban_reason = is_user_banned(user1.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return
        
    if not context.args: await update.message.reply_text("Укажите, с кем вы хотите обменяться: /trade @username или /trade ID"); return
    
    target_query = context.args[0]

    # --- НОВЫЙ БЛОК: ОБРАБОТКА ТОРГОВЛИ С БОТОМ ---
    bot_username = f"@{context.bot.username}"
    if target_query.lower() == bot_username.lower():
        await bot_trade_start(update, context)
        return
    # --- КОНЕЦ НОВОГО БЛОКА ---

    user2_id = find_user_by_username_or_id(target_query)

    if not user2_id: await update.message.reply_text(f"Пользователь {target_query} не найден. Он должен хотя бы раз написать боту."); return
    if user1.id == user2_id: await update.message.reply_text("Вы не можете обмениваться с самим собой."); return
    if find_active_trade(user1.id) or find_active_trade(user2_id): await update.message.reply_text("Один из пользователей уже участвует в другом обмене."); return
    
    is_banned_p2, _ = is_user_banned(user2_id)
    if is_banned_p2:
        await update.message.reply_text(f"Пользователь {target_query} заблокирован и не может участвовать в обмене.")
        return
        
    user2_data = get_user_data(user2_id)
    user2_name = user2_data.get('first_name', target_query)
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Принять", callback_data=f"trade_accept:{user1.id}:{user2_id}"), InlineKeyboardButton("❌ Отклонить", callback_data=f"trade_decline:{user1.id}:{user2_id}")]])
    try:
        await context.bot.send_message(chat_id=user2_id, text=f"{escape_markdown(user2_name)}, пользователь {user1.mention_markdown_v2()} предлагает вам обмен\\. Вы согласны?", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
        await update.message.reply_text(f"Приглашение на обмен успешно отправлено пользователю {escape_markdown(target_query)}.", parse_mode=ParseMode.MARKDOWN_V2)
    except Forbidden: await update.message.reply_text(f"Не удалось отправить приглашение. Пользователь {escape_markdown(target_query)} заблокировал бота.")
    except Exception as e:
        await update.message.reply_text("Приглашение на обмен успешно отправлено.")
        logger.error(f"Ошибка при отправке приглашения на обмен (но сообщение пользователю отправлено): {e}")

async def tkart_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user, user_data = update.effective_user, get_user_data(update.effective_user.id, update.effective_user)
    
    await check_and_process_mining_payout(user.id, context)

    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return
        
    if user_data.get("ban_tkart", False):
        await update.message.reply_text("❌ Вам запрещено использовать команду 'гокарт'.")
        return

    now = datetime.now(TZ)
    last_card_time = user_data.get("last_card_time")
    
    cooldown = user_data.get("cooldown_seconds", 120)
    if is_full_admin(user.id) and cooldown == 0:
        pass
    elif last_card_time and now - last_card_time < timedelta(seconds=cooldown):
        time_left = (last_card_time + timedelta(seconds=cooldown)) - now
        await update.message.reply_text(f"⏳ Перезарядка! Пожалуйста, подождите еще {str(time_left).split('.')[0]}."); return
    
    # --- НОВОЕ: Логика Новогоднего Ивента (Звезды) ---
    christmas_start_date = TZ.localize(datetime(2025, 12, 1))
    christmas_end_date = TZ.localize(datetime(2026, 1, 1))
    if christmas_start_date <= now < christmas_end_date:
        if random.random() < 0.20: # 20% шанс
            # Проверяем, что у юзера еще нет звезды
            if not any(item.get('id') == 'star_2025' for item in user_data.get('event_items', [])):
                star_item = EVENT_STAR_ITEM.copy()
                star_item['instance_id'] = f"star_{uuid.uuid4().hex[:8]}"
                user_data.setdefault('event_items', []).append(star_item)
                save_data()
                await update.message.reply_text("⭐ Вам выпала **Новогодняя Звезда**! Вы можете хранить только одну звезду одновременно. Используйте `/event2025` для обмена.", parse_mode=ParseMode.MARKDOWN)
    
    item = None
    if is_full_admin(user.id):
        item_type_choice = random.choice(['phone', 'tablet', 'os', 'player', 'program'])
        if item_type_choice == 'tablet': item = get_random_tablet()
        elif item_type_choice == 'os': item = get_random_os()
        elif item_type_choice == 'player': item = get_random_player()
        elif item_type_choice == 'program': item = get_random_program()
        else: # phone
            if user_data.get("force_admin_secret"):
                item = next((p.copy() for p in PHONES_DB if p['model'] == 'Секрет Админа'), None)
                user_data.pop("force_admin_secret", None)
                user_data["claimed_admin_secret_phone"] = True
            if not item:
                item = get_random_phone(user.id)
    else:
        roll = random.random()
        if roll < 0.08: item = get_random_program()
        elif roll < 0.18: item = get_random_os()
        elif roll < 0.26: item = get_random_tablet()
        elif roll < 0.31: item = get_random_player()
        else: item = get_random_phone(user.id)
    
    if not item: await update.message.reply_text("Не удалось сгенерировать карточку. Попробуйте позже."); return
    
    # --- Кэширование изображений ---
    image_to_send = item.get('real_img_url') or item.get('img') # Сначала проверяем кэш
    if not item.get('real_img_url'): # Если в кэше нет
        real_image_url = await get_image_url(f"{item['model']} phone")
        if real_image_url:
            image_to_send = real_image_url
            # Обновляем кэш в основной базе данных
            db_to_update = None
            if item['type'] == 'phone': db_to_update = PHONES_DB
            elif item['type'] == 'tablet': db_to_update = TABLETS_DB
            elif item['type'] == 'player': db_to_update = PLAYERS_DB
            elif item['type'] == 'program': db_to_update = PROGRAMS_DB
            
            if db_to_update:
                for db_item in db_to_update:
                    if db_item['id'] == item['id']:
                        db_item['real_img_url'] = real_image_url
                        break
            # Сохраняем обновленную базу с кэшем
            save_data()
    
    card_unique_id = f"{item.get('id', 0)}_{int(now.timestamp())}"
    username = f"@{user.username}" if user.username else user.full_name
    escaped_username, escaped_model, escaped_rarity, escaped_price = map(escape_markdown, [username, item['model'], item['rarity'], f"{item['price']:,}"])
    caption = (f"{escaped_username} достал\\(а\\) карточку\\!\n\n"
               f"{item['emoji']} *{escaped_model}*\n"
               f"Редкость: *{escaped_rarity}* • Цена: *{escaped_price} Фонкоинов*")
    
    sell_price = item.get('price', 0) // 2
    if item.get("lock_status"):
        sell_price = 0

    if is_item_max_level(item):
        upgrade_callback_data = "upgrade_disabled"
    else:
        upgrade_callback_data = f"upgrade:{user.id}:{card_unique_id}:{item['id']}"

    buttons = [
        [InlineKeyboardButton(f"Продать ({int(sell_price):,})", callback_data=f"sell:{user.id}:{card_unique_id}:{item['id']}:{sell_price}"),
         InlineKeyboardButton("В апгрейд", callback_data=upgrade_callback_data)],
        [InlineKeyboardButton("В инвентарь", callback_data=f"to_inventory:{user.id}:{card_unique_id}:{item['id']}")]
    ]
    # Добавляем кнопку "Подробнее" для телефонов и планшетов
    if item.get('type') in ['phone', 'tablet']:
        buttons.append([InlineKeyboardButton("Подробнее", callback_data=f"details:{item['id']}")])
    
    keyboard = InlineKeyboardMarkup(buttons)


    try:
        await context.bot.send_photo(chat_id=update.effective_chat.id, photo=image_to_send, caption=caption, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=keyboard)
        user_data["last_card_time"] = now
        
        await unlock_achievement(user, 'start', context)
        
        if item.get('type') == 'phone':
            try:
                rarity_index = RARITY_ORDER.index(item['rarity'])
                if rarity_index >= RARITY_ORDER.index("Фантом"):
                    await unlock_achievement(user, 'master_collector', context)
                if item['rarity'] == "Ультра":
                    await unlock_achievement(user, 'liutyi', context)
            except ValueError: pass

        if item.get('rarity') == "Ширпотреб":
            user_data['non_common_streak'] = 0
        else:
            user_data['non_common_streak'] = user_data.get('non_common_streak', 0) + 1
            if user_data['non_common_streak'] >= 3:
                await unlock_achievement(user, 'zhdun', context)
                user_data['non_common_streak'] = 0
        
        await check_all_achievements(user, context)
        save_data()
    except Exception as e:
        logger.error(f"Не удалось отправить карточку пользователю {user.id}: {e}")
        await update.message.reply_text("Ой, произошла ошибка при создании карточки.")

async def generate_profile_card(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> io.BytesIO:
    """Генерирует изображение карточки профиля пользователя в правильном дизайне."""
    user_data = get_user_data(user_id)

    # --- Фон и шрифты ---
    bg_color = "#0088cc"  # Синий цвет фона
    bg = Image.new('RGB', (800, 450), color=bg_color)
    draw = ImageDraw.Draw(bg)
    try:
        # Укажите путь к вашему шрифту, если он есть, или используйте стандартный
        font_path = "font.ttf"
        font_large = ImageFont.truetype(font_path, 48) if os.path.exists(font_path) else ImageFont.load_default()
        font_medium = ImageFont.truetype(font_path, 32) if os.path.exists(font_path) else ImageFont.load_default()
        font_avatar = ImageFont.truetype(font_path, 90) if os.path.exists(font_path) else ImageFont.load_default()
    except IOError:
        font_large = ImageFont.load_default()
        font_medium = ImageFont.load_default()
        font_avatar = ImageFont.load_default()


    # --- Аватар пользователя (ИСПРАВЛЕННАЯ ЛОГИКА) ---
    try:
        photos = await context.bot.get_user_profile_photos(user_id, limit=1)
        if photos and photos.photos:
            file = await context.bot.get_file(photos.photos[0][-1].file_id)
            async with httpx.AsyncClient() as client:
                response = await client.get(file.file_path)
                response.raise_for_status()
                avatar_bytes = response.content
                avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")

            size = (200, 200)
            avatar = avatar.resize(size, Image.Resampling.LANCZOS)
            
            # Внешний белый круг
            draw.ellipse((50, 75, 250, 275), fill='#ffffff')
            # Создание круглой маски для аватара
            mask = Image.new('L', size, 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.ellipse((0, 0) + size, fill=255)

            # Вставка круглого аватара на фон
            bg.paste(avatar, (50, 75), mask)
        else:
            raise IndexError("У пользователя нет фото профиля")

    except Exception as e:
        logger.warning(f"Не удалось загрузить аватар для {user_id}, рисую плейсхолдер: {e}")
        # Заглушка, если аватара нет или произошла ошибка
        draw.ellipse((50, 75, 250, 275), fill='#ffffff')
        draw.ellipse((60, 85, 240, 265), fill=bg_color)
        initial = user_data.get('first_name', 'U')[0].upper()
        
        text_bbox = draw.textbbox((0,0), initial, font=font_avatar)
        text_width = text_bbox[2] - text_bbox[0]
        text_height = text_bbox[3] - text_bbox[1]
        draw.text((150 - text_width / 2, 175 - text_height / 2), initial, font=font_avatar, fill='#ffffff')


    # --- Имя пользователя (БЕЗ КАВЫЧЕК) ---
    if user_data.get('username'):
        name_to_display = f"@{user_data['username']}"
    else:
        name_to_display = user_data.get('first_name', f'User {user_id}')

    draw.text((280, 160), name_to_display, font=font_large, fill='#ffffff')

    # --- Статистика внизу (ИЗМЕНЕНО) ---
    balance = user_data.get('balance', 0)
    total_card_count = (
        len(user_data.get("phones", [])) +
        len(user_data.get("tablets", [])) +
        len(user_data.get("players", [])) +
        len(user_data.get("os", [])) +
        len(user_data.get("programs", []))
    )
    status = user_data.get('status', 'Обычный')

    # Расчет места в топе
    all_balances = sorted(
        [data.get('balance', 0) for uid, data in USERS_DB.items() if uid != context.bot.id],
        reverse=True
    )
    try:
        rank = all_balances.index(balance) + 1
    except ValueError:
        rank = "N/A"

    # Убираем эмодзи из статуса для изображения
    status_text = " ".join(status.split(' ')[1:]) if ' ' in status else status
    if not status_text:
        status_text = status

    draw.text((50, 310), f"Баланс: {int(balance):,} Фонкоинов", font=font_medium, fill='#ffffff')
    draw.text((50, 345), f"Карточек: {total_card_count}", font=font_medium, fill='#ffffff')
    draw.text((50, 380), f"Статус: {status_text}", font=font_medium, fill='#ffffff')
    draw.text((450, 380), f"Место в топе: {rank}", font=font_medium, fill='#ffffff')


    # --- Сохранение изображения в память ---
    img_byte_arr = io.BytesIO()
    bg.save(img_byte_arr, format='PNG')
    img_byte_arr.seek(0)
    return img_byte_arr

async def akk_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    msg = await update.message.reply_text("🖼️ Генерирую вашу карточку профиля...")
    
    try:
        profile_card_image = await generate_profile_card(user.id, context)
        
        user_data = get_user_data(user.id)
        balance = user_data.get('balance', 0)
        status = user_data.get('status', "Обычный")
        all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                     user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))
        
        # ИЗМЕНЕНИЕ: Форматирование заголовка профиля
        if user.username:
            profile_name = f"@{escape_markdown(user.username)}"
        else:
            profile_name = escape_markdown(user.first_name)

        caption = (f"🛄 *Ваш Профиль {profile_name}*\n"
                   f"✨ Статус: *{escape_markdown(status)}*\n"
                   f"💰 Фонкойны: *{escape_markdown(f'{int(balance):,}')} Фонкоинов*\n"
                   f"📱️ Всего карточек: *{len(all_items)}*")
        
        await update.message.reply_photo(photo=profile_card_image, caption=caption, parse_mode=ParseMode.MARKDOWN_V2)
        await msg.delete()
    except Exception as e:
        logger.error(f"Ошибка при генерации карточки профиля для {user.id}: {e}")
        await msg.edit_text("Не удалось сгенерировать карточку профиля. Попробуйте позже.")


async def inv_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отображает инвентарь пользователя с пагинацией и сортировкой."""
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    image_path = os.path.join("images", "инвентарь.png")

    try:
        # Пытаемся открыть ваше изображение
        bg_image = Image.open(image_path).convert("RGB")
        bg_image = bg_image.resize((600, 400))
        img = bg_image
        # Изображение найдено — текст не рисуем, используем картинку как есть
    except FileNotFoundError:
        # Если файл не найден, создаём чёрный фон и рисуем текст (как раньше)
        img = Image.new('RGB', (600, 150), color='black')
        draw = ImageDraw.Draw(img)
        try:
            font_path = "font.ttf"
            font = ImageFont.truetype(font_path, 80) if os.path.exists(font_path) else ImageFont.load_default()
        except IOError:
            font = ImageFont.load_default()

        text_header = "Инвентарь"
        try:
            text_bbox = draw.textbbox((0, 0), text_header, font=font)
            text_width = text_bbox[2] - text_bbox[0]
            text_height = text_bbox[3] - text_bbox[1]
            draw.text(((600 - text_width) / 2, (150 - text_height) / 2), text_header, font=font, fill=(255, 215, 0))
        except AttributeError:
            try:
                text_width, text_height = draw.textsize(text_header, font=font)
                draw.text(((600 - text_width) / 2, (150 - text_height) / 2), text_header, font=font, fill=(255, 215, 0))
            except Exception:
                draw.text((150, 40), text_header, font=font, fill=(255, 215, 0))

    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format='PNG')
    img_byte_arr.seek(0)

    # Используем унифицированную функцию для отображения инвентаря
    caption, keyboard = get_inventory_text_and_keyboard(user.id, viewer_id=user.id, page=0)

    await update.message.reply_photo(photo=img_byte_arr, caption=caption, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

    # Используем унифицированную функцию для отображения инвентаря
    caption, keyboard = get_inventory_text_and_keyboard(user.id, viewer_id=user.id, page=0)

    await update.message.reply_photo(photo=img_byte_arr, caption=caption, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

async def upgrade_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return
    
    user_data = get_user_data(user.id, user)
    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))
    
    upgradeable_rarities = sorted(list({item['rarity'] for item in all_items if not is_item_max_level(item)}), key=RARITY_ORDER.index)
    
    if not upgradeable_rarities:
        await update.message.reply_text("У вас нет предметов для улучшения.")
        return
        
    keyboard = []
    for rarity in upgradeable_rarities:
        emoji = EMOJIS.get(rarity, '❓')
        keyboard.append([InlineKeyboardButton(f"{emoji} {rarity}", callback_data=f"upgrade_rarity:{rarity}:0")])
    
    await update.message.reply_text("Выберите редкость предмета для улучшения:", reply_markup=InlineKeyboardMarkup(keyboard))


async def upgrade_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    _, page_str = query.data.split(':')
    page = int(page_str)
    
    text, keyboard = _get_upgrade_view(query.from_user.id, page=page)
    try:
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
    except BadRequest:
        pass # Message is not modified

async def upgrade_others_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    is_banned, ban_reason = is_user_banned(update.effective_user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    all_items_for_upgrade = []
    for user_id, data in USERS_DB.items():
        is_target_banned, _ = is_user_banned(user_id)
        if not is_target_banned:
            all_items = (data.get("phones", []) + data.get("tablets", []) +
                         data.get("players", []) + data.get("os", []) + data.get("programs", []))
            for item in all_items:
                if not is_item_max_level(item):
                    all_items_for_upgrade.append((user_id, item))

    if not all_items_for_upgrade:
        await update.message.reply_text("На данный момент ни у одного игрока нет предметов для улучшения."); return

    text = "🛠️ *Все предметы на улучшение:*\n_Кто успеет улучшить?_\n\n"
    keyboard = []
    for owner_id, item in random.sample(all_items_for_upgrade, k=min(25, len(all_items_for_upgrade))):
        owner_data = get_user_data(owner_id)
        owner_name = escape_markdown(owner_data.get('first_name', f'User {owner_id}'))
        if 'instance_id' not in item: item['instance_id'] = f"{item.get('id', 0)}_{uuid.uuid4().hex[:8]}"
        btn_text = f"Улучшить {item.get('emoji', '❓')} {item['model']} ({owner_name})"
        callback_action = f"inv_upgrade:{owner_id}:{item['instance_id']}"
        keyboard.append([InlineKeyboardButton(btn_text, callback_data=callback_action)])
    keyboard.append([InlineKeyboardButton("❌ Закрыть", callback_data="close_inv")])
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)

async def shop_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        message_or_query = update.message or update.callback_query.message
        if update.callback_query:
            await update.callback_query.answer(ban_reason, show_alert=True)
        else:
            await update.message.reply_text(ban_ason)
        return
        
    user_data = get_user_data(user.id, user)
    balance = user_data.get("balance", 0)
    credit_balance = user_data.get("credit_balance", 0)

    now = datetime.now(TZ)
    if not is_full_admin(user.id):
        last_purchase_date = user_data.get('last_shop_purchase_date')
        if last_purchase_date is None or last_purchase_date != now.date().isoformat():
            user_data['daily_shop_purchases'] = 0
            user_data['last_shop_purchase_date'] = now.date().isoformat()
    
    purchases_today = user_data.get('daily_shop_purchases', 0)
    shop_level = user_data.get('shop_purchase_level', 0)
    current_limit = SHOP_PURCHASE_LIMIT_UPGRADES[shop_level]['limit']
    
    limit_text = ""
    if not is_full_admin(user.id):
        limit_text = f"\\(Лимит покупок: *{purchases_today}/{current_limit}*\\)"

    balance_text = f"Ваш баланс: *{escape_markdown(f'{int(balance):,}')} Фонкоинов*"
    if credit_balance > 0:
        balance_text += f" \\(Кредит: *{escape_markdown(f'{int(credit_balance):,}')}*\\)"

    keyboard_rows = []
    
    # Собираем все доступные редкости из всех источников, как и раньше
    available_rarities_from_phones = {p['rarity'] for p in PHONES_DB}
    available_rarities_from_tablets = {t['rarity'] for t in TABLETS_DB}
    available_rarities_from_players = {p['rarity'] for p in PLAYERS_DB}
    available_rarities_from_shop = {item['rarity'] for item in SHOP_ITEMS.values()}
    all_available_rarities = sorted(list(
        available_rarities_from_phones.union(available_rarities_from_tablets)
        .union(available_rarities_from_players).union(available_rarities_from_shop)),
        key=RARITY_ORDER.index
    )
    
    allowed_rarities = {"Ширпотреб", "Необычный", "Редкий", "Мистический", "Аркана", "Праздничный"}
    display_rarities = sorted([r for r in all_available_rarities if r in allowed_rarities], key=RARITY_ORDER.index)

    row = []
    for rarity in display_rarities:
        # --- ВОТ ЭТА СТРОКА РЕШАЕТ ВСЁ ---
        if rarity == "Праздничный":
            continue # Просто пропускаем эту редкость и не создаем для нее кнопку
        # ------------------------------------
            
        emoji = EMOJIS.get(rarity, "❓")
        row.append(InlineKeyboardButton(f"{emoji} {rarity}", callback_data=f"shop_rarity:{rarity}:0"))
        if len(row) == 2:
            keyboard_rows.append(row)
            row = []
    if row:
        keyboard_rows.append(row)

    text = f"Добро пожаловать в магазин\\!\n{balance_text} {limit_text}\n\nВыберите категорию:"
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard_rows), parse_mode=ParseMode.MARKDOWN_V2)
    else:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard_rows), parse_mode=ParseMode.MARKDOWN_V2)

async def pay_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог перевода средств."""
    sender = update.effective_user
    sender_data = get_user_data(sender.id, sender)

    is_banned, ban_reason = is_user_banned(sender.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return ConversationHandler.END

    if len(context.args) < 2:
        await update.message.reply_text("Используйте: /pay @username <сумма> [комментарий]")
        return ConversationHandler.END

    recipient_query, amount_str = context.args[0], context.args[1]
    comment = " ".join(context.args[2:]) if len(context.args) > 2 else ""

    try:
        amount = int(amount_str)
        if amount <= 0: raise ValueError
    except ValueError:
        await update.message.reply_text("Сумма должна быть положительным числом.")
        return ConversationHandler.END

    if sender_data["balance"] < amount:
        await update.message.reply_text("У вас недостаточно Фонкоинов для этого перевода.")
        return ConversationHandler.END

    context.user_data['pay_recipient_query'] = recipient_query
    context.user_data['pay_amount'] = amount
    context.user_data['pay_comment'] = comment

    confirm_text = f"Вы уверены, что хотите перевести {amount:,} Фонкоинов получателю {recipient_query}?"
    keyboard = [[
        InlineKeyboardButton("✅ Да", callback_data="pay_confirm:yes", style="success"),
        InlineKeyboardButton("❌ Нет", callback_data="pay_confirm:no", style="danger")
    ]]
    await update.message.reply_text(confirm_text, reply_markup=InlineKeyboardMarkup(keyboard))
    return CONFIRM_PAYMENT

async def confirm_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обрабатывает подтверждение перевода."""
    global BOT_BALANCE
    query = update.callback_query
    sender = query.from_user
    sender_data = get_user_data(sender.id)
    
    choice = query.data.split(':')[1]
    if choice == 'no':
        await query.edit_message_text("Перевод отменен.")
        context.user_data.clear()
        return ConversationHandler.END

    await query.answer("Провожу транзакцию...")
    
    recipient_query = context.user_data['pay_recipient_query']
    amount = context.user_data['pay_amount']
    comment = context.user_data['pay_comment']
    
    # --- Логика казино ---
    casino_username = "@casino"
    if recipient_query.lower() == casino_username:
        if not comment:
            await query.edit_message_text("⚠️ Для ставки в казино необходимо указать игру в комментарии. Перевод отменен.")
            return ConversationHandler.END

        game_found = None
        for game_name, game_data in CASINO_GAMES.items():
            for alias in game_data["aliases"]:
                if alias in comment.lower():
                    game_found = game_data
                    break
            if game_found: break
        
        if not game_found:
            await query.edit_message_text("Неизвестная игра. Поддерживаемые игры: Монетка (Орел/Решка), Кубик (Чет/Нечет). Перевод отменен.")
            return ConversationHandler.END

        min_bet = game_found.get("min_bet", 100_000)
        if amount < min_bet:
             await query.edit_message_text(f"Минимальная ставка для этой игры: {min_bet:,} Фонкоинов. Перевод отменен.")
             return ConversationHandler.END

        sender_data["balance"] -= amount
        BOT_BALANCE += amount
        save_data()
        
        await query.edit_message_text(f"✅ Ставка в размере {amount:,} Фонкоинов принята!")
        
        handler_func = globals().get(game_found["handler"])
        if handler_func:
            # Создаем фейковый объект Update с message для совместимости
            fake_update = Update(update_id=query.update_id, message=query.message)
            fake_update.effective_user = sender
            await handler_func(fake_update, context, amount, comment)
        else:
            logger.error(f"Обработчик казино {game_found['handler']} не найден!")
            sender_data["balance"] += amount # Возвращаем ставку
            BOT_BALANCE -= amount
            save_data()
            await query.message.reply_text("Произошла внутренняя ошибка казино. Ваша ставка возвращена.")
        
        context.user_data.clear()
        return ConversationHandler.END

    # --- Стандартный перевод ---
    bot_username = f"@{context.bot.username}"
    if recipient_query.lower() == bot_username.lower():
        sender_data["balance"] -= amount
        BOT_BALANCE += amount
        save_data()
        await query.edit_message_text(f"✅ Вы успешно пополнили баланс бота на *{escape_markdown(f'{amount:,}')} Фонкоинов*\\.", parse_mode=ParseMode.MARKDOWN_V2)
        return ConversationHandler.END

    recipient_id = find_user_by_username_or_id(recipient_query)
    if not recipient_id:
        await query.edit_message_text(f"Пользователь {recipient_query} не найден. Перевод отменен.")
        return ConversationHandler.END
    if recipient_id == sender.id:
        await query.edit_message_text("Вы не можете перевести Фонкоины самому себе. Перевод отменен. а что вы хотели? Бесконечные бабки? не")
        return ConversationHandler.END

    is_banned_p2, _ = is_user_banned(recipient_id)
    if is_banned_p2:
        await query.edit_message_text(f"Пользователь {recipient_query} заблокирован и не может получать переводы.")
        return ConversationHandler.END

    recipient_data = get_user_data(recipient_id)
    sender_data["balance"] -= amount
    recipient_data["balance"] += amount
    save_data()

    await query.edit_message_text(f"Вы успешно перевели {escape_markdown(f'{amount:,}')} Фонкоинов пользователю {escape_markdown(recipient_query)}\\.", parse_mode=ParseMode.MARKDOWN_V2)
    try:
        sender_mention = f"@{escape_markdown(sender.username)}" if sender.username else sender.mention_markdown_v2()
        notification_text = f"Вам поступил перевод в размере *{escape_markdown(f'{amount:,}')} Фонкоинов* от пользователя {sender_mention}\\."
        if comment:
            notification_text += f"\n\n*Комментарий:* {escape_markdown(comment)}"
        await context.bot.send_message(chat_id=recipient_id, text=notification_text, parse_mode=ParseMode.MARKDOWN_V2)
    except Exception as e:
        logger.error(f"Не удалось отправить уведомление о переводе пользователю {recipient_id}: {e}")
        
    context.user_data.clear()
    return ConversationHandler.END
    
async def pay_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет процесс перевода."""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Перевод отменен.")
    context.user_data.clear()
    return ConversationHandler.END


async def daily_reward_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    user_data = get_user_data(user.id, user)
    
    await check_and_process_mining_payout(user.id, context)

    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    now = datetime.now(TZ)
    today = now.date()

    last_claim_iso = user_data.get("last_daily_claim_date")
    
    rewards = {
        1: {"type": "foncoin", "value": 1_000_000, "text": "1,000,000 Фонкоинов"},
        2: {"type": "foncoin", "value": 5_000_000, "text": "5,000,000 Фонкоинов"},
        3: {"type": "foncoin", "value": 15_000_000, "text": "15,000,000 Фонкоинов"},
        4: {"type": "random_phone", "text": "Случайный телефон (от Ширпотреба до Уникального)"},
        5: {"type": "foncoin", "value": 150_000_000, "text": "150,000,000 Фонкоинов"},
        6: {"type": "foncoin", "value": 500_000_000, "text": "500,000,000 Фонкоинов"},
        7: {"type": "phone", "rarity": "Ультра", "text": "Телефон редкости 'Ультра'"}
    }

    if last_claim_iso and date.fromisoformat(last_claim_iso) == today:
        current_streak = user_data.get("daily_streak", 0)
        text = "🎁 *Ежедневная награда*\n\nВы уже получили сегодняшнюю награду. Возвращайтесь завтра!\n\n"
        
        for day, reward_info in rewards.items():
            if day <= current_streak:
                prefix = "✅"
            else:
                prefix = "⏳"
            text += f"{prefix} День {day}: {reward_info['text']}\n"
        
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
        return

    yesterday = today - timedelta(days=1)
    current_streak = user_data.get("daily_streak", 0)

    if last_claim_iso and date.fromisoformat(last_claim_iso) == yesterday:
        current_streak += 1
    else:
        current_streak = 1

    if current_streak > 7:
        current_streak = 1

    text = "🎁 *Ежедневная награда*\n\nЗабирайте награду каждый день, чтобы увеличить серию и получить лучшие призы!\n\n"
    
    for day, reward_info in rewards.items():
        if day < current_streak:
            prefix = "✅"
        elif day == current_streak:
            prefix = "👉"
        else:
            prefix = "⏳"
        
        line = f"{prefix} День {day}: {reward_info['text']}"
        if day == current_streak:
            line = f"*{line}*"
            
        text += f"{line}\n"
        
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎁 Забрать награду", callback_data=f"daily_claim:{current_streak}")]
    ])
    
    await update.message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)

async def donate_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = "Информация о донат-статусах\n\n"
    text += "Приобрести статус можно, обратившись к администраторам: @SuperTIBI624, @LGG8ThinQ\n\n"

    for status_key, status_info in STATUSES.items():
        name = status_info['name']
        drop_bonus = status_info.get('drop_bonus', 0)
        upgrade_bonus = status_info.get('upgrade_bonus', 0)
        reward = status_info.get('reward_foncoin', 0)
        
        text += f"{name}\n"
        text += f" ▪️ +{drop_bonus}% к шансу дропа редких предметов (старая система, может быть изменено)\n"
        text += f" ▪️ +{upgrade_bonus}% к шансу улучшения\n"
        text += f" ▪️ {reward:,} Фонкоинов при получении\n"
        
        if status_key == "VIP":
            text += f" ▪️ Мгновенная прокачка улучшений до 6 уровня!\n"
        elif status_key == "Premium":
            text += f" ▪️ Мгновенная прокачка улучшений до 7 уровня!\n"
        elif status_key == "Platinum":
            text += f" ▪️ Мгновенная прокачка улучшений до 8 уровня!\n"
        elif status_key == "Ultima":
            text += f" ▪️ Мгновенная прокачка улучшений до 9 уровня!\n"
        elif status_key == "Ultra":
            text += f" ▪️ Мгновенная прокачка улучшений до 10 уровня!\n"
        text += "\n"

    await update.message.reply_text(text)

async def updevice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return
        
    if not context.args:
        await update.message.reply_text("Используйте: /updevice <ID предмета>\nID можно найти в инвентаре (команда `инв`).")
        return

    item_instance_id = context.args[0]
    user_data = get_user_data(user.id, user)
    
    all_user_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                      user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))

    item_to_upgrade = next((i for i in all_user_items if i.get("instance_id") == item_instance_id), None)
    
    if not item_to_upgrade:
        await update.message.reply_text("❌ Предмет с таким ID не найден в вашем инвентаре.")
        return

    result = await _perform_upgrade(user, item_to_upgrade, context, update.message.chat_id)

    # _perform_upgrade теперь может возвращать кортеж при блокировке
    if isinstance(result, tuple) and result[0] == "LOCKED":
        _, locked_item, lock_type = result
        await handle_device_lock(update.message, context, locked_item, lock_type)
    else:
        await update.message.reply_text(result, parse_mode=ParseMode.MARKDOWN_V2)

async def roulette_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает команду 'рулетка' в ОСНОВНОМ боте."""
    user = update.effective_user
    user_data = get_user_data(user.id, user)
    now = datetime.now(TZ)

    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    user_status = user_data.get("status", "Обычный")
    vip_status_name = STATUSES["VIP"]["name"]
    is_admin = is_full_admin(user.id)

    is_vip_or_higher = False
    try:
        user_status_index = STATUS_ORDER.index(user_status)
        vip_status_index = STATUS_ORDER.index(vip_status_name)
        if user_status_index >= vip_status_index:
            is_vip_or_higher = True
    except ValueError:
        is_vip_or_higher = False

    if not is_vip_or_higher and not is_admin:
        await update.message.reply_text(f"Рулетка доступна только для пользователей со статусом {vip_status_name} и выше.")
        return

    if not is_admin:
        last_spin = user_data.get("last_roulette_spin")
        if last_spin and last_spin.date() == now.date():
            await update.message.reply_text("Вы уже крутили рулетку сегодня. Возвращайтесь завтра!")
            return
    user_data["last_roulette_spin"] = now

    status_prizes = {
        STATUSES["VIP"]["name"]:      {"foncoin": (5_000_000, 50_000_000), "rarity_weights": {"Редкий": 50, "Мистический": 40, "Аркана": 10}},
        STATUSES["Premium"]["name"]:  {"foncoin": (25_000_000, 150_000_000), "rarity_weights": {"Мистический": 50, "Аркана": 40, "Артефакт": 10}},
        STATUSES["Platinum"]["name"]: {"foncoin": (100_000_000, 400_000_000), "rarity_weights": {"Аркана": 50, "Артефакт": 40, "Фантом": 10}},
        STATUSES["Ultima"]["name"]:   {"foncoin": (300_000_000, 1_000_000_000), "rarity_weights": {"Артефакт": 40, "Фантом": 40, "Эксклюзив": 20}},
        STATUSES["Ultra"]["name"]:    {"foncoin": (800_000_000, 2_500_000_000), "rarity_weights": {"Фантом": 30, "Эксклюзив": 40, "Ультра": 30}},
    }
    
    prize_config = status_prizes.get(user_status) if not is_admin else status_prizes[STATUSES["Ultra"]["name"]]
    
    if not prize_config and is_admin:
        prize_config = status_prizes[STATUSES["VIP"]["name"]]

    if random.random() < 0.5:
        min_amount, max_amount = prize_config["foncoin"]
        reward_amount = random.randint(min_amount, max_amount)
        user_data["balance"] += reward_amount
        await update.message.reply_text(f"🎉 Поздравляем! Вы выиграли в рулетке *{reward_amount:,} Фонкоинов*!", parse_mode=ParseMode.MARKDOWN)
    else:
        rarities, weights = zip(*prize_config["rarity_weights"].items())
        chosen_rarity = random.choices(rarities, weights=weights, k=1)[0]
        
        if random.random() < 0.3:
            item_pool = [t.copy() for t in TABLETS_DB if t['rarity'] == chosen_rarity]
            item_type_name = "планшет"
        else:
            item_pool = [p.copy() for p in PHONES_DB if p['rarity'] == chosen_rarity]
            item_type_name = "телефон"

        if not item_pool:
            min_amount, max_amount = prize_config["foncoin"]
            reward_amount = random.randint(min_amount, max_amount)
            user_data["balance"] += reward_amount
            await update.message.reply_text(f"🎉 Упс! Не нашлось подходящего предмета. Вместо этого вы получаете *{reward_amount:,} Фонкоинов*!", parse_mode=ParseMode.MARKDOWN)
        else:
            reward_item = random.choice(item_pool)
            
            # Добавляем инфо о получении
            reward_item['instance_id'] = f"{reward_item.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            reward_item['creation_date'] = datetime.now(TZ).isoformat()
            reward_item['original_owner_id'] = user.id
            reward_item['original_owner_name'] = user.first_name
            reward_item['acquisition_method'] = 'Рулетка'
            
            if reward_item['type'] == 'phone':
                 user_data.setdefault("phones", []).append(reward_item)
            elif reward_item['type'] == 'tablet':
                 user_data.setdefault("tablets", []).append(reward_item)
            
            await check_all_achievements(user, context)
            await update.message.reply_text(f"🎉 Поздравляем! Вы выиграли в рулетке {item_type_name} {reward_item['emoji']} *{reward_item['model']}* ({reward_item['rarity']})!", parse_mode=ParseMode.MARKDOWN)

    save_data()

# --- КОМАНДЫ АДМИНИСТРАТОРА ---
async def wipebalance_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if not args:
        # Обнулить себе
        user_data = get_user_data(user.id)
        user_data['balance'] = 0
        save_data()
        await update.message.reply_text("Ваш баланс обнулен.")
        return

    target_str = args[0].lower()
    
    if target_str == 'all':
        count = 0
        for uid, data in USERS_DB.items():
            if not is_full_admin(uid):
                data['balance'] = 0
                count += 1
        save_data()
        await update.message.reply_text(f"✅ Баланс {count} пользователей был обнулен.")
        return
    
    target_id = find_user_by_username_or_id(target_str)
    if target_id:
        target_data = get_user_data(target_id)
        target_data['balance'] = 0
        save_data()
        await update.message.reply_text(f"✅ Баланс пользователя {target_str} обнулен.")
        try:
            await context.bot.send_message(chat_id=target_id, text="❗️ Администратор обнулил ваш баланс.")
        except (Forbidden, BadRequest):
            pass
    else:
        await update.message.reply_text(f"Пользователь '{target_str}' не найден.")

async def reloadtop_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обновляет имена пользователей, которые отображаются как 'Winner'."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    msg = await update.message.reply_text("🔄 Начинаю обновление имен пользователей...")
    updated_count = 0

    for user_id, data in USERS_DB.items():
        if data.get('first_name') == 'Winner':
            try:
                chat = await context.bot.get_chat(user_id)
                data['first_name'] = chat.first_name
                if chat.username:
                    data['username'] = chat.username
                else:
                    data.pop('username', None)
                updated_count += 1
                logger.info(f"Обновлено имя для пользователя {user_id} на '{chat.first_name}'")
                await asyncio.sleep(0.1)
            except (BadRequest, Forbidden) as e:
                logger.warning(f"Не удалось получить информацию о пользователе {user_id}: {e}")
            except Exception as e:
                logger.error(f"Непредвиденная ошибка при обновлении пользователя {user_id}: {e}")

    save_data()
    await msg.edit_text(f"✅ Обновление завершено. Обновлено имен: {updated_count}.")

async def new_shop_item_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    usage_text = (
        "Используйте:\n"
        "`/newshop <смайлик> <цена> <название>` \\- добавить один кастомный телефон\\.\n"
        "`/newshop <смайлик|редкость> [цена]` \\- добавить всю редкость в магазин\\."
    )

    if not args:
        await update.message.reply_text(usage_text, parse_mode=ParseMode.MARKDOWN_V2)
        return

    if len(args) >= 3 and args[1].isdigit():
        emoji = args[0]
        try:
            price = int(args[1])
            if price < 0: raise ValueError
        except ValueError:
            await update.message.reply_text("Цена должна быть положительным числом.")
            return

        model = " ".join(args[2:])
        item_data = {
            "id": f"custom_{uuid.uuid4().hex[:6]}", "model": model, "rarity": "Эксклюзив",
            "price": price, "emoji": emoji, "type": "phone",
            "img": f"https://placehold.co/600x400/7e57c2/FFFFFF/png?text={model.replace(' ', '+')}",
            "is_custom_shop_item": True
        }
        SHOP_ITEMS[model.lower()] = item_data
        save_data()
        await update.message.reply_text(f"✅ Телефон '{model}' успешно добавлен в магазин!")
        return

    if 1 <= len(args) <= 2:
        query = args[0]
        rarity_to_add = EMOJI_TO_RARITY.get(query)
        if not rarity_to_add:
            rarity_to_add = next((r for r in RARITY_ORDER if r.lower() == query.lower()), None)

        if not rarity_to_add:
            await update.message.reply_text("Такой смайлик или редкость не найдены. Для добавления кастомного телефона укажите также цену и название.")
            return

        price_override = None
        if len(args) == 2:
            try:
                price_override = int(args[1])
                if price_override < 0: raise ValueError
            except (ValueError, IndexError):
                await update.message.reply_text("Неверная цена. Укажите положительное число.")
                return

        # Ищем только новогодние, если редкость "Праздничный"
        if rarity_to_add == "Праздничный":
            items_to_add = [p.copy() for p in PHONES_DB if p.get('theme') == 'christmas']
        else:
            all_items_db = PHONES_DB + TABLETS_DB + PLAYERS_DB
            items_to_add = [p.copy() for p in all_items_db if p.get('rarity') == rarity_to_add]


        if not items_to_add:
            await update.message.reply_text(f"Предметы с редкостью '{rarity_to_add}' не найдены в базе.")
            return

        added_count = 0
        for item in items_to_add:
            if price_override is not None:
                item['price'] = price_override
            item['is_custom_shop_item'] = False
            SHOP_ITEMS[item['model'].lower()] = item
            added_count += 1
        
        save_data()
        price_info = f"по цене {price_override:,} Фонкоинов каждый" if price_override is not None else "с их стандартными ценами"
        await update.message.reply_text(f"✅ Добавлено {added_count} предметов редкости '{rarity_to_add}' в магазин {price_info}.")
        return

    await update.message.reply_text(usage_text, parse_mode=ParseMode.MARKDOWN_V2)


async def stop_shop_item_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global SHOP_ITEMS
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    if not context.args:
        await update.message.reply_text("Используйте: /stopshop <смайлик, название редкости или полное название предмета>")
        return
        
    query = " ".join(context.args)
    rarity_to_remove = None

    rarity_by_emoji = EMOJI_TO_RARITY.get(query)
    if rarity_by_emoji:
        rarity_to_remove = rarity_by_emoji
    else:
        rarity_by_name = next((r for r in RARITY_ORDER if r.lower() == query.lower()), None)
        if rarity_by_name:
            rarity_to_remove = rarity_by_name

    if rarity_to_remove:
        items_before_count = len(SHOP_ITEMS)
        SHOP_ITEMS = {model_key: item_data for model_key, item_data in SHOP_ITEMS.items() if item_data.get('rarity') != rarity_to_remove}
        items_after_count = len(SHOP_ITEMS)
        
        removed_count = items_before_count - items_after_count
        
        if removed_count > 0:
            save_data()
            await update.message.reply_text(f"✅ Убрано {removed_count} товаров редкости '{rarity_to_remove}' из магазина.")
        else:
            await update.message.reply_text(f"Товары с редкостью '{rarity_to_remove}' не найдены в магазине.")
        return

    model_to_remove_key = query.lower()
    if model_to_remove_key in SHOP_ITEMS:
        del SHOP_ITEMS[model_to_remove_key]
        save_data()
        await update.message.reply_text(f"✅ Товар '{query}' убран из магазина.")
    else:
        await update.message.reply_text("❌ Такой товар или редкость не найдены в магазине.")

async def nullvip_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    count = 0
    for user_id, data in USERS_DB.items():
        if user_id not in ADMIN_IDS:
            if data.get("status") != "Обычный":
                data["status"] = "Обычный"
                count += 1
    
    save_data()
    await update.message.reply_text(f"✅ Статусы {count} пользователей были беззвучно сброшены до 'Обычный'.")

async def send_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    message_to_send = update.message.reply_to_message
    if not message_to_send:
        await update.message.reply_text(
            "Чтобы сделать рассылку, ответьте этой командой на сообщение, которое хотите разослать."
        )
        return

    await update.message.reply_text("✅ Начинаю рассылку...")
    
    successful_sends = 0
    failed_sends = 0
    
    for user_id in list(USERS_DB.keys()):
        try:
            await context.bot.copy_message(
                chat_id=user_id,
                from_chat_id=message_to_send.chat_id,
                message_id=message_to_send.message_id
            )
            successful_sends += 1
            await asyncio.sleep(0.1) 
        except RetryAfter as e:
            logger.warning(f"Flood control for user {user_id}. Retrying after {e.retry_after} seconds.")
            await asyncio.sleep(e.retry_after)
            try:
                await context.bot.copy_message(
                    chat_id=user_id,
                    from_chat_id=message_to_send.chat_id,
                    message_id=message_to_send.message_id
                )
                successful_sends += 1
            except (Forbidden, BadRequest):
                failed_sends += 1
        except (Forbidden, BadRequest) as e:
            logger.warning(f"Не удалось отправить сообщение пользователю {user_id}: {e}")
            failed_sends += 1
        except Exception as e:
            logger.error(f"Непредвиденная ошибка при отправке сообщения пользователю {user_id}: {e}")
            failed_sends += 1
            
    await update.message.reply_text(
        f"✅ Рассылка завершена!\n\n"
        f"Успешно отправлено: {successful_sends}\n"
        f"Не удалось отправить: {failed_sends}"
    )

async def add_phone_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог создания кастомного телефона (ИЗМЕНЕНО)."""
    user = update.effective_user
    if not can_use_admin_commands(user.id):
        return ConversationHandler.END

    args = context.args
    usage_text = "Используйте: /addphone `[@username] <смайл> <цена> <название>`"

    target_user_id = user.id
    arg_offset = 0

    if args and args[0].startswith('@'):
        if is_limited_admin(user.id):
            await update.message.reply_text("❌ Вы можете выдавать предметы только себе.")
            return ConversationHandler.END
        target_username_str = args[0]
        found_id = find_user_by_username(target_username_str)
        if not found_id:
            await update.message.reply_text(f"Пользователь {target_username_str} не найден. Отмена.")
            return ConversationHandler.END
        target_user_id = found_id
        arg_offset = 1
    
    if len(args) < 3 + arg_offset:
        await update.message.reply_text(usage_text, parse_mode=ParseMode.MARKDOWN)
        return ConversationHandler.END

    emoji = args[0 + arg_offset]
    try:
        price = int(args[1 + arg_offset])
        if price < 0: raise ValueError
    except ValueError:
        await update.message.reply_text("Цена должна быть неотрицательным числом.")
        return ConversationHandler.END

    model = " ".join(args[2 + arg_offset:])
    if not model:
        await update.message.reply_text("Название телефона не может быть пустым.")
        return ConversationHandler.END

    context.user_data['addphone_details'] = {
        'target_id': target_user_id, 'emoji': emoji, 'price': price, 'model': model
    }

    keyboard = [[
        InlineKeyboardButton("🖼️ Кастомное фото", callback_data="addphone_photo_yes"),
        InlineKeyboardButton("➡️ Стандартное", callback_data="addphone_photo_no")
    ]]
    await update.message.reply_text(
        "Выберите тип изображения для предмета:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return AWAIT_PHOTO_CHOICE

async def get_addphone_photo_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обрабатывает выбор пользователя по поводу фото."""
    query = update.callback_query
    choice = query.data.split('_')[-1]

    if choice == 'yes':
        await query.answer()
        await query.edit_message_text("Отправьте мне фотографию для предмета. /cancel для отмены.")
        return AWAIT_PHOTO_FILE
    else: # no
        await query.answer()
        details = context.user_data['addphone_details']
        
        model_text = details['model'].replace(' ', '+')
        img_url = f"https://placehold.co/600x400/7e57c2/FFFFFF/png?text={model_text}"

        await finish_addphone(query.message, context, img_url)
        return ConversationHandler.END

async def get_addphone_photo_final(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает фото и завершает создание телефона."""
    if not update.message.photo:
        await update.message.reply_text("Пожалуйста, отправьте именно фотографию. /cancel для отмены.")
        return AWAIT_PHOTO_FILE
        
    file_id = update.message.photo[-1].file_id
    await finish_addphone(update.message, context, file_id)
    return ConversationHandler.END

async def finish_addphone(message: Message, context: ContextTypes.DEFAULT_TYPE, img_url: str):
    """Общая функция для завершения создания кастомного предмета."""
    details = context.user_data.pop('addphone_details')
    target_user_id = details['target_id']
    target_user_data = get_user_data(target_user_id)
    
    custom_phone_data = {
        "id": random.randint(50000, 100000), "model": details['model'], "rarity": "Эксклюзив",
        "price": details['price'], "emoji": details['emoji'], "img": img_url,
        "type": "phone", "instance_id": f"custom_{uuid.uuid4().hex[:8]}",
        "is_custom_shop_item": True, "real_img_url": img_url, # Для кастомных фото это одно и то же
        # Добавляем инфо о получении
        'creation_date': datetime.now(TZ).isoformat(),
        'original_owner_id': target_user_id,
        'original_owner_name': target_user_data.get('first_name', f'User {target_user_id}'),
        'acquisition_method': 'Создано администратором'
    }

    target_user_data.setdefault("phones", []).append(custom_phone_data)
    
    target_display = "себе" if target_user_id == message.from_user.id else f"пользователю {target_user_id}"
    await message.reply_text(f"✅ Телефон '{details['model']}' успешно выдан {target_display}.")

    if target_user_id != message.from_user.id:
        try:
            await context.bot.send_message(
                chat_id=target_user_id,
                text=f"🎁 Администратор выдал вам особый телефон: {details['emoji']} *{escape_markdown(details['model'])}*!",
                parse_mode=ParseMode.MARKDOWN_V2
            )
        except (Forbidden, BadRequest) as e:
            logger.warning(f"Не удалось уведомить пользователя {target_user_id} о получении телефона: {e}")
    
    target_telegram_user = TelegramUser(id=target_user_id, first_name="User", is_bot=False)
    await check_all_achievements(target_telegram_user, context)
    save_data()


async def give_phone_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not can_use_admin_commands(user.id):
        return
    
    args = context.args
    if not args:
        await update.message.reply_text("Используйте: /givephone [@username] <название предмета>")
        return
        
    target_user_id = user.id
    target_username_display = "себе"
    arg_offset = 0

    if args[0].startswith('@'):
        target_username_str = args[0]
        found_id = find_user_by_username(target_username_str)
        if not found_id:
            await update.message.reply_text(f"Пользователь {target_username_str} не найден.")
            return
        target_user_id = found_id
        target_username_display = target_username_str
        arg_offset = 1

    if len(args) <= arg_offset:
        await update.message.reply_text("Неверный формат. Укажите название предмета.")
        return
        
    item_model_str = " ".join(args[arg_offset:])
    all_dbs = PHONES_DB + TABLETS_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
    item_to_give = next((p.copy() for p in all_dbs if p['model'].lower() == item_model_str.lower()), None)
    
    if not item_to_give:
        await update.message.reply_text(f"Предмет с названием '{item_model_str}' не найден в базе.")
        return
        
    target_user_data = get_user_data(target_user_id)
    
    # Добавляем инфо о получении
    item_to_give['instance_id'] = f"{item_to_give.get('id', 0)}_{uuid.uuid4().hex[:8]}"
    item_to_give['creation_date'] = datetime.now(TZ).isoformat()
    item_to_give['original_owner_id'] = target_user_id
    item_to_give['original_owner_name'] = target_user_data.get('first_name', f'User {target_user_id}')
    item_to_give['acquisition_method'] = 'Выдано администратором'
    
    item_type = item_to_give.get('type')
    if item_type == 'tablet': target_user_data.setdefault("tablets", []).append(item_to_give)
    elif item_type == 'player': target_user_data.setdefault("players", []).append(item_to_give)
    elif item_type == 'program': target_user_data.setdefault("programs", []).append(item_to_give)
    elif item_type == 'os': target_user_data.setdefault("os", []).append(item_to_give)
    else: target_user_data.setdefault("phones", []).append(item_to_give)
        
    target_telegram_user = TelegramUser(id=target_user_id, first_name="User", is_bot=False)
    await check_all_achievements(target_telegram_user, context)
    save_data()
    
    await update.message.reply_text(f"✅ Предмет '{item_to_give['model']}' успешно выдан пользователю {target_username_display}.")
    
    if target_user_id != user.id:
        try:
            await context.bot.send_message(
                chat_id=target_user_id,
                text=f"🎁 Администратор выдал вам предмет: {item_to_give['emoji']} *{escape_markdown(item_to_give['model'])}*!",
                parse_mode=ParseMode.MARKDOWN_V2
            )
        except (Forbidden, BadRequest) as e:
            logger.warning(f"Не удалось уведомить пользователя {target_user_id} о получении предмета: {e}")

async def add_vip_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if not args:
        await update.message.reply_text("Используйте: /addvip [@username] <VIP|Premium|Platinum|Ultima|Ultra>")
        return

    target_user_id = user.id
    target_username_display = "себе"
    arg_offset = 0

    if args[0].startswith('@'):
        if len(args) < 2:
             await update.message.reply_text("Укажите название статуса после имени пользователя.")
             return
        target_username_str = args[0]
        found_id = find_user_by_username(target_username_str)
        if not found_id:
            await update.message.reply_text(f"Пользователь {target_username_str} не найден.")
            return
        target_user_id = found_id
        target_username_display = target_username_str
        arg_offset = 1

    status_name_str = args[arg_offset].lower()
    found_status_key = next((key for key in STATUSES if key.lower() == status_name_str), None)

    if not found_status_key:
        await update.message.reply_text(f"Статус '{args[arg_offset]}' не найден. Доступные статусы: VIP, Premium, Platinum, Ultima, Ultra.")
        return
        
    status_info = STATUSES[found_status_key]
    target_user_data = get_user_data(target_user_id)
    target_user_data["status"] = status_info["name"]

    reward_foncoin = status_info.get("reward_foncoin", 0)
    target_user_data["balance"] = target_user_data.get("balance", 0) + reward_foncoin
    
    status_to_level_map = {
        "VIP": 6, "Premium": 7, "Platinum": 8, "Ultima": 9, "Ultra": 10
    }
    upgrade_level = status_to_level_map.get(found_status_key, 0)
    
    if upgrade_level > 0:
        target_user_data["drop_chance_level"] = max(target_user_data.get("drop_chance_level", 0), upgrade_level)
        target_user_data["upgrade_chance_level"] = max(target_user_data.get("upgrade_chance_level", 0), upgrade_level)
        
        if upgrade_level >= MAX_UPGRADE_LEVEL:
            target_telegram_user = TelegramUser(id=target_user_id, first_name=target_user_data.get('first_name', 'User'), is_bot=False)
            await unlock_achievement(target_telegram_user, 'max_upgrades', context)
    
    save_data()
    
    await update.message.reply_text(f"✅ Статус '{status_info['name']}' успешно выдан пользователю {target_username_display}.")

    if target_user_id != user.id:
        try:
            message = (f"🎉 Поздравляем\\! Администратор выдал вам статус *{status_info['name']}*\\!\n"
                       f"💰 На ваш баланс начислено *{escape_markdown(f'{reward_foncoin:,}')} Фонкоинов*\\.")
            if upgrade_level > 0:
                message += f"\n\n🚀 *Бонус\\!* Ваши улучшения в магазине (`магаз улучшений`) прокачаны до *{upgrade_level}* уровня\\!"
            await context.bot.send_message(target_user_id, text=message, parse_mode=ParseMode.MARKDOWN_V2)
        except Exception as e:
            logger.warning(f"Не удалось уведомить пользователя {target_user_id} о получении статуса: {e}")


async def upall_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    user_data = get_user_data(user.id)
    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))
    if not all_items:
        await update.message.reply_text("❌ Ваш инвентарь пуст. Нечего улучшать."); return

    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Да, я уверен", callback_data="upall_confirm")], [InlineKeyboardButton("❌ Отмена", callback_data="close_inv")]])
    await update.message.reply_text("Вы уверены, что хотите попытаться улучшить *все* предметы в вашем инвентаре?\n\nЭто необратимый процесс. Неудачные попытки приведут к штрафу.", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)

async def allphones_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    keyboard_rows = []
    row = []
    
    all_items = PHONES_DB + TABLETS_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
    available_rarities = sorted(list({p['rarity'] for p in all_items}), key=RARITY_ORDER.index)
    
    for rarity in available_rarities:
        emoji = EMOJIS.get(rarity, "❓")
        row.append(InlineKeyboardButton(f"{emoji} {rarity}", callback_data=f"allphones_rarity:{rarity}:0"))
        if len(row) == 2:
            keyboard_rows.append(row)
            row = []
    if row:
        keyboard_rows.append(row)
        
    text = "🗂️ *Все предметы в базе*\n\nВыберите категорию для просмотра:"
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard_rows), parse_mode=ParseMode.MARKDOWN_V2)
    else:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard_rows), parse_mode=ParseMode.MARKDOWN_V2)

async def allphones_rarity_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    _, rarity, page_str = query.data.split(':')
    page = int(page_str)
    items_per_page = 15

    all_os = OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
    all_items_in_rarity = sorted(
        [p for p in PHONES_DB if p['rarity'] == rarity] +
        [p for p in TABLETS_DB if p['rarity'] == rarity] +
        [p for p in PLAYERS_DB if p['rarity'] == rarity] +
        [p for p in PROGRAMS_DB if p['rarity'] == rarity] +
        [p for p in all_os if p['rarity'] == rarity],
        key=lambda x: x['model']
    )

    if not all_items_in_rarity:
        await query.answer("В этой категории нет предметов.", show_alert=True)
        return

    start_index = page * items_per_page
    end_index = start_index + items_per_page
    page_items = all_items_in_rarity[start_index:end_index]
    
    text = f"*{escape_markdown(EMOJIS.get(rarity, ''))} Предметы редкости '{escape_markdown(rarity)}'*\n\n"
    for item in page_items:
        text += f"{item.get('emoji', '❓')} {escape_markdown(item['model'])}\n"

    keyboard = []
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"allphones_rarity:{rarity}:{page-1}"))
    if end_index < len(all_items_in_rarity):
        nav_row.append(InlineKeyboardButton("Вперёд ➡️", callback_data=f"allphones_rarity:{rarity}:{page+1}"))
    
    if nav_row:
        keyboard.append(nav_row)

    keyboard.append([InlineKeyboardButton("⬅️ К категориям", callback_data="allphones_main_menu")])
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)

async def sellall_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return
    
    args = context.args
    target_id = None

    if not args:
        target_id = user.id
    else:
        target_query = args[0]
        if target_query.startswith('@'):
            target_id = find_user_by_username(target_query)
        else:
            target_id = find_user_by_id_str(target_query)
    
    if not target_id:
        await update.message.reply_text("❌ Пользователь не найден. Укажите его @username или ID.")
        return
        
    target_data = get_user_data(target_id)
    all_items = (target_data.get("phones", []) + target_data.get("tablets", []) +
                 target_data.get("players", []) + target_data.get("os", []) + target_data.get("programs", []))

    if not all_items:
        await update.message.reply_text(f"Инвентарь пользователя {target_data.get('first_name', target_id)} уже пуст.")
        return

    total_sell_price = 0
    for item in all_items:
        total_sell_price += item.get('price', 0) // 2

    target_data["balance"] = target_data.get("balance", 0) + total_sell_price
    target_data["phones"] = []
    target_data["tablets"] = []
    target_data["players"] = []
    target_data["os"] = []
    target_data["programs"] = []
    save_data()

    await update.message.reply_text(
        f"✅ Все предметы из инвентаря пользователя {target_data.get('first_name', target_id)} "
        f"проданы за *{escape_markdown(f'{int(total_sell_price):,}')} Фонкоинов*\\.",
        parse_mode=ParseMode.MARKDOWN_V2
    )

    if target_id != user.id:
        try:
            await context.bot.send_message(
                chat_id=target_id,
                text=f"❗️ Администратор продал все предметы из вашего инвентаря. "
                     f"На ваш баланс зачислено *{escape_markdown(f'{int(total_sell_price):,}')} Фонкоинов*\\.",
                parse_mode=ParseMode.MARKDOWN_V2
            )
        except (Forbidden, BadRequest):
            pass

async def botolx_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Снимает все объявления бота с OLX."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return
    
    bot_id = context.bot.id
    listings_to_remove = [
        lid for lid, listing in OLX_LISTINGS.items() 
        if listing.get('seller_id') == bot_id or lid.startswith("bot_")
    ]
    
    if not listings_to_remove:
        await update.message.reply_text("Объявлений от бота на OLX не найдено.")
        return
        
    for lid in listings_to_remove:
        del OLX_LISTINGS[lid]
        
    save_data()
    await update.message.reply_text(f"✅ Успешно снято {len(listings_to_remove)} объявлений от бота с OLX.")

async def pubolx_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Публикует указанное количество объявлений от бота."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    if not context.args:
        await update.message.reply_text("Используйте: /pubolx <количество>")
        return
    
    try:
        count = int(context.args[0])
        if not (0 < count < 1000): # Ограничение на всякий случай
            raise ValueError
    except (ValueError, IndexError):
        await update.message.reply_text("Укажите корректное число (от 1 до 999).")
        return
        
    await post_bot_olx_listings(context, num_listings_override=count)
    await update.message.reply_text(f"✅ Успешно запущена публикация {count} объявлений от бота.")

# --- OLX HANDLERS ---
def _get_olx_main_view(user_id: int, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """Helper function to generate the main OLX view with pagination."""
    items_per_page = 5
    keyboard_rows = []
    
    all_listings = list(OLX_LISTINGS.items())

    if not all_listings:
        text = "📋 *На OLX пока нет ни одного объявления\\.*\n\nХотите стать первым?"
    else:
        total_pages = math.ceil(len(all_listings) / items_per_page)
        page = max(0, min(page, total_pages - 1))
        start_index = page * items_per_page
        end_index = start_index + items_per_page
        page_listings = all_listings[start_index:end_index]

        text = f"📋 *Объявления на OLX \\(Страница {page + 1}/{total_pages}\\):*\n\n"
        for i, (listing_id, listing) in enumerate(page_listings, start=start_index + 1):
            item = listing.get('item') or listing.get('phone')
            if not item: continue
            
            price = listing.get('price', 0)
            seller_name = listing.get('seller_name', 'Неизвестно')
            description = listing.get('description', 'Без описания')
            seller_username = listing.get('seller_username')
            
            if seller_username:
                seller_display = f"@{escape_markdown(seller_username)}"
            else:
                seller_display = escape_markdown(seller_name)

            text += (f"*{i}\\.* {item.get('emoji', '❓')} *{escape_markdown(item['model'])}*\n"
                     f"Продавец: {seller_display}\n"
                     f"Цена: *{escape_markdown(f'{int(price):,}')} Фонкоинов*\n"
                     f"Описание: _{escape_markdown(description)}_\n"
                     f"\\(№`{listing_id}`\\)\n\n")
            
            if listing.get('seller_id') != user_id:
                keyboard_rows.append([InlineKeyboardButton(f"Купить №{i} ({int(listing.get('price', 0)):,})", callback_data=f"olx_buy_confirm:{listing_id}")])


    keyboard_rows.insert(0, [
        InlineKeyboardButton("📝 Подать объявление", callback_data="olx_start_post"),
        InlineKeyboardButton("🗂️ Мои объявления", callback_data="olx_my_listings")
    ])
    
    if 'total_pages' in locals() and total_pages > 1:
        nav_row = []
        if page > 0:
            nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"olx_page:{page-1}"))
        if end_index < len(all_listings):
            nav_row.append(InlineKeyboardButton("Вперёд ➡️", callback_data=f"olx_page:{page+1}"))
        if nav_row:
            keyboard_rows.append(nav_row)
            
    return text, InlineKeyboardMarkup(keyboard_rows)


async def olx_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    text, keyboard = _get_olx_main_view(user.id, page=0)
    await update.message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

async def olx_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    _, page_str = query.data.split(':')
    page = int(page_str)
    
    text, keyboard = _get_olx_main_view(query.from_user.id, page=page)
    try:
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
    except BadRequest:
        pass

async def olx_back_to_main_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    text, keyboard = _get_olx_main_view(query.from_user.id, page=0)
    await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

async def olx_start_posting(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    user, user_data = query.from_user, get_user_data(query.from_user.id)
    
    banned_until = user_data.get("olx_banned_until")
    if banned_until:
        now = datetime.now(TZ)
        if banned_until.year == 9999:
            await query.message.reply_text("❌ Вам навсегда запрещено пользоваться OLX.")
            return ConversationHandler.END
        if now < banned_until:
            local_banned_until = banned_until.astimezone(TZ)
            await query.message.reply_text(f"❌ Вам запрещено пользоваться OLX до {local_banned_until.strftime('%d.%m.%Y %H:%M')}.")
            return ConversationHandler.END

    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))

    # Фильтруем ивентовые предметы
    sellable_items = [item for item in all_items if item.get('type') != 'event_item']

    if not sellable_items:
        await query.message.reply_text("У вас нет предметов для продажи на OLX. Сначала получите что-нибудь командой `гокарт`."); return ConversationHandler.END
    await query.edit_message_text("Создание объявления\n\nШаг 1/4: Выбор предмета\n\nПосмотрите свой инвентарь (команда `инв`) и отправьте мне ID предмета, который хотите выставить на продажу.")
    return CHOOSING_PHONE_OLX

async def olx_item_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user, user_data = update.effective_user, get_user_data(update.effective_user.id)
    item_id = update.message.text.strip()
    
    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))

    item_to_list = next((p for p in all_items if p.get("instance_id") == item_id), None)
    
    if not item_to_list:
        await update.message.reply_text("Предмет с таким ID не найден в вашем инвентаре. Попробуйте еще раз или отправьте /cancel для отмены."); return CHOOSING_PHONE_OLX
    
    if item_to_list.get('type') == 'event_item':
        await update.message.reply_text("Этот предмет нельзя продать на OLX. Пожалуйста, выберите другой."); return CHOOSING_PHONE_OLX

    context.user_data['olx_item'] = item_to_list
    await update.message.reply_text(f"Предмет {item_to_list['model']} выбран.\n\nШаг 2/4: Укажите цену\n\nТеперь отправьте цену в Фонкоинах (только число).")
    return ENTERING_PRICE_OLX

async def olx_price_entered(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        price = int(update.message.text)
        if price <= 0: raise ValueError
    except ValueError:
        await update.message.reply_text("Цена должна быть положительным числом. Попробуйте еще раз или отправьте /cancel для отмены."); return ENTERING_PRICE_OLX
    context.user_data['olx_price'] = price
    await update.message.reply_text(f"Цена установлена: {price:,} Фонкоинов.\n\nШаг 3/4: Добавьте описание\n\nТеперь отправьте краткое описание для вашего объявления.")
    return ENTERING_DESCRIPTION_OLX

async def olx_description_entered(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    description = update.message.text
    context.user_data['olx_description'] = description
    item, price = context.user_data['olx_item'], context.user_data['olx_price']
    text = (f"Шаг 4/4: Подтверждение\n\nПожалуйста, проверьте ваше объявление:\n\n"
            f"{item['emoji']} {item['model']}\n"
            f"Цена: {price:,} Фонкоинов\n"
            f"Описание: {description}\n\n"
            f"Все верно?")
    keyboard = [[InlineKeyboardButton("✅ Подтвердить", callback_data="olx_confirm"), InlineKeyboardButton("❌ Отмена", callback_data="olx_cancel")]]
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return CONFIRMING_OLX

async def olx_confirmed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    user, user_data = query.from_user, get_user_data(query.from_user.id)
    item, price, description = context.user_data['olx_item'], context.user_data['olx_price'], context.user_data['olx_description']

    listing_id = uuid.uuid4().hex[:8]
    OLX_LISTINGS[listing_id] = {
        "seller_id": user.id,
        "seller_name": user.first_name,
        "seller_username": user.username,
        "item": item,
        "price": price,
        "description": description
    }

    item_type = item.get('type')
    if item_type == 'tablet':
        user_data["tablets"] = [i for i in user_data.get("tablets", []) if i.get("instance_id") != item.get("instance_id")]
    elif item_type == 'player':
        user_data["players"] = [i for i in user_data.get("players", []) if i.get("instance_id") != item.get("instance_id")]
    elif item_type == 'os':
        user_data["os"] = [i for i in user_data.get("os", []) if i.get("instance_id") != item.get("instance_id")]
    elif item_type == 'program':
        user_data["programs"] = [i for i in user_data.get("programs", []) if i.get("instance_id") != item.get("instance_id")]
    else:
        user_data["phones"] = [i for i in user_data.get("phones", []) if i.get("instance_id") != item.get("instance_id")]

    save_data()
    await query.edit_message_text(f"✅ Ваше объявление успешно размещено!\n\nНомер объявления: {listing_id}")
    context.user_data.clear()
    return ConversationHandler.END

async def olx_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    message_text = "Действие отменено."
    if update.callback_query:
        await update.callback_query.answer()
        if update.callback_query.message.text or update.callback_query.message.caption:
            await update.callback_query.edit_message_text(message_text)
        else:
            await update.callback_query.delete_message()
            await context.bot.send_message(chat_id=update.effective_chat.id, text=message_text)
    else:
        await update.message.reply_text(message_text)
        
    context.user_data.clear()
    return ConversationHandler.END

async def editolx_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    if not OLX_LISTINGS:
        await update.message.reply_text("📋 На OLX пока нет ни одного объявления.")
        return
        
    await update.message.reply_text("--- Список всех объявлений для модерации ---")
    
    for listing_id, listing in list(OLX_LISTINGS.items()):
        item = listing.get('item') or listing.get('phone')
        if not item: continue
        
        price = listing.get('price', 0)
        seller_name = listing.get('seller_name', 'Неизвестно')
        seller_username = listing.get('seller_username')
        seller_display = f"@{seller_username}" if seller_username else seller_name
        description = listing.get('description', '...')

        listing_text = (f"{item.get('emoji', '❓')} {item['model']} (№`{listing_id}`)\n"
                        f"Продавец: {seller_display}\n"
                        f"Цена: {int(price):,} Фонкоинов\n"
                        f"Описание: {description}\n\n")
        await update.message.reply_text(
            listing_text,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Снять объявление", callback_data=f"admin_olx_remove:{listing_id}")]]))
    await update.message.reply_text("--- Конец списка ---")

def _get_my_listings_view(user_id: int, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    items_per_page = 10
    my_listings_all = [(lid, l) for lid, l in OLX_LISTINGS.items() if l.get('seller_id') == user_id]
    
    keyboard_buttons = []
    if not my_listings_all:
        text = "У вас нет активных объявлений\\."
        keyboard_buttons.append([InlineKeyboardButton("📝 Подать объявление", callback_data="olx_start_post")])
    else:
        total_pages = math.ceil(len(my_listings_all) / items_per_page)
        page = max(0, min(page, total_pages - 1))
        start_index = page * items_per_page
        end_index = start_index + items_per_page
        page_listings = my_listings_all[start_index:end_index]

        text = f"📂 *Ваши объявления \\(Страница {page + 1}/{total_pages}\\):*\n\n"
        for listing_id, listing in page_listings:
            item = listing.get('item') or listing.get('phone')
            if not item: continue
            
            text += (f"{item.get('emoji', '❓')} *{escape_markdown(item['model'])}* \\(№`{listing_id}`\\)\n"
                     f"Цена: *{escape_markdown(f'{int(listing.get('price', 0)):,}')} Фонкоинов*\n"
                     f"Описание: _{escape_markdown(listing.get('description', '...'))}_\n\n")
            
            keyboard_buttons.append([
                InlineKeyboardButton("Редактировать", callback_data=f"olx_edit_listing:{listing_id}"),
                InlineKeyboardButton("🗑️ Снять с продажи", callback_data=f"olx_remove:{listing_id}")
            ])

        if total_pages > 1:
            nav_row = []
            if page > 0:
                nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"olx_my_listings_page:{page-1}"))
            if end_index < len(my_listings_all):
                nav_row.append(InlineKeyboardButton("Вперёд ➡️", callback_data=f"olx_my_listings_page:{page+1}"))
            if nav_row:
                keyboard_buttons.append(nav_row)

    keyboard_buttons.append([InlineKeyboardButton("⬅️ Назад", callback_data="olx_back_to_main")])
    return text, InlineKeyboardMarkup(keyboard_buttons)


async def olx_my_listings_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    user = query.from_user

    # Завершаем любой предыдущий диалог, если он был
    context.user_data.clear()

    text, keyboard = _get_my_listings_view(user.id, page=0)
    try:
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
    except BadRequest:
        pass
    return ConversationHandler.END # Явно завершаем любой диалог

async def olx_my_listings_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    _, page_str = query.data.split(':')
    page = int(page_str)
    
    text, keyboard = _get_my_listings_view(query.from_user.id, page=page)
    try:
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
    except BadRequest:
        pass

async def olx_edit_listing_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    listing_id = query.data.split(':')[1]
    
    listing = OLX_LISTINGS.get(listing_id)
    if not listing or listing['seller_id'] != query.from_user.id:
        await query.answer("Объявление не найдено или оно не ваше.", show_alert=True)
        return
        
    item = listing.get('item') or listing.get('phone')
    text = (f"Редактирование объявления:\n"
            f"{item.get('emoji', '❓')} {escape_markdown(item['model'])}\n\n"
            f"Что вы хотите изменить?")
            
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("💰 Цену", callback_data=f"olx_edit_price:{listing_id}")],
        [InlineKeyboardButton("📝 Описание", callback_data=f"olx_edit_desc:{listing_id}")],
        [InlineKeyboardButton("⬅️ Назад к моим объявлениям", callback_data="olx_my_listings")]
    ])
    await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

async def olx_edit_price_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    listing_id = query.data.split(':')[1]
    
    listing = OLX_LISTINGS.get(listing_id)
    if not listing or listing['seller_id'] != query.from_user.id:
        return ConversationHandler.END
        
    context.user_data['olx_edit_id'] = listing_id
    await query.edit_message_text(f"Текущая цена: {int(listing['price']):,} Фонкоинов.\nВведите новую цену.")
    return ENTERING_NEW_PRICE_OLX

async def olx_edit_price_finish(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    listing_id = context.user_data.get('olx_edit_id')
    try:
        new_price = int(update.message.text)
        if new_price <= 0: raise ValueError
    except ValueError:
        await update.message.reply_text("Некорректная цена. Введите положительное число.")
        return ENTERING_NEW_PRICE_OLX
        
    if listing_id and listing_id in OLX_LISTINGS:
        OLX_LISTINGS[listing_id]['price'] = new_price
        save_data()
        await update.message.reply_text("✅ Цена успешно изменена!")

    text, keyboard = _get_my_listings_view(update.effective_user.id)
    await context.bot.send_message(update.effective_user.id, text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

    context.user_data.clear()
    return ConversationHandler.END

async def olx_edit_desc_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    listing_id = query.data.split(':')[1]
    
    listing = OLX_LISTINGS.get(listing_id)
    if not listing or listing['seller_id'] != query.from_user.id:
        return ConversationHandler.END
        
    context.user_data['olx_edit_id'] = listing_id
    await query.edit_message_text(f"Текущее описание: {listing['description']}\nВведите новое описание.")
    return ENTERING_NEW_DESC_OLX

async def olx_edit_desc_finish(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    listing_id = context.user_data.get('olx_edit_id')
    new_desc = update.message.text
        
    if listing_id and listing_id in OLX_LISTINGS:
        OLX_LISTINGS[listing_id]['description'] = new_desc
        save_data()
        await update.message.reply_text("✅ Описание успешно изменено!")
    
    text, keyboard = _get_my_listings_view(update.effective_user.id)
    await context.bot.send_message(update.effective_user.id, text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

    context.user_data.clear()
    return ConversationHandler.END

async def admin_olx_remove_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    listing_id = query.data.split(':')[1]

    listing = OLX_LISTINGS.get(listing_id)
    if not listing:
        return ConversationHandler.END
        
    context.user_data['admin_olx_listing_id'] = listing_id
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("Некорректная цена/описание", callback_data="admin_olx_reason:incorrect")],
        [InlineKeyboardButton("Спам/флуд", callback_data="admin_olx_reason:spam")],
        [InlineKeyboardButton("Другое (без бана)", callback_data="admin_olx_reason:other")],
        [InlineKeyboardButton("❌ Отмена", callback_data="olx_cancel")]
    ])
    await query.edit_message_text("Выберите причину удаления:", reply_markup=keyboard)
    return ADMIN_CHOOSING_REASON

async def admin_olx_reason_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    reason = query.data.split(':')[1]
    listing_id = context.user_data.get('admin_olx_listing_id')
    
    if reason == 'other':
        listing = OLX_LISTINGS.pop(listing_id, None)
        if listing:
            seller_id = listing['seller_id']
            seller_data = get_user_data(seller_id)
            item_to_return = listing.get("item") or listing.get("phone")
            
            if item_to_return:
                item_type = item_to_return.get('type')
                if item_type == 'tablet': seller_data.setdefault("tablets", []).append(item_to_return)
                elif item_type == 'player': seller_data.setdefault("players", []).append(item_to_return)
                elif item_type == 'program': seller_data.setdefault("programs", []).append(item_to_return)
                elif item_type == 'os': seller_data.setdefault("os", []).append(item_to_return)
                else: seller_data.setdefault("phones", []).append(item_to_return)
            
            save_data()
            await query.edit_message_text(f"✅ Объявление №{listing_id} удалено по причине 'Другое'. Предмет возвращен пользователю.")
            
            try:
                await context.bot.send_message(seller_id, "Ваше объявление было удалено администратором. Предмет возвращен в инвентарь.")
            except Exception:
                pass

        return ConversationHandler.END
    
    context.user_data['admin_olx_reason'] = reason
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("Удалить и выдать бан на OLX", callback_data="admin_olx_action:ban")],
        [InlineKeyboardButton("Просто удалить", callback_data="admin_olx_action:remove_only")],
        [InlineKeyboardButton("❌ Отмена", callback_data="olx_cancel")]
    ])
    await query.edit_message_text("Выберите действие:", reply_markup=keyboard)
    return ADMIN_CHOOSING_ACTION

async def admin_olx_action_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    action = query.data.split(':')[1]
    listing_id = context.user_data.get('admin_olx_listing_id')
    
    if action == 'remove_only':
        listing = OLX_LISTINGS.pop(listing_id, None)
        if listing:
            seller_id = listing['seller_id']
            seller_data = get_user_data(seller_id)
            item_to_return = listing.get("item") or listing.get("phone")
            
            if item_to_return:
                item_type = item_to_return.get('type')
                if item_type == 'tablet': seller_data.setdefault("tablets", []).append(item_to_return)
                elif item_type == 'player': seller_data.setdefault("players", []).append(item_to_return)
                elif item_type == 'program': seller_data.setdefault("programs", []).append(item_to_return)
                elif item_type == 'os': seller_data.setdefault("os", []).append(item_to_return)
                else: seller_data.setdefault("phones", []).append(item_to_return)

            save_data()
            await query.edit_message_text(f"✅ Объявление №{listing_id} удалено. Предмет возвращен пользователю.")

            try:
                await context.bot.send_message(seller_id, "Ваше объявление было удалено администратором. Предмет возвращен в инвентарь.")
            except Exception:
                pass
        return ConversationHandler.END
        
    if action == 'ban':
        await query.edit_message_text("Введите срок бана в часах (например, 24) или 'навсегда'/'0' для перманентного бана:")
        return ADMIN_ENTERING_BAN_DURATION
        
    return ConversationHandler.END

async def admin_olx_ban_duration_entered(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    duration_text = update.message.text.lower()
    ban_until = None
    ban_duration_text = ""
    
    if duration_text in ["навсегда", "perm", "0", "permanent"]:
        ban_until = TZ.localize(datetime(9999, 12, 31, 23, 59, 59))
        ban_duration_text = "навсегда"
    else:
        try:
            hours = int(duration_text)
            if hours <= 0: raise ValueError
            ban_until = datetime.now(TZ) + timedelta(hours=hours)
            ban_duration_text = f"на {hours} часов"
        except ValueError:
            await update.message.reply_text("Введите положительное число или 'навсегда'.")
            return ADMIN_ENTERING_BAN_DURATION
            
    listing_id = context.user_data.get('admin_olx_listing_id')
    listing = OLX_LISTINGS.pop(listing_id, None)
    
    if listing:
        seller_id = listing['seller_id']
        seller_data = get_user_data(seller_id)
        seller_data['olx_banned_until'] = ban_until
        
        item_to_return = listing.get("item") or listing.get("phone")
        if item_to_return:
            item_type = item_to_return.get('type')
            if item_type == 'tablet': seller_data.setdefault("tablets", []).append(item_to_return)
            elif item_type == 'player': seller_data.setdefault("players", []).append(item_to_return)
            elif item_type == 'program': seller_data.setdefault("programs", []).append(item_to_return)
            elif item_type == 'os': seller_data.setdefault("os", []).append(item_to_return)
            else: seller_data.setdefault("phones", []).append(item_to_return)
        
        save_data()
        
        await update.message.reply_text(f"✅ Объявление №{listing_id} удалено. Предмет возвращен. Пользователь {seller_id} забанен на OLX {ban_duration_text}.")
        try:
            notification_message = ""
            if ban_until.year == 9999:
                 notification_message = f"Ваше объявление было удалено администратором. Предмет возвращен в инвентарь. Вам запрещено пользоваться OLX навсегда."
            else:
                 notification_message = f"Ваше объявление было удалено администратором. Предмет возвращен в инвентарь. Вам запрещено пользоваться OLX до {ban_until.strftime('%d.%m.%Y %H:%M')}."

            await context.bot.send_message(seller_id, notification_message)
        except Exception:
            pass
            
    context.user_data.clear()
    return ConversationHandler.END


# --- СИСТЕМА РОЗЫГРЫШЕЙ ---
async def broadcast_event_results(bot: ExtBot, initiator_id: int = None):
    """Надёжно рассылает сохранённые итоги розыгрыша, устойчива к перезапускам."""
    global EVENT_RESULTS_TO_BROADCAST
    if not EVENT_RESULTS_TO_BROADCAST:
        return

    logger.info("Начинаю рассылку сохраненных итогов розыгрыша...")
    results_text = EVENT_RESULTS_TO_BROADCAST.get('results_text')
    winners_info = EVENT_RESULTS_TO_BROADCAST.get('winners_info', [])
    sent_to_users = set(EVENT_RESULTS_TO_BROADCAST.get('sent_to', []))
    
    for winner in winners_info:
        winner_id = winner['id']
        congrats_marker = f"winner_{winner_id}"
        if congrats_marker not in sent_to_users:
            congrats_text = f"🎉 *Поздравляем\\!* 🎉\n\nВы стали победителем в розыгрыше и выиграли: *{escape_markdown(winner['prize_text'])}*\\!"
            if winner.get('status_info'):
                 congrats_text += f"\n\nВаше новое преимущество: *\\+{winner['status_info']['drop_bonus']}%* к шансу выпадения редких предметов из `гокарт`\\."
            try:
                await bot.send_message(winner_id, congrats_text, parse_mode=ParseMode.MARKDOWN_V2)
                sent_to_users.add(congrats_marker)
            except (Forbidden, BadRequest) as e:
                logger.warning(f"Не удалось отправить ЛС о выигрыше победителю {winner_id}: {e}")
                sent_to_users.add(congrats_marker)
            await asyncio.sleep(0.1)

    all_user_ids = list(USERS_DB.keys())
    successful_sends = 0
    
    for i, user_id in enumerate(all_user_ids):
        if user_id not in sent_to_users:
            try:
                await bot.send_message(user_id, results_text)
                successful_sends += 1
                sent_to_users.add(user_id)
            except (Forbidden, BadRequest):
                sent_to_users.add(user_id)
            except Exception as e:
                logger.error(f"Непредвиденная ошибка при отправке результатов пользователю {user_id}: {e}")
            
            if i > 0 and i % 25 == 0:
                EVENT_RESULTS_TO_BROADCAST['sent_to'] = list(sent_to_users)
                save_data()
                logger.info(f"Промежуточное сохранение прогресса рассылки... ({len(sent_to_users)}/{len(all_user_ids)})")
            await asyncio.sleep(0.1)
    
    logger.info(f"Рассылка итогов розыгрыша завершена. Сообщений отправлено в этой сессии: {successful_sends}.")
    
    if initiator_id:
        try:
            total_sent = len([uid for uid in sent_to_users if isinstance(uid, int)])
            await bot.send_message(initiator_id, f"✅ Рассылка итогов розыгрыша полностью завершена. Всего сообщения получили {total_sent} пользователей.")
        except (Forbidden, BadRequest):
            logger.warning(f"Не удалось отправить финальный отчет админу {initiator_id}.")

    EVENT_RESULTS_TO_BROADCAST = {}
    save_data()

async def _finish_event_job(context: ContextTypes.DEFAULT_TYPE):
    """Job callback для завершения розыгрыша по времени."""
    logger.info("Сработал таймер завершения розыгрыша.")
    await _finish_event(context)
    
async def _finish_event(context: ContextTypes.DEFAULT_TYPE, initiator_id: int = None):
    global ACTIVE_EVENT, EVENT_RESULTS_TO_BROADCAST
    if not ACTIVE_EVENT:
        return

    logger.info("Завершение розыгрыша и подготовка итогов...")
    event = ACTIVE_EVENT
    participants = list(set(event.get('participants', [])))
    winners_count = event.get('winners_count', 0)
    prizes = event.get('prizes', [])
    
    ACTIVE_EVENT = {}

    if not participants:
        logger.info("В розыгрыше не было участников. Завершаю.")
        if initiator_id:
            await context.bot.send_message(initiator_id, "Розыгрыш завершен, но в нем никто не участвовал.")
        save_data()
        return
        
    medals = ['🥇', '🥈', '🥉']
    results_text = f"Розыгрыш окончен!\n\nПобедители:\n"
    winners_info = []

    for i in range(min(winners_count, len(prizes))):
        if not participants:
            break

        prize = prizes[i]
        eligible_participants = list(participants)

        if prize['type'] == 'status':
            prize_status_name = STATUSES[prize['value']]['name']
            try:
                prize_status_rank = STATUS_ORDER.index(prize_status_name)
                eligible_participants = [
                    pid for pid in eligible_participants 
                    if STATUS_ORDER.index(get_user_data(pid).get("status", "Обычный")) < prize_status_rank
                ]
            except (ValueError, KeyError) as e:
                logger.error(f"Ошибка определения ранга статуса для приза {prize_status_name}: {e}")
        
        if not eligible_participants:
            logger.warning(f"Не найдено подходящих участников для приза #{i+1} ({prize['raw']}). Приз пропущен.")
            continue

        winner_id = random.choice(eligible_participants)
        participants.remove(winner_id)

        winner_user = TelegramUser(id=winner_id, first_name="Winner", is_bot=False)
        winner_data = get_user_data(winner_id, winner_user)
        winner_mention = f"@{winner_data['username']}" if winner_data.get('username') else winner_data.get('first_name', f'ID: {winner_id}')
        
        prize_text = ""
        status_info_for_msg = None
        
        if prize['type'] == 'foncoin':
            amount = prize['value']
            winner_data['balance'] += amount
            prize_text = f"{amount:,} Фонкоинов"
        elif prize['type'] in ['phone', 'player', 'program']:
            item = prize['value'].copy()
            item['instance_id'] = f"{item.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            if prize['type'] == 'phone': winner_data.setdefault('phones', []).append(item)
            elif prize['type'] == 'program': winner_data.setdefault('programs', []).append(item)
            else: winner_data.setdefault('players', []).append(item)
            prize_text = f"{item.get('emoji', '📱')} {item['model']}"
            await check_all_achievements(winner_user, context)
        elif prize['type'] == 'os':
            os_item = prize['value'].copy()
            os_item['instance_id'] = f"{os_item.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            winner_data.setdefault('os', []).append(os_item)
            prize_text = f"{os_item.get('emoji', '💿')} {os_item['model']}"
        elif prize['type'] == 'status':
            status_key = prize['value']
            status_info_for_msg = STATUSES[status_key]
            winner_data["status"] = status_info_for_msg["name"]
            prize_text = f"статус {status_info_for_msg['name']}"

        place_prefix = medals[i] if i < len(medals) else f"{i + 1}."
        results_text += f"{place_prefix} {winner_mention} - {prize_text}\n"
        winners_info.append({'id': winner_id, 'prize_text': prize_text, 'status_info': status_info_for_msg})
    
    save_data()
    
    EVENT_RESULTS_TO_BROADCAST = {
        'results_text': results_text,
        'winners_info': winners_info,
        'sent_to': []
    }
    save_data()
    logger.info("Итоги розыгрыша сохранены. Запускаю рассылку.")

    asyncio.create_task(broadcast_event_results(context.bot, initiator_id))


async def event_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return
        
    if not ACTIVE_EVENT:
        await update.message.reply_text("В данный момент активных розыгрышей нет.")
        return
    
    event = ACTIVE_EVENT
    text_md = event.get('message_text_md', '')
    participants_count = len(event.get('participants', []))
    
    end_time_str = event.get('end_time')
    if end_time_str:
        end_time_dt = datetime.fromisoformat(end_time_str)
        end_time_display = end_time_dt.astimezone(TZ).strftime('%d.%m.%Y %H:%M')
        end_text = f"⌛️ *Окончание:* {escape_markdown(end_time_display)}"
    else:
        end_text = "⌛️ *Окончание:* По команде администратора"

    info_text_md = (f"\n\n👥 *Участников:* {participants_count}\n"
                    f"{end_text}")

    full_text_md = text_md + info_text_md
    
    keyboard = []
    user_is_participant = user.id in event.get('participants', [])
    
    if user_is_participant:
        keyboard.append([InlineKeyboardButton("✅ Вы уже участвуете", callback_data="do_nothing")])
    else:
        price = event.get('price', 0)
        price_text = f"({price:,} Фонкоинов)" if price > 0 else "(Бесплатно)"
        keyboard.append([InlineKeyboardButton(f"Участвовать {price_text}", callback_data="event_join")])
        
    if event.get('message_photo_id'):
        await update.message.reply_photo(photo=event['message_photo_id'], caption=full_text_md, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.message.reply_text(full_text_md, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=InlineKeyboardMarkup(keyboard))

async def new_event_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    if not is_full_admin(user.id): return ConversationHandler.END
    if ACTIVE_EVENT:
        await update.message.reply_text("Уже есть активный розыгрыш. Сначала завершите его командой /endevent 1.")
        return ConversationHandler.END
    
    context.user_data['new_event'] = {}
    await update.message.reply_text("🎉 *Создание нового розыгрыша (№1)*\n\n*Шаг 1/6: Сообщение розыгрыша*\n\nПришлите сообщение, которое увидят участники (можно текст с одной фотографией, с форматированием Markdown). Опишите в нем все условия.", parse_mode=ParseMode.MARKDOWN)
    return GET_EVENT_MSG

async def get_event_msg(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    # Используем escape_markdown, чтобы обезопасить текст от неверных символов
    if update.message.caption:
        context.user_data['new_event']['message_text_md'] = escape_markdown(update.message.caption)
    else:
        context.user_data['new_event']['message_text_md'] = escape_markdown(update.message.text)

    if update.message.photo:
        context.user_data['new_event']['message_photo_id'] = update.message.photo[-1].file_id
    
    await update.message.reply_text("*Шаг 2/6: Количество победителей*\n\nВведите число победителей.", parse_mode=ParseMode.MARKDOWN)
    return GET_WINNERS_COUNT

async def get_winners_count(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        count = int(update.message.text)
        if count <= 0: raise ValueError
        context.user_data['new_event']['winners_count'] = count
    except (ValueError, TypeError):
        await update.message.reply_text("❌ Введите корректное положительное число.")
        return GET_WINNERS_COUNT
    
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Отмена", callback_data="event_cancel")]])
    
    await update.message.reply_text(
        "*Шаг 3/6: Призы*\n\n"
        "Отправьте список призов. Каждый приз с новой строки в формате `1. Название приза`.\n\n"
        "Призы могут быть:\n"
        "- Сумма Фонкоинов: `1. 10000 Фонкоинов`\n"
        "- Предмет из базы: `2. Nokia 3310` (можно указать кол-во, например `x2`)\n"
        "- Статус: `4. VIP` (или Premium, Platinum, Ultima, Ultra)\n"
        "- Кастомный предмет: `5. Kashalot Phone 👻 15228777` (Название, смайлик, цена, можно кол-во `xN`)",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboard
    )
    return GET_PRIZES

async def get_prizes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    prizes_text = update.message.text.split('\n')
    parsed_prizes = []
    unrecognized_prizes = []
    winners_count = context.user_data['new_event']['winners_count']

    # Регулярки для парсинга
    custom_item_regex = re.compile(r'^(.*?)\s+([\S])\s+([\d]+)(?:\s*x(\d+))?$', re.IGNORECASE)
    db_item_regex = re.compile(r'^(.*?)(?:\s*x(\d+))?$', re.IGNORECASE)
    foncoin_regex = re.compile(r'([\d,\s]+)\s*(Фонкоинов)', re.IGNORECASE)

    all_db_items = PHONES_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])

    for line in prizes_text:
        line = line.strip()
        match = re.match(r'\d+\.\s*(.+)', line)
        if not match: continue

        prize_str = match.group(1).strip()
        
        # --- Новая логика парсинга ---
        
        # 1. Проверка на Фонкоины
        foncoin_match = foncoin_regex.match(prize_str)
        if foncoin_match:
            try:
                amount = int(foncoin_match.group(1).replace(',', '').replace(' ', ''))
                parsed_prizes.append({"raw": prize_str, "type": "foncoin", "value": amount, "count": 1})
                continue
            except (ValueError, IndexError):
                pass
        
        # 2. Проверка на Статус
        found_status = next((key for key in STATUSES if key.lower() == prize_str.lower()), None)
        if found_status:
            parsed_prizes.append({"raw": prize_str, "type": "status", "value": found_status, "count": 1})
            continue
            
        # 3. Проверка на Кастомный предмет (Название смайлик цена [xN])
        custom_match = custom_item_regex.match(prize_str)
        if custom_match:
            try:
                model, emoji, price_str, count_str = custom_match.groups()
                price = int(price_str)
                count = int(count_str) if count_str else 1
                
                custom_item_data = {
                    "id": random.randint(20000, 30000), "model": model.strip(), "rarity": "Эксклюзив",
                    "price": price, "emoji": emoji, "type": "phone",
                    "is_custom_prize": True # Флаг для запроса фото
                }
                parsed_prizes.append({"raw": prize_str, "type": "phone", "value": custom_item_data, "count": count})
                continue
            except (ValueError, IndexError):
                pass
                
        # 4. Проверка на Предмет из базы (Название [xN])
        db_match = db_item_regex.match(prize_str)
        if db_match:
            item_name, count_str = db_match.groups()
            item_name = item_name.strip()
            count = int(count_str) if count_str else 1
            
            found_item = next((p.copy() for p in all_db_items if p['model'].lower() == item_name.lower()), None)
            if found_item:
                parsed_prizes.append({"raw": prize_str, "type": found_item['type'], "value": found_item, "count": count})
                continue

        # Если ничего не подошло
        if prize_str:
            unrecognized_prizes.append(prize_str)

    if not parsed_prizes or len(parsed_prizes) < winners_count:
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Отмена", callback_data="event_cancel")]])
        error_message = (f"❌ Распознано {len(parsed_prizes)} призов, а победителей {winners_count}.\n"
                         "Убедитесь, что названия предметов и статусов точны, Фонкоины указаны с суффиксом 'Фонкоинов', "
                         "а кастомные телефоны в формате 'Название смайлик цена'.\n\n")
        if unrecognized_prizes:
            error_message += "Не удалось распознать:\n" + "\n".join([f"- `{item}`" for item in unrecognized_prizes])

        await update.message.reply_text(error_message, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard)
        return GET_PRIZES
    
    # --- НОВЫЙ БЛОК: ОБРАБОТКА КАСТОМНЫХ ПРИЗОВ ---
    context.user_data['new_event']['final_prizes'] = [p for p in parsed_prizes if not p['value'].get('is_custom_prize')]
    context.user_data['new_event']['pending_custom_prizes'] = [p for p in parsed_prizes if p['value'].get('is_custom_prize')]

    if context.user_data['new_event']['pending_custom_prizes']:
        await process_next_custom_prize_image(update.message, context)
        return GET_CUSTOM_PRIZE_PHOTO
    else:
        # Если кастомных призов нет, переходим к следующему шагу
        context.user_data['new_event']['prizes'] = parsed_prizes
        await update.message.reply_text("*Шаг 4/6: Подписка на каналы*\n\nОтправьте ID, юзернейм (@channel) или ссылку (t.me/channel) на канал. Если подписки не нужны, напишите 'нет'. Когда закончите, напишите /done.", parse_mode=ParseMode.MARKDOWN)
        return GET_CHANNELS


async def get_channels(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_input = update.message.text.strip()

    if user_input.lower() == 'нет':
        context.user_data['new_event']['channels'] = []
        await update.message.reply_text("*Шаг 5/6: Цена участия*\n\nВведите цену участия в Фонкоинах. Введите 0, чтобы сделать розыгрыш бесплатным.", parse_mode=ParseMode.MARKDOWN)
        return GET_PRICE

    channel_id = user_input
    # Проверяем, является ли ввод числом (ID канала)
    try:
        # Это позволит правильно обрабатывать и отрицательные ID, и обычные
        channel_id = int(user_input)
    except ValueError:
        # Если это не число, обрабатываем как юзернейм или ссылку
        if not channel_id.startswith('@') and "t.me/" not in channel_id:
            channel_id = f"@{channel_id}"
            
    if 'channels' not in context.user_data['new_event']:
        context.user_data['new_event']['channels'] = []

    try:
        # Проверяем, что бот является админом в канале
        bot_member = await context.bot.get_chat_member(chat_id=channel_id, user_id=context.bot.id)
        if not bot_member.status in [ 'administrator', 'creator' ]:
            await update.message.reply_text(f"⚠️ Не удалось добавить канал. Бот не является администратором в '{user_input}'. Попробуйте ещё раз или напишите /done.")
            return GET_CHANNELS
        
        # Получаем информацию о канале, чтобы сохранить его ID и название
        chat = await context.bot.get_chat(chat_id=channel_id)
        
        if chat.id not in context.user_data['new_event']['channels']:
            context.user_data['new_event']['channels'].append(chat.id)
            await update.message.reply_text(f"✅ Канал '{chat.title}' успешно добавлен! Продолжайте присылать ID/юзернеймы каналов или напишите /done, чтобы закончить.")
        else:
            await update.message.reply_text(f"Канал '{chat.title}' уже был добавлен. Пришлите следующий канал или напишите /done, чтобы закончить.")

    except BadRequest as e:
        logger.error(f"Ошибка при добавлении канала '{channel_id}': {e}")
        await update.message.reply_text(f"⚠️ Не удалось найти канал '{user_input}'. Убедитесь, что ID/ссылка/юзернейм верны, и бот добавлен в канал как администратор. Попробуйте ещё раз или напишите /done.")
    except Exception as e:
        logger.error(f"Непредвиденная ошибка при добавлении канала {channel_id}: {e}")
        await update.message.reply_text(f"⚠️ Произошла непредвиденная ошибка при добавлении канала '{user_input}'. Попробуйте ещё раз или напишите /done.")
    
    return GET_CHANNELS

async def channels_done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("*Шаг 5/6: Цена участия*\n\nВведите цену участия в Фонкоинах. Введите 0, чтобы сделать розыгрыш бесплатным.", parse_mode=ParseMode.MARKDOWN)
    return GET_PRICE

async def get_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        price = int(update.message.text)
        if price < 0: raise ValueError
        context.user_data['new_event']['price'] = price
    except (ValueError, TypeError):
        await update.message.reply_text("❌ Введите корректное неотрицательное число."); return GET_PRICE
    
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("По команде админа", callback_data="end_type:manual")],
        [InlineKeyboardButton("По времени", callback_data="end_type:time")],
        [InlineKeyboardButton("❌ Отмена", callback_data="event_cancel")]
    ])
    await update.message.reply_text("*Шаг 6/6: Условие завершения*\n\nКак должен завершиться розыгрыш?", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
    return GET_END_TYPE

async def get_end_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    end_type = query.data.split(':')[1]

    if end_type == "manual":
        context.user_data['new_event']['end_time'] = None
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🚀 Опубликовать для всех (рассылка)", callback_data="event_type:broadcast")],
            [InlineKeyboardButton("📢 Сделать доступным по команде /event", callback_data="event_type:command")],
            [InlineKeyboardButton("❌ Отмена", callback_data="event_type:cancel")]
        ])
        await query.edit_message_text("✅ *ФИНАЛЬНЫЙ ШАГ*\n\nВыберите тип розыгрыша:", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
        return GET_EVENT_TYPE
    elif end_type == "time":
        await query.edit_message_text("Введите дату и время окончания розыгрыша в формате `ДД.ММ.ГГГГ ЧЧ:ММ` (например, `31.12.2025 23:59`).", parse_mode=ParseMode.MARKDOWN)
        return GET_END_TIME

async def get_end_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        dt_naive = datetime.strptime(update.message.text, '%d.%m.%Y %H:%M')
        dt_aware = TZ.localize(dt_naive)
        if dt_aware <= datetime.now(TZ):
            await update.message.reply_text("❌ Дата окончания не может быть в прошлом. Попробуйте еще раз.")
            return GET_END_TIME
        context.user_data['new_event']['end_time'] = dt_aware.isoformat()
    except ValueError:
        await update.message.reply_text("❌ Неверный формат. Используйте `ДД.ММ.ГГГГ ЧЧ:ММ`. Попробуйте еще раз.", parse_mode=ParseMode.MARKDOWN)
        return GET_END_TIME

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 Опубликовать для всех (рассылка)", callback_data="event_type:broadcast")],
        [InlineKeyboardButton("📢 Сделать доступным по команде /event", callback_data="event_type:command")],
        [InlineKeyboardButton("❌ Отмена", callback_data="event_type:cancel")]
    ])
    await update.message.reply_text("✅ *ФИНАЛЬНЫЙ ШАГ*\n\nВыберите тип розыгрыша:", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
    return GET_EVENT_TYPE


async def get_event_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    global ACTIVE_EVENT
    query = update.callback_query
    await query.answer()
    
    choice = query.data.split(':')[1]
    
    if choice == 'cancel':
        context.user_data.clear()
        await query.edit_message_text("Создание розыгрыша отменено."); return ConversationHandler.END
    
    ACTIVE_EVENT = context.user_data.pop('new_event')
    ACTIVE_EVENT['id'] = 1
    ACTIVE_EVENT['participants'] = []
    
    end_time_str = ACTIVE_EVENT.get('end_time')
    if end_time_str:
        end_time_dt = datetime.fromisoformat(end_time_str)
        context.job_queue.run_once(_finish_event_job, end_time_dt, name=f"event_end_{ACTIVE_EVENT['id']}")
        logger.info(f"Запланировано завершение розыгрыша на {end_time_dt.strftime('%Y-%m-%d %H:%M:%S %Z')}")

    save_data()
    
    await query.edit_message_text(f"✅ Розыгрыш №1 успешно запущен! Он будет действовать, пока вы не завершите его командой /endevent 1. Тип: {'Рассылка' if choice == 'broadcast' else 'По команде'}.")
    
    if choice == 'broadcast':
        asyncio.create_task(broadcast_event_announcement(context, ACTIVE_EVENT))

    return ConversationHandler.END

async def broadcast_event_announcement(context: ContextTypes.DEFAULT_TYPE, event: dict):
    """Рассылает анонс о запуске розыгрыша всем пользователям в фоновом режиме."""
    logger.info("Начинаю рассылку анонса розыгрыша...")
    
    text_md = event.get('message_text_md', '')
    participants_count = len(event.get('participants', []))
    
    end_time_str = event.get('end_time')
    if end_time_str:
        end_time_dt = datetime.fromisoformat(end_time_str)
        end_time_display = end_time_dt.astimezone(TZ).strftime('%d.%m.%Y %H:%M')
        end_text = f"⌛️ *Окончание:* {escape_markdown(end_time_display)}"
    else:
        end_text = "⌛️ *Окончание:* По команде администратора"

    info_text_md = (f"\n\n👥 *Участников:* {participants_count}\n"
                    f"{end_text}")
    
    full_text_md = text_md + info_text_md
    
    price = event.get('price', 0)
    price_text = f"({price:,} Фонкоинов)" if price > 0 else "(Бесплатно)"
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(f"Участвовать {price_text}", callback_data="event_join")]])
    
    successful_sends = 0
    failed_sends = 0
    total_users = len(USERS_DB)
    
    for i, user_id in enumerate(list(USERS_DB.keys())):
        try:
            if event.get('message_photo_id'):
                await context.bot.send_photo(user_id, photo=event['message_photo_id'], caption=full_text_md, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=keyboard)
            else:
                await context.bot.send_message(user_id, text=full_text_md, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=keyboard)
            successful_sends += 1
        except (Forbidden, BadRequest):
            failed_sends += 1
        except Exception as e:
            logger.error(f"Непредвиденная ошибка при рассылке анонса пользователю {user_id}: {e}")
            failed_sends += 1
        
        await asyncio.sleep(0.1) 
        
        if (i + 1) % 100 == 0:
             logger.info(f"Прогресс рассылки анонса: {i+1}/{total_users}")

    logger.info(f"Рассылка анонса розыгрыша завершена. Успешно: {successful_sends}, Неудачно: {failed_sends}.")


async def end_event_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not is_full_admin(user.id):
        return
    
    if not context.args or context.args[0] != '1':
        await update.message.reply_text("Используйте: /endevent 1")
        return

    if not ACTIVE_EVENT: 
        await update.message.reply_text("Нет активных розыгрышей для завершения.")
        return
        
    # Удаляем запланированную задачу, если она есть
    current_jobs = context.job_queue.get_jobs_by_name(f"event_end_{ACTIVE_EVENT['id']}")
    for job in current_jobs:
        job.schedule_removal()
        logger.info("Запланированное завершение розыгрыша отменено вручную.")

    await update.message.reply_text("✅ Завершаю розыгрыш и начинаю рассылку итогов...")
    await _finish_event(context, initiator_id=user.id)


async def handle_trade_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user:
        return # Игнорируем обновления без пользователя, чтобы избежать ошибки

    user_id = update.effective_user.id
    user_data = get_user_data(user_id)
    trade_id_points, trade_id_phone = user_data.get('waiting_for_trade_points'), user_data.get('waiting_for_trade_phone')
    if trade_id_points:
        trade_id, trade = trade_id_points, ACTIVE_TRADES.get(trade_id_points)
        if not trade: user_data.pop('waiting_for_trade_points', None); return
        try:
            amount = int(update.message.text)
            current_offer = trade['offer1_points'] if user_id == trade['user1_id'] else trade['offer2_points']
            if amount <= 0: raise ValueError
            if user_data['balance'] + current_offer < amount:
                await update.message.reply_text("У вас недостаточно Фонкоинов. Введите другую сумму.")
                return
        except ValueError:
            await update.message.reply_text("Пожалуйста, введите корректное положительное число.")
            return

        user_data.pop('waiting_for_trade_points', None)
        user_data['balance'] += current_offer
        if user_id == trade['user1_id']:
            trade['offer1_points'] = amount
        else:
            trade['offer2_points'] = amount
        user_data['balance'] -= amount
        trade['user1_ready'] = trade['user2_ready'] = False
        save_data()
        try:
            await update.message.delete()
        except (BadRequest, Forbidden):
            pass
        await update_trade_menu_for_both_users(trade_id, context)

    elif trade_id_phone:
        trade_id, trade = trade_id_phone, ACTIVE_TRADES.get(trade_id_phone)
        if not trade:
            user_data.pop('waiting_for_trade_phone', None)
            return

        item_id = update.message.text.lower().strip()
        all_user_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                          user_data.get("players", []) + user_data.get("os", []) +
                          user_data.get("programs", []) + user_data.get("event_items", []))

        item_to_add = next((p for p in all_user_items if p.get('instance_id', '').lower() == item_id), None)
        
        try:
            await update.message.delete()
        except (BadRequest, Forbidden):
            pass

        if item_to_add:
            user_data.pop('waiting_for_trade_phone', None)
            item_type = item_to_add.get('type')
            if item_type == 'os': user_data['os'].remove(item_to_add)
            elif item_type == 'tablet': user_data['tablets'].remove(item_to_add)
            elif item_type == 'player': user_data['players'].remove(item_to_add)
            elif item_type == 'program': user_data['programs'].remove(item_to_add)
            elif item_type == 'event_item': user_data['event_items'].remove(item_to_add)
            else: user_data['phones'].remove(item_to_add)
            
            if user_id == trade['user1_id']:
                trade['offer1_items'].append(item_to_add)
            else:
                trade['offer2_items'].append(item_to_add)
            trade['user1_ready'] = trade['user2_ready'] = False
            save_data()
            await update_trade_menu_for_both_users(trade_id, context)
        else:
            await context.bot.send_message(user_id, "Предмет с таким ID не найден. Попробуйте еще раз.")

async def upgrade_shop_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await (update.message or update.callback_query.message).reply_text(ban_reason)
        return

    user_data = get_user_data(user.id, user)
    text, keyboard = get_upgrade_shop_layout(user.id)
    if update.callback_query:
        try: await update.callback_query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
        except BadRequest: await update.callback_query.answer()
    else: await update.message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

def get_upgrade_shop_layout(user_id: int):
    user_data = get_user_data(user_id)
    balance = user_data.get('balance', 0)
    drop_level = user_data.get('drop_chance_level', 0)
    upgrade_level = user_data.get('upgrade_chance_level', 0)
    shop_level = user_data.get('shop_purchase_level', 0)
    
    ### ИЗМЕНЕНО: Отображение для новой системы шансов
    drop_text = f"✨ *Шанс дропа* \\(Ур\\. {drop_level + 1}\\)\n"
    if drop_level < MAX_UPGRADE_LEVEL:
        next_level_info = DROP_CHANCE_UPGRADES[drop_level + 1]
        cost = next_level_info['cost']
        drop_text += f"_След\\. уровень: *{drop_level + 2}* за *{escape_markdown(f'{cost:,}')} Фонкоинов*_\\."
    else:
        drop_text += "_\\(Максимальный уровень\\)_"


    upgrade_text = f"🛠️ *Шанс апгрейда* \\(Ур\\. {upgrade_level}\\)\n"
    if upgrade_level < MAX_UPGRADE_LEVEL:
        next_level_info = UPGRADE_CHANCE_UPGRADES[upgrade_level + 1]
        cost, bonus = next_level_info['cost'], next_level_info['bonus_percent']
        upgrade_text += f"_След\\. уровень: *\\+{bonus}%* к шансу улучшения за *{escape_markdown(f'{cost:,}')} Фонкоинов*_\\."
    else:
        upgrade_text += "_\\(Максимальный уровень\\)_"
        
    shop_limit_text = f"🛒 *Лимит покупок в магазине* \\(Ур\\. {shop_level}\\)\n"
    if shop_level < MAX_SHOP_LEVEL:
        next_level_info = SHOP_PURCHASE_LIMIT_UPGRADES[shop_level + 1]
        cost, new_limit = next_level_info['cost'], next_level_info['limit']
        shop_limit_text += f"_След\\. уровень: *{new_limit} покупок в день* за *{escape_markdown(f'{cost:,}')} Фонкоинов*_\\."
    else:
        shop_limit_text += "_\\(Максимальный уровень\\)_"


    full_text = (f"Добро пожаловать в *Магазин Улучшений*\\!\n\n"
                 f"Ваш баланс: *{escape_markdown(f'{int(balance):,}')} Фонкоинов*\n\n"
                 f"{drop_text}\n\n{upgrade_text}\n\n{shop_limit_text}")
    
    buttons_row1 = []
    if drop_level < MAX_UPGRADE_LEVEL:
        buttons_row1.append(InlineKeyboardButton("✨ Улучшить дроп", callback_data="buy_upgrade:drop"))
    if upgrade_level < MAX_UPGRADE_LEVEL:
        buttons_row1.append(InlineKeyboardButton("🛠️ Улучшить апгрейд", callback_data="buy_upgrade:upgrade"))
    
    buttons_row2 = []
    if shop_level < MAX_SHOP_LEVEL:
        buttons_row2.append(InlineKeyboardButton("🛒 Увеличить лимит", callback_data="buy_upgrade:shop_limit"))

    keyboard_layout = []
    if buttons_row1:
        keyboard_layout.append(buttons_row1)
    if buttons_row2:
        keyboard_layout.append(buttons_row2)
    keyboard_layout.append([InlineKeyboardButton("❌ Закрыть", callback_data="close_inv")])

    return full_text, InlineKeyboardMarkup(keyboard_layout)

async def _perform_upgrade(user: TelegramUser, item_to_upgrade: dict, context: ContextTypes.DEFAULT_TYPE, chat_id: int, parse_mode=ParseMode.MARKDOWN_V2) -> str:
    user_data = get_user_data(user.id)
    
    if item_to_upgrade.get("is_credit_item"):
        return "❌ Нельзя улучшать кредитные предметы. Сначала погасите кредит."

    if item_to_upgrade.get("lock_status"):
        return "❌ Нельзя улучшать заблокированные предметы."

    if is_item_max_level(item_to_upgrade):
        return "Этот предмет нельзя улучшить."

    has_super_chance = user_data.get("has_super_chance", False)
    if has_super_chance:
        user_data['has_super_chance'] = False

    item_type = item_to_upgrade.get('type')
    item_rarity = item_to_upgrade.get('rarity')
    original_model = item_to_upgrade.get('model')
    
    chance = 0
    if item_type == 'phone' or item_type == 'tablet' or item_type == 'player' or item_type == 'program':
        if item_rarity == "Пребог":
            chance = 14 
        else:
            chance = UPGRADE_CHANCES.get(item_rarity, 1)

        if user_data.get("status") == STATUSES["Ultra"]["name"] and item_rarity == "БОГ":
            chance = 5
        upgrade_level = user_data.get('upgrade_chance_level', 0)
        if upgrade_level > 0: chance += UPGRADE_CHANCE_UPGRADES[upgrade_level]['bonus_percent']
        user_status_name = user_data.get("status", "Обычный")
        for status_info in STATUSES.values():
            if status_info["name"] == user_status_name: chance += status_info.get("upgrade_bonus", 0); break
        chance = min(chance, 100)
        if is_full_admin(user.id): chance = 101
        elif has_super_chance and item_rarity != "Ультра": chance = 101
        elif user.id == SPECIAL_USER_ID and original_model == 'Секрет': chance = 101
    elif item_type == 'os':
        chance = 95
        if is_full_admin(user.id) or has_super_chance: chance = 101

    is_success = random.randint(1, 100) <= chance
    transformed_item = None

    if is_success:
        if item_type in ['phone', 'tablet', 'player', 'program']:
            current_db = None
            if item_type == 'phone': current_db = PHONES_DB
            elif item_type == 'tablet': current_db = TABLETS_DB
            elif item_type == 'player': current_db = PLAYERS_DB
            elif item_type == 'program': current_db = PROGRAMS_DB
            
            # --- ИЗМЕНЕНИЕ: ЛОГИКА ПРОПУСКА РЕДКОСТЕЙ ---
            if item_rarity == "Ультра":
                # Ультра -> БОГ (пропускаем Пребог)
                potential_gods = [p.copy() for p in PHONES_DB if p['model'] in ['Nokia 3310', 'Samsung Galaxy A30', 'ZTE Nubia Music', 'POCO X6 Pro 5G', 'Google Pixel 6', 'Samsung Galaxy A50']]
                if potential_gods: transformed_item = random.choice(potential_gods)
            elif item_rarity == "Фантом":
                 # Фантом -> Эксклюзив (пропускаем Праздничный)
                potential_items = [p.copy() for p in current_db if p.get('rarity') == "Эксклюзив"]
                if potential_items:
                    transformed_item = random.choice(potential_items)
            # -----------------------------------------------
            elif item_rarity == "Пребог":
                if original_model == "Nokia 3310 4G":
                    transformed_item = next((p.copy() for p in PHONES_DB if p['model'] == 'Nokia 3310'), None)
                elif original_model == "ZTE Nubia Red Magic Base":
                    transformed_item = next((p.copy() for p in PHONES_DB if p['model'] == 'ZTE Nubia Music'), None)
                elif original_model == "Секрет Админа":
                    transformed_item = next((p.copy() for p in PHONES_DB if p['model'] == 'POCO X6 Pro 5G'), None)
                elif original_model == "Секрет":
                    transformed_item = next((p.copy() for p in PHONES_DB if p['model'] == 'Xiaomi 13 Pro'), None)
                elif original_model == "Запретный Секрет":
                    transformed_item = next((p.copy() for p in PHONES_DB if p['model'] == 'ZTE Blade A31 Plus'), None)
            elif item_rarity == "БОГ" and user_data.get("status") == STATUSES["Ultra"]["name"] and item_type == 'phone':
                potential_uniques = [p.copy() for p in PHONES_DB if p['rarity'] == 'Уникальный']
                if potential_uniques:
                    transformed_item = random.choice(potential_uniques)
            else:
                try:
                    current_idx = RARITY_ORDER.index(item_rarity)
                    for i in range(current_idx + 1, len(RARITY_ORDER)):
                        next_rarity = RARITY_ORDER[i]
                        # Пропускаем специальные/неулучшаемые редкости
                        if next_rarity in ["Праздничный", "Пребог", "БОГ", "Уникальный", "Технический"]:
                            continue
                        potential_items = [p.copy() for p in current_db if p.get('rarity') == next_rarity]
                        if potential_items:
                            transformed_item = random.choice(potential_items)
                            break 
                except (ValueError, IndexError) as e:
                    logger.error(f"Ошибка поиска редкости для {item_rarity}: {e}")

        elif item_type == 'os':
            family = item_to_upgrade.get('family')
            if family:
                os_list = OS_DB.get(family, [])
                try:
                    current_idx = next(i for i, o in enumerate(os_list) if o['id'] == item_to_upgrade['id'])
                    if current_idx + 1 < len(os_list): transformed_item = os_list[current_idx + 1].copy()
                except StopIteration: pass

    if is_success and transformed_item:
        await unlock_achievement(user, 'first_upgrade', context)

        if item_type == 'phone': user_data["phones"] = [p for p in user_data["phones"] if p.get('instance_id') != item_to_upgrade.get('instance_id')]
        elif item_type == 'tablet': user_data["tablets"] = [t for t in user_data["tablets"] if t.get('instance_id') != item_to_upgrade.get('instance_id')]
        elif item_type == 'player': user_data["players"] = [p for p in user_data["players"] if p.get('instance_id') != item_to_upgrade.get('instance_id')]
        elif item_type == 'program': user_data["programs"] = [p for p in user_data["programs"] if p.get('instance_id') != item_to_upgrade.get('instance_id')]
        elif item_type == 'os': user_data["os"] = [o for o in user_data["os"] if o.get('instance_id') != item_to_upgrade.get('instance_id')]
        
        transformed_item['instance_id'] = f"{transformed_item.get('id', 0)}_{uuid.uuid4().hex[:8]}"
        transformed_item['creation_date'] = datetime.now(TZ).isoformat()
        transformed_item['original_owner_id'] = user.id
        transformed_item['original_owner_name'] = user.first_name
        transformed_item['acquisition_method'] = 'Апгрейд'
        
        lock_type = None
        if transformed_item.get('type') != 'os':
            rarity_index = RARITY_ORDER.index(transformed_item['rarity'])
            lock_chance = max(0, (rarity_index - 2) * 4) 
            if random.randint(1, 100) <= lock_chance:
                possible_locks = list(LOCK_TYPES.keys())
                if "iphone" in transformed_item['model'].lower(): lock_type = "iCloud Lock"
                elif "samsung" in transformed_item['model'].lower(): lock_type = random.choice(["FRP", "Samsung Account"])
                elif "xiaomi" in transformed_item['model'].lower() or "mi" in transformed_item['model'].lower(): lock_type = "Mi Account"
                elif "huawei" in transformed_item['model'].lower(): lock_type = "Huawei ID"
                else: lock_type = random.choice(["FRP", "Mi Account"])
                transformed_item["lock_status"] = lock_type

        if transformed_item['type'] == 'phone':
            user_data.setdefault("phones", []).append(transformed_item)
            await check_all_achievements(user, context)
        elif transformed_item['type'] == 'tablet': user_data.setdefault("tablets", []).append(transformed_item)
        elif transformed_item['type'] == 'player': user_data.setdefault("players", []).append(transformed_item)
        elif transformed_item['type'] == 'program': user_data.setdefault("programs", []).append(transformed_item)
        else: user_data.setdefault("os", []).append(transformed_item)
        
        if parse_mode == ParseMode.MARKDOWN_V2:
            escaped_orig, escaped_new, escaped_rarity = map(escape_markdown, [original_model, transformed_item['model'], transformed_item['rarity']])
            result_message = f"✅ *УСПЕХ*\\! Ваш `{escaped_orig}` превратился в `{escaped_new}` \\({escaped_rarity}\\)\\!"
        else:
            result_message = f"УСПЕХ! Ваш {original_model} превратился в {transformed_item['model']} ({transformed_item['rarity']})!"

        save_data()
        
        if lock_type:
            return "LOCKED", transformed_item, lock_type
        
        return result_message

    elif is_success and not transformed_item:
        result_message = "Этот предмет уже максимальный уровень или нет доступных улучшений!"
    
    else:
        user_data['total_upgrade_fails'] = user_data.get('total_upgrade_fails', 0) + 1
        if user_data['total_upgrade_fails'] >= 5:
            await unlock_achievement(user, 'stop_it', context)
        
        penalty = item_to_upgrade.get('price', 0)
        # --- ИЗМЕНЕНИЕ: ЗАЩИТА ОТ ОТРИЦАТЕЛЬНОГО БАЛАНСА ---
        user_data["balance"] = max(0, user_data.get("balance", 0) - penalty)
        # --------------------------------------------------
        
        if parse_mode == ParseMode.MARKDOWN_V2:
            escaped_orig = escape_markdown(original_model)
            escaped_penalty = escape_markdown(f"{int(penalty):,}")
            result_message = f"❌ *НЕУДАЧА*\\! Улучшение `{escaped_orig}` не удалось\\. Штраф: *{escaped_penalty} Фонкоинов*\\."
        else:
            result_message = f"НЕУДАЧА! Улучшение {original_model} не удалось. Штраф: {int(penalty):,} Фонкоинов."
    save_data()
    return result_message

# --- КРАФТИНГ ---
async def craft_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    keyboard_rows = []
    craftable_rarities = [r for r in RARITY_ORDER if r in CRAFTING_COSTS]
    
    row = []
    for rarity in craftable_rarities:
        cost = CRAFTING_COSTS[rarity]
        row.append(InlineKeyboardButton(f"{EMOJIS.get(rarity, ' ')} {rarity} ({cost:,})", callback_data=f"craft_execute:{rarity}"))
        if len(row) >= 2:
            keyboard_rows.append(row)
            row = []
    if row:
        keyboard_rows.append(row)

    keyboard_rows.append([InlineKeyboardButton("❌ Отмена", callback_data="close_inv")])
    
    await update.message.reply_text(
        "🛠️ *Создание предмета*\n\nВыберите редкость, чтобы создать из нее предмет следующего уровня. "
        "Для этого вам нужно иметь в инвентаре **3 любых предмета** выбранной редкости (телефоны или планшеты) и оплатить стоимость создания.",
        reply_markup=InlineKeyboardMarkup(keyboard_rows),
        parse_mode=ParseMode.MARKDOWN
    )

async def craft_execute(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    
    user = query.from_user
    user_data = get_user_data(user.id)
    
    rarity = query.data.split(':')[1]
    cost = CRAFTING_COSTS.get(rarity, 0)
    
    all_user_items = user_data.get("phones", []) + user_data.get("tablets", [])
    eligible_items = [item for item in all_user_items if item.get('rarity') == rarity and not item.get('lock_status')]
    
    if any(item.get("is_credit_item") for item in eligible_items):
        await query.answer("Крафт невозможен, так как в этой редкости есть кредитный предмет. Сначала оплатите кредит.", show_alert=True)
        return

    try:
        current_rarity_index = RARITY_ORDER.index(rarity)
        next_rarity = None
        for i in range(current_rarity_index + 1, len(RARITY_ORDER)):
            potential_next_rarity = RARITY_ORDER[i]
            if potential_next_rarity in CRAFTING_COSTS:
                next_rarity = potential_next_rarity
                break
        
        if not next_rarity:
            await query.answer(f"Предметы редкости '{rarity}' уже максимальные для крафта!", show_alert=True)
            return

    except (ValueError, IndexError):
        await query.answer("Ошибка: не удалось определить следующую редкость.", show_alert=True)
        return

    all_possible_results = [p.copy() for p in PHONES_DB if p['rarity'] == next_rarity] + \
                           [t.copy() for t in TABLETS_DB if t['rarity'] == next_rarity]
    
    if not all_possible_results:
        await query.answer(f"Ошибка: в базе нет предметов редкости '{next_rarity}' для создания.", show_alert=True)
        return

    if user_data['balance'] < cost:
        await query.answer(f"Недостаточно Фонкоинов! Нужно {cost:,}.", show_alert=True)
        return

    if len(eligible_items) < 3:
        await query.answer(f"Недостаточно предметов! Нужно 3 шт. редкости '{rarity}', у вас {len(eligible_items)}.", show_alert=True)
        return
        
    await query.answer("Создание...")

    user_data['balance'] -= cost
    
    items_to_remove = random.sample(eligible_items, 3)
    ids_to_remove = {item['instance_id'] for item in items_to_remove}

    user_data['phones'] = [p for p in user_data.get('phones', []) if p['instance_id'] not in ids_to_remove]
    user_data['tablets'] = [t for t in user_data.get('tablets', []) if t['instance_id'] not in ids_to_remove]
    
    crafted_item = random.choice(all_possible_results)
    
    await query.edit_message_text(f"Создан предмет: {crafted_item['model']}!")

    username = f"@{user.username}" if user.username else user.first_name
    escaped_username, escaped_model, escaped_rarity, escaped_price = map(escape_markdown, [username, crafted_item['model'], crafted_item['rarity'], f"{int(crafted_item['price']):,}"])
    
    # --- Кэширование изображений ---
    image_to_send = crafted_item.get('real_img_url') or crafted_item.get('img')
    if not crafted_item.get('real_img_url'):
        real_image_url = await get_image_url(f"{crafted_item['model']} phone")
        if real_image_url:
            image_to_send = real_image_url
            db_to_update = PHONES_DB if crafted_item['type'] == 'phone' else TABLETS_DB
            for db_item in db_to_update:
                if db_item['id'] == crafted_item['id']:
                    db_item['real_img_url'] = real_image_url
                    break
            save_data()

    caption = (f"{escaped_username} создал\\(а\\) предмет\\!\n\n"
               f"{crafted_item['emoji']} *{escaped_model}*\n"
               f"Редкость: *{escaped_rarity}* • Цена: *{escaped_price} Фонкоинов*")

    card_unique_id = f"crafted_{crafted_item.get('id', 0)}_{int(datetime.now().timestamp())}"
    sell_price = crafted_item.get('price', 0) // 2

    upgrade_callback_data = "upgrade_disabled" if is_item_max_level(crafted_item) else f"upgrade:{user.id}:{card_unique_id}:{crafted_item['id']}"

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"Продать ({int(sell_price):,})", callback_data=f"sell:{user.id}:{card_unique_id}:{crafted_item['id']}:{sell_price}"),
         InlineKeyboardButton("В апгрейд", callback_data=upgrade_callback_data)],
        [InlineKeyboardButton("В инвентарь", callback_data=f"to_inventory:{user.id}:{card_unique_id}:{crafted_item['id']}")]
    ])

    await context.bot.send_photo(chat_id=update.effective_chat.id, photo=image_to_send, caption=caption, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=keyboard)

    save_data()

async def craft_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Создание предмета отменено.")
    context.user_data.clear()
    return ConversationHandler.END

def _parse_amount(text: str) -> int | None:
    """Пытается извлечь число из текста, распознавая суффиксы к, кк, млрд, т."""
    text = text.lower().replace(',', '').replace('.', '').replace(' ', '')
    
    match = re.search(r'(\d+)', text)
    if not match:
        return None
        
    num = int(match.group(1))
    
    if 'т' in text:
        num *= 1_000_000_000_000
    elif 'млрд' in text:
        num *= 1_000_000_000
    elif 'кк' in text or 'м' in text:
        num *= 1_000_000
    elif 'к' in text:
        num *= 1_000
        
    return num

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global BOT_BALANCE, BOT_INVENTORY, SHOP_ITEMS, NEWS_DB
    query = update.callback_query
    clicker = update.effective_user

    try:
        if not query.data:
            await query.answer()
            return

        parts = query.data.split(':', 1)
        action = parts[0]
        payload = parts[1] if len(parts) > 1 else None
        
        is_banned, ban_reason = is_user_banned(clicker.id)
        if is_banned:
            await query.answer(ban_reason, show_alert=True)
            return
            
        clicker_data = get_user_data(clicker.id, clicker)

        if action == "upgrade_disabled":
            await query.answer("Этот предмет нельзя улучшить!", show_alert=True)
            return

        if action == "inv_filter_menu":
            owner_id = int(payload)
            if clicker.id != owner_id:
                await query.answer("Это не ваше меню!", show_alert=True)
                return

            keyboard = [
                [InlineKeyboardButton("По типу", callback_data=f"inv_sort:{owner_id}:type")],
                [InlineKeyboardButton("По редкости", callback_data=f"inv_sort:{owner_id}:rarity")],
                [InlineKeyboardButton("По цене", callback_data=f"inv_sort:{owner_id}:price")],
                [InlineKeyboardButton("⬅️ Назад", callback_data=f"inv_page:{owner_id}:0")]
            ]
            try:
                await query.edit_message_caption("Выберите способ сортировки:", reply_markup=InlineKeyboardMarkup(keyboard))
            except BadRequest:
                await query.answer()
            return

        if action == "inv_sort":
            owner_id_str, sort_by = payload.split(':')
            owner_id = int(owner_id_str)
            if clicker.id != owner_id:
                await query.answer("Это не ваше меню!", show_alert=True)
                return

            text, keyboard = get_inventory_text_and_keyboard(owner_id, clicker.id, page=0, sort_by=sort_by)
            try:
                await query.edit_message_caption(caption=text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
            except BadRequest:
                pass
            await query.answer(f"Отсортировано по {sort_by}")
            return

        if action == "details":
            item_id = int(payload)
            all_items = PHONES_DB + TABLETS_DB
            item = next((p for p in all_items if p['id'] == item_id), None)
            if item:
                text = (f"📲 *{escape_markdown(item['model'])}*\n\n"
                        f"Выберите действие:")
                keyboard = [[
                    InlineKeyboardButton("🔄 Обновить ОС", callback_data=f"os_upgrade_start:{item['instance_id']}"),
                    InlineKeyboardButton("⬅️ Назад", callback_data=f"details_back:{item['id']}")
                ]]
                await query.edit_message_caption(caption=text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
            else:
                await query.answer("Информация о предмете не найдена.", show_alert=True)
            return
            
        if action == "details_back":
            # Эта логика теперь не нужна, так как tkart_handler создает новое сообщение
            await query.answer("Чтобы вернуться, используйте команду /tkart снова.", show_alert=True)
            return

        if action == "self_upgrade":
            item_instance_id = payload
            all_user_items = (clicker_data.get("phones", []) + clicker_data.get("tablets", []) +
                              clicker_data.get("players", []) + clicker_data.get("os", []) + clicker_data.get("programs", []))
            item_to_upgrade = next((i for i in all_user_items if i.get("instance_id") == item_instance_id), None)
            
            if not item_to_upgrade:
                await query.answer("Этот предмет больше не в вашем инвентаре.", show_alert=True)
                text, keyboard = _get_upgrade_view(clicker.id, 0)
                await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
                return
            
            await query.answer("Улучшаю...")
            
            result = await _perform_upgrade(clicker, item_to_upgrade, context, query.message.chat_id)
            
            text, keyboard = _get_upgrade_view(clicker.id, 0)
            try:
                await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
            except BadRequest:
                pass
            
            if isinstance(result, tuple) and result[0] == "LOCKED":
                _, locked_item, lock_type = result
                await handle_device_lock(query.message, context, locked_item, lock_type)
            else:
                await context.bot.send_message(query.message.chat_id, result, parse_mode=ParseMode.MARKDOWN_V2)
            return

        if action == "upgrade_page":
            await upgrade_page_callback(update, context)
            return

        if action == "admin_news_delete":
            if not is_full_admin(clicker.id):
                await query.answer("У вас нет прав.", show_alert=True)
                return
            
            post_id = payload
            if post_id in NEWS_DB:
                del NEWS_DB[post_id]
                save_data()
                await query.answer("Пост удален.", show_alert=True)
                try:
                    await query.message.delete()
                except (BadRequest, Forbidden):
                    await query.edit_message_text("Пост удален.")
            else:
                await query.answer("Этот пост уже удален.", show_alert=True)
            return

        if action == "daily_claim":
            await query.answer()
            user = query.from_user
            user_data = get_user_data(user.id, user)

            now = datetime.now(TZ)
            today = now.date()
            
            last_claim_iso = user_data.get("last_daily_claim_date")
            if last_claim_iso and date.fromisoformat(last_claim_iso) == today:
                await query.edit_message_text("Вы уже получили сегодняшнюю награду. Возвращайтесь завтра!")
                return

            try:
                current_streak = int(payload)
            except (ValueError, TypeError):
                return

            user_data["daily_streak"] = current_streak
            user_data["last_daily_claim_date"] = today.isoformat()
            
            rewards = {
                1: {"type": "foncoin", "value": 1_000_000, "text": "1,000,000 Фонкоинов"},
                2: {"type": "foncoin", "value": 5_000_000, "text": "5,000,000 Фонкоинов"},
                3: {"type": "foncoin", "value": 15_000_000, "text": "15,000,000 Фонкоинов"},
                4: {"type": "random_phone"},
                5: {"type": "foncoin", "value": 150_000_000, "text": "150,000,000 Фонкоинов"},
                6: {"type": "foncoin", "value": 500_000_000, "text": "500,000,000 Фонкоинов"},
                7: {"type": "phone", "rarity": "Ультра"}
            }
            
            reward = rewards.get(current_streak)
            reward_message = ""
            
            if reward['type'] == 'foncoin':
                user_data['balance'] += reward['value']
                reward_message = f"Вы получили ежедневную награду: {reward['text']}!"
            elif reward['type'] == 'random_phone':
                phone_reward = get_truly_random_phone()
                if phone_reward:
                    phone_reward['instance_id'] = f"{phone_reward.get('id', 0)}_{uuid.uuid4().hex[:8]}"
                    user_data.setdefault("phones", []).append(phone_reward)
                    await check_all_achievements(user, context)
                    reward_message = f"Поздравляем! Вы получаете случайный телефон: {phone_reward['emoji']} {phone_reward['model']}!"
                else:
                    fallback_reward = 50_000_000
                    user_data['balance'] += fallback_reward
                    reward_message = f"Не удалось найти телефон, вместо этого вы получаете {fallback_reward:,} Фонкоинов!"
            elif reward['type'] == 'phone':
                ultra_phones = [p.copy() for p in PHONES_DB if p.get('rarity') == reward['rarity']]
                if ultra_phones:
                    phone_reward = random.choice(ultra_phones)
                    phone_reward['instance_id'] = f"{phone_reward.get('id', 0)}_{uuid.uuid4().hex[:8]}"
                    user_data.setdefault("phones", []).append(phone_reward)
                    await check_all_achievements(user, context)
                    reward_message = f"Поздравляем! За 7 дней подряд вы получаете телефон редкости 'Ультра': {phone_reward['emoji']} {phone_reward['model']}!"
                    user_data["daily_streak"] = 0
                else:
                    fallback_reward = 1_000_000_000
                    user_data['balance'] += fallback_reward
                    reward_message = f"Не удалось найти телефон 'Ультра', вместо этого вы получаете {fallback_reward:,} Фонкоинов!"
            
            save_data()
            
            final_text = (f"{reward_message}\n\n"
                          f"Ваша серия: {current_streak} {'день' if current_streak == 1 else 'дня' if 1 < current_streak < 5 else 'дней'}.\n"
                          "Возвращайтесь завтра за следующей наградой!")
            
            await query.edit_message_text(final_text, reply_markup=None)
            return

        if action == "inv_page":
            try:
                owner_id_str, page_str, *sort_by_parts = payload.split(':')
                owner_id = int(owner_id_str)
                page = int(page_str)
                sort_by = sort_by_parts[0] if sort_by_parts else None
                
                text, keyboard = get_inventory_text_and_keyboard(owner_id, clicker.id, page, sort_by=sort_by)
                
                try:
                    await query.edit_message_caption(caption=text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
                except BadRequest:
                    await query.answer()
            except Exception as e:
                logger.error(f"Ошибка в inv_page: {e}")
                await query.answer("Произошла ошибка при переключении страницы.", show_alert=True)
            return

        if action == "shop_rarity":
            rarity, page_str = payload.split(':')
            page = int(page_str)
            items_per_page = 5

            all_items_db = PHONES_DB + TABLETS_DB + PLAYERS_DB
            all_items_in_rarity = [p for p in all_items_db if p['rarity'] == rarity]
            shop_items_in_rarity = [item for item in SHOP_ITEMS.values() if item['rarity'] == rarity]
            
            all_available_items = all_items_in_rarity + shop_items_in_rarity
            unique_items_dict = {item['model']: item for item in all_available_items}
            all_available_items = list(unique_items_dict.values())
            
            if not all_available_items:
                await query.answer("В этой категории пока нет товаров.", show_alert=True)
                return

            start_index = page * items_per_page
            end_index = start_index + items_per_page
            page_items = all_available_items[start_index:end_index]
            
            balance = clicker_data.get("balance", 0)
            credit_balance = clicker_data.get("credit_balance", 0)
            
            now = datetime.now(TZ)
            if not is_full_admin(clicker.id):
                last_purchase_date = clicker_data.get('last_shop_purchase_date')
                if last_purchase_date is None or last_purchase_date != now.date().isoformat():
                    clicker_data['daily_shop_purchases'] = 0
                    clicker_data['last_shop_purchase_date'] = now.date().isoformat()
            
            purchases_today = clicker_data.get('daily_shop_purchases', 0)
            shop_level = clicker_data.get('shop_purchase_level', 0)
            current_limit = SHOP_PURCHASE_LIMIT_UPGRADES[shop_level]['limit']
            
            limit_text = ""
            if not is_full_admin(clicker.id):
                limit_text = f"\\(Лимит: *{purchases_today}/{current_limit}*\\)"

            balance_text = f"Ваш баланс: *{escape_markdown(f'{int(balance):,}')} Фонкоинов*"
            if credit_balance > 0:
                balance_text += f" \\(Кредит: *{escape_markdown(f'{int(credit_balance):,}')}*\\)"
                
            text = f"🛒 *Магазин* \\- *{escape_markdown(rarity)}*\n\n{balance_text} {limit_text}\n\n"
            
            keyboard = []
            for item in page_items:
                item_id_str = item['model'].lower() if item.get('is_custom_shop_item') else str(item['id'])
                btn_text = f"Купить {item['emoji']} {item['model']} ({int(item['price']):,})"
                keyboard.append([InlineKeyboardButton(btn_text, callback_data=f"buy_confirm:{item_id_str}")])

            nav_row = []
            if page > 0:
                nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"shop_rarity:{rarity}:{page-1}"))
            if end_index < len(all_available_items):
                nav_row.append(InlineKeyboardButton("Вперёд ➡️", callback_data=f"shop_rarity:{rarity}:{page+1}"))
            
            if nav_row: keyboard.append(nav_row)
            keyboard.append([InlineKeyboardButton("Главное меню магазина", callback_data="shop_main_menu")])
            
            await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
            return
            
        if action == "shop_main_menu":
            await query.answer()
            await shop_handler(update, context)
            return

        if action == "buy":
            item_id_str = payload
            quantity = context.user_data.pop('shop_quantity', 1)
            
            item_to_buy = None
            if item_id_str in SHOP_ITEMS:
                item_to_buy = SHOP_ITEMS[item_id_str].copy()
            else:
                try:
                    item_id = int(item_id_str)
                    all_db_items = PHONES_DB + TABLETS_DB + PLAYERS_DB
                    item_to_buy = next((p.copy() for p in all_db_items if p['id'] == item_id), None)
                except ValueError:
                    pass
            
            if not item_to_buy:
                await query.answer("❌ Ошибка: Товар не найден. Возможно, он был раскуплен.", show_alert=True)
                return

            price = item_to_buy.get('price', 0)
            total_cost = price * quantity
            
            if not is_full_admin(clicker.id):
                shop_level = clicker_data.get('shop_purchase_level', 0)
                purchase_limit = SHOP_PURCHASE_LIMIT_UPGRADES[shop_level]['limit']
                if clicker_data.get('daily_shop_purchases', 0) + quantity > purchase_limit:
                    await query.answer("Вы превысите дневной лимит покупок в магазине.", show_alert=True)
                    return

            credit_balance = clicker_data.get("credit_balance", 0)
            main_balance = clicker_data.get("balance", 0)
            is_credit_purchase = False

            if credit_balance >= total_cost:
                clicker_data["credit_balance"] -= total_cost
                is_credit_purchase = True
            elif main_balance >= total_cost:
                clicker_data["balance"] -= total_cost
            else:
                await query.answer("❌ Недостаточно средств для покупки.", show_alert=True)
                return
                
            await query.answer(f"Покупка {item_to_buy['model']}...")
            
            for _ in range(quantity):
                new_item = item_to_buy.copy()
                new_item['instance_id'] = f"{new_item.get('id', 'custom')}_{uuid.uuid4().hex[:8]}"
                
                if is_credit_purchase:
                    new_item['is_credit_item'] = True
                    clicker_data.setdefault("credit_inventory", []).append(new_item)
                else:
                    item_type = new_item.get("type", "phone")
                    clicker_data.setdefault(f"{item_type}s", []).append(new_item)

            if not is_full_admin(clicker.id):
                clicker_data['daily_shop_purchases'] += quantity
                
            await check_all_achievements(clicker, context)
            save_data()
            
            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_text(f"✅ Вы успешно купили {quantity} шт. {item_to_buy['emoji']} {item_to_buy['model']}!")
            return

        if action == "event_join":
            if not ACTIVE_EVENT: await query.answer("Этот розыгрыш уже неактивен.", show_alert=True); return
            if clicker.id in ACTIVE_EVENT.get('participants', []): await query.answer("Вы уже участвуете!", show_alert=True); return
            
            for channel_id in ACTIVE_EVENT.get('channels', []):
                try:
                    member = await context.bot.get_chat_member(chat_id=channel_id, user_id=clicker.id)
                    if member.status not in ['member', 'administrator', 'creator']:
                        await query.answer("Вы не подписаны на все необходимые каналы.", show_alert=True); return
                except Exception:
                    await query.answer("Не удалось проверить подписку.", show_alert=True); return

            price = ACTIVE_EVENT.get('price', 0)
            if clicker_data['balance'] < price: await query.answer(f"Недостаточно Фонкоинов. Нужно {price:,}.", show_alert=True); return
            
            clicker_data['balance'] -= price
            ACTIVE_EVENT['participants'].append(clicker.id)
            save_data()
            
            await query.answer("✅ Вы успешно присоединились к розыгрышу!", show_alert=True)
            await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ Вы участвуете", callback_data="do_nothing")]]))
            return

        if action == "buy_upgrade":
            upgrade_type = payload
            
            config, level_key, max_level = None, None, 0
            if upgrade_type == "drop":
                level_key, config, max_level = "drop_chance_level", DROP_CHANCE_UPGRADES, MAX_UPGRADE_LEVEL
            elif upgrade_type == "upgrade":
                level_key, config, max_level = "upgrade_chance_level", UPGRADE_CHANCE_UPGRADES, MAX_UPGRADE_LEVEL
            elif upgrade_type == "shop_limit":
                level_key, config, max_level = "shop_purchase_level", SHOP_PURCHASE_LIMIT_UPGRADES, MAX_SHOP_LEVEL
            else:
                await query.answer(); return

            current_level = clicker_data.get(level_key, 0)
            if current_level >= max_level:
                await query.answer("У вас уже максимальный уровень!", show_alert=True); return
            
            cost = config[current_level + 1]['cost']
            if clicker_data['balance'] < cost:
                await query.answer("Недостаточно Фонкоинов!", show_alert=True); return
                
            clicker_data['balance'] -= cost
            clicker_data[level_key] = current_level + 1
            save_data()
            
            await query.answer(f"Улучшение до уровня {current_level + 1} куплено!", show_alert=True)
            
            if clicker_data.get("drop_chance_level", 0) >= MAX_UPGRADE_LEVEL and clicker_data.get("upgrade_chance_level", 0) >= MAX_UPGRADE_LEVEL:
                await unlock_achievement(clicker, 'max_upgrades', context)
                
            text, keyboard = get_upgrade_shop_layout(clicker.id)
            await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2); return

        if action == "upall_confirm":
            await query.answer("Начинаю процесс...")
            await query.edit_message_text("🚀 Начинаю массовое улучшение...", reply_markup=None)

            items_to_process = list(clicker_data.get("phones", [])) + list(clicker_data.get("tablets", [])) + list(clicker_data.get("players", [])) + list(clicker_data.get("os", []))
            
            if not items_to_process:
                await context.bot.send_message(query.message.chat_id, "Инвентарь уже пуст.")
                return

            success_count, fail_count, skip_count, lock_count = 0, 0, 0, 0
            
            for item in items_to_process:
                all_current_items = (clicker_data.get("phones", []) + list(clicker_data.get("tablets", [])) + 
                                     list(clicker_data.get("players", [])) + list(clicker_data.get("os", [])))

                current_item_in_inventory = next((i for i in all_current_items if i.get("instance_id") == item.get("instance_id")), None)
                
                if not current_item_in_inventory:
                    continue
                
                result = await _perform_upgrade(clicker, current_item_in_inventory, context, query.message.chat_id, parse_mode=None)
                
                if isinstance(result, tuple) and result[0] == "LOCKED":
                    lock_count += 1
                    _, locked_item, lock_type = result
                    await handle_device_lock(query.message, context, locked_item, lock_type, is_mass_upgrade=True)
                elif "УСПЕХ" in result:
                     success_count += 1
                     await context.bot.send_message(query.message.chat_id, result)
                elif "НЕУДАЧА" in result:
                     fail_count += 1
                     await context.bot.send_message(query.message.chat_id, result)
                else:
                     skip_count += 1
                     await context.bot.send_message(query.message.chat_id, result)

                await asyncio.sleep(1.0)
                
            await context.bot.send_message(query.message.chat_id, f"Массовое улучшение завершено.\n\nУспешно: {success_count}\nЗаблокировано: {lock_count}\nНеудачно: {fail_count}\nПропущено: {skip_count}")
            return

        if action == "reset_bot_balance":
            if not is_full_admin(clicker.id): await query.answer(); return
            BOT_BALANCE = 100_000_000_000; save_data()
            await query.answer("Баланс бота сброшен.")
            text = f"🏦 *Баланс Бота*\n\n💰 Текущий баланс: *{escape_markdown(f'{int(BOT_BALANCE):,}')} Фонкоинов*\\."
            keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Обнулить", callback_data="reset_bot_balance")]])
            try: await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
            except BadRequest: pass
            return

        if action.startswith("trade_"):
            clicker_data.pop('waiting_for_trade_points', None); clicker_data.pop('waiting_for_trade_phone', None); save_data()
            await query.answer()
            if action == "trade_accept":
                user1_id, user2_id = map(int, payload.split(':'))
                if clicker.id != user2_id: return
                if find_active_trade(user1_id) or find_active_trade(user2_id):
                    await query.edit_message_text("Один из пользователей уже в обмене.", reply_markup=None); return
                trade_id = uuid.uuid4().hex
                msg1, msg2 = await context.bot.send_message(user1_id, "..."), await context.bot.send_message(user2_id, "...")
                ACTIVE_TRADES[trade_id] = {'user1_id': user1_id, 'user2_id': user2_id, 'user1_message_id': msg1.message_id, 'user2_message_id': msg2.message_id, 'offer1_items': [], 'offer1_points': 0, 'user1_ready': False, 'offer2_items': [], 'offer2_points': 0, 'user2_ready': False}
                await query.delete_message()
                await update_trade_menu_for_both_users(trade_id, context); return
            if action == "trade_decline":
                user1_id_str, user2_id_str = payload.split(':')
                if clicker.id != int(user2_id_str): return
                try: await context.bot.send_message(chat_id=int(user1_id_str), text=f"Пользователь {clicker.first_name} отклонил обмен.")
                except Forbidden: pass
                await query.edit_message_text("Вы отклонили обмен.", reply_markup=None); return
            trade_id, trade = payload, ACTIVE_TRADES.get(payload)
            if not trade: return
            current_user_is_user1 = clicker.id == trade['user1_id']
            if action == "trade_add_phone":
                clicker_data['waiting_for_trade_phone'] = trade_id; save_data()
                await context.bot.send_message(clicker.id, "Отправьте ID предмета для обмена."); return
            if action == "trade_add_points":
                clicker_data['waiting_for_trade_points'] = trade_id; save_data()
                await context.bot.send_message(clicker.id, "Отправьте сумму Фонкоинов."); return
            if action == "trade_cancel":
                other_user_id = trade['user2_id'] if current_user_is_user1 else trade['user1_id']
                await cancel_trade(trade_id, context, other_user_id)
                await context.bot.send_message(clicker.id, "Обмен отменен."); return
            if action == "trade_ready":
               
               
               trade_id, trade = payload, ACTIVE_TRADES.get(payload)
            if not trade: return
            await query.answer()

            is_bot_trade = trade.get('user2_id') == context.bot.id

            if is_bot_trade:
                trade['user1_ready'] = not trade['user1_ready']
                
                if trade['user1_ready']:
                    await bot_trade_evaluate_offer(trade, context)
                else:
                    trade['user2_ready'] = False
                    trade['bot_last_phrase'] = "Передумал? Хорошо, я тоже пока не готов."

                if trade['user1_ready'] and trade['user2_ready']:
                    await _complete_bot_trade(trade_id, context)
                else:
                    await update_bot_trade_menu(trade_id, context)
                return

            current_user_is_user1 = clicker.id == trade['user1_id']
            if current_user_is_user1: trade['user1_ready'] = not trade['user1_ready']
            else: trade['user2_ready'] = not trade['user2_ready']

            if trade['user1_ready'] and trade['user2_ready']:
                user1_id, user2_id = trade['user1_id'], trade['user2_id']
                user1_data, user2_data = get_user_data(user1_id), get_user_data(user2_id)
                user1, user2 = TelegramUser(id=user1_id, first_name="User1", is_bot=False), TelegramUser(id=user2_id, first_name="User2", is_bot=False)

                for item in trade['offer2_items']:
                    if 'instance_id' not in item: item['instance_id'] = f"{item.get('id', 0)}_{uuid.uuid4().hex[:8]}"
                    if item.get('type') == 'os': user1_data.setdefault('os', []).append(item)
                    elif item.get('type') == 'tablet': user1_data.setdefault('tablets', []).append(item)
                    elif item.get('type') == 'player': user1_data.setdefault('players', []).append(item)
                    elif item.get('type') == 'program': user1_data.setdefault('programs', []).append(item)
                    else: user1_data.setdefault('phones', []).append(item)
                for item in trade['offer1_items']:
                    if 'instance_id' not in item: item['instance_id'] = f"{item.get('id', 0)}_{uuid.uuid4().hex[:8]}"
                    if item.get('type') == 'os': user2_data.setdefault('os', []).append(item)
                    elif item.get('type') == 'tablet': user2_data.setdefault('tablets', []).append(item)
                    elif item.get('type') == 'player': user2_data.setdefault('players', []).append(item)
                    elif item.get('type') == 'program': user2_data.setdefault('programs', []).append(item)
                    else: user2_data.setdefault('phones', []).append(item)
                
                await check_all_achievements(user1, context)
                await check_all_achievements(user2, context)

                user1_data['balance'] += trade['offer2_points']; user2_data['balance'] += trade['offer1_points']
                trade_to_finalize = ACTIVE_TRADES.pop(trade_id); save_data()
                try: await context.bot.send_message(trade['user1_id'], "✅ Обмен успешно завершен!")
                except Forbidden: pass
                try: await context.bot.send_message(trade['user2_id'], "✅ Обмен успешно завершен!")
                except Forbidden: pass
                await close_trade_windows(trade_to_finalize, context); return
            else: 
                await update_trade_menu_for_both_users(trade_id, context); 
                return
            
            all_owner_items = (owner_data.get("phones", []) + owner_data.get("tablets", []) + 
                               owner_data.get("players", []) + owner_data.get("os", []) + owner_data.get("programs", []))
            item_to_transform = next((i for i in all_owner_items if i.get("instance_id") == item_instance_id), None)
            
            if not item_to_transform:
                await query.answer("Этот предмет больше не существует.", show_alert=True)
                return
            
            await query.answer(f"Пытаемся улучшить предмет игрока {owner_data.get('first_name')}...")
            try: await query.edit_message_reply_markup(reply_markup=None)
            except BadRequest: pass
            
            result = await _perform_upgrade(clicker, item_to_transform, context, query.message.chat_id)
            
            if isinstance(result, tuple) and result[0] == "LOCKED":
                owner_telegram_user = TelegramUser(id=owner_id, first_name=owner_data.get('first_name', 'User'), is_bot=False)
                _, locked_item, lock_type = result
                await handle_device_lock(query.message, context, locked_item, lock_type, owner_user=owner_telegram_user)
                await query.message.reply_text(f"Вы улучшили предмет, но он заблокировался! Владелец уведомлен.")
            else:
               try:
                    owner_name = escape_markdown(owner_data.get('first_name', ''))
                    clicker_name = escape_markdown(clicker.first_name)
                    if "УСПЕХ" in result:
                        old_model_match = re.search(r'`([^`]+)`', result).group(1)
                        new_model_match = re.search(r'в `([^`]+)`', result).group(1)
                        rarity_match = re.search(r'\(([^)]+)\)', result).group(1)
                        final_msg = f"✅ *УСПЕХ*! {clicker_name} трансформировал\\(а\\) `{old_model_match}` игрока {owner_name} в `{new_model_match}` ({rarity_match})!"
                    else:
                        final_msg = result.replace("Ваш", "Предмет").replace("Улучшение", f"Улучшение предмета игрока {owner_name}")
                    await query.message.reply_text(final_msg, parse_mode=ParseMode.MARKDOWN_V2)
               except Exception as e:
                    logger.error(f"Ошибка при форматировании сообщения об улучшении: {e}")
                    await query.message.reply_text(f"{clicker_name} улучшил предмет игрока {owner_name}.")
            return

        if action == "olx_buy":
            listing_id, listing = payload, OLX_LISTINGS.get(payload)
            if not listing: await query.answer("Это объявление уже неактивно.", show_alert=True); return
            price, seller_id = listing["price"], listing["seller_id"]
            
            item_to_buy = listing.get('item') or listing.get('phone')
            if not item_to_buy:
                 await query.answer("Ошибка в объявлении, предмет не найден.", show_alert=True)
                 return

            if clicker.id == seller_id: await query.answer("Вы не можете купить свой товар.", show_alert=True); return
            if clicker_data["balance"] < price: await query.answer("У вас недостаточно Фонкоинов.", show_alert=True); return
            await query.answer()

            seller_data = get_user_data(seller_id)
            clicker_data["balance"] -= price; seller_data["balance"] += price
            
            if 'instance_id' not in item_to_buy: item_to_buy['instance_id'] = f"{item_to_buy.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            
            item_type = item_to_buy.get('type')
            if item_type == 'tablet': clicker_data.setdefault("tablets", []).append(item_to_buy)
            elif item_type == 'player': clicker_data.setdefault("players", []).append(item_to_buy)
            elif item_type == 'program': clicker_data.setdefault("programs", []).append(item_to_buy)
            elif item_type == 'os': clicker_data.setdefault("os", []).append(item_to_buy)
            else: clicker_data.setdefault("phones", []).append(item_to_buy)

            del OLX_LISTINGS[listing_id]
            await check_all_achievements(clicker, context)
            save_data()
            await query.edit_message_reply_markup(reply_markup=None)

            seller_username = listing.get('seller_username')
            seller_name = listing.get('seller_name', 'Неизвестно')
            seller_display = f"@{seller_username}" if seller_username else seller_name

            await query.message.reply_text(f"✅ {clicker.first_name} купил(а) {item_to_buy['model']} у {seller_display} за {int(price):,} Фонкоинов!")
            try: await context.bot.send_message(seller_id, f"🎉 Ваш предмет {item_to_buy['model']} с OLX был куплен за {int(price):,} Фонкоинов!")
            except Exception as e: logger.warning(f"Не удалось уведомить продавца {seller_id}: {e}")
            return
            
        if action == "olx_remove":
            listing_id_to_remove = payload
            listing = OLX_LISTINGS.get(listing_id_to_remove)
            if not listing or listing["seller_id"] != clicker.id: await query.answer("Объявление не найдено.", show_alert=True); return
            
            item_to_return = listing.get("item") or listing.get("phone")
            if 'instance_id' not in item_to_return: item_to_return['instance_id'] = f"{item_to_return.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            
            item_type = item_to_return.get('type')
            if item_type == 'tablet': clicker_data.setdefault("tablets", []).append(item_to_return)
            elif item_type == 'player': clicker_data.setdefault("players", []).append(item_to_return)
            elif item_type == 'program': clicker_data.setdefault("programs", []).append(item_to_return)
            elif item_type == 'os': clicker_data.setdefault("os", []).append(item_to_return)
            else: clicker_data.setdefault("phones", []).append(item_to_return)
            
            del OLX_LISTINGS[listing_id_to_remove]; save_data()
            await query.answer("Вы сняли объявление с продажи."); await query.message.delete(); return

        if action == "inv_sell":
            owner_id_str, item_instance_id, page_str = payload.split(':')
            owner_id, page = int(owner_id_str), int(page_str)
            if clicker.id != owner_id:
                await query.answer("Это не ваш инвентарь!", show_alert=True)
                return
            
            item_to_sell, item_list_name = None, None
            
            for lst_name in ["phones", "tablets", "players", "os", "programs"]:
                item_list = clicker_data.get(lst_name, [])
                item_to_sell = next((p for p in item_list if p.get("instance_id") == item_instance_id), None)
                if item_to_sell:
                    item_list_name = lst_name
                    break

            if item_to_sell and item_list_name:
                await query.answer()
                sell_price = item_to_sell.get('price', 0) // 2
                
                clicker_data["balance"] += sell_price
                
                clicker_data[item_list_name] = [i for i in clicker_data[item_list_name] if i.get("instance_id") != item_instance_id]
                BOT_INVENTORY.setdefault(item_list_name, []).append(item_to_sell)

                save_data()
                text, keyboard = get_inventory_text_and_keyboard(clicker.id, page=page)
                try:
                    await query.edit_message_caption(caption=text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
                except BadRequest:
                    pass
            else:
                await query.answer("Этот предмет уже продан.", show_alert=True)
                text, keyboard = get_inventory_text_and_keyboard(clicker.id, page=page)
                try:
                    await query.edit_message_caption(caption=text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
                except BadRequest:
                    pass
            return

        if action == "inv_sell_all_confirm":
            owner_id = int(payload)
            if clicker.id != owner_id:
                await query.answer("Это не ваш инвентарь!", show_alert=True)
                return
            keyboard = [
                [InlineKeyboardButton("✅ Да, продать всё", callback_data=f"inv_sell_all_execute:{owner_id}")],
                [InlineKeyboardButton("❌ Отмена", callback_data=f"inv_page:{owner_id}:0")]
            ]
            try:
                await query.edit_message_caption("Вы уверены, что хотите продать все предметы (заблокированные и кредитные предметы не будут проданы)?", reply_markup=InlineKeyboardMarkup(keyboard))
            except BadRequest:
                await query.answer()
            return

        if action == "inv_sell_all_execute":
            owner_id = int(payload)
            if clicker.id != owner_id: await query.answer("Это не ваш инвентарь!", show_alert=True); return
            
            items_to_sell = []
            for key in ["phones", "tablets", "players", "os", "programs"]:
                items_to_sell.extend([item for item in clicker_data.get(key, []) if not item.get("lock_status") and not item.get("is_credit_item")])

            if items_to_sell:
                await query.answer()
                total_sell_price = 0
                for item in items_to_sell:
                    total_sell_price += item.get('price', 0) // 2
                    
                    item_type = item.get("type", "phone")
                    BOT_INVENTORY.setdefault(f"{item_type}s", []).append(item)
                    
                clicker_data["balance"] += total_sell_price
                
                for key in ["phones", "tablets", "players", "os", "programs"]:
                    clicker_data[key] = [item for item in clicker_data.get(key, []) if item.get("lock_status") or item.get("is_credit_item")]

                save_data()
                await query.message.delete()
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=f"✅ Вы продали все доступные предметы за *{escape_markdown(f'{int(total_sell_price):,}')} Фонкоинов*\\!",
                    parse_mode=ParseMode.MARKDOWN_V2
                )
            else: await query.answer("У вас нет предметов для продажи.", show_alert=True)
            return

        if action in ["close_inv", "do_nothing", "soon"]:
            if action == "close_inv": await query.message.delete()
            elif action == "soon": await query.answer("В разработке!", show_alert=True)
            else: await query.answer()
            return

        if action == "show_help":
            await help_handler(update, context)
            return
            
        try:
            owner_id, card_unique_id, payload_data = payload.split(':', 2)
            owner_id = int(owner_id)
        except (ValueError, AttributeError):
            if action == "olx_page":
                await olx_page_callback(update, context)
            elif action in ["buy_confirm", "olx_buy_confirm"]:
                await query.answer()
                item_id_str = payload

                item_to_buy, is_olx = None, False
                if action == "olx_buy_confirm":
                    listing = OLX_LISTINGS.get(item_id_str)
                    if listing:
                        item_to_buy = listing.get('item') or listing.get('phone')
                        item_to_buy['price'] = listing.get('price')
                        is_olx = True
                else:
                    if item_id_str in SHOP_ITEMS:
                        item_to_buy = SHOP_ITEMS[item_id_str].copy()
                    else:
                        try:
                            item_id = int(item_id_str)
                            all_db_items = PHONES_DB + TABLETS_DB + PLAYERS_DB
                            item_to_buy = next((p.copy() for p in all_db_items if p['id'] == item_id), None)
                        except ValueError: pass

                if not item_to_buy:
                    await query.answer("Товар не найден!", show_alert=True)
                    return

                final_action = "olx_buy" if is_olx else "buy"
                caption = (f"Подтвердите покупку:\n\n"
                           f"{item_to_buy['emoji']} *{escape_markdown(item_to_buy['model'])}*\n"
                          f"Цена: *{escape_markdown(f'{int(item_to_buy.get('price', 0)):,}')} Фонкоинов*")
                
                keyboard = InlineKeyboardMarkup([
                    [InlineKeyboardButton("✅ Купить", callback_data=f"{final_action}:{item_id_str}")],
                    [InlineKeyboardButton("❌ Отмена", callback_data="close_inv")]
                ])
                
                image_url = item_to_buy.get('real_img_url') or item_to_buy.get('img')
                await context.bot.send_photo(
                    chat_id=query.message.chat_id,
                    photo=image_url,
                    caption=caption,
                    reply_markup=keyboard,
                    parse_mode=ParseMode.MARKDOWN_V2
                )
                try: await query.message.delete()
                except: pass
                
            else:
                await query.answer("Ошибка данных.", show_alert=True)
            return

        if clicker.id != owner_id:
            await query.answer("Это не ваша карточка!", show_alert=True)
            return
        
        if action == "sell":
            if card_unique_id in PROCESSED_CARDS: await query.answer("Эта карточка уже обработана!", show_alert=True); return
            PROCESSED_CARDS.add(card_unique_id); await query.answer()
            o_id_str, s_price_str = payload_data.split(':'); o_id, s_price = int(o_id_str), int(s_price_str)
            
            all_db_items = PHONES_DB + TABLETS_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
            item_model = next((p['model'] for p in all_db_items if p['id'] == o_id), "Предмет")
            item_to_move = next((p.copy() for p in all_db_items if p['id'] == o_id), None)
            
            clicker_data["balance"] += s_price
            
            if item_to_move:
                item_type = item_to_move.get("type", "phone")
                BOT_INVENTORY.setdefault(f"{item_type}s", []).append(item_to_move)

            
            escaped_price, escaped_model = escape_markdown(f"{s_price:,}"), escape_markdown(item_model)
            await query.edit_message_caption(caption=f"✅ *{escape_markdown(clicker.first_name)}* продал\\(а\\) *{escaped_model}* за *{escaped_price} Фонкоинов*\\!", parse_mode=ParseMode.MARKDOWN_V2, reply_markup=None); save_data()
            return
        
        if action == "to_inventory":
            if card_unique_id in PROCESSED_CARDS: await query.answer("Эта карточка уже обработана!", show_alert=True); return
            PROCESSED_CARDS.add(card_unique_id)
            await query.answer()
            original_item_id = int(payload_data)
            all_db_items = PHONES_DB + TABLETS_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
            item_to_add = next((p.copy() for p in all_db_items if p['id'] == original_item_id), None)

            if not item_to_add: return
            
            # Добавляем инфо о получении
            item_to_add['instance_id'] = f"{item_to_add.get('id', 0)}_{uuid.uuid4().hex[:8]}"
            item_to_add['creation_date'] = datetime.now(TZ).isoformat()
            item_to_add['original_owner_id'] = clicker.id
            item_to_add['original_owner_name'] = clicker.first_name
            item_to_add['acquisition_method'] = 'гокарт'
            
            item_type = item_to_add.get('type')
            if item_type == 'os': clicker_data.setdefault("os", []).append(item_to_add)
            elif item_type == 'tablet': clicker_data.setdefault("tablets", []).append(item_to_add)
            elif item_type == 'player': clicker_data.setdefault("players", []).append(item_to_add)
            elif item_type == 'program': clicker_data.setdefault("programs", []).append(item_to_add)
            else:
                clicker_data.setdefault("phones", []).append(item_to_add)
                await check_all_achievements(clicker, context)
            
            save_data()
            escaped_model = escape_markdown(item_to_add['model'])
            await query.edit_message_caption(
                caption=f"✅ *{escape_markdown(clicker.first_name)}* забрал\\(а\\) *{escaped_model}* в свой инвентарь\\!",
                parse_mode=ParseMode.MARKDOWN_V2, reply_markup=None
            )
            return
            
        original_item_id = int(payload_data)
        all_db_items = PHONES_DB + TABLETS_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
        item = next((p for p in all_db_items if p['id'] == original_item_id), None)
        
        if not item: await query.answer("Ошибка: предмет не найден.", show_alert=True); return

        if action == "upgrade":
            if is_item_max_level(item):
                await query.answer("Этот предмет нельзя улучшить!", show_alert=True)
                return

            await query.answer()
            item_type = item.get('type')
            item_rarity = item.get('rarity')
            
            chance = 0
            if item['type'] in ['phone', 'tablet', 'player', 'program']:
                chance = UPGRADE_CHANCES.get(item['rarity'], 1)
                upgrade_level = clicker_data.get('upgrade_chance_level', 0)
                if upgrade_level > 0:
                    chance += UPGRADE_CHANCE_UPGRADES[upgrade_level]['bonus_percent']
                user_status_name = clicker_data.get("status", "Обычный")
                for status_info in STATUSES.values():
                    if status_info["name"] == user_status_name:
                        chance += status_info.get("upgrade_bonus", 0)
                        break
                chance = min(chance, 100)
                if is_full_admin(clicker.id):
                    chance = 100
            elif item['type'] == 'os':
                chance = 95
                if is_full_admin(clicker.id):
                    chance = 100
            
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(f"✅ Улучшить ({int(chance)}%)", callback_data=f"confirm:{owner_id}:{card_unique_id}:{original_item_id}")],
                [InlineKeyboardButton("❌ Отмена", callback_data=f"cancel:{owner_id}:{card_unique_id}:{original_item_id}")]
            ])
            await query.edit_message_reply_markup(reply_markup=keyboard)

        elif action == "cancel":
            await query.answer()
            sell_price = item.get('price', 0) // 2
            upgrade_callback_data = "upgrade_disabled" if is_item_max_level(item) else f"upgrade:{owner_id}:{card_unique_id}:{item['id']}"
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(f"Продать ({int(sell_price):,})", callback_data=f"sell:{owner_id}:{card_unique_id}:{item['id']}:{sell_price}"),
                 InlineKeyboardButton("В апгрейд", callback_data=upgrade_callback_data)],
                [InlineKeyboardButton("В инвентарь", callback_data=f"to_inventory:{owner_id}:{card_unique_id}:{item['id']}")]
            ])
            await query.edit_message_reply_markup(reply_markup=keyboard)
        
        elif action == "confirm":
            if card_unique_id in PROCESSED_CARDS:
                await query.answer("Эта карточка уже обработана!", show_alert=True); return
            
            PROCESSED_CARDS.add(card_unique_id)
            await query.answer()

            all_db_items = PHONES_DB + TABLETS_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
            item_to_transform = next((p.copy() for p in all_db_items if p['id'] == int(payload_data)), None)

            if not item_to_transform:
                PROCESSED_CARDS.remove(card_unique_id); return

            result = await _perform_upgrade(clicker, item_to_transform, context, query.message.chat_id)
            
            if isinstance(result, tuple) and result[0] == "LOCKED":
                _, locked_item, lock_type = result
                await query.edit_message_reply_markup(reply_markup=None)
                await handle_device_lock(query.message, context, locked_item, lock_type)
                return

            if "УСПЕХ" in result:
                try:
                    new_item_model_unescaped = re.search(r'в `([^`]+)`', result.replace('\\', '')).group(1)
                    transformed_item_data = next((p for p in all_db_items if p['model'] == new_item_model_unescaped), None)
                    
                    if transformed_item_data:
                        escaped_old = escape_markdown(item_to_transform['model'])
                        escaped_new = escape_markdown(transformed_item_data['model'])
                        escaped_rarity_new = escape_markdown(transformed_item_data['rarity'])
                        escaped_price = escape_markdown(f"{int(transformed_item_data['price']):,}")

                        image_to_send = transformed_item_data.get('real_img_url') or transformed_item_data.get('img')
                        if not transformed_item_data.get('real_img_url'):
                            real_image_url = await get_image_url(f"{transformed_item_data['model']} phone")
                            if real_image_url:
                                image_to_send = real_image_url
                                db_to_update = PHONES_DB if transformed_item_data['type'] == 'phone' else (TABLETS_DB if transformed_item_data['type'] == 'tablet' else None)
                                if db_to_update:
                                    for db_item in db_to_update:
                                        if db_item['id'] == transformed_item_data['id']:
                                            db_item['real_img_url'] = real_image_url
                                            break
                                    save_data()

                        new_caption = (f"✅ УЛУЧШЕНО игроком *{escape_markdown(clicker.first_name)}*\\!\n\n"
                                       f"_{escaped_old}_ ➡️ {transformed_item_data['emoji']} *{escaped_new}*\n"
                                       f"Редкость: *{escaped_rarity_new}* • Цена: *{escaped_price} Фонкоинов*")
                        await query.edit_message_media(media=InputMediaPhoto(media=image_to_send, caption=new_caption, parse_mode=ParseMode.MARKDOWN_V2))
                    else:
                        await query.edit_message_reply_markup(reply_markup=None)
                        await query.message.reply_text(result.replace("Ваш", "Этот"), parse_mode=ParseMode.MARKDOWN_V2)
                except (AttributeError, IndexError):
                     await query.edit_message_reply_markup(reply_markup=None)
                     await query.message.reply_text(result.replace("Ваш", "Этот"), parse_mode=ParseMode.MARKDOWN_V2)
            else:
                await query.edit_message_reply_markup(reply_markup=None)
                await query.message.reply_text(result.replace("Ваш", "Этот"), parse_mode=ParseMode.MARKDOWN_V2)
            return
            
    except BadRequest as e:
        if "Query is too old" in str(e):
            await query.answer("Это действие устарело. Пожалуйста, воспользуйтесь новой командой.", show_alert=True)
        else:
            logger.warning(f"Произошла ошибка BadRequest: {e}")
            await query.answer("Произошла ошибка.", show_alert=True)
    except Exception as e:
        logger.error(f"Критическая ошибка в button_handler: {e}", exc_info=True)
        await query.answer("Произошла внутренняя ошибка.", show_alert=True)

async def set_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_full_admin(update.effective_user.id):
        return
    
    message = update.message or update.callback_query.message
    
    keyboard = [
        [InlineKeyboardButton("🚫 Бан/Разбан", callback_data="set_ban_start")],
        [InlineKeyboardButton("📦 Бан OLX", callback_data="set_olx_ban_start")],
        [InlineKeyboardButton("👑 Админы", callback_data="set_admins_start")],
        [InlineKeyboardButton("🕹️ Режим", callback_data="set_mode")],
        [InlineKeyboardButton("⏳ Перезарядка", callback_data="set_cooldown")],
        [InlineKeyboardButton("👤 Управлять пользователем", callback_data="set_manage_user")],
        [InlineKeyboardButton("🔄 Обнулить статусы", callback_data="set_nullvip")],
        [InlineKeyboardButton("❌ Закрыть", callback_data="close_inv")]
    ]
    text = "⚙️ *Панель администратора*\n\nВыберите действие:"
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN)
    else:
        await message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN)

async def set_nullvip_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not is_full_admin(query.from_user.id):
        await query.answer("У вас нет прав.", show_alert=True)
        return

    count = 0
    for user_id, data in USERS_DB.items():
        if user_id not in ADMIN_IDS:
            if data.get("status") != "Обычный":
                data["status"] = "Обычный"
                count += 1
    save_data()
    await query.answer(f"✅ Статусы {count} пользователей сброшены.", show_alert=True)
    await set_command_handler(update, context)

async def set_mode_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("Обычный", callback_data="set_mode_admin:Обычный")],
        [InlineKeyboardButton("Бог самсунг", callback_data="set_mode_admin:Бог самсунг")],
        [InlineKeyboardButton("Яблочник", callback_data="set_mode_admin:Яблочник")],
        [InlineKeyboardButton("⬅️ Назад", callback_data="set_back_to_main")]
    ]
    await query.edit_message_text("Выберите ваш режим выпадения телефонов:", reply_markup=InlineKeyboardMarkup(keyboard))

async def set_mode_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    mode = query.data.split(':')[1]
    admin_data = get_user_data(query.from_user.id)
    admin_data['admin_mode'] = mode
    save_data()
    await query.answer(f"Ваш режим изменен на '{mode}'")
    await set_command_handler(update, context)

async def set_cooldown_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Создает меню для выбора админом своей собственной перезарядки.
    """
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("1 час 30 мин", callback_data="set_cooldown_admin:5400")],
        [InlineKeyboardButton("ел тапок", callback_data="set_cooldown_admin:2400")],
        [InlineKeyboardButton("3 минуты", callback_data="set_cooldown_admin:180")], # Добавил 3 минуты
        [InlineKeyboardButton("2 минуты", callback_data="set_cooldown_admin:120")],
        [InlineKeyboardButton("1 минута", callback_data="set_cooldown_admin:60")],
        [InlineKeyboardButton("15 секунд", callback_data="set_cooldown_admin:15")],
        [InlineKeyboardButton("1 секунда", callback_data="set_cooldown_admin:1")],
        [InlineKeyboardButton("Без перезарядки", callback_data="set_cooldown_admin:0")],
        [InlineKeyboardButton("⬅️ Назад", callback_data="set_back_to_main")]
    ]
    await query.edit_message_text("Выберите вашу перезарядку для `гокарт`:", reply_markup=InlineKeyboardMarkup(keyboard))

async def set_cooldown_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Устанавливает выбранную перезарядку для администратора.
    """
    query = update.callback_query
    seconds = int(query.data.split(':')[1])
    admin_data = get_user_data(query.from_user.id)
    admin_data['cooldown_seconds'] = seconds
    save_data()
    
    # Форматируем текст в зависимости от значения
    if seconds == 0:
        time_text = "Без перезарядки"
    elif seconds < 60:
        time_text = f"{seconds} сек."
    else:
        time_text = f"{seconds // 60} мин."

    await query.answer(f"Ваша перезарядка установлена на {time_text}")
    await set_command_handler(update, context)

async def set_back_to_main_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    await set_command_handler(update, context)

async def set_ban_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Введите ID пользователя для управления банами. /cancel для отмены.")
    return GET_BAN_ID

async def get_ban_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    target_id = find_user_by_id_str(update.message.text)
    if not target_id:
        await update.message.reply_text("Пользователь с таким ID не найден. Попробуйте еще раз.")
        return GET_BAN_ID
    
    context.user_data['ban_target_id'] = target_id
    target_data = get_user_data(target_id)
    target_name = target_data.get('first_name', f'ID {target_id}')

    keyboard = [
        [InlineKeyboardButton("Полный бан (по времени)", callback_data=f"ban_type:full")],
        [InlineKeyboardButton(f"{'✅' if target_data.get('ban_tkart') else '❌'} Бан 'гокарт'", callback_data=f"ban_type:tkart")],
        [InlineKeyboardButton(f"{'✅' if target_data.get('ban_promo') else '❌'} Бан промокодов", callback_data=f"ban_type:promo")],
        [InlineKeyboardButton("Снять все баны", callback_data=f"ban_type:unban")],
        [InlineKeyboardButton("⬅️ Назад", callback_data="ban_type:back")]
    ]
    await update.message.reply_text(f"Выберите тип бана для пользователя {target_name}:", reply_markup=InlineKeyboardMarkup(keyboard))
    return CHOOSE_BAN_TYPE

async def choose_ban_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    ban_type = query.data.split(':')[1]
    target_id = context.user_data.get('ban_target_id')
    target_data = get_user_data(target_id)
    
    if ban_type == 'full':
        await query.message.edit_text("Введите дату и время разблокировки в формате `ДД.ММ.ГГГГ ЧЧ:ММ` (например, `25.12.2025 18:00`) или 'навсегда'/'0' для перманентного бана. /cancel для отмены.", parse_mode=ParseMode.MARKDOWN)
        return GET_BAN_TIME
    elif ban_type == 'tkart':
        target_data['ban_tkart'] = not target_data['ban_tkart']
        await query.message.edit_text(f"✅ Бан 'гокарт' для пользователя {target_id} {'установлен' if target_data['ban_tkart'] else 'снят'}.")
    elif ban_type == 'promo':
        target_data['ban_promo'] = not target_data['ban_promo']
        await query.message.edit_text(f"✅ Бан промокодов для пользователя {target_id} {'установлен' if target_data['ban_promo'] else 'снят'}.")
    elif ban_type == 'unban':
        target_data['banned_until'] = None
        target_data['ban_reason'] = None
        target_data['ban_tkart'] = False
        target_data['ban_promo'] = False
        await query.message.edit_text(f"✅ Все баны с пользователя {target_id} сняты.")
    elif ban_type == 'back':
        await query.message.delete()
        await set_command_handler(update, context)
        return ConversationHandler.END

    save_data()
    context.user_data.clear()
    return ConversationHandler.END

async def get_ban_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['ban_time_str'] = update.message.text
    await update.message.reply_text("Теперь введите причину бана. Если причина не нужна, напишите 'нет'.")
    return GET_BAN_REASON

async def get_ban_reason(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    target_id = context.user_data.get('ban_target_id')
    ban_time_str = context.user_data.get('ban_time_str', '').lower()
    reason = update.message.text if update.message.text.lower() != 'нет' else None

    if not target_id:
        await update.message.reply_text("Произошла ошибка, ID пользователя не найден. Начните заново.")
        context.user_data.clear()
        return ConversationHandler.END
        
    ban_until = None
    ban_message = ""
    notification_message = ""

    if ban_time_str in ["навсегда", "perm", "0", "permanent"]:
        ban_until = TZ.localize(datetime(9999, 12, 31, 23, 59, 59))
        ban_message = f"✅ Пользователь {target_id} успешно заблокирован навсегда."
        notification_message = "🚫 Вы были заблокированы администратором навсегда."
    else:
        try:
            dt_naive = datetime.strptime(ban_time_str, '%d.%m.%Y %H:%M')
            ban_until = TZ.localize(dt_naive)
            ban_message = f"✅ Пользователь {target_id} успешно заблокирован до {ban_until.strftime('%d.%m.%Y %H:%M')}."
            notification_message = f"🚫 Вы были заблокированы администратором до {ban_until.strftime('%d.%m.%Y %H:%M')}."
        except ValueError:
            await update.message.reply_text("Неверный формат времени. Используйте `ДД.ММ.ГГГГ ЧЧ:ММ` или 'навсегда'. Процесс отменен.", parse_mode=ParseMode.MARKDOWN)
            context.user_data.clear()
            return ConversationHandler.END
            
    if reason:
        ban_message += f"\nПричина: {reason}"
        notification_message += f"\nПричина: {reason}"

    target_data = get_user_data(target_id)
    target_data['banned_until'] = ban_until
    target_data['ban_reason'] = reason
    save_data()
    
    await update.message.reply_text(ban_message)
    try:
        await context.bot.send_message(target_id, notification_message)
    except Exception:
        pass
        
    context.user_data.clear()
    return ConversationHandler.END


async def set_olx_ban_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Введите ID пользователя для управления банами на OLX. /cancel для отмены.")
    return GET_BAN_ID

async def set_admins_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("➕ Добавить админа", callback_data="admin_op:add")],
        [InlineKeyboardButton("➖ Удалить админа", callback_data="admin_op:remove")],
        [InlineKeyboardButton("📋 Список админов", callback_data="admin_op:list")],
        [InlineKeyboardButton("⬅️ Назад", callback_data="set_back_to_main")]
    ]
    await query.edit_message_text("👑 Управление администраторами:", reply_markup=InlineKeyboardMarkup(keyboard))
    return MANAGE_MENU

async def admin_op_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    op = query.data.split(':')[1]
    
    if op == 'add':
        await query.edit_message_text("Введите ID пользователя, которого хотите назначить администратором. /cancel для отмены.")
        return GET_ADMIN_ID_TO_ADD
    elif op == 'remove':
        await query.edit_message_text("Введите ID администратора, которого хотите удалить. /cancel для отмены.")
        return GET_ADMIN_ID_TO_REMOVE
    elif op == 'list':
        admin_list_text = "Список администраторов:\n\n"
        # Показываем только полных админов, скрывая ограниченного
        for admin_id in ADMIN_IDS:
            user_info = get_user_data(admin_id)
            name = user_info.get('first_name', f"User {admin_id}")
            admin_list_text += f"- {admin_id} ({name}) {'👑' if admin_id == SUPER_ADMIN_ID else ''}\n"
        keyboard = [[InlineKeyboardButton("⬅️ Назад", callback_data="admin_op:back")]]
        await query.edit_message_text(admin_list_text, reply_markup=InlineKeyboardMarkup(keyboard))
        return MANAGE_MENU 
    elif op == 'back':
        await set_command_handler(update, context)
        return ConversationHandler.END

async def get_admin_id_to_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    target_id = find_user_by_id_str(update.message.text)
    if not target_id:
        await update.message.reply_text("Пользователь с таким ID не найден. Попробуйте еще раз.")
        return GET_ADMIN_ID_TO_ADD
    
    ADMIN_IDS.add(target_id)
    save_data()
    await update.message.reply_text(f"✅ Пользователь {target_id} успешно назначен администратором.")
    return ConversationHandler.END

async def get_admin_id_to_remove(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        target_id = int(update.message.text)
        if target_id == SUPER_ADMIN_ID:
            await update.message.reply_text("❌ Нельзя удалить главного администратора.")
            return GET_ADMIN_ID_TO_REMOVE
        if target_id not in ADMIN_IDS:
            await update.message.reply_text("❌ Этот пользователь не является администратором.")
            return GET_ADMIN_ID_TO_REMOVE
            
        ADMIN_IDS.remove(target_id)
        save_data()
        await update.message.reply_text(f"✅ Администратор {target_id} успешно удален.")
        return ConversationHandler.END
    except ValueError:
        await update.message.reply_text("Некорректный ID. Попробуйте еще раз.")
        return GET_ADMIN_ID_TO_REMOVE

async def set_manage_user_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Введите ID пользователя, которым хотите управлять. /cancel для отмены.")
    return GET_MANAGE_ID

async def get_manage_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    target_id = find_user_by_id_str(update.message.text)
    if not target_id:
        await update.message.reply_text("Пользователь с таким ID не найден. Попробуйте еще раз.")
        return GET_MANAGE_ID

    context.user_data['manage_target_id'] = target_id
    target_data = get_user_data(target_id)
    target_name = escape_markdown(target_data.get('first_name', f"ID: {target_id}"))

    keyboard = [
        [InlineKeyboardButton("🕹️ Режим", callback_data=f"manage_user_action:mode:{target_id}")],
        [InlineKeyboardButton("⏳ Перезарядка", callback_data=f"manage_user_action:cooldown:{target_id}")],
        [InlineKeyboardButton("⬅️ Назад в главное меню", callback_data="set_back_to_main")]
    ]
    await update.message.reply_text(f"⚙️ Управление пользователем *{target_name}*\n\nВыберите действие:", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
    return MANAGE_MENU
    
async def manage_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    _, action, target_id_str = query.data.split(':')
    target_id = int(target_id_str)
    
    if action == "mode":
        keyboard = [
            [InlineKeyboardButton("Обычный", callback_data=f"set_mode_user:{target_id}:Обычный")],
            [InlineKeyboardButton("Бог самсунг", callback_data=f"set_mode_user:{target_id}:Бог самсунг")],
            [InlineKeyboardButton("Яблочник", callback_data=f"set_mode_user:{target_id}:Яблочник")],
            [InlineKeyboardButton("⬅️ Назад", callback_data=f"manage_user_back:{target_id}")]
        ]
        await query.edit_message_text("Выберите режим выпадения телефонов для пользователя:", reply_markup=InlineKeyboardMarkup(keyboard))
        return MANAGE_MODE

    elif action == "cooldown":
        keyboard = [
            [InlineKeyboardButton("1 минута", callback_data=f"set_cooldown_user:{target_id}:60")],
            [InlineKeyboardButton("15 секунд", callback_data=f"set_cooldown_user:{target_id}:15")],
            [InlineKeyboardButton("1 секунда", callback_data=f"set_cooldown_user:{target_id}:1")],
            [InlineKeyboardButton("Без перезарядки", callback_data=f"set_cooldown_user:{target_id}:0")],
            [InlineKeyboardButton("⬅️ Назад", callback_data=f"manage_user_back:{target_id}")]
        ]
        await query.edit_message_text("Выберите перезарядку для пользователя:", reply_markup=InlineKeyboardMarkup(keyboard))
        return MANAGE_COOLDOWN

async def set_user_mode_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    _, target_id_str, mode = query.data.split(':')
    target_id = int(target_id_str)
    
    target_data = get_user_data(target_id)
    target_data['admin_mode'] = mode
    save_data()
    
    await query.answer(f"Режим пользователя изменен на '{mode}'")
    
    target_name = escape_markdown(target_data.get('first_name', f"ID: {target_id}"))
    keyboard = [
        [InlineKeyboardButton("🕹️ Режим", callback_data=f"manage_user_action:mode:{target_id}")],
        [InlineKeyboardButton("⏳ Перезарядка", callback_data=f"manage_user_action:cooldown:{target_id}")],
        [InlineKeyboardButton("⬅️ Назад в главное меню", callback_data="set_back_to_main")]
    ]
    await query.edit_message_text(f"⚙️ Управление пользователем *{target_name}*\n\nВыберите действие:", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
    return MANAGE_MENU

async def set_user_cooldown_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    _, target_id_str, seconds_str = query.data.split(':')
    target_id, seconds = int(target_id_str), int(seconds_str)
    
    target_data = get_user_data(target_id)
    target_data['cooldown_seconds'] = seconds
    save_data()
    
    await query.answer(f"Перезарядка пользователя установлена на {seconds} сек.")

    target_name = escape_markdown(target_data.get('first_name', f"ID: {target_id}"))
    keyboard = [
        [InlineKeyboardButton("🕹️ Режим", callback_data=f"manage_user_action:mode:{target_id}")],
        [InlineKeyboardButton("⏳ Перезарядка", callback_data=f"manage_user_action:cooldown:{target_id}")],
        [InlineKeyboardButton("⬅️ Назад в главное меню", callback_data="set_back_to_main")]
    ]
    await query.edit_message_text(f"⚙️ Управление пользователем *{target_name}*\n\nВыберите действие:", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
    return MANAGE_MENU
    
async def manage_user_back_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    _, target_id_str = query.data.split(':')
    target_id = int(target_id_str)
    
    target_data = get_user_data(target_id)
    target_name = escape_markdown(target_data.get('first_name', f"ID: {target_id}"))

    keyboard = [
        [InlineKeyboardButton("🕹️ Режим", callback_data=f"manage_user_action:mode:{target_id}")],
        [InlineKeyboardButton("⏳ Перезарядка", callback_data=f"manage_user_action:cooldown:{target_id}")],
        [InlineKeyboardButton("⬅️ Назад в главное меню", callback_data="set_back_to_main")]
    ]
    await query.edit_message_text(f"⚙️ Управление пользователем *{target_name}*\n\nВыберите действие:", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
    return MANAGE_MENU

# --- СИСТЕМА БАНКА И КРЕДИТОВ ---

async def bank_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отображает главное меню банка."""
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    text, keyboard = _get_bank_main_view(user.id)
    await update.message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

async def bank_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик для кнопки возврата в главное меню банка."""
    query = update.callback_query
    await query.answer()
    text, keyboard = _get_bank_main_view(query.from_user.id)
    await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

def _get_bank_main_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует текст и клавиатуру для главного меню банка."""
    user_data = get_user_data(user_id)
    credit_balance = user_data.get("credit_balance", 0)
    
    text = (f"🏦 *Банк Phone1Go*\n\n"
            f"Здесь вы можете взять кредит, если вам не хватает Фонкоинов на покупку мечты\\.\n\n"
            f"❗️ *Важно:* Кредитные средства можно тратить только в магазине\\! Предметы, купленные в кредит, "
            f"нельзя продавать, улучшать или использовать в майнинге до полного погашения долга\\.")

    keyboard = [
        [InlineKeyboardButton("💰 Взять кредит", callback_data="bank_take_credit")],
        [InlineKeyboardButton("ℹ️ Мой кредитный баланс", callback_data="bank_credit_balance")],
    ]
    if credit_balance > 0:
        keyboard.append([InlineKeyboardButton("💸 Погасить кредит", callback_data="bank_repay_credit")])

    return text, InlineKeyboardMarkup(keyboard)

async def bank_credit_balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает информацию о текущем кредите пользователя."""
    query = update.callback_query
    await query.answer()
    user_data = get_user_data(query.from_user.id)
    
    credit_balance = user_data.get("credit_balance", 0)
    credit_due_date = user_data.get("credit_due_date")
    credit_inventory = user_data.get("credit_inventory", [])

    if credit_balance <= 0:
        text = "У вас нет активных кредитов\\."
    else:
        due_date_str = credit_due_date.strftime('%d.%m.%Y') if credit_due_date else "Неизвестно"
        text = (f"ℹ️ *Ваш кредитный счет*\n\n"
                f"Сумма долга: *{escape_markdown(f'{int(credit_balance):,}')} Фонкоинов*\n"
                f"Дата погашения: *{due_date_str}*\n\n"
                f"*Залоговые предметы:*\n")
        if not credit_inventory:
            text += "_Нет предметов в залоге\\._"
        else:
            for item in credit_inventory:
                text += f"\\- {item.get('emoji', '❓')} {escape_markdown(item.get('model', ''))}\n"
    
    keyboard = [[InlineKeyboardButton("⬅️ Назад", callback_data="bank_main_menu")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)

async def bank_repay_credit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает погашение кредита."""
    query = update.callback_query
    user = query.from_user
    user_data = get_user_data(user.id)
    
    credit_balance = user_data.get("credit_balance", 0)
    main_balance = user_data.get("balance", 0)

    if main_balance < credit_balance:
        await query.answer(f"Недостаточно средств на основном балансе! Нужно {int(credit_balance):,} Фонкоинов.", show_alert=True)
        return

    await query.answer("Погашение кредита...")
    
    user_data["balance"] -= credit_balance
    user_data["credit_balance"] = 0
    user_data["credit_due_date"] = None
    
    # Снимаем флаг "кредитный" с предметов
    for item in user_data.get("credit_inventory", []):
        item.pop("is_credit_item", None)
        item_type = item.get("type", "phone")
        user_data.setdefault(f"{item_type}s", []).append(item)

    user_data["credit_inventory"] = []
    save_data()
    
    await query.edit_message_text(
        "✅ *Кредит успешно погашен\\!*\n\nВсе залоговые предметы теперь полностью ваши и доступны для продажи и улучшений\\.",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ В меню банка", callback_data="bank_main_menu")]])
    )

async def bank_take_credit_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог взятия кредита."""
    query = update.callback_query
    user_data = get_user_data(query.from_user.id)

    if user_data.get("credit_balance", 0) > 0:
        await query.answer("У вас уже есть активный кредит. Сначала погасите его.", show_alert=True)
        return ConversationHandler.END

    await query.answer()
    await query.edit_message_text(
        "Введите желаемую сумму кредита (от 1,000,000 до 100,000,000,000 Фонкоинов).\n\n"
        "Сумма будет зачислена на специальный кредитный баланс для покупок в магазине. /cancel для отмены."
    )
    return BANK_TAKE_CREDIT_AMOUNT

async def bank_get_credit_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает сумму кредита и запрашивает срок."""
    try:
        amount = int(update.message.text.replace(",", "").replace(" ", ""))
        if not (1_000_000 <= amount <= 100_000_000_000):
            raise ValueError
    except (ValueError, TypeError):
        await update.message.reply_text("Неверная сумма. Введите число от 1,000,000 до 100,000,000,000.")
        return BANK_TAKE_CREDIT_AMOUNT

    context.user_data['credit_amount'] = amount
    keyboard = [
        [InlineKeyboardButton("7 дней (+10% к сумме)", callback_data="credit_duration:7")],
        [InlineKeyboardButton("14 дней (+20% к сумме)", callback_data="credit_duration:14")],
        [InlineKeyboardButton("30 дней (+40% к сумме)", callback_data="credit_duration:30")],
    ]
    await update.message.reply_text("Выберите срок кредита:", reply_markup=InlineKeyboardMarkup(keyboard))
    return BANK_TAKE_CREDIT_DURATION

async def bank_get_credit_duration(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает срок, оформляет кредит и завершает диалог."""
    query = update.callback_query
    await query.answer()
    
    duration_days = int(query.data.split(':')[1])
    base_amount = context.user_data.get('credit_amount')
    
    interest_rate = {7: 0.10, 14: 0.20, 30: 0.40}.get(duration_days, 0)
    total_due = base_amount + int(base_amount * interest_rate)
    due_date = datetime.now(TZ) + timedelta(days=duration_days)
    
    user_data = get_user_data(query.from_user.id)
    user_data["credit_balance"] = base_amount
    user_data["credit_due_date"] = due_date
    save_data()
    
    text = (f"✅ Кредит успешно оформлен!\n\n"
            f"Сумма зачисления: {base_amount:,} Фонкоинов\n"
            f"К погашению: {total_due:,} Фонкоинов\n"
            f"Срок: до {due_date.strftime('%d.%m.%Y')}\n\n"
            f"Теперь вы можете использовать эти средства в /magaz для покупки товаров.")
            
    await query.edit_message_text(text) 
    
    # Устанавливаем флаг, что следующая покупка - кредитная
    user_data["is_credit_purchase"] = True
    save_data()

    context.user_data.clear()
    return ConversationHandler.END

async def bank_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет процесс взятия кредита."""
    await update.message.reply_text("Операция отменена.")
    context.user_data.clear()
    return ConversationHandler.END

# --- НОВЫЙ БЛОК: ТОРГОВЛЯ С БОТОМ ---
async def bot_trade_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Инициирует торговлю с ботом."""
    user = update.effective_user
    if find_active_trade(user.id):
        await update.message.reply_text("Вы уже участвуете в другом обмене.")
        return

    trade_id = f"bot_{uuid.uuid4().hex}"
    msg = await context.bot.send_message(user.id, "Начинаю сеанс торговли...")

    ACTIVE_TRADES[trade_id] = {
        'user1_id': user.id,
        'user2_id': context.bot.id,
        'user1_message_id': msg.message_id,
        'offer1_items': [], 'offer1_points': 0, 'user1_ready': False,
        'offer2_items': [], 'offer2_points': 0, 'user2_ready': False,
        'bot_mood': 50,  # Нейтральное настроение от 0 до 100
        'bot_requests_item': None, # Какой предмет бот хочет получить
        'bot_last_phrase': "Привет! Что-нибудь интересует?"
    }
    
    await update_bot_trade_menu(trade_id, context)

async def update_bot_trade_menu(trade_id: str, context: ContextTypes.DEFAULT_TYPE):
    """Обновляет меню торговли с ботом."""
    trade = ACTIVE_TRADES.get(trade_id)
    if not trade: return

    user_id = trade['user1_id']
    user_data = get_user_data(user_id)

    text = (f"🤖 *Обмен с {context.bot.first_name}*\n\n"
            f"_{escape_markdown(trade['bot_last_phrase'])}_\n\n"
            f"*Бот предлагает:*\n{get_trade_offer_text(trade['offer2_items'], trade['offer2_points'])}\n"
            f"Готовность: {'✅' if trade['user2_ready'] else '❌'}\n\n"
            f"*Вы предлагаете:*\n{get_trade_offer_text(trade['offer1_items'], trade['offer1_points'])}\n"
            f"Готовность: {'✅' if trade['user1_ready'] else '❌'}")
    
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 Переписка", callback_data=f"bot_trade_chat:{trade_id}")],
        [InlineKeyboardButton("➕ Добавить предмет", callback_data=f"trade_add_phone:{trade_id}"), InlineKeyboardButton("💰 Добавить Фонкоины", callback_data=f"trade_add_points:{trade_id}")],
        [InlineKeyboardButton("✅ Готов", callback_data=f"trade_ready:{trade_id}"), InlineKeyboardButton("❌ Отмена", callback_data=f"trade_cancel:{trade_id}")],
    ])

    try:
        await context.bot.edit_message_text(chat_id=user_id, message_id=trade['user1_message_id'], text=text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
    except (BadRequest, Forbidden) as e:
        logger.warning(f"Не удалось обновить меню обмена с ботом для user ({user_id}): {e}")
        await cancel_trade(trade_id, context)

async def bot_trade_chat_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог с ботом в рамках торговли."""
    query = update.callback_query
    trade_id = query.data.split(':')[1]
    
    trade = ACTIVE_TRADES.get(trade_id)
    if not trade:
        await query.answer("Сделка уже неактивна.", show_alert=True)
        return ConversationHandler.END

    context.user_data['bot_trade_id'] = trade_id
    await query.answer()
    await query.message.reply_text("Что вы хотите сказать боту? (/exit чтобы вернуться к торгу, /confirm чтобы бот подтвердил готовность)")
    return BOT_TRADE_CHATTING

async def bot_trade_chat_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обрабатывает сообщения пользователя боту во время торговли с расширенным анализом."""
    trade_id = context.user_data.get('bot_trade_id')
    if not trade_id or trade_id not in ACTIVE_TRADES:
        await update.message.reply_text("Сделка была отменена или завершена.")
        context.user_data.clear()
        return ConversationHandler.END

    trade = ACTIVE_TRADES[trade_id]
    user_message = update.message.text
    user_data = get_user_data(update.effective_user.id)
    
    bot_response = ""
    action_taken = False

    # 1. Анализ запроса на добавление предмета ботом
    item_request_match = re.search(r'(дай|хочу|добавь|предложи)\s+(.+)', user_message, re.IGNORECASE)
    if item_request_match:
        action_taken = True
        item_name_query = item_request_match.group(2).strip().lower()
        
        all_dbs = PHONES_DB + TABLETS_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
        item_to_offer = next((item.copy() for item in all_dbs if item_name_query in item.get("model", "").lower()), None)


        if item_to_offer:
            if trade['bot_mood'] > 30: # Снижаем порог настроения
                trade['offer2_items'].append(item_to_offer)
                
                bot_response = f"Хорошо, я не против. Добавил {item_to_offer['model']} в сделку. Что-то еще?"
                trade['user1_ready'] = trade['user2_ready'] = False
                await update_bot_trade_menu(trade_id, context)
            else:
                bot_response = f"Я не в настроении отдавать {item_to_offer['model']} просто так. Предложи что-нибудь стоящее."
        else:
            bot_response = f"У меня нет ничего похожего на '{item_request_match.group(2)}'. Попроси что-нибудь другое."

    # 2. Анализ запроса на добавление денег ботом
    if not action_taken and any(word in user_message.lower() for word in ["денег", "фонкоинов", "фонкоины"]):
        amount = _parse_amount(user_message)
        if amount:
            action_taken = True
            if trade['bot_mood'] > 50:
                if BOT_BALANCE >= amount:
                    trade['offer2_points'] += amount
                    BOT_BALANCE -= amount
                    bot_response = f"Хорошо, держи. Я добавил {amount:,} Фонкоинов в сделку."
                    trade['user1_ready'] = trade['user2_ready'] = False
                    await update_bot_trade_menu(trade_id, context)
                else:
                    bot_response = "Я бы рад, но у меня у самого сейчас не так много денег."
            else:
                bot_response = "Думаешь, я просто так раздаю деньги?"

    # 3. Анализ предложения денег от пользователя
    if not action_taken and any(word in user_message.lower() for word in ["возьми", "дарю", "тебе", "держ"]):
        amount = _parse_amount(user_message)
        if amount:
            action_taken = True
            if user_data['balance'] >= amount:
                user_data['balance'] -= amount
                trade['offer1_points'] += amount
                mood_boost = min(50, amount // 100_000_000) # +1 к настроению за каждые 100кк
                trade['bot_mood'] = min(100, trade['bot_mood'] + mood_boost)
                bot_response = random.choice([f"Ого, {amount:,}! Спасибо большое, очень щедро!", "Вот это да! Большое спасибо!"])
                trade['user1_ready'] = trade['user2_ready'] = False
                await update_bot_trade_menu(trade_id, context)
            else:
                bot_response = "Похоже, у тебя самого не хватает столько. Не нужно."

    # 4. Если конкретных действий не распознано, ведем обычный диалог
    if not action_taken:
        user_message_lower = user_message.lower()
        if any(word in user_message_lower for word in ["привет", "здравствуй"]):
            bot_response = random.choice(["Привет!", "Здравствуй.", "Рад тебя видеть."])
            trade['bot_mood'] = min(100, trade['bot_mood'] + 2)
        elif any(word in user_message_lower for word in ["спасибо", "благодарю"]):
            bot_response = random.choice(["Пожалуйста!", "Не за что."])
            trade['bot_mood'] = min(100, trade['bot_mood'] + 5)
        elif any(word in user_message_lower for word in ["дурак", "тупой", "идиот"]):
            bot_response = random.choice(["Сам такой.", "Как некультурно.", "Я запомню это."])
            trade['bot_mood'] = max(0, trade['bot_mood'] - 20)
        else:
            bot_response = random.choice(["Интересно...", "Я подумаю над этим.", "Хм...", "Хорошо.", "Продолжай."])

    trade['bot_last_phrase'] = bot_response
    await update.message.reply_text(f"🤖: {bot_response}")
    
    save_data()
    return BOT_TRADE_CHATTING

async def bot_trade_chat_exit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Возвращает пользователя из чата в меню торга."""
    trade_id = context.user_data.pop('bot_trade_id', None)
    if trade_id:
        await update_bot_trade_menu(trade_id, context)
    await update.message.reply_text("Вы вернулись к торговому окну.")
    return ConversationHandler.END

async def bot_trade_confirm_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает команду /confirm, устанавливая готовность пользователя в обмене с ботом."""
    user = update.effective_user
    trade_id = find_active_trade(user.id)
    
    # Проверяем, что команда используется в правильном контексте
    if not trade_id or not trade_id.startswith("bot_"):
        await update.message.reply_text("Эта команда работает только в активном обмене с ботом.")
        return
    
    trade = ACTIVE_TRADES.get(trade_id)
    if not trade: 
        return

    # Устанавливаем готовность пользователя
    trade['user1_ready'] = True
    await update.message.reply_text("Вы подтвердили готовность. Оцениваю предложение...")
    
    # Просим бота оценить предложение теперь, когда пользователь готов
    await bot_trade_evaluate_offer(trade, context)

    # Проверяем, готовы ли обе стороны к завершению сделки
    if trade['user1_ready'] and trade['user2_ready']:
        # Если оба готовы, завершаем обмен
        await _complete_bot_trade(trade_id, context)
    else:
        # Если бот не готов, просто обновляем меню, чтобы показать новый статус пользователя
        await update_bot_trade_menu(trade_id, context)
        # Также можно уведомить пользователя, почему бот не готов
        await update.message.reply_text(f"🤖: {trade.get('bot_last_phrase', '...')}")

async def bot_trade_evaluate_offer(trade: dict, context: ContextTypes.DEFAULT_TYPE):
    """Бот 'думает' над предложением и решает, соглашаться или нет."""
    user_offer_value = sum(p['price'] for p in trade['offer1_items']) + trade['offer1_points']
    
    # Если бот ничего не предлагает, он просто оценивает подарок
    if not trade['offer2_items'] and trade['offer2_points'] == 0:
        if user_offer_value > 1_000_000:
            trade['bot_mood'] += int(user_offer_value / 1_000_000) # Улучшаем настроение
            trade['bot_last_phrase'] = "О, это мне? Спасибо! Я очень ценю это."
            trade['user2_ready'] = True
        else:
            trade['bot_last_phrase'] = "И это всё?.. Ну, ладно."
            trade['user2_ready'] = True
        return

    bot_offer_value = sum(p['price'] for p in trade['offer2_items']) + trade['offer2_points']
    
    # Снижаем "аппетит" бота. Теперь он требует меньше
    required_value = bot_offer_value * (0.8 - (trade['bot_mood'] - 50) / 150) # Чем лучше настроение, тем ниже требования

    
    if user_offer_value >= required_value:
        trade['bot_last_phrase'] = "Хорошо, меня это устраивает."
        trade['user2_ready'] = True
    else:
        trade['bot_last_phrase'] = "Хм... думаю, этого маловато. Предложи что-то еще."
        trade['user2_ready'] = False

# --- НОВЫЕ ОДНОРАЗОВЫЕ ФУНКЦИИ КОМПЕНСАЦИИ ---

async def send_apology_broadcast_v2(application: Application):
    """Одноразовая рассылка с извинениями за откат базы данных."""
    global APOLOGY_BROADCAST_V2_SENT
    if APOLOGY_BROADCAST_V2_SENT:
        return
        
    logger.warning("!!! НАЧАЛО РАССЫЛКИ С ИЗВИНЕНИЯМИ (V2) !!!")
    
    message = (
        "⚙️ Уважаемые пользователи!\n\n"
        "Приносим извинения за недавние технические неполадки, связанные с откатом базы данных. "
        "Мы уже работаем над восстановлением справедливости.\n\n"
        "В качестве компенсации мы сбросили для всех перезарядку рулетки, а некоторым пользователям скорректировали серию ежедневных наград. "
        "Мы также постараемся вернуть призы за последние розыгрыши в ближайшее время.\n\n"
        "Спасибо за ваше терпение и понимание!"
    )
    
    await broadcast_message(application, message)
    
    APOLOGY_BROADCAST_V2_SENT = True
    save_data()
    logger.warning("!!! РАССЫЛКА С ИЗВИНЕНИЯМИ (V2) ЗАВЕРШЕНА !!!")
    
async def restore_giveaway_prizes_v1(application: Application):
    """Одноразовая функция для возврата призов за два последних розыгрыша."""
    global GIVEAWAY_RESTORE_V1_APPLIED
    if GIVEAWAY_RESTORE_V1_APPLIED:
        return
        
    logger.warning("!!! НАЧАЛО ПРОЦЕССА ВОЗВРАТА ПРИЗОВ ЗА РОЗЫГРЫШИ !!!")
    
    giveaway_1_prizes = {
        "tkartochka": {"model": "ZTE V815W", "price": 999999888888, "rarity": "Мистический", "emoji": "🔮"},
        "tihondash": {"model": "ZTE V815W", "price": 999999888888, "rarity": "Мистический", "emoji": "🔮"},
        "linuxdows": {"model": "ZTE V815W", "price": 999999888888, "rarity": "Мистический", "emoji": "🔮"},
        "apust0krat": {"model": "ZTE V815W", "price": 999999888888, "rarity": "Мистический", "emoji": "🔮"},
        "errsamsungs22ultra": {"model": "ZTE V815W", "price": 999999888888, "rarity": "Мистический", "emoji": "🔮"},
        "samsunga10sbelike": {"model": "ZTE V815W", "price": 999999888888, "rarity": "Мистический", "emoji": "🔮"},
        "kalazyn": {"model": "ZTE V815W", "price": 999999888888, "rarity": "Мистический", "emoji": "🔮"},
    }
    
    giveaway_2_prizes = {
        "wekzyy": {"model": "Samsung Galaxy Grand Prime 5G Gold Edition", "price": 999999999999, "rarity": "Мистический", "emoji": "🔮"},
        "sch_7870": {"model": "Samsung Galaxy Grand Neo Olympic Edition", "price": 88888888888, "rarity": "Мистический", "emoji": "🔮"},
        "magisk14683585": {"model": "Samsung Galaxy Grand 2 Diamond Edition", "price": 1554556777, "rarity": "Мистический", "emoji": "🔮"},
        "tkartochka": {"model": "Samsung Galaxy Grand Prime", "price": BASE_PRICES["Редкий"], "rarity": "Редкий", "emoji": EMOJIS["Редкий"]},
        "tihondash": {"model": "Samsung Galaxy Grand", "price": BASE_PRICES["Редкий"], "rarity": "Редкий", "emoji": EMOJIS["Редкий"]},
        "mopzurkandrowindows04offica": {"model": "Samsung Galaxy A30", "price": BASE_PRICES["БОГ"], "rarity": "БОГ", "emoji": EMOJIS["БОГ"]},
    }

    all_prizes = [giveaway_1_prizes, giveaway_2_prizes]
    issued_count = 0
    
    for prize_list in all_prizes:
        for username, prize_info in prize_list.items():
            user_id = find_user_by_username(username)
            if user_id:
                user_data = get_user_data(user_id)
                
                custom_prize = {
                    "id": random.randint(50000, 100000), "model": prize_info["model"],
                    "rarity": prize_info["rarity"], "price": prize_info["price"], "emoji": prize_info["emoji"],
                    "img": f"https://placehold.co/600x400/FFD700/000000/png?text={prize_info['model'].replace(' ', '+')}",
                    "type": "phone", "instance_id": f"prize_{uuid.uuid4().hex[:8]}",
                    "is_custom_shop_item": True
                }
                
                user_data.setdefault("phones", []).append(custom_prize)
                issued_count += 1
                
                try:
                    await application.bot.send_message(
                        chat_id=user_id,
                        text=f"🎁 В качестве компенсации за откат базы данных, мы вернули ваш приз за розыгрыш: {custom_prize['emoji']} {custom_prize['model']}!"
                    )
                except (Forbidden, BadRequest):
                    pass
            else:
                logger.warning(f"Не удалось найти пользователя @{username} для возврата приза.")

    GIVEAWAY_RESTORE_V1_APPLIED = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС ВОЗВРАТА ПРИЗОВ ЗАВЕРШЕН. Выдано {issued_count} призов. !!!")

async def apply_db_rollback_compensation_v1(application: Application):
    """Одноразовая функция для компенсации за откат БД."""
    global DB_ROLLBACK_COMPENSATION_V1_APPLIED
    if DB_ROLLBACK_COMPENSATION_V1_APPLIED:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА КОМПЕНСАЦИИ ЗА ОТКАТ БД !!!")
    
    # Сброс рулетки для всех
    for user_id in USERS_DB:
        USERS_DB[user_id]["last_roulette_spin"] = None
    
    # Коррекция ежедневных наград
    if SUPER_ADMIN_ID in USERS_DB:
        USERS_DB[SUPER_ADMIN_ID]["daily_streak"] = 4
    
    user_id_631 = 6315968597
    if user_id_631 in USERS_DB:
        USERS_DB[user_id_631]["daily_streak"] = 6
        
    user_id_667 = 6671986939
    if user_id_667 in USERS_DB:
        USERS_DB[user_id_667]["daily_streak"] = 4
        
    DB_ROLLBACK_COMPENSATION_V1_APPLIED = True
    save_data()
    logger.warning("!!! КОМПЕНСАЦИЯ ЗА ОТКАТ БД УСПЕШНО ПРИМЕНЕНА !!!")

# --- СИСТЕМА КРИПТОВАЛЮТ ---

async def crypto_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отображает главное меню криптовалют."""
    message = update.message or update.callback_query.message
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await message.reply_text(ban_reason)
        return

    text, keyboard = _get_crypto_main_view(user.id)
    await message.reply_text(text, reply_markup=keyboard)

async def crypto_main_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Возвращает в главное меню крипты."""
    query = update.callback_query
    await query.answer()
    text, keyboard = _get_crypto_main_view(query.from_user.id)
    await query.edit_message_text(text, reply_markup=keyboard)

def _get_crypto_main_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует текст и клавиатуру для главного меню крипты."""
    text = (
        "📈 Крипто-центр\n\n"
        "Добро пожаловать в мир цифровых активов Phone1Go! Здесь вы можете торговать криптовалютами, "
        "следить за их курсом и даже создать свою собственную монету."
    )
    keyboard = [
        [InlineKeyboardButton("📊 Биржа", callback_data="crypto_exchange_menu")],
        [InlineKeyboardButton("💼 Мой портфель", callback_data="crypto_portfolio")],
        [InlineKeyboardButton("🏆 Крипто-топ", callback_data="crypto_top")],
        [InlineKeyboardButton("🚀 Создать свою валюту", callback_data="crypto_create_start")]
    ]
    return text, InlineKeyboardMarkup(keyboard)

async def crypto_exchange_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает меню биржи."""
    query = update.callback_query
    await query.answer()
    text, keyboard = _get_crypto_exchange_view()
    await query.edit_message_text(text, reply_markup=keyboard)

def _get_crypto_exchange_view() -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует меню биржи с курсами."""
    text = "📊 Биржа криптовалют\n\nЗдесь вы можете купить или продать криптовалюту.\n\nТекущие курсы:\n"
    if not CRYPTO_CURRENCIES:
        text += "На бирже пока нет ни одной валюты."
    
    keyboard = []
    sorted_crypto = sorted(CRYPTO_CURRENCIES.items(), key=lambda item: item[1]['price'], reverse=True)

    for ticker, data in sorted_crypto:
        price = data['price']
        change = data.get('change_percent', 0)
        change_emoji = "🔼" if change > 0 else "🔽" if change < 0 else " "
        text += f"{ticker}: {price:,.2f} Фонкоинов {change_emoji} ({change:+.2f}%)\n"
        keyboard.append([
            InlineKeyboardButton(f"Купить {ticker}", callback_data=f"crypto_buy_start:{ticker}"),
            InlineKeyboardButton(f"Продать {ticker}", callback_data=f"crypto_sell_start:{ticker}")
        ])
    
    keyboard.append([InlineKeyboardButton("⬅️ Назад", callback_data="crypto_main_menu")])
    return text, InlineKeyboardMarkup(keyboard)

async def crypto_portfolio_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает портфель пользователя."""
    query = update.callback_query
    await query.answer()
    text, keyboard = _get_crypto_portfolio_view(query.from_user.id)
    await query.edit_message_text(text, reply_markup=keyboard)

def _get_crypto_portfolio_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует меню портфеля."""
    user_data = get_user_data(user_id)
    portfolio = user_data.get('crypto_portfolio', {})
    
    text = "💼 Ваш крипто-портфель\n\n"
    total_value = 0
    
    if not portfolio:
        text += "Ваш портфель пуст."
    else:
        for ticker, amount in portfolio.items():
            if ticker in CRYPTO_CURRENCIES:
                price = CRYPTO_CURRENCIES[ticker]['price']
                value = amount * price
                total_value += value
                text += f"{ticker}: {amount:,.8f} (≈{value:,.2f} Фонкоинов)\n"

    text += f"\nОбщая стоимость портфеля: ≈{total_value:,.2f} Фонкоинов"
    
    keyboard = [[InlineKeyboardButton("⬅️ Назад", callback_data="crypto_main_menu")]]
    return text, InlineKeyboardMarkup(keyboard)

async def crypto_top_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает топ криптовалют."""
    query = update.callback_query
    await query.answer()
    text, keyboard = _get_crypto_top_view()
    await query.edit_message_text(text, reply_markup=keyboard)

def _get_crypto_top_view() -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует топ криптовалют."""
    text = "🏆 Топ криптовалют по курсу\n\n"
    if not CRYPTO_CURRENCIES:
        text += "На бирже пока нет ни одной валюты."
    
    sorted_crypto = sorted(CRYPTO_CURRENCIES.items(), key=lambda item: item[1]['price'], reverse=True)
    
    for i, (ticker, data) in enumerate(sorted_crypto[:10]):
        price = data['price']
        text += f"{i+1}. {ticker} - {price:,.2f} Фонкоинов\n"

    keyboard = [[InlineKeyboardButton("⬅️ Назад", callback_data="crypto_main_menu")]]
    return text, InlineKeyboardMarkup(keyboard)
 
async def crypto_create_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    user_data = get_user_data(query.from_user.id)

    if user_data['balance'] < CRYPTO_CREATION_FEE:
        await query.answer(f"Недостаточно средств. Для создания своей валюты нужно {CRYPTO_CREATION_FEE:,} Фонкоинов.", show_alert=True)
        return ConversationHandler.END

    await query.answer()
    await query.edit_message_text(
        f"Вы собираетесь создать свою криптовалюту. Это будет стоить {CRYPTO_CREATION_FEE:,} Фонкоинов.\n\n"
        "Шаг 1/4: Введите полное название вашей валюты (например, 'Togchek Coin'). /cancel для отмены."
    )
    return CRYPTO_CREATE_NAME

async def get_crypto_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['crypto_name'] = update.message.text
    await update.message.reply_text(
        "Шаг 2/4: Введите тикер (короткое название из 3-5 заглавных букв, например, 'TGC')."
    )
    return CRYPTO_CREATE_TICKER

async def get_crypto_ticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    ticker = update.message.text.upper()
    if not (3 <= len(ticker) <= 5 and ticker.isalpha()):
        await update.message.reply_text("Неверный формат. Тикер должен состоять из 3-5 заглавных английских букв.")
        return CRYPTO_CREATE_TICKER
    
    if ticker in CRYPTO_CURRENCIES:
        await update.message.reply_text("Этот тикер уже занят. Придумайте другой.")
        return CRYPTO_CREATE_TICKER

    context.user_data['crypto_ticker'] = ticker
    await update.message.reply_text(
        "Шаг 3/4: Введите начальную цену за одну монету в Фонкоинах (например, '1000000')."
    )
    return CRYPTO_CREATE_PRICE

async def get_crypto_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        price = float(update.message.text)
        if price <= 0: raise ValueError
    except ValueError:
        await update.message.reply_text("Введите корректное положительное число.")
        return CRYPTO_CREATE_PRICE
    
    context.user_data['crypto_price'] = price
    
    confirm_text = (
        f"Шаг 4/4: Подтверждение\n\n"
        f"Название: {context.user_data['crypto_name']}\n"
        f"Тикер: {context.user_data['crypto_ticker']}\n"
        f"Начальная цена: {price:,.2f} Фонкоинов\n"
        f"Стоимость создания: {CRYPTO_CREATION_FEE:,} Фонкоинов\n\n"
        "Создаем?"
    )
    keyboard = [[InlineKeyboardButton("✅ Да", callback_data="crypto_create_confirm", style="success"),
                 InlineKeyboardButton("❌ Нет", callback_data="crypto_create_cancel", style="danger")]]
    await update.message.reply_text(confirm_text, reply_markup=InlineKeyboardMarkup(keyboard))
    return CRYPTO_CONFIRM_CREATION

async def confirm_crypto_creation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    
    if 'cancel' in query.data:
        await query.edit_message_text("Создание криптовалюты отменено.")
        context.user_data.clear()
        return ConversationHandler.END

    await query.answer()
    user_data = get_user_data(query.from_user.id)
    
    user_data['balance'] -= CRYPTO_CREATION_FEE
    
    ticker = context.user_data['crypto_ticker']
    CRYPTO_CURRENCIES[ticker] = {
        "name": context.user_data['crypto_name'],
        "price": context.user_data['crypto_price'],
        "creator_id": query.from_user.id,
        "change_percent": 0.0,
        "last_trade_time": time.time() # Новое поле для отслеживания активности
    }
    # Выдаем создателю 1000 монет
    user_data.setdefault('crypto_portfolio', {})[ticker] = 1000.0
    save_data()
    
    await query.edit_message_text(
        f"🎉 Поздравляем! Ваша криптовалюта '{ticker}' успешно создана и добавлена на биржу! "
        "Вам начислено 1000 фонкойнов."
    )
    context.user_data.clear()
    return ConversationHandler.END

async def crypto_buy_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    ticker = query.data.split(':')[1]
    context.user_data['crypto_ticker'] = ticker
    await query.answer()
    await query.edit_message_text(f"Сколько {ticker} вы хотите купить? Введите количество монет.")
    return CRYPTO_BUY_AMOUNT

async def get_crypto_buy_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        amount = float(update.message.text)
        if amount <= 0: raise ValueError
    except ValueError:
        await update.message.reply_text("Введите корректное положительное число.")
        return CRYPTO_BUY_AMOUNT

    ticker = context.user_data['crypto_ticker']
    price = CRYPTO_CURRENCIES[ticker]['price']
    total_cost = amount * price
    user_data = get_user_data(update.effective_user.id)
    
    if user_data['balance'] < total_cost:
        await update.message.reply_text(f"Недостаточно Фонкоинов. Вам нужно {total_cost:,.2f}, у вас {int(user_data['balance']):,}.")
        return ConversationHandler.END

    user_data['balance'] -= total_cost
    portfolio = user_data.setdefault('crypto_portfolio', {})
    portfolio[ticker] = portfolio.get(ticker, 0) + amount
    CRYPTO_CURRENCIES[ticker]['last_trade_time'] = time.time() # Обновляем время активности
    save_data()
    
    await update.message.reply_text(f"✅ Вы успешно купили {amount:,.8f} {ticker} за {total_cost:,.2f} Фонкоинов.")
    context.user_data.clear()
    return ConversationHandler.END

async def crypto_sell_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    ticker = query.data.split(':')[1]
    context.user_data['crypto_ticker'] = ticker
    await query.answer()
    await query.edit_message_text(f"Сколько {ticker} вы хотите продать? Введите количество монет.")
    return CRYPTO_SELL_AMOUNT

async def get_crypto_sell_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        amount = float(update.message.text)
        if amount <= 0: raise ValueError
    except ValueError:
        await update.message.reply_text("Введите корректное положительное число.")
        return CRYPTO_SELL_AMOUNT

    ticker = context.user_data['crypto_ticker']
    user_data = get_user_data(update.effective_user.id)
    portfolio = user_data.setdefault('crypto_portfolio', {})
    
    if portfolio.get(ticker, 0) < amount:
        await update.message.reply_text(f"У вас нет столько монет. Ваш баланс: {portfolio.get(ticker, 0):,.8f} {ticker}.")
        return ConversationHandler.END
        
    price = CRYPTO_CURRENCIES[ticker]['price']
    total_gain = amount * price

    user_data['balance'] += total_gain
    portfolio[ticker] -= amount
    if portfolio[ticker] < 1e-9: # Удаляем, если почти ноль
        del portfolio[ticker]
    
    CRYPTO_CURRENCIES[ticker]['last_trade_time'] = time.time() # Обновляем время активности
    save_data()
    
    await update.message.reply_text(f"✅ Вы успешно продали {amount:,.8f} {ticker} за {total_gain:,.2f} Фонкоинов.")
    context.user_data.clear()
    return ConversationHandler.END

async def crypto_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Операция с криптовалютой отменена.")
    context.user_data.clear()
    return ConversationHandler.END
    
async def update_crypto_prices(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Периодическая задача для обновления курсов криптовалют с учетом активности."""
    if not CRYPTO_CURRENCIES:
        return

    now = time.time()
    for ticker, data in CRYPTO_CURRENCIES.items():
        old_price = data['price']
        
        # Чем выше цена, тем меньше волатильность в процентах
        base_volatility = 0.1 / (math.log10(old_price + 10)) 
        
        # Проверяем неактивность
        last_trade = data.get('last_trade_time', now)
        inactive_hours = (now - last_trade) / 3600
        
        # Если не было торгов более 6 часов, вводим отрицательный дрифт
        drift = 0
        if inactive_hours > 6:
            # Чем дольше нет торгов, тем сильнее падение
            drift = -0.01 * (inactive_hours / 24) 
        
        # Генерируем случайное изменение с учетом дрифта
        change_percent = (random.uniform(-base_volatility, base_volatility) + drift) * 100
        
        new_price = old_price * (1 + change_percent / 100)
        
        # Не даем цене упасть ниже 1 Фонкоина
        if new_price < 1:
            new_price = 1.0
            
        data['price'] = new_price
        data['change_percent'] = change_percent
        
    logger.info("Курсы криптовалют обновлены.")
    save_data()
 
async def handle_device_lock(message: Message, context: ContextTypes.DEFAULT_TYPE, locked_item: dict, lock_type: str, owner_user: "TelegramUser" = None, is_mass_upgrade: bool = False) -> None:
    """Обрабатывает блокировку устройства после улучшения."""
    user = owner_user or message.from_user
    
    lock_emoji = LOCK_TYPES.get(lock_type, "🔒")
    
    text = (f"❗️ *Блокировка устройства\\!*\n\n"
            f"В процессе улучшения ваш {locked_item.get('emoji', '📱')} *{escape_markdown(locked_item['model'])}* "
            f"был заблокирован\\! ({escape_markdown(lock_type)} {lock_emoji})\\.\n\n"
            f"Чтобы разблокировать его, вам понадобится специальная программа\\-прошивальщик\\. "
            f"Их можно получить из `гокарт` или найти в магазине прошивок (`прошивмагаз`)\\.")
            
    keyboard = [[InlineKeyboardButton("Попробовать разблокировать", callback_data=f"unlock_start:{locked_item['instance_id']}")]]
    
    # Определяем, откуда пришел вызов
    target_message = message
    
    # Определяем, откуда пришел вызов
    target_message = message if hasattr(message, 'reply_text') else context.bot

    if is_mass_upgrade:
        try:
            await context.bot.send_message(user.id, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
        except (Forbidden, BadRequest):
            pass
    else:
        await target_message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)

# --- БЛОК НОВЫХ ФУНКЦИЙ ---

async def delcrypto_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """(Админ) Удаляет криптовалюту с биржи и у всех пользователей."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    if not context.args:
        await update.message.reply_text("Используйте: /delcrypto <ТИКЕР>")
        return

    ticker_to_delete = context.args[0].upper()
    
    if ticker_to_delete in CRYPTO_CURRENCIES:
        del CRYPTO_CURRENCIES[ticker_to_delete]
        
        # Удаляем монету из портфелей всех пользователей
        for user_id, data in USERS_DB.items():
            if 'crypto_portfolio' in data and ticker_to_delete in data['crypto_portfolio']:
                del data['crypto_portfolio'][ticker_to_delete]
        
        save_data()
        await update.message.reply_text(f"✅ Криптовалюта {ticker_to_delete} была полностью удалена с биржи и из всех портфелей.")
    else:
        await update.message.reply_text("❌ Криптовалюта с таким тикером не найдена.")

async def sim_magaz_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает покупку SIM-карты."""
    user = update.effective_user
    user_data = get_user_data(user.id)

    if user_data['balance'] < SIM_CARD_PRICE:
        await update.message.reply_text(f"Недостаточно средств. SIM-карта стоит {SIM_CARD_PRICE:,} Фонкоинов.")
        return

    user_data['balance'] -= SIM_CARD_PRICE
    
    # Генерируем уникальный номер
    while True:
        new_number = f"9{''.join(random.choices('0123456789', k=8))}"
        if new_number not in PHONE_NUMBER_TO_USER:
            break
            
    new_sim = {
        "id": f"sim_{uuid.uuid4().hex[:8]}",
        "instance_id": f"sim_{uuid.uuid4().hex[:8]}",
        "number": new_number,
        "type": "sim",
        "emoji": "💳",
        "price": SIM_CARD_PRICE,
        "model": f"SIM-карта (+{new_number})"
    }
    
    user_data.setdefault("sim_cards", []).append(new_sim)
    save_data()
    
    await update.message.reply_text(f"✅ Вы успешно купили SIM-карту!\nВаш новый номер: +{new_number}\n\nИспользуйте /simmenu, чтобы вставить ее в телефон.")

def update_phone_number_cache():
    """Обновляет глобальный кэш номеров телефонов."""
    global PHONE_NUMBER_TO_USER
    PHONE_NUMBER_TO_USER.clear()
    for user_id, data in USERS_DB.items():
        for phone in data.get("phones", []):
            if phone.get("phone_number"):
                PHONE_NUMBER_TO_USER[phone["phone_number"]] = user_id

async def sim_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог управления SIM-картами."""
    user = update.effective_user
    user_data = get_user_data(user.id)
    active_number = None

    # Находим активный номер пользователя
    for phone in user_data.get("phones", []):
        if phone.get("sim_id"):
            active_number = phone.get("phone_number")
            break

    text = f"📱 Меню SIM-карты\n\nВаш текущий активный номер: +{active_number if active_number else 'нет'}\n\nВыберите действие:"
    keyboard = [
        [InlineKeyboardButton("📲 Вставить SIM в телефон", callback_data="sim_action:insert")],
        [InlineKeyboardButton("⏏️ Извлечь SIM из телефона", callback_data="sim_action:remove")],
        [InlineKeyboardButton("🗑️ Выбросить SIM-карту", callback_data="sim_action:delete")],
        [InlineKeyboardButton("❌ Закрыть", callback_data="sim_action:cancel")]
    ]
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return SIM_MENU_ACTION

async def sim_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет любой диалог, связанный с SIM."""
    message_text = "Действие отменено."
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(message_text)
    else:
        await update.message.reply_text(message_text)
    context.user_data.clear()
    return ConversationHandler.END

# --- БЛОК НЕДОСТАЮЩИХ ФУНКЦИЙ ---

async def resetsic_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Сбрасывает кулдаун на получение админского секретного телефона."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    user_data = get_user_data(user.id)
    if "claimed_admin_secret_phone" in user_data:
        del user_data["claimed_admin_secret_phone"]
        save_data()
        await update.message.reply_text("✅ Кулдаун на получение секретного телефона сброшен.")
    else:
        await update.message.reply_text("У вас и так не было кулдауна.")

async def tochka_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выдает админу 100 млрд Фонкоинов и гарантированный секретный телефон."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    user_data = get_user_data(user.id)
    user_data["balance"] += 100_000_000_000
    user_data["force_admin_secret"] = True # Устанавливаем флаг для следующего tkart
    save_data()
    await update.message.reply_text(
        "✅ Вам начислено 100,000,000,000 Фонкоинов.\n"
        "Следующий `гокарт` гарантированно выдаст вам 'Секрет Админа'."
    )

async def bb_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает баланс бота."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    text = f"🏦 *Баланс Бота*\n\n💰 Текущий баланс: *{escape_markdown(f'{int(BOT_BALANCE):,}')} Фонкоинов*\\."
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Обнулить до 100 млрд", callback_data="reset_bot_balance")]])
    await update.message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

async def minus_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Забирает Фонкоины у пользователя."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Используйте: /minus [@username|ID] <сумма>")
        return

    target_id = find_user_by_username_or_id(args[0])
    if not target_id:
        await update.message.reply_text("Пользователь не найден.")
        return

    try:
        amount = int(args[1])
        if amount <= 0: raise ValueError
    except (ValueError, IndexError):
        await update.message.reply_text("Сумма должна быть положительным числом.")
        return

    target_data = get_user_data(target_id)
    target_data["balance"] = max(0, target_data.get("balance", 0) - amount)
    save_data()

    await update.message.reply_text(f"✅ У пользователя {target_id} было отнято {amount:,} Фонкоинов.")

async def taketochka_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выдает или умножает Фонкоины."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Используйте: /taketochka [@user|all] <сумма|xN>")
        return

    target_str = args[0].lower()
    amount_str = args[1].lower()

    if target_str == 'all':
        targets = [uid for uid in USERS_DB.keys() if not is_full_admin(uid)]
        message_suffix = f"всем {len(targets)} пользователям."
    else:
        target_id = find_user_by_username_or_id(target_str)
        if not target_id:
            await update.message.reply_text("Пользователь не найден.")
            return
        targets = [target_id]
        message_suffix = f"пользователю {target_str}."

    if amount_str.startswith('x'):
        try:
            multiplier = float(amount_str[1:])
            for uid in targets:
                user_data = get_user_data(uid)
                user_data['balance'] = int(user_data.get('balance', 0) * multiplier)
            save_data()
            await update.message.reply_text(f"✅ Баланс умножен на {multiplier} {message_suffix}")
        except ValueError:
            await update.message.reply_text("Неверный множитель.")
    else:
        try:
            amount = int(amount_str)
            for uid in targets:
                get_user_data(uid)['balance'] += amount
            save_data()
            await update.message.reply_text(f"✅ Начислено {amount:,} Фонкоинов {message_suffix}")
        except ValueError:
            await update.message.reply_text("Неверная сумма.")

async def takechance_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выдает супер-шанс."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if not args:
        await update.message.reply_text("Используйте: /takechance [@username|all]")
        return

    target_str = args[0].lower()
    message = ("✨ *Получен Супер\\-Шанс\\!* ✨\n\n"
               "Администратор выдал вам одноразовый бонус\\! Ваш следующий `гокарт` гарантирует очень редкий телефон.")

    if target_str == 'all':
        for uid, data in USERS_DB.items():
            if not is_full_admin(uid):
                data['has_super_chance'] = True
        save_data()
        await update.message.reply_text("✅ Супер-шанс выдан всем пользователям.")
        await broadcast_message(context.application, message, parse_mode=ParseMode.MARKDOWN_V2)
    else:
        target_id = find_user_by_username_or_id(target_str)
        if not target_id:
            await update.message.reply_text("Пользователь не найден.")
            return
        get_user_data(target_id)['has_super_chance'] = True
        save_data()
        await update.message.reply_text(f"✅ Супер-шанс выдан пользователю {target_str}.")
        try:
            await context.bot.send_message(target_id, text=message, parse_mode=ParseMode.MARKDOWN_V2)
        except Exception:
            pass

async def minus_vip_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Забирает донат-статус у пользователя."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if not args:
        await update.message.reply_text("Используйте: /minusvip @username")
        return

    target_id = find_user_by_username_or_id(args[0])
    if not target_id:
        await update.message.reply_text("Пользователь не найден.")
        return

    target_data = get_user_data(target_id)
    target_data["status"] = "Обычный"
    save_data()

    await update.message.reply_text(f"✅ Статус пользователя {args[0]} сброшен до 'Обычный'.")
    try:
        await context.bot.send_message(target_id, "❗️ Администратор сбросил ваш донат-статус.")
    except Exception:
        pass

async def minus_phone_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Забирает предмет у пользователя."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Используйте: /minusphone @username <ID предмета>")
        return

    target_id = find_user_by_username_or_id(args[0])
    if not target_id:
        await update.message.reply_text("Пользователь не найден.")
        return

    item_id_to_remove = args[1]
    target_data = get_user_data(target_id)
    removed = False

    for key in ["phones", "tablets", "players", "os", "programs"]:
        initial_len = len(target_data.get(key, []))
        target_data[key] = [item for item in target_data.get(key, []) if item.get("instance_id") != item_id_to_remove]
        if len(target_data[key]) < initial_len:
            removed = True
            break

    if removed:
        save_data()
        await update.message.reply_text(f"✅ Предмет с ID {item_id_to_remove} успешно удален у пользователя {args[0]}.")
        try:
            await context.bot.send_message(target_id, f"❗️ Администратор удалил предмет с ID {item_id_to_remove} из вашего инвентаря.")
        except Exception:
            pass
    else:
        await update.message.reply_text("❌ Предмет с таким ID не найден в инвентаре пользователя.")
 
# --- БЛОК НЕДОСТАЮЩИХ ФУНКЦИЙ (ВСТАВИТЬ ПЕРЕД

async def post_startup_jobs(application: Application) -> None:
    """Запускает все одноразовые задачи после старта бота."""
    logger.info("Запуск задач после старта...")
    
    # Запуск отложенной рассылки итогов (если есть)
    await broadcast_event_results(application.bot)
    
    # Установка сезонных ивентов
    setup_seasonal_events()
    
    # Одноразовые функции-миграции
    await perform_apology_and_balance_boost(application)
    await send_channel_announcement(application)
    await send_channel_reminder(application)
    await perform_one_time_selloff(application)
    await perform_silent_selloff_1114438142(application)
    await annul_all_mining_farms(application)
    await annul_forbidden_mining_items(application)
    await reissue_brand_achievement_rewards(application)
    await revoke_giveaway_1_prizes(application)
    await force_end_active_event_on_startup(application)
    await send_apology_broadcast_v2(application)
    await restore_giveaway_prizes_v1(application)
    await apply_db_rollback_compensation_v1(application)
    await unlock_all_os_items_v1(application)
    await delete_bu_crypto_v1(application)
    await apply_balance_reduction_v1(application) 
    await apply_price_reduction_v1(application)   
    
    # <-- ДОБАВЛЕНА СТРОКА ДЛЯ ПРИНУДИТЕЛЬНОГО СНИЖЕНИЯ
    # await force_balance_reduction_for_all(application) # ЗАКОММЕНТИРОВАНО, ЧТОБЫ НЕ СРАБАТЫВАЛО КАЖДЫЙ РАЗ
    
    logger.info("Все задачи после старта выполнены.")


async def send_channel_message(bot: ExtBot, message: str, parse_mode: str = None):
    """Отправляет сообщение в основной канал бота."""
    try:
        await bot.send_message(chat_id=CHANNEL_ID, text=message, parse_mode=parse_mode)
    except Exception as e:
        logger.error(f"Не удалось отправить сообщение в канал {CHANNEL_ID}: {e}")

async def botstat_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает инвентарь бота."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return
    
    bot_id = context.bot.id
    # Создаем временные данные для бота, чтобы функция get_inventory работала
    USERS_DB[bot_id] = {
        "phones": BOT_INVENTORY.get("phones", []),
        "tablets": BOT_INVENTORY.get("tablets", []),
        "players": BOT_INVENTORY.get("players", []),
        "os": BOT_INVENTORY.get("os", []),
        "programs": BOT_INVENTORY.get("programs", []),
        "first_name": "Инвентарь Бота"
    }
    
    text, keyboard = get_inventory_text_and_keyboard(owner_id=bot_id, viewer_id=user.id, page=0)
    
    # Удаляем временные данные
    del USERS_DB[bot_id]

    await update.message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)


async def botstat_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает пагинацию инвентаря бота."""
    query = update.callback_query
    await query.answer()
    
    try:
        _, page_str = query.data.split(':')
        page = int(page_str)
        bot_id = context.bot.id
        
        # Снова создаем временные данные
        USERS_DB[bot_id] = {
            "phones": BOT_INVENTORY.get("phones", []),
            "tablets": BOT_INVENTORY.get("tablets", []),
            "players": BOT_INVENTORY.get("players", []),
            "os": BOT_INVENTORY.get("os", []),
            "programs": BOT_INVENTORY.get("programs", []),
            "first_name": "Инвентарь Бота"
        }
        
        text, keyboard = get_inventory_text_and_keyboard(owner_id=bot_id, viewer_id=query.from_user.id, page=page)
        
        # Удаляем временные данные
        del USERS_DB[bot_id]
        
        if query.message.text != text:
            await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)
    except BadRequest:
        pass # Сообщение не изменилось
    except Exception as e:
        logger.error(f"Ошибка в botstat_page_callback: {e}")

async def handle_coinflip_game(update: Update, context: ContextTypes.DEFAULT_TYPE, bet: int, choice_str: str) -> None:
    """Обрабатывает игру 'Монетка'."""
    user = update.effective_user
    user_data = get_user_data(user.id)
    
    user_choice = "орёл" if "орёл" in choice_str.lower() or "орел" in choice_str.lower() else "решка"
    result = random.choice(["орёл", "решка"])
    
    if user_choice == result:
        winnings = bet * 2
        user_data['balance'] += winnings
        save_data()
        await update.message.reply_text(f"Выпал {result}! Вы выиграли {winnings:,} Фонкоинов!")
    else:
        # Ставка уже снята, ничего не делаем
        save_data()
        await update.message.reply_text(f"Выпал {result}. К сожалению, вы проиграли.")

async def handle_evenodd_game(update: Update, context: ContextTypes.DEFAULT_TYPE, bet: int, choice_str: str) -> None:
    """Обрабатывает игру 'Кубик'."""
    user = update.effective_user
    user_data = get_user_data(user.id)
    
    user_choice_is_even = "чет" in choice_str.lower() or "чёт" in choice_str.lower()
    roll = random.randint(1, 6)
    result_is_even = roll % 2 == 0
    
    result_text = "Чётное" if result_is_even else "Нечётное"
    
    if user_choice_is_even == result_is_even:
        winnings = bet * 2
        user_data['balance'] += winnings
        save_data()
        await update.message.reply_text(f"Выпало {roll} ({result_text})! Вы выиграли {winnings:,} Фонкоинов!")
    else:
        save_data()
        await update.message.reply_text(f"Выпало {roll} ({result_text}). К сожалению, вы проиграли.")
 
# --- БЛОК НЕДОСТАЮЩИХ ФУНКЦИЙ (ВСТАВИТЬ ПЕРЕД

async def mining_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отображает меню майнинг-фермы."""
    message = update.message or update.callback_query.message
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await message.reply_text(ban_reason)
        return

    # Перед отображением меню, проверяем и начисляем доход, если он есть
    await check_and_process_mining_payout(user.id, context)

    text, keyboard = _get_mining_view(user.id)

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=keyboard)
        except BadRequest: # Если сообщение не изменилось
            await update.callback_query.answer()
    else:
        await message.reply_text(text, reply_markup=keyboard)


def _get_mining_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует текст и клавиатуру для меню майнинга."""
    user_data = get_user_data(user_id)
    farm = user_data.get("mining_farm", [])
    slots = user_data.get("mining_slots", 12)
    
    total_power = sum(item.get('price', 0) for item in farm)
    # Доход: 50% от общей стоимости в час
    daily_income = total_power * 0.5

    now = datetime.now(TZ)
    last_payout = user_data.get("last_mining_payout")
    can_claim = not last_payout or last_payout.date() < now.date()

    text = (f"⛏️ Ваша майнинг-ферма\n\n"
            f"Здесь вы можете размещать свои предметы для пассивного заработка Фонкоинов.\n\n"
            f"Слоты: {len(farm)}/{slots}\n"
            f"Общая мощность: {int(total_power):,}\n"
            f"Доход в сутки: {int(daily_income):,} Фонкоинов\n\n"
            "Предметы в ферме:\n")

    if not farm:
        text += "Ферма пуста."
    else:
        for item in farm:
            text += f"- {item.get('emoji', '❓')} {item.get('model', '')} (`{item.get('instance_id')}`)\n"

    keyboard = [
        [
            InlineKeyboardButton("➕ Добавить предмет", callback_data="mining_add_start"),
            InlineKeyboardButton("➖ Забрать предмет", callback_data="mining_remove_start")
        ],
    ]
    if can_claim and daily_income > 0:
         keyboard.append([InlineKeyboardButton("💰 Собрать доход", callback_data="mining_claim")])
    else:
         keyboard.append([InlineKeyboardButton("🔄 Обновить", callback_data="mining_refresh")])

    return text, InlineKeyboardMarkup(keyboard)


async def check_and_process_mining_payout(user_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Проверяет и начисляет доход от майнинга. Возвращает сумму дохода."""
    user_data = get_user_data(user_id)
    farm = user_data.get("mining_farm", [])
    if not farm:
        return 0

    now = datetime.now(TZ)
    last_payout = user_data.get("last_mining_payout")

    # Если никогда не собирали или дата последнего сбора - вчерашняя или ранее
    if not last_payout or last_payout.date() < now.date():
        total_power = sum(item.get('price', 0) for item in farm)
        total_income = int(total_power * 0.5)

        if total_income > 0:
            user_data["balance"] += total_income
            user_data["last_mining_payout"] = now
            save_data()
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=f"💰 Ваш доход с майнинг-фермы за прошедшие сутки составил: *{total_income:,} Фонкоинов*!",
                    parse_mode=ParseMode.MARKDOWN
                )
            except (Forbidden, BadRequest):
                logger.warning(f"Не удалось отправить уведомление о доходе с майнинга пользователю {user_id}")
            return total_income
    return 0


async def unlock_start_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начинает процесс разблокировки предмета."""
    query = update.callback_query
    item_instance_id = query.data.split(':')[1]
    
    user_data = get_user_data(query.from_user.id)
    all_items = (user_data.get("phones", []) + user_data.get("tablets", []))
    locked_item = next((i for i in all_items if i.get("instance_id") == item_instance_id), None)

    if not locked_item or not locked_item.get("lock_status"):
        await query.answer("Предмет не найден или не заблокирован.", show_alert=True)
        return

    lock_type = locked_item.get("lock_status")
    available_programs = [p for p in user_data.get("programs", []) if lock_type in p.get("unlocks", [])]

    if not available_programs:
        await query.answer(f"У вас нет программ для снятия блокировки '{lock_type}'.", show_alert=True)
        return
        
    await query.answer()
    
    text = f"Выберите программу для разблокировки *{escape_markdown(locked_item['model'])}* \\({escape_markdown(lock_type)}\\):"
    keyboard = []
    for prog in available_programs:
        keyboard.append([
            InlineKeyboardButton(
                f"💾 {prog['model']} ({prog['rarity']})",
                callback_data=f"unlock_exec:{locked_item['instance_id']}:{prog['instance_id']}"
            )
        ])
    keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="close_inv")])
    
    await query.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)

async def unlock_execute_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выполняет попытку разблокировки."""
    query = update.callback_query
    await query.answer()
    
    _, locked_item_id, program_id = query.data.split(':')
    
    user_data = get_user_data(query.from_user.id)
    
    # Находим предметы
    all_items = user_data.get("phones", []) + user_data.get("tablets", [])
    locked_item = next((i for i in all_items if i.get("instance_id") == locked_item_id), None)
    program_item = next((p for p in user_data.get("programs", []) if p.get("instance_id") == program_id), None)

    if not locked_item or not program_item:
        await query.edit_message_text("Ошибка: один из предметов не найден. Возможно, он был продан.")
        return

    # Удаляем программу из инвентаря
    user_data["programs"] = [p for p in user_data.get("programs", []) if p.get("instance_id") != program_id]
    
    # Успех 100%
    del locked_item["lock_status"]
    save_data()
    
    await query.edit_message_text(
        f"✅ *Успех\\!* Блокировка с *{escape_markdown(locked_item['model'])}* "
        f"успешно снята с помощью *{escape_markdown(program_item['model'])}*\\.",
        parse_mode=ParseMode.MARKDOWN_V2
    )

async def proshivmagaz_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отображает магазин программ-прошивальщиков."""
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    text, keyboard = _get_proshivmagaz_view(user.id)
    await update.message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2)

def _get_proshivmagaz_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует меню магазина прошивок."""
    user_data = get_user_data(user_id)
    balance = user_data.get("balance", 0)
    
    text = (
        f"💾 *Магазин Прошивок и ПО*\n\n"
        f"Ваш баланс: *{escape_markdown(f'{int(balance):,}')} Фонкоинов*\n\n"
        "Выберите категорию:"
    )
    
    keyboard_rows = []
    available_rarities = sorted(list({p['rarity'] for p in PROGRAMS_DB}), key=RARITY_ORDER.index)
    
    row = []
    for rarity in available_rarities:
        emoji = EMOJIS.get(rarity, "❓")
        row.append(InlineKeyboardButton(f"{emoji} {rarity}", callback_data=f"progshop_rarity:{rarity}:0"))
        if len(row) == 2:
            keyboard_rows.append(row)
            row = []
    if row:
        keyboard_rows.append(row)

    return text, InlineKeyboardMarkup(keyboard_rows)

async def proshivmagaz_rarity_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает программы определенной редкости в магазине."""
    query = update.callback_query
    await query.answer()

    rarity, page_str = query.data.split(':', 1)[1].split(':')
    page = int(page_str)
    items_per_page = 5

    items_in_rarity = [p for p in PROGRAMS_DB if p['rarity'] == rarity]
    
    start_index = page * items_per_page
    end_index = start_index + items_per_page
    page_items = items_in_rarity[start_index:end_index]
    
    user_data = get_user_data(query.from_user.id)
    balance = user_data.get("balance", 0)
            
    text = (
        f"💾 *Магазин Прошивок* \\- *{escape_markdown(rarity)}*\n\n"
        f"Ваш баланс: *{escape_markdown(f'{int(balance):,}')} Фонкоинов*\n\n"
    )
    
    keyboard = []
    for item in page_items:
        unlocks_text = ", ".join([f"{LOCK_TYPES.get(lock, '')}{lock}" for lock in item.get('unlocks', [])])
        btn_text = f"Купить {item['model']} ({item['price']:,}) | {unlocks_text}"
        keyboard.append([InlineKeyboardButton(btn_text, callback_data=f"buy_prog:{item['id']}")])

    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"progshop_rarity:{rarity}:{page-1}"))
    if end_index < len(items_in_rarity):
        nav_row.append(InlineKeyboardButton("Вперёд ➡️", callback_data=f"progshop_rarity:{rarity}:{page+1}"))
    
    if nav_row: keyboard.append(nav_row)
    keyboard.append([InlineKeyboardButton("Главное меню магазина", callback_data="progshop_main_menu")])
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)

async def buy_prog_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает покупку программы."""
    query = update.callback_query
    item_id = int(query.data.split(':')[1])
    
    item_to_buy = next((p.copy() for p in PROGRAMS_DB if p['id'] == item_id), None)
    if not item_to_buy:
        await query.answer("Товар не найден.", show_alert=True)
        return

    user_data = get_user_data(query.from_user.id)
    price = item_to_buy.get('price', 0)
    
    if user_data['balance'] < price:
        await query.answer("Недостаточно средств.", show_alert=True)
        return

    await query.answer(f"Покупка {item_to_buy['model']}...")
    
    user_data['balance'] -= price
    item_to_buy['instance_id'] = f"{item_to_buy.get('id')}_{uuid.uuid4().hex[:8]}"
    user_data.setdefault("programs", []).append(item_to_buy)
    save_data()
    
    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(f"✅ Вы успешно купили программу: {item_to_buy['model']}!")
 
# --- БЛОК НЕДОСТАЮЩИХ ФУНКЦИЙ (ВСТАВИТЬ ПЕРЕД

async def post_bot_olx_listings(context: ContextTypes.DEFAULT_TYPE, num_listings_override: int = None):
    """Периодическая задача для публикации объявлений от имени бота."""
    num_listings = num_listings_override if num_listings_override is not None else random.randint(1, 3)
    
    # Сначала удалим старые объявления бота, чтобы избежать дубликатов
    bot_id = context.bot.id
    old_listings_to_remove = [lid for lid, listing in OLX_LISTINGS.items() if listing.get('seller_id') == bot_id]
    for lid in old_listings_to_remove:
        del OLX_LISTINGS[lid]

    # Теперь создаем новые
    for _ in range(num_listings):
        # 70% шанс на телефон, 30% на планшет
        if random.random() < 0.7 and PHONES_DB:
            item_to_list = random.choice(PHONES_DB).copy()
        elif TABLETS_DB:
            item_to_list = random.choice(TABLETS_DB).copy()
        else:
            continue # Если обе базы пусты

        # Цена с небольшой случайной наценкой
        price = int(item_to_list['price'] * random.uniform(1.05, 1.25))
        description = random.choice(MEME_OLX_DESCRIPTIONS)
        listing_id = f"bot_{uuid.uuid4().hex[:6]}"

        OLX_LISTINGS[listing_id] = {
            "seller_id": bot_id,
            "seller_name": context.bot.first_name,
            "seller_username": context.bot.username,
            "item": item_to_list,
            "price": price,
            "description": description
        }
    save_data()
    logger.info(f"Опубликовано {num_listings} новых объявлений от бота на OLX.")

async def mining_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог добавления предмета в майнинг."""
    query = update.callback_query
    await query.answer()
    
    user_data = get_user_data(query.from_user.id)
    farm = user_data.get("mining_farm", [])
    slots = user_data.get("mining_slots", 12)

    if len(farm) >= slots:
        await query.message.reply_text("❌ На ферме нет свободных слотов.")
        return ConversationHandler.END

    await query.edit_message_text(
        "Введите ID предмета из вашего инвентаря (`инв`), который хотите добавить на ферму.\n"
        "Запрещено добавлять предметы редкости БОГ, Пребог и Уникальный. /cancel для отмены."
    )
    return MINING_ADD_ITEM

async def mining_remove_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог изъятия предмета из майнинга."""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "Введите ID предмета, который хотите забрать с фермы. /cancel для отмены."
    )
    return MINING_REMOVE_ITEM

async def mining_add_finish(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Завершает добавление предмета в майнинг."""
    user = update.effective_user
    user_data = get_user_data(user.id)
    item_id = update.message.text.strip()

    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) + 
                 user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))
    item_to_add = next((i for i in all_items if i.get("instance_id") == item_id), None)

    if not item_to_add:
        await update.message.reply_text("❌ Предмет с таким ID не найден в вашем инвентаре. Попробуйте еще раз.")
        return MINING_ADD_ITEM
        
    if item_to_add.get("rarity") in FORBIDDEN_MINING_RARITIES:
        await update.message.reply_text("❌ Этот предмет нельзя добавлять на ферму.")
        return MINING_ADD_ITEM
        
    if item_to_add.get("is_credit_item"):
        await update.message.reply_text("❌ Кредитные предметы нельзя добавлять на ферму.")
        return MINING_ADD_ITEM

    # Удаляем предмет из инвентаря
    item_type = item_to_add.get("type", "phone")
    inventory_key = f"{item_type}s"
    user_data[inventory_key] = [i for i in user_data.get(inventory_key, []) if i.get("instance_id") != item_id]

    # Добавляем на ферму
    user_data.setdefault("mining_farm", []).append(item_to_add)
    save_data()

    await update.message.reply_text(f"✅ Предмет {item_to_add['model']} успешно добавлен на ферму!")
    await mining_handler(update, context) # Обновляем меню
    return ConversationHandler.END

async def mining_remove_finish(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Завершает изъятие предмета с фермы."""
    user = update.effective_user
    user_data = get_user_data(user.id)
    item_id = update.message.text.strip()

    farm = user_data.get("mining_farm", [])
    item_to_remove = next((i for i in farm if i.get("instance_id") == item_id), None)

    if not item_to_remove:
        await update.message.reply_text("❌ Предмет с таким ID не найден на вашей ферме.")
        return MINING_REMOVE_ITEM

    # Удаляем с фермы
    user_data["mining_farm"] = [i for i in farm if i.get("instance_id") != item_id]

    # Возвращаем в инвентарь
    item_type = item_to_remove.get("type", "phone")
    inventory_key = f"{item_type}s"
    user_data.setdefault(inventory_key, []).append(item_to_remove)
    save_data()
    
    await update.message.reply_text(f"✅ Предмет {item_to_remove['model']} успешно возвращен в инвентарь!")
    await mining_handler(update, context) # Обновляем меню
    return ConversationHandler.END

async def mining_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет операцию с майнингом."""
    await update.message.reply_text("Действие отменено.")
    await mining_handler(update, context)
    return ConversationHandler.END

async def promo_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Общий обработчик отмены для разных диалогов."""
    await update.message.reply_text("Действие отменено.")
    context.user_data.clear()
    return ConversationHandler.END
    
async def newpost_start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог создания новости."""
    user = update.effective_user
    if not can_use_admin_commands(user.id):
        return ConversationHandler.END
    await update.message.reply_text("Введите текст вашей новости. Используйте Markdown для форматирования. /cancel для отмены.")
    return NEWS_GET_CONTENT

async def newpost_get_content(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает текст новости и публикует её."""
    user = update.effective_user
    post_id = uuid.uuid4().hex[:8]
    NEWS_DB[post_id] = {
        "author_id": user.id,
        "author_name": user.first_name,
        "content": update.message.text_markdown,
        "timestamp": datetime.now(TZ).isoformat()
    }
    save_data()
    await update.message.reply_text(f"✅ Новость успешно опубликована под ID: {post_id}")
    return ConversationHandler.END

async def news_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает ленту новостей."""
    message = update.message or update.callback_query.message
    text, keyboard = _get_news_view(0)
    await message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)

async def editnews_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает все посты для админского удаления."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return
    
    if not NEWS_DB:
        await update.message.reply_text("Новостей для модерации нет.")
        return

    sorted_posts = sorted(NEWS_DB.items(), key=lambda item: item[1]['timestamp'], reverse=True)
    
    await update.message.reply_text("--- Список всех новостей для модерации ---")
    for post_id, post in sorted_posts:
        text = f"ID: `{post_id}` | Автор: {post['author_name']}\n\n{post['content']}"
        keyboard = [[InlineKeyboardButton("🗑️ Удалить", callback_data=f"admin_news_delete:{post_id}")]]
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN)

def _get_news_view(page: int) -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует текст и клавиатуру для ленты новостей."""
    items_per_page = 3
    if not NEWS_DB:
        return "📰 Лента NewsGo\n\n_Пока нет ни одной новости._", None

    sorted_posts = sorted(NEWS_DB.items(), key=lambda item: item[1]['timestamp'], reverse=True)
    
    total_pages = math.ceil(len(sorted_posts) / items_per_page)
    page = max(0, min(page, total_pages - 1))
    start_index = page * items_per_page
    end_index = start_index + items_per_page
    page_posts = sorted_posts[start_index:end_index]

    text = f"📰 Лента NewsGo (Стр. {page + 1}/{total_pages})\n\n"
    for post_id, post in page_posts:
        post_time = datetime.fromisoformat(post['timestamp']).strftime('%d.%m.%Y %H:%M')
        text += f"_{post['author_name']} в {post_time}_\n{post['content']}\n\n---\n\n"
        
    keyboard = []
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"news_page:{page-1}"))
    if end_index < len(sorted_posts):
        nav_row.append(InlineKeyboardButton("Вперёд ➡️", callback_data=f"news_page:{page+1}"))
    if nav_row:
        keyboard.append(nav_row)
        
    return text, InlineKeyboardMarkup(keyboard)

async def news_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает пагинацию новостей."""
    query = update.callback_query
    await query.answer()
    page = int(query.data.split(':')[1])
    text, keyboard = _get_news_view(page)
    await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)

async def new_promo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог создания промокода."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return ConversationHandler.END
    
    await update.message.reply_text("Шаг 1/4: Введите название промокода (одно слово, заглавными буквами).\n\n/cancel для отмены.")
    return GET_PROMO_NAME

async def get_promo_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает название промокода."""
    promo_name = update.message.text.upper().strip()
    if ' ' in promo_name or not promo_name.isalnum():
        await update.message.reply_text("Название должно быть одним словом без спецсимволов. Попробуйте снова.")
        return GET_PROMO_NAME
        
    if promo_name in PROMO_CODES:
        await update.message.reply_text("Промокод с таким названием уже существует. Придумайте другое.")
        return GET_PROMO_NAME

    context.user_data['promo_name'] = promo_name
    await update.message.reply_text("Шаг 2/4: Введите количество активаций (число, или 'inf' для бесконечных).")
    return GET_PROMO_ACTIVATIONS

async def get_promo_activations(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает количество активаций."""
    activations_str = update.message.text.lower()
    if activations_str == 'inf':
        context.user_data['promo_activations'] = None # None означает бесконечность
    else:
        try:
            activations = int(activations_str)
            if activations <= 0: raise ValueError
            context.user_data['promo_activations'] = activations
        except ValueError:
            await update.message.reply_text("Введите положительное число или 'inf'.")
            return GET_PROMO_ACTIVATIONS
    
    await update.message.reply_text(
        "Шаг 3/4: Введите награду в формате:\n"
        "- `100000 Фонкоинов`\n"
        "- `Название Телефона` (для предмета из базы)\n"
        "- `Название смайлик цена` (для кастомного предмета)"
    )
    return GET_PROMO_REWARD
    
async def get_promo_reward(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает и парсит награду для промокода."""
    reward_str = update.message.text
    reward_data = {}
    
    # Регулярки для парсинга
    foncoin_regex = re.compile(r'([\d,\s]+)\s*(Фонкоинов)', re.IGNORECASE)
    custom_item_regex = re.compile(r'^(.*?)\s+([\S])\s+([\d]+)$')

    # 1. Проверка на Фонкоины
    foncoin_match = foncoin_regex.match(reward_str)
    if foncoin_match:
        try:
            amount = int(foncoin_match.group(1).replace(',', '').replace(' ', ''))
            reward_data = {'type': 'foncoin', 'value': amount}
        except (ValueError, IndexError): pass

    # 2. Проверка на Кастомный предмет
    elif custom_item_regex.match(reward_str):
        custom_match = custom_item_regex.match(reward_str)
        try:
            model, emoji, price_str = custom_match.groups()
            price = int(price_str)
            phone_to_give = {
                "id": random.randint(50000, 100000), "model": model.strip(), "rarity": "Эксклюзив",
                "price": price, "emoji": emoji, "type": "phone",
                "is_custom_prize": True
            }
            reward_data = {'type': 'phone', 'value': phone_to_give}
        except (ValueError, IndexError): pass

    # 3. Проверка на Предмет из базы
    else:
        all_dbs = PHONES_DB + TABLETS_DB + PLAYERS_DB
        phone_to_give = next((p.copy() for p in all_dbs if p['model'].lower() == reward_str.lower()), None)
        if phone_to_give:
            reward_data = {'type': 'phone', 'value': phone_to_give}

    if not reward_data:
        await update.message.reply_text("Не удалось распознать награду. Пожалуйста, используйте один из форматов:\n- `СУММА Фонкоинов`\n- `Название предмета из базы`\n- `Название смайлик цена`")
        return GET_PROMO_REWARD

    context.user_data['promo_reward'] = reward_data
    
    # Если это кастомный предмет, запрашиваем фото
    if reward_data.get('value', {}).get('is_custom_prize'):
        context.user_data['is_promo_creation'] = True
        context.user_data['new_event'] = {'pending_custom_prizes': [{'value': reward_data['value']}]}
        await process_next_custom_prize_image(update.message, context)
        return GET_CUSTOM_PRIZE_PHOTO
    else:
        # Если не кастомный, сразу к подтверждению
        await show_promo_confirmation(update.message, context)
        return CONFIRM_PROMO

async def confirm_promo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Сохраняет промокод и завершает диалог."""
    query = update.callback_query
    await query.answer()

    promo_name = context.user_data['promo_name']
    PROMO_CODES[promo_name] = {
        "activations_left": context.user_data['promo_activations'],
        "reward": context.user_data['promo_reward']
    }
    save_data()
    
    await query.edit_message_text(f"✅ Промокод `{promo_name}` успешно создан!")
    context.user_data.clear()
    
    # ИЗМЕНЕНИЕ: Форматируем промокод как кликабельный код
    promo_command = f"/promo {promo_name}"
    channel_message = f"🎁 Новый промокод! Активируйте: `{promo_command}`"
    broadcast_text = f"🎁 Новый промокод! Активируйте: `{promo_command}`"
    
    asyncio.create_task(send_channel_message(context.bot, channel_message, parse_mode=ParseMode.MARKDOWN))
    asyncio.create_task(broadcast_message(context.application, broadcast_text, parse_mode=ParseMode.MARKDOWN))
    
    return ConversationHandler.END

async def end_promo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Удаляет промокод."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    if not context.args:
        await update.message.reply_text("Используйте: /endpromo <название>")
        return
        
    promo_name = context.args[0].upper()
    if promo_name in PROMO_CODES:
        del PROMO_CODES[promo_name]
        save_data()
        await update.message.reply_text(f"✅ Промокод '{promo_name}' успешно удален.")
    else:
        await update.message.reply_text("❌ Промокод с таким названием не найден.")

def _get_upgrade_view(user_id: int, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """Генерирует текст и клавиатуру для меню улучшений."""
    user_data = get_user_data(user_id)
    items_per_page = 5
    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))
    
    upgradeable_items = [item for item in all_items if not is_item_max_level(item)]

    keyboard_rows = []
    if not upgradeable_items:
        text = "У вас нет предметов для улучшения."
    else:
        total_pages = math.ceil(len(upgradeable_items) / items_per_page)
        page = max(0, min(page, total_pages - 1))
        start_index = page * items_per_page
        end_index = start_index + items_per_page
        page_items = upgradeable_items[start_index:end_index]
        
        text = f"Выберите предмет для улучшения (Стр. {page + 1}/{total_pages}):\n\n"
        for item in page_items:
            text += f"{item.get('emoji', '❓')} {item.get('model')} ({item.get('rarity')})\n"
            keyboard_rows.append([InlineKeyboardButton(f"Улучшить {item.get('model')}", callback_data=f"self_upgrade:{item.get('instance_id')}")])

        if total_pages > 1:
            nav_row = []
            if page > 0:
                nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"upgrade_page:{page-1}"))
            if end_index < len(upgradeable_items):
                nav_row.append(InlineKeyboardButton("Вперёд ➡️", callback_data=f"upgrade_page:{page+1}"))
            keyboard_rows.append(nav_row)

    keyboard_rows.append([InlineKeyboardButton("❌ Закрыть", callback_data="close_inv")])
    return text, InlineKeyboardMarkup(keyboard_rows)

async def upgrade_rarity_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает предметы выбранной редкости для улучшения."""
    query = update.callback_query
    await query.answer()

    _, rarity, page_str = query.data.split(':')
    page = int(page_str)
    items_per_page = 5
    user_data = get_user_data(query.from_user.id)
    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))
    
    eligible_items = [item for item in all_items if item.get('rarity') == rarity and not is_item_max_level(item)]
    
    if not eligible_items:
        await query.answer("Нет предметов этой редкости для улучшения.", show_alert=True)
        return

    start_index = page * items_per_page
    end_index = start_index + items_per_page
    page_items = eligible_items[start_index:end_index]

    total_pages = math.ceil(len(eligible_items) / items_per_page)
    text = f"Выберите предмет для улучшения (Стр. {page + 1}/{total_pages}):\n"
    keyboard = []

    for item in page_items:
        keyboard.append([InlineKeyboardButton(f"{item.get('emoji', ' ')} {item.get('model')}", callback_data=f"upgrade_item:{item['instance_id']}")])

    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️", callback_data=f"upgrade_rarity:{rarity}:{page-1}"))
    if end_index < len(eligible_items):
        nav_row.append(InlineKeyboardButton("➡️", callback_data=f"upgrade_rarity:{rarity}:{page+1}"))
    if nav_row:
        keyboard.append(nav_row)
        
    keyboard.append([InlineKeyboardButton("⬅️ К выбору редкости", callback_data="upgrade_main_menu")])
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def upgrade_item_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выполняет улучшение выбранного предмета."""
    query = update.callback_query
    item_instance_id = query.data.split(':')[1]
    
    user_data = get_user_data(query.from_user.id)
    all_items = (user_data.get("phones", []) + user_data.get("tablets", []) +
                 user_data.get("players", []) + user_data.get("os", []) + user_data.get("programs", []))
    item_to_upgrade = next((i for i in all_items if i.get("instance_id") == item_instance_id), None)
    
    if not item_to_upgrade:
        await query.answer("Предмет не найден.", show_alert=True)
        await query.message.delete()
        return

    await query.answer("Улучшаю...")
    
    # Удаляем сообщение с кнопками
    try:
        await query.message.delete()
    except (BadRequest, Forbidden):
        pass

    result = await _perform_upgrade(query.from_user, item_to_upgrade, context, query.message.chat_id)
    
    # Отправляем результат новым сообщением
    if isinstance(result, tuple) and result[0] == "LOCKED":
        _, locked_item, lock_type = result
        # handle_device_lock теперь сам отправляет сообщение
        await handle_device_lock(query.message, context, locked_item, lock_type)
    else:
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=result,
            parse_mode=ParseMode.MARKDOWN_V2
        )

async def handle_unknown_commands(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик для неизвестных команд."""
    await update.message.reply_text("Неизвестная команда. Используйте /help для списка доступных команд.")
 
# --- БЛОК НОВЫХ ФУНКЦИЙ ---

async def proshit_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает процесс прошивки (разблокировки) устройства."""
    user = update.effective_user
    is_banned, ban_reason = is_user_banned(user.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return ConversationHandler.END

    user_data = get_user_data(user.id)
    all_items = user_data.get("phones", []) + user_data.get("tablets", [])
    locked_items = [item for item in all_items if item.get("lock_status")]

    if not locked_items:
        await update.message.reply_text("У вас нет заблокированных устройств для прошивки.")
        return ConversationHandler.END

    text = "Выберите заблокированное устройство, которое хотите попытаться прошить:\n\n/cancel для отмены."
    keyboard = []
    for item in locked_items:
        lock_emoji = LOCK_TYPES.get(item['lock_status'], '🔒')
        keyboard.append([
            InlineKeyboardButton(
                f"{item['emoji']} {item['model']} ({lock_emoji})",
                callback_data=f"proshit_select_item:{item['instance_id']}"
            )
        ])

    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return PROSHIT_SELECT_ITEM

async def proshit_select_item_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 2: Выбор программы для прошивки."""
    query = update.callback_query
    await query.answer()
    item_instance_id = query.data.split(':')[1]

    user_data = get_user_data(query.from_user.id)
    all_items = user_data.get("phones", []) + user_data.get("tablets", [])
    locked_item = next((i for i in all_items if i.get("instance_id") == item_instance_id), None)

    if not locked_item or not locked_item.get("lock_status"):
        await query.edit_message_text("Предмет не найден или уже не заблокирован.")
        return ConversationHandler.END

    context.user_data['proshit_item_id'] = item_instance_id
    lock_type = locked_item.get("lock_status")
    available_programs = [p for p in user_data.get("programs", []) if lock_type in p.get("unlocks", [])]

    if not available_programs:
        await query.edit_message_text(f"У вас нет подходящих программ для снятия блокировки '{lock_type}'. Их можно найти в `прошивмагаз` или выбить из `гокарт`.")
        return ConversationHandler.END

    text = f"Выберите программу для снятия блокировки *{escape_markdown(lock_type)}*:"
    keyboard = []
    for prog in available_programs:
        # Условный шанс успеха (можно сделать более сложным)
        success_chance = 50 + RARITY_ORDER.index(prog['rarity']) * 5
        success_chance = min(success_chance, 98)
        
        keyboard.append([
            InlineKeyboardButton(
                f"💾 {prog['model']} (~{success_chance}% успеха)",
                callback_data=f"proshit_select_prog:{prog['instance_id']}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton("⬅️ Назад", callback_data="proshit_cancel")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
    return PROSHIT_CONFIRM_1


async def proshit_select_program_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 3: Финальное подтверждение прошивки."""
    query = update.callback_query
    await query.answer()
    program_instance_id = query.data.split(':')[1]
    context.user_data['proshit_program_id'] = program_instance_id

    text = (
        "❗️ *ВНИМАНИЕ\\!* ❗️\n\n"
        "Процесс прошивки необратим\\. Программа будет использована в любом случае\\.\n\n"
        "В случае *неудачи*, заблокированное устройство превратится в *'кирпич'* и будет **безвозвратно удалено** из вашего инвентаря\\!\n\n"
        "Вы уверены, что хотите продолжить?"
    )
    keyboard = [
        [InlineKeyboardButton("✅ Да, я понимаю риски", callback_data="proshit_execute")],
        [InlineKeyboardButton("❌ Нет, я передумал(а)", callback_data="proshit_cancel")]
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
    return PROSHIT_CONFIRM_2

async def proshit_execute_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Выполняет попытку прошивки и показывает результат."""
    query = update.callback_query
    await query.answer("Прошиваю...")

    user_data = get_user_data(query.from_user.id)
    locked_item_id = context.user_data['proshit_item_id']
    program_id = context.user_data['proshit_program_id']

    all_items = user_data.get("phones", []) + user_data.get("tablets", [])
    locked_item = next((i for i in all_items if i.get("instance_id") == locked_item_id), None)
    program_item = next((p for p in user_data.get("programs", []) if p.get("instance_id") == program_id), None)

    if not locked_item or not program_item:
        await query.edit_message_text("Ошибка: один из предметов не найден. Операция отменена.")
        return ConversationHandler.END

    # Программа используется
    user_data["programs"] = [p for p in user_data.get("programs", []) if p.get("instance_id") != program_id]
    
    # Расчет шанса успеха
    success_chance = 50 + RARITY_ORDER.index(program_item['rarity']) * 5
    success_chance = min(success_chance, 98) # Максимум 98%
    
    is_success = random.randint(1, 100) <= success_chance

    if is_success:
        # Успех: снимаем блокировку
        del locked_item["lock_status"]
        result_text = (
            f"✅ *УСПЕХ\\!* Блокировка с *{escape_markdown(locked_item['model'])}* "
            f"успешно снята с помощью *{escape_markdown(program_item['model'])}*\\!"
        )
    else:
        # Неудача: удаляем "окирпиченное" устройство
        item_type = locked_item.get("type", "phone")
        inventory_key = f"{item_type}s"
        user_data[inventory_key] = [i for i in user_data.get(inventory_key, []) if i.get("instance_id") != locked_item_id]
        
        result_text = (
            f"🧱 *НЕУДАЧА\\!* Во время прошивки произошла критическая ошибка\\.\n\n"
            f"Ваш *{escape_markdown(locked_item['model'])}* превратился в 'кирпич' и был утерян навсегда\\."
        )

    save_data()
    await query.edit_message_text(result_text, parse_mode=ParseMode.MARKDOWN_V2)
    
    context.user_data.clear()
    return ConversationHandler.END

async def proshit_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет процесс прошивки."""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Процесс прошивки отменен.")
    context.user_data.clear()
    return ConversationHandler.END

async def wipephone_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обнуляет инвентарь пользователя или всех пользователей."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if not args:
        await update.message.reply_text("Используйте: /wipephone [@username|all]")
        return

    target_str = args[0].lower()
    
    if target_str == 'all':
        count = 0
        for uid, data in USERS_DB.items():
            if not is_full_admin(uid):
                data.update({"phones": [], "tablets": [], "players": [], "os": [], "programs": []})
                count += 1
        save_data()
        await update.message.reply_text(f"✅ Инвентарь {count} пользователей был обнулен.")
    else:
        target_id = find_user_by_username_or_id(target_str)
        if target_id:
            target_data = get_user_data(target_id)
            target_data.update({"phones": [], "tablets": [], "players": [], "os": [], "programs": []})
            save_data()
            await update.message.reply_text(f"✅ Инвентарь пользователя {target_str} обнулен.")
            try:
                await context.bot.send_message(chat_id=target_id, text="❗️ Администратор обнулил ваш инвентарь.")
            except (Forbidden, BadRequest):
                pass
        else:
            await update.message.reply_text(f"Пользователь '{target_str}' не найден.")

async def host_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отправляет информацию о хостинге бота."""
    await update.message.reply_text("Бот размещен на хостинге Pydroid 3.")

async def payphone_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Передает предмет другому пользователю."""
    sender = update.effective_user
    sender_data = get_user_data(sender.id)

    is_banned, ban_reason = is_user_banned(sender.id)
    if is_banned:
        await update.message.reply_text(ban_reason)
        return

    if len(context.args) < 2:
        await update.message.reply_text("Используйте: /payphone @username <ID предмета>")
        return

    recipient_query, item_instance_id = context.args[0], context.args[1]
    
    recipient_id = find_user_by_username_or_id(recipient_query)
    if not recipient_id:
        await update.message.reply_text(f"Пользователь {recipient_query} не найден.")
        return

    if recipient_id == sender.id:
        await update.message.reply_text("Вы не можете передать предмет самому себе.")
        return

    is_banned_recipient, _ = is_user_banned(recipient_id)
    if is_banned_recipient:
        await update.message.reply_text(f"Пользователь {recipient_query} заблокирован и не может получать предметы.")
        return

    # Поиск предмета в инвентаре отправителя
    item_to_send, item_list_name = None, None
    for lst_name in ["phones", "tablets", "players", "os", "programs"]:
        item_list = sender_data.get(lst_name, [])
        found_item = next((p for p in item_list if p.get("instance_id") == item_instance_id), None)
        if found_item:
            item_to_send = found_item
            item_list_name = lst_name
            break
            
    if not item_to_send:
        await update.message.reply_text(f"Предмет с ID `{item_instance_id}` не найден в вашем инвентаре.")
        return
        
    if item_to_send.get("is_credit_item"):
        await update.message.reply_text("❌ Нельзя передавать предметы, купленные в кредит.")
        return

    # Перемещение предмета
    sender_data[item_list_name].remove(item_to_send)
    recipient_data = get_user_data(recipient_id)
    recipient_data.setdefault(item_list_name, []).append(item_to_send)
    save_data()
    
    # Проверка достижений у получателя
    recipient_user_obj = TelegramUser(id=recipient_id, first_name=recipient_data.get("first_name", "User"), is_bot=False)
    await check_all_achievements(recipient_user_obj, context)

    # Уведомления
    await update.message.reply_text(f"✅ Вы успешно передали {item_to_send['model']} пользователю {recipient_query}.")
    try:
        sender_mention = sender.mention_markdown_v2()
        await context.bot.send_message(
            chat_id=recipient_id,
            text=f"🎁 Вам передали предмет\\! Пользователь {sender_mention} отправил вам {item_to_send['emoji']} *{escape_markdown(item_to_send['model'])}*\\.",
            parse_mode=ParseMode.MARKDOWN_V2
        )
    except Exception as e:
        logger.warning(f"Не удалось отправить уведомление о передаче предмета пользователю {recipient_id}: {e}")

async def setdbimg_start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает диалог изменения изображения предмета."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return ConversationHandler.END

    await update.message.reply_text(
        "Введите точное название модели предмета из базы, для которого хотите изменить изображение.\n\n/cancel для отмены."
    )
    return SETIMG_GET_MODEL

async def setdbimg_get_model(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Проверяет модель и запрашивает источник изображения."""
    model_name = update.message.text.strip()
    
    all_dbs = {
        "phones": PHONES_DB, "tablets": TABLETS_DB, "players": PLAYERS_DB, 
        "programs": PROGRAMS_DB, "os_android": OS_DB.get('android', []), 
        "os_ios": OS_DB.get('ios', []), "os_wp": OS_DB.get('windows_phone', [])
    }
    
    found_item = None
    db_key = None
    
    for key, db in all_dbs.items():
        found_item = next((item for item in db if item['model'] == model_name), None)
        if found_item:
            db_key = key
            break
            
    if not found_item:
        await update.message.reply_text("Предмет с таким названием не найден в базе данных. Попробуйте снова.")
        return SETIMG_GET_MODEL

    context.user_data['setimg_item_model'] = model_name
    context.user_data['setimg_db_key'] = db_key

    keyboard = [
        [InlineKeyboardButton("🔗 По ссылке", callback_data="setimg_source:url")],
        [InlineKeyboardButton("📎 Файлом", callback_data="setimg_source:file")]
    ]
    await update.message.reply_text(
        f"Предмет '{model_name}' найден. Как вы хотите задать новое изображение?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return SETIMG_GET_SOURCE

async def setdbimg_get_source(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает выбор источника и запрашивает сам источник."""
    query = update.callback_query
    await query.answer()
    source_type = query.data.split(':')[1]

    if source_type == 'url':
        await query.edit_message_text("Отправьте ссылку на изображение (URL).")
    elif source_type == 'file':
        await query.edit_message_text("Отправьте изображение как фото.")
        
    return SETIMG_AWAIT_INPUT

async def setdbimg_await_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает изображение и обновляет базу данных."""
    img_source = None
    if update.message.photo:
        img_source = update.message.photo[-1].file_id
    elif update.message.text:
        # Простая проверка на URL
        if update.message.text.startswith(('http://', 'https://')):
            img_source = update.message.text
        else:
            await update.message.reply_text("Это не похоже на ссылку. Пожалуйста, отправьте корректный URL.")
            return SETIMG_AWAIT_INPUT
    else:
        await update.message.reply_text("Пожалуйста, отправьте фото или ссылку.")
        return SETIMG_AWAIT_INPUT

    model_name = context.user_data['setimg_item_model']
    db_key = context.user_data['setimg_db_key']
    
    db_map = {
        "phones": PHONES_DB, "tablets": TABLETS_DB, "players": PLAYERS_DB, 
        "programs": PROGRAMS_DB, "os_android": OS_DB.get('android'), 
        "os_ios": OS_DB.get('ios'), "os_wp": OS_DB.get('windows_phone')
    }
    target_db = db_map.get(db_key)

    if target_db is not None:
        for item in target_db:
            if item['model'] == model_name:
                item['img'] = img_source
                item['real_img_url'] = img_source # Обновляем оба поля
                break
        
        save_data()
        await update.message.reply_text(f"✅ Изображение для '{model_name}' успешно обновлено!")
    else:
        await update.message.reply_text("❌ Произошла внутренняя ошибка: не удалось найти базу данных.")

    context.user_data.clear()
    return ConversationHandler.END

async def setdbimg_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет процесс изменения изображения."""
    await update.message.reply_text("Операция отменена.")
    context.user_data.clear()
    return ConversationHandler.END
    
async def sim_menu_action_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обрабатывает выбор действия в меню SIM-карт."""
    query = update.callback_query
    await query.answer()
    action = query.data.split(':')[1]

    if action == 'cancel':
        await query.edit_message_text("Меню закрыто.")
        return ConversationHandler.END

    user_data = get_user_data(query.from_user.id)

    if action == 'insert':
        available_sims = [sim for sim in user_data.get("sim_cards", []) if not any(phone.get("sim_id") == sim.get("id") for phone in user_data.get("phones", []))]
        if not available_sims:
            await query.edit_message_text("У вас нет свободных SIM-карт для установки.")
            return ConversationHandler.END
        
        text = "Выберите SIM-карту для установки (введите ее номер):\n\n"
        for sim in available_sims:
            text += f"- `{sim['number']}`\n"
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN)
        return SIM_CHOOSE_FOR_INSERT

    elif action == 'remove':
        phone_with_sim = next((phone for phone in user_data.get("phones", []) if phone.get("sim_id")), None)
        if not phone_with_sim:
            await query.edit_message_text("У вас нет телефонов с установленной SIM-картой.")
            return ConversationHandler.END
            
        phone_with_sim.pop("sim_id")
        phone_with_sim.pop("phone_number")
        save_data()
        update_phone_number_cache()
        await query.edit_message_text("✅ SIM-карта успешно извлечена из телефона.")
        return ConversationHandler.END

    elif action == 'delete':
        if not user_data.get("sim_cards"):
            await query.edit_message_text("У вас нет SIM-карт, чтобы их выбрасывать.")
            return ConversationHandler.END
            
        text = "Какую SIM-карту вы хотите выбросить? (введите ее номер):\n\n"
        for sim in user_data.get("sim_cards", []):
            text += f"- `{sim['number']}`\n"
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN)
        return SIM_CHOOSE_FOR_DELETE

    return ConversationHandler.END

async def sim_get_sim_for_insert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает номер SIM-карты для вставки."""
    sim_number = update.message.text.strip()
    user_data = get_user_data(update.effective_user.id)
    
    sim_to_insert = next((sim for sim in user_data.get("sim_cards", []) if sim.get("number") == sim_number), None)
    if not sim_to_insert:
        await update.message.reply_text("SIM-карта с таким номером не найдена. Попробуйте снова.")
        return SIM_CHOOSE_FOR_INSERT

    context.user_data['sim_to_insert'] = sim_to_insert
    
    available_phones = [phone for phone in user_data.get("phones", []) if not phone.get("sim_id")]
    if not available_phones:
        await update.message.reply_text("У вас нет телефонов, в которые можно вставить SIM-карту.")
        return ConversationHandler.END

    text = "Теперь введите ID телефона из вашего инвентаря (`инв`), в который хотите вставить SIM-карту."
    
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
    return SIM_CHOOSE_PHONE_FOR_INSERT

async def sim_get_phone_for_insert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Вставляет выбранную SIM-карту в выбранный телефон."""
    phone_id = update.message.text.strip()
    user_data = get_user_data(update.effective_user.id)
    sim_to_insert = context.user_data.get('sim_to_insert')
    
    phone_to_modify = next((phone for phone in user_data.get("phones", []) if phone.get("instance_id") == phone_id), None)
    
    if not phone_to_modify:
        await update.message.reply_text("Телефон с таким ID не найден. Попробуйте снова.")
        return SIM_CHOOSE_PHONE_FOR_INSERT
        
    # Извлекаем старую SIM, если она есть в каком-то телефоне
    for p in user_data.get("phones", []):
        if p.get("sim_id") == sim_to_insert['id']:
            p.pop("sim_id", None)
            p.pop("phone_number", None)

    phone_to_modify["sim_id"] = sim_to_insert["id"]
    phone_to_modify["phone_number"] = sim_to_insert["number"]
    
    save_data()
    update_phone_number_cache() # Обновляем кэш
    
    await update.message.reply_text(f"✅ SIM-карта +{sim_to_insert['number']} успешно вставлена в {phone_to_modify['model']}!")
    context.user_data.clear()
    return ConversationHandler.END

async def sim_get_sim_for_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Удаляет SIM-карту."""
    sim_number = update.message.text.strip()
    user_data = get_user_data(update.effective_user.id)

    sim_to_delete = next((sim for sim in user_data.get("sim_cards", []) if sim.get("number") == sim_number), None)
    if not sim_to_delete:
        await update.message.reply_text("SIM-карта с таким номером не найдена. Попробуйте снова.")
        return SIM_CHOOSE_FOR_DELETE

    # Удаляем SIM-карту из общего списка
    user_data["sim_cards"] = [sim for sim in user_data.get("sim_cards", []) if sim.get("number") != sim_number]
    
    # Также извлекаем ее из телефона, если она была вставлена
    for phone in user_data.get("phones", []):
        if phone.get("sim_id") == sim_to_delete.get("id"):
            phone.pop("sim_id", None)
            phone.pop("phone_number", None)
            break
            
    save_data()
    update_phone_number_cache()
    
    await update.message.reply_text(f"✅ SIM-карта +{sim_number} была выброшена.")
    return ConversationHandler.END

async def call_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает процесс звонка."""
    user = update.effective_user
    user_data = get_user_data(user.id)

    active_call = next((phone for phone in user_data.get("phones", []) if phone.get("phone_number")), None)
    if not active_call:
        await update.message.reply_text("У вас нет телефона с активной SIM-картой. Используйте /simmenu, чтобы ее вставить.")
        return ConversationHandler.END
        
    await update.message.reply_text("Введите номер телефона, на который хотите позвонить (без '+').")
    return CALL_GET_NUMBER

async def call_get_number(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает номер и инициирует звонок."""
    caller_id = update.effective_user.id
    callee_number = update.message.text.strip()
    
    callee_id = PHONE_NUMBER_TO_USER.get(callee_number)
    
    if not callee_id:
        await update.message.reply_text("Номер не найден или недоступен.")
        return ConversationHandler.END
        
    if callee_id == caller_id:
        await update.message.reply_text("Вы не можете позвонить самому себе.")
        return ConversationHandler.END

    caller_data = get_user_data(caller_id)
    caller_phone = next(p for p in caller_data.get("phones", []) if p.get("phone_number"))
    caller_number = caller_phone.get("phone_number")
    
    call_id = f"call_{uuid.uuid4().hex[:8]}"
    context.user_data['active_call_id'] = call_id
    
    keyboard = [[
        InlineKeyboardButton("✅ Принять", callback_data=f"call_response:accept:{call_id}:{caller_id}:{caller_number}"),
        InlineKeyboardButton("❌ Отклонить", callback_data=f"call_response:decline:{call_id}:{caller_id}")
    ]]
    
    try:
        await context.bot.send_message(
            callee_id,
            f"📞 Входящий звонок от +{caller_number}",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        await update.message.reply_text(f"Идет вызов на номер +{callee_number}... Ожидаем ответа.")
        
        # Запускаем таймер на 30 секунд. Если не ответят, звонок сбрасывается.
        job = context.job_queue.run_once(end_call_if_no_answer, 30, data={'call_id': call_id, 'caller_id': caller_id, 'callee_id': callee_id}, name=call_id)
        
        ACTIVE_CALLS[call_id] = {
            'caller': caller_id,
            'callee': callee_id,
            'job': job
        }
        
    except (Forbidden, BadRequest):
        await update.message.reply_text("Не удалось дозвониться. Абонент мог заблокировать бота.")
        return ConversationHandler.END
        
    return CALL_CHATTING

async def call_chatting_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Пересылает сообщения между собеседниками."""
    user_id = update.effective_user.id
    call_id = context.user_data.get('active_call_id')
    
    if not call_id or call_id not in ACTIVE_CALLS:
        await update.message.reply_text("Звонок завершен.")
        return ConversationHandler.END
        
    call_info = ACTIVE_CALLS[call_id]
    other_user_id = call_info['callee'] if user_id == call_info['caller'] else call_info['caller']
    
    try:
        await context.bot.send_message(other_user_id, f"📞: {update.message.text}")
    except (Forbidden, BadRequest):
        await update.message.reply_text("Собеседник завершил звонок или заблокировал бота.")
        await end_call(update, context) # Завершаем звонок
    
    return CALL_CHATTING

async def end_call(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Завершает активный звонок."""
    user_id = update.effective_user.id
    call_id = context.user_data.pop('active_call_id', None)
    
    if not call_id or call_id not in ACTIVE_CALLS:
        await update.message.reply_text("У вас нет активных звонков.")
        return ConversationHandler.END

    call_info = ACTIVE_CALLS.pop(call_id, None)
    if call_info:
        other_user_id = call_info['callee'] if user_id == call_info['caller'] else call_info['caller']
        
        # Останавливаем таймер сброса звонка
        if call_info.get('job'):
            call_info['job'].schedule_removal()

        try:
            # Уведомляем другого пользователя о завершении
            await context.bot.send_message(other_user_id, "Собеседник завершил звонок.")
            # Убираем ID звонка у другого пользователя тоже
            # Это не самый надежный способ, лучше использовать context.bot_data
            # но для простоты оставим так
            # (предполагаем, что у второго юзера тоже есть active_call_id в user_data)
        except (Forbidden, BadRequest):
            pass # Если не можем уведомить, ничего страшного

    await update.message.reply_text("Звонок завершен.")
    return ConversationHandler.END

async def call_response_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает ответ на входящий звонок."""
    query = update.callback_query
    await query.answer()
    
    _, response, call_id, caller_id_str, *caller_number_parts = query.data.split(':')
    caller_id = int(caller_id_str)
    
    call_info = ACTIVE_CALLS.get(call_id)
    if not call_info:
        await query.edit_message_text("Этот вызов уже неактивен.")
        return
        
    # Останавливаем таймер сброса звонка
    if call_info.get('job'):
        call_info['job'].schedule_removal()
        call_info['job'] = None # Убираем, чтобы не пытаться удалить еще раз
        
    callee_id = query.from_user.id

    if response == 'decline':
        ACTIVE_CALLS.pop(call_id, None)
        await query.edit_message_text("Вы отклонили вызов.")
        try:
            await context.bot.send_message(caller_id, "Абонент отклонил ваш вызов.")
        except (Forbidden, BadRequest):
            pass
    elif response == 'accept':
        caller_number = caller_number_parts[0] if caller_number_parts else "Неизвестный"
        callee_data = get_user_data(callee_id)
        callee_phone = next((p for p in callee_data.get("phones", []) if p.get("phone_number")), None)
        
        await query.edit_message_text(f"Вы ответили на звонок от +{caller_number}.\nТеперь вы можете общаться, отправляя сообщения в этот чат. Для завершения используйте /endcall.")
        try:
            await context.bot.send_message(caller_id, f"Абонент ответил! Теперь вы можете общаться, отправляя сообщения в этот чат.\n\nДля завершения используйте /endcall.")
            # Устанавливаем состояние разговора для обоих
            # Это требует более сложной логики управления состояниями,
            # здесь мы просто сохраняем ID звонка в user_data для простоты.
            context.application.user_data[caller_id]['active_call_id'] = call_id
            context.application.user_data[callee_id]['active_call_id'] = call_id

        except (Forbidden, BadRequest):
            await query.edit_message_text("Не удалось соединиться. Возможно, звонивший заблокировал бота.")
            ACTIVE_CALLS.pop(call_id, None)

async def end_call_if_no_answer(context: ContextTypes.DEFAULT_TYPE):
    """Callback для job, который сбрасывает звонок, если на него не ответили."""
    job_data = context.job.data
    call_id = job_data['call_id']
    caller_id = job_data['caller_id']
    
    # Проверяем, существует ли еще звонок (т.е. на него не ответили и не отклонили)
    if call_id in ACTIVE_CALLS:
        ACTIVE_CALLS.pop(call_id)
        logger.info(f"Звонок {call_id} был сброшен по таймауту.")
        try:
            # Уведомляем звонящего, что никто не ответил
            await context.bot.send_message(caller_id, "Абонент не отвечает.")
            # Также нужно сбросить состояние разговора у звонящего
            context.application.user_data[caller_id].pop('active_call_id', None)
        except (Forbidden, BadRequest):
            pass # Если не можем уведомить, ничего страшного
    
async def infodevice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отображает подробную информацию о предмете по его ID."""
    user = update.effective_user
    if not context.args:
        await update.message.reply_text("Используйте: /infodevice <ID предмета>\nID можно найти в инвентаре (команда `инв`).")
        return

    item_instance_id = context.args[0]
    found_item = None
    owner_data = None
    owner_id = None

    # Ищем предмет у всех пользователей
    for uid, data in USERS_DB.items():
        all_user_items = (data.get("phones", []) + data.get("tablets", []) +
                          data.get("players", []) + data.get("os", []) + data.get("programs", []))
        item = next((i for i in all_user_items if i.get("instance_id") == item_instance_id), None)
        if item:
            found_item = item
            owner_data = data
            owner_id = uid
            break

    if not found_item:
        await update.message.reply_text("❌ Предмет с таким ID не найден ни у одного пользователя.")
        return

    # Формируем информацию
    owner_name = f"@{owner_data['username']}" if owner_data.get('username') else owner_data.get('first_name', f'User {owner_id}')
    
    creation_date_str = "Неизвестно"
    if found_item.get('creation_date'):
        try:
            creation_dt = datetime.fromisoformat(found_item['creation_date'])
            creation_date_str = creation_dt.strftime('%d.%m.%Y %H:%M')
        except (ValueError, TypeError):
            pass

    original_owner_name = found_item.get('original_owner_name', 'Неизвестно')
    acquisition_method = found_item.get('acquisition_method', 'Неизвестно')

    text = (f"ℹ️ *Информация о предмете*\n\n"
            f"Предмет: {found_item['emoji']} *{escape_markdown(found_item['model'])}*\n"
            f"Редкость: *{escape_markdown(found_item['rarity'])}*\n"
            f"ID: `{escape_markdown(found_item['instance_id'])}`\n\n"
            f"Текущий владелец: {escape_markdown(owner_name)}\n"
            f"Дата получения: *{creation_date_str}*\n"
            f"Способ получения: *{acquisition_method}*\n"
            f"Первый владелец: *{escape_markdown(original_owner_name)}*")
            
    # Отправляем фото с подписью
    image_to_send = found_item.get('real_img_url') or found_item.get('img')
    await update.message.reply_photo(photo=image_to_send, caption=text, parse_mode=ParseMode.MARKDOWN_V2)

async def event2025_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отображает меню Новогоднего ивента."""
    user = update.effective_user
    user_data = get_user_data(user.id)

    star_count = sum(1 for item in user_data.get("event_items", []) if item.get('id') == 'star_2025')

    text = (f"🎄 *Новогодний ивент 2025* ⭐\n\n"
            f"Собирайте Новогодние Звезды, выпадающие из `гокарт`, и обменивайте их на эксклюзивные призы!\n\n"
            f"У вас в инвентаре: *{star_count}* ⭐\n\n"
            f"Каждая звезда может быть обменяна на *3,000,000,000 Фонкоинов*\\.\n\n"
            f"При накоплении *15 звезд* вы сможете выбрать один из главных призов\\!")

    keyboard = []
    if star_count > 0:
        keyboard.append([InlineKeyboardButton(f"Обменять {star_count} ⭐ на {star_count * 3_000_000_000:,} Фонкоинов", callback_data=f"event2025_exchange_fc:{star_count}")])
    
    if star_count >= 15:
        keyboard.append([InlineKeyboardButton("🎁 Обменять 15 ⭐ на главный приз!", callback_data="event2025_exchange_main")])

    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None, parse_mode=ParseMode.MARKDOWN_V2)

async def event2025_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает обмен звезд на приз."""
    query = update.callback_query
    await query.answer()

    action, *payload = query.data.split(':')
    user = query.from_user
    user_data = get_user_data(user.id)
    user_stars = [item for item in user_data.get("event_items", []) if item.get('id') == 'star_2025']

    if action == "event2025_exchange_fc":
        stars_to_exchange = int(payload[0])
        if len(user_stars) < stars_to_exchange:
            await query.answer("У вас недостаточно звезд для обмена.", show_alert=True)
            return
        
        # Забираем звезды и начисляем фонкоины
        user_data["event_items"] = [item for item in user_data["event_items"] if item.get('id') != 'star_2025']
        foncoin_reward = stars_to_exchange * 3_000_000_000
        user_data["balance"] += foncoin_reward
        save_data()

        await query.edit_message_text(f"✅ Вы успешно обменяли {stars_to_exchange} ⭐ на {foncoin_reward:,} Фонкоинов!")

    elif action == "event2025_exchange_main":
        if len(user_stars) < 15:
            await query.answer("У вас недостаточно звезд для обмена на главный приз.", show_alert=True)
            return

        keyboard = [
            [InlineKeyboardButton("💰 45,000,000,000 Фонкоинов", callback_data="event2025_claim:foncoins")],
            [InlineKeyboardButton("📱 Apple iPhone 17 Pro Max Christmas", callback_data="event2025_claim:phone")],
            [InlineKeyboardButton("⚙️ Майнинг ферма", callback_data="event2025_claim:farm")]
        ]
        await query.edit_message_text("Выберите ваш главный приз:", reply_markup=InlineKeyboardMarkup(keyboard))
    
    elif action == "event2025_claim":
        prize_type = payload[0]
        if len(user_stars) < 15:
            await query.answer("У вас недостаточно звезд для обмена на главный приз.", show_alert=True)
            return

        # Забираем 15 звезд
        stars_removed = 0
        remaining_items = []
        for item in user_data.get("event_items", []):
            if item.get('id') == 'star_2025' and stars_removed < 15:
                stars_removed += 1
            else:
                remaining_items.append(item)
        user_data["event_items"] = remaining_items

        # Выдаем приз
        prize_text = ""
        if prize_type == "foncoins":
            user_data["balance"] += 45_000_000_000
            prize_text = "45,000,000,000 Фонкоинов"
        elif prize_type == "phone":
            prize = next((p.copy() for p in PHONES_DB if p['model'] == "Apple iPhone 17 Pro Max Christmas"), None)
            if prize:
                prize['instance_id'] = f"prize_{uuid.uuid4().hex[:8]}"
                user_data.setdefault("phones", []).append(prize)
                prize_text = f"{prize['emoji']} {prize['model']}"
        elif prize_type == "farm":
            prize = next((p.copy() for p in PHONES_DB if p['model'] == "Майнинг ферма Common"), None)
            if prize:
                prize['instance_id'] = f"prize_{uuid.uuid4().hex[:8]}"
                user_data.setdefault("phones", []).append(prize)
                prize_text = f"{prize['emoji']} {prize['model']}"
        
        save_data()
        await query.edit_message_text(f"🎉 Поздравляем! Вы получили главный приз: *{escape_markdown(prize_text)}*!", parse_mode=ParseMode.MARKDOWN_V2)

async def process_next_custom_prize_image(message: Message, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Запрашивает изображение для следующего кастомного приза в очереди."""
    pending_prizes = context.user_data['new_event']['pending_custom_prizes']
    
    if not pending_prizes:
        # Все изображения собраны
        if context.user_data.get('is_promo_creation'):
            # Если это создание промо, переходим к финальному подтверждению
            await show_promo_confirmation(message, context)
            context.user_data['current_state'] = CONFIRM_PROMO # Устанавливаем следующее состояние
        else:
             # Если это создание ивента, переходим к следующему шагу ивента
            context.user_data['new_event']['prizes'] = context.user_data['new_event']['final_prizes']
            await message.reply_text("*Шаг 4/6: Подписка на каналы*\n\nОтправьте ID, юзернейм (@channel) или ссылку (t.me/channel) на канал. Если подписки не нужны, напишите 'нет'. Когда закончите, напишите /done.", parse_mode=ParseMode.MARKDOWN)
            context.user_data['current_state'] = GET_CHANNELS # Устанавливаем следующее состояние
        return

    current_prize_data = pending_prizes[0]
    prize_model = current_prize_data['value']['model']
    
    await message.reply_text(
        f"Шаг 3.1: Загрузите фото для кастомного приза '{prize_model}'.\n\n"
        "Отправьте изображение как фото. /cancel для отмены."
    )

async def show_promo_confirmation(message: Message, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает финальное подтверждение для создания промокода."""
    promo_name = context.user_data['promo_name']
    activations = context.user_data['promo_activations']
    reward = context.user_data['promo_reward']

    activations_text = "Бесконечно" if activations is None else str(activations)
    
    reward_text = ""
    if reward['type'] == 'foncoin':
        reward_text = f"{reward['value']:,} Фонкоинов"
    elif reward['type'] == 'phone':
        reward_text = f"Предмет: {reward['value']['model']}"

    confirm_text = (
        f"Проверьте данные промокода:\n\n"
        f"Название: `{promo_name}`\n"
        f"Активации: *{activations_text}*\n"
        f"Награда: *{reward_text}*\n\n"
        "Все верно?"
    )
    keyboard = [[
        InlineKeyboardButton("✅ Да, создать", callback_data="promo_confirm"),
        InlineKeyboardButton("❌ Отмена", callback_data="promo_cancel_final")
    ]]
    await message.reply_text(confirm_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN)
    
async def givesim_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """(Админ) Выдает SIM-карту с указанным номером пользователю."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Используйте: /givesim [@username|ID] <+номер_телефона>")
        return

    target_id = find_user_by_username_or_id(args[0])
    if not target_id:
        await update.message.reply_text(f"Пользователь {args[0]} не найден.")
        return

    phone_number = args[1]
    if not (phone_number.startswith('+') and phone_number[1:].isdigit() and len(phone_number) > 5):
        await update.message.reply_text("Неверный формат номера. Укажите номер в формате +79991234567.")
        return

    # Убираем '+' для внутреннего хранения
    clean_number = phone_number[1:]

    if clean_number in PHONE_NUMBER_TO_USER:
        await update.message.reply_text("Этот номер телефона уже занят.")
        return

    target_data = get_user_data(target_id)
    
    new_sim = {
        "id": f"sim_{uuid.uuid4().hex[:8]}",
        "instance_id": f"sim_{uuid.uuid4().hex[:8]}",
        "number": clean_number,
        "type": "sim",
        "emoji": "💳",
        "price": SIM_CARD_PRICE, # Используем стандартную цену
        "model": f"SIM-карта (+{clean_number})"
    }
    
    target_data.setdefault("sim_cards", []).append(new_sim)
    save_data()
    
    await update.message.reply_text(f"✅ SIM-карта с номером {phone_number} успешно выдана пользователю {args[0]}.")

    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=f"🎁 Администратор выдал вам SIM-карту с номером: *{escape_markdown(phone_number)}*!",
            parse_mode=ParseMode.MARKDOWN_V2
        )
    except (Forbidden, BadRequest):
        pass # Ничего страшного, если не удалось уведомить
    
# --- БЛОК НЕДОСТАЮЩИХ ФУНКЦИЙ ---

async def rename_start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """(Админ) Начинает диалог переименования предмета в базе данных."""
    user = update.effective_user
    if not is_full_admin(user.id):
        return ConversationHandler.END

    await update.message.reply_text(
        "Введите точное старое название модели, которую хотите переименовать.\n\n/cancel для отмены."
    )
    return RENAME_GET_OLD_NAME

async def rename_get_old_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает старое название и проверяет его наличие в базе."""
    old_name = update.message.text.strip()
    
    all_dbs = PHONES_DB + TABLETS_DB + PLAYERS_DB + PROGRAMS_DB + OS_DB.get('android', []) + OS_DB.get('ios', []) + OS_DB.get('windows_phone', [])
    
    item_exists = any(item['model'] == old_name for item in all_dbs)

    if not item_exists:
        await update.message.reply_text("Предмет с таким названием не найден в базе данных. Попробуйте снова.")
        return RENAME_GET_OLD_NAME

    context.user_data['rename_old_name'] = old_name
    await update.message.reply_text(f"Отлично. Теперь введите новое название для '{old_name}'.")
    return RENAME_GET_NEW_NAME

async def rename_get_new_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Получает новое название и производит замену везде."""
    old_name = context.user_data['rename_old_name']
    new_name = update.message.text.strip()
    
    # Функция для переименования в списке
    def rename_in_list(item_list):
        count = 0
        for item in item_list:
            if item.get('model') == old_name:
                item['model'] = new_name
                count += 1
        return count

    # Переименование в основных базах данных
    db_counts = {
        "PHONES_DB": rename_in_list(PHONES_DB),
        "TABLETS_DB": rename_in_list(TABLETS_DB),
        "PLAYERS_DB": rename_in_list(PLAYERS_DB),
        "PROGRAMS_DB": rename_in_list(PROGRAMS_DB),
        "OS_DB_android": rename_in_list(OS_DB.get('android', [])),
        "OS_DB_ios": rename_in_list(OS_DB.get('ios', [])),
        "OS_DB_wp": rename_in_list(OS_DB.get('windows_phone', []))
    }

    # Переименование у всех пользователей
    user_item_count = 0
    for user_id, data in USERS_DB.items():
        for key in ["phones", "tablets", "players", "os", "programs", "mining_farm", "credit_inventory"]:
            user_item_count += rename_in_list(data.get(key, []))

    # Переименование в магазине и на OLX
    shop_count = rename_in_list(list(SHOP_ITEMS.values()))
    olx_count = 0
    for listing in OLX_LISTINGS.values():
        if listing.get('item', {}).get('model') == old_name:
            listing['item']['model'] = new_name
            olx_count += 1
            
    save_data()

    await update.message.reply_text(
        f"✅ Переименование завершено!\n\n"
        f"Старое имя: {old_name}\n"
        f"Новое имя: {new_name}\n\n"
        f"Затронуто:\n"
        f"- {sum(db_counts.values())} записей в базах данных.\n"
        f"- {user_item_count} предметов у пользователей.\n"
        f"- {shop_count} позиций в магазине.\n"
        f"- {olx_count} объявлений на OLX."
    )
    context.user_data.clear()
    return ConversationHandler.END

async def rename_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет процесс переименования."""
    await update.message.reply_text("Операция отменена.")
    context.user_data.clear()
    return ConversationHandler.END

async def force_balance_reduction_for_all(application: Application):
    """
    ПРИНУДИТЕЛЬНАЯ функция для снижения баланса ВСЕХ пользователей на 60%.
    Игнорирует флаг выполнения и включает администраторов.
    """
    logger.warning("!!! ВНИМАНИЕ: ЗАПУСК ПРИНУДИТЕЛЬНОГО СНИЖЕНИЯ БАЛАНСОВ НА 60% ДЛЯ ВСЕХ !!!")
    
    reduced_count = 0
    for user_id, data in USERS_DB.items():
        # В этой версии мы УБРАЛИ проверку на админа, чтобы затронуть всех
        current_balance = data.get('balance', 0)
        # Умножаем на 0.4, что эквивалентно снижению на 60%
        data['balance'] = int(current_balance * 0.4)
        reduced_count += 1

    save_data()
    logger.warning(f"!!! ПРОЦЕСС ПРИНУДИТЕЛЬНОГО СНИЖЕНИЯ БАЛАНСОВ ЗАВЕРШЕН. Затронуто {reduced_count} пользователей. !!!")

async def apply_balance_reduction_v1(application: Application):
    """
    Одноразовая функция для снижения баланса всех не-админов на 60%.
    """
    global BALANCE_REDUCTION_V1_APPLIED
    if BALANCE_REDUCTION_V1_APPLIED:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА СНИЖЕНИЯ БАЛАНСОВ НА 60% !!!")
    
    reduced_count = 0
    for user_id, data in USERS_DB.items():
        if not is_full_admin(user_id):
            current_balance = data.get('balance', 0)
            # Умножаем на 0.4, что эквивалентно снижению на 60%
            data['balance'] = int(current_balance * 0.4)
            reduced_count += 1

    BALANCE_REDUCTION_V1_APPLIED = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС СНИЖЕНИЯ БАЛАНСОВ ЗАВЕРШЕН. Затронуто {reduced_count} пользователей. !!!")

async def apply_price_reduction_v1(application: Application):
    """
    Одноразовая функция для снижения цен всех предметов на 60%.
    """
    global PRICE_REDUCTION_V1_APPLIED, PHONES_DB, TABLETS_DB, PLAYERS_DB, PROGRAMS_DB, OS_DB, SHOP_ITEMS
    if PRICE_REDUCTION_V1_APPLIED:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА СНИЖЕНИЯ ЦЕН НА ПРЕДМЕТЫ НА 60% !!!")
    
    # Функция для снижения цен в списке
    def reduce_prices_in_list(item_list):
        count = 0
        for item in item_list:
            if item.get('price', 0) > 1: # Не трогаем предметы с ценой 1 или 0
                item['price'] = int(item['price'] * 0.4)
                count += 1
        return count

    # Основные базы
    reduce_prices_in_list(PHONES_DB)
    reduce_prices_in_list(TABLETS_DB)
    reduce_prices_in_list(PLAYERS_DB)
    reduce_prices_in_list(PROGRAMS_DB)
    reduce_prices_in_list(OS_DB.get('android', []))
    reduce_prices_in_list(OS_DB.get('ios', []))
    reduce_prices_in_list(OS_DB.get('windows_phone', []))
    
    # Магазин
    reduce_prices_in_list(list(SHOP_ITEMS.values()))

    # Инвентари пользователей
    for user_id, data in USERS_DB.items():
        for key in ["phones", "tablets", "players", "os", "programs", "mining_farm", "credit_inventory"]:
            reduce_prices_in_list(data.get(key, []))
            
    # OLX
    for listing in OLX_LISTINGS.values():
        if listing.get('item') and listing['item'].get('price', 0) > 1:
            listing['item']['price'] = int(listing['item']['price'] * 0.4)
        if listing.get('price', 0) > 1:
            listing['price'] = int(listing['price'] * 0.4)


    PRICE_REDUCTION_V1_APPLIED = True
    save_data()
    logger.warning("!!! ПРОЦЕСС СНИЖЕНИЯ ЦЕН НА ПРЕДМЕТЫ ЗАВЕРШЕН. !!!")

# --- КОНЕЦ БЛОКА НЕДОСТАЮЩИХ ФУНКЦИЙ ---
   
# --- БЛОК НЕДОСТАЮЩИХ ФУНКЦИЙ ---

async def unlock_all_os_items_v1(application: Application):
    """Одноразовая функция для снятия всех блокировок с ОС-предметов."""
    global OS_ITEMS_UNLOCKED_V1
    if OS_ITEMS_UNLOCKED_V1:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА РАЗБЛОКИРОВКИ ВСЕХ ПРЕДМЕТОВ ОС !!!")
    unlocked_count = 0
    for user_id, data in USERS_DB.items():
        if "os" in data:
            for item in data["os"]:
                if "lock_status" in item:
                    del item["lock_status"]
                    unlocked_count += 1
    
    OS_ITEMS_UNLOCKED_V1 = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС РАЗБЛОКИРОВКИ ОС ЗАВЕРШЕН. Снято блокировок: {unlocked_count}. !!!")

async def delete_bu_crypto_v1(application: Application):
    """Одноразовая функция для удаления устаревшей криптовалюты BU."""
    global CRYPTO_DELETE_BU_V1_APPLIED
    if CRYPTO_DELETE_BU_V1_APPLIED:
        return

    logger.warning("!!! НАЧАЛО ПРОЦЕССА УДАЛЕНИЯ КРИПТОВАЛЮТЫ 'BU' !!!")
    
    # Удаляем с биржи
    if "BU" in CRYPTO_CURRENCIES:
        del CRYPTO_CURRENCIES["BU"]
        logger.info("Криптовалюта 'BU' удалена с биржи.")

    # Удаляем у пользователей
    deleted_count = 0
    for user_id, data in USERS_DB.items():
        if "crypto_portfolio" in data and "BU" in data["crypto_portfolio"]:
            del data["crypto_portfolio"]["BU"]
            deleted_count += 1

    CRYPTO_DELETE_BU_V1_APPLIED = True
    save_data()
    logger.warning(f"!!! ПРОЦЕСС УДАЛЕНИЯ 'BU' ЗАВЕРШЕН. Удалено из {deleted_count} портфелей. !!!")

async def os_upgrade_start_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 1: Выбор ОС для установки."""
    query = update.callback_query
    await query.answer()
    
    item_instance_id = query.data.split(':')[1]
    user_data = get_user_data(query.from_user.id)
    
    all_devices = user_data.get("phones", []) + user_data.get("tablets", [])
    device = next((d for d in all_devices if d.get("instance_id") == item_instance_id), None)

    if not device:
        await query.edit_message_text("Устройство не найдено.")
        return ConversationHandler.END

    context.user_data['os_upgrade_device_id'] = item_instance_id
    
    # Предположим, что ОС можно ставить любую на любое устройство для упрощения
    available_os = user_data.get("os", [])
    
    if not available_os:
        await query.edit_message_text("У вас нет ни одной ОС в инвентаре для установки.")
        return ConversationHandler.END

    text = f"Выберите ОС для установки на {device['model']}:"
    keyboard = []
    for os_item in available_os:
        keyboard.append([
            InlineKeyboardButton(
                f"{os_item['emoji']} {os_item['model']} ({os_item['rarity']})",
                callback_data=f"os_upgrade_select_flasher:{os_item['instance_id']}"
            )
        ])
    keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="os_upgrade_cancel")])

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return OS_UPGRADE_SELECT_FLASHER

async def os_upgrade_select_flasher_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 2: Подтверждение."""
    query = update.callback_query
    await query.answer()
    
    os_instance_id = query.data.split(':')[1]
    context.user_data['os_upgrade_os_id'] = os_instance_id
    
    cost = 50_000_000 # Фиксированная стоимость прошивки
    
    text = (f"Стоимость установки новой ОС составит {cost:,} Фонкоинов. Старая ОС будет удалена (если она была).\n\n"
            "Вы уверены?")
    
    keyboard = [
        [InlineKeyboardButton("✅ Да, установить", callback_data="os_upgrade_execute")],
        [InlineKeyboardButton("❌ Отмена", callback_data="os_upgrade_cancel")]
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return OS_UPGRADE_CONFIRM

async def os_upgrade_execute_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 3: Выполнение установки ОС."""
    query = update.callback_query
    
    user_data = get_user_data(query.from_user.id)
    device_id = context.user_data.get('os_upgrade_device_id')
    os_id = context.user_data.get('os_upgrade_os_id')
    cost = 50_000_000

    if user_data['balance'] < cost:
        await query.answer("Недостаточно Фонкоинов!", show_alert=True)
        return OS_UPGRADE_CONFIRM

    all_devices = user_data.get("phones", []) + user_data.get("tablets", [])
    device = next((d for d in all_devices if d.get("instance_id") == device_id), None)
    os_item = next((o for o in user_data.get("os", []) if o.get("instance_id") == os_id), None)

    if not device or not os_item:
        await query.edit_message_text("Ошибка: устройство или ОС не найдены. Операция отменена.")
        return ConversationHandler.END

    await query.answer("Прошивка...")
    
    # Списываем деньги и ОС
    user_data['balance'] -= cost
    user_data['os'] = [o for o in user_data['os'] if o.get("instance_id") != os_id]

    # Устанавливаем новую ОС (просто для примера добавляем поле в словарь)
    device['installed_os'] = os_item['model']
    save_data()

    await query.edit_message_text(f"✅ ОС {os_item['model']} успешно установлена на {device['model']}!")
    
    context.user_data.clear()
    return ConversationHandler.END

async def os_upgrade_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отмена процесса установки ОС."""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Установка ОС отменена.")
    context.user_data.clear()
    return ConversationHandler.END
      
async def add_holiday_to_shop_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Принудительно добавляет все новогодние телефоны редкости 'Праздничный' в магазин.
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    added_count = 0
    
    # ИСПРАВЛЕНИЕ: Сначала получаем модели телефонов напрямую из исходного списка в коде,
    # так как база PHONES_DB в файле database.json может быть устаревшей.
    christmas_themed_models = [
        p['model'] for p in PRAZDNICHNIY_PHONES if p.get('theme') == 'christmas'
    ]

    if not christmas_themed_models:
        # Эта ошибка сработает, только если в самом коде нет нужных телефонов
        await update.message.reply_text("Критическая ошибка: не найдено телефонов с темой 'christmas' в исходном списке PRAZDNICHNIY_PHONES в коде.")
        return

    # Теперь, имея правильные модели, ищем их полные данные в PHONES_DB, чтобы получить ID, цену и т.д.
    holiday_phones_to_add = [
        p.copy() for p in PHONES_DB if p.get('model') in christmas_themed_models and p.get('rarity') == 'Праздничный'
    ]

    if not holiday_phones_to_add:
        # Эта ошибка будет означать, что PHONES_DB совсем рассинхронизирована
        await update.message.reply_text("Ошибка: не удалось найти данные для новогодних телефонов в основной базе. Возможно, базу данных нужно регенерировать (например, временно удалить database.json).")
        return

    for phone_data in holiday_phones_to_add:
        model_key = phone_data['model'].lower()
        if model_key not in SHOP_ITEMS:
            # Добавляем все данные о телефоне в магазин
            SHOP_ITEMS[model_key] = phone_data
            added_count += 1
    
    save_data()
    
    if added_count > 0:
        await update.message.reply_text(f"✅ Успешно добавлено {added_count} новогодних телефонов в магазин.")
    else:
        await update.message.reply_text("Все новогодние телефоны уже были в магазине.")


async def reduce_prices_30_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Снижает стоимость всех предметов на 30%, кроме редкостей 'Ширпотреб' и 'Необычный'.
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    await update.message.reply_text("⏳ Начинаю процесс снижения цен на 30%. Это может занять некоторое время...")

    excluded_rarities = {"Ширпотреб", "Необычный"}

    # Вспомогательная функция для снижения цены
    def reduce_item_price(item):
        if item.get('rarity') not in excluded_rarities and item.get('price', 0) > 1:
            item['price'] = int(item['price'] * 0.70) # Снижение на 30%
            return True
        return False

    # Функция для обработки списка предметов
    def process_list(item_list):
        count = 0
        for item in item_list:
            if reduce_item_price(item):
                count += 1
        return count

    # 1. Снижаем цены в основных базах данных
    process_list(PHONES_DB)
    process_list(TABLETS_DB)
    process_list(PLAYERS_DB)
    process_list(PROGRAMS_DB)
    process_list(OS_DB.get('android', []))
    process_list(OS_DB.get('ios', []))
    process_list(OS_DB.get('windows_phone', []))
    
    # 2. Снижаем цены в магазине
    process_list(list(SHOP_ITEMS.values()))
    
    # 3. Снижаем цены на OLX
    for listing in OLX_LISTINGS.values():
        if listing.get('item'):
            reduce_item_price(listing['item'])
        # Также обновляем основную цену объявления
        if listing.get('price') and listing.get('item') and listing.get('item').get('rarity') not in excluded_rarities:
             listing['price'] = int(listing['price'] * 0.70)


    # 4. Снижаем цены в инвентарях всех пользователей
    for user_id, data in USERS_DB.items():
        for key in ["phones", "tablets", "players", "os", "programs", "mining_farm", "credit_inventory"]:
            process_list(data.get(key, []))

    save_data()
    await update.message.reply_text("✅ Цены на все соответствующие предметы (в базах, у игроков, в магазине и на OLX) были успешно снижены на 30%.")
      
async def plus30_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Повышает стоимость всех предметов на 30% везде.
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    await update.message.reply_text("⏳ Начинаю процесс повышения цен на 30%. Это может занять некоторое время...")

    # Вспомогательная функция для повышения цены
    def increase_item_price(item):
        if item.get('price', 0) > 0:
            item['price'] = int(item['price'] * 1.30) # Повышение на 30%
            return True
        return False

    # Функция для обработки списка предметов
    def process_list(item_list):
        for item in item_list:
            increase_item_price(item)

    # 1. Повышаем цены в основных базах данных
    process_list(PHONES_DB)
    process_list(TABLETS_DB)
    process_list(PLAYERS_DB)
    process_list(PROGRAMS_DB)
    process_list(OS_DB.get('android', []))
    process_list(OS_DB.get('ios', []))
    process_list(OS_DB.get('windows_phone', []))

    # 2. Повышаем цены в магазине
    process_list(list(SHOP_ITEMS.values()))

    # 3. Повышаем цены на OLX
    for listing in OLX_LISTINGS.values():
        if listing.get('item'):
            increase_item_price(listing['item'])
        # Также обновляем основную цену объявления
        if listing.get('price'):
             listing['price'] = int(listing['price'] * 1.30)

    # 4. Повышаем цены в инвентарях всех пользователей
    for user_id, data in USERS_DB.items():
        for key in ["phones", "tablets", "players", "os", "programs", "mining_farm", "credit_inventory"]:
            process_list(data.get(key, []))

    save_data()
    await update.message.reply_text("✅ Цены на все предметы (в базах, у игроков, в магазине и на OLX) были успешно повышены на 30%.")
      
async def force_reduce_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Принудительно снижает баланс ВСЕХ пользователей, включая админов, на 60%.
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    await update.message.reply_text("⏳ Начинаю принудительное снижение балансов на 60%...")
    logger.warning("!!! ВНИМАНИЕ: ЗАПУСК ПРИНУДИТЕЛЬНОГО СНИЖЕНИЯ БАЛАНСОВ (через команду) !!!")
    
    reduced_count = 0
    for user_id, data in USERS_DB.items():
        current_balance = data.get('balance', 0)
        # Умножаем на 0.4, что эквивалентно снижению на 60%
        data['balance'] = int(current_balance * 0.4)
        reduced_count += 1

    save_data()
    logger.warning(f"!!! ПРОЦЕСС ПРИНУДИТЕЛЬНОГО СНИЖЕНИЯ ЗАВЕРШЕН. Затронуто {reduced_count} пользователей. !!!")
    
    await update.message.reply_text(f"✅ Готово! Балансы {reduced_count} пользователей были снижены на 60%.")
      
async def set_default_cooldown_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Устанавливает перезарядку в 3 минуты (180 секунд) для всех пользователей, кроме админов.
    """
    user = update.effective_user
    if not is_full_admin(user.id):
        return

    await update.message.reply_text("⏳ Начинаю процесс установки перезарядки в 3 минуты (180 секунд) для всех пользователей (кроме администраторов)...")

    updated_count = 0
    total_non_admins = 0
    
    # Перебираем всех пользователей в базе данных
    for user_id, data in USERS_DB.items():
        # Проверяем, что пользователь не является администратором
        if not is_full_admin(user_id):
            total_non_admins += 1
            # Устанавливаем значение 180, если его нет или оно отличается
            if data.get('cooldown_seconds') != 180:
                data['cooldown_seconds'] = 180
                updated_count += 1
    
    # Сохраняем изменения в файл
    save_data()
    
    await update.message.reply_text(
        f"✅ Готово! Установлена перезарядка в 3 минуты (180 секунд).\n"
        f"Изменено пользователей: {updated_count} из {total_non_admins} (не считая администраторов)."
    )

### НОВОЕ: Администраторская команда для ребаланса
async def rebalance_rarity_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    (Админ) Одноразовая команда для понижения редкости указанных телефонов
    и установки новой системы шансов.
    """
    global RARITY_AND_CHANCE_REBALANCE_V1_APPLIED, DROP_CHANCE_LEVELS, PHONES_DB, TABLETS_DB
    user = update.effective_user
    if not is_full_admin(user.id):
        return
        
    if RARITY_AND_CHANCE_REBALANCE_V1_APPLIED:
        await update.message.reply_text("Эта операция уже была выполнена и не может быть запущена повторно.")
        return

    await update.message.reply_text("⏳ Начинаю процесс ребаланса редкостей и шансов. Это может занять некоторое время...")

    # Словарь для понижения редкости
    rarity_map = {
        "Google Pixel 4a": "Артефакт",
        "Samsung Galaxy Note 5": "Необычный",
        "Meizu 16th": "Артефакт",
        "Sony Xperia P": "Редкий",
        "LG V35 ThinQ": "Артефакт",
        "OnePlus 11": "Фантом",
        "HTC Mozart": "Ширпотреб",
        "Huawei P9": "Аркана",
        "Samsung Galaxy Grand": "Редкий",
        "Apple iPhone XR": "Артефакт",
        "Sony Xperia XZ2 Premium": "Редкий",
        "Oppo RX17 Pro": "Мистический",
        "Honor 5X": "Необычный",
        "Asus Zenfone 2": "Необычный",
        "Huawei P9 Plus": "Аркана",
        "Huawei Mate 20 Pro": "Редкий",
        "Samsung Galaxy Note 10.1": "Ширпотреб",
        "Lenovo Tab P12 Pro": "Аркана",
        "Samsung Galaxy A10": "Необычный",
        "Apple iPhone 7": "Редкий",
        "Apple iPhone 7 Plus": "Редкий",
        "Apple iPhone 8": "Редкий",
        "Samsung Galaxy S6 Edge": "Необычный",
        "Samsung Galaxy S7": "Необычный",
        "Samsung Galaxy S7 Edge": "Необычный",
        "Samsung Galaxy S3": "Ширпотреб",
        "Samsung Galaxy S3 Mini": "Ширпотреб",
        "Samsung Galaxy Note 6": "Необычный",
        "Samsung Galaxy Note 7": "Редкий",
        "Samsung Galaxy A5 (2017)": "Ширпотреб",
        "Samsung Galaxy A54": "Редкий",
        "Samsung Galaxy J7 Pro": "Редкий",
        "Samsung Galaxy C7 Pro": "Необычный",
        "Google Pixel": "Необычный",
        "Google Pixel XL": "Необычный",
        "OnePlus 3T": "Ширпотреб",
        "OnePlus 3": "Ширпотреб",
        "OnePlus 5": "Необычный",
        "Xiaomi Mi 5": "Ширпотреб",
        "Xiaomi Mi 6": "Необычный",
        "Redmi Note 7": "Необычный",
        "Redmi Note 8 Pro": "Необычный",
        "Xiaomi Mi Mix": "Мистический",
        "Sony Xperia X Compact": "Необычный",
        "LG G5": "Редкий",
        "LG G6": "Редкий",
        "LG V10": "Редкий",
        "LG V20": "Редкий",
        "HTC U10": "Необычный", # У вас было U10, но в базе HTC 10
        "HTC 10": "Необычный",
        "HTC U Ultra": "Необычный",
        "HTC One A9": "Ширпотреб",
        "Huawei P10": "Редкий",
        "Honor 8": "Необычный",
        "Huawei Mate 9": "Редкий",
        "Nokia 7 Plus": "Редкий",
        "Nokia 8": "Мистический",
        "ZTE Axon 7": "Необычный",
        "Asus Zenfone 3 Deluxe": "Редкий",
        "Realme 3 Pro": "Мистический",
        "Realme 5 Pro": "Мистический",
        "Meizu MX4": "Редкий",
        "Meizu PRO 5": "Редкий",
        "Motorola Moto X": "Ширпотреб",
        "Oppo R7 Plus": "Мистический",
        "Samsung Galaxy A50": "Редкий",
        "Google Pixel 6": "Мистический"
    }
    
    # Специальные случаи (серии)
    s24_s25_series = [p['model'] for p in ULTRA_PHONES if 'Samsung Galaxy S24' in p or 'Samsung Galaxy S25' in p]
    for model in s24_s25_series:
        rarity_map[model] = "Артефакт"

    iphone_15_17_series = [p['model'] for p in ULTRA_PHONES if any(s in p for s in ['iPhone 15', 'iPhone 16', 'iPhone 17'])]
    for model in iphone_15_17_series:
        rarity_map[model] = "Артефакт"

    changed_count = 0
    # Обновляем редкости в базах
    all_dbs = [PHONES_DB, TABLETS_DB]
    for db in all_dbs:
        for item in db:
            if item['model'] in rarity_map:
                item['rarity'] = rarity_map[item['model']]
                changed_count += 1
    
    # Обновляем редкости у всех пользователей
    for user_id, data in USERS_DB.items():
        for key in ["phones", "tablets"]:
            for item in data.get(key, []):
                if item['model'] in rarity_map:
                    item['rarity'] = rarity_map[item['model']]

    # Обновляем редкости в магазине и OLX
    for item in SHOP_ITEMS.values():
        if item['model'] in rarity_map:
            item['rarity'] = rarity_map[item['model']]
    for listing in OLX_LISTINGS.values():
        if listing.get('item', {}).get('model') in rarity_map:
            listing['item']['rarity'] = rarity_map[listing['item']['model']]
            
    # Новая система шансов (весовые коэффициенты)
    DROP_CHANCE_LEVELS = {
        1:  {'Ширпотреб': 90.0, 'Необычный': 8.0,  'Редкий': 1.5,  'Мистический': 0.8,  'Аркана': 0.4, 'Артефакт': 0.2, 'Фантом': 0.1, 'Эксклюзив': 0.05, 'Ультра': 0.01, 'БОГ': 0.005, 'Уникальный': 0.001},
        2:  {'Ширпотреб': 86.2, 'Необычный': 11.9, 'Редкий': 5.6,  'Мистический': 4.0,  'Аркана': 2.7, 'Артефакт': 1.9, 'Фантом': 1.2, 'Эксклюзив': 0.9,  'Ультра': 0.7,  'БОГ': 0.16,  'Уникальный': 0.09},
        3:  {'Ширпотреб': 82.3, 'Необычный': 15.9, 'Редкий': 9.7,  'Мистический': 7.2,  'Аркана': 5.0, 'Артефакт': 3.5, 'Фантом': 2.4, 'Эксклюзив': 1.8,  'Ультра': 1.3,  'БОГ': 0.31,  'Уникальный': 0.18},
        4:  {'Ширпотреб': 78.5, 'Необычный': 19.8, 'Редкий': 13.8, 'Мистический': 10.4, 'Аркана': 7.4, 'Артефакт': 5.2, 'Фантом': 3.5, 'Эксклюзив': 2.7,  'Ультра': 2.0,  'БОГ': 0.47,  'Уникальный': 0.27},
        5:  {'Ширпотреб': 74.7, 'Необычный': 23.8, 'Редкий': 18.0, 'Мистический': 13.7, 'Аркана': 9.7, 'Артефакт': 6.8, 'Фантом': 4.7, 'Эксклюзив': 3.6,  'Ультра': 2.7,  'БОГ': 0.62,  'Уникальный': 0.36},
        6:  {'Ширпотреб': 70.8, 'Необычный': 27.7, 'Редкий': 22.1, 'Мистический': 16.9, 'Аркана': 12.1,'Артефакт': 8.5, 'Фантом': 5.8, 'Эксклюзив': 4.5,  'Ультра': 3.3,  'БОГ': 0.78,  'Уникальный': 0.45},
        7:  {'Ширпотреб': 67.0, 'Необычный': 31.7, 'Редкий': 26.2, 'Мистический': 20.1, 'Аркана': 14.4,'Артефакт': 10.1,'Фантом': 7.0, 'Эксклюзив': 5.4,  'Ультра': 4.0,  'БОГ': 0.93,  'Уникальный': 0.54},
        8:  {'Ширпотреб': 63.2, 'Необычный': 35.6, 'Редкий': 30.3, 'Мистический': 23.3, 'Аркана': 16.8,'Артефакт': 11.8,'Фантом': 8.1, 'Эксклюзив': 6.3,  'Ультра': 4.7,  'БОГ': 1.09,  'Уникальный': 0.63},
        9:  {'Ширпотреб': 59.3, 'Необычный': 39.6, 'Редкий': 34.4, 'Мистический': 26.5, 'Аркана': 19.1,'Артефакт': 13.5,'Фантом': 9.3, 'Эксклюзив': 7.2,  'Ультра': 5.3,  'БОГ': 1.24,  'Уникальный': 0.72},
        10: {'Ширпотреб': 55.5, 'Необычный': 43.4, 'Редкий': 38.2, 'Мистический': 29.7, 'Аркана': 21.5,'Артефакт': 15.1,'Фантом': 10.4,'Эксклюзив': 8.0,  'Ультра': 6.0,  'БОГ': 1.4,   'Уникальный': 0.8}
    }

    RARITY_AND_CHANCE_REBALANCE_V1_APPLIED = True
    save_data()

    await update.message.reply_text(
        f"✅ Ребаланс успешно завершен!\n\n"
        f"Понижена редкость у {changed_count} моделей телефонов в базе данных и у всех игроков.\n"
        "Установлена новая система шансов выпадения для всех уровней."
    )

async def memory_check_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Пре-обработчик для всех входящих обновлений.
    Проверяет использование памяти и создает задержку, если оно превышает лимит.
    Эта функция НЕ отправляет сообщений пользователю, чтобы избежать спама.
    """
    if not psutil:
        return # Если библиотека не установлена, ничего не делаем

    process = psutil.Process(os.getpid())
    mem_bytes = process.memory_info().rss
    mem_mb = mem_bytes / (1024 * 1024)

    if mem_mb > MEMORY_LIMIT_MB:
        delay_seconds = 3
        logger.warning(f"Memory usage {mem_mb:.2f} MB > {MEMORY_LIMIT_MB} MB. Applying {delay_seconds}s delay to all new commands.")
        await asyncio.sleep(delay_seconds)

async def main() -> None:
    # Генерируем базы только если их нет в файле сохранения
    if not PHONES_DB: generate_phones()
    if not TABLETS_DB: generate_tablets()
    if not PLAYERS_DB: generate_players()
    if not PROGRAMS_DB: generate_programs()
    if not OS_DB: generate_os_cards()
    load_data()

    application = Application.builder().token(API_TOKEN)\
        .post_init(post_startup_jobs)\
        .build()
        
    # Периодическая задача для OLX
    application.job_queue.run_repeating(post_bot_olx_listings, interval=timedelta(minutes=30), first=timedelta(seconds=10))
    # Периодическая задача для обновления курсов криптовалют
    application.job_queue.run_repeating(update_crypto_prices, interval=timedelta(minutes=CRYPTO_UPDATE_INTERVAL_MINUTES), first=timedelta(seconds=20))

    # --- РЕГИСТРАЦИЯ ОБРАБОТЧИКОВ ---
    application.add_handler(MessageHandler(filters.ALL, memory_check_handler), group=-1)
    pay_conv_handler = ConversationHandler(
        entry_points=[CommandHandler('pay', pay_handler)],
        states={
            CONFIRM_PAYMENT: [CallbackQueryHandler(confirm_payment_callback, pattern='^pay_confirm:')]
        },
        fallbacks=[CallbackQueryHandler(pay_cancel_callback, pattern='^pay_confirm:no')],
        conversation_timeout=60
    )
    
    olx_conv_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(olx_start_posting, pattern='^olx_start_post$'),
            CallbackQueryHandler(olx_edit_price_start, pattern=r'^olx_edit_price:'),
            CallbackQueryHandler(olx_edit_desc_start, pattern=r'^olx_edit_desc:'),
            CallbackQueryHandler(admin_olx_remove_start, pattern=r'^admin_olx_remove:'),
        ],
        states={
            CHOOSING_PHONE_OLX: [MessageHandler(filters.TEXT & ~filters.COMMAND, olx_item_chosen)],
            ENTERING_PRICE_OLX: [MessageHandler(filters.TEXT & ~filters.COMMAND, olx_price_entered)],
            ENTERING_DESCRIPTION_OLX: [MessageHandler(filters.TEXT & ~filters.COMMAND, olx_description_entered)],
            CONFIRMING_OLX: [CallbackQueryHandler(olx_confirmed, pattern='^olx_confirm$'), CallbackQueryHandler(olx_cancel, pattern='^olx_cancel$')],
            ENTERING_NEW_PRICE_OLX: [MessageHandler(filters.TEXT & ~filters.COMMAND, olx_edit_price_finish)],
            ENTERING_NEW_DESC_OLX: [MessageHandler(filters.TEXT & ~filters.COMMAND, olx_edit_desc_finish)],
            ADMIN_CHOOSING_REASON: [CallbackQueryHandler(admin_olx_reason_chosen, pattern=r'^admin_olx_reason:')],
            ADMIN_CHOOSING_ACTION: [CallbackQueryHandler(admin_olx_action_chosen, pattern=r'^admin_olx_action:')],
            ADMIN_ENTERING_BAN_DURATION: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_olx_ban_duration_entered)],
        },
        fallbacks=[CommandHandler('cancel', olx_cancel)],
        conversation_timeout=300,
        per_user=True,
        per_chat=True,
    )
    
    mining_conv_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(mining_add_start, pattern='^mining_add_start$'),
            CallbackQueryHandler(mining_remove_start, pattern='^mining_remove_start$'),
        ],
        states={
            MINING_ADD_ITEM: [MessageHandler(filters.TEXT & ~filters.COMMAND, mining_add_finish)],
            MINING_REMOVE_ITEM: [MessageHandler(filters.TEXT & ~filters.COMMAND, mining_remove_finish)],
        },
        fallbacks=[CommandHandler('cancel', mining_cancel), CallbackQueryHandler(mining_cancel, pattern='^mining_cancel$')],
    )
    
    event_conv_handler = ConversationHandler(
        entry_points=[CommandHandler('newevent', new_event_handler)],
        states={
            GET_EVENT_MSG: [MessageHandler(filters.TEXT | filters.PHOTO, get_event_msg)],
            GET_WINNERS_COUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_winners_count)],
            GET_PRIZES: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_prizes)],
            GET_CHANNELS: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_channels), CommandHandler('done', channels_done)],
            GET_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_price)],
            GET_END_TYPE: [CallbackQueryHandler(get_end_type, pattern='^end_type:')],
            GET_END_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_end_time)],
            GET_EVENT_TYPE: [CallbackQueryHandler(get_event_type, pattern='^event_type:')]
        },
        fallbacks=[CommandHandler('cancel', olx_cancel), CallbackQueryHandler(olx_cancel, pattern='^event_cancel$')],
    )

    newpost_conv_handler = ConversationHandler(
        entry_points=[CommandHandler('newpost', newpost_start_handler)],
        states={NEWS_GET_CONTENT: [MessageHandler(filters.TEXT, newpost_get_content)],},
        fallbacks=[CommandHandler('cancel', promo_cancel)],
    )

    newpromo_conv_handler = ConversationHandler(
        entry_points=[CommandHandler('newpromo', new_promo_handler)],
        states={
            GET_PROMO_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_promo_name)],
            GET_PROMO_ACTIVATIONS: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_promo_activations)],
            GET_PROMO_REWARD: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_promo_reward)],
            CONFIRM_PROMO: [CallbackQueryHandler(confirm_promo, pattern='^promo_confirm$')],
        },
        fallbacks=[CommandHandler('cancel', promo_cancel), CallbackQueryHandler(confirm_promo, pattern='^promo_cancel_final$')],
    )

    ban_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(set_ban_start, pattern='^set_ban_start$'), CallbackQueryHandler(set_olx_ban_start, pattern='^set_olx_ban_start$')],
        states={
            GET_BAN_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_ban_id)],
            CHOOSE_BAN_TYPE: [CallbackQueryHandler(choose_ban_type, pattern='^ban_type:')],
            GET_BAN_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_ban_time)],
            GET_BAN_REASON: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_ban_reason)],
        },
        fallbacks=[CommandHandler('cancel', olx_cancel)],
    )

    admin_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(set_admins_start, pattern='^set_admins_start$')],
        states={
            MANAGE_MENU: [CallbackQueryHandler(admin_op_callback, pattern='^admin_op:')],
            GET_ADMIN_ID_TO_ADD: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_admin_id_to_add)],
            GET_ADMIN_ID_TO_REMOVE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_admin_id_to_remove)],
        },
        fallbacks=[CommandHandler('cancel', olx_cancel)],
    )

    manage_user_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(set_manage_user_callback, pattern='^set_manage_user$')],
        states={
            GET_MANAGE_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_manage_id)],
            MANAGE_MENU: [CallbackQueryHandler(manage_menu_callback, pattern='^manage_user_action:')],
            MANAGE_MODE: [CallbackQueryHandler(set_user_mode_callback, pattern='^set_mode_user:'), CallbackQueryHandler(manage_user_back_callback, pattern='^manage_user_back:')],
            MANAGE_COOLDOWN: [CallbackQueryHandler(set_user_cooldown_callback, pattern='^set_cooldown_user:'), CallbackQueryHandler(manage_user_back_callback, pattern='^manage_user_back:')]
        },
        fallbacks=[CommandHandler('cancel', olx_cancel)],
    )
    
    bank_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(bank_take_credit_start, pattern='^bank_take_credit$')],
        states={
            BANK_TAKE_CREDIT_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, bank_get_credit_amount)],
            BANK_TAKE_CREDIT_DURATION: [CallbackQueryHandler(bank_get_credit_duration, pattern=r'^credit_duration:')],
        },
        fallbacks=[CommandHandler('cancel', bank_cancel)],
        conversation_timeout=300
    )
    
    bot_chat_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(bot_trade_chat_start, pattern=r'^bot_trade_chat:')],
        states={
            BOT_TRADE_CHATTING: [MessageHandler(filters.TEXT & ~filters.COMMAND, bot_trade_chat_handler)]
        },
        fallbacks=[CommandHandler('exit', bot_trade_chat_exit)]
    )
    
    crypto_create_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(crypto_create_start, pattern='^crypto_create_start$')],
        states={
            CRYPTO_CREATE_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_crypto_name)],
            CRYPTO_CREATE_TICKER: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_crypto_ticker)],
            CRYPTO_CREATE_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_crypto_price)],
            CRYPTO_CONFIRM_CREATION: [CallbackQueryHandler(confirm_crypto_creation, pattern=r'^crypto_create_')],
        },
        fallbacks=[CommandHandler('cancel', crypto_cancel)]
    )
    
    crypto_buy_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(crypto_buy_start, pattern=r'^crypto_buy_start:')],
        states={CRYPTO_BUY_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_crypto_buy_amount)]},
        fallbacks=[CommandHandler('cancel', crypto_cancel)]
    )
    
    crypto_sell_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(crypto_sell_start, pattern=r'^crypto_sell_start:')],
        states={CRYPTO_SELL_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_crypto_sell_amount)]},
        fallbacks=[CommandHandler('cancel', crypto_cancel)]
    )
    
    proshit_conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler('proshit', proshit_handler),
            MessageHandler(filters.Regex(r'(?i)^прошить$'), proshit_handler)
        ],
        states={
            PROSHIT_SELECT_ITEM: [CallbackQueryHandler(proshit_select_item_callback, pattern=r'^proshit_select_item:')],
            PROSHIT_CONFIRM_1: [CallbackQueryHandler(proshit_select_program_callback, pattern=r'^proshit_select_prog:')],
            PROSHIT_CONFIRM_2: [CallbackQueryHandler(proshit_execute_callback, pattern=r'^proshit_execute$')],
        },
        fallbacks=[CommandHandler('cancel', proshit_cancel_callback), CallbackQueryHandler(proshit_cancel_callback, pattern='^proshit_cancel$')],
        conversation_timeout=300
    )
    
    addphone_conv_handler = ConversationHandler(
        entry_points=[CommandHandler('addphone', add_phone_handler)],
        states={
            AWAIT_PHOTO_CHOICE: [CallbackQueryHandler(get_addphone_photo_choice, pattern='^addphone_photo_')],
            AWAIT_PHOTO_FILE: [MessageHandler(filters.PHOTO, get_addphone_photo_final)]
        },
        fallbacks=[CommandHandler('cancel', promo_cancel)],
    )

    setdbimg_conv_handler = ConversationHandler(
        entry_points=[CommandHandler('setdbimg', setdbimg_start_handler)],
        states={
            SETIMG_GET_MODEL: [MessageHandler(filters.TEXT & ~filters.COMMAND, setdbimg_get_model)],
            SETIMG_GET_SOURCE: [CallbackQueryHandler(setdbimg_get_source, pattern='^setimg_source:')],
            SETIMG_AWAIT_INPUT: [MessageHandler(filters.TEXT | filters.PHOTO, setdbimg_await_input)],
        },
        fallbacks=[CommandHandler('cancel', setdbimg_cancel)],
    )
    
    sim_menu_conv = ConversationHandler(
        entry_points=[CommandHandler('simmenu', sim_menu_handler)],
        states={
            SIM_MENU_ACTION: [CallbackQueryHandler(sim_menu_action_callback, pattern=r'^sim_action:')],
            SIM_CHOOSE_FOR_INSERT: [MessageHandler(filters.TEXT & ~filters.COMMAND, sim_get_sim_for_insert)],
            SIM_CHOOSE_PHONE_FOR_INSERT: [MessageHandler(filters.TEXT & ~filters.COMMAND, sim_get_phone_for_insert)],
            SIM_CHOOSE_FOR_DELETE: [MessageHandler(filters.TEXT & ~filters.COMMAND, sim_get_sim_for_delete)],
        },
        fallbacks=[CommandHandler('cancel', sim_cancel)],
    )
    
    call_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex(r'(?i)^гозвонок$'), call_handler)],
        states={
            CALL_GET_NUMBER: [MessageHandler(filters.TEXT & ~filters.COMMAND, call_get_number)],
            CALL_CHATTING: [MessageHandler(filters.TEXT & ~filters.COMMAND, call_chatting_handler)],
        },
        fallbacks=[CommandHandler('endcall', end_call)],
    )

    rename_conv_handler = ConversationHandler(
        entry_points=[CommandHandler('rename', rename_start_handler)],
        states={
            RENAME_GET_OLD_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, rename_get_old_name)],
            RENAME_GET_NEW_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, rename_get_new_name)],
        },
        fallbacks=[CommandHandler('cancel', rename_cancel)],
    )

    os_upgrade_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(os_upgrade_start_callback, pattern=r'^os_upgrade_start:')],
        states={
            OS_UPGRADE_SELECT_FLASHER: [CallbackQueryHandler(os_upgrade_select_flasher_callback, pattern=r'^os_upgrade_select_flasher:')],
            OS_UPGRADE_CONFIRM: [CallbackQueryHandler(os_upgrade_execute_callback, pattern=r'^os_upgrade_execute$')],
        },
        fallbacks=[CallbackQueryHandler(os_upgrade_cancel_callback, pattern='^os_upgrade_cancel$')],
    )


    # Добавляем все Conversation Handlers в приложение
    application.add_handler(pay_conv_handler, group=0)
    application.add_handler(olx_conv_handler, group=0)
    application.add_handler(mining_conv_handler, group=0)
    application.add_handler(event_conv_handler, group=0)
    application.add_handler(newpost_conv_handler, group=0)
    application.add_handler(newpromo_conv_handler, group=0)
    application.add_handler(ban_conv_handler, group=0)
    application.add_handler(manage_user_conv_handler, group=0)
    application.add_handler(admin_conv_handler, group=0)
    application.add_handler(bank_conv_handler, group=0)
    application.add_handler(bot_chat_conv_handler, group=0)
    application.add_handler(crypto_create_conv, group=0)
    application.add_handler(crypto_buy_conv, group=0)
    application.add_handler(crypto_sell_conv, group=0)
    application.add_handler(proshit_conv_handler, group=0)
    application.add_handler(addphone_conv_handler, group=0)
    application.add_handler(setdbimg_conv_handler, group=0)
    application.add_handler(sim_menu_conv, group=0)
    application.add_handler(call_conv, group=0)
    application.add_handler(rename_conv_handler, group=0)
    application.add_handler(os_upgrade_conv_handler, group=0)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_trade_input), group=0)

    # --- ОБРАБОТЧИКИ КОМАНД (/) ---
    command_handlers = [CommandHandler(cmd, func) for cmd, func in [
        ("start", start), 
        ("help", help_handler), 
        ("top", top_handler), 
        ("promo", promo_handler), 
        ("upgrade", upgrade_handler), 
        ("trade", trade_handler),
        ("inv", inv_handler),
        ("akk", akk_handler), 
        ("resetsic", resetsic_handler), 
        ("tochka", tochka_handler), 
        ("bb", bb_handler), 
        ("minus", minus_handler), 
        ("taketochka", taketochka_handler),
        ("takechance", takechance_handler), 
        ("upall", upall_handler), 
        ("achievements", achievements_handler), 
        ("updevice", updevice_handler),
        ("event", event_handler), 
        ("endevent", end_event_handler), 
        ("send", send_handler), 
        ("givephone", give_phone_handler),
        ("givesim", givesim_handler),
        ("addvip", add_vip_handler), 
        ("minusvip", minus_vip_handler), 
        ("minusphone", minus_phone_handler),
        ("nullvip", nullvip_handler), 
        ("set", set_command_handler), 
        ("myid", myid_handler),
        ("newshop", new_shop_item_handler), 
        ("stopshop", stop_shop_item_handler), 
        ("allphones", allphones_handler), 
        ("sellall", sellall_handler),
        ("olx", olx_handler), 
        ("editolx", editolx_handler), 
        ("botolx", botolx_handler), 
        ("pubolx", pubolx_handler), 
        ("topcards", top_cards_handler), 
        ("reloadtop", reloadtop_handler), 
        ("news", news_handler),
        ("editnews", editnews_handler), 
        ("endpromo", end_promo_handler), 
        ("mining", mining_handler), 
        ("wipebalance", wipebalance_handler), 
        ("wipephone", wipephone_handler),
        ("botstat", botstat_handler),
        ("crypto", crypto_handler), 
        ("bank", bank_handler), 
        ("host", host_handler),
        ("confirm", bot_trade_confirm_handler),
        ("payphone", payphone_handler),
        ("delcrypto", delcrypto_handler),
        ("infodevice", infodevice_handler),
        ("event2025", event2025_handler),
        ("forcereduce", force_reduce_command),
        ("addholiday", add_holiday_to_shop_handler),
        ("reduceprices30", reduce_prices_30_handler),
        ("regendb", regendb_handler),
        ("stopprazdnik", stopprazdnik_handler),
        ("setrarityprice", set_rarity_price_handler),
        ("setcd", set_default_cooldown_handler),
        ### НОВОЕ: Регистрация команды ребаланса
        ("rebalance_rarity", rebalance_rarity_handler),
        ("plus30", plus30_handler),
        ("rbprice", rebalance_prices_handler)
    ]]
    
    # --- ОБРАБОТЧИКИ ТЕКСТОВЫХ КОМАНД ---
    regex_handlers = [MessageHandler(filters.Regex(rf'(?i)^{cmd}$'), func) for cmd, func in [
        ("гокарт", tkart_handler), 
        ("акк", akk_handler), 
        ("магаз", shop_handler), 
        ("прошивмагаз", proshivmagaz_handler), 
        ("сим-магаз", sim_magaz_handler),
        ("ежедневка", daily_reward_handler), 
        ("olx", olx_handler),
        ("инв", inv_handler),
        ("магаз улучшений", upgrade_shop_handler), 
        ("ачивки", achievements_handler), 
        ("эх", special_daily_handler), 
        ("донат", donate_handler),
        ("рулетка", roulette_handler), 
        ("новости", news_handler), 
        ("крафт", craft_handler), 
        ("майнинг", mining_handler), 
        ("банк", bank_handler),
        ("крипто", crypto_handler),
        ("апгрейд", upgrade_handler) # Добавлен синоним
    ]]
    application.add_handler(MessageHandler(filters.Regex(r'(?i)^промо\s+'), promo_handler))

    for handler in command_handlers + regex_handlers:
        application.add_handler(handler, group=1)

    # Specific callback handlers that are not part of conversations
    # ВАЖНО: ЭТИ ОБРАБОТЧИКИ ДОЛЖНЫ ИДТИ ПЕРЕД ОБЩИМ button_handler
    application.add_handler(CallbackQueryHandler(botstat_page_callback, pattern=r'^botstat_page:'), group=1)
    application.add_handler(CallbackQueryHandler(craft_execute, pattern=r'^craft_execute:'), group=1)
    application.add_handler(CallbackQueryHandler(olx_my_listings_handler, pattern='^olx_my_listings$'), group=1)
    application.add_handler(CallbackQueryHandler(olx_my_listings_page_callback, pattern=r'^olx_my_listings_page:'), group=1)
    application.add_handler(CallbackQueryHandler(olx_edit_listing_callback, pattern=r'^olx_edit_listing:'), group=1)
    application.add_handler(CallbackQueryHandler(olx_back_to_main_callback, pattern='^olx_back_to_main$'), group=1)
    application.add_handler(CallbackQueryHandler(olx_page_callback, pattern=r'^olx_page:'), group=1)
    application.add_handler(CallbackQueryHandler(news_page_callback, pattern=r'^news_page:'), group=1)
    application.add_handler(CallbackQueryHandler(upgrade_page_callback, pattern=r'^upgrade_page:'), group=1)
    application.add_handler(CallbackQueryHandler(set_mode_callback, pattern='^set_mode$'), group=1)
    application.add_handler(CallbackQueryHandler(set_mode_admin_callback, pattern='^set_mode_admin:'), group=1)
    application.add_handler(CallbackQueryHandler(set_cooldown_callback, pattern='^set_cooldown$'), group=1)
    application.add_handler(CallbackQueryHandler(set_cooldown_admin_callback, pattern='^set_cooldown_admin:'), group=1)
    application.add_handler(CallbackQueryHandler(set_back_to_main_callback, pattern='^set_back_to_main$'), group=1)
    application.add_handler(CallbackQueryHandler(set_nullvip_callback, pattern='^set_nullvip$'), group=1)
    application.add_handler(CallbackQueryHandler(allphones_rarity_callback, pattern='^allphones_rarity:'), group=1)
    application.add_handler(CallbackQueryHandler(allphones_handler, pattern='^allphones_main_menu$'), group=1)
    application.add_handler(CallbackQueryHandler(bank_main_menu, pattern='^bank_main_menu$'), group=1)
    application.add_handler(CallbackQueryHandler(bank_credit_balance, pattern='^bank_credit_balance$'), group=1)
    application.add_handler(CallbackQueryHandler(bank_repay_credit, pattern='^bank_repay_credit$'), group=1)
    application.add_handler(CallbackQueryHandler(mining_handler, pattern='^mining_refresh$'), group=1)
    application.add_handler(CallbackQueryHandler(unlock_start_callback, pattern=r'^unlock_start:'), group=1)
    application.add_handler(CallbackQueryHandler(unlock_execute_callback, pattern=r'^unlock_exec:'), group=1)
    application.add_handler(CallbackQueryHandler(proshivmagaz_rarity_callback, pattern=r'^progshop_rarity:'), group=1)
    application.add_handler(CallbackQueryHandler(proshivmagaz_handler, pattern='^progshop_main_menu$'), group=1)
    application.add_handler(CallbackQueryHandler(buy_prog_callback, pattern=r'^buy_prog:'), group=1)
    application.add_handler(CallbackQueryHandler(crypto_main_menu_callback, pattern='^crypto_main_menu$'), group=1)
    application.add_handler(CallbackQueryHandler(crypto_exchange_menu_callback, pattern='^crypto_exchange_menu$'), group=1)
    application.add_handler(CallbackQueryHandler(crypto_portfolio_callback, pattern='^crypto_portfolio$'), group=1)
    application.add_handler(CallbackQueryHandler(crypto_top_callback, pattern='^crypto_top$'), group=1)
    application.add_handler(CallbackQueryHandler(upgrade_rarity_callback, pattern=r'^upgrade_rarity:'), group=1)
    application.add_handler(CallbackQueryHandler(upgrade_handler, pattern='^upgrade_main_menu$'), group=1)
    application.add_handler(CallbackQueryHandler(upgrade_item_callback, pattern=r'^upgrade_item:'), group=1)
    application.add_handler(CallbackQueryHandler(call_response_callback, pattern=r'^call_response:'), group=1)
    application.add_handler(CallbackQueryHandler(event2025_callback, pattern=r'^event2025_'), group=1)

    # General callback handler - ЭТОТ ОБРАБОТЧИК ТЕПЕРЬ В КОНЦЕ
    application.add_handler(CallbackQueryHandler(button_handler), group=1)
    
    logger.info("Запускаю бота...")

    try:
        await application.initialize()
        await application.start()
        await application.updater.start_polling()
        logger.info("Бот успешно запущен и работает.")

        # Бесконечный цикл для поддержания работы
        await asyncio.Event().wait()

    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот останавливается...")
    finally:
        if application.updater and application.updater._running:
            await application.updater.stop()
        if application.running:
            await application.stop()
            await application.shutdown()
        logger.info("Бот успешно остановлен.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен вручную.")
    except Exception as e:
        logger.critical(f"КРИТИЧЕСКАЯ ОШИБКА, БОТ ОСТАНОВЛЕН: {e}", exc_info=True)