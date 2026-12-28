import os
import sqlite3

DATABASE = 'catalog.db'
DATABASE_URL = os.getenv('DATABASE_URL')
USE_POSTGRES = bool(DATABASE_URL)

if USE_POSTGRES:
    import psycopg2
    from psycopg2.extras import RealDictCursor


class CursorWrapper:
    def __init__(self, cur):
        self.cur = cur
    def fetchone(self):
        return self.cur.fetchone()
    def fetchall(self):
        return self.cur.fetchall()
    def __iter__(self):
        return iter(self.cur.fetchall())


class PostgresConnection:
    def __init__(self, url):
        url = url.replace('postgres://', 'postgresql://')
        self.conn = psycopg2.connect(url)
        self.conn.autocommit = False
    def execute(self, sql, params=None):
        cur = self.conn.cursor(cursor_factory=RealDictCursor)
        sql = sql.replace('?', '%s')
        if params:
            cur.execute(sql, params)
        else:
            cur.execute(sql)
        return CursorWrapper(cur)
    def commit(self):
        self.conn.commit()
    def close(self):
        self.conn.close()


def get_db():
    if USE_POSTGRES:
        return PostgresConnection(DATABASE_URL)
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()

    if USE_POSTGRES:
        conn.execute('''CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
            name TEXT DEFAULT '', highrise_nick TEXT DEFAULT '', avatar TEXT DEFAULT '',
            banner TEXT DEFAULT '', bio TEXT DEFAULT '', contact_type TEXT DEFAULT '',
            contact_value TEXT DEFAULT '', contact_visible INTEGER DEFAULT 0,
            theme_color TEXT DEFAULT '#a855f7', is_admin INTEGER DEFAULT 0)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS items (
            id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL, title TEXT NOT NULL,
            description TEXT DEFAULT '', category TEXT DEFAULT '', color TEXT DEFAULT '',
            hashtags TEXT DEFAULT '', image TEXT NOT NULL, likes INTEGER DEFAULT 0,
            views INTEGER DEFAULT 0, price TEXT DEFAULT '', for_threads INTEGER DEFAULT 0,
            pinned INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS favorites (
            id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL, item_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, item_id),
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (item_id) REFERENCES items (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS reports (
            id SERIAL PRIMARY KEY, reporter_id INTEGER NOT NULL, item_id INTEGER,
            user_id INTEGER, report_type TEXT NOT NULL, reason TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (reporter_id) REFERENCES users (id),
            FOREIGN KEY (item_id) REFERENCES items (id),
            FOREIGN KEY (user_id) REFERENCES users (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS subscriptions (
            id SERIAL PRIMARY KEY, follower_id INTEGER NOT NULL, following_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(follower_id, following_id),
            FOREIGN KEY (follower_id) REFERENCES users (id),
            FOREIGN KEY (following_id) REFERENCES users (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_badges (
            id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL, badge_type TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, badge_type),
            FOREIGN KEY (user_id) REFERENCES users (id))''')
    else:
        conn.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
            name TEXT DEFAULT '', highrise_nick TEXT DEFAULT '', avatar TEXT DEFAULT '',
            banner TEXT DEFAULT '', bio TEXT DEFAULT '', contact_type TEXT DEFAULT '',
            contact_value TEXT DEFAULT '', contact_visible INTEGER DEFAULT 0,
            theme_color TEXT DEFAULT '#a855f7', is_admin INTEGER DEFAULT 0)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, title TEXT NOT NULL,
            description TEXT DEFAULT '', category TEXT DEFAULT '', color TEXT DEFAULT '',
            hashtags TEXT DEFAULT '', image TEXT NOT NULL, likes INTEGER DEFAULT 0,
            views INTEGER DEFAULT 0, price TEXT DEFAULT '', for_threads INTEGER DEFAULT 0,
            pinned INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, item_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, item_id),
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (item_id) REFERENCES items (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT, reporter_id INTEGER NOT NULL, item_id INTEGER,
            user_id INTEGER, report_type TEXT NOT NULL, reason TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (reporter_id) REFERENCES users (id),
            FOREIGN KEY (item_id) REFERENCES items (id),
            FOREIGN KEY (user_id) REFERENCES users (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, follower_id INTEGER NOT NULL, following_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(follower_id, following_id),
            FOREIGN KEY (follower_id) REFERENCES users (id),
            FOREIGN KEY (following_id) REFERENCES users (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_badges (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, badge_type TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, badge_type),
            FOREIGN KEY (user_id) REFERENCES users (id))''')

    conn.commit()
    conn.close()
    print("База данных готова!")


def ensure_columns():
    conn = get_db()
    if USE_POSTGRES:
        for col, typ in [('views', 'INTEGER DEFAULT 0'), ('price', "TEXT DEFAULT ''"), 
                         ('for_threads', 'INTEGER DEFAULT 0'), ('pinned', 'INTEGER DEFAULT 0')]:
            conn.execute(f"ALTER TABLE items ADD COLUMN IF NOT EXISTS {col} {typ}")
        conn.execute('''CREATE TABLE IF NOT EXISTS subscriptions (
            id SERIAL PRIMARY KEY, follower_id INTEGER NOT NULL, following_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(follower_id, following_id),
            FOREIGN KEY (follower_id) REFERENCES users (id),
            FOREIGN KEY (following_id) REFERENCES users (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_badges (
            id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL, badge_type TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, badge_type),
            FOREIGN KEY (user_id) REFERENCES users (id))''')
    else:
        cursor = conn.execute("PRAGMA table_info(items)")
        existing = [row[1] for row in cursor.fetchall()]
        if 'views' not in existing:
            conn.execute("ALTER TABLE items ADD COLUMN views INTEGER DEFAULT 0")
        if 'price' not in existing:
            conn.execute("ALTER TABLE items ADD COLUMN price TEXT DEFAULT ''")
        if 'for_threads' not in existing:
            conn.execute("ALTER TABLE items ADD COLUMN for_threads INTEGER DEFAULT 0")
        if 'pinned' not in existing:
            conn.execute("ALTER TABLE items ADD COLUMN pinned INTEGER DEFAULT 0")
        conn.execute('''CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, follower_id INTEGER NOT NULL, following_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(follower_id, following_id),
            FOREIGN KEY (follower_id) REFERENCES users (id),
            FOREIGN KEY (following_id) REFERENCES users (id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_badges (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, badge_type TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, badge_type),
            FOREIGN KEY (user_id) REFERENCES users (id))''')
    conn.commit()
    conn.close()


if __name__ == '__main__':
    init_db()
    ensure_columns()