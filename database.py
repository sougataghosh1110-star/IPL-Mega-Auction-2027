import sqlite3, pickle
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "auction.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

def init_db():
    with sqlite3.connect(DB_PATH) as con:
        con.execute("CREATE TABLE IF NOT EXISTS app_state (id INTEGER PRIMARY KEY CHECK(id=1), payload BLOB)")
        con.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT, details TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")

def save_state(state):
    with sqlite3.connect(DB_PATH) as con:
        con.execute("INSERT OR REPLACE INTO app_state(id,payload) VALUES(1,?)", (pickle.dumps(state),))

def load_state():
    with sqlite3.connect(DB_PATH) as con:
        row = con.execute("SELECT payload FROM app_state WHERE id=1").fetchone()
    if not row:
        return {}
    try: return pickle.loads(row[0])
    except Exception: return {}

def log_event(event_type, details):
    with sqlite3.connect(DB_PATH) as con:
        con.execute("INSERT INTO events(event_type,details) VALUES(?,?)", (event_type, str(details)))
