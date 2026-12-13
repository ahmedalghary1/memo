"""Private Evolution alerts for store administrators."""
import logging
import re
from textwrap import shorten

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.core.numbers import latin_digits

from .services import EvolutionAPIClient

logger = logging.getLogger(__name__)


def customer_chat_url(phone):
    digits = latin_digits(phone).strip().removeprefix("+").removeprefix("00")
    if re.fullmatch(r"01[0125][0-9]{8}", digits):
        digits = "20" + digits[1:]
    elif re.fullmatch(r"1[0125][0-9]{8}", digits):
        digits = "20" + digits
    if re.fullmatch(r"[1-9][0-9]{7,14}", digits):
        return f"https://wa.me/{digits}"
    return ""


def build_admin_alert(order):
    origin = settings.PUBLIC_ORIGIN.rstrip("/")
    dashboard = reverse("dashboard:order_detail", args=[order.order_number])
    address = " - ".join(" ".join(part.split()) for part in (
        order.governorate, order.area, order.address_line, order.address_details,
    ) if part)
    payment = "الدفع عند الاستلام" if order.payment_method == "cash" else order.payment_method
    shipping = f" ({order.get_shipping_method_display()})" if order.shipping_method else ""
    lines = [
        f"*طلب جديد من {settings.STORE_NAME}* • {order.order_number}",
        f"{timezone.localtime(order.created_at):%d/%m/%Y %H:%M} • {order.get_status_display()}",
        f"*الإجمالي {order.grand_total:,.2f} ج.م* • {payment}",
        f"إدارة الطلب\n{origin}{dashboard}",
        "",
        f"*العميل* {' '.join(order.customer_name.split())} • {order.customer_phone}",
    ]
    if chat := customer_chat_url(order.customer_phone):
        lines.append(f"مراسلة العميل\n{chat}")
    if order.customer_email:
        lines.append(order.customer_email)
    lines.append(f"التوصيل إلى {address}")
    if order.notes.strip():
        lines.append(f"ملاحظات العميل «{shorten(order.notes, width=400, placeholder='…')}»")
    lines.extend([
        "",
        f"المنتجات {order.subtotal:,.2f} ج.م • الخصم {order.discount_total:,.2f} ج.م",
        f"الشحن{shipping} {order.shipping_total:,.2f} ج.م",
    ])
    items = order.items.select_related("variant__product__category", "variant__color").order_by("pk")
    for index, item in enumerate(items, 1):
        color = item.color_name_ar or item.color_name
        size = item.size_name_ar or item.size_name
        lines.extend(["", f"*{index}. {item.product_name_ar or item.product_name}*"])
        options = [f"SKU {item.variant_sku}"]
        if color:
            options.append(f"اللون {color}")
        if size:
            options.append(f"المقاس {size}")
        lines.extend([
            " • ".join(options),
            f"الكمية {item.quantity} × {item.unit_price:,.2f} = {item.line_total:,.2f} ج.م",
        ])
        if item.variant_id and (path := item.variant.storefront_url()):
            lines.append(origin + path)
    return "\n".join(lines)


def send_admin_alert(order, contact):
    try:
        EvolutionAPIClient().send_admin_text(contact, build_admin_alert(order))
    except Exception as exc:
        # Provider responses and order data may contain personal information.
        logger.warning("Admin alert failed for order_id=%s user_id=%s (%s)", order.pk, contact.user_id, type(exc).__name__)
        return False
    logger.info("Evolution accepted admin alert for order_id=%s user_id=%s", order.pk, contact.user_id)
    return True
