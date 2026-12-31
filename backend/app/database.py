import hashlib
import json
import sqlite3
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import DATABASE_URL


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _compute_sha256(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _days_left(closing_date_str: str) -> int:
    try:
        target = date.fromisoformat(closing_date_str)
        return max(0, (target - date.today()).days)
    except ValueError:
        return 0


class Repository:
    """Dual-ready repository: SQLite for zero-setup dev/tests, PostgreSQL for production."""

    def __init__(self, database_url: str = DATABASE_URL) -> None:
        self.database_url = database_url
        self.is_postgres = database_url.startswith(("postgres://", "postgresql://"))
        if not self.is_postgres:
            if database_url == "sqlite:///:memory:":
                self.sqlite_path = ":memory:"
            else:
                self.sqlite_path = database_url.removeprefix("sqlite:///")
            self._conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._init_sqlite_schema()
        else:
            import psycopg  # type: ignore
            from psycopg.rows import dict_row  # type: ignore

            self._pg_module = psycopg
            self._pg_dict_row = dict_row
            self._ensure_postgres_schema()

    def _pg_connect(self):
        return self._pg_module.connect(self.database_url, row_factory=self._pg_dict_row)

    def _ensure_postgres_schema(self) -> None:
        schema_file = Path(__file__).resolve().parent.parent / "db" / "schema.sql"
        if schema_file.exists():
            sql = schema_file.read_text(encoding="utf-8")
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql)
                conn.commit()

    def _init_sqlite_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS vacancies (
                id TEXT PRIMARY KEY,
                slug TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                organization TEXT NOT NULL,
                sector TEXT NOT NULL,
                sub_sector TEXT NOT NULL,
                state TEXT NOT NULL,
                qualification TEXT NOT NULL,
                industry TEXT NOT NULL,
                vacancies_count INTEGER NOT NULL,
                salary_range TEXT NOT NULL,
                published_date TEXT NOT NULL,
                closing_date TEXT NOT NULL,
                trending INTEGER NOT NULL DEFAULT 0,
                featured INTEGER NOT NULL DEFAULT 0,
                summary TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]',
                official_portal_name TEXT NOT NULL,
                official_portal_domain TEXT NOT NULL,
                notification_ref TEXT NOT NULL,
                notification_url TEXT NOT NULL,
                apply_url TEXT NOT NULL,
                source_sha256 TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'VERIFIED',
                last_verified_at TEXT NOT NULL,
                current_version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS corrigenda (
                id TEXT PRIMARY KEY,
                vacancy_id TEXT NOT NULL REFERENCES vacancies(id) ON DELETE CASCADE,
                version_number INTEGER NOT NULL,
                version_label TEXT NOT NULL,
                change_type TEXT NOT NULL,
                issued_date TEXT NOT NULL,
                previous_value TEXT NOT NULL,
                revised_value TEXT NOT NULL,
                summary TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                source_url TEXT NOT NULL,
                source_sha256 TEXT NOT NULL,
                diff_payload TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                UNIQUE (vacancy_id, version_number)
            );

            CREATE TABLE IF NOT EXISTS alert_rules (
                id TEXT PRIMARY KEY,
                target_state TEXT NOT NULL,
                qualification TEXT NOT NULL DEFAULT 'ALL',
                allowed_sectors TEXT NOT NULL,
                cadence TEXT NOT NULL,
                corrigendum_priority INTEGER NOT NULL DEFAULT 1,
                delivery_email TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS employment_news_digests (
                id TEXT PRIMARY KEY,
                issue_label TEXT NOT NULL,
                reference_code TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                factual_summary TEXT NOT NULL,
                official_portal_url TEXT NOT NULL,
                vacancy_id TEXT REFERENCES vacancies(id) ON DELETE SET NULL,
                published_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS verification_audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vacancy_id TEXT NOT NULL REFERENCES vacancies(id) ON DELETE CASCADE,
                event_type TEXT NOT NULL,
                checked_url TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                notes TEXT,
                checked_at TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def _hydrate_corrigendum(self, row: dict[str, Any]) -> dict[str, Any]:
        diff = row.get("diff_payload")
        if isinstance(diff, str):
            diff = json.loads(diff)
        return {
            "id": str(row["id"]),
            "vacancy_id": str(row["vacancy_id"]),
            "version_number": int(row["version_number"]),
            "version_label": row["version_label"],
            "change_type": row["change_type"],
            "issued_date": str(row["issued_date"]),
            "previous_value": row["previous_value"],
            "revised_value": row["revised_value"],
            "summary": row["summary"],
            "source_ref": row["source_ref"],
            "source_url": row["source_url"],
            "source_sha256": row["source_sha256"],
            "diff_payload": diff or {},
        }

    def _hydrate_vacancy(self, row: dict[str, Any], corrigenda: list[dict[str, Any]]) -> dict[str, Any]:
        tags = row.get("tags")
        if isinstance(tags, str):
            tags = json.loads(tags)
        return {
            "id": str(row["id"]),
            "slug": row["slug"],
            "title": row["title"],
            "organization": row["organization"],
            "sector": row["sector"],
            "sub_sector": row["sub_sector"],
            "state": row["state"],
            "qualification": row["qualification"],
            "industry": row["industry"],
            "vacancies_count": int(row["vacancies_count"]),
            "salary_range": row["salary_range"],
            "published_date": str(row["published_date"]),
            "closing_date": str(row["closing_date"]),
            "days_left": _days_left(str(row["closing_date"])),
            "trending": bool(row["trending"]),
            "featured": bool(row["featured"]),
            "summary": row["summary"],
            "tags": list(tags or []),
            "official_portal_name": row["official_portal_name"],
            "official_portal_domain": row["official_portal_domain"],
            "notification_ref": row["notification_ref"],
            "notification_url": row["notification_url"],
            "apply_url": row["apply_url"],
            "source_sha256": row["source_sha256"],
            "verification_status": row["verification_status"],
            "last_verified_at": str(row["last_verified_at"]),
            "current_version": int(row["current_version"]),
            "corrigenda": corrigenda,
        }

    def list_vacancies(self) -> list[dict[str, Any]]:
        if not self.is_postgres:
            v_rows = [dict(r) for r in self._conn.execute("SELECT * FROM vacancies ORDER BY published_date DESC").fetchall()]
            c_rows = [dict(r) for r in self._conn.execute("SELECT * FROM corrigenda ORDER BY version_number DESC").fetchall()]
        else:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM vacancies ORDER BY published_date DESC")
                    v_rows = list(cur.fetchall())
                    cur.execute("SELECT * FROM corrigenda ORDER BY version_number DESC")
                    c_rows = list(cur.fetchall())

        by_vid: dict[str, list[dict[str, Any]]] = {}
        for cr in c_rows:
            hydrated = self._hydrate_corrigendum(cr)
            by_vid.setdefault(hydrated["vacancy_id"], []).append(hydrated)

        return [self._hydrate_vacancy(vr, by_vid.get(str(vr["id"]), [])) for vr in v_rows]

    def get_vacancy(self, slug_or_id: str) -> Optional[dict[str, Any]]:
        for v in self.list_vacancies():
            if v["id"] == slug_or_id or v["slug"] == slug_or_id:
                return v
        return None

    def create_vacancy(self, data: dict[str, Any]) -> dict[str, Any]:
        vid = str(uuid.uuid4())
        now = _utc_now_iso()
        sha = data.get("source_sha256") or _compute_sha256(
            f"{data['slug']}|{data['notification_ref']}|{data['notification_url']}|{data['closing_date']}"
        )
        if not self.is_postgres:
            self._conn.execute(
                """
                INSERT INTO vacancies (
                    id, slug, title, organization, sector, sub_sector, state, qualification, industry,
                    vacancies_count, salary_range, published_date, closing_date, trending, featured,
                    summary, tags, official_portal_name, official_portal_domain, notification_ref,
                    notification_url, apply_url, source_sha256, verification_status, last_verified_at,
                    current_version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'VERIFIED', ?, 1, ?, ?)
                """,
                (
                    vid, data["slug"], data["title"], data["organization"], data["sector"], data["sub_sector"],
                    data["state"], data["qualification"], data["industry"], data["vacancies_count"],
                    data["salary_range"], str(data["published_date"]), str(data["closing_date"]),
                    int(bool(data.get("trending", False))), int(bool(data.get("featured", False))),
                    data["summary"], json.dumps(data.get("tags", [])), data["official_portal_name"],
                    data["official_portal_domain"], data["notification_ref"], data["notification_url"],
                    data["apply_url"], sha, now, now, now,
                ),
            )
            self._conn.execute(
                """
                INSERT INTO verification_audit_logs (vacancy_id, event_type, checked_url, content_sha256, notes, checked_at)
                VALUES (?, 'CREATED', ?, ?, ?, ?)
                """,
                (vid, data["notification_url"], sha, "Initial official-source verification recorded", now),
            )
            self._conn.commit()
        else:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO vacancies (
                            id, slug, title, organization, sector, sub_sector, state, qualification, industry,
                            vacancies_count, salary_range, published_date, closing_date, trending, featured,
                            summary, tags, official_portal_name, official_portal_domain, notification_ref,
                            notification_url, apply_url, source_sha256
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                        )
                        """,
                        (
                            vid, data["slug"], data["title"], data["organization"], data["sector"], data["sub_sector"],
                            data["state"], data["qualification"], data["industry"], data["vacancies_count"],
                            data["salary_range"], data["published_date"], data["closing_date"],
                            bool(data.get("trending", False)), bool(data.get("featured", False)),
                            data["summary"], data.get("tags", []), data["official_portal_name"],
                            data["official_portal_domain"], data["notification_ref"], data["notification_url"],
                            data["apply_url"], sha,
                        ),
                    )
                    cur.execute(
                        """
                        INSERT INTO verification_audit_logs (vacancy_id, event_type, checked_url, content_sha256, notes)
                        VALUES (%s, 'CREATED', %s, %s, %s)
                        """,
                        (vid, data["notification_url"], sha, "Initial official-source verification recorded"),
                    )
                conn.commit()
        created = self.get_vacancy(vid)
        assert created is not None
        return created

    def add_corrigendum(self, vacancy_id_or_slug: str, data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        vacancy = self.get_vacancy(vacancy_id_or_slug)
        if not vacancy:
            raise KeyError("Vacancy not found")

        vid = vacancy["id"]
        next_ver = vacancy["current_version"] + 1
        version_label = f"v1.{next_ver - 1} (Corrigendum {next_ver - 1})"
        cid = str(uuid.uuid4())
        now = _utc_now_iso()
        sha = data.get("source_sha256") or _compute_sha256(
            f"{vid}|{next_ver}|{data['source_ref']}|{data['revised_value']}"
        )

        diff_payload: dict[str, Any] = {
            "change_type": data["change_type"],
            "previous": data["previous_value"],
            "revised": data["revised_value"],
        }
        new_closing = str(data["revised_closing_date"]) if data.get("revised_closing_date") else vacancy["closing_date"]
        new_count = int(data["revised_vacancies_count"]) if data.get("revised_vacancies_count") else vacancy["vacancies_count"]
        if data.get("revised_closing_date"):
            diff_payload["closing_date"] = {"from": vacancy["closing_date"], "to": new_closing}
        if data.get("revised_vacancies_count"):
            diff_payload["vacancies_count"] = {"from": vacancy["vacancies_count"], "to": new_count}

        if not self.is_postgres:
            self._conn.execute(
                """
                INSERT INTO corrigenda (
                    id, vacancy_id, version_number, version_label, change_type, issued_date,
                    previous_value, revised_value, summary, source_ref, source_url, source_sha256,
                    diff_payload, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid, vid, next_ver, version_label, data["change_type"], str(data["issued_date"]),
                    data["previous_value"], data["revised_value"], data["summary"], data["source_ref"],
                    data["source_url"], sha, json.dumps(diff_payload), now,
                ),
            )
            self._conn.execute(
                """
                UPDATE vacancies
                SET current_version = ?, closing_date = ?, vacancies_count = ?, last_verified_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (next_ver, new_closing, new_count, now, now, vid),
            )
            self._conn.execute(
                """
                INSERT INTO verification_audit_logs (vacancy_id, event_type, checked_url, content_sha256, notes, checked_at)
                VALUES (?, 'CORRIGENDUM_APPLIED', ?, ?, ?, ?)
                """,
                (vid, data["source_url"], sha, f"Applied {version_label}: {data['change_type']}", now),
            )
            self._conn.commit()
        else:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO corrigenda (
                            id, vacancy_id, version_number, version_label, change_type, issued_date,
                            previous_value, revised_value, summary, source_ref, source_url, source_sha256, diff_payload
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                        """,
                        (
                            cid, vid, next_ver, version_label, data["change_type"], data["issued_date"],
                            data["previous_value"], data["revised_value"], data["summary"], data["source_ref"],
                            data["source_url"], sha, json.dumps(diff_payload),
                        ),
                    )
                    cur.execute(
                        """
                        UPDATE vacancies
                        SET current_version = %s, closing_date = %s, vacancies_count = %s,
                            last_verified_at = NOW(), updated_at = NOW()
                        WHERE id = %s
                        """,
                        (next_ver, new_closing, new_count, vid),
                    )
                    cur.execute(
                        """
                        INSERT INTO verification_audit_logs (vacancy_id, event_type, checked_url, content_sha256, notes)
                        VALUES (%s, 'CORRIGENDUM_APPLIED', %s, %s, %s)
                        """,
                        (vid, data["source_url"], sha, f"Applied {version_label}: {data['change_type']}"),
                    )
                conn.commit()

        updated_vacancy = self.get_vacancy(vid)
        assert updated_vacancy is not None
        created_corr = next(c for c in updated_vacancy["corrigenda"] if c["id"] == cid)
        return created_corr, updated_vacancy

    def list_corrigenda(self) -> list[dict[str, Any]]:
        all_items: list[dict[str, Any]] = []
        for v in self.list_vacancies():
            for c in v["corrigenda"]:
                all_items.append({**c, "vacancy_title": v["title"], "organization": v["organization"], "vacancy_slug": v["slug"]})
        all_items.sort(key=lambda x: (x["issued_date"], x["version_number"]), reverse=True)
        return all_items

    def create_alert_rule(self, data: dict[str, Any]) -> dict[str, Any]:
        rid = str(uuid.uuid4())
        now = _utc_now_iso()
        if not self.is_postgres:
            self._conn.execute(
                """
                INSERT INTO alert_rules (id, target_state, qualification, allowed_sectors, cadence,
                                         corrigendum_priority, delivery_email, active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    rid, data["target_state"], data["qualification"], json.dumps(data["allowed_sectors"]),
                    data["cadence"], int(bool(data["corrigendum_priority"])), data.get("delivery_email"), now,
                ),
            )
            self._conn.commit()
        else:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO alert_rules (id, target_state, qualification, allowed_sectors, cadence,
                                                 corrigendum_priority, delivery_email)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            rid, data["target_state"], data["qualification"], data["allowed_sectors"],
                            data["cadence"], bool(data["corrigendum_priority"]), data.get("delivery_email"),
                        ),
                    )
                conn.commit()
        return {
            "id": rid,
            "target_state": data["target_state"],
            "qualification": data["qualification"],
            "allowed_sectors": list(data["allowed_sectors"]),
            "cadence": data["cadence"],
            "corrigendum_priority": bool(data["corrigendum_priority"]),
            "delivery_email": data.get("delivery_email"),
            "active": True,
            "created_at": now,
        }

    def list_alert_rules(self) -> list[dict[str, Any]]:
        if not self.is_postgres:
            rows = [dict(r) for r in self._conn.execute("SELECT * FROM alert_rules WHERE active = 1 ORDER BY created_at DESC").fetchall()]
        else:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM alert_rules WHERE active = TRUE ORDER BY created_at DESC")
                    rows = list(cur.fetchall())
        out = []
        for r in rows:
            sectors = r["allowed_sectors"]
            if isinstance(sectors, str):
                sectors = json.loads(sectors)
            out.append({
                "id": str(r["id"]),
                "target_state": r["target_state"],
                "qualification": r["qualification"],
                "allowed_sectors": list(sectors),
                "cadence": r["cadence"],
                "corrigendum_priority": bool(r["corrigendum_priority"]),
                "delivery_email": r.get("delivery_email"),
                "active": bool(r["active"]),
                "created_at": str(r["created_at"]),
            })
        return out

    def delete_alert_rule(self, rule_id: str) -> bool:
        if not self.is_postgres:
            cur = self._conn.execute("DELETE FROM alert_rules WHERE id = ?", (rule_id,))
            self._conn.commit()
            return cur.rowcount > 0
        with self._pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM alert_rules WHERE id = %s", (rule_id,))
                deleted = cur.rowcount > 0
            conn.commit()
            return deleted

    def add_employment_news(self, data: dict[str, Any]) -> None:
        eid = str(uuid.uuid4())
        now = _utc_now_iso()
        if not self.is_postgres:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO employment_news_digests
                (id, issue_label, reference_code, title, factual_summary, official_portal_url, vacancy_id, published_date, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid, data["issue_label"], data["reference_code"], data["title"], data["factual_summary"],
                    data["official_portal_url"], data.get("vacancy_id"), str(data["published_date"]), now,
                ),
            )
            self._conn.commit()
        else:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO employment_news_digests
                        (id, issue_label, reference_code, title, factual_summary, official_portal_url, vacancy_id, published_date)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (reference_code) DO NOTHING
                        """,
                        (
                            eid, data["issue_label"], data["reference_code"], data["title"], data["factual_summary"],
                            data["official_portal_url"], data.get("vacancy_id"), data["published_date"],
                        ),
                    )
                conn.commit()

    def list_employment_news(self) -> list[dict[str, Any]]:
        if not self.is_postgres:
            rows = [dict(r) for r in self._conn.execute("SELECT * FROM employment_news_digests ORDER BY published_date DESC").fetchall()]
        else:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM employment_news_digests ORDER BY published_date DESC")
                    rows = list(cur.fetchall())
        return [
            {
                "id": str(r["id"]),
                "issue_label": r["issue_label"],
                "reference_code": r["reference_code"],
                "title": r["title"],
                "factual_summary": r["factual_summary"],
                "official_portal_url": r["official_portal_url"],
                "vacancy_id": str(r["vacancy_id"]) if r.get("vacancy_id") else None,
                "published_date": str(r["published_date"]),
            }
            for r in rows
        ]
