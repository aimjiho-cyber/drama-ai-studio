import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Optional

from app.config import settings


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def get_conn():
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS dramas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                genre TEXT NOT NULL DEFAULT '都市逆袭',
                description TEXT NOT NULL DEFAULT '',
                cta_text TEXT NOT NULL DEFAULT '点击左下角看全集，结局太解气！',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS episodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                drama_id INTEGER NOT NULL,
                episode_no INTEGER NOT NULL,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                duration_sec REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (drama_id) REFERENCES dramas(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS analysis_plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                drama_id INTEGER NOT NULL UNIQUE,
                plan_json TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'gemini',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (drama_id) REFERENCES dramas(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS render_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                drama_id INTEGER NOT NULL,
                mode TEXT NOT NULL,
                variant_index INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'queued',
                progress INTEGER NOT NULL DEFAULT 0,
                message TEXT NOT NULL DEFAULT '排队中',
                config_json TEXT NOT NULL,
                output_filename TEXT NOT NULL DEFAULT '',
                output_path TEXT NOT NULL DEFAULT '',
                error_msg TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (drama_id) REFERENCES dramas(id) ON DELETE CASCADE
            );
            """
        )


def create_drama(title: str, genre: str, description: str, cta_text: str) -> dict[str, Any]:
    now = _now()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO dramas (title, genre, description, cta_text, created_at) VALUES (?, ?, ?, ?, ?)",
            (title, genre, description, cta_text, now),
        )
        drama_id = cur.lastrowid
    return get_drama(drama_id)  # type: ignore[return-value]


def list_dramas() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.*,
                   (SELECT COUNT(*) FROM episodes e WHERE e.drama_id = d.id) AS episode_count,
                   (SELECT COUNT(*) FROM analysis_plans p WHERE p.drama_id = d.id) AS has_plan,
                   (SELECT COUNT(*) FROM render_jobs j WHERE j.drama_id = d.id AND j.status = 'completed') AS completed_jobs
            FROM dramas d
            ORDER BY d.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_drama(drama_id: int) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM dramas WHERE id = ?", (drama_id,)).fetchone()
        if not row:
            return None
        episodes = conn.execute(
            "SELECT * FROM episodes WHERE drama_id = ? ORDER BY episode_no ASC, id ASC",
            (drama_id,),
        ).fetchall()
        plan_row = conn.execute(
            "SELECT * FROM analysis_plans WHERE drama_id = ?",
            (drama_id,),
        ).fetchone()

    result = dict(row)
    result["episodes"] = [dict(e) for e in episodes]
    if plan_row:
        result["analysis_plan"] = json.loads(plan_row["plan_json"])
        result["analysis_source"] = plan_row["source"]
        result["analysis_updated_at"] = plan_row["updated_at"]
    else:
        result["analysis_plan"] = None
        result["analysis_source"] = None
        result["analysis_updated_at"] = None
    return result


def add_episode(
    drama_id: int,
    episode_no: int,
    filename: str,
    file_path: str,
    duration_sec: float,
) -> dict[str, Any]:
    now = _now()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO episodes (drama_id, episode_no, filename, file_path, duration_sec, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (drama_id, episode_no, filename, file_path, duration_sec, now),
        )
        ep_id = cur.lastrowid
        row = conn.execute("SELECT * FROM episodes WHERE id = ?", (ep_id,)).fetchone()
    return dict(row)


def save_analysis_plan(drama_id: int, plan: dict[str, Any], source: str = "gemini") -> dict[str, Any]:
    now = _now()
    plan_json = json.dumps(plan, ensure_ascii=False)
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM analysis_plans WHERE drama_id = ?",
            (drama_id,),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE analysis_plans SET plan_json = ?, source = ?, updated_at = ? WHERE drama_id = ?",
                (plan_json, source, now, drama_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO analysis_plans (drama_id, plan_json, source, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (drama_id, plan_json, source, now, now),
            )
    return {"drama_id": drama_id, "source": source, "updated_at": now, "plan": plan}


def create_render_job(
    drama_id: int,
    mode: str,
    variant_index: int,
    config: dict[str, Any],
) -> dict[str, Any]:
    now = _now()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO render_jobs (drama_id, mode, variant_index, status, progress, message, config_json, created_at, updated_at)
            VALUES (?, ?, ?, 'queued', 0, '排队等待渲染', ?, ?, ?)
            """,
            (drama_id, mode, variant_index, json.dumps(config, ensure_ascii=False), now, now),
        )
        job_id = cur.lastrowid
        row = conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone()
    return _hydrate_job(dict(row))


def update_render_job(
    job_id: int,
    *,
    status: Optional[str] = None,
    progress: Optional[int] = None,
    message: Optional[str] = None,
    output_filename: Optional[str] = None,
    output_path: Optional[str] = None,
    error_msg: Optional[str] = None,
) -> None:
    fields: list[str] = ["updated_at = ?"]
    values: list[Any] = [_now()]
    if status is not None:
        fields.append("status = ?")
        values.append(status)
    if progress is not None:
        fields.append("progress = ?")
        values.append(progress)
    if message is not None:
        fields.append("message = ?")
        values.append(message)
    if output_filename is not None:
        fields.append("output_filename = ?")
        values.append(output_filename)
    if output_path is not None:
        fields.append("output_path = ?")
        values.append(output_path)
    if error_msg is not None:
        fields.append("error_msg = ?")
        values.append(error_msg)
    values.append(job_id)

    with get_conn() as conn:
        conn.execute(f"UPDATE render_jobs SET {', '.join(fields)} WHERE id = ?", values)


def list_render_jobs(drama_id: Optional[int] = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if drama_id is not None:
            rows = conn.execute(
                """
                SELECT j.*, d.title AS drama_title
                FROM render_jobs j
                JOIN dramas d ON d.id = j.drama_id
                WHERE j.drama_id = ?
                ORDER BY j.id DESC
                """,
                (drama_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT j.*, d.title AS drama_title
                FROM render_jobs j
                JOIN dramas d ON d.id = j.drama_id
                ORDER BY j.id DESC
                LIMIT 100
                """
            ).fetchall()
    return [_hydrate_job(dict(r)) for r in rows]


def get_render_job(job_id: int) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT j.*, d.title AS drama_title
            FROM render_jobs j
            JOIN dramas d ON d.id = j.drama_id
            WHERE j.id = ?
            """,
            (job_id,),
        ).fetchone()
    return _hydrate_job(dict(row)) if row else None


def _hydrate_job(row: dict[str, Any]) -> dict[str, Any]:
    try:
        row["config"] = json.loads(row.pop("config_json", "{}"))
    except Exception:
        row["config"] = {}
    return row
