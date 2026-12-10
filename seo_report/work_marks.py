"""Đánh dấu Đang làm / Đã làm cho các việc ở tab "Việc nên làm" dạng kiểm tra (Technical Audit, AI Readiness,
Google AI, Backlink, Traffic từ AI). Khác opp_actions (Content: đo click 28 ngày trước / sau): ở đây việc được kiểm
lại bằng lần quét / cập nhật số tiếp theo. Việc đã làm mà lần cập nhật sau ngày đánh dấu vẫn thấy vấn đề: "vẫn còn"."""
import sqlite3
from datetime import date

STATUSES = {"doing": "Đang làm", "done": "Đã làm"}

SCHEMA = """CREATE TABLE IF NOT EXISTS work_marks (
    site TEXT NOT NULL, kind TEXT NOT NULL, okey TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL, at TEXT NOT NULL, by_user TEXT,
    PRIMARY KEY (site, kind, okey))"""


def ensure(con: sqlite3.Connection) -> None:
    con.execute(SCHEMA)


def marks(con: sqlite3.Connection, site: str, kind: str) -> dict[str, dict]:
    """{okey: {"status", "at" (date), "by"}} của một loại việc."""
    ensure(con)
    return {k: {"status": st, "at": date.fromisoformat(at), "by": by} for k, st, at, by in con.execute(
        "SELECT okey, status, at, by_user FROM work_marks WHERE site = ? AND kind = ?", (site, kind))}


def set_mark(con: sqlite3.Connection, site: str, kind: str, okey: str, title: str, status: str | None, user: str,
             today: date) -> None:
    """status None: bỏ đánh dấu. Ngày đánh dấu đổi mỗi lần đổi trạng thái."""
    ensure(con)
    if status is None:
        con.execute("DELETE FROM work_marks WHERE site = ? AND kind = ? AND okey = ?", (site, kind, okey))
    else:
        if status not in STATUSES:
            raise ValueError(status)
        con.execute("""INSERT INTO work_marks (site, kind, okey, title, status, at, by_user) VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT (site, kind, okey) DO UPDATE SET status = excluded.status, at = excluded.at,
                         by_user = excluded.by_user, title = excluded.title""",
                    (site, kind, okey, title or "", status, today.isoformat(), str(user)))
    con.commit()


def still_there(m: dict | None, data_at: date | None) -> bool:
    """Đã làm nhưng lần quét / cập nhật số sau ngày đánh dấu vẫn thấy vấn đề."""
    return bool(m and m["status"] == "done" and data_at and data_at > m["at"])
