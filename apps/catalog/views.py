from decimal import Decimal, InvalidOperation

from django.core.paginator import Paginator
from django.db.models import Case, Count, F, FloatField, Prefetch, Q, Value, When
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from .models import Category, Color, Collection, Product, ProductImage, ProductVariant, Size

def product_list(request, slug=None):
    products = Product.objects.available().prefetch_related("images", "variants__color", "variants__size")
    category = None
    if slug:
        category = get_object_or_404(Category, slug=slug, is_active=True)
        category_ids = Category.objects.filter(
            Q(pk=category.pk) | Q(parent=category) | Q(parent__parent=category),
            is_active=True,
        ).values_list("pk", flat=True)
        products = products.filter(category_id__in=category_ids)
    catalog_variants = ProductVariant.objects.filter(product__in=products, is_active=True)
    size = request.GET.getlist("size")
    color = request.GET.getlist("color")
    variant_filters = {}
    if size: variant_filters["variants__size__slug__in"] = size
    if color: variant_filters["variants__color__slug__in"] = color
    if request.GET.get("available"): variant_filters["variants__stock_quantity__gt"] = 0
    if variant_filters:
        products = products.filter(variants__is_active=True, **variant_filters)
    for parameter, lookup in (("price_min", "price__gte"), ("price_max", "price__lte")):
        raw_price = request.GET.get(parameter)
        if not raw_price:
            continue
        try:
            price = Decimal(raw_price)
        except InvalidOperation:
            continue
        if price.is_finite() and price >= 0:
            products = products.filter(**{lookup: price})
    order = {"price_asc": "price", "price_desc": "-price", "new": "-created_at", "discount": "-saving_ratio"}.get(request.GET.get("sort"), "-created_at")
    if order == "-saving_ratio":
        products = products.annotate(saving_ratio=Case(
            When(compare_at_price__gt=F("price"),
                 then=1.0 - 1.0 * F("price") / F("compare_at_price")),
            default=Value(0.0), output_field=FloatField(),
        ))
    products = products.distinct().order_by(order, "pk")
    page = Paginator(products, 12).get_page(request.GET.get("page"))
    categories = list(Category.objects.filter(is_active=True).select_related("parent", "parent__parent"))
    children = {}
    for item in categories: children.setdefault(item.parent_id, []).append(item)
    for branch in children.values(): branch.sort(key=lambda item: (item.sort_order, item.name))
    all_categories = []
    def append_branch(parent_id=None):
        for item in children.get(parent_id, []):
            all_categories.append(item)
            append_branch(item.pk)
    append_branch()
    direct_counts = dict(Product.objects.filter(status="active", category__in=categories).values_list("category_id").annotate(total=Count("id")))
    def subtree_count(item):
        return direct_counts.get(item.pk, 0) + sum(subtree_count(child) for child in children.get(item.pk, []))
    for item in all_categories:
        item.active_product_count = subtree_count(item)
        item.active_children = children.get(item.pk, [])
    category_roots = children.get(None, [])
    category_children = children.get(category.pk, []) if category else children.get(None, [])
    category_theme = category.resolved_visual_theme if category else "default"
    return render(request, "store/collection.html", {"page_obj": page, "category": category, "category_children": category_children, "category_roots": category_roots, "sizes": Size.objects.filter(pk__in=catalog_variants.values("size_id")), "colors": Color.objects.filter(pk__in=catalog_variants.values("color_id")), "all_categories": all_categories, "selected_sizes": size, "selected_colors": color, "selected_size_objects": Size.objects.filter(slug__in=size), "selected_color_objects": Color.objects.filter(slug__in=color), "active_filter_count": len(size)+len(color)+bool(request.GET.get("available"))+bool(request.GET.get("price_min"))+bool(request.GET.get("price_max")), "category_theme": category_theme, "is_kids": category_theme == "kids"})

def collections_list(request):
    now = timezone.now()
    collections = (
        Collection.objects.filter(is_active=True)
        .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gte=now))
    )
    return render(request, "store/collections.html", {"collections": collections})

def collection_detail(request, slug):
    now = timezone.now()
    collection = get_object_or_404(
        Collection.objects.filter(is_active=True)
        .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gte=now)),
        slug=slug,
    )
    order = {"price_asc": "price", "price_desc": "-price", "new": "-created_at"}.get(request.GET.get("sort"), "-created_at")
    products = collection.product_queryset().prefetch_related("images", "variants__color", "variants__size").order_by(order)
    page = Paginator(products, 12).get_page(request.GET.get("page"))
    return render(request, "store/collection-detail.html", {
        "collection": collection, "page_obj": page,
        "collection_categories": collection.categories.filter(is_active=True),
    })

def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.available().prefetch_related(
            Prefetch("images", queryset=ProductImage.objects.select_related("color")),
            "variants__color", "variants__size",
        ),
        slug=slug,
    )
    variants = list(product.variants.filter(is_active=True).select_related("color", "size"))
    color_options = sorted({variant.color_id: variant.color for variant in variants if variant.color_id}.values(), key=lambda item: (item.sort_order, item.name))
    size_options = sorted({variant.size_id: variant.size for variant in variants if variant.size_id}.values(), key=lambda item: (item.sort_order, item.name))
    requested_color = request.GET.get("color")
    selected_color = next((color for color in color_options if color.slug == requested_color), None)
    if not selected_color:
        selected_color = next((variant.color for variant in variants if variant.color_id and variant.stock_quantity > 0), color_options[0] if color_options else None)
    related = Product.objects.available().filter(category=product.category).exclude(pk=product.pk).prefetch_related("images", "variants__color", "variants__size")[:4]
    return render(request, "store/product-detail.html", {
        "product": product, "variants": variants, "related": related,
        "color_options": color_options, "size_options": size_options, "selected_color": selected_color,
        "has_colorless": any(not variant.color_id for variant in variants),
        "has_sizeless": any(not variant.size_id for variant in variants),
    })
