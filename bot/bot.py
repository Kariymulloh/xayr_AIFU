import os
import sys
import json
import random
import asyncio
import sqlite3
import re
from datetime import datetime, timedelta, timezone
from openpyxl import Workbook

from aiogram import Bot, Dispatcher, Router, F, types
from aiogram.filters import Command, StateFilter
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.types import FSInputFile

# Set stdout to UTF-8 (only in local/interactive mode)
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Configuration — environment variable'lardan olinadi
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8897945342:AAFE9IiXCj_Y0FiP1ES0MtPTSIKg1c_gtqo")
SUPPORT_GROUP_ID = int(os.environ.get("SUPPORT_GROUP_ID", "3729066815"))
MAIN_ADMIN_ID = int(os.environ.get("MAIN_ADMIN_ID", "5672908862"))
CHANNEL_USERNAME = os.environ.get("CHANNEL_USERNAME", "@aifu_university")
CHANNEL_URL = os.environ.get("CHANNEL_URL", "https://t.me/aifu_university")
# Vercel'da faqat /tmp papkasiga yozish mumkin
DB_FILE = os.environ.get("DB_FILE", "/tmp/bot_database.db")

# Uzbekistan 14 Administrative Regions
REGIONS = [
    "Toshkent shahri",
    "Toshkent viloyati",
    "Andijon viloyati",
    "Buxoro viloyati",
    "Farg'ona viloyati",
    "Jizzax viloyati",
    "Namangan viloyati",
    "Navoiy viloyati",
    "Qashqadaryo viloyati",
    "Samarqand viloyati",
    "Sirdaryo viloyati",
    "Surxondaryo viloyati",
    "Xorazm viloyati",
    "Qoraqalpog'iston Respublikasi"
]

# States
class Registration(StatesGroup):
    waiting_for_name = State()
    waiting_for_phone = State()
    waiting_for_region = State()

class SupportState(StatesGroup):
    waiting_for_message = State()

class AdminState(StatesGroup):
    waiting_for_new_admin_id = State()
    waiting_for_bulk_message = State()

# ----------------- DATABASE UTILITIES -----------------

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Users table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        last_name TEXT,
        phone TEXT,
        region TEXT,
        registered_at TEXT,
        status TEXT
    )
    """)
    
    # Admins table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS admins (
        id INTEGER PRIMARY KEY
    )
    """)
    
    # Pre-populate main admin
    cursor.execute("INSERT OR IGNORE INTO admins (id) VALUES (?)", (MAIN_ADMIN_ID,))
    
    # Tests table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        correct_answers INTEGER,
        time_spent INTEGER,
        taken_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )
    """)
    
    # Active tests table (to store state of current tests)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS active_tests (
        user_id INTEGER PRIMARY KEY,
        questions TEXT, -- JSON list of question dicts
        current_index INTEGER,
        correct_count INTEGER,
        started_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )
    """)
    
    # Admin messages table for mapping support replies
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS admin_messages (
        group_message_id INTEGER PRIMARY KEY,
        user_id INTEGER
    )
    """)
    
    conn.commit()
    conn.close()

def db_add_user(user_id, username, status='started'):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
    INSERT OR IGNORE INTO users (id, username, status)
    VALUES (?, ?, ?)
    """, (user_id, username, status))
    conn.commit()
    conn.close()

def db_register_user(user_id, first_name, last_name, phone, region, registered_at):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
    INSERT OR REPLACE INTO users (id, username, first_name, last_name, phone, region, registered_at, status)
    VALUES (
        ?, 
        (SELECT username FROM users WHERE id = ?), 
        ?, ?, ?, ?, ?, 
        'registered'
    )
    """, (user_id, user_id, first_name, last_name, phone, region, registered_at))
    conn.commit()
    conn.close()

def db_get_user(user_id):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def db_update_user_username(user_id, username):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET username = ? WHERE id = ?", (username, user_id))
    conn.commit()
    conn.close()

def db_is_admin(user_id):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM admins WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row is not None

def db_add_admin(admin_id):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO admins (id) VALUES (?)", (admin_id,))
    conn.commit()
    conn.close()

def db_remove_admin(admin_id):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM admins WHERE id = ?", (admin_id,))
    conn.commit()
    conn.close()

def db_get_all_admins():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM admins")
    rows = cursor.fetchall()
    conn.close()
    return [row[0] for row in rows]

def db_add_test_result(user_id, correct_answers, time_spent, taken_at):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO tests (user_id, correct_answers, time_spent, taken_at)
    VALUES (?, ?, ?, ?)
    """, (user_id, correct_answers, time_spent, taken_at))
    conn.commit()
    conn.close()

def db_get_today_test_count(user_id, date_str):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    # taken_at matches YYYY-MM-DD
    cursor.execute("""
    SELECT COUNT(*) FROM tests 
    WHERE user_id = ? AND substr(taken_at, 1, 10) = ?
    """, (user_id, date_str))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def db_get_active_test(user_id):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM active_tests WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def db_save_active_test(user_id, questions_json, current_index, correct_count, started_at):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
    INSERT OR REPLACE INTO active_tests (user_id, questions, current_index, correct_count, started_at)
    VALUES (?, ?, ?, ?, ?)
    """, (user_id, questions_json, current_index, correct_count, started_at))
    conn.commit()
    conn.close()

def db_delete_active_test(user_id):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM active_tests WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def db_save_admin_message(group_message_id, user_id):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
    INSERT OR REPLACE INTO admin_messages (group_message_id, user_id)
    VALUES (?, ?)
    """, (group_message_id, user_id))
    conn.commit()
    conn.close()

def db_get_user_for_message(group_message_id):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM admin_messages WHERE group_message_id = ?", (group_message_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

def db_get_leaderboard():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            t.user_id, 
            u.first_name, 
            u.last_name, 
            u.username,
            SUM(t.correct_answers) as total_correct, 
            SUM(t.time_spent) as total_time
        FROM tests t
        JOIN users u ON t.user_id = u.id
        GROUP BY t.user_id
        ORDER BY total_correct DESC, total_time ASC
        LIMIT 20
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def db_get_user_rank_and_stats(user_id):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            t.user_id,
            SUM(t.correct_answers) as total_correct,
            SUM(t.time_spent) as total_time
        FROM tests t
        GROUP BY t.user_id
        ORDER BY total_correct DESC, total_time ASC
    """)
    rows = cursor.fetchall()
    conn.close()
    
    rank = None
    user_stats = None
    for i, row in enumerate(rows):
        if row['user_id'] == user_id:
            rank = i + 1
            user_stats = dict(row)
            break
    return rank, user_stats

def db_get_users_by_target(target):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    if target == "registered":
        cursor.execute("SELECT id FROM users WHERE status = 'registered'")
    elif target == "tested":
        cursor.execute("SELECT DISTINCT user_id as id FROM users WHERE id IN (SELECT DISTINCT user_id FROM tests)")
    else: # 'started' or 'all'
        cursor.execute("SELECT id FROM users")
        
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ----------------- TIME UTILITIES -----------------

def get_uzb_now():
    return datetime.now(timezone(timedelta(hours=5)))

def get_uzb_date_str():
    return get_uzb_now().strftime('%Y-%m-%d')
    
def get_uzb_datetime_str():
    return get_uzb_now().strftime('%Y-%m-%d %H:%M:%S')

# ----------------- CHAT ID HELPERS -----------------

def get_group_chat_ids(raw_id):
    ids = [raw_id]
    if raw_id > 0:
        ids.append(-raw_id)
        ids.append(-1000000000000 - raw_id)
        try:
            ids.append(int(f"-100{raw_id}"))
        except ValueError:
            pass
    return ids

# Load Questions
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
QUESTIONS_PATH = os.path.join(SCRIPT_DIR, "questions.json")

try:
    with open(QUESTIONS_PATH, "r", encoding="utf-8") as f:
        QUESTIONS = json.load(f)
except Exception as e:
    print(f"CRITICAL: Failed to load questions.json: {e}")
    QUESTIONS = []

# ----------------- INITIALIZE BOT & DISPATCHER -----------------

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
router = Router()
dp.include_router(router)

# ----------------- KEYBOARD HELPERS -----------------

async def get_main_keyboard(user_id: int):
    builder = ReplyKeyboardBuilder()
    builder.button(text="Testni boshlash 🚀")
    builder.button(text="Reyting 🏆")
    builder.button(text="Profil 👤")
    builder.button(text="Adminga yozish ✍️")
    if db_is_admin(user_id):
        builder.button(text="Admin Panel ⚙️")
    builder.adjust(2, 2, 1 if db_is_admin(user_id) else 0)
    return builder.as_markup(resize_keyboard=True)

async def check_subscription(user_id: int) -> bool:
    if db_is_admin(user_id):
        return True
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_USERNAME, user_id=user_id)
        if member.status in ("creator", "administrator", "member"):
            return True
    except Exception as e:
        # If the bot is not admin in the channel, log error but allow to pass
        print(f"Error checking membership for {user_id} in {CHANNEL_USERNAME}: {e}")
        return True
    return False

# Send Subscription Prompt
async def prompt_subscription(message: types.Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="Kanalga a'zo bo'lish 📢", url=CHANNEL_URL)
    kb.button(text="A'zolikni tekshirish 🔄", callback_data="check_sub")
    kb.adjust(1)
    
    await message.answer(
        f"Botdan foydalanish uchun rasmiy kanalimizga a'zo bo'ling:\n{CHANNEL_URL}",
        reply_markup=kb.as_markup()
    )

# ----------------- COMMANDS -----------------

@router.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    username = message.from_user.username
    
    # Save initial user
    db_add_user(user_id, username)
    if username:
         db_update_user_username(user_id, username)
         
    # Check subscription
    if not await check_subscription(user_id):
        await prompt_subscription(message)
        return
        
    user = db_get_user(user_id)
    if not user or user['status'] != 'registered':
        await message.answer("Assalomu alaykum! Bizning test botimizga xush kelibsiz. Botdan foydalanish uchun ro'yxatdan o'teb boshlang.")
        await start_registration(message, state)
    else:
        kb = await get_main_keyboard(user_id)
        # Check active test
        active = db_get_active_test(user_id)
        if active:
            await message.answer("Sizda tugallanmagan test bor. Uni davom ettiramiz! ⏳", reply_markup=kb)
            await send_active_question(message.chat.id, active)
        else:
            test_kb = InlineKeyboardBuilder()
            test_kb.button(text="Testni boshlash 🚀", callback_data="start_test_btn")
            await message.answer(
                "Siz muvaffaqiyatli ro'yxatdan o'tgansiz!\n\nTestga tayyormisiz?",
                reply_markup=test_kb.as_markup()
            )
            await message.answer("Kerakli menyuni tanlang:", reply_markup=kb)

@router.message(Command("cancel"))
async def cmd_cancel(message: types.Message, state: FSMContext):
    await state.clear()
    kb = await get_main_keyboard(message.from_user.id)
    await message.answer("Amal bekor qilindi. Bosh menyu:", reply_markup=kb)

# ----------------- REGISTRATION FLOW -----------------

async def start_registration(message: types.Message, state: FSMContext):
    await state.set_state(Registration.waiting_for_name)
    await message.answer("Iltimos, ism va familiyangizni kiriting (Masalan: Ali Valiyev):", reply_markup=types.ReplyKeyboardRemove())

@router.message(Registration.waiting_for_name)
async def process_name(message: types.Message, state: FSMContext):
    name_text = message.text.strip()
    if len(name_text) < 3 or ' ' not in name_text:
        await message.answer("Iltimos, ism va familiyangizni to'liq kiriting (bo'shliq bilan ajrating, masalan: Ali Valiyev):")
        return
        
    await state.update_data(name=name_text)
    await state.set_state(Registration.waiting_for_phone)
    
    kb = ReplyKeyboardBuilder()
    kb.button(text="Telefon raqamni yuborish 📞", request_contact=True)
    await message.answer(
        "Iltimos, telefon raqamingizni pastdagi tugma orqali yuboring yoki qo'lda kiriting (+998XXXXXXXXX ko'rinishida):",
        reply_markup=kb.as_markup(resize_keyboard=True)
    )

@router.message(Registration.waiting_for_phone)
async def process_phone(message: types.Message, state: FSMContext):
    phone = ""
    if message.contact:
        phone = message.contact.phone_number
    else:
        text = message.text.strip()
        # Validate Uzbek phone numbers
        if re.match(r'^\+?998\d{9}$', text):
            phone = text
        else:
            await message.answer("Telefon raqami noto'g'ri shaklda kiritildi. Iltimos, +998XXXXXXXXX ko'rinishida kiriting:")
            return
            
    await state.update_data(phone=phone)
    await state.set_state(Registration.waiting_for_region)
    
    # Uzbek regions inline keyboard
    kb = InlineKeyboardBuilder()
    for reg in REGIONS:
        kb.button(text=reg, callback_data=f"reg:{reg}")
    kb.adjust(2) # 2 columns
    
    await message.answer("Iltimos, yashash hududingizni tanlang:", reply_markup=kb.as_markup())

@router.callback_query(F.data.startswith("reg:"))
async def process_region(callback: types.CallbackQuery, state: FSMContext):
    # Retrieve FSM Data
    data = await state.get_data()
    if 'name' not in data or 'phone' not in data:
        await callback.answer("Xatolik yuz berdi. Iltimos ro'yxatdan o'tishni qaytadan boshlang.", show_alert=True)
        await state.clear()
        return
        
    region = callback.data.split("reg:")[1]
    name_parts = data['name'].split(' ', 1)
    first_name = name_parts[0]
    last_name = name_parts[1] if len(name_parts) > 1 else ""
    
    db_register_user(
        user_id=callback.from_user.id,
        first_name=first_name,
        last_name=last_name,
        phone=data['phone'],
        region=region,
        registered_at=get_uzb_datetime_str()
    )
    
    await state.clear()
    await callback.answer("Muvaffaqiyatli ro'yxatdan o'tdingiz!")
    await callback.message.delete()
    
    kb = await get_main_keyboard(callback.from_user.id)
    test_kb = InlineKeyboardBuilder()
    test_kb.button(text="Testni boshlash 🚀", callback_data="start_test_btn")
    
    await callback.message.answer(
        "Muvaffaqiyatli ro'yxatdan o'tdingiz! 🎉\n\nTestga tayyormisiz?",
        reply_markup=test_kb.as_markup()
    )
    await callback.message.answer("Menyu faollashtirildi:", reply_markup=kb)

# ----------------- SUBSCRIPTION CALLBACK -----------------

@router.callback_query(F.data == "check_sub")
async def process_check_sub(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    if await check_subscription(user_id):
        await callback.answer("Obuna tekshirildi. Xush kelibsiz! ✅")
        await callback.message.delete()
        
        user = db_get_user(user_id)
        if not user or user['status'] != 'registered':
            await start_registration(callback.message, state)
        else:
            kb = await get_main_keyboard(user_id)
            test_kb = InlineKeyboardBuilder()
            test_kb.button(text="Testni boshlash 🚀", callback_data="start_test_btn")
            await callback.message.answer(
                "Siz muvaffaqiyatli ro'yxatdan o'tgansiz!\n\nTestga tayyormisiz?",
                reply_markup=test_kb.as_markup()
            )
            await callback.message.answer("Menyu faollashtirildi:", reply_markup=kb)
    else:
        await callback.answer("Siz hali kanalimizga a'zo bo'lmadingiz! ❌", show_alert=True)

# ----------------- TEST LOGIC -----------------

async def send_active_question(chat_id: int, active_test):
    questions = json.loads(active_test['questions'])
    idx = active_test['current_index']
    q = questions[idx]
    
    letters = ["A", "B", "C", "D"]
    text = f"📝 Savol {idx + 1}/10:\n\n{q['question']}\n\n"
    for i, opt in enumerate(q['options']):
        text += f"{letters[i]}) {opt}\n"
        
    kb = InlineKeyboardBuilder()
    for i in range(len(q['options'])):
        kb.button(text=letters[i], callback_data=f"ans:{idx}:{i}")
    kb.adjust(4)
    
    await bot.send_message(chat_id=chat_id, text=text, reply_markup=kb.as_markup())

async def run_test_start(message_or_callback, user_id):
    # Check Subscription
    if not await check_subscription(user_id):
        if isinstance(message_or_callback, types.CallbackQuery):
            await message_or_callback.answer("Avval kanalga obuna bo'ling!", show_alert=True)
            await prompt_subscription(message_or_callback.message)
        else:
            await prompt_subscription(message_or_callback)
        return
        
    # Check Registration
    user = db_get_user(user_id)
    if not user or user['status'] != 'registered':
        if isinstance(message_or_callback, types.CallbackQuery):
            await message_or_callback.answer("Avval ro'yxatdan o'ting!", show_alert=True)
            await message_or_callback.message.answer("Tizimdan foydalanish uchun ro'yxatdan o'tishingiz kerak.")
        else:
            await message_or_callback.answer("Tizimdan foydalanish uchun ro'yxatdan o'tishingiz kerak.")
        return
        
    # Check Active Test
    active = db_get_active_test(user_id)
    if active:
        if isinstance(message_or_callback, types.CallbackQuery):
            await message_or_callback.answer("Tugallanmagan testingiz yuklandi.")
            await message_or_callback.message.answer("Sizda tugallanmagan test bor. Uni davom ettiramiz! ⏳")
        else:
            await message_or_callback.answer("Sizda tugallanmagan test bor. Uni davom ettiramiz! ⏳")
        await send_active_question(user_id, active)
        return
        
    # Check Daily Limit
    today_count = db_get_today_test_count(user_id, get_uzb_date_str())
    if today_count > 0:
        msg_text = "Siz bugun test topshirdingiz! Keyingi testni ertaga topshirishingiz mumkin. 🗓"
        if isinstance(message_or_callback, types.CallbackQuery):
            await message_or_callback.answer(msg_text, show_alert=True)
        else:
            await message_or_callback.answer(msg_text)
        return
        
    # Start New Test
    if not QUESTIONS:
        msg_text = "Tizimda savollar topilmadi. Keyinroq qayta urunib ko'ring."
        if isinstance(message_or_callback, types.CallbackQuery):
            await message_or_callback.answer(msg_text, show_alert=True)
        else:
            await message_or_callback.answer(msg_text)
        return
        
    selected = random.sample(QUESTIONS, 10)
    db_save_active_test(
        user_id=user_id,
        questions_json=json.dumps(selected, ensure_ascii=False),
        current_index=0,
        correct_count=0,
        started_at=get_uzb_datetime_str()
    )
    
    active = db_get_active_test(user_id)
    if isinstance(message_or_callback, types.CallbackQuery):
        await message_or_callback.answer("Test boshlandi! Omad yor bo'lsin! 👍")
        await message_or_callback.message.delete()
        
    await send_active_question(user_id, active)

@router.message(F.text == "Testni boshlash 🚀")
async def process_msg_start_test(message: types.Message):
    await run_test_start(message, message.from_user.id)

@router.callback_query(F.data == "start_test_btn")
async def process_callback_start_test(callback: types.CallbackQuery):
    await run_test_start(callback, callback.from_user.id)

@router.callback_query(F.data.startswith("ans:"))
async def process_answer(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    _, q_idx_str, opt_idx_str = callback.data.split(":")
    q_idx = int(q_idx_str)
    opt_idx = int(opt_idx_str)
    
    active = db_get_active_test(user_id)
    if not active:
        await callback.answer("Faol test topilmadi.", show_alert=True)
        await callback.message.delete()
        return
        
    if active['current_index'] != q_idx:
        await callback.answer("Ushbu savol eskirgan.", show_alert=True)
        return
        
    questions = json.loads(active['questions'])
    q = questions[q_idx]
    
    # Check correctness
    correct_idx = q['correct_option_index']
    is_correct = (opt_idx == correct_idx)
    
    correct_count = active['correct_count']
    if is_correct:
        correct_count += 1
        
    next_idx = q_idx + 1
    
    if next_idx < 10:
        # Update session
        db_save_active_test(
            user_id=user_id,
            questions_json=active['questions'],
            current_index=next_idx,
            correct_count=correct_count,
            started_at=active['started_at']
        )
        
        # Show feedback in popup and edit message to next question
        feedback = "To'g'ri! ✅" if is_correct else "Noto'g'ri! ❌"
        await callback.answer(feedback)
        
        # Edit current message for next question
        next_q = questions[next_idx]
        letters = ["A", "B", "C", "D"]
        text = f"📝 Savol {next_idx + 1}/10:\n\n{next_q['question']}\n\n"
        for i, opt in enumerate(next_q['options']):
            text += f"{letters[i]}) {opt}\n"
            
        kb = InlineKeyboardBuilder()
        for i in range(len(next_q['options'])):
            kb.button(text=letters[i], callback_data=f"ans:{next_idx}:{i}")
        kb.adjust(4)
        
        await callback.message.edit_text(text=text, reply_markup=kb.as_markup())
    else:
        # End of test
        started_dt = datetime.strptime(active['started_at'], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone(timedelta(hours=5)))
        now_dt = get_uzb_now()
        time_spent = int((now_dt - started_dt).total_seconds())
        if time_spent < 0:
            time_spent = 0
            
        # Log result
        db_add_test_result(user_id, correct_count, time_spent, get_uzb_datetime_str())
        db_delete_active_test(user_id)
        
        # Feedback popup
        await callback.answer("Test yakunlandi! 🏁")
        
        # Clean current message
        letters = ["A", "B", "C", "D"]
        text = f"📝 Savol {q_idx + 1}/10:\n\n{q['question']}\n\n"
        for i, opt in enumerate(q['options']):
            text += f"{letters[i]}) {opt}\n"
        text += f"\nSiz tanladingiz: {letters[opt_idx]} (To'g'ri javob: {letters[correct_idx]})\n\nTest yakunlandi! ✅"
        await callback.message.edit_text(text=text)
        
        # Send result summary
        minutes = time_spent // 60
        seconds = time_spent % 60
        time_display = f"{minutes} daqiqa {seconds} soniya" if minutes > 0 else f"{seconds} soniya"
        
        summary = (
            f"🏆 Test natijangiz:\n\n"
            f"✅ To'g'ri javoblar: {correct_count}/10\n"
            f"⏱ Sarflangan vaqt: {time_display}\n\n"
            f"Bugun boshqa test ishlay olmaysiz. Yangi testlar ertaga taqdim etiladi! 😊"
        )
        await callback.message.answer(summary)

# ----------------- LEADERBOARD & RATINGS -----------------

@router.message(F.text == "Reyting 🏆")
async def process_rating(message: types.Message):
    # Check Subscription
    if not await check_subscription(message.from_user.id):
        await prompt_subscription(message)
        return
        
    leaderboard = db_get_leaderboard()
    
    text = "🏆 TOP-20 REYTING\n\n"
    if not leaderboard:
        text += "Hali hech kim test topshirmagan."
    else:
        for idx, row in enumerate(leaderboard, 1):
            name = f"{row['first_name'] or ''} {row['last_name'] or ''}".strip()
            username = f" (@{row['username']})" if row['username'] else ""
            
            minutes = row['total_time'] // 60
            seconds = row['total_time'] % 60
            time_display = f"{minutes}m {seconds}s" if minutes > 0 else f"{seconds}s"
            
            text += f"{idx}. {name}{username} — {row['total_correct']} ta to'g'ri | ⏱ {time_display}\n"
            
    # Get user rank
    rank, stats = db_get_user_rank_and_stats(message.from_user.id)
    text += "\n" + "-"*30 + "\n"
    if rank:
        minutes = stats['total_time'] // 60
        seconds = stats['total_time'] % 60
        time_display = f"{minutes}m {seconds}s" if minutes > 0 else f"{seconds}s"
        text += f"👤 Sizning o'rningiz: {rank}-o'rin\n✅ To'g'ri javoblar: {stats['total_correct']} ta\n⏱ Umumiy vaqt: {time_display}"
    else:
        text += "👤 Siz hali test topshirmagansiz."
        
    await message.answer(text)

# ----------------- PROFIL -----------------

@router.message(F.text == "Profil 👤")
async def process_profile(message: types.Message):
    # Check Subscription
    if not await check_subscription(message.from_user.id):
        await prompt_subscription(message)
        return
        
    user = db_get_user(message.from_user.id)
    if not user or user['status'] != 'registered':
        await message.answer("Siz hali ro'yxatdan o'tmagansiz.")
        return
        
    rank, stats = db_get_user_rank_and_stats(message.from_user.id)
    
    name = f"{user['first_name'] or ''} {user['last_name'] or ''}".strip()
    phone = user['phone']
    region = user['region']
    reg_date = user['registered_at'] or "Noma'lum"
    
    text = (
        f"👤 SHAXSIY PROFIL\n\n"
        f"Ism Familya: {name}\n"
        f"Telefon: {phone}\n"
        f"Hudud: {region}\n"
        f"Ro'yxatdan o'tilgan sana: {reg_date}\n\n"
    )
    
    if rank:
        minutes = stats['total_time'] // 60
        seconds = stats['total_time'] % 60
        time_display = f"{minutes}m {seconds}s" if minutes > 0 else f"{seconds}s"
        text += (
            f"📊 Statistika:\n"
            f"- Reytingdagi o'rni: {rank}-o'rin\n"
            f"- To'g'ri javoblar: {stats['total_correct']} ta\n"
            f"- Umumiy vaqt: {time_display}"
        )
    else:
        text += "📊 Statistika: Hali test topshirmagansiz."
        
    await message.answer(text)

# ----------------- SUPPORT MESSAGE FORWARDING -----------------

@router.message(F.text == "Adminga yozish ✍️")
async def process_write_to_admin(message: types.Message, state: FSMContext):
    # Check Subscription
    if not await check_subscription(message.from_user.id):
        await prompt_subscription(message)
        return
        
    await state.set_state(SupportState.waiting_for_message)
    await message.answer(
        "Adminga yubormoqchi bo'lgan murojaatingizni yozing (Matn, rasm yoki boshqa fayl yuborishingiz mumkin):\n\nBekor qilish uchun /cancel buyrug'ini yuboring.",
        reply_markup=types.ReplyKeyboardRemove()
    )

@router.message(SupportState.waiting_for_message)
async def process_support_message(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    name = f"{message.from_user.first_name or ''} {message.from_user.last_name or ''}".strip()
    username = f"@{message.from_user.username}" if message.from_user.username else "yo'q"
    
    header_text = (
        f"📩 Yangi murojaat!\n"
        f"👤 Kimdan: {name} ({username})\n"
        f"🆔 ID: {user_id}\n"
        f"👇 Quyidagi xabarga javob yozish (Reply) orqali foydalanuvchiga javob yuborishingiz mumkin."
    )
    
    header_msg = None
    copied_msg = None
    
    # Send to support group
    for chat_id in get_group_chat_ids(SUPPORT_GROUP_ID):
        try:
            header_msg = await bot.send_message(chat_id=chat_id, text=header_text)
            copied_msg = await message.copy_to(chat_id=chat_id)
            break
        except Exception as e:
            print(f"Failed to send support message to {chat_id}: {e}")
            
    if not header_msg or not copied_msg:
        await message.answer(
            "Tizimda xatolik yuz berdi. Murojaat adminga yuborilmadi. Iltimos keyinroq qayta urunib ko'ring.",
            reply_markup=await get_main_keyboard(user_id)
        )
        await state.clear()
        return
        
    # Save mapping
    db_save_admin_message(header_msg.message_id, user_id)
    db_save_admin_message(copied_msg.message_id, user_id)
    
    await state.clear()
    kb = await get_main_keyboard(user_id)
    await message.answer("Murojaatingiz adminga yuborildi. Tez orada javob olasiz! 😊", reply_markup=kb)

# Handle replies in the group
@router.message(F.chat.id.in_(get_group_chat_ids(SUPPORT_GROUP_ID)))
async def process_group_reply(message: types.Message):
    if not message.reply_to_message:
        return
        
    replied_msg_id = message.reply_to_message.message_id
    user_id = db_get_user_for_message(replied_msg_id)
    
    if user_id:
        try:
            await bot.send_message(chat_id=user_id, text="💬 Admin javobi:")
            await message.copy_to(chat_id=user_id)
            await message.reply("Javob foydalanuvchiga muvaffaqiyatli yuborildi! ✅")
        except Exception as e:
            await message.reply(f"Javobni yuborishda xatolik: {e} ❌")

# ----------------- ADMIN PANEL -----------------

@router.message(F.text == "Admin Panel ⚙️")
async def process_admin_panel(message: types.Message):
    if not db_is_admin(message.from_user.id):
        return
        
    kb = InlineKeyboardBuilder()
    kb.button(text="Adminlar boshqaruvi 👥", callback_data="admin_mgmt")
    kb.button(text="Ommaviy xabar yuborish 📢", callback_data="admin_bulk")
    kb.button(text="Baza yuklab olish (Excel) 📊", callback_data="admin_excel")
    kb.adjust(1)
    
    await message.answer("Admin Panelga xush kelibsiz! Kerakli amalni tanlang:", reply_markup=kb.as_markup())

@router.callback_query(F.data == "admin_menu")
async def process_admin_menu_callback(callback: types.CallbackQuery, state: FSMContext):
    if not db_is_admin(callback.from_user.id):
        await callback.answer("Siz admin emassiz!", show_alert=True)
        return
    await state.clear()
    
    kb = InlineKeyboardBuilder()
    kb.button(text="Adminlar boshqaruvi 👥", callback_data="admin_mgmt")
    kb.button(text="Ommaviy xabar yuborish 📢", callback_data="admin_bulk")
    kb.button(text="Baza yuklab olish (Excel) 📊", callback_data="admin_excel")
    kb.adjust(1)
    
    await callback.message.edit_text("Admin Panelga xush kelibsiz! Kerakli amalni tanlang:", reply_markup=kb.as_markup())

# Admin Management Sub-Menu
@router.callback_query(F.data == "admin_mgmt")
async def process_admin_mgmt(callback: types.CallbackQuery):
    if not db_is_admin(callback.from_user.id):
        return
        
    kb = InlineKeyboardBuilder()
    kb.button(text="Yangi admin qo'shish ➕", callback_data="add_admin")
    kb.button(text="Adminni o'chirish ❌", callback_data="del_admin_list")
    kb.button(text="Orqaga ⬅️", callback_data="admin_menu")
    kb.adjust(1)
    
    await callback.message.edit_text("Adminlarni boshqarish:", reply_markup=kb.as_markup())

@router.callback_query(F.data == "add_admin")
async def process_add_admin_cb(callback: types.CallbackQuery, state: FSMContext):
    if not db_is_admin(callback.from_user.id):
        return
        
    await state.set_state(AdminState.waiting_for_new_admin_id)
    await callback.message.edit_text(
        "Yangi adminning Telegram ID raqamini kiriting:\n\nBekor qilish uchun /cancel deb yozing."
    )

@router.message(AdminState.waiting_for_new_admin_id)
async def process_new_admin_id(message: types.Message, state: FSMContext):
    if not db_is_admin(message.from_user.id):
        return
        
    text = message.text.strip()
    if not text.isdigit():
        await message.answer("ID faqat sonlardan iborat bo'lishi kerak. Qayta kiriting yoki bekor qilish uchun /cancel yozing:")
        return
        
    new_admin_id = int(text)
    db_add_admin(new_admin_id)
    
    await state.clear()
    kb = await get_main_keyboard(message.from_user.id)
    await message.answer(f"ID {new_admin_id} egasi muvaffaqiyatli admin etib tayinlandi! ✅", reply_markup=kb)
    
    # Return to admin panel
    kb_admin = InlineKeyboardBuilder()
    kb_admin.button(text="Admin Panel ⚙️", callback_data="admin_menu")
    await message.answer("Admin Panelga qaytish:", reply_markup=kb_admin.as_markup())

@router.callback_query(F.data == "del_admin_list")
async def process_del_admin_list(callback: types.CallbackQuery):
    if not db_is_admin(callback.from_user.id):
        return
        
    admins = db_get_all_admins()
    
    kb = InlineKeyboardBuilder()
    for adm in admins:
        # Don't allow deleting the main admin
        if adm == MAIN_ADMIN_ID:
            continue
        kb.button(text=f"O'chirish {adm}", callback_data=f"del_adm:{adm}")
        
    kb.button(text="Orqaga ⬅️", callback_data="admin_mgmt")
    kb.adjust(1)
    
    await callback.message.edit_text("O'chirmoqchi bo'lgan adminni tanlang:", reply_markup=kb.as_markup())

@router.callback_query(F.data.startswith("del_adm:"))
async def process_delete_admin(callback: types.CallbackQuery):
    if not db_is_admin(callback.from_user.id):
        return
        
    admin_to_del = int(callback.data.split(":")[1])
    db_remove_admin(admin_to_del)
    
    await callback.answer("Admin o'chirildi! ✅")
    
    # Refresh list
    admins = db_get_all_admins()
    kb = InlineKeyboardBuilder()
    for adm in admins:
        if adm == MAIN_ADMIN_ID:
            continue
        kb.button(text=f"O'chirish {adm}", callback_data=f"del_adm:{adm}")
        
    kb.button(text="Orqaga ⬅️", callback_data="admin_mgmt")
    kb.adjust(1)
    
    await callback.message.edit_text("O'chirmoqchi bo'lgan adminni tanlang:", reply_markup=kb.as_markup())

# Excel Export
@router.callback_query(F.data == "admin_excel")
async def process_admin_excel(callback: types.CallbackQuery):
    if not db_is_admin(callback.from_user.id):
        return
        
    await callback.answer("Baza yig'ilmoqda. Kuting...", show_alert=False)
    
    filename = "users_database.xlsx"
    
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Calculate ranks
        cursor.execute("""
            SELECT 
                user_id, 
                SUM(correct_answers) as total_correct, 
                SUM(time_spent) as total_time
            FROM tests
            GROUP BY user_id
            ORDER BY total_correct DESC, total_time ASC
        """)
        rank_rows = cursor.fetchall()
        user_ranks = {}
        for rank_idx, r in enumerate(rank_rows):
            user_ranks[r['user_id']] = rank_idx + 1
            
        # Get all users
        cursor.execute("SELECT * FROM users")
        users = cursor.fetchall()
        
        wb = Workbook()
        ws = wb.active
        ws.title = "Foydalanuvchilar"
        
        headers = [
            "T/r", "Telegram ID", "Username", "Ism", "Familiya", 
            "Telefon", "Hudud", "Ro'yxatdan o'tgan sana", "Status",
            "Ishlagan testlari", "Jami to'g'ri javoblari", "Jami sarflangan vaqt (soniya)", 
            "O'rtacha vaqt (soniya)", "Reytingdagi o'rni"
        ]
        ws.append(headers)
        
        for idx, u in enumerate(users, 1):
            u_id = u['id']
            # Get stats
            cursor.execute("SELECT COUNT(*), SUM(correct_answers), SUM(time_spent) FROM tests WHERE user_id = ?", (u_id,))
            tests_count, total_correct, total_time = cursor.fetchone()
            
            tests_count = tests_count or 0
            total_correct = total_correct or 0
            total_time = total_time or 0
            
            avg_time = int(total_time / tests_count) if tests_count > 0 else 0
            rank = user_ranks.get(u_id, "Hali topshirmagan")
            
            ws.append([
                idx,
                str(u_id),
                f"@{u['username']}" if u['username'] else "",
                u['first_name'] or "",
                u['last_name'] or "",
                u['phone'] or "",
                u['region'] or "",
                u['registered_at'] or "",
                u['status'] or "",
                tests_count,
                total_correct,
                total_time,
                avg_time,
                rank
            ])
            
        conn.close()
        wb.save(filename)
        
        excel_file = FSInputFile(filename)
        await callback.message.reply_document(excel_file, caption="Foydalanuvchilarning eng so'nggi ma'lumotlar bazasi (Excel formatida) 📊")
        
        # Delete file after sending
        if os.path.exists(filename):
            os.remove(filename)
            
    except Exception as e:
        await callback.message.reply(f"Xatolik yuz berdi: {e}")

# Bulk Mailing Menu
@router.callback_query(F.data == "admin_bulk")
async def process_admin_bulk(callback: types.CallbackQuery):
    if not db_is_admin(callback.from_user.id):
        return
        
    kb = InlineKeyboardBuilder()
    kb.button(text="Start berganlar", callback_data="bulk_target:started")
    kb.button(text="Ro'yxatdan o'tganlar", callback_data="bulk_target:registered")
    kb.button(text="Bir marta bo'lsada test ishlaganlar", callback_data="bulk_target:tested")
    kb.button(text="Umumiy hammaga", callback_data="bulk_target:all")
    kb.button(text="Orqaga ⬅️", callback_data="admin_menu")
    kb.adjust(1)
    
    await callback.message.edit_text("Xabarni kimlarga yubormoqchisiz:", reply_markup=kb.as_markup())

@router.callback_query(F.data.startswith("bulk_target:"))
async def process_bulk_target(callback: types.CallbackQuery, state: FSMContext):
    if not db_is_admin(callback.from_user.id):
        return
        
    target = callback.data.split(":")[1]
    await state.update_data(bulk_target=target)
    await state.set_state(AdminState.waiting_for_bulk_message)
    
    targets_uz = {
        "started": "Start berganlar",
        "registered": "Ro'yxatdan o'tganlar",
        "tested": "Bir marta bo'lsada test ishlaganlar",
        "all": "Umumiy hammaga"
    }
    
    await callback.message.edit_text(
        f"Guruh: {targets_uz[target]}\n\nYubormoqchi bo'lgan post/xabarni yuboring (Bu matn, rasm, video, hujjat va hk. bo'lishi mumkin):\n\nBekor qilish uchun /cancel deb yozing."
    )

@router.message(AdminState.waiting_for_bulk_message)
async def process_bulk_message(message: types.Message, state: FSMContext):
    if not db_is_admin(message.from_user.id):
        return
        
    data = await state.get_data()
    target = data.get('bulk_target')
    await state.clear()
    
    if not target:
        await message.answer("Xatolik yuz berdi. Qayta urunib ko'ring.")
        return
        
    users = db_get_users_by_target(target)
    
    status_msg = await message.answer(f"Xabar yuborilmoqda. Jami foydalanuvchilar: {len(users)}...")
    
    success = 0
    fail = 0
    
    for idx, u in enumerate(users, 1):
        user_id = u['id']
        try:
            await message.copy_to(chat_id=user_id)
            success += 1
            await asyncio.sleep(0.05) # Rate limit protection
        except Exception as e:
            print(f"Failed to send bulk to {user_id}: {e}")
            fail += 1
            
        # Update progress every 50 users
        if idx % 50 == 0:
            try:
                await status_msg.edit_text(
                    f"Xabar yuborilmoqda...\n\nYuborildi: {idx}/{len(users)}\n"
                    f"Muvaffaqiyatli: {success}\nMuvaffaqiyatsiz: {fail}"
                )
            except Exception:
                pass
                
    await status_msg.edit_text(
        f"Xabar yuborish yakunlandi! 🎉\n\n"
        f"Jami: {len(users)}\n"
        f"Muvaffaqiyatli: {success}\n"
        f"Muvaffaqiyatsiz: {fail}"
    )
    
    # Return keyboard
    kb = await get_main_keyboard(message.from_user.id)
    await message.answer("Bosh menyu:", reply_markup=kb)

# ----------------- AUTOMATED DAILY NOTIFICATION SCHEDULER -----------------

async def daily_reminder_scheduler(bot: Bot):
    while True:
        try:
            now = get_uzb_now()
            # Daily at 8:00 AM Tashkent Time (UTC+5)
            target_time = now.replace(hour=8, minute=0, second=0, microsecond=0)
            if now >= target_time:
                target_time += timedelta(days=1)
                
            sleep_seconds = (target_time - now).total_seconds()
            print(f"Scheduler: Keyingi habar yuborilishi {target_time} da ( {sleep_seconds:.1f} soniyadan keyin )")
            await asyncio.sleep(sleep_seconds)
            
            print("Scheduler: Yangi kunlik bildirishnomalar yuborilmoqda...")
            users = db_get_users_by_target("registered")
            
            kb = InlineKeyboardBuilder()
            kb.button(text="Testni boshlash 🚀", callback_data="start_test_btn")
            
            success_count = 0
            for user in users:
                user_id = user['id']
                try:
                    await bot.send_message(
                        chat_id=user_id,
                        text="Yangi kun boshlandi! ☀️\nBugungi 10 ta yangi testni ishlash imkoniga egasiz. O'z bilimingizni sinab ko'ring!",
                        reply_markup=kb.as_markup()
                    )
                    success_count += 1
                    await asyncio.sleep(0.05) # Rate limit protection
                except Exception as e:
                    print(f"Daily scheduler: {user_id} ga yuborishda xatolik: {e}")
                    
            print(f"Scheduler: Bildirishnoma {success_count}/{len(users)} foydalanuvchiga muvaffaqiyatli yuborildi.")
        except Exception as e:
            print(f"Scheduler xatosi: {e}")
            await asyncio.sleep(60)

# Startup Hook to run the daily scheduler in the background
async def on_startup(bot: Bot):
    asyncio.create_task(daily_reminder_scheduler(bot))

# ----------------- MAIN RUNNER -----------------

async def main():
    # Setup database
    init_db()
    print("Database initialized.")
    
    # Startup tasks
    dp.startup.register(on_startup)
    
    # Start polling
    print("Bot is starting...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("Bot stopped.")
