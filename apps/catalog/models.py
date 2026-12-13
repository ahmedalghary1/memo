from decimal import Decimal
from pathlib import Path
import secrets
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import get_language


def optimized_image_url(image_field):
    if not image_field or not getattr(image_field, "name", None):
        return ""
    try:
        optimized_name = str(Path(image_field.name).with_suffix(".webp")).replace("\\", "/")
        if image_field.storage.exists(optimized_name):
            return image_field.storage.url(optimized_name)
        return image_field.url
    except Exception:
        return ""


def localized_value(instance, field):
    value = getattr(instance, f"{field}_ar", "") if get_language() == "ar" else ""
    return value or getattr(instance, field)

class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta: abstract = True

class Category(TimeStamped):
    MAX_LEVELS = 3
    VISUAL_THEMES = [
        ("inherit", "Inherit from parent"),
        ("default", "MEMO Default"),
        ("kids", "MEMO Kids"),
    ]
    name = models.CharField(max_length=120)
    name_ar = models.CharField(max_length=120, blank=True, verbose_name="الاسم بالعربية")
    slug = models.SlugField(unique=True, allow_unicode=True)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children")
    image = models.ImageField(upload_to="categories/", blank=True)
    description = models.TextField(blank=True)
    description_ar = models.TextField(blank=True, verbose_name="الوصف بالعربية")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    seo_title = models.CharField(max_length=160, blank=True)
    seo_title_ar = models.CharField(max_length=160, blank=True, verbose_name="عنوان الصفحة بالعربية")
    seo_description = models.CharField(max_length=300, blank=True)
    seo_description_ar = models.CharField(max_length=300, blank=True, verbose_name="وصف الصفحة بالعربية")
    visual_theme = models.CharField(max_length=24, choices=VISUAL_THEMES, default="inherit")
    class Meta: ordering = ["sort_order", "name"]; verbose_name_plural = "Categories"
    def __str__(self): return f"{'— ' * self.depth}{self.localized_name}"
    @property
    def localized_name(self): return localized_value(self, "name")
    @property
    def localized_description(self): return localized_value(self, "description")
    @property
    def localized_seo_title(self): return localized_value(self, "seo_title")
    @property
    def localized_seo_description(self): return localized_value(self, "seo_description")
    def get_absolute_url(self): return reverse("catalog:category", args=[self.slug])
    @property
    def optimized_image_url(self): return optimized_image_url(self.image)
    @property
    def depth(self):
        depth, ancestor, seen = 0, self.parent, set()
        while ancestor and ancestor.pk not in seen:
            seen.add(ancestor.pk)
            depth += 1
            ancestor = ancestor.parent
        return depth
    @property
    def display_name(self): return f"{'↳ ' * self.depth}{self.localized_name}"
    @property
    def ancestors(self):
        items, ancestor, seen = [], self.parent, set()
        while ancestor and ancestor.pk not in seen:
            seen.add(ancestor.pk)
            items.append(ancestor)
            ancestor = ancestor.parent
        return list(reversed(items))
    @property
    def resolved_visual_theme(self):
        category, seen = self, set()
        while category and category.pk not in seen:
            seen.add(category.pk)
            if category.visual_theme != "inherit":
                return category.visual_theme
            category = category.parent
        return "default"
    def clean(self):
        super().clean()
        level, ancestor, seen = 1, self.parent, set()
        while ancestor:
            if ancestor.pk == self.pk or ancestor.pk in seen:
                raise ValidationError({"parent": "لا يمكن وضع القسم داخل نفسه أو داخل أحد أقسامه الفرعية."})
            seen.add(ancestor.pk)
            level += 1
            if level > self.MAX_LEVELS:
                raise ValidationError({"parent": "الحد الأقصى هو ثلاثة مستويات: رئيسي، فرعي، وفرعي داخلي."})
            ancestor = ancestor.parent

class Collection(TimeStamped):
    name = models.CharField(max_length=120)
    name_ar = models.CharField(max_length=120, blank=True, verbose_name="الاسم بالعربية")
    slug = models.SlugField(unique=True, allow_unicode=True)
    description = models.TextField(blank=True)
    description_ar = models.TextField(blank=True, verbose_name="الوصف بالعربية")
    categories = models.ManyToManyField(Category, blank=True, related_name="collections")
    cover_image = models.ImageField(upload_to="collections/", blank=True)
    hero_image = models.ImageField(upload_to="collections/", blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    seo_title = models.CharField(max_length=160, blank=True)
    seo_title_ar = models.CharField(max_length=160, blank=True, verbose_name="عنوان الصفحة بالعربية")
    seo_description = models.CharField(max_length=300, blank=True)
    seo_description_ar = models.CharField(max_length=300, blank=True, verbose_name="وصف الصفحة بالعربية")
    class Meta: ordering = ["sort_order", "-created_at"]
    def __str__(self): return self.localized_name
    @property
    def localized_name(self): return localized_value(self, "name")
    @property
    def localized_description(self): return localized_value(self, "description")
    @property
    def localized_seo_title(self): return localized_value(self, "seo_title")
    @property
    def localized_seo_description(self): return localized_value(self, "seo_description")
    def get_absolute_url(self): return reverse("catalog:collection", args=[self.slug])
    def product_queryset(self):
        selected = self.categories.filter(is_active=True)
        return Product.objects.available().filter(
            models.Q(collections=self)
            | models.Q(category__in=selected)
            | models.Q(category__parent__in=selected)
            | models.Q(category__parent__parent__in=selected)
        ).distinct()
    @property
    def optimized_cover_url(self): return optimized_image_url(self.cover_image)
    @property
    def optimized_hero_url(self): return optimized_image_url(self.hero_image)

class ProductQuerySet(models.QuerySet):
    def available(self): return self.filter(status="active", category__is_active=True).select_related("category")

class Product(TimeStamped):
    STATUS = [("draft", "مسودة"), ("active", "نشط"), ("archived", "مؤرشف")]
    name = models.CharField(max_length=180)
    name_ar = models.CharField(max_length=180, blank=True, verbose_name="الاسم بالعربية")
    slug = models.SlugField(unique=True, allow_unicode=True)
    base_sku = models.CharField(max_length=60, unique=True)
    imported_quantity = models.PositiveIntegerField(null=True, blank=True, verbose_name="الكمية الإجمالية في ملف الاستيراد")
    short_description = models.CharField(max_length=260, blank=True)
    short_description_ar = models.CharField(max_length=260, blank=True, verbose_name="الوصف المختصر بالعربية")
    description = models.TextField(blank=True)
    description_ar = models.TextField(blank=True, verbose_name="الوصف بالعربية")
    material = models.CharField(max_length=220, blank=True)
    material_ar = models.CharField(max_length=220, blank=True, verbose_name="الخامة بالعربية")
    care_instructions = models.TextField(blank=True)
    care_instructions_ar = models.TextField(blank=True, verbose_name="تعليمات العناية بالعربية")
    fit_notes = models.CharField(max_length=240, blank=True)
    fit_notes_ar = models.CharField(max_length=240, blank=True, verbose_name="ملاحظات القَصّة بالعربية")
    model_info = models.CharField(max_length=240, blank=True)
    model_info_ar = models.CharField(max_length=240, blank=True, verbose_name="بيانات الموديل بالعربية")
    measurement_notes = models.TextField(blank=True)
    measurement_notes_ar = models.TextField(blank=True, verbose_name="ملاحظات القياسات بالعربية")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    compare_at_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    collections = models.ManyToManyField(Collection, blank=True, related_name="products")
    status = models.CharField(max_length=12, choices=STATUS, default="draft")
    featured = models.BooleanField(default=False)
    new_arrival = models.BooleanField(default=False)
    bestseller = models.BooleanField(default=False)
    meta_title = models.CharField(max_length=160, blank=True)
    meta_title_ar = models.CharField(max_length=160, blank=True, verbose_name="عنوان الصفحة بالعربية")
    meta_description = models.CharField(max_length=300, blank=True)
    meta_description_ar = models.CharField(max_length=300, blank=True, verbose_name="وصف الصفحة بالعربية")
    objects = ProductQuerySet.as_manager()
    class Meta: ordering = ["-created_at"]
    def __str__(self): return self.name
    def get_absolute_url(self): return reverse("catalog:product", args=[self.slug])
    def localized(self, field):
        return localized_value(self, field)
    @property
    def display_name(self): return self.localized("name")
    @property
    def display_short_description(self): return self.localized("short_description")
    @property
    def display_material(self): return self.localized("material")
    @property
    def display_care_instructions(self): return self.localized("care_instructions")
    @property
    def display_fit_notes(self): return self.localized("fit_notes")
    @property
    def display_model_info(self): return self.localized("model_info")
    @property
    def display_measurement_notes(self): return self.localized("measurement_notes")
    @property
    def display_meta_title(self): return self.localized("meta_title")
    @property
    def display_meta_description(self): return self.localized("meta_description")
    @property
    def discount_percent(self):
        if self.compare_at_price and self.compare_at_price > self.price:
            return int((self.compare_at_price - self.price) / self.compare_at_price * 100)
        return 0
    @property
    def description_html(self):
        text = self.localized("description") or ""
        if not text:
            return ""
        import re
        from django.utils.safestring import mark_safe
        normalized = re.sub(r'([^\n])\n(\s*[-*+]\s+)', r'\1\n\n\2', text)
        normalized = re.sub(r'([^\n])\n(\s*\d+\.\s+)', r'\1\n\n\2', normalized)
        try:
            import markdown
            html = markdown.markdown(normalized, extensions=['extra', 'nl2br', 'sane_lists'])
        except Exception:
            import html as html_lib
            html = html_lib.escape(text).replace('\n', '<br>')
        return mark_safe(html)
    @property
    def primary_image(self):
        images = list(self.images.all())
        return next((image for image in images if image.is_primary), images[0] if images else None)
    @property
    def product_hover_image(self):
        return next((image for image in self.images.all() if image.is_product_hover), None)

    @property
    def secondary_image(self):
        primary = self.primary_image
        images = [image for image in self.images.all() if image != primary]
        return next((image for image in images if image.is_product_hover), images[0] if images else None)
    @property
    def card_color_options(self):
        """Return each active colour with the best matching card image."""
        variants = list(self.variants.all())
        images = list(self.images.all())
        fallback = self.primary_image
        options, seen = [], set()
        for variant in variants:
            if not variant.is_active or not variant.color_id or variant.color_id in seen:
                continue
            seen.add(variant.color_id)
            color_images = [image for image in images if image.color_id == variant.color_id]
            image = next((item for item in color_images if item.is_primary), color_images[0] if color_images else fallback)
            alternate_images = [item for item in color_images if item != image]
            hover_image = next(
                (item for item in alternate_images if item.is_color_hover),
                alternate_images[0] if alternate_images else None,
            )
            if not color_images:
                hover_image = next((item for item in images if item != image and not item.color_id), None)
            options.append({"color": variant.color, "image": image, "hover_image": hover_image})
        return options
    @property
    def in_stock(self):
        prefetched = getattr(self, "_prefetched_objects_cache", {}).get("variants")
        if prefetched is not None:
            return any(variant.is_active and variant.stock_quantity > 0 for variant in prefetched)
        return self.variants.filter(is_active=True, stock_quantity__gt=0).exists()

class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    color = models.ForeignKey("Color", null=True, blank=True, on_delete=models.SET_NULL, related_name="product_images")
    image = models.ImageField(upload_to="products/", validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp", "avif"])])
    alt_text = models.CharField(max_length=220, blank=True)
    alt_text_ar = models.CharField(max_length=220, blank=True, verbose_name="وصف الصورة بالعربية")
    sort_order = models.PositiveIntegerField(default=0)
    is_primary = models.BooleanField(default=False)
    is_product_hover = models.BooleanField(default=False, verbose_name="صورة هوفر المنتج")
    is_color_hover = models.BooleanField(default=False, verbose_name="صورة هوفر اللون")

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["product"], condition=models.Q(is_product_hover=True), name="one_product_hover_image"),
            models.UniqueConstraint(fields=["product", "color"], condition=models.Q(is_color_hover=True), name="one_color_hover_image"),
        ]
    @property
    def optimized_url(self): return optimized_image_url(self.image)
    @property
    def localized_alt_text(self): return localized_value(self, "alt_text")
    def save(self, *args, **kwargs):
        if not self.alt_text:
            prod_name = self.product.name if self.product_id else "Product"
            color_name = f" - {self.color.name}" if self.color_id else ""
            self.alt_text = f"{prod_name}{color_name}".strip()
        if not self.alt_text_ar:
            prod_name_ar = (self.product.name_ar or self.product.name) if self.product_id else "منتج"
            color_name_ar = f" - {self.color.name_ar or self.color.name}" if self.color_id else ""
            self.alt_text_ar = f"{prod_name_ar}{color_name_ar}".strip()
        super().save(*args, **kwargs)

class Color(models.Model):
    name = models.CharField(max_length=80)
    name_ar = models.CharField(max_length=80, blank=True, verbose_name="اسم اللون بالعربية")
    slug = models.SlugField(unique=True, allow_unicode=True)
    hex_code = models.CharField(max_length=7)
    swatch_image = models.ImageField(upload_to="swatches/", blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    class Meta: ordering = ["sort_order"]
    def __str__(self): return self.localized_name
    @property
    def localized_name(self): return localized_value(self, "name")

class Size(models.Model):
    name = models.CharField(max_length=30)
    name_ar = models.CharField(max_length=30, blank=True, verbose_name="اسم المقاس بالعربية")
    slug = models.SlugField(unique=True, allow_unicode=True)
    sort_order = models.PositiveIntegerField(default=0)
    class Meta: ordering = ["sort_order"]
    def __str__(self): return self.localized_name
    @property
    def localized_name(self): return localized_value(self, "name")

class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    color = models.ForeignKey(Color, null=True, blank=True, on_delete=models.PROTECT, related_name="variants")
    size = models.ForeignKey(Size, null=True, blank=True, on_delete=models.PROTECT, related_name="variants")
    sku = models.CharField(max_length=80, unique=True, blank=True)
    stock_quantity = models.PositiveIntegerField(default=0)
    price_override = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    low_stock_threshold = models.PositiveIntegerField(default=3)
    class Meta: constraints = [models.UniqueConstraint(fields=["product", "color", "size"], name="unique_product_color_size")]
    def __str__(self): return f"{self.product} / {self.option_label}"
    def storefront_url(self):
        if self.product.status != "active" or not self.product.category.is_active:
            return ""
        url = self.product.get_absolute_url()
        if self.is_active and self.color_id:
            url += f"?{urlencode({'color': self.color.slug})}"
        return url
    @property
    def option_label(self):
        return " / ".join(option.localized_name for option in (self.color, self.size) if option) or ("بدون خيارات" if get_language() == "ar" else "No options")
    def generate_sku(self):
        parts = [self.product.base_sku]
        if self.color_id: parts.append(self.color.slug)
        if self.size_id: parts.append(self.size.slug)
        candidate = "-".join(str(part).strip().upper() for part in parts if str(part).strip()) or "ITEM"
        candidate = candidate[:80]
        queryset = type(self).objects.exclude(pk=self.pk)
        while queryset.filter(sku=candidate).exists():
            suffix = secrets.token_hex(2).upper()
            candidate = f"{candidate[:75]}-{suffix}"
        return candidate
    def save(self, *args, **kwargs):
        if not self.sku:
            self.sku = self.generate_sku()
        super().save(*args, **kwargs)
    @property
    def effective_price(self): return self.price_override if self.price_override is not None else self.product.price
    @property
    def availability(self):
        if not self.is_active or self.stock_quantity == 0: return "unavailable"
        if self.stock_quantity <= self.low_stock_threshold: return "low"
        return "available"

class InventoryMovement(models.Model):
    TYPES = [("in", "إضافة"), ("out", "خصم"), ("adjustment", "تسوية"), ("return", "مرتجع")]
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT, related_name="movements")
    movement_type = models.CharField(max_length=20, choices=TYPES)
    quantity = models.IntegerField()
    reference = models.CharField(max_length=120, blank=True)
    note = models.TextField(blank=True)
    created_by = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-created_at"]
