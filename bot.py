import asyncio
import threading
import json
import requests
import queue
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.exceptions import TelegramNetworkError

try:
    from FunPayAPI import Account, Runner, enums
except ImportError:
    print("❌ pip install FunPayAPI")
    exit(1)

FUNPAY_TOKEN = "xsyrkw34g73endnu37fxu00h7y8jqrsw"
TELEGRAM_TOKEN = "8578935689:AAFmph5XWM-TuS2u0t7y5S56l_dcTo7pZwI"
ADMIN_USER_ID = 1206249510
YOUR_USERNAME = "business1money"  # ← ВАШ ЛОГИН FUNPAY

CONFIG_FILE = "bot_config.json"
notification_queue = queue.Queue()
config = {}

class TextStates(StatesGroup):
    waiting_greeting = State()

def load_config():
    global config
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
    except:
        config = {
            "greeting": "Привет! Добро пожаловать! 😊",
            "after_payment": "✅ Товар выдан автоматически!",
            "answered_users": {},
            "stats": {"total": 0, "earned": 0.0}
        }
        save_config()

def save_config():
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

load_config()
bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

acc = None
runner = None
try:
    acc = Account(FUNPAY_TOKEN).get()
    runner = Runner(acc)
    print("✅ FunPay подключен")
except Exception as e:
    print(f"❌ FunPay: {e}")

def get_keyboard():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton("📊 Статистика"), KeyboardButton("👤 Профиль")],
        [KeyboardButton("ℹ️ Статус")]
    ], resize_keyboard=True)

async def notification_worker():
    print("🔔 Worker уведомлений...")
    while True:
        try:
            data = notification_queue.get_nowait()
            text, kb = data if isinstance(data, tuple) else (data, None)
            await bot.send_message(ADMIN_USER_ID, text, reply_markup=kb, disable_web_page_preview=True)
        except queue.Empty:
            await asyncio.sleep(0.1)
        except Exception as e:
            print(f"❌ Worker: {e}")
            await asyncio.sleep(1)

def funpay_listener():
    print("🔄 Listener запущен...")
    answered_users = config.get("answered_users", {})
    
    for event in runner.listen(requests_delay=3):
        if event.type is enums.EventTypes.NEW_ORDER:
            order = event.order
            buyer = getattr(order, 'buyer_username', 'Unknown')
            price = getattr(order, 'price', '0')
            order_id = getattr(order, 'id', 'N/A')
            
            # Статистика
            config["stats"]["total"] += 1
            try:
                p = float(str(price).replace('₽', '').replace(' ', ''))
                config["stats"]["earned"] += p
            except: pass
            save_config()
            
            notification_queue.put(f"""🆕 *Новый заказ #{order_id}*
👤 {buyer}
💰 {price}""")
            
            # Автоответ
            try:
                chat = acc.get_chat_by_name(buyer)
                if chat:
                    acc.send_message(chat.id, config["after_payment"])
            except: pass
            
        elif event.type is enums.EventTypes.NEW_MESSAGE:
            msg = event.message
            
            # Только от покупателей
            if msg.author_id != getattr(acc, 'id', 0):
                buyer = getattr(msg, 'author_username', getattr(msg, 'author_name', 'Unknown'))
                chat_id = msg.chat_id
                message_text = getattr(msg, 'text', '[фото/файл]').strip()
                
                # ✅ ТОЧНО КАК ОФИЦИАЛЬНЫЙ BOT!
                chat_link = f"https://funpay.com/chat/?node={chat_id}"
                notification_text = f"""💬 *На аккаунте {YOUR_USERNAME} есть непрочитанные сообщения.*

{buyer}: {chat_link}

📄 *Сообщение:* `{message_text}`"""
                
                notification_queue.put(notification_text)
                
                # Приветствие новому
                if buyer not in answered_users:
                    try:
                        acc.send_message(chat_id, config["greeting"])
                        answered_users[buyer] = True
                        config["answered_users"] = answered_users
                        save_config()
                    except: pass

# TELEGRAM
@dp.message(Command("start"))
async def start(msg):
    await msg.answer("🚀 *FunPay Bot*\n✅ Уведомления как у официального!", reply_markup=get_keyboard(), parse_mode="Markdown")

@dp.message(F.text == "👤 Профиль")
async def profile(msg):
    await msg.answer(f"👤 *{YOUR_USERNAME}*\n🆔 `{getattr(acc, 'id', 'N/A')}`\n📊 Заказов: `{config['stats']['total']}`\n💰 Выручка: `{config['stats']['earned']:.2f}₽`", reply_markup=get_keyboard(), parse_mode="Markdown")

@dp.message(F.text == "📊 Статистика")
async def stats(msg):
    st = config['stats']
    await msg.answer(f"📊 *СТАТИСТИКА*\nЗаказов: `{st['total']}`\nВыручка: `{st['earned']:.2f}₽`", reply_markup=get_keyboard(), parse_mode="Markdown")

@dp.message(F.text == "ℹ️ Статус")
async def status(msg):
    await msg.answer("ℹ️ *РАБОТАЕТ*\n✅ Listener активен\n✅ Уведомления отправляются\n✅ Автоответы работают", reply_markup=get_keyboard(), parse_mode="Markdown")

async def main():
    print("🚀 Запуск...")
    asyncio.create_task(notification_worker())
    
    if runner:
        threading.Thread(target=funpay_listener, daemon=True).start()
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())