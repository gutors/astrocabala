"""Autenticação própria do portal: Google (OIDC) e, opcionalmente, Cloudflare Access.

Os dois provedores terminam no mesmo lugar: uma sessão Flask com o `user_id`
de um usuário previamente cadastrado na tabela `users`. Ninguém entra apenas
por ter uma conta Google; o e-mail precisa estar cadastrado e ativo.
"""

from dataclasses import dataclass
import os
import threading
import time

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for


GOOGLE_METADATA_URL = 'https://accounts.google.com/.well-known/openid-configuration'
SESSION_USER_KEY = 'user_id'
SESSION_NEXT_KEY = 'login_next'
SESSION_LOCAL_LOGGED_OUT_KEY = 'local_logged_out'


@dataclass(frozen=True)
class AuthConfig:
    google_client_id: str = ''
    google_client_secret: str = ''
    public_base_url: str = ''
    cf_access_team_domain: str = ''
    cf_access_aud: str = ''
    admin_emails: tuple = ()

    @property
    def google_enabled(self):
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def cloudflare_enabled(self):
        return bool(self.cf_access_team_domain and self.cf_access_aud)

    @property
    def any_provider_enabled(self):
        return self.google_enabled or self.cloudflare_enabled

    @classmethod
    def from_env(cls):
        team_domain = os.environ.get('PORTAL_CF_ACCESS_TEAM_DOMAIN', '').strip().rstrip('/')
        if team_domain and not team_domain.startswith('https://'):
            team_domain = 'https://' + team_domain
        return cls(
            google_client_id=os.environ.get('PORTAL_GOOGLE_CLIENT_ID', '').strip(),
            google_client_secret=os.environ.get('PORTAL_GOOGLE_CLIENT_SECRET', '').strip(),
            public_base_url=os.environ.get('PORTAL_PUBLIC_BASE_URL', '').strip().rstrip('/'),
            cf_access_team_domain=team_domain,
            cf_access_aud=os.environ.get('PORTAL_CF_ACCESS_AUD', '').strip(),
            admin_emails=tuple(
                email.strip().lower()
                for email in os.environ.get('PORTAL_ADMIN_EMAILS', '').split(',')
                if email.strip()
            ),
        )


class CloudflareAccessVerifier:
    """Valida o JWT `Cf-Access-Jwt-Assertion` emitido pelo Cloudflare Access.

    Não confiamos no header `Cf-Access-Authenticated-User-Email` sozinho:
    a assinatura, o emissor (team domain) e a audiência (AUD da aplicação)
    são conferidos contra as chaves públicas publicadas pela Cloudflare.
    """

    KEYS_TTL_SECONDS = 3600

    def __init__(self, team_domain, audience, fetch_keys=None):
        self.team_domain = team_domain
        self.audience = audience
        self._fetch_keys = fetch_keys or self._fetch_keys_http
        self._keys = None
        self._keys_loaded_at = 0.0
        self._lock = threading.Lock()

    def _fetch_keys_http(self):
        import requests

        response = requests.get(f'{self.team_domain}/cdn-cgi/access/certs', timeout=5)
        response.raise_for_status()
        return response.json()

    def _key_set(self, force_refresh=False):
        from authlib.jose import JsonWebKey

        with self._lock:
            expired = time.monotonic() - self._keys_loaded_at > self.KEYS_TTL_SECONDS
            if self._keys is None or expired or force_refresh:
                self._keys = JsonWebKey.import_key_set(self._fetch_keys())
                self._keys_loaded_at = time.monotonic()
            return self._keys

    def verify(self, token):
        """Retorna o e-mail autenticado ou lança ValueError."""
        from authlib.jose import jwt
        from authlib.jose.errors import JoseError

        if not token:
            raise ValueError('Token do Cloudflare Access ausente.')
        claims_options = {
            'iss': {'essential': True, 'value': self.team_domain},
            'aud': {'essential': True, 'value': self.audience},
            'exp': {'essential': True},
        }
        last_error = None
        for force_refresh in (False, True):
            try:
                claims = jwt.decode(token, self._key_set(force_refresh), claims_options=claims_options)
                claims.validate(leeway=60)
            except JoseError as exc:
                last_error = exc
                continue
            email = (claims.get('email') or '').strip().lower()
            if not email:
                raise ValueError('Token do Cloudflare Access sem e-mail.')
            return email
        raise ValueError(f'Token do Cloudflare Access inválido: {last_error}')


NON_PAGE_NEXT_PREFIXES = (
    '/login',
    '/auth/',
    '/logout',
    '/static/',
    '/api/',
    '/health',
    '/favicon.ico',
    '/robots.txt',
    '/apple-touch-icon',
)


def safe_next_path(value):
    """Aceita apenas caminhos relativos de páginas do próprio site (evita open redirect e assets)."""
    if not value or not isinstance(value, str):
        return None
    if not value.startswith('/') or value.startswith('//') or '\\' in value:
        return None
    if value.startswith(NON_PAGE_NEXT_PREFIXES):
        return None
    return value


def login_user(user):
    """Abre a sessão (limpando a anterior para evitar session fixation)."""
    next_path = safe_next_path(session.get(SESSION_NEXT_KEY))
    session.clear()
    session.permanent = True
    session[SESSION_USER_KEY] = user['id']
    return redirect(next_path or url_for('index'))


def create_auth_blueprint(store, config, cf_verifier=None, local_dev_email=None):
    blueprint = Blueprint('auth', __name__)
    oauth_client = None

    if config.google_enabled:
        from authlib.integrations.flask_client import OAuth

        oauth = OAuth()
        oauth_client = oauth.register(
            name='google',
            client_id=config.google_client_id,
            client_secret=config.google_client_secret,
            server_metadata_url=GOOGLE_METADATA_URL,
            client_kwargs={'scope': 'openid email profile'},
        )

        @blueprint.record_once
        def _init_oauth(state):
            oauth.init_app(state.app)

    if cf_verifier is None and config.cloudflare_enabled:
        cf_verifier = CloudflareAccessVerifier(config.cf_access_team_domain, config.cf_access_aud)

    def render_login(error=None, status=200):
        return render_template(
            'login.html',
            google_enabled=config.google_enabled,
            cloudflare_enabled=config.cloudflare_enabled,
            local_dev_enabled=bool(local_dev_email),
            error=error,
        ), status

    def authorize_email(email):
        user = store.get_user_by_email(email) if email else None
        if user is None or not user['active']:
            current_app.logger.warning('Login recusado para %s', email)
            return None
        return user

    @blueprint.get('/login')
    def login():
        if session.get(SESSION_USER_KEY):
            return redirect(url_for('index'))
        if local_dev_email and not session.get(SESSION_LOCAL_LOGGED_OUT_KEY):
            return redirect(url_for('index'))
        next_path = safe_next_path(request.args.get('next'))
        if next_path:
            session[SESSION_NEXT_KEY] = next_path
        return render_login(error=request.args.get('erro'))

    @blueprint.get('/auth/google')
    def google_start():
        if oauth_client is None:
            return render_login('Login com Google não está configurado.', 404)
        if config.public_base_url:
            redirect_uri = config.public_base_url + url_for('auth.google_callback')
        else:
            redirect_uri = url_for('auth.google_callback', _external=True)
        return oauth_client.authorize_redirect(redirect_uri, prompt='select_account')

    @blueprint.get('/auth/google/callback')
    def google_callback():
        if oauth_client is None:
            return render_login('Login com Google não está configurado.', 404)
        if request.args.get('error'):
            return render_login('O login com Google foi cancelado.', 400)
        try:
            token = oauth_client.authorize_access_token()
        except Exception:  # noqa: BLE001 - authlib lança vários tipos (state, rede, id_token)
            current_app.logger.exception('Falha no retorno do Google')
            return render_login('Não foi possível concluir o login com Google. Tente novamente.', 400)
        info = token.get('userinfo') or {}
        if not info.get('email_verified'):
            return render_login('Esta conta Google não tem e-mail verificado.', 403)
        email = (info.get('email') or '').strip().lower()
        user = authorize_email(email)
        if user is None:
            return render_login(
                f'O e-mail {email} não tem acesso ao portal. Peça ao administrador para cadastrá-lo.',
                403,
            )
        store.record_login(user['id'], name=info.get('name'), google_sub=info.get('sub'))
        return login_user(user)

    @blueprint.get('/auth/cloudflare')
    def cloudflare_login():
        if cf_verifier is None:
            return render_login('Login via Cloudflare não está configurado.', 404)
        token = request.headers.get('Cf-Access-Jwt-Assertion') or request.cookies.get('CF_Authorization')
        try:
            email = cf_verifier.verify(token)
        except Exception as exc:  # noqa: BLE001 - rede/JWKS/JWT
            current_app.logger.warning('Falha no login via Cloudflare: %s', exc)
            return render_login('Não foi possível validar o acesso pela Cloudflare.', 403)
        user = authorize_email(email)
        if user is None:
            return render_login(
                f'O e-mail {email} não tem acesso ao portal. Peça ao administrador para cadastrá-lo.',
                403,
            )
        store.record_login(user['id'])
        return login_user(user)

    @blueprint.post('/auth/local')
    def local_login():
        if not local_dev_email:
            return render_login('Login local não está habilitado.', 404)
        user = authorize_email(local_dev_email)
        if user is None:
            return render_login('Usuário local não encontrado.', 403)
        store.record_login(user['id'])
        return login_user(user)

    @blueprint.post('/logout')
    def logout():
        session.clear()
        if local_dev_email:
            session[SESSION_LOCAL_LOGGED_OUT_KEY] = True
        return redirect(url_for('auth.login'))

    return blueprint
