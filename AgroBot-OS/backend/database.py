"""SQLite persistence layer for AgroBot OS V1."""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: Path, simulation: Optional[bool] = None):
        self.db_path = Path(db_path)
        self.simulation = simulation
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS inspections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    status TEXT NOT NULL,
                    condition TEXT,
                    confidence REAL,
                    maize_leaf_score REAL,
                    image_path TEXT,
                    sprayed INTEGER NOT NULL DEFAULT 0,
                    spray_duration_sec REAL DEFAULT 0,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS missions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    duration_sec REAL DEFAULT 0,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS routes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    steps_json TEXT NOT NULL,
                    total_duration_sec REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS event_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    level TEXT NOT NULL,
                    source TEXT NOT NULL,
                    message TEXT NOT NULL
                );
                """
            )
            conn.commit()
            columns = {row[1] for row in conn.execute("PRAGMA table_info(inspections)")}
            for name, declaration in {
                "latency_ms": "REAL",
                "source": "TEXT NOT NULL DEFAULT 'legacy'",
                "simulation": "INTEGER",
            }.items():
                if name not in columns:
                    conn.execute(f"ALTER TABLE inspections ADD COLUMN {name} {declaration}")
            for table in ("missions", "event_logs"):
                if "simulation" not in {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN simulation INTEGER")
            conn.execute("""CREATE TABLE IF NOT EXISTS spray_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL,
                simulation INTEGER NOT NULL, action TEXT NOT NULL, duration_sec REAL,
                inspection_id INTEGER, notes TEXT
            )""")
            if "camera_side" not in {row[1] for row in conn.execute("PRAGMA table_info(inspections)")}:
                conn.execute("ALTER TABLE inspections ADD COLUMN camera_side TEXT NOT NULL DEFAULT 'left'")
            if "side" not in {row[1] for row in conn.execute("PRAGMA table_info(spray_events)")}:
                conn.execute("ALTER TABLE spray_events ADD COLUMN side TEXT NOT NULL DEFAULT 'both'")
            conn.commit()

    def add_event(self, level: str, source: str, message: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO event_logs (timestamp, level, source, message, simulation) VALUES (?, ?, ?, ?, ?)",
                (utc_now_iso(), level.upper(), source, message, self.simulation),
            )
            conn.commit()

    def get_events(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, timestamp, level, source, message, simulation FROM event_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def add_inspection(
        self,
        status: str,
        condition: Optional[str],
        confidence: Optional[float],
        maize_leaf_score: Optional[float],
        image_path: Optional[str],
        notes: Optional[str] = None,
        latency_ms: Optional[float] = None,
        source: str = "legacy",
        simulation: Optional[bool] = None,
        camera_side: str = "left",
    ) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO inspections
                (timestamp, status, condition, confidence, maize_leaf_score, image_path, notes, latency_ms, source, simulation, camera_side)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (utc_now_iso(), status, condition, confidence, maize_leaf_score, image_path, notes, latency_ms, source, simulation, camera_side),
            )
            conn.commit()
            return int(cur.lastrowid)

    def mark_inspection_sprayed(self, inspection_id: int, duration_sec: float) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE inspections SET sprayed = 1, spray_duration_sec = ? WHERE id = ?",
                (duration_sec, inspection_id),
            )
            conn.commit()

    def get_inspections(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM inspections ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_inspection(self, inspection_id: int) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM inspections WHERE id = ?", (inspection_id,)).fetchone()
            return dict(row) if row else None

    def add_spray_event(self, simulation: bool, action: str, duration_sec: Optional[float] = None,
                        inspection_id: Optional[int] = None, notes: str = "", side: str = "both") -> None:
        with self._lock, self._connect() as conn:
            conn.execute("INSERT INTO spray_events (timestamp, simulation, action, duration_sec, inspection_id, notes, side) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (utc_now_iso(), simulation, action, duration_sec, inspection_id, notes, side))
            conn.commit()

    def get_side_analytics(self) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM inspections").fetchone()[0]
            left_diseased = conn.execute(
                "SELECT COUNT(*) FROM inspections WHERE camera_side = 'left' AND status = 'maize_leaf' AND condition IS NOT NULL AND condition != 'Healthy'"
            ).fetchone()[0]
            right_diseased = conn.execute(
                "SELECT COUNT(*) FROM inspections WHERE camera_side = 'right' AND status = 'maize_leaf' AND condition IS NOT NULL AND condition != 'Healthy'"
            ).fetchone()[0]
            both_spray = conn.execute(
                "SELECT COUNT(*) FROM spray_events WHERE side = 'both' AND action IN ('auto_spray_both', 'manual_spray_both')"
            ).fetchone()[0]
            return {
                "total_inspections": total,
                "left_diseased_count": left_diseased,
                "right_diseased_count": right_diseased,
                "both_side_detections": both_spray,
            }

    def get_spray_events(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM spray_events ORDER BY id DESC LIMIT ?", (limit,))]

    def analytics(self, start: str = "", end: str = "9999", label: str = "", environment: str = "") -> Dict[str, Any]:
        where = "timestamp >= ? AND timestamp < ?"
        mission_where = "started_at >= ? AND started_at < ?"
        args = [start, end]
        mission_args = [start, end]
        if environment in ("simulation", "hardware"):
            where += " AND simulation = ?"
            mission_where += " AND simulation = ?"
            args.append(int(environment == "simulation"))
            mission_args.append(int(environment == "simulation"))
        elif environment == "legacy":
            where += " AND simulation IS NULL"
            mission_where += " AND simulation IS NULL"
        if label:
            where += " AND COALESCE(condition,status) = ?"
            args.append(label)
        with self._lock, self._connect() as conn:
            inspections = [dict(row) for row in conn.execute(
                f"SELECT * FROM inspections WHERE {where} ORDER BY id DESC", args)]
            missions = [dict(row) for row in conn.execute(
                f"SELECT * FROM missions WHERE {mission_where} ORDER BY id DESC", mission_args)]
        return {"inspections": inspections, "missions": missions}

    def get_disease_stats(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT COALESCE(condition, status) AS label,
                       COUNT(*) AS count,
                       AVG(COALESCE(confidence, 0)) AS avg_confidence,
                       SUM(sprayed) AS spray_count
                FROM inspections
                GROUP BY COALESCE(condition, status)
                ORDER BY count DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_totals(self) -> Dict[str, int]:
        with self._lock, self._connect() as conn:
            return {"total_inspections": conn.execute("SELECT COUNT(*) FROM inspections").fetchone()[0],
                    "total_missions": conn.execute("SELECT COUNT(*) FROM missions").fetchone()[0]}

    def start_mission(self, name: str, mode: str, notes: str = "") -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO missions (name, mode, status, started_at, notes, simulation)
                VALUES (?, ?, 'running', ?, ?, ?)
                """,
                (name, mode, utc_now_iso(), notes, self.simulation),
            )
            conn.commit()
            return int(cur.lastrowid)

    def finish_mission(self, mission_id: int, status: str, duration_sec: float, notes: Optional[str] = None) -> None:
        with self._lock, self._connect() as conn:
            if notes is not None:
                conn.execute(
                    """
                    UPDATE missions SET status = ?, ended_at = ?, duration_sec = ?, notes = ?
                    WHERE id = ?
                    """,
                    (status, utc_now_iso(), duration_sec, notes, mission_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE missions SET status = ?, ended_at = ?, duration_sec = ?
                    WHERE id = ?
                    """,
                    (status, utc_now_iso(), duration_sec, mission_id),
                )
            conn.commit()

    def get_missions(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM missions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def save_route(self, name: str, steps: List[Dict[str, Any]]) -> Dict[str, Any]:
        total_dur = sum(float(s.get("duration", 0)) for s in steps)
        now = utc_now_iso()
        steps_json = json.dumps(steps)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO routes (name, steps_json, total_duration_sec, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    steps_json = excluded.steps_json,
                    total_duration_sec = excluded.total_duration_sec,
                    updated_at = excluded.updated_at
                """,
                (name, steps_json, total_dur, now, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM routes WHERE name = ?", (name,)).fetchone()
            return self._row_to_route(row)

    def get_routes(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM routes ORDER BY updated_at DESC").fetchall()
            return [self._row_to_route(r) for r in rows]

    def delete_route(self, route_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM routes WHERE id = ?", (route_id,))
            conn.commit()
            return cur.rowcount > 0

    @staticmethod
    def _row_to_route(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["steps"] = json.loads(d.pop("steps_json"))
        return d
