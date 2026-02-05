import logging
import os
import json
from datetime import datetime
from typing import Dict, List, Optional
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    filters
)

# Загрузка переменных окружения
load_dotenv()

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Константы
DEVELOPER_ID = int(os.getenv("DEVELOPER_ID", "7774251280"))  # Добавлено значение по умолчанию
ORDERS_FILE = "orders.json"
USERS_FILE = "users.json"

# Состояния
SELECTING_ACTION, TYPING_ORDER, TYPING_PRICE, CONFIRM_ORDER = range(4)

class OrderBot:
    def __init__(self):
        self.orders = self.load_data(ORDERS_FILE)
        self.users = self.load_data(USERS_FILE)
        
    def load_data(self, filename: str) -> Dict:
        """Загружает данные из JSON файла"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
    
    def save_data(self, data: Dict, filename: str):
        """Сохраняет данные в JSON файл"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def create_order(self, user, order_text: str, price: str = "Не указан") -> str:
        """Создает новый заказ"""
        order_id = str(datetime.now().timestamp()).replace('.', '')[-10:]
        
        self.orders[order_id] = {
            'user_id': user.id,
            'user_name': user.first_name,
            'user_username': user.username if user.username else "без_username",
            'order_text': order_text,
            'price': price,
            'status': 'new',
            'created_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'updated_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        self.save_data(self.orders, ORDERS_FILE)
        return order_id

# Инициализация бота
bot = OrderBot()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start"""
    user = update.effective_user
    
    keyboard = [
        [KeyboardButton("📝 Создать заказ")],
        [KeyboardButton("📋 Мои заказы")],
        [KeyboardButton("👨‍💻 Связь")],
    ]
    
    if user.id == DEVELOPER_ID:
        keyboard.append([KeyboardButton("⚙️ Панель разработчика")])
    
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    await update.message.reply_text(
        f"👋 Привет, {user.first_name}!\n"
        "Я бот для приема заказов на разработку.",
        reply_markup=reply_markup
    )

async def new_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало создания заказа"""
    await update.message.reply_text(
        "📝 Опишите ваш заказ:\n\n"
        "• Что нужно сделать?\n"
        "• Технологии/языки\n"
        "• Сроки\n"
        "• Особые требования\n\n"
        "Отправьте одним сообщением:"
    )
    return TYPING_ORDER

async def receive_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение описания заказа"""
    context.user_data['order_text'] = update.message.text
    
    keyboard = [
        [InlineKeyboardButton("💰 Указать бюджет", callback_data="add_price")],
        [InlineKeyboardButton("🚀 Без бюджета", callback_data="no_price")]
    ]
    
    await update.message.reply_text(
        "💵 Хотите указать бюджет?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return SELECTING_ACTION

async def process_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка бюджета"""
    query = update.callback_query
    await query.answer()
    
    if query.data == "add_price":
        await query.edit_message_text("💰 Введите бюджет (например: 2000 сом):")
        return TYPING_PRICE
    else:
        context.user_data['price'] = "Не указан"
        return await confirm_order(update, context)

async def receive_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение бюджета"""
    context.user_data['price'] = update.message.text
    return await confirm_order(update, context)

async def confirm_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение заказа"""
    order_text = context.user_data['order_text']
    price = context.user_data.get('price', 'Не указан')
    user = update.effective_user
    
    # Сохраняем для подтверждения
    context.user_data['pending_order'] = {
        'text': order_text,
        'price': price,
        'user': user
    }
    
    keyboard = [
        [
            InlineKeyboardButton("✅ Отправить", callback_data="send_order"),
            InlineKeyboardButton("✏️ Изменить", callback_data="edit_order")
        ]
    ]
    
    text = f"""
📋 **Заказ готов к отправке:**

{order_text}

💰 **Бюджет:** {price}

👤 **От:** {user.first_name}
"""
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, parse_mode='Markdown', 
                                                    reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.message.reply_text(text, parse_mode='Markdown', 
                                      reply_markup=InlineKeyboardMarkup(keyboard))
    
    return CONFIRM_ORDER

async def send_order_final(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправка заказа"""
    query = update.callback_query
    await query.answer()
    
    if query.data == "send_order":
        pending = context.user_data.get('pending_order')
        if pending:
            order_id = bot.create_order(
                pending['user'],
                pending['text'],
                pending['price']
            )
            
            # Уведомление разработчику
            dev_message = f"""
🚨 **НОВЫЙ ЗАКАЗ #{order_id}**

{pending['text']}

💰 **Бюджет:** {pending['price']}
👤 **Клиент:** {pending['user'].first_name} (@{pending['user'].username or 'без_username'})
🆔 **ID клиента:** {pending['user'].id}
📅 **Время:** {datetime.now().strftime("%H:%M %d.%m.%Y")}

---
📞 **Связь со мной:**
Ник: emirbroboy
Номер: +996222408310
"""
            
            keyboard = [
                [InlineKeyboardButton("📞 Написать клиенту", 
                  url=f"tg://user?id={pending['user'].id}")],
                [InlineKeyboardButton("⚙️ Открыть панель", callback_data="refresh")]
            ]
            
            try:
                await context.bot.send_message(
                    chat_id=DEVELOPER_ID,
                    text=dev_message,
                    parse_mode='Markdown',
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
            except Exception as e:
                logger.error(f"Ошибка отправки разработчику: {e}")
            
            await query.edit_message_text(
                f"✅ **Заказ #{order_id} отправлен!**\n\n"
                "Разработчик свяжется с вами в ближайшее время.",
                parse_mode='Markdown'
            )
    
    context.user_data.clear()
    return ConversationHandler.END

async def developer_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Панель разработчика"""
    if update.effective_user.id != DEVELOPER_ID:
        if update.message:
            await update.message.reply_text("⛔ Доступ запрещен.")
        elif update.callback_query:
            await update.callback_query.answer("⛔ Доступ запрещен.", show_alert=True)
        return
    
    orders = bot.orders
    new_orders = sum(1 for o in orders.values() if o['status'] == 'new')
    in_progress_orders = sum(1 for o in orders.values() if o['status'] == 'in_progress')
    status_map = {'new': '🆕', 'in_progress': '⏳', 'done': '✅'}

    text = f"""
⚙️ **Панель разработчика** (Обновлено: {datetime.now().strftime('%H:%M:%S')})

📊 **Статистика:**
• Всего заказов: {len(orders)}
• Новых: {new_orders}
• В работе: {in_progress_orders}

📋 **Последние 5 заказов:**
"""
    
    sorted_orders = sorted(orders.items(), key=lambda item: item[1]['created_at'], reverse=True)
    
    for order_id, order in sorted_orders[:5]:
        status = status_map.get(order['status'], '📝')
        text += f"\n{status} #{order_id[-6:]} - {order['created_at'][:10]}"
    
    keyboard = [
        [InlineKeyboardButton("📋 Все заказы", callback_data="all_orders")],
        [InlineKeyboardButton("🔄 Обновить", callback_data="refresh")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, parse_mode='Markdown', reply_markup=reply_markup)
            await update.callback_query.answer("✅ Обновлено")
        except Exception:
            await update.callback_query.answer("✅ Обновлено")
    else:
        await update.message.reply_text(text, parse_mode='Markdown', reply_markup=reply_markup)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик кнопок"""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    status_map = {'new': '🆕', 'in_progress': '⏳', 'done': '✅'}

    if data == "all_orders":
        orders = bot.orders
        if not orders:
            await query.edit_message_text("📭 Нет заказов.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="back_to_panel")]]))
            return
        
        keyboard = []
        text = "📋 **Все заказы:**"
        sorted_orders = sorted(orders.items(), key=lambda item: item[1]['created_at'], reverse=True)

        for order_id, order in sorted_orders:
            status = status_map.get(order['status'], '📝')
            client_name = order.get('user_name', f"ID: {order['user_id']}")
            keyboard.append([
                InlineKeyboardButton(
                    f"{status} #{order_id[-6:]} от {client_name}", 
                    callback_data=f"view_order_{order_id}"
                )
            ])
        
        keyboard.append([InlineKeyboardButton("⬅️ Назад", callback_data="back_to_panel")])
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')

    elif data.startswith("view_order_"):
        order_id = data.split("_")[2]
        order = bot.orders.get(order_id)
        if not order:
            await query.edit_message_text("❌ Заказ не найден.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ К списку", callback_data="all_orders")]]))
            return

        user_info = f"{order.get('user_name', 'N/A')} (@{order.get('user_username', 'N/A')}, ID: {order['user_id']})"
        status_icon = status_map.get(order['status'], '📝')
        
        text = f"""
📦 **Заказ #{order_id[-6:]}**

**Статус:** {status_icon} {order['status']}
**Клиент:** {user_info}
**Создан:** {order['created_at']}
**Бюджет:** {order['price']}

**Текст заказа:**
{order['order_text']}
"""
        keyboard = []
        
        if order['status'] == 'new':
            keyboard.append([
                InlineKeyboardButton("⏳ В работу", callback_data=f"accept_order_{order_id}"),
                InlineKeyboardButton("✅ Завершить", callback_data=f"complete_order_{order_id}"),
            ])
        elif order['status'] == 'in_progress':
            keyboard.append([
                InlineKeyboardButton("✅ Завершить", callback_data=f"complete_order_{order_id}"),
                InlineKeyboardButton("🔄 В ожидание", callback_data=f"back_to_new_{order_id}"),
            ])
        elif order['status'] == 'done':
            keyboard.append([
                InlineKeyboardButton("🔄 В работу", callback_data=f"accept_order_{order_id}"),
            ])
        
        keyboard.append([InlineKeyboardButton("📞 Написать клиенту", url=f"tg://user?id={order['user_id']}")])
        keyboard.append([InlineKeyboardButton("⬅️ К списку заказов", callback_data="all_orders")])
        
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')

    elif data.startswith("accept_order_"):
        order_id = data.split("_")[2]
        bot.orders[order_id]['status'] = 'in_progress'
        bot.orders[order_id]['updated_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        bot.save_data(bot.orders, ORDERS_FILE)
        await query.answer("✅ Статус изменен на 'в работе'")
        query.data = f"view_order_{order_id}"
        await button_handler(update, context)

    elif data.startswith("complete_order_"):
        order_id = data.split("_")[2]
        bot.orders[order_id]['status'] = 'done'
        bot.orders[order_id]['updated_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        bot.save_data(bot.orders, ORDERS_FILE)
        await query.answer("🏁 Заказ завершен!")
        query.data = f"view_order_{order_id}"
        await button_handler(update, context)

    elif data.startswith("back_to_new_"):
        order_id = data.split("_")[3]
        bot.orders[order_id]['status'] = 'new'
        bot.orders[order_id]['updated_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        bot.save_data(bot.orders, ORDERS_FILE)
        await query.answer("🔄 Статус изменен на 'новый'")
        query.data = f"view_order_{order_id}"
        await button_handler(update, context)

    elif data == "back_to_panel":
        await developer_panel(update, context)

    elif data == "refresh":
        await developer_panel(update, context)

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка текстовых сообщений"""
    text = update.message.text
    
    if text == "📝 Создать заказ":
        return await new_order(update, context)
    
    elif text == "📋 Мои заказы":
        user_orders = []
        for oid, order in bot.orders.items():
            if order['user_id'] == update.effective_user.id:
                status_map = {'new': '🆕', 'in_progress': '⏳', 'done': '✅'}
                status = status_map.get(order['status'], '📝')
                user_orders.append(f"{status} #{oid[-6:]} - {order['created_at'][:10]}")
        
        if user_orders:
            await update.message.reply_text("📋 **Ваши заказы:**\n\n" + "\n".join(user_orders), parse_mode='Markdown')
        else:
            await update.message.reply_text("📭 У вас пока нет заказов.")
    
    elif text == "👨‍💻 Связь":
        await update.message.reply_text(
            "📞 **Связь с разработчиком:**\n\n"
            "1. Создайте заказ через бота\n"
            "2. Разработчик получит уведомление\n"
            "3. Он свяжется с вами для обсуждения деталей\n\n"
            "Или напишите напрямую в Telegram.\n\n"
            "Ник: emirbroboy\n"
            "Номер: +996222408310"
        )
    
    elif text == "⚙️ Панель разработчика":
        await developer_panel(update, context)
    
    else:
        await update.message.reply_text("Используйте кнопки меню для навигации.")

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена"""
    await update.message.reply_text("❌ Отменено.")
    context.user_data.clear()
    return ConversationHandler.END

def main():
    """Основная функция"""
    TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
    if not TOKEN:
        logger.error("Токен не найден! Проверьте .env файл или переменные окружения.")
        return
    
    app = Application.builder().token(TOKEN).build()
    
    # Conversation Handler
    conv_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.TEXT & filters.Regex("^📝 Создать заказ$"), new_order)
        ],
        states={
            TYPING_ORDER: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_order)
            ],
            SELECTING_ACTION: [
                CallbackQueryHandler(process_price)
            ],
            TYPING_PRICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_price)
            ],
            CONFIRM_ORDER: [
                CallbackQueryHandler(send_order_final)
            ]
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        allow_reentry=True
    )
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("panel", developer_panel))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    
    # Обработчик ошибок
    app.add_error_handler(error_handler)
    
    # Запуск бота
    logger.info("Бот запущен...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ошибок"""
    logger.error(f"Exception while handling an update: {context.error}")
    
    # Можно отправить сообщение разработчику об ошибке
    try:
        await context.bot.send_message(
            chat_id=DEVELOPER_ID,
            text=f"❌ Ошибка в боте:\n{context.error}"
        )
    except Exception as e:
        logger.error(f"Не удалось отправить уведомление об ошибке: {e}")

if __name__ == '__main__':
    main()