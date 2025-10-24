import sqlite3
from datetime import datetime

class Database:
    def __init__(self, db_name='reminders.db'):
        self.db_name = db_name
        self.init_db()

    def init_db(self):
        """Инициализация базы данных"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                reminder_text TEXT NOT NULL,
                reminder_time DATETIME NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                is_sent BOOLEAN DEFAULT FALSE
            )
        ''')

        conn.commit()
        conn.close()

    def add_reminder(self, user_id, chat_id, reminder_text, reminder_time):
        """Добавление напоминания"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        # Преобразуем datetime в строку для хранения в БД
        reminder_time_str = reminder_time.strftime('%Y-%m-%d %H:%M:%S')

        cursor.execute('''
            INSERT INTO reminders (user_id, chat_id, reminder_text, reminder_time)
            VALUES (?, ?, ?, ?)
        ''', (user_id, chat_id, reminder_text, reminder_time_str))

        reminder_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return reminder_id

    def get_pending_reminders(self):
        """Получение неотправленных напоминаний"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT * FROM reminders 
            WHERE is_sent = FALSE AND reminder_time > datetime('now')
            ORDER BY reminder_time
        ''')

        reminders = cursor.fetchall()
        conn.close()

        return reminders

    def get_user_reminders(self, user_id):
        """Получение напоминаний пользователя"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT * FROM reminders 
            WHERE user_id = ? 
            ORDER BY reminder_time DESC
        ''', (user_id,))

        reminders = cursor.fetchall()
        conn.close()

        return reminders

    def mark_as_sent(self, reminder_id):
        """Пометить напоминание как отправленное"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        cursor.execute('''
            UPDATE reminders SET is_sent = TRUE 
            WHERE id = ?
        ''', (reminder_id,))

        conn.commit()
        conn.close()

    def delete_reminder(self, reminder_id, user_id):
        """Удаление напоминания"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        cursor.execute('''
            DELETE FROM reminders 
            WHERE id = ? AND user_id = ?
        ''', (reminder_id, user_id))

        rows_affected = cursor.rowcount
        conn.commit()
        conn.close()

        return rows_affected > 0