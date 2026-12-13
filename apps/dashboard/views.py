from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Count, F, Max, Prefetch, Q, Sum, prefetch_related_objects
from django.db import IntegrityError, transaction
from django.db.models.functions import TruncDate
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from django.core.paginator import Paginator
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
import csv
from .product_excel import export_products, import_products
from apps.accounts.forms import UserPhoneForm

from apps.catalog.models import Category, Collection, Color, InventoryMovement, Product, ProductImage, ProductVariant, Size
from apps.marketing.models import NewsletterSubscriber
from apps.core.models import ContactMessage, InfoPageContent, OfferBanner, StoreSettings
from apps.orders.models import Coupon, Order, OrderEvent, OrderItem
from .forms import (
    CategoryForm, CollectionForm, ColorForm, ContactMessageStatusForm, CouponForm,
    NewsletterSubscriberForm, OrderDetailsForm, OrderWorkflowForm, ProductForm as ProductDashboardForm,
    ProductImageForm, ProductVariantForm, SizeForm, StoreSettingsForm, TeamMemberForm,
    OfferBannerForm, InfoPageContentForm, ProductColorImagesFormSet, ProductImageFormSet, ProductVariantFormSet, QuickColorForm,
)


SECTION_CONFIG = {
    "offers": {
        "title": "بانرات العروض", "label": "OFFERS", "model": OfferBanner, "form": OfferBannerForm,
        "fields": ["title_ar", "sort_order", "is_active"], "search": ["title_ar", "title_en"],
    },
    "pages": {
        "title": "محتوى الصفحات", "label": "SITE PAGES", "model": InfoPageContent,
        "form": InfoPageContentForm, "fields": ["page", "title", "updated_at"],
        "search": ["title", "intro", "body"], "creatable": False,
    },
    "categories": {
        "title": "الفئات", "label": "CATEGORY STRUCTURE", "model": Category, "form": CategoryForm,
        "fields": ["display_name", "parent", "is_active", "sort_order"], "search": ["name", "slug", "parent__name"],
        "queryset": lambda: Category.objects.select_related("parent", "parent__parent"),
    },
    "collections": {
        "title": "المجموعات", "label": "COLLECTIONS", "model": Collection, "form": CollectionForm,
        "fields": ["name", "starts_at", "ends_at", "is_active"], "search": ["name", "slug"],
    },
    "colors": {
        "title": "الألوان", "label": "PRODUCT COLORS", "model": Color, "form": ColorForm,
        "fields": ["name", "slug", "hex_code", "sort_order"], "search": ["name", "slug", "hex_code"],
    },
    "sizes": {
        "title": "المقاسات", "label": "PRODUCT SIZES", "model": Size, "form": SizeForm,
        "fields": ["name", "slug", "sort_order"], "search": ["name", "slug"],
    },
    "coupons": {
        "title": "الكوبونات", "label": "PROMOTIONS", "model": Coupon, "form": CouponForm,
        "fields": ["code", "discount_type", "value", "uses", "is_active"], "search": ["code"],
    },
    "inventory": {
        "title": "المخزون", "label": "INVENTORY", "model": ProductVariant, "form": ProductVariantForm,
        "fields": ["product", "color", "size", "sku", "stock_quantity", "is_active"],
        "search": ["product__name", "sku", "color__name", "size__name"],
        "queryset": lambda: ProductVariant.objects.select_related("product", "color", "size"),
    },
    "media": {
        "title": "الوسائط", "label": "MEDIA LIBRARY", "model": ProductImage, "form": ProductImageForm,
        "fields": ["product", "alt_text", "sort_order", "is_primary"], "search": ["product__name", "alt_text"],
        "queryset": lambda: ProductImage.objects.select_related("product"),
    },
    "subscribers": {
        "title": "المشتركون", "label": "NEWSLETTER", "model": NewsletterSubscriber, "form": NewsletterSubscriberForm,
        "fields": ["email", "is_active", "created_at"], "search": ["email"],
    },
    "messages": {
        "title": "رسائل التواصل", "label": "CUSTOMER SUPPORT", "model": ContactMessage, "form": ContactMessageStatusForm,
        "fields": ["name", "email", "phone", "subject", "status", "created_at"],
        "search": ["name", "email", "phone", "subject", "message"],
    },
}


def staff_required(view):
    return login_required(
        permission_required("orders.manage_orders", raise_exception=True)(view),
        login_url="dashboard:login",
    )


def superuser_required(view):
    @login_required(login_url="dashboard:login")
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


@staff_required
def overview(request):
    orders = Order.objects.all()
    delivered = orders.filter(payment_status="paid", status__in=["confirmed", "preparing", "shipped", "delivered"])
    revenue = delivered.aggregate(v=Sum("grand_total"))["v"] or 0
    now = timezone.now()
    current_revenue = delivered.filter(created_at__gte=now - timedelta(days=30)).aggregate(v=Sum("grand_total"))["v"] or 0
    previous_revenue = delivered.filter(created_at__gte=now - timedelta(days=60), created_at__lt=now - timedelta(days=30)).aggregate(v=Sum("grand_total"))["v"] or 0
    growth_percent = ((current_revenue - previous_revenue) / previous_revenue * 100) if previous_revenue else None
    daily = list(
        delivered.filter(created_at__gte=timezone.now() - timedelta(days=30))
        .annotate(day=TruncDate("created_at"))
        .values("day").annotate(total=Sum("grand_total")).order_by("day")
    )
    daily_totals = {item["day"]: item["total"] for item in daily}
    days = [timezone.localdate() - timedelta(days=offset) for offset in range(29, -1, -1)]
    peak = max([float(value) for value in daily_totals.values()] or [1])
    chart_points = []
    for index, day in enumerate(days):
        total = daily_totals.get(day, 0)
        chart_points.append({"label": day.strftime("%d/%m") if index % 5 == 0 or index == 29 else "", "height": max(2, int(float(total) / peak * 100)) if total else 1, "total": total})
    status_counts = list(orders.values("status").annotate(total=Count("id")).order_by("-total"))
    status_labels = dict(Order.STATUS)
    status_colors = ["var(--color-accent)", "#4e8e64", "#5574a4", "#9b6844", "#803f3f", "#785786", "#4d7779"]
    total_orders = max(sum(item["total"] for item in status_counts), 1)
    donut_segments, start = [], 0
    for index, item in enumerate(status_counts):
        item["code"] = item["status"]
        item["status"] = status_labels.get(item["status"], item["status"])
        item["color"] = status_colors[index % len(status_colors)]
        end = start + item["total"] / total_orders * 100
        donut_segments.append(f"{item['color']} {start:.2f}% {end:.2f}%")
        start = end
    context = {
        "revenue": revenue,
        "growth_percent": growth_percent,
        "order_count": orders.count(),
        "customer_count": orders.exclude(customer_email="").values("customer_email").distinct().count(),
        "average_order": revenue / max(delivered.count(), 1),
        "recent_orders": orders[:8],
        "low_stock": ProductVariant.objects.filter(is_active=True, stock_quantity__lte=F("low_stock_threshold")).select_related("product", "color", "size")[:8],
        "chart_points": chart_points,
        "status_counts": status_counts,
        "donut_background": f"conic-gradient({', '.join(donut_segments)})" if donut_segments else "var(--dash-border)",
    }
    return render(request, "dashboard/overview.html", context)


@staff_required
def products(request):
    products_qs = Product.objects.select_related("category").prefetch_related("images").annotate(stock=Sum("variants__stock_quantity"))
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if query: products_qs = products_qs.filter(Q(name__icontains=query) | Q(name_ar__icontains=query) | Q(base_sku__icontains=query) | Q(category__name__icontains=query))
    if status in dict(Product.STATUS): products_qs = products_qs.filter(status=status)
    page_obj = Paginator(products_qs.order_by("-created_at", "-pk"), 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/products.html", {"products": page_obj, "page_obj": page_obj, "query": query, "active_status": status, "statuses": Product.STATUS})


@staff_required
@require_POST
def product_color_create(request):
    form = QuickColorForm(request.POST, prefix="quick-color")
    if not form.is_valid():
        return JsonResponse({"errors": form.errors.get_json_data()}, status=400)
    try:
        with transaction.atomic():
            color = form.save()
    except IntegrityError:
        return JsonResponse({"errors": {"name": [{"message": "يوجد لون بهذا الاسم بالفعل. اختره من قائمة الألوان."}]}}, status=409)
    return JsonResponse({"id": color.pk, "name": color.localized_name}, status=201)


def product_image_batches(request):
    if request.method != "POST":
        return ProductColorImagesFormSet(prefix="batch")
    if "batch-TOTAL_FORMS" in request.POST:
        return ProductColorImagesFormSet(request.POST, request.FILES, prefix="batch")
    if "batch-images" in request.FILES or "batch-color" in request.POST:
        # Accept the single upload group from editors open before the update.
        data = request.POST.copy()
        data.update({"batch-TOTAL_FORMS": "1", "batch-INITIAL_FORMS": "0"})
        for field in ("color", "primary_index"):
            data[f"batch-0-{field}"] = data.get(f"batch-{field}", "")
        files = request.FILES.copy()
        files.setlist("batch-0-images", files.getlist("batch-images"))
        return ProductColorImagesFormSet(data, files, prefix="batch")
    return ProductColorImagesFormSet(prefix="batch")


def save_product_image_batches(product, batches):
    batches = [batch for batch in batches if batch.get("images") and not batch.get("DELETE")]
    if not batches:
        return
    sort_order = product.images.aggregate(last=Max("sort_order"))["last"] or 0
    caption_limit = ProductImage._meta.get_field("alt_text").max_length
    for batch in batches:
        color = batch.get("color")
        primary_index = batch.get("primary_index") or 0
        hover_index = batch.get("hover_index")
        if color:
            product.images.filter(color=color, is_primary=True).update(is_primary=False)
        if hover_index is not None:
            if color:
                product.images.filter(color=color, is_color_hover=True).update(is_color_hover=False)
            else:
                product.images.filter(is_product_hover=True).update(is_product_hover=False)
        color_suffix = f" - {color.name}" if color else ""
        color_suffix_ar = f" - {color.name_ar or color.name}" if color else ""
        for index, image in enumerate(batch["images"]):
            sort_order += 1
            product.images.create(
                color=color, image=image, sort_order=sort_order,
                alt_text=f"{product.name}{color_suffix} - {index + 1}"[:caption_limit],
                alt_text_ar=f"{product.name_ar or product.name}{color_suffix_ar} - {index + 1}"[:caption_limit],
                is_primary=index == primary_index,
                is_product_hover=color is None and index == hover_index,
                is_color_hover=color is not None and index == hover_index,
            )


@staff_required
@transaction.atomic
def product_form(request, pk=None):
    is_post = request.method == "POST"
    products = Product.objects.select_for_update() if is_post else Product.objects.all()
    product = get_object_or_404(products, pk=pk) if pk else Product()
    form = ProductDashboardForm(request.POST if is_post else None, instance=product)
    variants = ProductVariantFormSet(
        request.POST if is_post and (pk or "variants-TOTAL_FORMS" in request.POST) else None,
        instance=product, prefix="variants",
    )
    bind_images = is_post and (pk or "images-TOTAL_FORMS" in request.POST)
    images = ProductImageFormSet(
        request.POST if bind_images else None, request.FILES if bind_images else None,
        instance=product, prefix="images",
    )
    color_images = product_image_batches(request)
    if is_post:
        valid_product = form.is_valid()
        related = [formset for formset in (variants, images, color_images) if formset.is_bound]
        valid_related = all([formset.is_valid() for formset in related])
        if valid_product and valid_related:
            product = form.save()
            for formset in (variants, images):
                if formset.is_bound:
                    formset.save()
            if color_images.is_bound:
                save_product_image_batches(product, color_images.cleaned_data)
            messages.success(request, "تم حفظ المنتج وألوانه ومقاساته وصوره بنجاح.")
            return redirect("dashboard:product_edit", pk=product.pk)
    return render(request, "dashboard/product-form.html", {
        "form": form, "title": "تعديل المنتج" if pk else "منتج جديد", "label": "PRODUCT EDITOR",
        "object": product if pk else None, "reselect_images": is_post and bool(request.FILES),
        "variant_formset": variants, "image_formset": images,
        "color_images_formset": color_images, "quick_color_form": QuickColorForm(prefix="quick-color"),
        "available_colors": Color.objects.all(), "available_sizes": Size.objects.all(),
    })


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def product_delete(request, pk):
    products = Product.objects.select_for_update() if request.method == "POST" else Product.objects.all()
    product = get_object_or_404(products, pk=pk)
    linked_coupons = Coupon.objects.filter(products=product)

    if request.method == "POST":
        action = request.POST.get("action", "delete")
        if action == "archive":
            product.status = "archived"
            product.save(update_fields=["status", "updated_at"])
            messages.success(request, "تمت أرشفة المنتج وإخفاؤه من المتجر.")
            return redirect("dashboard:products")
        if action != "delete":
            return HttpResponseBadRequest()
        # Wait for checkout and inventory updates before checking their references.
        list(product.variants.order_by("pk").select_for_update().values_list("pk", flat=True))
        list(Coupon.objects.filter(pk__in=linked_coupons).order_by("pk").select_for_update().values_list("pk", flat=True))

    has_history = (
        OrderItem.objects.filter(variant__product=product).exists()
        or InventoryMovement.objects.filter(variant__product=product).exists()
    )
    # A coupon with no products or categories configured is valid storewide.
    has_coupon = linked_coupons.filter(categories__isnull=True).exclude(
        products__in=Product.objects.exclude(pk=pk),
    ).exists()
    if request.method == "POST":
        if not (has_history or has_coupon):
            try:
                product.delete()
            except ProtectedError:
                messages.error(request, "أُضيفت سجلات مرتبطة بالمنتج. راجع خيارات الإزالة.")
            else:
                messages.success(request, "تم حذف المنتج.")
                return redirect("dashboard:products")
        return redirect("dashboard:product_delete", pk=pk)

    return render(request, "dashboard/product-delete.html", {
        "product": product, "has_history": has_history, "has_coupon": has_coupon,
    })


@staff_required
@require_POST
def products_import(request):
    try:
        created, skipped = import_products(request.FILES.get("workbook"))
    except ValueError as exc:
        messages.error(request, str(exc))
    except IntegrityError:
        messages.error(request, "تعارضت البيانات مع تعديل آخر. أعد رفع الملف.")
    else:
        messages.success(request, f"تم استيراد {created} منتج كمسودة وتخطي {skipped} كود موجود.")
    return redirect("dashboard:products")


@staff_required
def products_export_excel(request):
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="memo-products.xlsx"'
    export_products(response)
    return response


@staff_required
def products_export(request):
    products_qs = Product.objects.select_related("category").annotate(stock=Sum("variants__stock_quantity"))
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="memo-products.csv"'
    response.write("\ufeff")
    writer = csv.writer(response); writer.writerow(["المنتج بالإنجليزية", "المنتج بالعربية", "الكود", "الفئة", "السعر", "المخزون", "الحالة"])
    for product in products_qs: writer.writerow([product.name, product.name_ar, product.base_sku, product.category.name, product.price, product.stock or 0, product.get_status_display()])
    return response


@staff_required
def orders(request):
    orders_qs = Order.objects.prefetch_related("items")
    status = request.GET.get("status")
    query = request.GET.get("q", "").strip()
    if status in dict(Order.STATUS): orders_qs = orders_qs.filter(status=status)
    if query: orders_qs = orders_qs.filter(Q(order_number__icontains=query) | Q(customer_phone__icontains=query) | Q(customer_name__icontains=query))
    page_obj = Paginator(orders_qs, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/orders.html", {"orders": page_obj, "page_obj": page_obj, "statuses": Order.STATUS, "active_status": status, "query": query})


@staff_required
def orders_export(request):
    orders_qs = Order.objects.all()
    status = request.GET.get("status")
    query = request.GET.get("q", "").strip()
    if status in dict(Order.STATUS): orders_qs = orders_qs.filter(status=status)
    if query: orders_qs = orders_qs.filter(Q(order_number__icontains=query) | Q(customer_phone__icontains=query) | Q(customer_name__icontains=query))
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="memo-orders.csv"'
    response.write("\ufeff")
    writer = csv.writer(response); writer.writerow(["رقم الطلب", "العميل", "الهاتف", "البريد", "الحالة", "الدفع", "الإجمالي", "التاريخ"])
    for order in orders_qs: writer.writerow([order.order_number, order.customer_name, order.customer_phone, order.customer_email, order.get_status_display(), order.get_payment_status_display(), order.grand_total, order.created_at.isoformat()])
    return response


@staff_required
def order_detail(request, order_number):
    order_items = OrderItem.objects.select_related("variant__product__category", "variant__color")
    order = get_object_or_404(
        Order.objects.prefetch_related(Prefetch("items", queryset=order_items), "timeline"),
        order_number=order_number,
    )
    items = list(order.items.all())
    legacy_skus = {item.variant_sku for item in items if not item.variant_id and item.variant_sku}
    legacy_variants = ProductVariant.objects.select_related("product__category", "color").in_bulk(legacy_skus, field_name="sku")
    item_variants = [(item, item.variant or legacy_variants.get(item.variant_sku)) for item in items]
    prefetch_related_objects(
        [variant.product for item, variant in item_variants if variant and not item.product_image],
        "images",
    )

    products = []
    for item, variant in item_variants:
        image_url = item.product_image
        product_url = ""
        if variant:
            product = variant.product
            if not image_url and (primary_image := product.primary_image):
                image_url = primary_image.optimized_url
            product_url = variant.storefront_url()
        products.append({"item": item, "image_url": image_url, "product_url": product_url})

    return render(request, "dashboard/order-detail.html", {
        "order": order, "order_products": products, "workflow_form": OrderWorkflowForm(instance=order),
        "details_form": OrderDetailsForm(instance=order),
        "admin_alerts": order.notifications.filter(is_admin_alert=True, recipient__isnull=False)
            .select_related("recipient").order_by("recipient__username"),
    })


@staff_required
@require_POST
@transaction.atomic
def order_update(request, order_number):
    order = get_object_or_404(Order.objects.select_for_update(), order_number=order_number)
    previous_status = order.status
    form = OrderWorkflowForm(request.POST, instance=order)
    if form.is_valid():
        order = form.save()
        if previous_status != "cancelled" and order.status == "cancelled":
            from apps.orders.inventory import restore_cancelled_order_stock
            restore_cancelled_order_stock(order)
        note = form.cleaned_data["note"].strip()
        if previous_status != order.status or note:
            OrderEvent.objects.create(order=order, status=order.status, note=note or "تم تحديث حالة الطلب", created_by=request.user)
        messages.success(request, "تم تحديث الطلب بنجاح.")
    else:
        messages.error(request, "تعذر تحديث الطلب. راجع البيانات وحاول مرة أخرى.")
    return redirect("dashboard:order_detail", order_number=order.order_number)


@staff_required
@require_POST
def order_details_update(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    form = OrderDetailsForm(request.POST, instance=order)
    if form.is_valid():
        form.save()
        OrderEvent.objects.create(order=order, status=order.status, note="تم تحديث بيانات العميل أو التوصيل", created_by=request.user)
        messages.success(request, "تم تحديث بيانات العميل والتوصيل.")
    else:
        messages.error(request, "تعذر حفظ بيانات العميل. راجع الحقول.")
    return redirect("dashboard:order_detail", order_number=order.order_number)


@staff_required
def settings_view(request):
    store_settings = StoreSettings.load()
    form = StoreSettingsForm(request.POST or None, request.FILES or None, instance=store_settings)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "تم حفظ إعدادات المتجر.")
        return redirect("dashboard:settings")
    return render(request, "dashboard/settings.html", {"form": form, "store_settings": store_settings})


@staff_required
def data_section(request, section):
    query = request.GET.get("q", "").strip()
    if section == "customers":
        rows = Order.objects.values("customer_name", "customer_phone", "customer_email").annotate(order_count=Count("id"), spend=Sum("grand_total")).order_by("-spend")
        if query:
            rows = rows.filter(Q(customer_name__icontains=query) | Q(customer_phone__icontains=query) | Q(customer_email__icontains=query))
        title, label = "العملاء", "CUSTOMERS"
        fields, editable = ["customer_name", "customer_phone", "customer_email", "order_count", "spend"], False
    else:
        config = SECTION_CONFIG.get(section)
        if not config:
            return redirect("dashboard:overview")
        rows = config.get("queryset", config["model"].objects.all)()
        if query:
            condition = Q()
            for field in config["search"]:
                condition |= Q(**{f"{field}__icontains": query})
            rows = rows.filter(condition)
        title, label, fields, editable = config["title"], config["label"], config["fields"], True
    creatable = editable and config.get("creatable", True)
    page_obj = Paginator(rows, 30).get_page(request.GET.get("page"))
    return render(request, "dashboard/data-section.html", {
        "title": title, "label": label, "rows": page_obj, "page_obj": page_obj,
        "fields": fields, "section": section, "editable": editable, "creatable": creatable, "query": query,
    })


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def category_delete(request, pk):
    categories = Category.objects.select_for_update() if request.method == "POST" else Category.objects.all()
    category = get_object_or_404(categories, pk=pk)
    linked_coupons = Coupon.objects.filter(categories=category)
    if request.method == "POST":
        list(Coupon.objects.filter(pk__in=linked_coupons).order_by("pk").select_for_update().values_list("pk", flat=True))

    has_products = category.products.exists()
    has_children = category.children.exists()
    has_coupon = linked_coupons.filter(products__isnull=True).exclude(
        categories__in=Category.objects.exclude(pk=pk),
    ).exists()
    if request.method == "POST":
        if not (has_products or has_children or has_coupon):
            try:
                category.delete()
            except ProtectedError:
                messages.error(request, "أُضيفت منتجات مرتبطة بالفئة. انقلها إلى فئة أخرى أولًا.")
            else:
                messages.success(request, "تم حذف الفئة.")
                return redirect("dashboard:data_section", section="categories")
        return redirect("dashboard:category_delete", pk=pk)

    return render(request, "dashboard/category-delete.html", {
        "category": category, "has_products": has_products, "has_children": has_children, "has_coupon": has_coupon,
    })


@staff_required
def section_form(request, section, pk=None):
    config = SECTION_CONFIG.get(section)
    if not config:
        return redirect("dashboard:overview")
    if pk is None and not config.get("creatable", True):
        return redirect("dashboard:data_section", section=section)
    instance = get_object_or_404(config["model"], pk=pk) if pk else None
    previous_stock = instance.stock_quantity if section == "inventory" and instance else 0
    form = config["form"](request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        if section == "inventory" and saved.stock_quantity != previous_stock:
            InventoryMovement.objects.create(
                variant=saved, movement_type="adjustment", quantity=saved.stock_quantity - previous_stock,
                reference="dashboard", note="تسوية من لوحة التحكم", created_by=request.user,
            )
        messages.success(request, f"تم حفظ {config['title']} بنجاح.")
        return redirect("dashboard:section_edit", section=section, pk=saved.pk)
    return render(request, "dashboard/entity-form.html", {
        "form": form, "title": f"تعديل {config['title']}" if instance else f"إضافة إلى {config['title']}",
        "label": config["label"], "cancel_url": "dashboard:data_section", "cancel_arg": section,
        "multipart": section in {"offers", "categories", "collections", "colors", "media"}, "object": instance,
        "preview_url": instance.get_absolute_url() if section == "collections" and instance else None,
        "contact_message": instance if section == "messages" else None,
    })


@superuser_required
def team(request):
    query = request.GET.get("q", "").strip()
    members = User.objects.select_related("admin_whatsapp").order_by("username")
    admins_only = request.GET.get("admins") == "1"
    if admins_only:
        members = members.filter(pk__in=User.objects.with_perm("orders.manage_orders", is_active=True))
    if query:
        members = members.filter(
            Q(username__icontains=query) | Q(first_name__icontains=query)
            | Q(last_name__icontains=query) | Q(email__icontains=query)
        )
    page_obj = Paginator(members, 30).get_page(request.GET.get("page"))
    for member in page_obj:
        member.can_manage_dashboard = member.is_superuser or member.has_perm("orders.manage_orders")
    return render(request, "dashboard/team.html", {
        "members": page_obj, "page_obj": page_obj, "query": query, "admins_only": admins_only,
    })


@superuser_required
@require_http_methods(["GET", "POST"])
def team_member_phone(request, pk):
    member = get_object_or_404(User.objects.select_related("admin_whatsapp"), pk=pk)
    form = UserPhoneForm(request.POST if request.method == "POST" else None, instance=member)
    if request.method == "POST" and form.is_valid():
        form.save_phone()
        if not form.cleaned_data["whatsapp_number"]:
            messages.success(request, f"أصبح حساب {member.username} بدون رقم هاتف.")
        elif member.has_perm("orders.manage_orders"):
            messages.success(request, f"تم حفظ الرقم. سيستقبل {member.username} إشعارات الطلبات الجديدة.")
        else:
            messages.warning(request, "تم حفظ الرقم. لن تصل إشعارات الطلبات إلا لحساب نشط لديه صلاحية إدارة الطلبات.")
        query = {"admins": "1"} if request.GET.get("admins") == "1" else None
        return redirect(reverse("dashboard:team", query=query))
    return render(request, "dashboard/entity-form.html", {
        "form": form, "title": f"رقم هاتف {member.username}",
        "label": "فريق العمل", "cancel_url": "dashboard:team", "object": member,
    })


@superuser_required
def team_member_form(request, pk=None):
    member = get_object_or_404(User, pk=pk) if pk else None
    form = TeamMemberForm(request.POST or None, instance=member)
    if request.method == "POST" and form.is_valid():
        if member and member.pk == request.user.pk and not form.cleaned_data["is_active"]:
            form.add_error("is_active", "لا يمكنك إيقاف حسابك الحالي أثناء استخدامه.")
        else:
            saved = form.save()
            messages.success(request, "تم حفظ بيانات عضو الفريق وصلاحياته.")
            return redirect("dashboard:team_member_edit", pk=saved.pk)
    return render(request, "dashboard/entity-form.html", {
        "form": form, "title": "تعديل عضو الفريق" if member else "إضافة عضو للفريق",
        "label": "TEAM ACCESS", "cancel_url": "dashboard:team", "object": member,
    })
