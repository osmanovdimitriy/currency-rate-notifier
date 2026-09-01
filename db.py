import sqlite3
from datetime import datetime

DB_NAME = "rates.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS history
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  date TEXT UNIQUE,
                  rate REAL)''')
    conn.commit()
    conn.close()

def save_rate(rate):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    c.execute("INSERT OR REPLACE INTO history (date, rate) VALUES (?, ?)", (today, rate))
    conn.commit()
    conn.close()

def get_last_rate():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT rate FROM history ORDER BY date DESC LIMIT 1")
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def get_history(limit=10):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT date, rate FROM history ORDER BY date DESC LIMIT ?", (limit,))
    rows = c.fetchall()
    conn.close()
    return rows

# Новая функция для получения данных для графика
def get_rates_for_chart(days=30):
    """
    Возвращает список (date, rate) за последние 'days' дней,
    отсортированный от старых к новым.
    """
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("""
        SELECT date, rate FROM history
        ORDER BY date DESC
        LIMIT ?
    """, (days,))
    rows = c.fetchall()
    conn.close()
    rows.reverse()  # от старых к новым
    return rows

if __name__ == "__main__":
    init_db()
    save_rate(75.5)
    print("Последний курс:", get_last_rate())
    print("История (5):", get_history(5))
    print("Данные для графика (5):", get_rates_for_chart(5))