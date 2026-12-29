"""Serviço de envio de e-mails transacionais e sincronização opcional de clientes (Listmonk)."""

from dataclasses import dataclass
import os
import re

import requests


EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

SERVICE_TYPE_LABELS = {
    'mapa_natal': 'Mapa Natal Cabalístico',
    'transitos': 'Trânsitos de Longo Alcance',
    'astrocartografia': 'Astrocartografia Autoral',
    'combo_mapa_astro': 'Mapa Cabalístico + Astrocartografia',
    'visao_360': 'Visão 360° (Mapa + Trânsitos + Astrocartografia)',
    'outro': 'Outro serviço',
}

ORDER_STATUS_LABELS = {
    'pending': 'Aguardando pagamento',
    'paid': 'Pago',
    'delivered': 'Entregue',
    'cancelled': 'Cancelado',
}


def sanitize_header_value(value):
    """Remove quebras de linha para evitar injeção de cabeçalhos SMTP."""
    return re.sub(r'[\r\n]+', ' ', (value or '').strip())


def format_brl_cents(amount_cents):
    cents = max(0, int(amount_cents or 0))
    reais = cents // 100
    centavos = cents % 100
    formatted_reais = f'{reais:,}'.replace(',', '.')
    return f'R$ {formatted_reais},{centavos:02d}'


@dataclass(frozen=True)
class EmailSendResult:
    ok: bool
    provider: str
    message_id: str = ''
    error: str = ''


@dataclass(frozen=True)
class EmailConfig:
    provider: str = 'none'
    listmonk_base_url: str = ''
    listmonk_api_user: str = ''
    listmonk_api_token: str = ''
    listmonk_tx_template_id: int = 0
    listmonk_clients_list_id: int = 0
    sender_address: str = 'entrega@mail.astrocabala.com.br'
    timeout_seconds: float = 10.0

    @classmethod
    def from_env(cls):
        provider = (os.environ.get('EMAIL_PROVIDER') or 'none').strip().lower()
        base_url = (os.environ.get('LISTMONK_BASE_URL') or '').strip().rstrip('/')
        api_user = (os.environ.get('LISTMONK_API_USER') or '').strip()
        api_token = (os.environ.get('LISTMONK_API_TOKEN') or '').strip()
        tx_template_id = int(os.environ.get('LISTMONK_TX_TEMPLATE_ID') or 0)
        clients_list_id = int(os.environ.get('LISTMONK_CLIENTS_LIST_ID') or 0)
        sender_address = (
            os.environ.get('EMAIL_SENDER_ADDRESS') or 'entrega@mail.astrocabala.com.br'
        ).strip()
        timeout_seconds = float(os.environ.get('EMAIL_TIMEOUT_SECONDS') or 10.0)
        return cls(
            provider=provider,
            listmonk_base_url=base_url,
            listmonk_api_user=api_user,
            listmonk_api_token=api_token,
            listmonk_tx_template_id=tx_template_id,
            listmonk_clients_list_id=clients_list_id,
            sender_address=sender_address,
            timeout_seconds=timeout_seconds,
        )

    @property
    def is_configured(self):
        return (
            self.provider == 'listmonk'
            and bool(self.listmonk_base_url)
            and bool(self.listmonk_api_user)
            and bool(self.listmonk_api_token)
            and self.listmonk_tx_template_id > 0
            and bool(self.sender_address)
        )


class NullEmailProvider:
    name = 'none'

    def __init__(self, reason=''):
        self.reason = (
            reason
            or 'Provedor de e-mail não configurado (defina EMAIL_PROVIDER=listmonk e credenciais no .env).'
        )

    @property
    def is_configured(self):
        return False

    def send_transactional(
        self,
        *,
        to_email,
        to_name='',
        subject='',
        html_body='',
        alt_body='',
        sender_name='',
        reply_to='',
    ):
        return EmailSendResult(
            ok=False,
            provider=self.name,
            error=self.reason,
        )

    def sync_admin_client(
        self,
        *,
        email,
        name='',
        owner_role='astrologer',
        produtos_comprados=None,
        ultima_compra=None,
        origem='portal',
    ):
        return EmailSendResult(
            ok=False,
            provider=self.name,
            error=self.reason,
        )


class ListmonkProvider:
    name = 'listmonk'

    def __init__(self, config, *, session=None):
        self.config = config
        self.session = session or requests

    @property
    def is_configured(self):
        return self.config.is_configured

    def _auth(self):
        return (self.config.listmonk_api_user, self.config.listmonk_api_token)

    def send_transactional(
        self,
        *,
        to_email,
        to_name='',
        subject='',
        html_body='',
        alt_body='',
        sender_name='',
        reply_to='',
    ):
        recipient = (to_email or '').strip().lower()
        if not recipient or not EMAIL_RE.match(recipient):
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error='E-mail de destino inválido.',
            )

        clean_sender = sanitize_header_value(sender_name) or 'AstroCabala'
        clean_subject = sanitize_header_value(subject)
        clean_reply_to = sanitize_header_value(reply_to)

        # subscriber_mode='external' envia o e-mail transacional sem cadastrar
        # clientes de outros astrólogos white-label na base de marketing.
        payload = {
            'subscriber_email': recipient,
            'subscriber_mode': 'external',
            'template_id': self.config.listmonk_tx_template_id,
            'from_email': f'{clean_sender} <{self.config.sender_address}>',
            'subject': clean_subject,
            'content_type': 'html',
            'data': {
                'name': (to_name or '').strip(),
                'html_body': html_body,
            },
        }
        if alt_body:
            payload['altbody'] = alt_body
        if clean_reply_to and EMAIL_RE.match(clean_reply_to):
            payload['headers'] = [{'Reply-To': clean_reply_to}]

        url = f'{self.config.listmonk_base_url}/api/tx'
        try:
            response = self.session.post(
                url,
                json=payload,
                auth=self._auth(),
                timeout=self.config.timeout_seconds,
            )
            if response.status_code >= 400:
                detail = response.text[:300]
                return EmailSendResult(
                    ok=False,
                    provider=self.name,
                    error=f'Listmonk HTTP {response.status_code}: {detail}',
                )
            return EmailSendResult(ok=True, provider=self.name)
        except Exception as exc:
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error=f'Falha de conexão com o Listmonk: {exc}',
            )

    def sync_admin_client(
        self,
        *,
        email,
        name='',
        owner_role='astrologer',
        produtos_comprados=None,
        ultima_compra=None,
        origem='portal',
    ):
        """Sincroniza contato na lista privada de clientes apenas quando o dono é admin."""
        if owner_role != 'admin':
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error='Sincronização bloqueada: isolamento white-label para astrólogos.',
            )
        if self.config.listmonk_clients_list_id <= 0:
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error='LISTMONK_CLIENTS_LIST_ID não configurado.',
            )

        recipient = (email or '').strip().lower()
        if not recipient or not EMAIL_RE.match(recipient):
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error='E-mail inválido para sincronização.',
            )

        attribs = {
            'eh_cliente': True,
            'origem': origem,
            'produtos_comprados': sorted(set(produtos_comprados or ())),
        }
        if ultima_compra:
            attribs['ultima_compra'] = ultima_compra

        create_payload = {
            'email': recipient,
            'name': (name or '').strip() or recipient.split('@')[0],
            'status': 'enabled',
            'lists': [self.config.listmonk_clients_list_id],
            'preconfirm_subscriptions': True,
            'attribs': attribs,
        }
        url = f'{self.config.listmonk_base_url}/api/subscribers'

        try:
            response = self.session.post(
                url,
                json=create_payload,
                auth=self._auth(),
                timeout=self.config.timeout_seconds,
            )
            if response.status_code in (200, 201):
                data = response.json().get('data') or {}
                return EmailSendResult(
                    ok=True,
                    provider=self.name,
                    message_id=str(data.get('id') or ''),
                )

            if response.status_code == 409:
                return self._update_existing_subscriber(recipient, name, attribs)

            return EmailSendResult(
                ok=False,
                provider=self.name,
                error=f'Listmonk HTTP {response.status_code}: {response.text[:300]}',
            )
        except Exception as exc:
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error=f'Falha ao sincronizar contato no Listmonk: {exc}',
            )

    def _update_existing_subscriber(self, recipient, name, new_attribs):
        search_url = f'{self.config.listmonk_base_url}/api/subscribers'
        safe_email = recipient.replace("'", "''")
        search_resp = self.session.get(
            search_url,
            params={'query': f"subscribers.email = '{safe_email}'"},
            auth=self._auth(),
            timeout=self.config.timeout_seconds,
        )
        if search_resp.status_code >= 400:
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error=f'Falha ao buscar contato existente: HTTP {search_resp.status_code}',
            )
        results = (search_resp.json().get('data') or {}).get('results') or []
        if not results:
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error='Contato retornou conflito (409), mas não foi encontrado na busca.',
            )

        existing = results[0]
        sub_id = existing['id']
        merged_attribs = dict(existing.get('attribs') or {})
        existing_products = merged_attribs.get('produtos_comprados') or []
        combined_products = sorted(
            set(existing_products) | set(new_attribs.get('produtos_comprados') or [])
        )
        merged_attribs.update(new_attribs)
        merged_attribs['produtos_comprados'] = combined_products

        existing_list_ids = [
            item['id']
            for item in (existing.get('lists') or [])
            if isinstance(item, dict) and item.get('id')
        ]
        if self.config.listmonk_clients_list_id not in existing_list_ids:
            existing_list_ids.append(self.config.listmonk_clients_list_id)

        update_payload = {
            'email': recipient,
            'name': (name or '').strip() or existing.get('name') or recipient.split('@')[0],
            'status': existing.get('status') or 'enabled',
            'lists': existing_list_ids,
            'preconfirm_subscriptions': True,
            'attribs': merged_attribs,
        }
        update_resp = self.session.put(
            f'{self.config.listmonk_base_url}/api/subscribers/{sub_id}',
            json=update_payload,
            auth=self._auth(),
            timeout=self.config.timeout_seconds,
        )
        if update_resp.status_code >= 400:
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error=f'Falha ao atualizar contato no Listmonk: HTTP {update_resp.status_code}',
            )
        return EmailSendResult(ok=True, provider=self.name, message_id=str(sub_id))


def create_email_provider(config=None):
    resolved = config or EmailConfig.from_env()
    if resolved.is_configured:
        return ListmonkProvider(resolved)
    return NullEmailProvider()
