from io import StringIO
from unittest.mock import patch
from django.contrib.auth.models import Group, Permission, User

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .management.commands.process_order_notifications import process_one_notification
from .models import AdminWhatsApp, Order, OrderNotification, WhatsAppWebhookEvent
from .whatsapp.services import EvolutionAPIClient, EvolutionAPIError


@override_settings(
    EVOLUTION_API_KEY="test-key",
    EVOLUTION_INSTANCE="memo-store", EVOLUTION_API_URL="http://evolution:8080",
)
class AdminWhatsAppTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser("owner")
        self.contact = AdminWhatsApp.objects.create(user=self.owner, number="201212345678")
        self.order = Order.objects.create(
            customer_name="Buyer", customer_phone="01012345678", subtotal=100, grand_total=100,
        )

    @patch.object(EvolutionAPIClient, "_post")
    def test_three_active_admins_with_independent_retries(self, post):
        permission = Permission.objects.get(codename="manage_orders")
        operator = User.objects.create_user("operator")
        operator.user_permissions.add(permission)
        group = Group.objects.create(name="Orders")
        group.permissions.add(permission)
        manager = User.objects.create_user("manager")
        manager.groups.add(group)
        inactive = User.objects.create_superuser("inactive", is_active=False)
        staff = User.objects.create_user("staff", is_staff=True)
        User.objects.create_superuser("no_number")
        for i, user in enumerate([operator, manager, inactive, staff]):
            AdminWhatsApp.objects.create(user=user, number=f"20100000000{i}")
        OrderNotification.queue_for_admins(self.order)
        self.assertEqual(set(self.order.notifications.values_list("recipient_id", flat=True)),
                         {self.owner.pk, operator.pk, manager.pk})
        post.side_effect = [{"key": {"id": "one"}}, EvolutionAPIError("offline"),
                            {"key": {"id": "three"}}, {"key": {"id": "two"}}]
        for _ in range(3):
            self.assertTrue(process_one_notification())
        self.assertFalse(process_one_notification())
        failed = self.order.notifications.get(sent_at__isnull=True)
        self.assertEqual(failed.recipient, operator)
        failed.next_attempt_at = timezone.now()
        failed.save()
        self.assertTrue(process_one_notification())
        self.assertFalse(process_one_notification())
        self.assertEqual([c.args[1]["number"] for c in post.call_args_list],
                         ["201212345678", "201000000000", "201000000001", "201000000000"])

    @patch.object(EvolutionAPIClient, "_post")
    def test_revocation_after_checkout_blocks_delivery(self, post):
        operator = User.objects.create_user("operator")
        operator.user_permissions.add(Permission.objects.get(codename="manage_orders"))
        AdminWhatsApp.objects.create(user=operator, number="201000000000")
        OrderNotification.queue_for_admins(self.order)
        operator.user_permissions.clear()
        self.owner.is_active = False
        self.owner.save()
        self.assertTrue(process_one_notification())
        self.assertTrue(process_one_notification())
        self.assertFalse(process_one_notification())
        self.assertEqual(self.order.notifications.filter(skipped_at__isnull=False).count(), 2)
        post.assert_not_called()

    @patch.object(EvolutionAPIClient, "_post")
    def test_skip_legacy_backlog_and_cancelled_orders(self, post):
        entry = OrderNotification.objects.create(order=self.order)
        self.assertFalse(process_one_notification())
        entry.is_admin_alert = True
        entry.recipient = self.owner
        entry.save()
        for status in ("cancelled", "returned"):
            self.order.status = status
            self.order.save()
            self.assertFalse(process_one_notification())
        post.assert_not_called()

    @patch.object(EvolutionAPIClient, "_post")
    def test_retries_without_marking_sent_on_empty_response(self, post):
        entry = OrderNotification.objects.create(order=self.order, recipient=self.owner, is_admin_alert=True)
        post.side_effect = [{}, {"key": {"id": "accepted"}}]
        self.assertTrue(process_one_notification())
        entry.refresh_from_db()
        self.assertIsNone(entry.sent_at)
        self.assertGreater(entry.next_attempt_at, timezone.now())
        self.assertFalse(process_one_notification())
        entry.next_attempt_at = timezone.now()
        entry.save()
        self.assertTrue(process_one_notification())
        entry.refresh_from_db()
        self.assertEqual(entry.attempts, 2)
        self.assertIsNotNone(entry.sent_at)
        self.assertEqual(entry.last_error, "")
        for attempt in post.call_args_list:
            self.assertEqual(attempt.args[1]["number"], "201212345678")

    @patch.object(EvolutionAPIClient, "_post")
    def test_rejects_recipient_lists_and_jids(self, post):
        for value in ("", "01012345678,01112345678", "201212345678@lid", "123", "201XXXXXXXXX"):
            with self.subTest(number=value):
                self.contact.number = value
                with self.assertRaises(ValueError):
                    EvolutionAPIClient().send_admin_text(self.contact, "test")
        post.assert_not_called()

    @override_settings(EVOLUTION_WEBHOOK_SECRET="old-secret", WHATSAPP_PROVIDER="legacy")
    def test_old_webhook_cannot_trigger_customer_replies(self):
        for headers in ({"HTTP_X_WEBHOOK_SECRET": "old-secret"}, {"HTTP_X_HUB_SIGNATURE_256": "sha256=old"}):
            result = self.client.post(reverse("whatsapp:webhook"), {}, content_type="application/json", **headers)
            self.assertEqual(result.status_code, 404)
        self.assertFalse(WhatsAppWebhookEvent.objects.exists())

    @patch("apps.orders.whatsapp.services.urlopen")
    def test_fetch_instances_includes_allowed_origin(self, http):
        http.return_value.__enter__.return_value.read.return_value = b'[{"name":"memo-store"}]'
        self.assertFalse(EvolutionAPIClient().ensure_instance())
        request = http.call_args.args[0]
        self.assertEqual(request.full_url, "http://evolution:8080/instance/fetchInstances")
        self.assertEqual(request.get_header("Origin"), "http://web:8000")
        self.assertEqual(request.get_header("Apikey"), "test-key")

    @patch.object(EvolutionAPIClient, "_request")
    def test_pairing_uses_baileys_without_webhook(self, request):
        request.side_effect = [[], {}, {"instance": {"state": "connecting"}}, {"code": "private-code"}]
        output = StringIO()
        call_command("admin_whatsapp", "--qr", stdout=output)
        self.assertEqual([c.args[1] for c in request.call_args_list], [
            "instance/fetchInstances", "instance/create", "instance/connectionState", "instance/connect",
        ])
        self.assertEqual(request.call_args_list[1].args[2], {
            "instanceName": "memo-store", "qrcode": True, "integration": "WHATSAPP-BAILEYS",
        })
        self.assertIn("█", output.getvalue())
        self.assertNotIn("private-code", output.getvalue())

    @patch.object(EvolutionAPIClient, "_request")
    def test_test_command_requires_connection_and_sends_no_customer_data(self, request):
        request.side_effect = [{"state": "close"}, {"instance": {"state": "open"}}, {"key": {"id": "test"}}]
        with self.assertRaises(CommandError):
            call_command("admin_whatsapp", "--test", stdout=StringIO())
        call_command("admin_whatsapp", "--test", stdout=StringIO())
        self.assertEqual(request.call_count, 3)
        payload = request.call_args.args[2]
        self.assertEqual(payload["number"], "201212345678")
        self.assertNotIn(self.order.customer_phone, payload["text"])
        self.assertNotIn(self.order.customer_name, payload["text"])
