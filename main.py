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

        context.user_data["selected_pkg"] = (operator, plan_name, price)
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

    phone = update.message.text.strip()
    selected = context.user_data.get("selected_pkg")

    if selected:
        operator, plan_name, price = selected
        user = update.effective_user
        username = (
            f"@{user.username}"
            if user and user.username
            else (user.full_name if user else "Customer")
        )
        context.user_data.pop("selected_pkg", None)

        await update.message.reply_text(
            f"✅ Order လက်ခံရရှိပါပြီ\n"
            f"• Customer: {html.escape(username)}\n"
            f"• ဖုန်းနံပါတ်: <code>{html.escape(phone)}</code>\n"
            f"• Operator: <b>{html.escape(operator)}</b>\n"
            f"• Plan: <code>{html.escape(plan_name)}</code>\n"
            f"• ဈေးနှုန်း: <b>{html.escape(price)}</b>\n\n"
            f"{PAYMENT_INFO}\n\n"
            f"ငွေလွှဲပြီးပါက screenshot ပို့ပေးပါ။",
            parse_mode="HTML",
        )
    else:
        await update.message.reply_text(
            "Package မှာယူဖို့ /packages သို့မဟုတ် /start ကို နှိပ်ပါ။"
        )


def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN environment variable မထည့်ရသေးပါ။")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("packages", packages_command))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    logger.info("Bot polling started...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
