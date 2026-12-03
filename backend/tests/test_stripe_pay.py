import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import stripe
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from app.api.routes import stripe_pay


class StripePaymentTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.add_middleware(CORSMiddleware, allow_origins=["https://www.vrvr.show"])
        app.include_router(stripe_pay.router, prefix="/api/v1")
        self.client = TestClient(app)
        self.payload = {"amount": 2595, "reservationId": "existing-reservation"}
        self.reservation = {"id": "existing-reservation", "order_number": "ORDER-1"}

    def test_dashboard_managed_methods_create_and_attach_payment(self):
        intent = SimpleNamespace(id="pi_example", client_secret="example-secret")
        with (
            patch.object(stripe_pay, "_stripe", return_value=stripe),
            patch.object(stripe_pay, "get_active_reservation", new_callable=AsyncMock, return_value=self.reservation),
            patch.object(stripe.PaymentIntent, "create", return_value=intent) as create,
            patch.object(stripe_pay, "attach_payment", new_callable=AsyncMock, return_value={"id": "existing-reservation"}) as attach,
        ):
            response = self.client.post("/api/v1/stripe/payment-intent", json=self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["payment_intent_id"], "pi_example")
        self.assertNotIn("payment_method_types", create.call_args.kwargs)
        self.assertEqual(create.call_args.kwargs["amount"], 2595)
        self.assertEqual(create.call_args.kwargs["currency"], "cad")
        attach.assert_awaited_once_with(
            "existing-reservation", provider="stripe", method="card",
            provider_reference="pi_example", payment_intent_id="pi_example",
        )

    def test_stripe_failure_returns_readable_json_with_cors_without_attaching(self):
        with (
            patch.object(stripe_pay, "_stripe", return_value=stripe),
            patch.object(stripe_pay, "get_active_reservation", new_callable=AsyncMock, return_value=self.reservation),
            patch.object(stripe.PaymentIntent, "create", side_effect=stripe.InvalidRequestError("provider-private-error", "payment_method_types")),
            patch.object(stripe_pay, "attach_payment", new_callable=AsyncMock) as attach,
        ):
            response = self.client.post(
                "/api/v1/stripe/payment-intent", json=self.payload,
                headers={"Origin": "https://www.vrvr.show"},
            )
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.headers["access-control-allow-origin"], "https://www.vrvr.show")
        self.assertIn("Unable to initialize card payment", response.json()["detail"])
        self.assertNotIn("provider-private-error", response.text)
        attach.assert_not_awaited()
