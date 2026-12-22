import html
import logging
import os
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import (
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
ACTIVE_ORDERS: dict[int, dict] = {}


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


def admin_approval_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ အတည်ပြုမည်", callback_data=f"admin:approve:{user_id}"
                ),
                InlineKeyboardButton(
                    "❌ ငြင်းပယ်မည်", callback_data=f"admin:reject:{user_id}"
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
        parts = data.split(":")
        action = parts[1]
        customer_id = int(parts[2])
        order_info = ACTIVE_ORDERS.pop(customer_id, None)

        admin_handle = ADMIN_USERNAME.strip()
        if admin_handle and not admin_handle.startswith("@"):
            admin_handle = f"@{admin_handle}"

        reply_markup = None
        if action == "approve":
            status_header = "✅ <b>ဤအော်ဒါကို အတည်ပြုပြီးပါပြီ</b>"
            customer_reply = (
                "🎉✅ <b>သင့်အော်ဒါကို အတည်ပြုပြီးပါပြီ</b>\n"
                "📲 မကြာခင် Data ထည့်ပေးပါမည်။"
            )
            reply_markup = reorder_keyboard()
        else:
            status_header = "❌ <b>ဤအော်ဒါကို ငြင်းပယ်လိုက်ပါပြီ</b>"
            customer_reply = (
                "❌ <b>သင့်အော်ဒါအား ငြင်းပယ်လိုက်ပါသည်</b>\n"
                f"💬 အဆင်မပြေမှုရှိပါက Admin ထံ တိုက်ရိုက်ဆက်သွယ်ရန်: {html.escape(admin_handle)}"
            )

        if order_info:
            op_label = format_operator(order_info.get("operator", "N/A"))
            new_text = (
                f"{status_header}\n"
                f"• 👤 Customer: {html.escape(order_info.get('user', 'Customer'))}\n"
                f"• 📱 ဖုန်းနံပါတ်: <code>{html.escape(order_info.get('phone', 'N/A'))}</code>\n"
                f"• 📡 Operator: <b>{html.escape(op_label)}</b>\n"
                f"• 📦 Plan: <code>{html.escape(order_info.get('plan', 'N/A'))}</code>\n"
                f"• 💰 ဈေးနှုန်း: <b>{html.escape(order_info.get('price', 'N/A'))}</b>"
            )
        else:
            new_text = status_header

        try:
            await update_admin_message(query, new_text)
            await context.bot.send_message(
                chat_id=customer_id,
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

    op_label = format_operator(order["operator"])
    caption = (
        f"🆕🧾 <b>Order & ငွေလွှဲ Screenshot အသစ်</b>\n"
        f"• 👤 Customer: {html.escape(who)}\n"
        f"• 📱 ဖုန်းနံပါတ်: <code>{html.escape(order['phone'])}</code>\n"
        f"• 📡 Operator: <b>{html.escape(op_label)}</b>\n"
        f"• 📦 Plan: <code>{html.escape(order['plan'])}</code>\n"
        f"• 💰 ဈေးနှုန်း: <b>{html.escape(order['price'])}</b>"
    )

    ACTIVE_ORDERS[customer_id] = {
        "user": who,
        "phone": order["phone"],
        "operator": order["operator"],
        "plan": order["plan"],
        "price": order["price"],
    }

    try:
        if update.message.photo:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=update.message.photo[-1].file_id,
                caption=caption,
                parse_mode="HTML",
                reply_markup=admin_approval_keyboard(customer_id),
            )
        elif update.message.document:
            await context.bot.send_document(
                chat_id=admin_id,
                document=update.message.document.file_id,
                caption=caption,
                parse_mode="HTML",
                reply_markup=admin_approval_keyboard(customer_id),
            )
        else:
            ACTIVE_ORDERS.pop(customer_id, None)
            await update.message.reply_text(
                "⚠️ ပုံကို ဖတ်မရပါ။ ပုံမှန် Photo အဖြစ် ထပ်ပို့ကြည့်ပါ။"
            )
            return

        context.user_data.pop("pending_order", None)
        await update.message.reply_text(
            "✅⏳ Order နှင့် ငွေလွှဲ screenshot ကို Admin ဆီ ပို့ပြီးပါပြီ။ Admin အတည်ပြုပေးသည်အထိ ခေတ္တစောင့်ပေးပါ။"
        )
    except Exception as exc:
        ACTIVE_ORDERS.pop(customer_id, None)
        logger.error("Failed to send order with slip: %s", exc)
        await update.message.reply_text(
            f"⚠️ Admin ဆီ ပို့မရပါ: <code>{html.escape(str(exc))}</code>",
            parse_mode="HTML",
        )


def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN environment variable မထည့်ရသေးပါ။")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("packages", packages_command))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    logger.info("Bot polling started...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
