"""Testes unitários do conector opcional portal/crm_sync.py (isolamento white-label)."""

import unittest

from portal.crm_sync import CRMSyncConfig, sync_admin_order_to_crm


class FakeResponse:
    def __init__(self, status_code=200, text="ok"):
        self.status_code = status_code
        self.text = text


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, *, json=None, headers=None, timeout=None):
        self.calls.append(
            {
                "url": url,
                "json": json,
                "headers": headers,
                "timeout": timeout,
            }
        )
        return FakeResponse(200, '{"ok": true}')


class TestCRMSync(unittest.TestCase):
    def setUp(self):
        self.config = CRMSyncConfig(
            bridge_url="http://astrocabala-crm-bridge:8091",
            bridge_token="secret-token",
        )

    def test_blocks_non_admin_white_label(self):
        session = FakeSession()
        for role in ("astrologer", "", None):
            result = sync_admin_order_to_crm(
                owner_role=role,
                order_id="42",
                order_status="paid",
                client_email="cliente@marina.com",
                client_name="Ana",
                service_type="mapa_natal",
                amount_cents=24900,
                config=self.config,
                session=session,
            )
            self.assertFalse(result["ok"])
            self.assertTrue(result["blocked"])
        self.assertEqual(len(session.calls), 0)

    def test_skips_when_not_configured(self):
        session = FakeSession()
        result = sync_admin_order_to_crm(
            owner_role="admin",
            order_id="42",
            order_status="paid",
            client_email="joao@example.com",
            config=CRMSyncConfig(),
            session=session,
        )
        self.assertFalse(result["ok"])
        self.assertTrue(result["skipped"])
        self.assertEqual(len(session.calls), 0)

    def test_sends_admin_order_event(self):
        session = FakeSession()
        result = sync_admin_order_to_crm(
            owner_role="admin",
            order_id="42",
            order_status="delivered",
            client_email="JOAO@example.com ",
            client_name="João",
            service_type="astrocartografia",
            amount_cents=29900,
            config=self.config,
            session=session,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(len(session.calls), 1)
        call = session.calls[0]
        self.assertEqual(
            call["url"],
            "http://astrocabala-crm-bridge:8091/webhooks/portal/order-event",
        )
        self.assertEqual(call["headers"]["Authorization"], "Bearer secret-token")
        self.assertEqual(call["json"]["owner_role"], "admin")
        self.assertEqual(call["json"]["client_email"], "joao@example.com")
        self.assertEqual(call["json"]["order_status"], "delivered")


if __name__ == "__main__":
    unittest.main()
