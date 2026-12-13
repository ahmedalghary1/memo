from decimal import Decimal
import json
import re
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalog.models import Category, Color, Product, ProductVariant, Size
from apps.orders.models import AdminWhatsApp, Coupon, Order, OrderNotification
from apps.orders.management.commands.process_order_notifications import process_one_notification
from django.utils import timezone
from datetime import timedelta
from apps.core.models import StoreSettings


class CheckoutTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Unisex", slug="checkout-unisex")
        product = Product.objects.create(
            name="Essential", slug="essential", base_sku="E1",
            price=Decimal("700"), category=category, status="active",
        )
        color = Color.objects.create(name="أسود", slug="black", hex_code="#000000")
        size = Size.objects.create(name="M", slug="m")
        self.variant = ProductVariant.objects.create(
            product=product, color=color, size=size, sku="E1-B-M", stock_quantity=4,
        )

    def checkout_data(self, **overrides):
        data = {
            "name": "عميل كامل", "phone": "0100000000",
            "email": "guest@example.com", "governorate": "القاهرة",
            "area": "المعادي", "address": "شارع 1",
            "details": "الدور 2، شقة 4", "notes": "",
            "shipping_method": "standard", "payment_method": "cash",
        }
        data.update(overrides)
        return data

    def test_empty_cart_redirects(self):
        self.assertRedirects(self.client.get(reverse("checkout:checkout")), reverse("cart:detail"))

    def test_guest_checkout_creates_snapshot_and_decrements_stock(self):
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 2})
        response = self.client.post(reverse("checkout:checkout"), self.checkout_data())
        order = Order.objects.get(customer_email="guest@example.com")
        self.variant.refresh_from_db()
        self.assertRedirects(response, reverse("checkout:success", args=[order.order_number]))
        self.assertEqual(order.items.get().variant_sku, "E1-B-M")
        self.assertEqual(self.variant.stock_quantity, 2)
        self.assertEqual(order.grand_total, Decimal("1470"))
        self.assertEqual(order.status, "pending_confirmation")

    def test_checkout_supports_variant_without_color_or_size(self):
        plain_variant = ProductVariant.objects.create(
            product=self.variant.product, stock_quantity=3,
        )
        self.client.post(reverse("cart:add"), {"variant_id": plain_variant.pk, "quantity": 1})
        response = self.client.post(reverse("checkout:checkout"), self.checkout_data(email="plain@example.com"))
        order = Order.objects.get(customer_email="plain@example.com")
        item = order.items.get()
        self.assertRedirects(response, reverse("checkout:success", args=[order.order_number]))
        self.assertEqual(item.color_name, "")
        self.assertEqual(item.size_name, "")
        self.assertTrue(item.variant_sku)

    def add_admin(self):
        user = User.objects.create_superuser("owner")
        return AdminWhatsApp.objects.create(user=user, number="201112345678")

    @patch("apps.orders.management.commands.process_order_notifications.send_admin_alert", return_value=True)
    def test_admin_alert_is_queued_and_sent_by_worker(self, mocked_send):
        contact = self.add_admin()
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        self.client.post(reverse("checkout:checkout"), self.checkout_data())
        order = Order.objects.get(customer_email="guest@example.com")
        self.assertTrue(OrderNotification.objects.filter(order=order, sent_at__isnull=True).exists())
        mocked_send.assert_not_called()
        self.assertTrue(process_one_notification())
        mocked_send.assert_called_once_with(order, contact)
        notification = OrderNotification.objects.get(order=order)
        self.assertIsNotNone(notification.sent_at)

    @patch("apps.orders.management.commands.process_order_notifications.send_admin_alert", return_value=False)
    def test_whatsapp_failure_does_not_roll_back_order(self, mocked_send):
        contact = self.add_admin()
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        response = self.client.post(reverse("checkout:checkout"), self.checkout_data())
        order = Order.objects.get(customer_email="guest@example.com")
        self.assertRedirects(response, reverse("checkout:success", args=[order.order_number]))
        self.assertTrue(process_one_notification())
        mocked_send.assert_called_once_with(order, contact)
        notification = order.notifications.get()
        self.assertEqual(notification.attempts, 1)
        self.assertIsNone(notification.sent_at)

    @override_settings(
        WHATSAPP_PROVIDER="meta",
        WHATSAPP_TEST_MODE=True, WHATSAPP_TEST_RECIPIENT="01512345678",
        EVOLUTION_API_URL="http://evolution:8080", EVOLUTION_INSTANCE="memo-store",
        EVOLUTION_API_KEY="test-key", PUBLIC_ORIGIN="https://shop.example",
    )
    @patch("apps.orders.whatsapp.meta.urlopen")
    @patch("apps.orders.whatsapp.services.urlopen")
    def test_evolution_sends_one_detailed_alert_only_to_admin(self, http, meta):
        self.add_admin()
        http.return_value.__enter__.return_value.read.return_value = b'{"key":{"id":"alert-1"}}'
        other = Product.objects.create(
            name="Tee", name_ar="تيشيرت", slug="tee", base_sku="E2",
            price=100, category=self.variant.product.category, status="active",
        )
        plain = ProductVariant.objects.create(product=other, stock_quantity=1)
        for variant, qty in ((self.variant, 2), (plain, 1)):
            self.client.post(reverse("cart:add"), {"variant_id": variant.pk, "quantity": qty})
        self.client.post(reverse("checkout:checkout"), self.checkout_data(
            phone="01012345678", shipping_method="express", notes="اتصل قبل الوصول",
        ))
        order = Order.objects.get()
        http.assert_not_called()
        self.assertTrue(process_one_notification())
        self.assertFalse(process_one_notification())
        meta.assert_not_called()
        http.assert_called_once()
        request = http.call_args.args[0]
        self.assertEqual(request.full_url, "http://evolution:8080/message/sendText/memo-store")
        self.assertEqual(request.get_header("Apikey"), "test-key")
        self.assertEqual(request.get_header("Origin"), "http://web:8000")
        payload = json.loads(request.data)
        self.assertEqual(payload["number"], "201112345678")
        self.assertFalse(payload["linkPreview"])
        for value in (
            f"https://shop.example/dashboard/orders/{order.order_number}/", "https://wa.me/201012345678",
            "عميل كامل", "المعادي", "الدور 2، شقة 4", "اتصل قبل الوصول", "سريع", "الدفع عند الاستلام",
            "Essential", "اللون أسود", "المقاس M", "E1-B-M", "2 × 700.00 = 1,400.00",
            "تيشيرت", "https://shop.example/shop/product/essential/?color=black",
            "https://shop.example/shop/product/tee/", "1,620.00",
        ):
            self.assertIn(value, payload["text"])
        order.refresh_from_db()
        self.assertIsNone(order.whatsapp_confirmation_sent_at)
        self.assertIsNotNone(order.notifications.get().sent_at)

    @override_settings(WHATSAPP_ADMIN_NUMBER="201112345678", WHATSAPP_PROVIDER="legacy")
    def test_no_customer_fallback_when_disabled(self):
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        self.client.post(reverse("checkout:checkout"), self.checkout_data())
        self.assertTrue(Order.objects.exists())
        self.assertFalse(OrderNotification.objects.exists())
        self.assertFalse(process_one_notification())

    def test_expired_coupon_is_rejected_at_checkout(self):
        coupon = Coupon.objects.create(code="SAVE", discount_type="fixed", value=50, starts_at=timezone.now()-timedelta(days=2), ends_at=timezone.now()+timedelta(days=1))
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        self.client.post(reverse("cart:coupon"), {"code": "SAVE"})
        coupon.ends_at = timezone.now()-timedelta(seconds=1)
        coupon.save(update_fields=["ends_at"])
        response = self.client.post(reverse("checkout:checkout"), self.checkout_data())
        self.assertRedirects(response, reverse("cart:detail"))
        self.assertFalse(Order.objects.exists())
        self.assertNotIn("memo_coupon", self.client.session)

    def test_exhausted_coupon_is_rejected_at_checkout(self):
        coupon = Coupon.objects.create(code="LAST", discount_type="fixed", value=50, starts_at=timezone.now()-timedelta(days=1), ends_at=timezone.now()+timedelta(days=1), usage_limit=1)
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        self.client.post(reverse("cart:coupon"), {"code": "LAST"})
        coupon.uses = 1
        coupon.save(update_fields=["uses"])
        response = self.client.post(reverse("checkout:checkout"), self.checkout_data())
        self.assertRedirects(response, reverse("cart:detail"))
        self.assertFalse(Order.objects.exists())

    def test_guest_checkout_requires_complete_contact_and_address(self):
        self.client.cookies["django_language"] = "ar"
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        response = self.client.post(reverse("checkout:checkout"), self.checkout_data(email="", details=""))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "هذا الحقل مطلوب", count=1)
        self.assertFalse(Order.objects.exists())

    def test_checkout_exposes_machine_readable_total_for_javascript(self):
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        response = self.client.get(reverse("checkout:checkout"))
        html = response.content.decode()
        match = re.search(r'data-order-total="([^"]+)"', html)
        self.assertIsNotNone(match)
        self.assertEqual(Decimal(match.group(1)), Decimal("700"))

    def test_checkout_normalizes_arabic_digits_before_saving(self):
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        data = self.checkout_data(phone="٠١٠١٢٣٤٥٦٧٨", details="الدور ٢، شقة ٤")
        self.client.post(reverse("checkout:checkout"), data)
        order = Order.objects.get(customer_email="guest@example.com")
        self.assertEqual(order.customer_phone, "01012345678")
        self.assertEqual(order.address_details, "الدور 2، شقة 4")

    def test_buy_now_redirects_to_checkout_with_variant_in_cart(self):
        response = self.client.post(
            reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1, "buy_now": "1"},
        )
        self.assertRedirects(response, reverse("checkout:checkout"))
        self.assertEqual(self.client.session["memo_cart"][str(self.variant.pk)], 1)

    def test_checkout_uses_dashboard_shipping_prices(self):
        settings = StoreSettings.load()
        settings.standard_shipping = Decimal("85")
        settings.express_shipping = Decimal("145")
        settings.save()
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        response = self.client.post(
            reverse("checkout:checkout"),
            self.checkout_data(details="", shipping_method="express"),
        )
        order = Order.objects.get(customer_email="guest@example.com")
        self.assertRedirects(response, reverse("checkout:success", args=[order.order_number]))
        self.assertEqual(order.shipping_total, Decimal("145"))
        self.assertEqual(order.grand_total, Decimal("845"))

    def test_checkout_keeps_unlimited_cart_when_stock_has_sold_out(self):
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 1})
        self.variant.stock_quantity = 0
        self.variant.save(update_fields=["stock_quantity"])
        response = self.client.get(reverse("checkout:checkout"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_checkout_rejects_quantity_above_recorded_stock(self):
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 25})
        response = self.client.post(reverse("checkout:checkout"), self.checkout_data())
        self.variant.refresh_from_db()
        self.assertRedirects(response, reverse("cart:detail"))
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.variant.stock_quantity, 4)

    def test_checkout_rechecks_stock_after_item_was_added(self):
        self.client.post(reverse("cart:add"), {"variant_id": self.variant.pk, "quantity": 2})
        self.variant.stock_quantity = 1
        self.variant.save(update_fields=["stock_quantity"])
        response = self.client.post(reverse("checkout:checkout"), self.checkout_data())
        self.assertRedirects(response, reverse("cart:detail"))
        self.assertFalse(Order.objects.exists())
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 1)
