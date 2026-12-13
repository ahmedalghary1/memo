import logging
import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import close_old_connections, transaction
from django.utils import timezone

from apps.orders.models import AdminWhatsApp, OrderNotification
from apps.orders.whatsapp.admin_alerts import send_admin_alert

logger = logging.getLogger(__name__)


def process_one_notification():
    with transaction.atomic():
        notification = (OrderNotification.objects.select_for_update(skip_locked=True, of=("self",))
                        .select_related("order")
                        .filter(is_admin_alert=True, recipient__isnull=False, skipped_at__isnull=True,
                                sent_at__isnull=True, next_attempt_at__lte=timezone.now())
                        .exclude(order__status__in=["cancelled", "returned"])
                        .order_by("next_attempt_at", "pk").first())
        if notification is None:
            return False
        # Re-check permissions and the current number before every attempt.
        contact = AdminWhatsApp.eligible().filter(user_id=notification.recipient_id).first()
        if contact is None:
            notification.skipped_at = timezone.now()
            notification.last_error = "Administrator no longer eligible"
            notification.save(update_fields=["skipped_at", "last_error"])
            return True
        sent = send_admin_alert(notification.order, contact)
        notification.attempts += 1
        if sent:
            notification.sent_at = timezone.now()
            notification.last_error = ""
        else:
            notification.last_error = "Could not confirm Evolution accepted the admin alert"
            notification.next_attempt_at = timezone.now() + timedelta(seconds=min(3600, 30 * 2 ** min(notification.attempts, 7)))
            logger.warning("Order notification retry scheduled for order_id=%s", notification.order_id)
        notification.save(update_fields=["attempts", "sent_at", "last_error", "next_attempt_at"])
        return True


class Command(BaseCommand):
    help = "Send new order alerts to active dashboard administrators."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        if options["once"]:
            process_one_notification()
            return
        while True:
            try:
                close_old_connections()
                processed = process_one_notification()
            except Exception:
                logger.exception("Order notification worker error")
                processed = False
            if not processed:
                time.sleep(2)
