import os  #доступ к переменным окружения
import logging
import asyncio
from datetime import datetime, timedelta
from dotenv import load_dotenv
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    filters, ConversationHandler, ContextTypes
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger
from database import Database

# Загрузка переменных окружения
load_dotenv()

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Токен бота из переменных окружения
BOT_TOKEN = os.getenv('BOT_TOKEN')

# Проверка токена
if not BOT_TOKEN:
    print("❌ ОШИБКА: Токен бота не найден!")
    print("✅ Убедитесь, что файл .env существует и содержит BOT_TOKEN=ваш_токен")
    exit(1)

# Инициализация базы данных
db = Database()

# Состояния для ConversationHandler
SET_REMINDER_TEXT, SET_REMINDER_TIME = range(2)


class ReminderBot:
    def __init__(self):
        self.application = Application.builder().token(BOT_TOKEN).build()
        self.scheduler = AsyncIOScheduler()
        self.setup_handlers()

    def setup_handlers(self):
        """Настройка обработчиков команд"""
        # Обработчики команд
        self.application.add_handler(CommandHandler("start", self.start))
        self.application.add_handler(CommandHandler("help", self.help_command))
        self.application.add_handler(CommandHandler("my_reminders", self.show_reminders))

        # Conversation Handler для создания напоминаний
        conv_handler = ConversationHandler(
            entry_points=[CommandHandler('set_reminder', self.set_reminder)],
            states={
                SET_REMINDER_TEXT: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.set_reminder_text)
                ],
                SET_REMINDER_TIME: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.set_reminder_time)
                ],
            },
            fallbacks=[CommandHandler('cancel', self.cancel)],
        )

        self.application.add_handler(conv_handler)

        # Обработчик для удаления напоминаний
        self.application.add_handler(
            MessageHandler(filters.Regex(r'^Удалить \d+$'), self.delete_reminder)
        )

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /start"""
        user = update.effective_user
        await update.message.reply_text(
            f'Привет, {user.first_name}! 👋\n\n'
            'Я бот-напоминалка. Вот что я умею:\n\n'
            '/set_reminder - установить напоминание\n'
            '/my_reminders - посмотреть мои напоминания\n'
            '/help - помощь\n\n'
            'Просто нажми на команду чтобы начать!'
        )

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /help"""
        help_text = """
📋 **Доступные команды:**

/set_reminder - установить новое напоминание
/my_reminders - посмотреть ваши напоминания
/help - показать эту справку

**Как установить напоминание:**
1. Нажмите /set_reminder
2. Введите текст напоминания
3. Введите время в формате:
   - ЧЧ:ММ (на сегодня)
   - ДД.ММ.ГГГГ ЧЧ:ММ
   - через 5 минут/часов/дней

**Примеры:**
- 14:30
- 25.12.2024 10:00
- через 2 часа
- через 30 минут
        """
        await update.message.reply_text(help_text)

    async def set_reminder(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Начало установки напоминания"""
        await update.message.reply_text(
            '📝 Введите текст напоминания:'
        )
        return SET_REMINDER_TEXT

    async def set_reminder_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Получение текста напоминания"""
        context.user_data['reminder_text'] = update.message.text
        await update.message.reply_text(
            '⏰ Теперь введите время напоминания:\n\n'
            'Примеры:\n'
            '- 14:30 (сегодня)\n'
            '- 25.12.2024 10:00\n'
            '- через 2 часа\n'
            '- через 30 минут'
        )
        return SET_REMINDER_TIME

    async def set_reminder_time(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка времени напоминания"""
        try:
            time_text = update.message.text
            reminder_time = self.parse_time(time_text)

            if reminder_time <= datetime.now():
                await update.message.reply_text(
                    '❌ Время напоминания должно быть в будущем! Попробуйте снова:'
                )
                return SET_REMINDER_TIME

            # Сохраняем напоминание в базу данных
            reminder_id = db.add_reminder(
                user_id=update.effective_user.id,
                chat_id=update.effective_chat.id,
                reminder_text=context.user_data['reminder_text'],
                reminder_time=reminder_time
            )

            # Планируем отправку
            self.schedule_reminder(reminder_id, context.user_data['reminder_text'],
                                 update.effective_chat.id, reminder_time)

            await update.message.reply_text(
                f'✅ Напоминание установлено на {reminder_time.strftime("%d.%m.%Y %H:%M")}'
            )

        except ValueError as e:
            await update.message.reply_text(
                f'❌ Неверный формат времени! Попробуйте снова:\n\n'
                'Примеры:\n- 14:30\n- 25.12.2024 10:00\n- через 2 часа'
            )
            return SET_REMINDER_TIME

        return ConversationHandler.END

    def parse_time(self, time_text):
        """Парсинг времени из текста"""
        time_text = time_text.lower().strip()
        now = datetime.now()

        # Формат "через X минут/часов/дней"
        if time_text.startswith('через'):
            parts = time_text.split()
            if len(parts) >= 3:
                try:
                    amount = int(parts[1])
                    unit = parts[2]

                    if 'мин' in unit:
                        return now + timedelta(minutes=amount)
                    elif 'час' in unit:
                        return now + timedelta(hours=amount)
                    elif 'день' in unit or 'дн' in unit:
                        return now + timedelta(days=amount)
                except ValueError:
                    pass

        # Формат "ЧЧ:ММ" (сегодня)
        if ':' in time_text and len(time_text.split()) == 1:
            try:
                hours, minutes = map(int, time_text.split(':'))
                result = now.replace(hour=hours, minute=minutes, second=0, microsecond=0)
                if result <= now:
                    result += timedelta(days=1)
                return result
            except ValueError:
                pass

        # Формат "ДД.ММ.ГГГГ ЧЧ:ММ"
        try:
            return datetime.strptime(time_text, '%d.%m.%Y %H:%M')
        except ValueError:
            pass

        # Формат "ДД.ММ.ГГГГ"
        try:
            date_only = datetime.strptime(time_text, '%d.%m.%Y')
            return date_only.replace(hour=9, minute=0, second=0, microsecond=0)
        except ValueError:
            pass

        raise ValueError("Неизвестный формат времени")

    def schedule_reminder(self, reminder_id, text, chat_id, reminder_time):
        """Планирование отправки напоминания"""
        self.scheduler.add_job(
            self.send_reminder,
            trigger=DateTrigger(reminder_time),
            args=[reminder_id, text, chat_id],
            id=str(reminder_id)
        )

    async def send_reminder(self, reminder_id, text, chat_id):
        """Отправка напоминания"""
        try:
            await self.application.bot.send_message(
                chat_id=chat_id,
                text=f'🔔 Напоминание: {text}'
            )
            db.mark_as_sent(reminder_id)
            logger.info(f"Напоминание {reminder_id} отправлено")
        except Exception as e:
            logger.error(f"Ошибка отправки напоминания {reminder_id}: {e}")

    async def show_reminders(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать напоминания пользователя"""
        user_id = update.effective_user.id
        reminders = db.get_user_reminders(user_id)

        if not reminders:
            await update.message.reply_text('У вас нет активных напоминаний.')
            return

        text = "📋 Ваши напоминания:\n\n"
        keyboard = []

        for reminder in reminders:
            rem_id, rem_text, rem_time = reminder[0], reminder[3], reminder[4]
            time_str = datetime.strptime(rem_time, '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y %H:%M')
            status = "✅ Отправлено" if reminder[6] else "⏳ Ожидает"
            text += f"• {rem_text} - {time_str} ({status})\n"
            if not reminder[6]:  # Только для неотправленных напоминаний
                keyboard.append([f"Удалить {rem_id}"])

        if keyboard:
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            await update.message.reply_text(
                text + "\nНажмите кнопку чтобы удалить напоминание:",
                reply_markup=reply_markup
            )
        else:
            await update.message.reply_text(text)

    async def delete_reminder(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Удаление напоминания"""
        try:
            reminder_id = int(update.message.text.replace('Удалить ', ''))
            user_id = update.effective_user.id

            if db.delete_reminder(reminder_id, user_id):
                # Отменяем задание в планировщике
                try:
                    self.scheduler.remove_job(str(reminder_id))
                except Exception as e:
                    logger.warning(f"Не удалось удалить задание {reminder_id}: {e}")

                await update.message.reply_text(
                    '✅ Напоминание удалено!',
                    reply_markup=ReplyKeyboardRemove()
                )
            else:
                await update.message.reply_text(
                    '❌ Напоминание не найдено!',
                    reply_markup=ReplyKeyboardRemove()
                )

        except ValueError:
            await update.message.reply_text(
                '❌ Ошибка удаления напоминания',
                reply_markup=ReplyKeyboardRemove()
            )

    async def cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Отмена операции"""
        await update.message.reply_text(
            'Операция отменена.',
            reply_markup=ReplyKeyboardRemove()
        )
        return ConversationHandler.END

    def load_pending_reminders(self):
        """Загрузка неотправленных напоминаний при запуске"""
        reminders = db.get_pending_reminders()
        for reminder in reminders:
            rem_id, user_id, chat_id, rem_text, rem_time, created_at, is_sent = reminder
            reminder_time = datetime.strptime(rem_time, '%Y-%m-%d %H:%M:%S')

            if reminder_time > datetime.now():
                self.schedule_reminder(rem_id, rem_text, chat_id, reminder_time)
                logger.info(f"Загружено напоминание {rem_id} на {reminder_time}")
            else:
                # Если время уже прошло, помечаем как отправленное
                db.mark_as_sent(rem_id)

    def run(self):
        """Запуск бота"""
        # Загружаем неотправленные напоминания
        self.load_pending_reminders()

        # Запускаем планировщик
        self.scheduler.start()

        # Запускаем бота
        logger.info("Бот запущен...")
        self.application.run_polling()


if __name__ == '__main__':
    bot = ReminderBot()
    bot.run()