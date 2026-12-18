import asyncio
import os
import shutil
import sqlite3
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

TOKEN = os.getenv("BOT_TOKEN")
DEFAULT_DB = "kutubxona.db"
DB_NAME = os.getenv("DB_PATH", "/data/kutubxona.db")

ADMIN_IDS: set[int] = {7700158256}


def is_admin(user_id: int | None) -> bool:
    if user_id is None:
        return False
    return user_id in ADMIN_IDS


def build_menu(user_id: int | None) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="📚 Kitoblar"), KeyboardButton(text="🔎 Qidiruv")],
        [KeyboardButton(text="👤 O‘quvchilar"), KeyboardButton(text="📦 Ijara")],
        [KeyboardButton(text="📂 Boshqa jadvallar"), KeyboardButton(text="📄 Hisobot")],
    ]
    if is_admin(user_id):
        rows.insert(2, [KeyboardButton(text="➕ Kitob qo‘shish")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def build_other_menu(user_id: int | None) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="✍️ Mualliflar"), KeyboardButton(text="🧑‍💼 Xodimlar")],
        [KeyboardButton(text="🏛 Kutubxona")],
    ]
    if is_admin(user_id):
        rows.append([KeyboardButton(text="➕ Muallif qo‘shish")])
        rows.append([
            KeyboardButton(text="➕ Xodim qo‘shish"),
            KeyboardButton(text="➕ O‘quvchi qo‘shish"),
        ])
    rows.append([KeyboardButton(text="⬅️ Asosiy menyu")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def ensure_db_file() -> None:
    db_dir = os.path.dirname(DB_NAME)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    if not os.path.exists(DB_NAME) and os.path.exists(DEFAULT_DB):
        shutil.copy2(DEFAULT_DB, DB_NAME)


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    ensure_db_file()
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS kutubxona (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nomi TEXT,
            manzil TEXT
        );
        CREATE TABLE IF NOT EXISTS mualliflar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ism TEXT,
            davlat TEXT
        );
        CREATE TABLE IF NOT EXISTS xodimlar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ism TEXT,
            lavozim TEXT
        );
        CREATE TABLE IF NOT EXISTS adabiyotlar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nomi TEXT NOT NULL,
            muallif TEXT,
            holat TEXT DEFAULT 'mavjud'
        );
        CREATE TABLE IF NOT EXISTS oquvchilar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ism TEXT NOT NULL,
            guruh TEXT
        );
        CREATE TABLE IF NOT EXISTS ijara (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kitob_id INTEGER,
            oquvchi_ism TEXT,
            sana TEXT,
            qaytarildi INTEGER DEFAULT 0
        );
    """)
    conn.commit()
    conn.close()


async def send_chunked(message: Message, text: str, reply_markup=None) -> None:
    limit = 3900
    if len(text) <= limit:
        await message.answer(text, reply_markup=reply_markup)
        return
    for i in range(0, len(text), limit):
        part = text[i : i + limit]
        await message.answer(part, reply_markup=reply_markup if i == 0 else None)


dp = Dispatcher()
user_state: dict[int, str] = {}


@dp.message(CommandStart())
async def start_cmd(message: Message):
    uid = message.from_user.id if message.from_user else None
    if uid is not None:
        user_state.pop(uid, None)
    await message.answer(
        "Kutubxona axborot tizimi botiga xush kelibsiz!\nKerakli bo‘limni tanlang:",
        reply_markup=build_menu(uid),
    )


@dp.message(F.text == "⬅️ Asosiy menyu")
async def back_to_main(message: Message):
    uid = message.from_user.id if message.from_user else None
    if uid is not None:
        user_state.pop(uid, None)
    await message.answer("Asosiy menyu:", reply_markup=build_menu(uid))


@dp.message(F.text == "📂 Boshqa jadvallar")
async def other_tables_menu(message: Message):
    uid = message.from_user.id if message.from_user else None
    await message.answer("Qo‘shimcha jadvallarni tanlang:", reply_markup=build_other_menu(uid))


@dp.message(F.text == "📚 Kitoblar")
async def list_books(message: Message):
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, nomi, muallif, holat FROM adabiyotlar ORDER BY id"
    ).fetchall()
    conn.close()
    if not rows:
        await message.answer("Kitoblar ro‘yxati bo‘sh.")
        return
    lines = [
        f"{r['id']}. {r['nomi']} — {r['muallif'] or '-'} ({r['holat'] or 'mavjud'})"
        for r in rows
    ]
    await send_chunked(message, "📚 Kitoblar ro‘yxati:\n\n" + "\n".join(lines))


@dp.message(F.text == "🔎 Qidiruv")
async def ask_search(message: Message):
    if not message.from_user:
        return
    user_state[message.from_user.id] = "search"
    await message.answer("Qidirilayotgan kitob nomi yoki muallifini yozing:")


@dp.message(F.text == "👤 O‘quvchilar")
async def list_students(message: Message):
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, ism, guruh FROM oquvchilar ORDER BY id"
    ).fetchall()
    conn.close()
    if not rows:
        await message.answer("O‘quvchilar ro‘yxati bo‘sh.")
        return
    lines = [f"{r['id']}. {r['ism']} ({r['guruh'] or '-'})" for r in rows]
    await send_chunked(message, "👤 O‘quvchilar:\n\n" + "\n".join(lines))


@dp.message(F.text == "✍️ Mualliflar")
async def list_authors(message: Message):
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, ism, davlat FROM mualliflar ORDER BY id"
    ).fetchall()
    conn.close()
    if not rows:
        await message.answer("Mualliflar jadvali bo‘sh.")
        return
    lines = [
        f"{r['id']}. {r['ism'] or '-'} ({r['davlat'] or '-'})" for r in rows
    ]
    await send_chunked(message, "✍️ Mualliflar:\n\n" + "\n".join(lines))


@dp.message(F.text == "🧑‍💼 Xodimlar")
async def list_staff(message: Message):
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, ism, lavozim FROM xodimlar ORDER BY id"
    ).fetchall()
    conn.close()
    if not rows:
        await message.answer("Xodimlar jadvali bo‘sh.")
        return
    lines = [
        f"{r['id']}. {r['ism'] or '-'} — {r['lavozim'] or '-'}" for r in rows
    ]
    await send_chunked(message, "🧑‍💼 Xodimlar:\n\n" + "\n".join(lines))


@dp.message(F.text == "🏛 Kutubxona")
async def list_libraries(message: Message):
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, nomi, manzil FROM kutubxona ORDER BY id"
    ).fetchall()
    conn.close()
    if not rows:
        await message.answer("Kutubxona ma’lumotlari topilmadi.")
        return
    lines = [
        f"{r['id']}. {r['nomi'] or '-'} — {r['manzil'] or '-'}" for r in rows
    ]
    await send_chunked(message, "🏛 Kutubxona:\n\n" + "\n".join(lines))


@dp.message(F.text == "➕ Kitob qo‘shish")
async def ask_add_book(message: Message):
    uid = message.from_user.id if message.from_user else None
    if not is_admin(uid):
        await message.answer("Bu amal faqat administrator uchun.")
        return
    user_state[uid] = "add_book"
    await message.answer(
        "Yangi kitobni `Nomi | Muallif` formatida yuboring:\nMasalan: `Algoritmlar | Aliyev B.`"
    )


@dp.message(F.text == "➕ Muallif qo‘shish")
async def ask_add_author(message: Message):
    uid = message.from_user.id if message.from_user else None
    if not is_admin(uid):
        await message.answer("Bu amal faqat administrator uchun.")
        return
    user_state[uid] = "add_author"
    await message.answer(
        "Yangi muallifni `Ism Familiya | Davlat yoki yil` formatida yuboring:\nMasalan: `Abdulla Qodiriy | 1894`"
    )


@dp.message(F.text == "➕ Xodim qo‘shish")
async def ask_add_staff(message: Message):
    uid = message.from_user.id if message.from_user else None
    if not is_admin(uid):
        await message.answer("Bu amal faqat administrator uchun.")
        return
    user_state[uid] = "add_staff"
    await message.answer(
        "Yangi xodimni `Ism Familiya | Lavozim` formatida yuboring:\nMasalan: `Karimov Jasur | kutubxonachi`"
    )


@dp.message(F.text == "➕ O‘quvchi qo‘shish")
async def ask_add_student(message: Message):
    uid = message.from_user.id if message.from_user else None
    if not is_admin(uid):
        await message.answer("Bu amal faqat administrator uchun.")
        return
    user_state[uid] = "add_student"
    await message.answer(
        "Yangi o‘quvchini `Ism Familiya | Guruh yoki toifa` formatida yuboring:\nMasalan: `Aliyeva Madina | talaba`"
    )


@dp.message(F.text == "📦 Ijara")
async def list_rentals(message: Message):
    conn = get_conn()
    rows = conn.execute("""
        SELECT
            ijara.id,
            ijara.kitob_id,
            adabiyotlar.nomi AS kitob_nomi,
            ijara.oquvchi_ism,
            ijara.sana,
            ijara.qaytarildi
        FROM ijara
        LEFT JOIN adabiyotlar ON ijara.kitob_id = adabiyotlar.id
        ORDER BY ijara.id
    """).fetchall()
    conn.close()
    if not rows:
        await message.answer("Hozircha ijara yozuvlari yo‘q.")
        return
    lines = []
    for r in rows:
        kitob = r["kitob_nomi"] or (f"Kitob #{r['kitob_id']}" if r["kitob_id"] else "Noma’lum kitob")
        oquvchi = r["oquvchi_ism"] or "Noma’lum o‘quvchi"
        sana = r["sana"] or "-"
        holat = "Qaytarilgan" if r["qaytarildi"] else "Ijarada"
        lines.append(f"{r['id']}. {kitob} -> {oquvchi} ({sana}) | {holat}")
    await send_chunked(message, "📦 Ijara ro‘yxati:\n\n" + "\n".join(lines))


@dp.message(F.text == "📄 Hisobot")
async def report_cmd(message: Message):
    conn = get_conn()
    books_cnt = conn.execute("SELECT COUNT(*) FROM adabiyotlar").fetchone()[0]
    stud_cnt = conn.execute("SELECT COUNT(*) FROM oquvchilar").fetchone()[0]
    authors_cnt = conn.execute("SELECT COUNT(*) FROM mualliflar").fetchone()[0]
    staff_cnt = conn.execute("SELECT COUNT(*) FROM xodimlar").fetchone()[0]
    active_rent = conn.execute("SELECT COUNT(*) FROM ijara WHERE qaytarildi = 0").fetchone()[0]
    conn.close()
    await message.answer(
        "📄 Kutubxona hisoboti:\n"
        f"• Jami kitoblar: {books_cnt}\n"
        f"• O‘quvchilar: {stud_cnt}\n"
        f"• Mualliflar: {authors_cnt}\n"
        f"• Xodimlar: {staff_cnt}\n"
        f"• Hozir ijarada: {active_rent}"
    )


@dp.message()
async def handle_state(message: Message):
    if not message.from_user or not message.text:
        return
    uid = message.from_user.id
    state = user_state.get(uid)
    raw = message.text.strip()

    if state == "search":
        q = f"%{raw}%"
        conn = get_conn()
        rows = conn.execute(
            "SELECT id, nomi, muallif, holat FROM adabiyotlar WHERE nomi LIKE ? OR muallif LIKE ? ORDER BY id",
            (q, q),
        ).fetchall()
        conn.close()
        user_state.pop(uid, None)
        if not rows:
            await message.answer("Mos kitob topilmadi.")
            return
        lines = [
            f"{r['id']}. {r['nomi']} — {r['muallif'] or '-'} ({r['holat'] or 'mavjud'})"
            for r in rows
        ]
        await send_chunked(message, "🔎 Qidiruv natijasi:\n\n" + "\n".join(lines))

    elif state == "add_book":
        user_state.pop(uid, None)
        if not is_admin(uid):
            await message.answer("Bu amal faqat administrator uchun.")
            return
        parts = [p.strip() for p in raw.split("|", 1)]
        nomi = parts[0]
        muallif = parts[1] if len(parts) > 1 else ""
        if not nomi:
            await message.answer("Kitob nomi bo‘sh bo‘lmasligi kerak.")
            return
        conn = get_conn()
        conn.execute(
            "INSERT INTO adabiyotlar (nomi, muallif, holat) VALUES (?, ?, 'mavjud')",
            (nomi, muallif),
        )
        conn.commit()
        conn.close()
        await message.answer(f"✅ Kitob qo‘shildi: {nomi}")

    elif state == "add_author":
        user_state.pop(uid, None)
        if not is_admin(uid):
            await message.answer("Bu amal faqat administrator uchun.")
            return
        parts = [p.strip() for p in raw.split("|", 1)]
        ism = parts[0]
        davlat = parts[1] if len(parts) > 1 else ""
        if not ism:
            await message.answer("Muallif ismi bo‘sh bo‘lmasligi kerak.")
            return
        conn = get_conn()
        conn.execute(
            "INSERT INTO mualliflar (ism, davlat) VALUES (?, ?)",
            (ism, davlat),
        )
        conn.commit()
        conn.close()
        await message.answer(f"✅ Muallif qo‘shildi: {ism}")

    elif state == "add_staff":
        user_state.pop(uid, None)
        if not is_admin(uid):
            await message.answer("Bu amal faqat administrator uchun.")
            return
        parts = [p.strip() for p in raw.split("|", 1)]
        ism = parts[0]
        lavozim = parts[1] if len(parts) > 1 else ""
        if not ism:
            await message.answer("Xodim ismi bo‘sh bo‘lmasligi kerak.")
            return
        conn = get_conn()
        conn.execute(
            "INSERT INTO xodimlar (ism, lavozim) VALUES (?, ?)",
            (ism, lavozim),
        )
        conn.commit()
        conn.close()
        await message.answer(f"✅ Xodim qo‘shildi: {ism}")

    elif state == "add_student":
        user_state.pop(uid, None)
        if not is_admin(uid):
            await message.answer("Bu amal faqat administrator uchun.")
            return
        parts = [p.strip() for p in raw.split("|", 1)]
        ism = parts[0]
        guruh = parts[1] if len(parts) > 1 else ""
        if not ism:
            await message.answer("O‘quvchi ismi bo‘sh bo‘lmasligi kerak.")
            return
        conn = get_conn()
        conn.execute(
            "INSERT INTO oquvchilar (ism, guruh) VALUES (?, ?)",
            (ism, guruh),
        )
        conn.commit()
        conn.close()
        await message.answer(f"✅ O‘quvchi qo‘shildi: {ism}")

    else:
        await message.answer("Menyudagi tugmalardan birini tanlang.", reply_markup=build_menu(uid))


async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN topilmadi! Railway Variables ga qo'shing.")
    init_db()
    bot = Bot(token=TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
