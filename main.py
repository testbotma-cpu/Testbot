"""
Professional Telegram Test Bot

Features:
- Safe JSON load/save with backups
- Admin list support
- CSV validation report
- Question shuffling per session
- Daily limit (20 questions)
- Logging
- Simple statistics enhancements

Note: keep your TOKEN and admin IDs secret.
"""

import os
import json
import csv
import random
import asyncio
import logging
from shutil import copyfile
from datetime import datetime
from pathlib import Path

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ---------- CONFIG ----------
TOKEN = "8261515196:AAG27QuFZb7ZZ7Apcw8djihYmaTY60qVwOQ"
ADMINS = [8147432628]  # add other admin IDs here
USERS_FILE = Path("users.json")
QUESTIONS_FILE = Path("questions.json")
BACKUP_DIR = Path("backup")
DAILY_LIMIT = 20

# ---------- Logging ----------
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ---------- Keyboards ----------
main_keyboard = ReplyKeyboardMarkup(
    [["🚀 Testni boshlash"], ["📊 Natijalar"], ["🆘 Yordam"]], resize_keyboard=True
)

admin_keyboard = ReplyKeyboardMarkup(
    [
        ["📄 CSV yuklash", "📚 Savollar ro‘yxati"],
        ["🗑️ Savolni o‘chirish", "📊 Statistikani ko‘rish"],
        ["✏️ Savol qo‘shish"],
        ["⬅️ Asosiy menyu"],
    ],
    resize_keyboard=True,
)

# ---------- Utilities ----------


def safe_load_json(path: Path, default):
    try:
        if not path.exists():
            return default
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"Failed to load {path}: {e}")
        # attempt to backup corrupt file
        try:
            BACKUP_DIR.mkdir(exist_ok=True)
            bak_path = BACKUP_DIR / f"{path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"
            copyfile(str(path), str(bak_path))
            logger.info(f"Backed up corrupt file to {bak_path}")
        except Exception as be:
            logger.warning(f"Backup failed: {be}")
        return default


def safe_save_json(path: Path, data):
    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Failed to save {path}: {e}")
        # attempt to write to backup
        try:
            BACKUP_DIR.mkdir(exist_ok=True)
            bak = BACKUP_DIR / f"{path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with bak.open("w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved backup to {bak}")
        except Exception as be:
            logger.critical(f"Failed to save backup for {path}: {be}")


def backup_files():
    try:
        BACKUP_DIR.mkdir(exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        if USERS_FILE.exists():
            copyfile(str(USERS_FILE), str(BACKUP_DIR / f"users_{ts}.json"))
        if QUESTIONS_FILE.exists():
            copyfile(str(QUESTIONS_FILE), str(BACKUP_DIR / f"questions_{ts}.json"))
        logger.info("Backup completed")
    except Exception as e:
        logger.warning(f"Backup failed: {e}")


def get_today():
    return datetime.now().strftime("%Y-%m-%d")


# ---------- Load / Save wrappers ----------


def load_users():
    return safe_load_json(USERS_FILE, {})


def save_users(u):
    safe_save_json(USERS_FILE, u)


def load_questions():
    return safe_load_json(QUESTIONS_FILE, [])


def save_questions(q):
    safe_save_json(QUESTIONS_FILE, q)


# ensure files exist on first run
if not USERS_FILE.exists():
    safe_save_json(USERS_FILE, {})
if not QUESTIONS_FILE.exists():
    safe_save_json(QUESTIONS_FILE, [])


# ---------- Core features ----------


async def send_question(update: Update, context: ContextTypes.DEFAULT_TYPE, users):
    uid = str(update.effective_user.id)
    user = users.get(uid, {})
    idx = user.get("session_index", 0)
    session = user.get("session", [])
    if not session:
        await update.message.reply_text("❗ Sessiya topilmadi.", reply_markup=main_keyboard)
        return
    if idx < 0 or idx >= len(session):
        await update.message.reply_text("❗ Sessiya tugagan yoki xatolik bor.", reply_markup=main_keyboard)
        return
    qid = session[idx]
    questions = load_questions()
    question = next((q for q in questions if q.get("id") == qid), None)
    if not question:
        await update.message.reply_text("❗ Savol topilmadi.", reply_markup=main_keyboard)
        return
    opts = ReplyKeyboardMarkup([[a] for a in question.get("answers", [])], resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(f"🧠 {idx+1}/{len(session)} — ❓ {question.get('question')}", reply_markup=opts)


# ---------- Handlers ----------


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = load_users()
    uid = str(update.effective_user.id)
    if uid not in users or not users[uid].get("name"):
        await update.message.reply_text("Assalomu alaykum! Ismingizni kiriting:")
        context.user_data["awaiting_name"] = True
        # ensure user record exists
        users.setdefault(uid, {"name": None, "score": 0, "answered": [], "daily_count": 0, "last_day": "", "session": [], "session_index": 0})
        save_users(users)
        return
    name = users[uid].get("name", "Foydalanuvchi")
    kb = admin_keyboard if int(uid) in ADMINS else main_keyboard
    await update.message.reply_text(f"Salom, {name}! 👋", reply_markup=kb)


async def message_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    uid = str(update.effective_user.id)
    users = load_users()
    questions = load_questions()

    # ensure user record exists
    if uid not in users:
        users[uid] = {"name": None, "score": 0, "answered": [], "daily_count": 0, "last_day": "", "session": [], "session_index": 0}

    user = users[uid]

    # name flow
    if context.user_data.get("awaiting_name"):
        users[uid]["name"] = text or "Anonim"
        users[uid]["last_day"] = ""
        save_users(users)
        context.user_data["awaiting_name"] = False
        kb = admin_keyboard if int(uid) in ADMINS else main_keyboard
        await update.message.reply_text("✅ Ro‘yxatdan o‘tdingiz!", reply_markup=kb)
        return

    # ADMIN flows
    if int(uid) in ADMINS:
        if text == "📄 CSV yuklash":
            await update.message.reply_text("📎 .csv faylni yuboring.")
            return
        elif text == "📚 Savollar ro‘yxati":
            await list_questions(update)
            return
        elif text == "🗑️ Savolni o‘chirish":
            await update.message.reply_text("🆔 Savol ID sini kiriting:")
            context.user_data["awaiting_delete_id"] = True
            return
        elif context.user_data.get("awaiting_delete_id"):
            if text.isdigit():
                await delete_question(update, int(text))
            else:
                await update.message.reply_text("❗ Raqamli ID kiriting.")
            context.user_data["awaiting_delete_id"] = False
            return
        elif text == "📊 Statistikani ko‘rish":
            await show_stats(update)
            await show_ranking(update, users)
            return
        elif text == "✏️ Savol qo‘shish":
            await update.message.reply_text("✍️ Savol matnini kiriting:")
            context.user_data["adding_question"] = {"step": "question"}
            return
        elif "adding_question" in context.user_data:
            data = context.user_data["adding_question"]
            step = data["step"]
            data[step] = text
            next_step = {"question": "answer1", "answer1": "answer2", "answer2": "answer3", "answer3": "answer4", "answer4": "correct"}
            if step != "correct":
                data["step"] = next_step[step]
                await update.message.reply_text("✅ Javob saqlandi. Keyingi javobni kiriting:")
            else:
                answers = [data.get("answer1", ""), data.get("answer2", ""), data.get("answer3", ""), data.get("answer4", "")]
                correct = data.get("correct", text)
                if correct not in answers:
                    await update.message.reply_text("❌ To‘g‘ri javob variantlar ichida bo‘lishi kerak.")
                    context.user_data.pop("adding_question", None)
                    return
                new_id = max((q.get("id", 0) for q in questions), default=0) + 1
                questions.append({"id": new_id, "question": data["question"], "answers": answers, "correct": correct})
                save_questions(questions)
                await update.message.reply_text(f"✅ Savol qo‘shildi! ID: {new_id}", reply_markup=admin_keyboard)
                context.user_data.pop("adding_question", None)
            return
        elif text == "⬅️ Asosiy menyu":
            await update.message.reply_text("🔙 Asosiy menyuga qaytdingiz.", reply_markup=admin_keyboard)
            return

    # USER flows
    # Start test
    if text == "🚀 Testni boshlash":
        today = get_today()
        if user.get("last_day") != today:
            user["daily_count"] = 0
            user["last_day"] = today
        if user.get("daily_count", 0) >= DAILY_LIMIT:
            await update.message.reply_text("📅 Bugun 20 ta savolga javob berdingiz. Ertaga davom eting!", reply_markup=main_keyboard)
            save_users(users)
            return

        unanswered = [q for q in questions if q.get("id") not in user.get("answered", [])]
        if not unanswered:
            await update.message.reply_text("🎉 Barcha savollarga javob berdingiz!", reply_markup=main_keyboard)
            return
        random.shuffle(unanswered)
        user["session"] = [q.get("id") for q in unanswered]
        user["session_index"] = 0
        user["session_date"] = today
        save_users(users)
        await send_question(update, context, users)
        return

    # Results
    if text == "📊 Natijalar":
        ranking = sorted(users.items(), key=lambda x: x[1].get("score", 0), reverse=True)
        result = "🏆 *Top 10 Reyting:*\n\n"
        for i, (uid2, data) in enumerate(ranking[:10], start=1):
            medal = ["🥇", "🥈", "🥉"][i - 1] if i <= 3 else ""
            correct_count = len(data.get("answered", []))
            max_possible = correct_count * 5 if correct_count else 0
            ratio = f"({round((data.get('score',0)/max_possible)*100,1)}%)" if max_possible else "(0%)"
            result += f"{i}. {data.get('name','User')} — {data.get('score',0)} ball {medal} {ratio}\n"
        await update.message.reply_text(result, parse_mode="Markdown")
        return

    if text == "🆘 Yordam" or text == "ℹ️ Yordam":
        await update.message.reply_text(
            "🧠 Har kuni 20 ta savol. To‘g‘ri javob +5 ball. Admin bilan bog‘lanish uchun /start buyrug‘ini yuboring.",
            reply_markup=main_keyboard,
        )
        return

    # answering a question within session
    if user.get("session") and user.get("session_index", 0) < len(user.get("session", [])):
        qid = user["session"][user["session_index"]]
        q = next((q for q in questions if q.get("id") == qid), None)
        if not q:
            await update.message.reply_text("❗ Savol topilmadi.", reply_markup=main_keyboard)
            return
        if text == q.get("correct"):
            user["score"] = user.get("score", 0) + 5
            reply = "✅ To‘g‘ri! +5 ball"
        else:
            reply = f"❌ Noto‘g‘ri. To‘g‘ri javob: {q.get('correct')}"
        user.setdefault("answered", []).append(qid)
        user["session_index"] = user.get("session_index", 0) + 1
        user["daily_count"] = user.get("daily_count", 0) + 1

        if user["session_index"] >= len(user["session"]):
            user["session"] = []
            user["session_index"] = 0
            user["session_date"] = ""
            save_users(users)
            await update.message.reply_text(reply + f"\n\n🎉 Sessiya tugadi. Umumiy ball: {user.get('score',0)}", reply_markup=main_keyboard)
        else:
            save_users(users)
            await update.message.reply_text(reply)
            await asyncio.sleep(1.2)
            await send_question(update, context, users)
        return

    # default fallback
    await update.message.reply_text("🤖 Buyruq yoki menyudan tanlang.", reply_markup=main_keyboard)


# ---------- Extra admin utilities ----------


async def list_questions(update: Update):
    questions = load_questions()
    if not questions:
        await update.message.reply_text("❌ Savollar topilmadi.")
        return
    chunk = []
    for i, q in enumerate(questions, start=1):
        chunk.append(f"{i}. ID: {q.get('id')} — {q.get('question')[:80]}")
        if i % 40 == 0 or i == len(questions):
            await update.message.reply_text("📚 *Savollar:*\n\n" + "\n".join(chunk), parse_mode="Markdown")
            chunk = []


async def show_ranking(update: Update, users):
    ranking = sorted(users.items(), key=lambda x: x[1].get("score", 0), reverse=True)
    result = "🏆 *Reyting:*\n\n"
    for i, (uid2, data) in enumerate(ranking[:10], start=1):
        medal = ["🥇", "🥈", "🥉"][i - 1] if i <= 3 else ""
        result += f"{i}. {data.get('name','User')} — {data.get('score',0)} ball {medal}\n"
    await update.message.reply_text(result, parse_mode="Markdown")


async def delete_question(update: Update, qid: int):
    questions = load_questions()
    new_q = [q for q in questions if q.get("id") != qid]
    if len(new_q) == len(questions):
        await update.message.reply_text(f"❌ ID {qid} topilmadi.")
    else:
        save_questions(new_q)
        await update.message.reply_text(f"🗑️ Savol ID {qid} o‘chirildi.")


async def show_stats(update: Update):
    users = load_users()
    total_users = len(users)
    total_answers = sum(len(u.get("answered", [])) for u in users.values())
    top_score = max((u.get("score", 0) for u in users.values()), default=0)
    await update.message.reply_text(
        f"📊 *Statistika:*\n\n"
        f"👥 Foydalanuvchilar: {total_users}\n"
        f"✅ Umumiy javoblar: {total_answers}\n"
        f"🏆 Eng yuqori ball: {top_score}",
        parse_mode="Markdown",
    )


# ---------- CSV upload handler ----------


async def handle_csv_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in ADMINS:
        await update.message.reply_text("⛔ Sizda ruxsat yo‘q.")
        return

    document = update.message.document
    if not document:
        await update.message.reply_text("📄 Fayl yuboring.")
        return
    if not document.file_name.endswith(".csv"):
        await update.message.reply_text("📄 Faqat .csv faylni yuboring.")
        return

    file = await document.get_file()
    file_path = Path("uploaded.csv")
    await file.download_to_drive(str(file_path))

    try:
        existing_questions = load_questions()
        existing_ids = {q.get("id") for q in existing_questions}
        new_questions = []
        invalid_rows = 0

        with file_path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    qid = int(row.get("id") or 0)
                    if qid in existing_ids or qid == 0:
                        invalid_rows += 1
                        continue
                    question_text = (row.get("question") or "").strip()
                    answers = [(row.get(k) or "").strip() for k in ("answer1", "answer2", "answer3", "answer4")]
                    correct = (row.get("correct") or "").strip()
                    if not question_text or any(not a for a in answers) or correct not in answers:
                        invalid_rows += 1
                        continue
                    new_questions.append({"id": qid, "question": question_text, "answers": answers, "correct": correct})
                except Exception:
                    invalid_rows += 1
                    continue

        all_questions = existing_questions + new_questions
        save_questions(all_questions)
        await update.message.reply_text(f"✅ {len(new_questions)} ta yangi savol qo‘shildi. ❌ {invalid_rows} ta noto‘g‘ri qator o'tkazib yuborildi.")
    except Exception as e:
        logger.exception("CSV processing failed")
        await update.message.reply_text(f"⚠️ Xatolik: {e}")
    finally:
        try:
            file_path.unlink()
        except Exception:
            pass


# ---------- Main ----------


async def main():
    backup_files()
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_router))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_csv_upload))

    logger.info("✅ Bot ishga tushdi...")
    await app.run_polling()


if __name__ == "__main__":
    try:
        import nest_asyncio

        nest_asyncio.apply()
    except Exception:
        pass
    asyncio.run(main())
