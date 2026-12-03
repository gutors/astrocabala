"""Persistência local de atendimentos, mapas, revisões e PDFs imutáveis."""

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class RevisionConflict(Exception):
    pass


class Storage:
    def __init__(self, path):
        self.path = Path(path)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS appointments (
                    id INTEGER PRIMARY KEY, data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS charts (
                    id INTEGER PRIMARY KEY, appointment_id INTEGER NOT NULL REFERENCES appointments(id),
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS revisions (
                    id INTEGER PRIMARY KEY, chart_id INTEGER NOT NULL REFERENCES charts(id),
                    number INTEGER NOT NULL, data TEXT NOT NULL, UNIQUE(chart_id, number)
                );
                CREATE TABLE IF NOT EXISTS exports (
                    id INTEGER PRIMARY KEY, revision_id INTEGER NOT NULL REFERENCES revisions(id),
                    template_version TEXT NOT NULL, pdf BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS astrocartography_drafts (
                    id INTEGER PRIMARY KEY, chart_id INTEGER NOT NULL REFERENCES charts(id),
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS astrocartography_exports (
                    id INTEGER PRIMARY KEY, draft_id INTEGER NOT NULL REFERENCES astrocartography_drafts(id),
                    template_version TEXT NOT NULL, pdf BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS astrocartography_shares (
                    id INTEGER PRIMARY KEY,
                    chart_id INTEGER NOT NULL UNIQUE REFERENCES charts(id),
                    draft_id INTEGER NOT NULL REFERENCES astrocartography_drafts(id),
                    token TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
            """)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _json(data):
        return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True)

    def create_appointment(self, data):
        with self._connect() as db:
            return db.execute("INSERT INTO appointments(data) VALUES (?)", (self._json(data),)).lastrowid

    def save_chart(self, appointment_id, chart):
        with self._connect() as db:
            return db.execute("INSERT INTO charts(appointment_id, data) VALUES (?, ?)", (appointment_id, self._json(chart))).lastrowid

    def save_recalculated_chart(self, chart_id, chart):
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT appointment_id FROM charts WHERE id = ?', (chart_id,)).fetchone()
            if row is None:
                raise KeyError(chart_id)
            new_id = db.execute('INSERT INTO charts(appointment_id, data) VALUES (?, ?)',
                                (row[0], self._json(chart))).lastrowid
            revision = db.execute('SELECT data FROM revisions WHERE chart_id = ? ORDER BY number DESC LIMIT 1',
                                  (chart_id,)).fetchone()
            if revision:
                db.execute('INSERT INTO revisions(chart_id, number, data) VALUES (?, 1, ?)', (new_id, revision[0]))
            return new_id

    def get_appointment(self, appointment_id):
        with self._connect() as db:
            row = db.execute('SELECT data FROM appointments WHERE id = ?', (appointment_id,)).fetchone()
        if row is None:
            raise KeyError(appointment_id)
        return json.loads(row[0])

    def get_chart(self, chart_id):
        with self._connect() as db:
            row = db.execute('SELECT appointment_id, data FROM charts WHERE id = ?', (chart_id,)).fetchone()
        if row is None:
            raise KeyError(chart_id)
        chart = json.loads(row[1])
        if chart.get('uncertainty'):
            for name in ('north_node', 'south_node'):
                point = chart.get('points', {}).get(name)
                if point:
                    point['sign'] = None
            warning = ('Nodo Norte e Nodo Sul pendentes em horários incertos; os signos e extremos exibidos '
                       'são amostrados e podem não cobrir todas as posições. Revise eventuais textos de Tikun anteriores.')
            if warning not in chart.setdefault('warnings', []):
                chart['warnings'].append(warning)
        return {'id': chart_id, 'appointment_id': row[0], 'data': chart}

    def latest_revision(self, chart_id):
        with self._connect() as db:
            row = db.execute('SELECT id FROM revisions WHERE chart_id = ? ORDER BY number DESC LIMIT 1', (chart_id,)).fetchone()
        return self.get_revision(row[0]) if row else None

    def list_appointments(self):
        with self._connect() as db:
            rows = db.execute('''SELECT appointments.id, appointments.data, MAX(charts.id)
                FROM appointments LEFT JOIN charts ON charts.appointment_id = appointments.id
                GROUP BY appointments.id ORDER BY appointments.id DESC''').fetchall()
        return [{'id': row[0], 'data': json.loads(row[1]), 'latest_chart_id': row[2]} for row in rows]

    def list_exports(self, appointment_id):
        with self._connect() as db:
            rows = db.execute('''SELECT exports.id, revisions.number, exports.template_version
                FROM exports JOIN revisions ON revisions.id = exports.revision_id
                JOIN charts ON charts.id = revisions.chart_id
                WHERE charts.appointment_id = ? ORDER BY exports.id DESC''', (appointment_id,)).fetchall()
        return [{'id': row[0], 'revision': row[1], 'template_version': row[2]} for row in rows]

    def save_revision(self, chart_id, data, expected_number):
        payload = self._json(data)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT COALESCE(MAX(number), 0) FROM revisions WHERE chart_id = ?", (chart_id,)).fetchone()[0]
            if current != expected_number:
                raise RevisionConflict(f"Revisão esperada {expected_number}; atual {current}")
            cursor = db.execute("INSERT INTO revisions(chart_id, number, data) VALUES (?, ?, ?)", (chart_id, current + 1, payload))
            return cursor.lastrowid, current + 1

    def get_revision(self, revision_id):
        with self._connect() as db:
            row = db.execute("SELECT chart_id, number, data FROM revisions WHERE id = ?", (revision_id,)).fetchone()
        if row is None:
            raise KeyError(revision_id)
        return {"id": revision_id, "chart_id": row[0], "number": row[1], "data": json.loads(row[2])}

    def save_export(self, revision_id, template_version, pdf):
        if not template_version or not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF-"):
            raise ValueError("PDF e versão do modelo são obrigatórios")
        with self._connect() as db:
            return db.execute("INSERT INTO exports(revision_id, template_version, pdf) VALUES (?, ?, ?)", (revision_id, template_version, pdf)).lastrowid

    def get_export(self, export_id):
        with self._connect() as db:
            row = db.execute("SELECT revision_id, template_version, pdf FROM exports WHERE id = ?", (export_id,)).fetchone()
        if row is None:
            raise KeyError(export_id)
        return {"id": export_id, "revision_id": row[0], "template_version": row[1], "pdf": row[2]}

    def save_astrocartography_draft(self, chart_id, data):
        payload = self._json(data)
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO astrocartography_drafts(chart_id, data) VALUES (?, ?)",
                (chart_id, payload),
            )
            return cursor.lastrowid

    def get_astrocartography_draft(self, draft_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT chart_id, data FROM astrocartography_drafts WHERE id = ?",
                (draft_id,),
            ).fetchone()
        if row is None:
            raise KeyError(draft_id)
        return {"id": draft_id, "chart_id": row[0], "data": json.loads(row[1])}

    def latest_astrocartography_draft(self, chart_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT id FROM astrocartography_drafts WHERE chart_id = ? ORDER BY id DESC LIMIT 1",
                (chart_id,),
            ).fetchone()
        return self.get_astrocartography_draft(row[0]) if row else None

    def save_astrocartography_export(self, draft_id, template_version, pdf):
        if not template_version or not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF-"):
            raise ValueError("PDF e versão do modelo são obrigatórios")
        with self._connect() as db:
            return db.execute(
                "INSERT INTO astrocartography_exports(draft_id, template_version, pdf) VALUES (?, ?, ?)",
                (draft_id, template_version, pdf),
            ).lastrowid

    def get_astrocartography_export(self, export_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT draft_id, template_version, pdf FROM astrocartography_exports WHERE id = ?",
                (export_id,),
            ).fetchone()
        if row is None:
            raise KeyError(export_id)
        return {"id": export_id, "draft_id": row[0], "template_version": row[1], "pdf": row[2]}

    def list_astrocartography_exports(self, appointment_id):
        with self._connect() as db:
            rows = db.execute(
                """SELECT astrocartography_exports.id, astrocartography_exports.draft_id,
                          astrocartography_exports.template_version, astrocartography_drafts.data
                   FROM astrocartography_exports
                   JOIN astrocartography_drafts ON astrocartography_drafts.id = astrocartography_exports.draft_id
                   JOIN charts ON charts.id = astrocartography_drafts.chart_id
                   WHERE charts.appointment_id = ?
                   ORDER BY astrocartography_exports.id DESC""",
                (appointment_id,),
            ).fetchall()
        results = []
        for row in rows:
            draft_data = json.loads(row[3])
            results.append({
                "id": row[0],
                "draft_id": row[1],
                "template_version": row[2],
                "method": draft_data.get("method", "in_mundo"),
                "region": draft_data.get("region", "south_america"),
                "regions": (
                    draft_data["regions"]
                    if "regions" in draft_data
                    else [draft_data.get("region", "south_america")]
                ),
            })
        return results

    def upsert_astrocartography_share(self, chart_id, draft_id):
        """Cria ou atualiza o link exclusivo da Visão do Cliente para um mapa."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id, token, created_at FROM astrocartography_shares WHERE chart_id = ?",
                (chart_id,),
            ).fetchone()
            if existing:
                db.execute(
                    "UPDATE astrocartography_shares SET draft_id = ?, updated_at = ? WHERE id = ?",
                    (draft_id, now, existing[0]),
                )
                return {
                    "id": existing[0],
                    "chart_id": chart_id,
                    "draft_id": draft_id,
                    "token": existing[1],
                    "created_at": existing[2],
                    "updated_at": now,
                }
            token = secrets.token_urlsafe(24)
            cursor = db.execute(
                """INSERT INTO astrocartography_shares(chart_id, draft_id, token, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (chart_id, draft_id, token, now, now),
            )
            return {
                "id": cursor.lastrowid,
                "chart_id": chart_id,
                "draft_id": draft_id,
                "token": token,
                "created_at": now,
                "updated_at": now,
            }

    def get_astrocartography_share_for_chart(self, chart_id):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, chart_id, draft_id, token, created_at, updated_at
                   FROM astrocartography_shares WHERE chart_id = ?""",
                (chart_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "id": row[0],
            "chart_id": row[1],
            "draft_id": row[2],
            "token": row[3],
            "created_at": row[4],
            "updated_at": row[5],
        }

    def get_astrocartography_share_by_token(self, token):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, chart_id, draft_id, token, created_at, updated_at
                   FROM astrocartography_shares WHERE token = ?""",
                (token,),
            ).fetchone()
        if row is None:
            raise KeyError(token)
        return {
            "id": row[0],
            "chart_id": row[1],
            "draft_id": row[2],
            "token": row[3],
            "created_at": row[4],
            "updated_at": row[5],
        }
