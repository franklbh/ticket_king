import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.services.public_catalog import PublicCatalogService
from app.services.reservations import _validate_capacity
from test_reservations import checkout_order


class ChristmasClosureTests(unittest.IsolatedAsyncioTestCase):
    async def test_christmas_has_no_slots_for_any_event(self):
        service = PublicCatalogService()
        with patch("app.services.public_catalog.SessionLocal") as database:
            for event in ("1", "terracotta-warriors", "gulu-mecha"):
                self.assertEqual(await service.available_slots(event, "2026-12-25"), [])
            database.assert_not_called()

    async def test_stale_cart_cannot_reserve_christmas(self):
        checkout = checkout_order()
        checkout.items[0].slot_date = "2026-12-25"
        with self.assertRaises(HTTPException) as raised:
            await _validate_capacity(checkout)
        self.assertEqual(raised.exception.status_code, 409)

    async def test_neighboring_dates_and_other_years_are_not_closed(self):
        service = PublicCatalogService()
        with patch("app.services.public_catalog.SessionLocal", None):
            for day in ("2026-12-24", "2026-12-26", "2027-12-25"):
                with self.assertRaises(HTTPException) as raised:
                    await service.available_slots("1", day)
                self.assertEqual(raised.exception.status_code, 503)
