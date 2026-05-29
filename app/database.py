import sqlite3
from contextlib import contextmanager
from typing import Generator

from config import DB_PATH
from app.models import Project, Draft


@contextmanager
def get_conn() -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                budget_min INTEGER DEFAULT 0,
                budget_max INTEGER DEFAULT 0,
                budget_type TEXT DEFAULT 'fixed',
                client_rating REAL DEFAULT 0.0,
                client_reviews INTEGER DEFAULT 0,
                proposals_count INTEGER DEFAULT 0,
                category TEXT DEFAULT '',
                skills TEXT DEFAULT '',
                deadline TEXT,
                posted_at TEXT,
                url TEXT DEFAULT '',
                status TEXT DEFAULT 'new',
                score INTEGER DEFAULT 0,
                priority TEXT DEFAULT '',
                applied_at TEXT,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                ai_score INTEGER DEFAULT 0,
                win_probability INTEGER DEFAULT 0,
                estimated_hours TEXT DEFAULT '',
                difficulty TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                content TEXT NOT NULL,
                version INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            );
        """)
        # 既存DBへのカラム追加（既にあればスキップ）
        for col_def in [
            "ADD COLUMN ai_score INTEGER DEFAULT 0",
            "ADD COLUMN win_probability INTEGER DEFAULT 0",
            "ADD COLUMN estimated_hours TEXT DEFAULT ''",
            "ADD COLUMN difficulty TEXT DEFAULT ''",
        ]:
            try:
                conn.execute(f"ALTER TABLE projects {col_def}")
            except Exception:
                pass


def upsert_project(p: Project) -> int:
    with get_conn() as conn:
        if p.id:
            conn.execute("""
                UPDATE projects SET title=?, description=?, budget_min=?, budget_max=?,
                budget_type=?, client_rating=?, client_reviews=?, proposals_count=?,
                category=?, skills=?, deadline=?, posted_at=?, url=?, status=?,
                score=?, priority=?, applied_at=?, notes=?,
                ai_score=?, win_probability=?, estimated_hours=?, difficulty=?
                WHERE id=?
            """, (p.title, p.description, p.budget_min, p.budget_max,
                  p.budget_type, p.client_rating, p.client_reviews, p.proposals_count,
                  p.category, p.skills, p.deadline, p.posted_at, p.url, p.status,
                  p.score, p.priority, p.applied_at, p.notes,
                  p.ai_score, p.win_probability, p.estimated_hours, p.difficulty,
                  p.id))
            return p.id
        else:
            cur = conn.execute("""
                INSERT INTO projects (title, description, budget_min, budget_max,
                budget_type, client_rating, client_reviews, proposals_count,
                category, skills, deadline, posted_at, url, status,
                score, priority, applied_at, notes, created_at,
                ai_score, win_probability, estimated_hours, difficulty)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (p.title, p.description, p.budget_min, p.budget_max,
                  p.budget_type, p.client_rating, p.client_reviews, p.proposals_count,
                  p.category, p.skills, p.deadline, p.posted_at, p.url, p.status,
                  p.score, p.priority, p.applied_at, p.notes, p.created_at,
                  p.ai_score, p.win_probability, p.estimated_hours, p.difficulty))
            return cur.lastrowid


def get_all_projects(status: str = None) -> list[Project]:
    with get_conn() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM projects WHERE status=? ORDER BY score DESC, created_at DESC", (status,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM projects ORDER BY score DESC, created_at DESC"
            ).fetchall()
    return [_row_to_project(r) for r in rows]


def get_project(project_id: int) -> Project | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    return _row_to_project(row) if row else None


def update_project_status(project_id: int, status: str) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE projects SET status=? WHERE id=?", (status, project_id))


def update_project_notes(project_id: int, notes: str) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE projects SET notes=? WHERE id=?", (notes, project_id))


def delete_project(project_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM drafts WHERE project_id=?", (project_id,))
        conn.execute("DELETE FROM projects WHERE id=?", (project_id,))


def save_draft(draft: Draft) -> int:
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO drafts (project_id, content, version, created_at)
            VALUES (?,?,?,?)
        """, (draft.project_id, draft.content, draft.version, draft.created_at))
        return cur.lastrowid


def get_drafts(project_id: int) -> list[Draft]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM drafts WHERE project_id=? ORDER BY version DESC", (project_id,)
        ).fetchall()
    return [Draft(**dict(r)) for r in rows]


def get_stats() -> dict:
    with get_conn() as conn:
        stats = {}
        stats["total"] = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        for s in ("new", "applied", "won", "rejected", "skipped"):
            stats[s] = conn.execute(
                "SELECT COUNT(*) FROM projects WHERE status=?", (s,)
            ).fetchone()[0]
        stats["avg_score"] = conn.execute(
            "SELECT AVG(score) FROM projects WHERE status='new'"
        ).fetchone()[0] or 0
    return stats


def _row_to_project(row: sqlite3.Row) -> Project:
    d = dict(row)
    # 旧DBに新カラムがない場合のデフォルト
    d.setdefault("ai_score", 0)
    d.setdefault("win_probability", 0)
    d.setdefault("estimated_hours", "")
    d.setdefault("difficulty", "")
    return Project(**d)
