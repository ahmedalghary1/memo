from django.contrib import messages
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from apps.cart.services import Cart
from apps.catalog.models import InventoryMovement, ProductVariant
from apps.orders.models import Coupon, Order, OrderEvent, OrderItem, OrderNotification
from apps.core.models import StoreSettings
from .forms import CheckoutForm

@transaction.atomic
def checkout(request):
    cart = Cart(request)
    if not cart.count: messages.info(request, "Your bag is empty."); return redirect("cart:detail")
    store_settings = StoreSettings.load()
    initial = {}
    addresses = []
    if request.user.is_authenticated:
        addresses = list(request.user.addresses.all().order_by("-is_default", "id"))
        initial = {"name": request.user.get_full_name(), "email": request.user.email}
        default_address = next((address for address in addresses if address.is_default), None)
        if default_address:
            initial.update({"name": default_address.name, "phone": default_address.phone, "governorate": default_address.governorate, "area": default_address.area, "address": default_address.address_line, "details": ", ".join(part for part in [default_address.building and f"Building {default_address.building}", default_address.floor and f"Floor {default_address.floor}", default_address.apartment and f"Apartment {default_address.apartment}"] if part), "notes": default_address.notes})
    form = CheckoutForm(request.POST or None, initial=initial, store_settings=store_settings)
    shipping = store_settings.standard_shipping
    if request.method == "POST" and form.is_valid():
        items = list(cart)
        locked = {v.pk: v for v in ProductVariant.objects.select_for_update().filter(pk__in=[x["variant"].pk for x in items])}
        if any(
            item["variant"].pk not in locked
            or not locked[item["variant"].pk].is_active
            or locked[item["variant"].pk].stock_quantity < item["quantity"]
            for item in items
        ):
            messages.error(request, "Stock changed before checkout. Review the available quantities and try again.")
            return redirect("cart:detail")
        shipping = store_settings.express_shipping if form.cleaned_data["shipping_method"] == "express" else store_settings.standard_shipping
        coupon_id = request.session.get(Cart.COUPON_KEY)
        coupon = Coupon.objects.select_for_update().filter(pk=coupon_id).first() if coupon_id else None
        if coupon_id:
            try:
                cart.validate_coupon(coupon)
            except ValueError as exc:
                request.session.pop(Cart.COUPON_KEY, None)
                request.session.modified = True
                messages.error(request, str(exc))
                return redirect("cart:detail")
        data = form.cleaned_data
        order = Order.objects.create(
            user=request.user if request.user.is_authenticated else None, status="pending_confirmation",
            subtotal=cart.subtotal, discount_total=cart.discount, shipping_total=shipping,
            grand_total=cart.total + shipping, coupon=coupon, shipping_method=data["shipping_method"],
            customer_name=data["name"], customer_phone=data["phone"], customer_email=data["email"],
            governorate=data["governorate"], area=data["area"], address_line=data["address"],
            address_details=data["details"], notes=data["notes"], payment_method=data["payment_method"],
        )
        for item in items:
            variant = locked[item["variant"].pk]
            ProductVariant.objects.filter(pk=variant.pk).update(stock_quantity=F("stock_quantity") - item["quantity"])
            image = item["product"].primary_image
            OrderItem.objects.create(order=order, variant=variant, product_name=item["product"].name, product_name_ar=item["product"].name_ar, variant_sku=variant.sku, size_name=variant.size.name if variant.size else "", size_name_ar=variant.size.name_ar if variant.size else "", color_name=variant.color.name if variant.color else "", color_name_ar=variant.color.name_ar if variant.color else "", unit_price=item["unit_price"], quantity=item["quantity"], line_total=item["total"], product_image=image.optimized_url if image else "")
            InventoryMovement.objects.create(variant=variant, movement_type="out", quantity=-item["quantity"], reference=order.order_number, note="New order")
        OrderEvent.objects.create(order=order, status="pending_confirmation", note="Order received and awaiting confirmation")
        if coupon:
            Coupon.objects.filter(pk=coupon.pk).update(uses=F("uses") + 1)
        OrderNotification.queue_for_admins(order)
        cart.clear(); request.session["last_order"] = order.order_number
        return redirect("checkout:success", order_number=order.order_number)
    return render(request, "checkout/checkout.html", {"form": form, "cart": cart, "shipping": shipping, "addresses": addresses})

def success(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    if request.user.is_authenticated:
        if order.user_id and order.user_id != request.user.id: return redirect("accounts:dashboard")
        if not order.user_id and request.session.get("last_order") != order_number: return redirect("core:home")
    elif request.session.get("last_order") != order_number:
        return redirect("core:home")
    return render(request, "checkout/success.html", {"order": order})
