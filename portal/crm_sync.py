"""Sincronização opcional de pedidos próprios (owner_role='admin') com o crm-bridge do EspoCRM."""

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class CRMSyncConfig:
    bridge_url: str = ""
    bridge_token: str = ""
    timeout_seconds: float = 8.0

    @classmethod
    def from_env(cls):
        return cls(
            bridge_url=(os.environ.get("CRM_BRIDGE_URL") or "").strip().rstrip("/"),
            bridge_token=(os.environ.get("CRM_BRIDGE_TOKEN") or "").strip(),
            timeout_seconds=float(os.environ.get("CRM_BRIDGE_TIMEOUT_SECONDS") or 8.0),
        )

    @property
    def is_configured(self):
        return bool(self.bridge_url and self.bridge_token)


def sync_admin_order_to_crm(
    *,
    owner_role: str,
    order_id: str,
    order_status: str,
    client_email: str,
    client_name: str = "",
    service_type: str = "outro",
    amount_cents: int = 0,
    config=None,
    session=None,
):
    """Envia evento de pedido para o EspoCRM apenas quando o dono é admin (isolamento white-label)."""
    if (owner_role or "").strip().lower() != "admin":
        return {
            "ok": False,
            "blocked": True,
            "reason": "Isolamento white-label: clientes de outros astrólogos não entram no CRM da AstroCabala.",
        }

    cfg = config or CRMSyncConfig.from_env()
    if not cfg.is_configured:
        return {
            "ok": False,
            "skipped": True,
            "reason": "CRM_BRIDGE_URL / CRM_BRIDGE_TOKEN não configurados.",
        }

    recipient = (client_email or "").strip().lower()
    if not recipient:
        return {
            "ok": False,
            "skipped": True,
            "reason": "Atendimento sem client_email cadastrado.",
        }

    if session is not None:
        http = session
    else:
        import requests as http
    payload = {
        "owner_role": "admin",
        "order_id": str(order_id),
        "order_status": (order_status or "pending").strip().lower(),
        "client_email": recipient,
        "client_name": (client_name or "").strip(),
        "service_type": (service_type or "outro").strip().lower(),
        "amount_cents": int(amount_cents or 0),
    }

    try:
        response = http.post(
            f"{cfg.bridge_url}/webhooks/portal/order-event",
            json=payload,
            headers={
                "Authorization": f"Bearer {cfg.bridge_token}",
                "Content-Type": "application/json",
            },
            timeout=cfg.timeout_seconds,
        )
        if response.status_code >= 400:
            return {
                "ok": False,
                "error": f"crm-bridge HTTP {response.status_code}: {response.text[:250]}",
            }
        return {"ok": True, "status_code": response.status_code}
    except Exception as exc:
        return {"ok": False, "error": f"Falha ao notificar crm-bridge: {exc}"}
