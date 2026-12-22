import html
import logging
import os
from typing import Any

import asyncpg
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    ApplicationBuilder,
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

# Admin ၏ Telegram Username
ADMIN_USERNAME = "@nkk63954"

OPERATOR_EMOJIS = {
    "MPT": "🟨",
    "ATOM": "🟦",
    "Mytel": "🟧",
}

PACKAGES = {
    "MPT": {
        "13.3GB+1000onnet+100any": "15,000 Ks",
        "22.2GB+3000onnet+200any": "25,000 Ks",
        "26.6GB+4000onnet+300any": "30,000 Ks",
    },
    "ATOM": {
        "24GB+8000min+5000sms": "15,000 Ks",
        "45GB+14000min+8000sms": "25,000 Ks",
        "135GB": "30,000 Ks",
    },
    "Mytel": {
        "1GB": "970 Ks",
        "5GB": "4,700 Ks",
        "10GB": "8,500 Ks",
        "15GB": "13,000 Ks",
        "15GB+8000min+5000sms": "15,000 Ks",
        "40GB+250onnet+25any": "20,000 Ks",
        "40GB+14000min+8000sms": "25,000 Ks",
        "120GB": "30,000 Ks",
    },
}

PAYMENT_INFO = """
💳 <b>ငွေလွှဲရန် အကောင့်များ</b>
• 🔵 KBZPay: <code>09665639294</code> (Naing Khant Kyaw)
• 🟡 WavePay: <code>09665639294</code> (Naing Khant Kyaw)
""".strip()

OPERATOR_LIST = list(PACKAGES.keys())
db_pool: asyncpg.Pool | None = None


def get_pool() -> asyncpg.Pool:
    if db_pool is None:
        raise RuntimeError("Database pool is not initialized")
    return db_pool


async def init_db() -> None:
    global db_pool
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable မထည့်ရသေးပါ။")

    db_pool = await asyncpg.create_pool(database_url, min_size=1, max_size=5)
    async with db_pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id SERIAL PRIMARY KEY,
                customer_id BIGINT NOT NULL,
                customer_label TEXT NOT NULL,
                phone TEXT NOT NULL,
                operator TEXT NOT NULL,
                plan TEXT NOT NULL,
                price TEXT NOT NULL,
                file_id TEXT NOT NULL,
                file_type TEXT NOT NULL DEFAULT 'photo',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        await conn.execute(
            """
            ALTER TABLE orders
                ADD COLUMN IF NOT EXISTS customer_id BIGINT,
                ADD COLUMN IF NOT EXISTS customer_label TEXT,
                ADD COLUMN IF NOT EXISTS phone TEXT,
                ADD COLUMN IF NOT EXISTS operator TEXT,
                ADD COLUMN IF NOT EXISTS plan TEXT,
                ADD COLUMN IF NOT EXISTS price TEXT,
                ADD COLUMN IF NOT EXISTS file_id TEXT,
                ADD COLUMN IF NOT EXISTS file_type TEXT NOT NULL DEFAULT 'photo',
                ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'pending',
                ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            """
        )
    logger.info("PostgreSQL orders table ready.")


async def close_db() -> None:
    global db_pool
    if db_pool is not None:
        await db_pool.close()
        db_pool = None


async def save_order(
    customer_id: int,
    customer_label: str,
    phone: str,
    operator: str,
    plan: str,
    price: str,
    file_id: str,
    file_type: str,
) -> int:
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO orders (
                customer_id, customer_label, phone, operator, plan, price, file_id, file_type, status
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'pending')
            RETURNING id
            """,
            customer_id,
            customer_label,
            phone,
            operator,
            plan,
            price,
            file_id,
            file_type,
        )
        if row is None:
            raise RuntimeError("Failed to insert order into orders table.")
        return int(row["id"])


async def update_order_status(order_id: int, status: str) -> dict[str, Any] | None:
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE orders
            SET status = $1, updated_at = NOW()
            WHERE id = $2
            RETURNING id, customer_id, customer_label, phone, operator, plan, price, status
            """,
            status,
            order_id,
        )
        return dict(row) if row else None


async def get_order(order_id: int) -> dict[str, Any] | None:
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, customer_id, customer_label, phone, operator, plan, price, status
            FROM orders
            WHERE id = $1
            """,
            order_id,
        )
        return dict(row) if row else None


def format_operator(operator: str) -> str:
    emoji = OPERATOR_EMOJIS.get(operator, "")
    return f"{operator}{emoji}"


def format_user(update: Update) -> str:
    user = update.effective_user
    if not user:
        return "Customer"
    if user.username:
        return f"@{user.username} (ID: {user.id})"
    return f"{user.full_name} (ID: {user.id})"


def get_admin_chat_id() -> int | None:
    raw = os.getenv("ADMIN_CHAT_ID", "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        logger.warning("ADMIN_CHAT_ID is not a valid integer: %s", raw)
        return None


def admin_approval_keyboard(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ အတည်ပြုမည်", callback_data=f"admin:approve:{order_id}"
                ),
                InlineKeyboardButton(
                    "❌ ငြင်းပယ်မည်", callback_data=f"admin:reject:{order_id}"
                ),
            ]
        ]
    )


def phone_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ မှန်ပါတယ်", callback_data="phone:confirm"),
                InlineKeyboardButton("✏️ ပြန်ပြင်မယ်", callback_data="phone:edit"),
            ]
        ]
    )


def reorder_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🛒 ထပ်ဝယ်မယ်", callback_data="back:ops")]]
    )


def main_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(format_operator(op), callback_data=f"op:{idx}")
        for idx, op in enumerate(OPERATOR_LIST)
    ]
    return InlineKeyboardMarkup([buttons])


def packages_keyboard(op_idx: int) -> InlineKeyboardMarkup:
    operator = OPERATOR_LIST[op_idx]
    plan_names = list(PACKAGES[operator].keys())
    rows = []

    for plan_idx, plan_name in enumerate(plan_names):
        price = PACKAGES[operator][plan_name]
        rows.append(
            [
                InlineKeyboardButton(
                    f"📦 {plan_name} - {price}",
                    callback_data=f"pkg:{op_idx}:{plan_idx}",
                )
            ]
        )

    rows.append([InlineKeyboardButton("⬅️ Operator ပြန်ရွေးမယ်", callback_data="back:ops")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "👋 မင်္ဂလာပါ! Data package မှာယူဖို့ Operator ကို ရွေးပါ 👇",
            reply_markup=main_menu_keyboard(),
        )


async def packages_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "📶 Data package စာရင်းကြည့်ရန် Operator ရွေးပါ 👇",
            reply_markup=main_menu_keyboard(),
        )


async def update_admin_message(query, text: str) -> None:
    try:
        if query.message and (query.message.photo or query.message.document):
            await query.edit_message_caption(
                caption=text,
                parse_mode="HTML",
            )
        else:
            await query.edit_message_text(
                text=text,
                parse_mode="HTML",
            )
    except BadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    data = query.data
    if data == "back:ops":
        text = "📶 Data package မှာယူဖို့ Operator ကို ရွေးပါ 👇"
        try:
            await query.edit_message_text(text, reply_markup=main_menu_keyboard())
        except BadRequest:
            if query.message:
                await query.message.reply_text(text, reply_markup=main_menu_keyboard())
    elif data.startswith("op:"):
        op_idx = int(data.split(":", 1)[1])
        operator = OPERATOR_LIST[op_idx]
        await query.edit_message_text(
            f"📡 <b>{html.escape(format_operator(operator))}</b> packages များ 👇",
            reply_markup=packages_keyboard(op_idx),
            parse_mode="HTML",
        )
    elif data.startswith("pkg:"):
        _, op_idx_str, plan_idx_str = data.split(":", 2)
        operator = OPERATOR_LIST[int(op_idx_str)]
        plan_names = list(PACKAGES[operator].keys())
        plan_name = plan_names[int(plan_idx_str)]
        price = PACKAGES[operator][plan_name]

        context.user_data["pending_order"] = {
            "operator": operator,
            "plan": plan_name,
            "price": price,
            "phone": None,
            "phone_confirmed": False,
        }
        await query.edit_message_text(
            f"🛍️ <b>ရွေးချယ်ထားသော Package</b>\n"
            f"• 📡 Operator: <b>{html.escape(format_operator(operator))}</b>\n"
            f"• 📦 Plan: <code>{html.escape(plan_name)}</code>\n"
            f"• 💰 ဈေးနှုန်း: <b>{html.escape(price)}</b>\n\n"
            f"📱 ဒေတာထည့်မယ့် ဖုန်းနံပါတ် (ဥပမာ <code>09xxxxxxxxx</code>) ကို ရိုက်ပို့ပေးပါ။",
            parse_mode="HTML",
        )
    elif data == "phone:confirm":
        order = context.user_data.get("pending_order")
        if not order or not order.get("phone"):
            await query.edit_message_text(
                "⚠️ ဖုန်းနံပါတ် မတွေ့ပါ။ /start ကို နှိပ်ပြီး ပြန်စတင်ပါ။"
            )
            return

        order["phone_confirmed"] = True
        who = format_user(update)
        op_label = format_operator(order["operator"])
        await query.edit_message_text(
            f"✅ <b>ဖုန်းနံပါတ် အတည်ပြုပြီးပါပြီ</b>\n"
            f"• 👤 Customer: {html.escape(who)}\n"
            f"• 📱 ဖုန်းနံပါတ်: <code>{html.escape(order['phone'])}</code>\n"
            f"• 📡 Operator: <b>{html.escape(op_label)}</b>\n"
            f"• 📦 Plan: <code>{html.escape(order['plan'])}</code>\n"
            f"• 💰 ဈေးနှုန်း: <b>{html.escape(order['price'])}</b>\n\n"
            f"{PAYMENT_INFO}\n\n"
            f"🧾 ငွေလွှဲပြီးပါက screenshot (photo/document) ပို့ပေးပါ။",
            parse_mode="HTML",
        )
    elif data == "phone:edit":
        order = context.user_data.get("pending_order")
        if not order:
            await query.edit_message_text(
                "⚠️ လက်ရှိ မှာယူနေသော order မရှိပါ။ /start ကို နှိပ်ပါ။"
            )
            return

        order["phone"] = None
        order["phone_confirmed"] = False
        op_label = format_operator(order["operator"])
        await query.edit_message_text(
            f"✏️ ဒေတာထည့်မယ့် ဖုန်းနံပါတ် အသစ်ကို ထပ်ရိုက်ပို့ပေးပါ။\n"
            f"• 📡 Operator: <b>{html.escape(op_label)}</b>\n"
            f"• 📦 Plan: <code>{html.escape(order['plan'])}</code>\n"
            f"• 💰 ဈေးနှုန်း: <b>{html.escape(order['price'])}</b>",
            parse_mode="HTML",
        )
    elif data.startswith("admin:"):
        _, action, raw_order_id = data.split(":", 2)
        order_id = int(raw_order_id)

        existing = await get_order(order_id)
        if not existing:
            await query.answer("Order မတွေ့ပါ။", show_alert=True)
            return

        if existing["status"] != "pending":
            await query.answer(
                f"ဒီ Order #{order_id} က {existing['status']} ဖြစ်ပြီးသားပါ။",
                show_alert=True,
            )
            return

        new_status = "approved" if action == "approve" else "rejected"
        order_info = await update_order_status(order_id, new_status)
        if not order_info:
            await query.answer("Order update မအောင်မြင်ပါ။", show_alert=True)
            return

        admin_handle = ADMIN_USERNAME.strip()
        if admin_handle and not admin_handle.startswith("@"):
            admin_handle = f"@{admin_handle}"

        reply_markup = None
        if action == "approve":
            status_header = f"✅ <b>Order #{order_id} ကို အတည်ပြုပြီးပါပြီ</b>"
            customer_reply = (
                f"🎉✅ <b>သင့် Order #{order_id} ကို အတည်ပြုပြီးပါပြီ</b>\n"
                "📲 မကြာခင် Data ထည့်ပေးပါမည်။"
            )
            reply_markup = reorder_keyboard()
        else:
            status_header = f"❌ <b>Order #{order_id} ကို ငြင်းပယ်လိုက်ပါပြီ</b>"
            customer_reply = (
                f"❌ <b>သင့် Order #{order_id} အား ငြင်းပယ်လိုက်ပါသည်</b>\n"
                f"💬 အဆင်မပြေမှုရှိပါက Admin ထံ တိုက်ရိုက်ဆက်သွယ်ရန်: {html.escape(admin_handle)}"
            )

        op_label = format_operator(order_info.get("operator", "N/A"))
        new_text = (
            f"{status_header}\n"
            f"• 👤 Customer: {html.escape(order_info.get('customer_label', 'Customer'))}\n"
            f"• 📱 ဖုန်းနံပါတ်: <code>{html.escape(order_info.get('phone', 'N/A'))}</code>\n"
            f"• 📡 Operator: <b>{html.escape(op_label)}</b>\n"
            f"• 📦 Plan: <code>{html.escape(order_info.get('plan', 'N/A'))}</code>\n"
            f"• 💰 ဈေးနှုန်း: <b>{html.escape(order_info.get('price', 'N/A'))}</b>"
        )

        try:
            await update_admin_message(query, new_text)
            await context.bot.send_message(
                chat_id=int(order_info["customer_id"]),
                text=customer_reply,
                parse_mode="HTML",
                reply_markup=reply_markup,
            )
        except Exception as exc:
            logger.error("Admin approval action failed: %s", exc)


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    order = context.user_data.get("pending_order")

    if order:
        order["phone"] = text
        order["phone_confirmed"] = False
        op_label = format_operator(order["operator"])

        await update.message.reply_text(
            f"📱 <b>ဒေတာထည့်မယ့် ဖုန်းနံပါတ်ကို ပြန်စစ်ပေးပါ</b> 👇\n"
            f"• 📞 ဖုန်းနံပါတ်: <code>{html.escape(text)}</code>\n"
            f"• 📡 Operator: <b>{html.escape(op_label)}</b>\n"
            f"• 📦 Plan: <code>{html.escape(order['plan'])}</code>\n"
            f"• 💰 ဈေးနှုန်း: <b>{html.escape(order['price'])}</b>",
            reply_markup=phone_confirm_keyboard(),
            parse_mode="HTML",
        )
    else:
        await update.message.reply_text(
            "🛒 Package မှာယူဖို့ /packages သို့မဟုတ် /start ကို နှိပ်ပါ။"
        )


async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    admin_id = get_admin_chat_id()
    if not admin_id:
        await update.message.reply_text(
            "🧾 Screenshot လက်ခံရရှိပါပြီ။ (Admin chat ID မထည့်ရသေးပါ။)"
        )
        return

    order = context.user_data.get("pending_order")
    who = format_user(update)
    customer_id = update.effective_user.id

    if not order or not order.get("phone"):
        await update.message.reply_text(
            "⚠️ ကျေးဇူးပြု၍ ဖုန်းနံပါတ်အရင် ရိုက်ပို့ပေးပြီးမှ screenshot ပို့ပေးပါ။"
        )
        return

    if not order.get("phone_confirmed"):
        await update.message.reply_text(
            f"⚠️ ဖုန်းနံပါတ် <code>{html.escape(order['phone'])}</code> မှန်မမှန် အောက်ပါခလုတ်ဖြင့် အရင်အတည်ပြုပေးပါ။",
            reply_markup=phone_confirm_keyboard(),
            parse_mode="HTML",
        )
        return

    if update.message.photo:
        file_id = update.message.photo[-1].file_id
        file_type = "photo"
    elif update.message.document:
        file_id = update.message.document.file_id
        file_type = "document"
    else:
        await update.message.reply_text(
            "⚠️ ပုံကို ဖတ်မရပါ။ ပုံမှန် Photo အဖြစ် ထပ်ပို့ကြည့်ပါ။"
        )
        return

    order_id = await save_order(
        customer_id=customer_id,
        customer_label=who,
        phone=order["phone"],
        operator=order["operator"],
        plan=order["plan"],
        price=order["price"],
        file_id=file_id,
        file_type=file_type,
    )

    op_label = format_operator(order["operator"])
    caption = (
        f"🆕🧾 <b>Order #{order_id} &amp; ငွေလွှဲ Screenshot အသစ်</b>\n"
        f"• 👤 Customer: {html.escape(who)}\n"
        f"• 📱 ဖုန်းနံပါတ်: <code>{html.escape(order['phone'])}</code>\n"
        f"• 📡 Operator: <b>{html.escape(op_label)}</b>\n"
        f"• 📦 Plan: <code>{html.escape(order['plan'])}</code>\n"
        f"• 💰 ဈေးနှုန်း: <b>{html.escape(order['price'])}</b>"
    )

    try:
        if file_type == "photo":
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=file_id,
                caption=caption,
                parse_mode="HTML",
                reply_markup=admin_approval_keyboard(order_id),
            )
        else:
            await context.bot.send_document(
                chat_id=admin_id,
                document=file_id,
                caption=caption,
                parse_mode="HTML",
                reply_markup=admin_approval_keyboard(order_id),
            )

        context.user_data.pop("pending_order", None)
        await update.message.reply_text(
            f"✅⏳ Order #{order_id} နှင့် ငွေလွှဲ screenshot ကို Admin ဆီ ပို့ပြီးပါပြီ။ Admin အတည်ပြုပေးသည်အထိ ခေတ္တစောင့်ပေးပါ။"
        )
    except Exception as exc:
        await update_order_status(order_id, "failed")
        logger.error("Failed to send order #%s with slip: %s", order_id, exc)
        await update.message.reply_text(
            f"⚠️ Admin ဆီ ပို့မရပါ: <code>{html.escape(str(exc))}</code>",
            parse_mode="HTML",
        )


async def post_init(application: Application) -> None:
    await init_db()


async def post_shutdown(application: Application) -> None:
    await close_db()


def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN environment variable မထည့်ရသေးပါ။")

    app = (
        ApplicationBuilder()
        .token(token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("packages", packages_command))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    logger.info("Bot polling started...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)
if __name__ == "__main__":
    main()
