import sqlite3
import json
import logging
from abc import ABC, abstractmethod
from pathlib import Path

logger = logging.getLogger(__name__)

class BufferStorage(ABC):
    @abstractmethod
    def append_and_get(self, agent_id: str, feature_vector: list[int], max_len: int) -> list[list[int]]:
        """Append a new feature vector and return the current sliding window of up to max_len vectors."""
        pass

class SQLiteBufferStorage(BufferStorage):
    def __init__(self, db_path: str = "buffer.db"):
        self.db_path = Path(__file__).parent / db_path
        self._init_db()

    def _get_connection(self):
        # We need a new connection per thread/worker, so we create it on the fly
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        # Enable WAL mode for better concurrency across workers
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS agent_buffers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agent_id TEXT NOT NULL,
                    features TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            # Create an index on agent_id for faster lookups and deletions
            conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_agent_id ON agent_buffers(agent_id);
            ''')
            
            # Create table for persisting agent states (like debounce_counter)
            conn.execute('''
                CREATE TABLE IF NOT EXISTS agent_states (
                    agent_id TEXT PRIMARY KEY,
                    debounce_count INTEGER DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.commit()

    def get_debounce(self, agent_id: str) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT debounce_count FROM agent_states WHERE agent_id = ?", (agent_id,))
            row = cursor.fetchone()
            return row[0] if row else 0

    def set_debounce(self, agent_id: str, count: int) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO agent_states (agent_id, debounce_count, updated_at) 
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(agent_id) DO UPDATE SET 
                    debounce_count = excluded.debounce_count,
                    updated_at = CURRENT_TIMESTAMP
            ''', (agent_id, count))
            conn.commit()
            return count

    def increment_debounce(self, agent_id: str) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO agent_states (agent_id, debounce_count, updated_at)
                VALUES (?, 1, CURRENT_TIMESTAMP)
                ON CONFLICT(agent_id) DO UPDATE SET
                    debounce_count = agent_states.debounce_count + 1,
                    updated_at = CURRENT_TIMESTAMP
            ''', (agent_id,))
            conn.commit()
            cursor.execute("SELECT debounce_count FROM agent_states WHERE agent_id = ?", (agent_id,))
            row = cursor.fetchone()
            return row[0] if row else 1

    def append_and_get(self, agent_id: str, feature_vector: list[int], max_len: int) -> list[list[int]]:
        features_json = json.dumps(feature_vector)
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # 1. Insert new log
            cursor.execute('''
                INSERT INTO agent_buffers (agent_id, features)
                VALUES (?, ?)
            ''', (agent_id, features_json))
            
            # 2. Fetch the sliding window (up to max_len)
            # We order by id DESC to get the newest, limit to max_len, then reverse it for chronological order
            cursor.execute('''
                SELECT id, features FROM agent_buffers 
                WHERE agent_id = ? 
                ORDER BY id DESC 
                LIMIT ?
            ''', (agent_id, max_len))
            
            rows = cursor.fetchall()
            
            # Reverse to maintain [oldest ... newest] order
            rows.reverse()
            
            # Extract features and the minimum ID we want to keep
            window = []
            min_id_to_keep = None
            
            for row in rows:
                if min_id_to_keep is None:
                    min_id_to_keep = row[0]
                window.append(json.loads(row[1]))
            
            # 3. Clean up older logs for this agent to prevent unbounded growth
            if min_id_to_keep is not None:
                cursor.execute('''
                    DELETE FROM agent_buffers 
                    WHERE agent_id = ? AND id < ?
                ''', (agent_id, min_id_to_keep))
                
            conn.commit()
            
        return window
