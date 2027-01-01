"""Persistência local de atendimentos, mapas, revisões e PDFs imutáveis."""

import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class RevisionConflict(Exception):
    pass


class SavedPlaceDuplicateError(Exception):
    pass


class SavedPlaceLimitError(Exception):
    pass


MAX_CLIENT_SAVED_PLACES = 30
FREE_POINT_DEDUP_DEG = 0.005

USER_ROLES = ('admin', 'astrologer')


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
                CREATE TABLE IF NOT EXISTS astrocartography_client_saved_places (
                    id INTEGER PRIMARY KEY,
                    share_id INTEGER NOT NULL REFERENCES astrocartography_shares(id) ON DELETE CASCADE,
                    location_id TEXT,
                    name TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    goal_id TEXT NOT NULL DEFAULT '',
                    horizon TEXT NOT NULL DEFAULT 'moradia',
                    created_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_client_saved_share_loc
                    ON astrocartography_client_saved_places(share_id, location_id)
                    WHERE location_id IS NOT NULL;
                CREATE INDEX IF NOT EXISTS idx_client_saved_share_created
                    ON astrocartography_client_saved_places(share_id, id DESC);
                CREATE TABLE IF NOT EXISTS transit_drafts (
                    id INTEGER PRIMARY KEY,
                    chart_id INTEGER NOT NULL REFERENCES charts(id),
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS transit_shares (
                    id INTEGER PRIMARY KEY,
                    chart_id INTEGER NOT NULL UNIQUE REFERENCES charts(id),
                    draft_id INTEGER NOT NULL REFERENCES transit_drafts(id),
                    token TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    name TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL CHECK (role IN ('admin', 'astrologer')),
                    active INTEGER NOT NULL DEFAULT 1,
                    google_sub TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT
                );
                CREATE TABLE IF NOT EXISTS transcription_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_transcription_events_user_created
                    ON transcription_events(user_id, created_at);
                CREATE TABLE IF NOT EXISTS audio_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chart_id INTEGER NOT NULL REFERENCES charts(id) ON DELETE CASCADE,
                    scope TEXT NOT NULL,
                    field_key TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    duration_seconds INTEGER NOT NULL DEFAULT 0,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(chart_id, scope, field_key)
                );
                CREATE INDEX IF NOT EXISTS idx_audio_notes_chart_scope
                    ON audio_notes(chart_id, scope);
                CREATE TABLE IF NOT EXISTS user_branding (
                    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    brand_name TEXT NOT NULL DEFAULT '',
                    astrologer_name TEXT NOT NULL DEFAULT '',
                    astrologer_role TEXT NOT NULL DEFAULT '',
                    contact_email TEXT NOT NULL DEFAULT '',
                    whatsapp TEXT NOT NULL DEFAULT '',
                    instagram TEXT NOT NULL DEFAULT '',
                    website TEXT NOT NULL DEFAULT '',
                    theme_id TEXT NOT NULL DEFAULT 'cabala',
                    logo_token TEXT NOT NULL DEFAULT '',
                    logo_filename TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS service_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    appointment_id INTEGER NOT NULL REFERENCES appointments(id) ON DELETE CASCADE,
                    owner_user_id INTEGER REFERENCES users(id),
                    service_type TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'pending',
                    payment_method TEXT NOT NULL DEFAULT 'pix',
                    notes TEXT NOT NULL DEFAULT '',
                    paid_at TEXT,
                    delivered_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_service_orders_appointment
                    ON service_orders(appointment_id, id DESC);
                CREATE INDEX IF NOT EXISTS idx_service_orders_owner
                    ON service_orders(owner_user_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS email_deliveries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    appointment_id INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
                    owner_user_id INTEGER REFERENCES users(id),
                    recipient_email TEXT NOT NULL,
                    template_key TEXT NOT NULL,
                    subject TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL,
                    provider_message_id TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    error_message TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_email_deliveries_appointment
                    ON email_deliveries(appointment_id, id DESC);
                CREATE TABLE IF NOT EXISTS client_delivery_hubs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id) ON DELETE CASCADE,
                    token TEXT NOT NULL UNIQUE,
                    include_natal_pdf INTEGER NOT NULL DEFAULT 0,
                    include_astro_map INTEGER NOT NULL DEFAULT 0,
                    include_astro_pdf INTEGER NOT NULL DEFAULT 0,
                    include_transits INTEGER NOT NULL DEFAULT 0,
                    personal_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
            """)
            appointment_columns = {
                row[1]
                for row in db.execute("PRAGMA table_info(appointments)").fetchall()
            }
            if 'owner_user_id' not in appointment_columns:
                db.execute(
                    "ALTER TABLE appointments ADD COLUMN owner_user_id INTEGER REFERENCES users(id)"
                )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_appointments_owner ON appointments(owner_user_id)"
            )
            user_columns = {
                row[1]
                for row in db.execute("PRAGMA table_info(users)").fetchall()
            }
            if 'white_label_enabled' not in user_columns:
                db.execute(
                    "ALTER TABLE users ADD COLUMN white_label_enabled INTEGER NOT NULL DEFAULT 0"
                )
                db.execute(
                    "UPDATE users SET white_label_enabled = 1 WHERE role = 'admin'"
                )
            delivery_columns = {
                row[1]
                for row in db.execute("PRAGMA table_info(email_deliveries)").fetchall()
            }
            if 'channel' not in delivery_columns:
                db.execute(
                    "ALTER TABLE email_deliveries ADD COLUMN channel TEXT NOT NULL DEFAULT 'email'"
                )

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

    def create_appointment(self, data, owner_user_id=None):
        with self._connect() as db:
            return db.execute(
                "INSERT INTO appointments(data, owner_user_id) VALUES (?, ?)",
                (self._json(data), owner_user_id),
            ).lastrowid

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

    def update_appointment_and_chart(
        self,
        chart_id,
        appointment_data,
        *,
        chart_data=None,
        reconciled_revision=None,
    ):
        """Atualiza atendimento e mapa in-place preservando chart_id, áudios e compartilhamentos."""
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute(
                'SELECT appointment_id FROM charts WHERE id = ?',
                (chart_id,),
            ).fetchone()
            if row is None:
                raise KeyError(chart_id)
            appointment_id = row[0]
            db.execute(
                'UPDATE appointments SET data = ? WHERE id = ?',
                (self._json(appointment_data), appointment_id),
            )
            if chart_data is not None:
                db.execute(
                    'UPDATE charts SET data = ? WHERE id = ?',
                    (self._json(chart_data), chart_id),
                )
            if reconciled_revision is not None:
                latest = db.execute(
                    'SELECT COALESCE(MAX(number), 0) FROM revisions WHERE chart_id = ?',
                    (chart_id,),
                ).fetchone()[0]
                db.execute(
                    'INSERT INTO revisions(chart_id, number, data) VALUES (?, ?, ?)',
                    (chart_id, latest + 1, self._json(reconciled_revision)),
                )
            return appointment_id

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

    def list_appointments(self, owner_user_id=None):
        """Lista atendimentos; com owner_user_id, apenas os daquele usuário."""
        query = '''SELECT appointments.id, appointments.data, MAX(charts.id)
                FROM appointments LEFT JOIN charts ON charts.appointment_id = appointments.id'''
        params = ()
        if owner_user_id is not None:
            query += ' WHERE appointments.owner_user_id = ?'
            params = (owner_user_id,)
        query += ' GROUP BY appointments.id ORDER BY appointments.id DESC'
        with self._connect() as db:
            rows = db.execute(query, params).fetchall()
        return [{'id': row[0], 'data': json.loads(row[1]), 'latest_chart_id': row[2]} for row in rows]

    def list_all_appointments_with_owner(self):
        """Visão administrativa: todos os atendimentos com o astrólogo responsável."""
        with self._connect() as db:
            rows = db.execute('''SELECT appointments.id, appointments.data, MAX(charts.id),
                       users.id, users.email, users.name
                FROM appointments
                LEFT JOIN charts ON charts.appointment_id = appointments.id
                LEFT JOIN users ON users.id = appointments.owner_user_id
                GROUP BY appointments.id ORDER BY appointments.id DESC''').fetchall()
        return [
            {
                'id': row[0],
                'data': json.loads(row[1]),
                'latest_chart_id': row[2],
                'owner': (
                    {'id': row[3], 'email': row[4], 'name': row[5]}
                    if row[3] is not None
                    else None
                ),
            }
            for row in rows
        ]

    _OWNER_QUERIES = {
        'appointment': 'SELECT owner_user_id FROM appointments WHERE id = ?',
        'chart': '''SELECT appointments.owner_user_id FROM charts
                JOIN appointments ON appointments.id = charts.appointment_id
                WHERE charts.id = ?''',
        'revision': '''SELECT appointments.owner_user_id FROM revisions
                JOIN charts ON charts.id = revisions.chart_id
                JOIN appointments ON appointments.id = charts.appointment_id
                WHERE revisions.id = ?''',
        'export': '''SELECT appointments.owner_user_id FROM exports
                JOIN revisions ON revisions.id = exports.revision_id
                JOIN charts ON charts.id = revisions.chart_id
                JOIN appointments ON appointments.id = charts.appointment_id
                WHERE exports.id = ?''',
        'astro_draft': '''SELECT appointments.owner_user_id FROM astrocartography_drafts
                JOIN charts ON charts.id = astrocartography_drafts.chart_id
                JOIN appointments ON appointments.id = charts.appointment_id
                WHERE astrocartography_drafts.id = ?''',
        'astro_export': '''SELECT appointments.owner_user_id FROM astrocartography_exports
                JOIN astrocartography_drafts ON astrocartography_drafts.id = astrocartography_exports.draft_id
                JOIN charts ON charts.id = astrocartography_drafts.chart_id
                JOIN appointments ON appointments.id = charts.appointment_id
                WHERE astrocartography_exports.id = ?''',
        'transit_draft': '''SELECT appointments.owner_user_id FROM transit_drafts
                JOIN charts ON charts.id = transit_drafts.chart_id
                JOIN appointments ON appointments.id = charts.appointment_id
                WHERE transit_drafts.id = ?''',
    }

    def owner_of(self, kind, resource_id):
        """Retorna o owner_user_id do recurso, ou lança KeyError se não existir."""
        with self._connect() as db:
            row = db.execute(self._OWNER_QUERIES[kind], (resource_id,)).fetchone()
        if row is None:
            raise KeyError(resource_id)
        return row[0]

    def claim_orphan_appointments(self, owner_user_id):
        """Atribui atendimentos sem dono (anteriores ao login) a um usuário."""
        with self._connect() as db:
            return db.execute(
                "UPDATE appointments SET owner_user_id = ? WHERE owner_user_id IS NULL",
                (owner_user_id,),
            ).rowcount

    # --- Usuários -----------------------------------------------------------

    _USER_COLUMNS = (
        'id, email, name, role, active, google_sub, created_at, last_login_at, '
        'white_label_enabled'
    )

    @staticmethod
    def _user_from_row(row):
        if row is None:
            return None
        return {
            'id': row[0],
            'email': row[1],
            'name': row[2],
            'role': row[3],
            'active': bool(row[4]),
            'google_sub': row[5],
            'created_at': row[6],
            'last_login_at': row[7],
            'white_label_enabled': bool(row[8]),
        }

    def get_user(self, user_id):
        with self._connect() as db:
            row = db.execute(
                f"SELECT {self._USER_COLUMNS} FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return self._user_from_row(row)

    def get_user_by_email(self, email):
        with self._connect() as db:
            row = db.execute(
                f"SELECT {self._USER_COLUMNS} FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
        return self._user_from_row(row)

    def list_users(self):
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {self._USER_COLUMNS} FROM users ORDER BY role, email"
            ).fetchall()
        return [self._user_from_row(row) for row in rows]

    def create_user(self, email, name, role, white_label_enabled=None):
        email = (email or '').strip().lower()
        if '@' not in email or len(email) > 254:
            raise ValueError('Informe um e-mail válido.')
        if role not in USER_ROLES:
            raise ValueError('Perfil inválido.')
        if white_label_enabled is None:
            white_label_flag = 1 if role == 'admin' else 0
        else:
            white_label_flag = 1 if white_label_enabled else 0
        now = datetime.now(timezone.utc).isoformat()
        try:
            with self._connect() as db:
                return db.execute(
                    """INSERT INTO users(email, name, role, active, created_at, white_label_enabled)
                       VALUES (?, ?, ?, 1, ?, ?)""",
                    (email, (name or '').strip()[:120], role, now, white_label_flag),
                ).lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError('Já existe um usuário com este e-mail.') from exc

    def ensure_admin(self, email):
        """Garante que o e-mail exista como admin ativo (bootstrap via ambiente)."""
        existing = self.get_user_by_email(email)
        if existing is None:
            return self.create_user(email, '', 'admin', white_label_enabled=True)
        with self._connect() as db:
            db.execute(
                "UPDATE users SET role = 'admin', active = 1, white_label_enabled = 1 WHERE id = ?",
                (existing['id'],),
            )
        return existing['id']

    def set_user_active(self, user_id, active):
        with self._connect() as db:
            updated = db.execute(
                "UPDATE users SET active = ? WHERE id = ?",
                (1 if active else 0, user_id),
            ).rowcount
        if not updated:
            raise KeyError(user_id)

    def update_user(
        self,
        user_id,
        *,
        email=None,
        name=None,
        role=None,
        active=None,
        white_label_enabled=None,
    ):
        existing = self.get_user(user_id)
        if existing is None:
            raise KeyError(user_id)

        next_email = existing['email'] if email is None else (email or '').strip().lower()
        if '@' not in next_email or len(next_email) > 254:
            raise ValueError('Informe um e-mail válido.')

        next_name = existing['name'] if name is None else (name or '').strip()[:120]

        next_role = existing['role'] if role is None else role
        if next_role not in USER_ROLES:
            raise ValueError('Perfil inválido.')

        next_active = existing['active'] if active is None else bool(active)
        next_white_label = (
            existing['white_label_enabled']
            if white_label_enabled is None
            else bool(white_label_enabled)
        )
        email_changed = next_email != existing['email']

        try:
            with self._connect() as db:
                db.execute(
                    """UPDATE users SET
                           email = ?,
                           name = ?,
                           role = ?,
                           active = ?,
                           white_label_enabled = ?,
                           google_sub = CASE WHEN ? THEN NULL ELSE google_sub END
                       WHERE id = ?""",
                    (
                        next_email,
                        next_name,
                        next_role,
                        1 if next_active else 0,
                        1 if next_white_label else 0,
                        1 if email_changed else 0,
                        user_id,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError('Já existe um usuário com este e-mail.') from exc

    def delete_user(self, user_id):
        with self._connect() as db:
            db.execute(
                "UPDATE appointments SET owner_user_id = NULL WHERE owner_user_id = ?",
                (user_id,),
            )
            deleted = db.execute(
                "DELETE FROM users WHERE id = ?",
                (user_id,),
            ).rowcount
        if not deleted:
            raise KeyError(user_id)

    def record_login(self, user_id, *, name=None, google_sub=None):
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute(
                """UPDATE users SET
                       last_login_at = ?,
                       name = CASE WHEN ? IS NOT NULL AND name = '' THEN ? ELSE name END,
                       google_sub = COALESCE(google_sub, ?)
                   WHERE id = ?""",
                (now, name, name, google_sub, user_id),
            )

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

    def save_transit_draft(self, chart_id, data):
        payload = self._json(data)
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO transit_drafts(chart_id, data) VALUES (?, ?)",
                (chart_id, payload),
            )
            return cursor.lastrowid

    def get_transit_draft(self, draft_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT chart_id, data FROM transit_drafts WHERE id = ?",
                (draft_id,),
            ).fetchone()
        if row is None:
            raise KeyError(draft_id)
        return {"id": draft_id, "chart_id": row[0], "data": json.loads(row[1])}

    def latest_transit_draft(self, chart_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT id FROM transit_drafts WHERE chart_id = ? ORDER BY id DESC LIMIT 1",
                (chart_id,),
            ).fetchone()
        return self.get_transit_draft(row[0]) if row else None

    def upsert_transit_share(self, chart_id, draft_id):
        """Cria ou atualiza o link exclusivo da Visão do Cliente de Trânsitos para um mapa."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id, token, created_at FROM transit_shares WHERE chart_id = ?",
                (chart_id,),
            ).fetchone()
            if existing:
                db.execute(
                    "UPDATE transit_shares SET draft_id = ?, updated_at = ? WHERE id = ?",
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
                """INSERT INTO transit_shares(chart_id, draft_id, token, created_at, updated_at)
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

    def get_transit_share_for_chart(self, chart_id):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, chart_id, draft_id, token, created_at, updated_at
                   FROM transit_shares WHERE chart_id = ?""",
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

    def get_transit_share_by_token(self, token):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, chart_id, draft_id, token, created_at, updated_at
                   FROM transit_shares WHERE token = ?""",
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

    def list_client_saved_places(self, share_id):
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, share_id, location_id, name, latitude, longitude,
                          goal_id, horizon, created_at
                   FROM astrocartography_client_saved_places
                   WHERE share_id = ?
                   ORDER BY id DESC""",
                (share_id,),
            ).fetchall()
        return [
            {
                "id": row[0],
                "share_id": row[1],
                "location_id": row[2],
                "name": row[3],
                "latitude": float(row[4]),
                "longitude": float(row[5]),
                "goal_id": row[6] or "",
                "horizon": row[7] or "moradia",
                "created_at": row[8],
            }
            for row in rows
        ]

    def add_client_saved_place(
        self,
        share_id,
        *,
        location_id,
        name,
        latitude,
        longitude,
        goal_id="",
        horizon="moradia",
    ):
        now = datetime.now(timezone.utc).isoformat()
        clean_loc_id = str(location_id).strip() if location_id else None
        lat = round(float(latitude), 5)
        lon = round(float(longitude), 5)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute(
                "SELECT COUNT(*) FROM astrocartography_client_saved_places WHERE share_id = ?",
                (share_id,),
            ).fetchone()[0]
            if count >= MAX_CLIENT_SAVED_PLACES:
                raise SavedPlaceLimitError(MAX_CLIENT_SAVED_PLACES)

            if clean_loc_id is not None:
                dup = db.execute(
                    """SELECT 1 FROM astrocartography_client_saved_places
                       WHERE share_id = ? AND location_id = ?""",
                    (share_id, clean_loc_id),
                ).fetchone()
                if dup is not None:
                    raise SavedPlaceDuplicateError(clean_loc_id)
            else:
                dup = db.execute(
                    """SELECT 1 FROM astrocartography_client_saved_places
                       WHERE share_id = ?
                         AND location_id IS NULL
                         AND ABS(latitude - ?) <= ?
                         AND ABS(longitude - ?) <= ?""",
                    (share_id, lat, FREE_POINT_DEDUP_DEG, lon, FREE_POINT_DEDUP_DEG),
                ).fetchone()
                if dup is not None:
                    raise SavedPlaceDuplicateError((lat, lon))

            try:
                cursor = db.execute(
                    """INSERT INTO astrocartography_client_saved_places(
                           share_id, location_id, name, latitude, longitude,
                           goal_id, horizon, created_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        share_id,
                        clean_loc_id,
                        name,
                        lat,
                        lon,
                        goal_id or "",
                        horizon or "moradia",
                        now,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise SavedPlaceDuplicateError(clean_loc_id or (lat, lon)) from exc

            return {
                "id": cursor.lastrowid,
                "share_id": share_id,
                "location_id": clean_loc_id,
                "name": name,
                "latitude": lat,
                "longitude": lon,
                "goal_id": goal_id or "",
                "horizon": horizon or "moradia",
                "created_at": now,
            }

    def delete_client_saved_place(self, share_id, place_id):
        with self._connect() as db:
            cursor = db.execute(
                """DELETE FROM astrocartography_client_saved_places
                   WHERE id = ? AND share_id = ?""",
                (place_id, share_id),
            )
            return cursor.rowcount > 0

    def save_transit_draft(self, chart_id, data):
        payload = self._json(data)
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO transit_drafts(chart_id, data) VALUES (?, ?)",
                (chart_id, payload),
            )
            return cursor.lastrowid

    def get_transit_draft(self, draft_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT chart_id, data FROM transit_drafts WHERE id = ?",
                (draft_id,),
            ).fetchone()
        if row is None:
            raise KeyError(draft_id)
        return {"id": draft_id, "chart_id": row[0], "data": json.loads(row[1])}

    def latest_transit_draft(self, chart_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT id FROM transit_drafts WHERE chart_id = ? ORDER BY id DESC LIMIT 1",
                (chart_id,),
            ).fetchone()
        return self.get_transit_draft(row[0]) if row else None

    def upsert_transit_share(self, chart_id, draft_id):
        """Cria ou atualiza o link exclusivo da Visão do Cliente de Trânsitos para um mapa."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id, token, created_at FROM transit_shares WHERE chart_id = ?",
                (chart_id,),
            ).fetchone()
            if existing:
                db.execute(
                    "UPDATE transit_shares SET draft_id = ?, updated_at = ? WHERE id = ?",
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
                """INSERT INTO transit_shares(chart_id, draft_id, token, created_at, updated_at)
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

    def get_transit_share_for_chart(self, chart_id):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, chart_id, draft_id, token, created_at, updated_at
                   FROM transit_shares WHERE chart_id = ?""",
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

    def get_transit_share_by_token(self, token):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, chart_id, draft_id, token, created_at, updated_at
                   FROM transit_shares WHERE token = ?""",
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

    def check_and_record_transcription_event(
        self,
        user_id,
        *,
        limit=15,
        window_seconds=600,
        now=None,
    ):
        """Aplica limite deslizante por usuário em SQLite (consistente entre workers Gunicorn)."""
        timestamp = float(now if now is not None else time.time())
        cutoff = timestamp - float(window_seconds)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "DELETE FROM transcription_events WHERE user_id = ? AND created_at < ?",
                (user_id, cutoff),
            )
            count = db.execute(
                "SELECT COUNT(*) FROM transcription_events WHERE user_id = ? AND created_at >= ?",
                (user_id, cutoff),
            ).fetchone()[0]
            if count >= limit:
                return False
            db.execute(
                "INSERT INTO transcription_events(user_id, created_at) VALUES (?, ?)",
                (user_id, timestamp),
            )
            return True

    @staticmethod
    def _audio_note_row_to_dict(row):
        return {
            "id": row[0],
            "chart_id": row[1],
            "scope": row[2],
            "field_key": row[3],
            "file_name": row[4],
            "mime_type": row[5],
            "duration_seconds": row[6],
            "size_bytes": row[7],
            "created_at": row[8],
            "updated_at": row[9],
        }

    def upsert_audio_note(
        self,
        chart_id,
        scope,
        field_key,
        *,
        file_name,
        mime_type,
        duration_seconds,
        size_bytes,
    ):
        """Insere ou substitui o áudio único de (chart_id, scope, field_key), retornando (row, old_file_name)."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                """SELECT id, file_name, created_at
                   FROM audio_notes
                   WHERE chart_id = ? AND scope = ? AND field_key = ?""",
                (chart_id, scope, field_key),
            ).fetchone()
            if existing:
                audio_id, old_file_name, created_at = existing
                db.execute(
                    """UPDATE audio_notes
                       SET file_name = ?, mime_type = ?, duration_seconds = ?,
                           size_bytes = ?, updated_at = ?
                       WHERE id = ?""",
                    (file_name, mime_type, duration_seconds, size_bytes, now, audio_id),
                )
                return (
                    {
                        "id": audio_id,
                        "chart_id": chart_id,
                        "scope": scope,
                        "field_key": field_key,
                        "file_name": file_name,
                        "mime_type": mime_type,
                        "duration_seconds": duration_seconds,
                        "size_bytes": size_bytes,
                        "created_at": created_at,
                        "updated_at": now,
                    },
                    old_file_name,
                )
            cursor = db.execute(
                """INSERT INTO audio_notes(
                       chart_id, scope, field_key, file_name, mime_type,
                       duration_seconds, size_bytes, created_at, updated_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    chart_id,
                    scope,
                    field_key,
                    file_name,
                    mime_type,
                    duration_seconds,
                    size_bytes,
                    now,
                    now,
                ),
            )
            return (
                {
                    "id": cursor.lastrowid,
                    "chart_id": chart_id,
                    "scope": scope,
                    "field_key": field_key,
                    "file_name": file_name,
                    "mime_type": mime_type,
                    "duration_seconds": duration_seconds,
                    "size_bytes": size_bytes,
                    "created_at": now,
                    "updated_at": now,
                },
                None,
            )

    def get_audio_note(self, audio_id):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, chart_id, scope, field_key, file_name, mime_type,
                          duration_seconds, size_bytes, created_at, updated_at
                   FROM audio_notes WHERE id = ?""",
                (audio_id,),
            ).fetchone()
        return self._audio_note_row_to_dict(row) if row else None

    def list_audio_notes(self, chart_id, scopes=None):
        query = (
            "SELECT id, chart_id, scope, field_key, file_name, mime_type, "
            "duration_seconds, size_bytes, created_at, updated_at "
            "FROM audio_notes WHERE chart_id = ?"
        )
        params = [chart_id]
        if scopes:
            placeholders = ", ".join("?" for _ in scopes)
            query += f" AND scope IN ({placeholders})"
            params.extend(scopes)
        query += " ORDER BY id ASC"
        with self._connect() as db:
            rows = db.execute(query, params).fetchall()
        return [self._audio_note_row_to_dict(row) for row in rows]

    def delete_audio_note(self, chart_id, audio_id):
        """Remove a nota de áudio do banco e devolve o file_name removido (ou None)."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT file_name FROM audio_notes WHERE id = ? AND chart_id = ?",
                (audio_id, chart_id),
            ).fetchone()
            if row is None:
                return None
            db.execute(
                "DELETE FROM audio_notes WHERE id = ? AND chart_id = ?",
                (audio_id, chart_id),
            )
            return row[0]

    # --- Marca própria (White-Label) ----------------------------------------

    _BRANDING_COLUMNS = (
        'user_id, brand_name, astrologer_name, astrologer_role, contact_email, '
        'whatsapp, instagram, website, theme_id, logo_token, logo_filename, updated_at'
    )

    @staticmethod
    def _branding_from_row(row):
        if row is None:
            return None
        return {
            'user_id': row[0],
            'brand_name': row[1],
            'astrologer_name': row[2],
            'astrologer_role': row[3],
            'contact_email': row[4],
            'whatsapp': row[5],
            'instagram': row[6],
            'website': row[7],
            'theme_id': row[8],
            'logo_token': row[9],
            'logo_filename': row[10],
            'updated_at': row[11],
        }

    def get_user_branding(self, user_id):
        with self._connect() as db:
            row = db.execute(
                f"SELECT {self._BRANDING_COLUMNS} FROM user_branding WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        return self._branding_from_row(row)

    def upsert_user_branding(self, user_id, data):
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute(
                """INSERT INTO user_branding(
                       user_id, brand_name, astrologer_name, astrologer_role,
                       contact_email, whatsapp, instagram, website,
                       theme_id, logo_token, logo_filename, updated_at
                   )
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(user_id) DO UPDATE SET
                       brand_name = excluded.brand_name,
                       astrologer_name = excluded.astrologer_name,
                       astrologer_role = excluded.astrologer_role,
                       contact_email = excluded.contact_email,
                       whatsapp = excluded.whatsapp,
                       instagram = excluded.instagram,
                       website = excluded.website,
                       theme_id = excluded.theme_id,
                       logo_token = excluded.logo_token,
                       logo_filename = excluded.logo_filename,
                       updated_at = excluded.updated_at""",
                (
                    user_id,
                    data.get('brand_name', ''),
                    data.get('astrologer_name', ''),
                    data.get('astrologer_role', ''),
                    data.get('contact_email', ''),
                    data.get('whatsapp', ''),
                    data.get('instagram', ''),
                    data.get('website', ''),
                    data.get('theme_id', 'cabala'),
                    data.get('logo_token', ''),
                    data.get('logo_filename', ''),
                    now,
                ),
            )
        return self.get_user_branding(user_id)

    def delete_user_branding(self, user_id):
        """Remove a personalização de marca e devolve o logo_token antigo (se houver)."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT logo_token FROM user_branding WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            db.execute("DELETE FROM user_branding WHERE user_id = ?", (user_id,))
        return row[0] if row and row[0] else None

    # --- Contato do cliente, Serviços/Vendas e Log de E-mails ---------------

    SERVICE_TYPES = (
        'mapa_natal',
        'transitos',
        'astrocartografia',
        'combo_mapa_astro',
        'visao_360',
        'outro',
    )

    ORDER_STATUSES = ('pending', 'paid', 'delivered', 'cancelled')

    def update_appointment_contact(
        self,
        appointment_id,
        *,
        client_email='',
        client_whatsapp='',
        marketing_opt_in=None,
    ):
        """Atualiza dados de contato do cliente no atendimento sem alterar mapa/revisões."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT data FROM appointments WHERE id = ?",
                (appointment_id,),
            ).fetchone()
            if row is None:
                raise KeyError(appointment_id)
            data = json.loads(row[0])
            data['client_email'] = (client_email or '').strip().lower()
            data['client_whatsapp'] = (client_whatsapp or '').strip()
            if marketing_opt_in is not None:
                data['marketing_opt_in'] = bool(marketing_opt_in)
            db.execute(
                "UPDATE appointments SET data = ? WHERE id = ?",
                (self._json(data), appointment_id),
            )
        return data

    @staticmethod
    def _service_order_from_row(row):
        if row is None:
            return None
        return {
            'id': row[0],
            'appointment_id': row[1],
            'owner_user_id': row[2],
            'service_type': row[3],
            'amount_cents': row[4],
            'status': row[5],
            'payment_method': row[6],
            'notes': row[7],
            'paid_at': row[8],
            'delivered_at': row[9],
            'created_at': row[10],
            'updated_at': row[11],
        }

    def create_service_order(
        self,
        appointment_id,
        *,
        owner_user_id=None,
        service_type='mapa_natal',
        amount_cents=0,
        status='pending',
        payment_method='pix',
        notes='',
    ):
        if service_type not in self.SERVICE_TYPES:
            raise ValueError(f'Tipo de serviço inválido: {service_type}')
        if status not in self.ORDER_STATUSES:
            raise ValueError(f'Status de pedido inválido: {status}')
        amount = max(0, int(amount_cents or 0))
        now = datetime.now(timezone.utc).isoformat()
        paid_at = now if status in ('paid', 'delivered') else None
        delivered_at = now if status == 'delivered' else None
        with self._connect() as db:
            order_id = db.execute(
                """INSERT INTO service_orders(
                       appointment_id, owner_user_id, service_type, amount_cents,
                       status, payment_method, notes, paid_at, delivered_at,
                       created_at, updated_at
                   )
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    appointment_id,
                    owner_user_id,
                    service_type,
                    amount,
                    status,
                    (payment_method or 'pix').strip()[:40],
                    (notes or '').strip()[:500],
                    paid_at,
                    delivered_at,
                    now,
                    now,
                ),
            ).lastrowid
            row = db.execute(
                """SELECT id, appointment_id, owner_user_id, service_type, amount_cents,
                          status, payment_method, notes, paid_at, delivered_at,
                          created_at, updated_at
                   FROM service_orders WHERE id = ?""",
                (order_id,),
            ).fetchone()
        return self._service_order_from_row(row)

    def list_service_orders(self, appointment_id):
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, appointment_id, owner_user_id, service_type, amount_cents,
                          status, payment_method, notes, paid_at, delivered_at,
                          created_at, updated_at
                   FROM service_orders
                   WHERE appointment_id = ?
                   ORDER BY id DESC""",
                (appointment_id,),
            ).fetchall()
        return [self._service_order_from_row(row) for row in rows]

    def update_service_order_status(self, order_id, appointment_id, status):
        if status not in self.ORDER_STATUSES:
            raise ValueError(f'Status de pedido inválido: {status}')
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT paid_at, delivered_at FROM service_orders
                   WHERE id = ? AND appointment_id = ?""",
                (order_id, appointment_id),
            ).fetchone()
            if row is None:
                raise KeyError(order_id)
            paid_at = row[0]
            delivered_at = row[1]
            if status in ('paid', 'delivered') and not paid_at:
                paid_at = now
            if status == 'delivered' and not delivered_at:
                delivered_at = now
            db.execute(
                """UPDATE service_orders
                   SET status = ?, paid_at = ?, delivered_at = ?, updated_at = ?
                   WHERE id = ? AND appointment_id = ?""",
                (status, paid_at, delivered_at, now, order_id, appointment_id),
            )
            updated = db.execute(
                """SELECT id, appointment_id, owner_user_id, service_type, amount_cents,
                          status, payment_method, notes, paid_at, delivered_at,
                          created_at, updated_at
                   FROM service_orders WHERE id = ?""",
                (order_id,),
            ).fetchone()
        return self._service_order_from_row(updated)

    def delete_service_order(self, order_id, appointment_id):
        with self._connect() as db:
            cursor = db.execute(
                "DELETE FROM service_orders WHERE id = ? AND appointment_id = ?",
                (order_id, appointment_id),
            )
        return cursor.rowcount > 0

    @staticmethod
    def _email_delivery_from_row(row):
        if row is None:
            return None
        return {
            'id': row[0],
            'appointment_id': row[1],
            'owner_user_id': row[2],
            'recipient_email': row[3],
            'template_key': row[4],
            'subject': row[5],
            'provider': row[6],
            'provider_message_id': row[7],
            'status': row[8],
            'error_message': row[9],
            'created_at': row[10],
            'channel': row[11] if len(row) > 11 and row[11] else 'email',
        }

    def record_email_delivery(
        self,
        *,
        appointment_id=None,
        owner_user_id=None,
        recipient_email,
        template_key,
        subject='',
        provider='none',
        status='sent',
        provider_message_id='',
        error_message='',
        channel='email',
    ):
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            delivery_id = db.execute(
                """INSERT INTO email_deliveries(
                       appointment_id, owner_user_id, recipient_email, template_key,
                       subject, provider, provider_message_id, status, error_message,
                       created_at, channel
                   )
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    appointment_id,
                    owner_user_id,
                    (recipient_email or '').strip().lower(),
                    (template_key or '').strip(),
                    (subject or '').strip()[:300],
                    (provider or 'none').strip()[:40],
                    (provider_message_id or '').strip()[:200],
                    (status or 'sent').strip()[:40],
                    (error_message or '').strip()[:500],
                    now,
                    (channel or 'email').strip().lower()[:20],
                ),
            ).lastrowid
            row = db.execute(
                """SELECT id, appointment_id, owner_user_id, recipient_email, template_key,
                          subject, provider, provider_message_id, status, error_message,
                          created_at, channel
                   FROM email_deliveries WHERE id = ?""",
                (delivery_id,),
            ).fetchone()
        return self._email_delivery_from_row(row)

    def list_email_deliveries(self, appointment_id, limit=20):
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, appointment_id, owner_user_id, recipient_email, template_key,
                          subject, provider, provider_message_id, status, error_message,
                          created_at, channel
                   FROM email_deliveries
                   WHERE appointment_id = ?
                   ORDER BY id DESC
                   LIMIT ?""",
                (appointment_id, int(limit)),
            ).fetchall()
        return [self._email_delivery_from_row(row) for row in rows]

    @staticmethod
    def _client_delivery_hub_from_row(row):
        if row is None:
            return None
        return {
            'id': row[0],
            'appointment_id': row[1],
            'token': row[2],
            'include_natal_pdf': bool(row[3]),
            'include_astro_map': bool(row[4]),
            'include_astro_pdf': bool(row[5]),
            'include_transits': bool(row[6]),
            'personal_note': row[7] or '',
            'created_at': row[8],
            'updated_at': row[9],
        }

    def upsert_client_delivery_hub(
        self,
        appointment_id,
        *,
        include_natal_pdf=False,
        include_astro_map=False,
        include_astro_pdf=False,
        include_transits=False,
        personal_note='',
    ):
        """Cria ou atualiza a Central de Entrega preservando sempre o mesmo token por atendimento."""
        now = datetime.now(timezone.utc).isoformat()
        clean_note = (personal_note or '').strip()[:1200]
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id, token, created_at FROM client_delivery_hubs WHERE appointment_id = ?",
                (appointment_id,),
            ).fetchone()
            if existing:
                db.execute(
                    """UPDATE client_delivery_hubs
                       SET include_natal_pdf = ?,
                           include_astro_map = ?,
                           include_astro_pdf = ?,
                           include_transits = ?,
                           personal_note = ?,
                           updated_at = ?
                       WHERE id = ?""",
                    (
                        1 if include_natal_pdf else 0,
                        1 if include_astro_map else 0,
                        1 if include_astro_pdf else 0,
                        1 if include_transits else 0,
                        clean_note,
                        now,
                        existing[0],
                    ),
                )
                row = db.execute(
                    """SELECT id, appointment_id, token, include_natal_pdf,
                              include_astro_map, include_astro_pdf, include_transits,
                              personal_note, created_at, updated_at
                       FROM client_delivery_hubs WHERE id = ?""",
                    (existing[0],),
                ).fetchone()
                return self._client_delivery_hub_from_row(row)

            token = secrets.token_urlsafe(24)
            hub_id = db.execute(
                """INSERT INTO client_delivery_hubs(
                       appointment_id, token, include_natal_pdf, include_astro_map,
                       include_astro_pdf, include_transits, personal_note,
                       created_at, updated_at
                   )
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    appointment_id,
                    token,
                    1 if include_natal_pdf else 0,
                    1 if include_astro_map else 0,
                    1 if include_astro_pdf else 0,
                    1 if include_transits else 0,
                    clean_note,
                    now,
                    now,
                ),
            ).lastrowid
            row = db.execute(
                """SELECT id, appointment_id, token, include_natal_pdf,
                          include_astro_map, include_astro_pdf, include_transits,
                          personal_note, created_at, updated_at
                   FROM client_delivery_hubs WHERE id = ?""",
                (hub_id,),
            ).fetchone()
        return self._client_delivery_hub_from_row(row)

    def get_client_delivery_hub_for_appointment(self, appointment_id):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, appointment_id, token, include_natal_pdf,
                          include_astro_map, include_astro_pdf, include_transits,
                          personal_note, created_at, updated_at
                   FROM client_delivery_hubs WHERE appointment_id = ?""",
                (appointment_id,),
            ).fetchone()
        return self._client_delivery_hub_from_row(row)

    def get_client_delivery_hub_by_token(self, token):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, appointment_id, token, include_natal_pdf,
                          include_astro_map, include_astro_pdf, include_transits,
                          personal_note, created_at, updated_at
                   FROM client_delivery_hubs WHERE token = ?""",
                (token,),
            ).fetchone()
        if row is None:
            raise KeyError(token)
        return self._client_delivery_hub_from_row(row)

    def latest_chart_for_appointment(self, appointment_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT id FROM charts WHERE appointment_id = ? ORDER BY id DESC LIMIT 1",
                (appointment_id,),
            ).fetchone()
        return self.get_chart(row[0]) if row else None

    def get_latest_astrocartography_share_for_appointment(self, appointment_id):
        with self._connect() as db:
            row = db.execute(
                """SELECT astrocartography_shares.id,
                          astrocartography_shares.chart_id,
                          astrocartography_shares.draft_id,
                          astrocartography_shares.token,
                          astrocartography_shares.created_at,
                          astrocartography_shares.updated_at
                   FROM astrocartography_shares
                   JOIN charts ON charts.id = astrocartography_shares.chart_id
                   WHERE charts.appointment_id = ?
                   ORDER BY charts.id DESC, astrocartography_shares.id DESC
                   LIMIT 1""",
                (appointment_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            'id': row[0],
            'chart_id': row[1],
            'draft_id': row[2],
            'token': row[3],
            'created_at': row[4],
            'updated_at': row[5],
        }

    def get_latest_transit_share_for_appointment(self, appointment_id):
        with self._connect() as db:
            row = db.execute(
                """SELECT transit_shares.id,
                          transit_shares.chart_id,
                          transit_shares.draft_id,
                          transit_shares.token,
                          transit_shares.created_at,
                          transit_shares.updated_at
                   FROM transit_shares
                   JOIN charts ON charts.id = transit_shares.chart_id
                   WHERE charts.appointment_id = ?
                   ORDER BY charts.id DESC, transit_shares.id DESC
                   LIMIT 1""",
                (appointment_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            'id': row[0],
            'chart_id': row[1],
            'draft_id': row[2],
            'token': row[3],
            'created_at': row[4],
            'updated_at': row[5],
        }
