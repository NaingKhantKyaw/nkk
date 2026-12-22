import logging
import os
from typing import Any

import asyncpg
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_CHAT_ID = int(os.environ["ADMIN_CHAT_ID"])
DATABASE_URL = os.environ["DATABASE_URL"]

db_pool: asyncpg.Pool | None = None


def get_pool() -> asyncpg.Pool:
    if db_pool is None:
        raise RuntimeError("Database pool is not initialized")
    return db_pool


async def init_db() -> None:
    global db_pool
    db_pool = await asyncpg.create_pool(
        DATABASE_URL,
        min_size=1,
        max_size=5,
    )
    async with db_pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                username TEXT,
                item TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
    logger.info("PostgreSQL orders table ready.")


async def close_db() -> None:
    global db_pool
    if db_pool is not None:
        await db_pool.close()
        db_pool = None


async def create_order(user_id: int, username: str | None, item: str) -> int:
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO orders (user_id, username, item, status)
            VALUES ($1, $2, $3, 'pending')
            RETURNING id
            """,
            user_id,
            username,
            item,
        )
        return int(row["id"])


async def update_order_status(order_id: int, status: str) -> dict[str, Any] | None:
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE orders
            SET status = $1
            WHERE id = $2
            RETURNING id, user_id, username, item, status
            """,
            status,
            order_id,
        )
        return dict(row) if row else None


async def get_pending_orders(limit: int = 20) -> list[dict[str, Any]]:
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, user_id, username, item, status, created_at
            FROM orders
            WHERE status = 'pending'
            ORDER BY id DESC
            LIMIT $1
            """,
            limit,
        )
        return [dict(r) for r in rows]


async def get_user_orders(user_id: int, limit: int = 10) -> list[dict[str, Any]]:
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, item, status, created_at
            FROM orders
            WHERE user_id = $1
            ORDER BY id DESC
            LIMIT $2
            """,
            user_id,
            limit,
        )
        return [dict(r) for r in rows]


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "မင်္ဂလာပါ။ Order တင်ချင်ရင် အောက်ကပုံစံအတိုင်း ပို့ပါ:\n"
        "/order <ပစ္စည်းအမည်/အသေးစိတ်>\n"
        "ဥပမာ: /order Coffee 2 cups\n\n"
        "ကိုယ့် order တွေကြည့်ဖို့: /myorders"
    )


async def order_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    item = " ".join(context.args).strip() if context.args else ""
    if not item:
        await update.message.reply_text("အသုံးပြုပုံ: /order <ပစ္စည်းအမည်>")
        return

    user = update.effective_user
    order_id = await create_order(user.id, user.username, item)

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Approve", callback_data=f"approve:{order_id}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"reject:{order_id}"),
            ]
        ]
    )

    user_label = f"@{user.username}" if user.username else str(user.id)
    await context.bot.send_message(
        chat_id=ADMIN_CHAT_ID,
        text=(
            f"🆕 Order #{order_id}\n"
            f"User: {user_label} ({user.id})\n"
            f"Item: {item}\n"
            f"Status: pending"
        ),
        reply_markup=keyboard,
    )

    await update.message.reply_text(
        f"✅ Order #{order_id} ကို သိမ်းပြီးပါပြီ (Status: pending)။"
    )


async def my_orders_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    rows = await get_user_orders(update.effective_user.id)
    if not rows:
        await update.message.reply_text("Order မှတ်တမ်း မရှိသေးပါ။")
        return

    lines = [f"#{r['id']} | {r['item']} | {r['status']}" for r in rows]
    await update.message.reply_text("📋 သင့် Order များ:\n" + "\n".join(lines))


async def pending_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_chat:
        return
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return

    rows = await get_pending_orders()
    if not rows:
        await update.message.reply_text("Pending order မရှိပါ။")
        return

    lines = [
        f"#{r['id']} | {r['username'] or r['user_id']} | {r['item']}"
        for r in rows
    ]
    await update.message.reply_text("⏳ Pending Orders:\n" + "\n".join(lines))


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return

    if query.message and query.message.chat_id != ADMIN_CHAT_ID:
        await query.answer("Admin သာ လုပ်ဆောင်နိုင်ပါသည်။", show_alert=True)
        return

    action, raw_id = query.data.split(":", 1)
    order_id = int(raw_id)
    new_status = "approved" if action == "approve" else "rejected"

    order = await update_order_status(order_id, new_status)
    if not order:
        await query.answer("Order မတွေ့ပါ။", show_alert=True)
        return

    await query.answer(f"Order #{order_id} -> {new_status}")

    old_text = query.message.text if query.message else f"Order #{order_id}"
    updated_text = old_text.replace("Status: pending", f"Status: {new_status}")
    if query.message:
        await query.edit_message_text(text=updated_text)

    try:
        await context.bot.send_message(
            chat_id=order["user_id"],
            text=f"📢 သင့် Order #{order_id} ({order['item']}) ကို {new_status} လုပ်လိုက်ပါပြီ။",
        )
    except Exception as exc:
        logger.warning("Failed to notify user %s: %s", order["user_id"], exc)


async def fallback_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text("Order တင်ရန် `/order <item>` ကို သုံးပါ။")


async def post_init(application: Application) -> None:
    await init_db()


async def post_shutdown(application: Application) -> None:
    await close_db()


def main() -> None:
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("order", order_cmd))
    app.add_handler(CommandHandler("myorders", my_orders_cmd))
    app.add_handler(CommandHandler("pending", pending_cmd))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, fallback_text))

    logger.info("Bot polling started...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
