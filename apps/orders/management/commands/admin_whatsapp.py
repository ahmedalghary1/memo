from io import StringIO

import qrcode
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.orders.models import AdminWhatsApp
from apps.orders.whatsapp.services import EvolutionAPIClient, EvolutionAPIError


class Command(BaseCommand):
    help = "Check the Evolution connection, pair the sender, or test active dashboard recipients."

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--qr", action="store_true", help="Create the instance if needed and display its QR.")
        mode.add_argument("--test", action="store_true", help="Send each eligible admin a test without customer data.")

    def handle(self, *args, **options):
        client = EvolutionAPIClient()
        if not client.configured:
            raise CommandError("Check EVOLUTION_API_URL, EVOLUTION_INSTANCE and EVOLUTION_API_KEY.")
        try:
            contacts = list(AdminWhatsApp.eligible().select_related("user"))
            self.stdout.write(f"Instance {client.instance} | Active recipients {len(contacts)}")
            for contact in contacts:
                self.stdout.write(f"{contact.user.username} ****{contact.number[-4:]}")
            if options["qr"]:
                client.ensure_instance()
            state = client.connection_state()
            self.stdout.write(f"Connection {state}")
            if state != "open":
                if not options["qr"]:
                    raise CommandError("Sender disconnected. Run admin_whatsapp --qr.")
                code = client.pairing_code()
                if not code:
                    raise CommandError("QR not ready. Retry admin_whatsapp --qr in a few seconds.")
                qr = qrcode.QRCode()
                qr.add_data(code)
                output = StringIO()
                qr.print_ascii(out=output, invert=True)
                self.stdout.write("Scan now from WhatsApp > Linked devices. Use a dark terminal. Keep this QR private.")
                self.stdout.write(output.getvalue())
                return
            if options["test"]:
                if not contacts:
                    raise CommandError("No eligible recipients. Add WhatsApp numbers in Dashboard > Team.")
                failed = []
                for contact in contacts:
                    try:
                        client.send_admin_text(contact, f"✅ اختبار إشعارات الطلبات لإدارة {settings.STORE_NAME}. هذه رسالة تجريبية فقط.")
                    except (ValueError, EvolutionAPIError):
                        failed.append(contact.user.username)
                    else:
                        self.stdout.write(self.style.SUCCESS(f"Test accepted for {contact.user.username}."))
                if failed:
                    raise CommandError(f"Test failed for {', '.join(failed)}.")
        except (ValueError, EvolutionAPIError) as exc:
            raise CommandError(str(exc)) from exc
