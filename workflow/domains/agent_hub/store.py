"""SQLite(WAL) 기반 공유 협업 보드 저장소.

두 에이전트(Codex, Antigravity)가 각자 독립된 창에서 작업하면서
태스크, 핸드오프 메시지, 공유 결정 노트, 파일 경로 잠금을 안전하게 공유한다.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import hashlib
import re
from pathlib import Path
import sqlite3
from typing import Any

from .message_contract import validate_message_body, format_system_message

from .task_contract import (
    ACTIVE_TASK_STATUSES,
    CLAIM_RELEASE_STATUSES,
    CLOSED_TASK_STATUSES,
    TASK_IN_PROGRESS,
    TASK_TODO,
    VALID_TASK_STATUSES,
)

VALID_TASK_MODES = ("review", "discuss", "implement")
VALID_PRIORITIES = ("low", "normal", "high")
VALID_MESSAGE_KINDS = ("handoff", "review_request", "review_result", "question", "info")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat(timespec="seconds")


def normalize_lock_path(raw_path: str, workspace_root: Path) -> str:
    cleaned = raw_path.strip()
    if not cleaned:
        raise ValueError("잠금 경로는 비어 있을 수 없습니다.")
    candidate = Path(cleaned)
    if candidate.is_absolute():
        resolved = candidate.resolve(strict=False)
    else:
        resolved = (workspace_root / candidate).resolve(strict=False)
    resolved_workspace = workspace_root.resolve(strict=False)
    try:
        rel = resolved.relative_to(resolved_workspace)
        rel_str = rel.as_posix()
        return "." if rel_str == "" else rel_str
    except ValueError as exc:
        raise ValueError(
            f"경로는 워크스페이스({resolved_workspace}) 하위여야 합니다: {raw_path}"
        ) from exc


def paths_overlap(path_a: str, path_b: str) -> bool:
    if path_a == "." or path_b == ".":
        return True
    a = path_a.rstrip("/")
    b = path_b.rstrip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


class HubStore:
    def __init__(self, db_path: Path, workspace_root: Path) -> None:
        self.db_path = db_path
        self.workspace_root = workspace_root.resolve(strict=False)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=15.0,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=10000;")
        return conn

    @contextmanager
    def _read_conn(self):
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def _write_tx(self):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            yield conn
            conn.execute("COMMIT;")
        except Exception:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        statements = [
            """CREATE TABLE IF NOT EXISTS agent_hub_message_requests (
                sender TEXT NOT NULL, request_id TEXT NOT NULL, digest TEXT NOT NULL,
                message_id INTEGER NOT NULL REFERENCES agent_hub_messages(id),
                PRIMARY KEY(sender, request_id))""",
            """
            CREATE TABLE IF NOT EXISTS agent_hub_agents (
                agent_name TEXT PRIMARY KEY,
                working_dir TEXT NOT NULL,
                branch TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL DEFAULT '',
                focus_paths_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS agent_hub_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'normal',
                repo TEXT NOT NULL DEFAULT '',
                allowed_paths_json TEXT NOT NULL DEFAULT '[]',
                created_by TEXT NOT NULL,
                assignee TEXT NOT NULL DEFAULT '',
                claimed_by TEXT NOT NULL DEFAULT '',
                changed_files_json TEXT NOT NULL DEFAULT '[]',
                verification TEXT NOT NULL DEFAULT '',
                result_summary TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS agent_hub_idx_tasks_status ON agent_hub_tasks(status)",
            "CREATE INDEX IF NOT EXISTS agent_hub_idx_tasks_assignee ON agent_hub_tasks(assignee)",
            """
            CREATE TABLE IF NOT EXISTS agent_hub_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER REFERENCES agent_hub_tasks(id) ON DELETE SET NULL,
                from_agent TEXT NOT NULL,
                to_agent TEXT NOT NULL,
                kind TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL,
                refs_json TEXT NOT NULL DEFAULT '[]',
                peer_session_id TEXT NOT NULL DEFAULT '',
                read_at TEXT,
                created_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS agent_hub_idx_messages_to_unread ON agent_hub_messages(to_agent, read_at)",
            "CREATE INDEX IF NOT EXISTS agent_hub_idx_messages_task ON agent_hub_messages(task_id)",
            """
            CREATE TABLE IF NOT EXISTS agent_hub_notes (
                note_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                tags_json TEXT NOT NULL DEFAULT '[]',
                task_id INTEGER REFERENCES agent_hub_tasks(id) ON DELETE SET NULL,
                updated_by TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS agent_hub_path_locks (
                path TEXT PRIMARY KEY,
                owner_agent TEXT NOT NULL,
                task_id INTEGER REFERENCES agent_hub_tasks(id) ON DELETE SET NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS agent_hub_idx_locks_owner ON agent_hub_path_locks(owner_agent)",
        ]
        with self._write_tx() as conn:
            for stmt in statements:
                conn.execute(stmt)

    @staticmethod
    def _row_to_agent(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "agent_name": row["agent_name"],
            "working_dir": row["working_dir"],
            "branch": row["branch"],
            "summary": row["summary"],
            "focus_paths": json.loads(row["focus_paths_json"]),
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _row_to_task(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "description": row["description"],
            "mode": row["mode"],
            "status": row["status"],
            "priority": row["priority"],
            "repo": row["repo"],
            "allowed_paths": json.loads(row["allowed_paths_json"]),
            "created_by": row["created_by"],
            "assignee": row["assignee"],
            "claimed_by": row["claimed_by"],
            "changed_files": json.loads(row["changed_files_json"]),
            "verification": row["verification"],
            "result_summary": row["result_summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _row_to_message(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "task_id": row["task_id"],
            "from_agent": row["from_agent"],
            "to_agent": row["to_agent"],
            "kind": row["kind"],
            "subject": row["subject"],
            "body": row["body"],
            "refs": json.loads(row["refs_json"]),
            "peer_session_id": row["peer_session_id"],
            "read_at": row["read_at"],
            "created_at": row["created_at"],
        }

    @staticmethod
    def _row_to_note(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "key": row["note_key"],
            "title": row["title"],
            "content": row["content"],
            "tags": json.loads(row["tags_json"]),
            "task_id": row["task_id"],
            "updated_by": row["updated_by"],
            "version": row["version"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _row_to_lock(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "path": row["path"],
            "owner_agent": row["owner_agent"],
            "task_id": row["task_id"],
            "reason": row["reason"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
        }

    def _purge_expired_locks(self, conn: sqlite3.Connection) -> None:
        conn.execute("DELETE FROM agent_hub_path_locks WHERE expires_at <= ?", (iso_now(),))

    # --- Presence ---

    def register_presence(
        self,
        agent_name: str,
        working_dir: str,
        summary: str,
        branch: str = "",
        focus_paths: list[str] | None = None,
    ) -> dict[str, Any]:
        now = iso_now()
        normalized_focus = [
            normalize_lock_path(p, self.workspace_root)
            for p in (focus_paths or [])
            if p.strip()
        ]
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT INTO agent_hub_agents (agent_name, working_dir, branch, summary, focus_paths_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(agent_name) DO UPDATE SET
                    working_dir = excluded.working_dir,
                    branch = excluded.branch,
                    summary = excluded.summary,
                    focus_paths_json = excluded.focus_paths_json,
                    updated_at = excluded.updated_at
                """,
                (
                    agent_name,
                    working_dir,
                    branch,
                    summary,
                    json.dumps(normalized_focus, ensure_ascii=False),
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM agent_hub_agents WHERE agent_name = ?", (agent_name,)
            ).fetchone()
        return self._row_to_agent(row)

    # --- Tasks ---

    def create_task(
        self,
        *,
        created_by: str,
        title: str,
        description: str,
        mode: str = "implement",
        assignee: str = "",
        repo: str = "",
        allowed_paths: list[str] | None = None,
        priority: str = "normal",
    ) -> dict[str, Any]:
        if mode not in VALID_TASK_MODES:
            raise ValueError(f"mode는 {VALID_TASK_MODES} 중 하나여야 합니다.")
        if priority not in VALID_PRIORITIES:
            raise ValueError(f"priority는 {VALID_PRIORITIES} 중 하나여야 합니다.")
        if not title.strip():
            raise ValueError("title은 비어 있을 수 없습니다.")
        now = iso_now()
        norm_paths = [
            normalize_lock_path(p, self.workspace_root)
            for p in (allowed_paths or [])
            if p.strip()
        ]
        with self._write_tx() as conn:
            cursor = conn.execute(
                """
                INSERT INTO agent_hub_tasks (
                    title, description, mode, status, priority, repo,
                    allowed_paths_json, created_by, assignee, claimed_by,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?)
                """,
                (
                    title.strip(),
                    description.strip(),
                    mode,
                    TASK_TODO,
                    priority,
                    repo.strip(),
                    json.dumps(norm_paths, ensure_ascii=False),
                    created_by,
                    assignee.strip(),
                    now,
                    now,
                ),
            )
            task_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM agent_hub_tasks WHERE id = ?", (task_id,)).fetchone()
        return self._row_to_task(row)

    def list_tasks(
        self,
        *,
        status: str | None = None,
        assignee: str | None = None,
        mode: str | None = None,
        repo: str | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            if status not in VALID_TASK_STATUSES:
                raise ValueError(f"status는 {VALID_TASK_STATUSES} 중 하나여야 합니다.")
            clauses.append("status = ?")
            params.append(status)
        if assignee:
            clauses.append("(assignee = ? OR claimed_by = ?)")
            params.extend([assignee, assignee])
        if mode:
            if mode not in VALID_TASK_MODES:
                raise ValueError(f"mode는 {VALID_TASK_MODES} 중 하나여야 합니다.")
            clauses.append("mode = ?")
            params.append(mode)
        if repo:
            clauses.append("repo = ?")
            params.append(repo)
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        bounded_limit = max(1, min(int(limit), 100))
        params.append(bounded_limit)
        with self._read_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM agent_hub_tasks {where_sql} ORDER BY updated_at DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
        return [self._row_to_task(r) for r in rows]

    def get_task(self, task_id: int) -> dict[str, Any]:
        with self._read_conn() as conn:
            row = conn.execute("SELECT * FROM agent_hub_tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise ValueError(f"태스크 #{task_id}를 찾을 수 없습니다.")
            msgs = conn.execute(
                "SELECT * FROM agent_hub_messages WHERE task_id = ? ORDER BY id ASC", (task_id,)
            ).fetchall()
            notes = conn.execute(
                "SELECT * FROM agent_hub_notes WHERE task_id = ? ORDER BY updated_at DESC",
                (task_id,),
            ).fetchall()
            locks = conn.execute(
                "SELECT * FROM agent_hub_path_locks WHERE task_id = ? AND expires_at > ? ORDER BY path ASC",
                (task_id, iso_now()),
            ).fetchall()
        return {
            "task": self._row_to_task(row),
            "messages": [self._row_to_message(m) for m in msgs],
            "notes": [self._row_to_note(n) for n in notes],
            "active_locks": [self._row_to_lock(l) for l in locks],
        }

    def claim_task(
        self, task_id: int, agent_name: str, note: str = ""
    ) -> dict[str, Any]:
        now = iso_now()
        with self._write_tx() as conn:
            row = conn.execute("SELECT * FROM agent_hub_tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise ValueError(f"태스크 #{task_id}를 찾을 수 없습니다.")
            if row["status"] in CLOSED_TASK_STATUSES:
                raise ValueError(
                    f"태스크 #{task_id}는 이미 '{row['status']}' 상태입니다."
                )
            if (
                row["status"] == TASK_IN_PROGRESS
                and row["claimed_by"]
                and row["claimed_by"] != agent_name
            ):
                raise ValueError(
                    f"태스크 #{task_id}는 이미 '{row['claimed_by']}'가 진행 중입니다."
                )
            conn.execute(
                """
                UPDATE agent_hub_tasks
                SET status = ?,
                    claimed_by = ?,
                    assignee = CASE WHEN assignee = '' THEN ? ELSE assignee END,
                    updated_at = ?
                WHERE id = ?
                """,
                (TASK_IN_PROGRESS, agent_name, agent_name, now, task_id),
            )
            if note.strip():
                conn.execute(
                    """
                    INSERT INTO agent_hub_messages (
                        task_id, from_agent, to_agent, kind, subject, body, refs_json, created_at
                    ) VALUES (?, ?, 'all', 'info', ?, ?, '[]', ?)
                    """,
                    (task_id, agent_name, f"태스크 #{task_id} 착수", format_system_message(agent_name, "all", note, related=f"task:{task_id}"), now),
                )
            updated = conn.execute(
                "SELECT * FROM agent_hub_tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return self._row_to_task(updated)

    def update_task(
        self,
        task_id: int,
        agent_name: str,
        *,
        status: str | None = None,
        result_summary: str | None = None,
        handoff_to: str | None = None,
        changed_files: list[str] | None = None,
        verification: str | None = None,
    ) -> dict[str, Any]:
        if status is not None and status not in VALID_TASK_STATUSES:
            raise ValueError(f"status는 {VALID_TASK_STATUSES} 중 하나여야 합니다.")
        now = iso_now()
        with self._write_tx() as conn:
            row = conn.execute("SELECT * FROM agent_hub_tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise ValueError(f"태스크 #{task_id}를 찾을 수 없습니다.")
            current_claimed_by = (row["claimed_by"] or "").strip()
            current_status = row["status"]
            if current_claimed_by and current_claimed_by != agent_name:
                raise ValueError(
                    f"태스크 #{task_id}는 현재 '{current_claimed_by}'가 선점 중이므로 "
                    f"'{agent_name}'가 수정할 수 없습니다. 핸드오프 이후에 진행하세요."
                )
            if current_status in CLOSED_TASK_STATUSES and status != TASK_TODO:
                raise ValueError(
                    f"태스크 #{task_id}는 이미 '{current_status}' 상태입니다. "
                    "다시 작업하려면 status='todo'로 명시적으로 재오픈하세요."
                )
            new_status = status if status is not None else row["status"]
            new_summary = (
                result_summary.strip()
                if result_summary is not None
                else row["result_summary"]
            )
            new_assignee = (
                handoff_to.strip()
                if handoff_to is not None and handoff_to.strip()
                else row["assignee"]
            )
            new_claimed = (
                ""
                if (handoff_to and handoff_to.strip() != agent_name)
                or new_status in CLAIM_RELEASE_STATUSES
                else row["claimed_by"]
            )
            existing_files = json.loads(row["changed_files_json"])
            if changed_files is not None:
                merged_files = sorted(
                    {
                        *existing_files,
                        *(
                            normalize_lock_path(p, self.workspace_root)
                            for p in changed_files
                            if p.strip()
                        ),
                    }
                )
            else:
                merged_files = existing_files
            new_verification = (
                verification.strip()
                if verification is not None
                else row["verification"]
            )

            conn.execute(
                """
                UPDATE agent_hub_tasks
                SET status = ?,
                    assignee = ?,
                    claimed_by = ?,
                    result_summary = ?,
                    changed_files_json = ?,
                    verification = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    new_status,
                    new_assignee,
                    new_claimed,
                    new_summary,
                    json.dumps(merged_files, ensure_ascii=False),
                    new_verification,
                    now,
                    task_id,
                ),
            )

            handoff_message = None
            if handoff_to and handoff_to.strip():
                body_parts = [f"상태: {new_status}"]
                if new_summary:
                    body_parts.append(f"요약: {new_summary}")
                if new_verification:
                    body_parts.append(f"검증: {new_verification}")
                cursor = conn.execute(
                    """
                    INSERT INTO agent_hub_messages (
                        task_id, from_agent, to_agent, kind, subject, body, refs_json, created_at
                    ) VALUES (?, ?, ?, 'handoff', ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        agent_name,
                        handoff_to.strip(),
                        f"[핸드오프] #{task_id} {row['title']}",
                        format_system_message(agent_name, handoff_to.strip(), "\n".join(body_parts), related=f"task:{task_id}"),
                        json.dumps(merged_files, ensure_ascii=False),
                        now,
                    ),
                )
                msg_row = conn.execute(
                    "SELECT * FROM agent_hub_messages WHERE id = ?", (cursor.lastrowid,)
                ).fetchone()
                handoff_message = self._row_to_message(msg_row)

            if new_status in CLOSED_TASK_STATUSES:
                conn.execute(
                    "DELETE FROM agent_hub_path_locks WHERE task_id = ? AND owner_agent = ?",
                    (task_id, agent_name),
                )

            updated = conn.execute(
                "SELECT * FROM agent_hub_tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return {
            "task": self._row_to_task(updated),
            "handoff_message": handoff_message,
        }

    # --- Messages ---

    def post_message(
        self,
        *,
        from_agent: str,
        to_agent: str,
        body: str,
        kind: str = "info",
        subject: str = "",
        task_id: int | None = None,
        refs: list[str] | None = None,
        peer_session_id: str = "",
        request_id: str = "",
    ) -> dict[str, Any]:
        if kind not in VALID_MESSAGE_KINDS:
            raise ValueError(f"kind는 {VALID_MESSAGE_KINDS} 중 하나여야 합니다.")
        validate_message_body(body)
        if request_id and not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}", request_id):
            raise ValueError("요청 ID 형식 오류")
        digest = hashlib.sha256(json.dumps([to_agent, body, kind, subject, task_id, refs, peer_session_id], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        now = iso_now()
        with self._write_tx() as conn:
            if request_id:
                existing = conn.execute("SELECT digest, message_id FROM agent_hub_message_requests WHERE sender=? AND request_id=?", (from_agent, request_id)).fetchone()
                if existing:
                    if existing['digest'] != digest:
                        raise ValueError("같은 요청 ID에 다른 메시지가 전달되었습니다.")
                    return self._row_to_message(conn.execute("SELECT * FROM agent_hub_messages WHERE id=?", (existing['message_id'],)).fetchone())
            if task_id is not None:
                exists = conn.execute(
                    "SELECT 1 FROM agent_hub_tasks WHERE id = ?", (task_id,)
                ).fetchone()
                if exists is None:
                    raise ValueError(f"태스크 #{task_id}를 찾을 수 없습니다.")
            cursor = conn.execute(
                """
                INSERT INTO agent_hub_messages (
                    task_id, from_agent, to_agent, kind, subject, body,
                    refs_json, peer_session_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    from_agent,
                    to_agent.strip(),
                    kind,
                    subject.strip(),
                    body.strip(),
                    json.dumps(refs or [], ensure_ascii=False),
                    peer_session_id.strip(),
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM agent_hub_messages WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            if request_id:
                conn.execute("INSERT INTO agent_hub_message_requests(sender,request_id,digest,message_id) VALUES(?,?,?,?)", (from_agent, request_id, digest, cursor.lastrowid))
        return self._row_to_message(row)

    def read_messages(
        self,
        *,
        agent_name: str,
        only_unread: bool = True,
        include_sent: bool = False,
        task_id: int | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if include_sent:
            clauses.append("(to_agent IN (?, 'all') OR from_agent = ?)")
            params.extend([agent_name, agent_name])
        else:
            clauses.append("to_agent IN (?, 'all')")
            params.append(agent_name)
        if only_unread:
            clauses.append("read_at IS NULL")
            clauses.append("from_agent != ?")
            params.append(agent_name)
        if task_id is not None:
            clauses.append("task_id = ?")
            params.append(task_id)
        where_sql = "WHERE " + " AND ".join(clauses)
        bounded_limit = max(1, min(int(limit), 100))
        params.append(bounded_limit)
        with self._read_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM agent_hub_messages {where_sql} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        return [self._row_to_message(r) for r in reversed(rows)]

    def ack_messages(self, message_ids: list[int], agent_name: str) -> dict[str, Any]:
        if not message_ids:
            return {"acknowledged_ids": [], "count": 0}
        now = iso_now()
        clean_ids = sorted({int(mid) for mid in message_ids})
        placeholders = ",".join("?" for _ in clean_ids)
        with self._write_tx() as conn:
            conn.execute(
                f"""
                UPDATE agent_hub_messages
                SET read_at = COALESCE(read_at, ?)
                WHERE id IN ({placeholders})
                  AND (to_agent = ? OR to_agent = 'all')
                """,
                [now, *clean_ids, agent_name],
            )
            rows = conn.execute(
                f"SELECT id FROM agent_hub_messages WHERE id IN ({placeholders}) AND read_at IS NOT NULL",
                clean_ids,
            ).fetchall()
        acked = [r["id"] for r in rows]
        return {"acknowledged_ids": acked, "count": len(acked)}

    # --- Notes (Shared Memory / Decisions) ---

    def save_note(
        self,
        *,
        key: str,
        title: str,
        content: str,
        updated_by: str,
        tags: list[str] | None = None,
        task_id: int | None = None,
    ) -> dict[str, Any]:
        clean_key = key.strip()
        if not clean_key:
            raise ValueError("key는 비어 있을 수 없습니다.")
        if not title.strip() or not content.strip():
            raise ValueError("title과 content는 비어 있을 수 없습니다.")
        now = iso_now()
        clean_tags = sorted({t.strip() for t in (tags or []) if t.strip()})
        with self._write_tx() as conn:
            if task_id is not None:
                exists = conn.execute(
                    "SELECT 1 FROM agent_hub_tasks WHERE id = ?", (task_id,)
                ).fetchone()
                if exists is None:
                    raise ValueError(f"태스크 #{task_id}를 찾을 수 없습니다.")
            conn.execute(
                """
                INSERT INTO agent_hub_notes (
                    note_key, title, content, tags_json, task_id,
                    updated_by, version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(note_key) DO UPDATE SET
                    title = excluded.title,
                    content = excluded.content,
                    tags_json = excluded.tags_json,
                    task_id = COALESCE(excluded.task_id, agent_hub_notes.task_id),
                    updated_by = excluded.updated_by,
                    version = agent_hub_notes.version + 1,
                    updated_at = excluded.updated_at
                """,
                (
                    clean_key,
                    title.strip(),
                    content.strip(),
                    json.dumps(clean_tags, ensure_ascii=False),
                    task_id,
                    updated_by,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM agent_hub_notes WHERE note_key = ?", (clean_key,)
            ).fetchone()
        return self._row_to_note(row)

    def get_note(self, key: str) -> dict[str, Any]:
        with self._read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM agent_hub_notes WHERE note_key = ?", (key.strip(),)
            ).fetchone()
        if row is None:
            raise ValueError(f"노트 '{key}'를 찾을 수 없습니다.")
        return self._row_to_note(row)

    def list_notes(
        self,
        *,
        query: str | None = None,
        tag: str | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if query and query.strip():
            like = f"%{query.strip()}%"
            clauses.append("(note_key LIKE ? OR title LIKE ? OR content LIKE ?)")
            params.extend([like, like, like])
        if tag and tag.strip():
            clauses.append("tags_json LIKE ?")
            params.append(f'%"{tag.strip()}"%')
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        bounded_limit = max(1, min(int(limit), 100))
        params.append(bounded_limit)
        with self._read_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM agent_hub_notes {where_sql} ORDER BY updated_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [
            {
                "key": r["note_key"],
                "title": r["title"],
                "tags": json.loads(r["tags_json"]),
                "task_id": r["task_id"],
                "updated_by": r["updated_by"],
                "version": r["version"],
                "updated_at": r["updated_at"],
                "preview": r["content"][:200],
            }
            for r in rows
        ]

    # --- Path Locks ---

    def find_lock_conflicts(
        self, paths: list[str], *, requester: str
    ) -> list[dict[str, Any]]:
        normalized = [
            normalize_lock_path(p, self.workspace_root) for p in paths if p.strip()
        ]
        if not normalized:
            return []
        with self._read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_hub_path_locks WHERE expires_at > ?", (iso_now(),)
            ).fetchall()
        conflicts: list[dict[str, Any]] = []
        for row in rows:
            if row["owner_agent"] == requester:
                continue
            for req in normalized:
                if paths_overlap(req, row["path"]):
                    conflicts.append(
                        {
                            "requested_path": req,
                            "locked_path": row["path"],
                            "owner_agent": row["owner_agent"],
                            "task_id": row["task_id"],
                            "reason": row["reason"],
                            "expires_at": row["expires_at"],
                        }
                    )
        return conflicts

    def lock_paths(
        self,
        *,
        owner_agent: str,
        paths: list[str],
        reason: str,
        task_id: int | None = None,
        ttl_minutes: int = 30,
    ) -> dict[str, Any]:
        normalized = sorted(
            {normalize_lock_path(p, self.workspace_root) for p in paths if p.strip()}
        )
        if not normalized:
            raise ValueError("최소 하나 이상의 경로를 지정해야 합니다.")
        if not reason.strip():
            raise ValueError("잠금 사유(reason)를 입력하세요.")
        bounded_ttl = max(1, min(int(ttl_minutes), 240))
        now_dt = utc_now()
        now = now_dt.isoformat(timespec="seconds")
        expires = (now_dt + timedelta(minutes=bounded_ttl)).isoformat(timespec="seconds")

        with self._write_tx() as conn:
            self._purge_expired_locks(conn)
            existing = conn.execute("SELECT * FROM agent_hub_path_locks").fetchall()
            conflicts: list[dict[str, Any]] = []
            for row in existing:
                if row["owner_agent"] == owner_agent:
                    continue
                for req in normalized:
                    if paths_overlap(req, row["path"]):
                        conflicts.append(
                            {
                                "requested_path": req,
                                "locked_path": row["path"],
                                "owner_agent": row["owner_agent"],
                                "task_id": row["task_id"],
                                "reason": row["reason"],
                                "expires_at": row["expires_at"],
                            }
                        )
            if conflicts:
                return {
                    "acquired": False,
                    "conflicts": conflicts,
                    "locks": [],
                }
            for p in normalized:
                conn.execute(
                    """
                    INSERT INTO agent_hub_path_locks (path, owner_agent, task_id, reason, created_at, expires_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(path) DO UPDATE SET
                        owner_agent = excluded.owner_agent,
                        task_id = excluded.task_id,
                        reason = excluded.reason,
                        expires_at = excluded.expires_at
                    """,
                    (p, owner_agent, task_id, reason.strip(), now, expires),
                )
            placeholders = ",".join("?" for _ in normalized)
            rows = conn.execute(
                f"SELECT * FROM agent_hub_path_locks WHERE path IN ({placeholders}) ORDER BY path ASC",
                normalized,
            ).fetchall()
        return {
            "acquired": True,
            "conflicts": [],
            "locks": [self._row_to_lock(r) for r in rows],
        }

    def unlock_paths(
        self,
        *,
        owner_agent: str,
        paths: list[str] | None = None,
        task_id: int | None = None,
    ) -> dict[str, Any]:
        with self._write_tx() as conn:
            self._purge_expired_locks(conn)
            if paths:
                normalized = sorted(
                    {
                        normalize_lock_path(p, self.workspace_root)
                        for p in paths
                        if p.strip()
                    }
                )
                placeholders = ",".join("?" for _ in normalized)
                cursor = conn.execute(
                    f"DELETE FROM agent_hub_path_locks WHERE owner_agent = ? AND path IN ({placeholders})",
                    [owner_agent, *normalized],
                )
            elif task_id is not None:
                cursor = conn.execute(
                    "DELETE FROM agent_hub_path_locks WHERE owner_agent = ? AND task_id = ?",
                    (owner_agent, task_id),
                )
            else:
                cursor = conn.execute(
                    "DELETE FROM agent_hub_path_locks WHERE owner_agent = ?",
                    (owner_agent,),
                )
            removed = cursor.rowcount
        return {"released_count": removed}

    def list_locks(self, include_expired: bool = False) -> list[dict[str, Any]]:
        with self._read_conn() as conn:
            if include_expired:
                rows = conn.execute(
                    "SELECT * FROM agent_hub_path_locks ORDER BY expires_at DESC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM agent_hub_path_locks WHERE expires_at > ? ORDER BY path ASC",
                    (iso_now(),),
                ).fetchall()
        return [self._row_to_lock(r) for r in rows]

    # --- Hub Overview ---

    def status_summary(self, agent_name: str, repo: str | None = None) -> dict[str, Any]:
        now = iso_now()
        with self._read_conn() as conn:
            agents = [
                self._row_to_agent(r)
                for r in conn.execute(
                    "SELECT * FROM agent_hub_agents ORDER BY updated_at DESC"
                ).fetchall()
            ]
            if repo:
                active_tasks = [
                    self._row_to_task(r)
                    for r in conn.execute(
                        """
                        SELECT * FROM agent_hub_tasks
                        WHERE status IN (?, ?, ?, ?)
                          AND repo = ?
                        ORDER BY updated_at DESC LIMIT 20
                        """,
                        (*ACTIVE_TASK_STATUSES, repo),
                    ).fetchall()
                ]
            else:
                active_tasks = [
                    self._row_to_task(r)
                    for r in conn.execute(
                        """
                        SELECT * FROM agent_hub_tasks
                        WHERE status IN (?, ?, ?, ?)
                        ORDER BY updated_at DESC LIMIT 20
                        """,
                        ACTIVE_TASK_STATUSES,
                    ).fetchall()
                ]
            unread_count = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM agent_hub_messages
                WHERE to_agent IN (?, 'all')
                  AND from_agent != ?
                  AND read_at IS NULL
                """,
                (agent_name, agent_name),
            ).fetchone()["cnt"]
            active_locks = [
                self._row_to_lock(r)
                for r in conn.execute(
                    "SELECT * FROM agent_hub_path_locks WHERE expires_at > ? ORDER BY path ASC",
                    (now,),
                ).fetchall()
            ]
            recent_notes = [
                {
                    "key": r["note_key"],
                    "title": r["title"],
                    "tags": json.loads(r["tags_json"]),
                    "updated_by": r["updated_by"],
                    "version": r["version"],
                    "updated_at": r["updated_at"],
                }
                for r in conn.execute(
                    "SELECT * FROM agent_hub_notes ORDER BY updated_at DESC LIMIT 10"
                ).fetchall()
            ]
        return {
            "current_agent": agent_name,
            "agents": agents,
            "active_tasks": active_tasks,
            "unread_message_count": unread_count,
            "active_locks": active_locks,
            "recent_notes": recent_notes,
        }
