import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler, \
    PreCheckoutQueryHandler
from telegram.request import HTTPXRequest
import sqlite3
from datetime import datetime
import os

# ========== НАСТРОЙКИ ==========
TOKEN = '7832820834:AAHtyQTymOGsZRBlUnvpQaJku4Qx0xKfjm8'
ADMIN_ID = 5911024601  # Твой ID (узнай у @userinfobot)
# ================================

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)


# ========== БАЗА ДАННЫХ ==========
def init_db():
    conn = sqlite3.connect('vpn_shop.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS keys
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  code TEXT UNIQUE,
                  key_text TEXT,
                  price INTEGER,
                  status TEXT,
                  created_at TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS purchases
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  username TEXT,
                  key_code TEXT,
                  key_text TEXT,
                  price INTEGER,
                  purchased_at TEXT)''')

    # Добавляем тестовые ключи если база пуста
    c.execute("SELECT COUNT(*) FROM keys")
    if c.fetchone()[0] == 0:
        test_keys = [
            # 1 месяц (50⭐)
            ('VPN001',
             'vless://05519058-d2ac-4f28-9e4a-2b2a1386749e@15.188.253.9:22224?type=ws&security=tls&path=/telegram-channel-vlessconfig&sni=trojan.burgerip.co.uk',
             50),
            ('VPN002', 'vless://example2@server.com:443?security=tls#VPN 1 месяц', 50),

            # 3 месяца (120⭐)
            ('VPN003', 'vless://example3@server.com:443?security=tls#VPN 3 месяца', 120),
            ('VPN004', 'vless://example4@server.com:443?security=tls#VPN 3 месяца', 120),

            # 6 месяцев (200⭐)
            ('VPN005', 'vless://example5@server.com:443?security=tls#VPN 6 месяцев', 200),
            ('VPN006', 'vless://example6@server.com:443?security=tls#VPN 6 месяцев', 200),

            # 12 месяцев (350⭐)
            ('VPN007', 'vless://example7@server.com:443?security=tls#VPN 12 месяцев', 350),
            ('VPN008', 'vless://example8@server.com:443?security=tls#VPN 12 месяцев', 350),
        ]
        for code, key, price in test_keys:
            c.execute("INSERT INTO keys (code, key_text, price, status, created_at) VALUES (?, ?, ?, ?, ?)",
                      (code, key, price, 'available', datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()


init_db()


# ========== ФУНКЦИИ БАЗЫ ==========
def get_available_keys():
    conn = sqlite3.connect('vpn_shop.db')
    c = conn.cursor()
    c.execute("SELECT code, price FROM keys WHERE status = 'available' ORDER BY price")
    keys = c.fetchall()
    conn.close()
    return keys


def get_key_by_code(code):
    conn = sqlite3.connect('vpn_shop.db')
    c = conn.cursor()
    c.execute("SELECT key_text, price FROM keys WHERE code = ? AND status = 'available'", (code,))
    key = c.fetchone()
    conn.close()
    return key


def mark_key_as_sold(code, user_id, username):
    conn = sqlite3.connect('vpn_shop.db')
    c = conn.cursor()
    c.execute("SELECT key_text, price FROM keys WHERE code = ?", (code,))
    key_data = c.fetchone()
    if key_data:
        c.execute("UPDATE keys SET status = 'sold' WHERE code = ?", (code,))
        c.execute(
            "INSERT INTO purchases (user_id, username, key_code, key_text, price, purchased_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, username, code, key_data[0], key_data[1], datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()
        return key_data[0]
    conn.close()
    return None


def get_user_purchases(user_id):
    conn = sqlite3.connect('vpn_shop.db')
    c = conn.cursor()
    c.execute("SELECT key_code, price, purchased_at FROM purchases WHERE user_id = ? ORDER BY purchased_at DESC",
              (user_id,))
    purchases = c.fetchall()
    conn.close()
    return purchases


# ========== ПОДДЕРЖКА ==========
async def message_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ Напиши вопрос после команды.\nПример: /message У меня не работает ключ")
        return

    question = ' '.join(context.args)
    user = update.effective_user

    await context.bot.send_message(
        ADMIN_ID,
        f"📨 **Вопрос от пользователя**\n\nID: {user.id}\nUsername: @{user.username or 'нет'}\nВопрос: {question}"
    )
    await update.message.reply_text("✅ Вопрос отправлен. Ответ придет сюда!")


async def reply_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if len(context.args) < 2:
        await update.message.reply_text("❌ Формат: /reply ID ТЕКСТ")
        return

    user_id = int(context.args[0])
    answer = ' '.join(context.args[1:])

    try:
        await context.bot.send_message(user_id, f"📨 **Ответ от поддержки**\n\n{answer}")
        await update.message.reply_text(f"✅ Ответ отправлен")
    except:
        await update.message.reply_text("❌ Ошибка")


# ========== РАССЫЛКА ==========
async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Рассылка сообщения всем пользователям (только для админа)"""
    if update.effective_user.id != ADMIN_ID:
        return

    if not context.args:
        await update.message.reply_text(
            "❌ Напиши текст рассылки.\nПример: /broadcast Всем привет! Новые ключи в наличии!")
        return

    text = ' '.join(context.args)

    # Получаем всех пользователей из базы
    conn = sqlite3.connect('vpn_shop.db')
    c = conn.cursor()
    c.execute("SELECT DISTINCT user_id FROM purchases")
    users = c.fetchall()
    conn.close()

    if not users:
        await update.message.reply_text("📭 Нет пользователей для рассылки")
        return

    sent = 0
    failed = 0

    for user in users:
        try:
            await context.bot.send_message(
                user[0],
                f"📢 **Рассылка**\n\n{text}",
                parse_mode='Markdown'
            )
            sent += 1
        except:
            failed += 1

    await update.message.reply_text(
        f"✅ Рассылка завершена!\n"
        f"📨 Отправлено: {sent}\n"
        f"❌ Не доставлено: {failed}"
    )


# ========== КОМАНДЫ ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍 Каталог", callback_data='catalog'),
         InlineKeyboardButton("👤 Мои ключи", callback_data='mykeys')],
        [InlineKeyboardButton("❓ Поддержка", callback_data='support'),
         InlineKeyboardButton("📖 Помощь", callback_data='help')]
    ]
    await update.message.reply_text(
        f"🔐 **VPN Store**\n\nПривет, {update.effective_user.first_name}!",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard))


async def catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keys = get_available_keys()
    if not keys:
        await update.message.reply_text("😔 Ключи закончились")
        return

    # Группируем по цене
    prices = {}
    for code, price in keys:
        if price not in prices:
            prices[price] = []
        prices[price].append(code)

    text = "🛍 **Доступные ключи:**\n"
    keyboard = []

    for price in sorted(prices.keys()):
        if price <= 50:
            name = "🔑 1 месяц"
        elif price <= 120:
            name = "🔐 3 месяца"
        elif price <= 200:
            name = "💎 6 месяцев"
        else:
            name = "👑 12 месяцев"

        count = len(prices[price])
        text += f"\n{name} — {price} ⭐️ (осталось: {count})"
        keyboard.append([InlineKeyboardButton(f"{name} — {price} ⭐️", callback_data=f'buy_{price}')])

    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=InlineKeyboardMarkup(keyboard))


async def mykeys(update: Update, context: ContextTypes.DEFAULT_TYPE):
    purchases = get_user_purchases(update.effective_user.id)
    if not purchases:
        await update.message.reply_text("📭 У тебя нет ключей")
        return

    text = "🔑 **Твои ключи:**\n"
    for code, price, date in purchases:
        if price <= 50:
            name = "1 месяц"
        elif price <= 120:
            name = "3 месяца"
        elif price <= 200:
            name = "6 месяцев"
        else:
            name = "12 месяцев"
        text += f"\n• {name} — код `{code}` от {date[:10]}"
    text += "\n\n/getkey КОД - получить ключ"
    await update.message.reply_text(text, parse_mode='Markdown')


async def getkey(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ Пример: /getkey VPN001")
        return

    code = context.args[0].upper()
    conn = sqlite3.connect('vpn_shop.db')
    c = conn.cursor()
    c.execute("SELECT key_text FROM purchases WHERE user_id = ? AND key_code = ?", (update.effective_user.id, code))
    key = c.fetchone()
    conn.close()

    if key:
        await update.message.reply_text(f"🔑 **Твой ключ:**\n`{key[0]}`", parse_mode='Markdown')
    else:
        await update.message.reply_text("❌ Ключ не найден")


# ========== ОПЛАТА ==========
async def buy_handler(update: Update, context: ContextTypes.DEFAULT_TYPE, price):
    # Ищем доступный ключ с такой ценой
    keys = get_available_keys()
    available_keys = [code for code, p in keys if p == price]

    if not available_keys:
        await update.callback_query.message.reply_text("❌ Ключей с такой ценой нет в наличии")
        return

    context.user_data['pending_price'] = price
    await update.callback_query.message.reply_invoice(
        title="🔐 VPN ключ",
        description=f"Тариф: {price} ⭐️",
        payload=f"pay_{price}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice("Ключ", price)],
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💳 Оплатить", pay=True)]]))


async def pre_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.pre_checkout_query.answer(ok=True)


async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price = int(update.message.successful_payment.invoice_payload.replace('pay_', ''))

    if context.user_data.get('pending_price') == price:
        # Ищем свободный ключ с такой ценой
        keys = get_available_keys()
        available_keys = [code for code, p in keys if p == price]

        if available_keys:
            code = available_keys[0]  # Берём первый доступный
            key = mark_key_as_sold(code, update.effective_user.id, update.effective_user.username)

            if key:
                await update.message.reply_text(
                    f"✅ **Оплачено!**\n\n🔑 `{key}`\n\n📌 Код товара: `{code}`",
                    parse_mode='Markdown'
                )
                await context.bot.send_message(
                    ADMIN_ID,
                    f"🛒 Продажа: {code} за {price} ⭐️\nПокупатель: @{update.effective_user.username}"
                )
            else:
                await update.message.reply_text("❌ Ошибка при выдаче ключа")
        else:
            await update.message.reply_text("❌ Ключи закончились во время оплаты")

    context.user_data.clear()


# ========== КНОПКИ ==========
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == 'catalog':
        keys = get_available_keys()
        if not keys:
            await query.message.edit_text("😔 Ключи закончились")
            return

        # Группируем по цене
        prices = {}
        for code, price in keys:
            if price not in prices:
                prices[price] = []
            prices[price].append(code)

        text = "🛍 **Доступные ключи:**\n"
        keyboard = []

        for price in sorted(prices.keys()):
            if price <= 50:
                name = "🔑 1 месяц"
            elif price <= 120:
                name = "🔐 3 месяца"
            elif price <= 200:
                name = "💎 6 месяцев"
            else:
                name = "👑 12 месяцев"

            count = len(prices[price])
            text += f"\n{name} — {price} ⭐️ (осталось: {count})"
            keyboard.append([InlineKeyboardButton(f"{name} — {price} ⭐️", callback_data=f'buy_{price}')])

        await query.message.edit_text(text, parse_mode='Markdown', reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data == 'mykeys':
        purchases = get_user_purchases(update.effective_user.id)
        if not purchases:
            await query.message.edit_text("📭 У тебя нет ключей")
            return
        text = "🔑 **Твои ключи:**\n"
        for code, price, date in purchases:
            if price <= 50:
                name = "1 месяц"
            elif price <= 120:
                name = "3 месяца"
            elif price <= 200:
                name = "6 месяцев"
            else:
                name = "12 месяцев"
            text += f"\n• {name} — код `{code}` от {date[:10]}"
        await query.message.edit_text(text, parse_mode='Markdown')

    elif query.data == 'support':
        await query.message.edit_text(
            "📨 **Поддержка**\n\n/message ТЕКСТ - написать нам",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data='back')]])
        )

    elif query.data == 'help':
        await query.message.edit_text(
            "📚 **Помощь**\n\n/catalog - каталог\n/mykeys - мои ключи\n/getkey КОД - получить ключ\n/message ТЕКСТ - поддержка",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data='back')]])
        )

    elif query.data == 'back':
        keyboard = [
            [InlineKeyboardButton("🛍 Каталог", callback_data='catalog'),
             InlineKeyboardButton("👤 Мои ключи", callback_data='mykeys')],
            [InlineKeyboardButton("❓ Поддержка", callback_data='support'),
             InlineKeyboardButton("📖 Помощь", callback_data='help')]
        ]
        await query.message.edit_text("🔐 **VPN Store**", parse_mode='Markdown',
                                      reply_markup=InlineKeyboardMarkup(keyboard))

    elif query.data.startswith('buy_'):
        price = int(query.data.replace('buy_', ''))
        await buy_handler(update, context, price)


# ========== АДМИНКА ==========
async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        "👑 **Админ-панель**\n\n"
        "/addkey КОД ЦЕНА КЛЮЧ - добавить ключ\n"
        "/stats - статистика\n"
        "/broadcast ТЕКСТ - рассылка всем пользователям\n"
        "/reply ID ТЕКСТ - ответ пользователю\n"
        "/export - бэкап базы данных",
        parse_mode='Markdown')


async def addkey(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        code = context.args[0].upper()
        price = int(context.args[1])
        key = ' '.join(context.args[2:])

        conn = sqlite3.connect('vpn_shop.db')
        c = conn.cursor()
        c.execute("INSERT INTO keys (code, key_text, price, status, created_at) VALUES (?, ?, ?, ?, ?)",
                  (code, key, price, 'available', datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ Ключ {code} добавлен")
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    conn = sqlite3.connect('vpn_shop.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*), SUM(price) FROM purchases")
    total, stars = c.fetchone()
    c.execute("SELECT COUNT(*) FROM keys WHERE status='available'")
    avail = c.fetchone()[0]
    conn.close()
    await update.message.reply_text(
        f"📊 **Статистика**\n\nПродаж: {total or 0}\nЗвезд: {stars or 0}\nДоступно: {avail}",
        parse_mode='Markdown')


async def export_db(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await context.bot.send_document(
        chat_id=update.effective_user.id,
        document=open('vpn_shop.db', 'rb'),
        filename='vpn_shop_backup.db'
    )


# ========== ЗАПУСК ==========
def main():
    print("=" * 50)
    print("🛍 ЗАПУСК VPN МАГАЗИНА")
    print("=" * 50)

    request = HTTPXRequest(connect_timeout=30.0, read_timeout=30.0)
    app = Application.builder().token(TOKEN).request(request).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("catalog", catalog))
    app.add_handler(CommandHandler("mykeys", mykeys))
    app.add_handler(CommandHandler("getkey", getkey))
    app.add_handler(CommandHandler("message", message_command))
    app.add_handler(CommandHandler("reply", reply_command))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CommandHandler("addkey", addkey))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("export", export_db))

    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(PreCheckoutQueryHandler(pre_checkout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))

    print("✅ БОТ ЗАПУЩЕН!")
    app.run_polling()


if __name__ == '__main__':
    main()
