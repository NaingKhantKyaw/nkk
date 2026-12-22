import html
import logging
import os
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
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
ငွေလွှဲရန် အကောင့်များ-
• KBZPay: <code>09665639294</code> (Naing Khant Kyaw)
• WavePay: <code>09665639294</code> (Naing Khant Kyaw)
""".strip()

OPERATOR_LIST = list(PACKAGES.keys())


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


def main_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(op, callback_data=f"op:{idx}")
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
                    f"{plan_name} - {price}",
                    callback_data=f"pkg:{op_idx}:{plan_idx}",
                )
            ]
        )

    rows.append([InlineKeyboardButton("⬅️ Operator ပြန်ရွေးမယ်", callback_data="back:ops")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "မင်္ဂလာပါ! Data package မှာယူဖို့ Operator ကို ရွေးပါ—",
            reply_markup=main_menu_keyboard(),
        )


async def packages_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "Data package စာရင်းကြည့်ရန် Operator ရွေးပါ—",
            reply_markup=main_menu_keyboard(),
        )


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    data = query.data
    if data == "back:ops":
        await query.edit_message_text(
            "Data package မှာယူဖို့ Operator ကို ရွေးပါ—",
            reply_markup=main_menu_keyboard(),
        )
    elif data.startswith("op:"):
        op_idx = int(data.split(":", 1)[1])
        operator = OPERATOR_LIST[op_idx]
        await query.edit_message_text(
            f"<b>{html.escape(operator)}</b> packages များ—",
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
        }
        await query.edit_message_text(
            f"ရွေးချယ်ထားသော Package:\n"
            f"• Operator: <b>{html.escape(operator)}</b>\n"
            f"• Plan: <code>{html.escape(plan_name)}</code>\n"
            f"• ဈေးနှုန်း: <b>{html.escape(price)}</b>\n\n"
            f"ဖုန်းနံပါတ် (ဥပမာ <code>09xxxxxxxxx</code>) ကို ရိုက်ပို့ပေးပါ။",
            parse_mode="HTML",
        )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    order = context.user_data.get("pending_order")

    if order and not order.get("phone"):
        order["phone"] = text
        who = format_user(update)

        admin_id = get_admin_chat_id()
        if admin_id:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"🆕 <b>Order အသစ်ဝင်လာသည် (Slip စောင့်ဆဲ)</b>\n"
                        f"• Customer: {html.escape(who)}\n"
                        f"• ဖုန်းနံပါတ်: <code>{html.escape(text)}</code>\n"
                        f"• Operator: <b>{html.escape(order['operator'])}</b>\n"
                        f"• Plan: <code>{html.escape(order['plan'])}</code>\n"
                        f"• ဈေးနှုန်း: <b>{html.escape(order['price'])}</b>"
                    ),
                    parse_mode="HTML",
                )
            except Exception as exc:
                logger.error("Failed to send admin order alert: %s", exc)

        await update.message.reply_text(
            f"✅ Order လက်ခံရရှိပါပြီ\n"
            f"• Customer: {html.escape(who)}\n"
            f"• ဖုန်းနံပါတ်: <code>{html.escape(text)}</code>\n"
            f"• Operator: <b>{html.escape(order['operator'])}</b>\n"
            f"• Plan: <code>{html.escape(order['plan'])}</code>\n"
            f"• ဈေးနှုန်း: <b>{html.escape(order['price'])}</b>\n\n"
            f"{PAYMENT_INFO}\n\n"
            f"ငွေလွှဲပြီးပါက screenshot (photo) ပို့ပေးပါ။",
            parse_mode="HTML",
        )
    else:
        await update.message.reply_text(
            "Package မှာယူဖို့ /packages သို့မဟုတ် /start ကို နှိပ်ပါ။"
        )


async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return

    admin_id = get_admin_chat_id()
    if not admin_id:
        await update.message.reply_text(
            "Screenshot လက်ခံရရှိပါပြီ။ (Admin chat ID မထည့်ရသေး၍ auto-forward မလုပ်နိုင်သေးပါ။)"
        )
        return

    order = context.user_data.get("pending_order")
    who = format_user(update)

    if order and order.get("phone"):
        caption = (
            f"💸 <b>ငွေလွှဲ Screenshot ရောက်ရှိ</b>\n"
            f"• Customer: {html.escape(who)}\n"
            f"• ဖုန်းနံပါတ်: <code>{html.escape(order['phone'])}</code>\n"
            f"• Operator: <b>{html.escape(order['operator'])}</b>\n"
            f"• Plan: <code>{html.escape(order['plan'])}</code>\n"
            f"• ဈေးနှုန်း: <b>{html.escape(order['price'])}</b>"
        )
        context.user_data.pop("pending_order", None)
    else:
        caption = f"💸 <b>ငွေလွှဲ Screenshot ရောက်ရှိ</b>\n• Customer: {html.escape(who)}"

    try:
        if update.message.photo:
            photo_id = update.message.photo[-1].file_id
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=photo_id,
                caption=caption,
                parse_mode="HTML",
            )
        elif update.message.document:
            await context.bot.send_document(
                chat_id=admin_id,
                document=update.message.document.file_id,
                caption=caption,
                parse_mode="HTML",
            )
        else:
            await update.message.reply_text("⚠️ ပုံဖိုင်ကို ဖတ်မရပါ။ Photo အဖြစ် ထပ်ပို့ကြည့်ပါ။")
            return

        await update.message.reply_text(
            "✅ ငွေလွှဲ screenshot ကို Admin ဆီ ပို့ပြီးပါပြီ။ အတည်ပြုပြီးတာနဲ့ Data ထည့်ပေးပါမယ်။"
        )
    except Exception as exc:
        logger.error("Failed to send slip to admin: %s", exc)
        await update.message.reply_text(
            f"⚠️ Admin ဆီ ပုံပို့မရပါ: <code>{html.escape(str(exc))}</code>",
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
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    logger.info("Bot polling started...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
