from django import forms
from django.contrib.auth.models import Permission, User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import transaction
from django.forms import BaseFormSet, BaseInlineFormSet, formset_factory, inlineformset_factory
from django.utils.text import slugify

from apps.catalog.models import Category, Collection, Color, Product, ProductImage, ProductVariant, Size
from apps.marketing.models import NewsletterSubscriber
from apps.orders.models import AdminWhatsApp, Coupon, Order
from apps.orders.whatsapp.services import normalize_admin_number
from apps.core.models import ContactMessage, InfoPageContent, OfferBanner, StoreSettings


class DashboardModelForm(forms.ModelForm):
    """Shared accessible widgets and styling hooks for dashboard forms."""

    FIELD_LABELS = {
        "name": "الاسم", "slug": "الرابط المختصر", "parent": "القسم الرئيسي",
        "page": "الصفحة", "title": "العنوان", "intro": "المقدمة", "body": "محتوى مخصص",
        "image": "الصورة", "description": "الوصف", "is_active": "نشط",
        "sort_order": "ترتيب العرض", "seo_title": "عنوان محركات البحث",
        "seo_description": "وصف محركات البحث", "cover_image": "صورة الغلاف",
        "hero_image": "الصورة الرئيسية", "starts_at": "تاريخ البداية",
        "ends_at": "تاريخ النهاية", "hex_code": "كود اللون",
        "swatch_image": "صورة عينة اللون", "code": "كود الخصم",
        "discount_type": "نوع الخصم", "value": "قيمة الخصم",
        "min_order": "الحد الأدنى للطلب", "max_discount": "الحد الأقصى للخصم",
        "usage_limit": "إجمالي مرات الاستخدام", "per_user_limit": "مرات الاستخدام لكل عميل",
        "products": "المنتجات", "categories": "الفئات", "product": "المنتج",
        "color": "اللون", "size": "المقاس", "sku": "كود المخزون",
        "stock_quantity": "الكمية المتاحة", "price_override": "سعر خاص للمتغير",
        "low_stock_threshold": "حد تنبيه المخزون", "alt_text": "وصف الصورة",
        "is_primary": "الصورة الرئيسية", "email": "البريد الإلكتروني",
        "status": "الحالة", "customer_name": "اسم العميل", "customer_phone": "هاتف العميل",
        "customer_email": "بريد العميل", "governorate": "المحافظة", "area": "المنطقة",
        "address_line": "العنوان", "address_details": "تفاصيل العنوان", "notes": "ملاحظات",
        "base_sku": "كود المنتج", "collections": "المجموعات",
        "short_description": "الوصف المختصر", "material": "الخامة",
        "care_instructions": "تعليمات العناية", "fit_notes": "ملاحظات القَصّة",
        "model_info": "بيانات الموديل", "measurement_notes": "ملاحظات القياسات",
        "price": "السعر", "compare_at_price": "السعر قبل الخصم", "cost_price": "سعر التكلفة",
        "featured": "منتج مميز", "new_arrival": "وصل حديثًا", "bestseller": "الأكثر مبيعًا",
        "meta_title": "عنوان الصفحة", "meta_description": "وصف الصفحة",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault("class", "dash-input")
            if name in self.FIELD_LABELS:
                field.label = self.FIELD_LABELS[name]


class ProductForm(DashboardModelForm):
    TRANSLATED_FIELDS = (
        "name", "short_description", "description", "material", "care_instructions",
        "fit_notes", "model_info", "measurement_notes", "meta_title", "meta_description",
    )

    class Meta:
        model = Product
        fields = (
            "name", "name_ar", "slug", "base_sku", "category", "collections",
            "short_description", "short_description_ar", "description", "description_ar",
            "material", "material_ar", "care_instructions", "care_instructions_ar",
            "fit_notes", "fit_notes_ar", "model_info", "model_info_ar",
            "measurement_notes", "measurement_notes_ar", "price", "compare_at_price", "cost_price", "status",
            "featured", "new_arrival", "bestseller", "meta_title", "meta_title_ar",
            "meta_description", "meta_description_ar",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
            "care_instructions": forms.Textarea(attrs={"rows": 3}),
            "measurement_notes": forms.Textarea(attrs={"rows": 3}),
            "meta_description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        english_labels = {
            "name": "اسم المنتج بالإنجليزية",
            "short_description": "الوصف المختصر بالإنجليزية",
            "description": "الوصف بالإنجليزية",
            "material": "الخامة بالإنجليزية",
            "care_instructions": "تعليمات العناية بالإنجليزية",
            "fit_notes": "ملاحظات القَصّة بالإنجليزية",
            "model_info": "بيانات الموديل بالإنجليزية",
            "measurement_notes": "ملاحظات القياسات بالإنجليزية",
            "meta_title": "عنوان الصفحة بالإنجليزية",
            "meta_description": "وصف الصفحة بالإنجليزية",
        }
        for name, label in english_labels.items():
            self.fields[name].label = label

    def clean(self):
        cleaned = super().clean()
        for field in self.TRANSLATED_FIELDS:
            english = cleaned.get(field)
            arabic = cleaned.get(f"{field}_ar")
            if self.instance.pk and english == getattr(self.instance, field) and arabic == getattr(self.instance, f"{field}_ar"):
                continue
            if bool(english) != bool(arabic):
                missing = f"{field}_ar" if english else field
                self.add_error(missing, "أدخل النص بالعربية والإنجليزية معًا.")
        return cleaned


class CategoryForm(DashboardModelForm):
    class Meta:
        model = Category
        fields = ("name", "name_ar", "slug", "parent", "image", "description", "description_ar", "visual_theme", "is_active", "sort_order", "seo_title", "seo_title_ar", "seo_description", "seo_description_ar")
        widgets = {"description": forms.Textarea(attrs={"rows": 4}), "seo_description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("name", "description", "seo_title", "seo_description"):
            self.fields[field].label = f"{self.fields[field].label} بالإنجليزية"
        self.fields["visual_theme"].label = "الهوية البصرية"


class CollectionProductChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, product):
        return f"{product.name} · {product.base_sku} ({product.category.name})"


class CollectionForm(DashboardModelForm):
    products = CollectionProductChoiceField(
        label="منتجات محددة", queryset=Product.objects.select_related("category").order_by("name"),
        required=False, widget=forms.CheckboxSelectMultiple,
        help_text="أضف منتجات منفردة من أي فئة. المنتج الذي اختير ضمن فئة كاملة لن يظهر مرتين.",
    )

    class Meta:
        model = Collection
        fields = ("name", "name_ar", "slug", "description", "description_ar", "categories", "products", "cover_image", "hero_image", "starts_at", "ends_at", "is_active", "sort_order", "seo_title", "seo_title_ar", "seo_description", "seo_description_ar")
        widgets = {
            "categories": forms.CheckboxSelectMultiple,
            "description": forms.Textarea(attrs={"rows": 4}),
            "seo_description": forms.Textarea(attrs={"rows": 3}),
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("name", "description", "seo_title", "seo_description"):
            self.fields[field].label = f"{self.fields[field].label} بالإنجليزية"
        self.fields["categories"].queryset = Category.objects.filter(is_active=True).select_related("parent", "parent__parent")
        self.fields["categories"].help_text = "تُضاف منتجات الفئة المحددة وكل فئاتها الفرعية تلقائيًا."
        if self.instance.pk:
            self.fields["products"].initial = self.instance.products.values_list("pk", flat=True)

    def save(self, commit=True):
        collection = super().save(commit=commit)
        if commit:
            collection.products.set(self.cleaned_data["products"])
        return collection


class ColorForm(DashboardModelForm):
    class Meta:
        model = Color
        fields = ("name", "name_ar", "slug", "hex_code", "swatch_image", "sort_order")
        widgets = {"hex_code": forms.TextInput(attrs={"type": "color"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].label = "اسم اللون بالإنجليزية"


class QuickColorForm(ColorForm):
    class Meta(ColorForm.Meta):
        fields = ("name", "name_ar", "hex_code")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hex_code"].initial = "#000000"
        self.fields["hex_code"].validators.append(RegexValidator(r"^#[0-9a-fA-F]{6}\Z", "اختر درجة لون صالحة."))

    def clean_name(self):
        name = self.cleaned_data["name"]
        self.instance.slug = slugify(name, allow_unicode=True)[:Color._meta.get_field("slug").max_length].rstrip("-")
        if not self.instance.slug:
            raise ValidationError("أدخل اسمًا يحتوي على حروف أو أرقام.")
        return name


class SizeForm(DashboardModelForm):
    class Meta:
        model = Size
        fields = ("name", "name_ar", "slug", "sort_order")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].label = "اسم المقاس بالإنجليزية"


class CouponForm(DashboardModelForm):
    class Meta:
        model = Coupon
        fields = ("code", "discount_type", "value", "min_order", "max_discount", "starts_at", "ends_at", "usage_limit", "per_user_limit", "products", "categories", "is_active")
        widgets = {
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }


class ProductVariantForm(DashboardModelForm):
    class Meta:
        model = ProductVariant
        fields = ("product", "color", "size", "stock_quantity", "price_override", "is_active", "low_stock_threshold")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["color"].label = "اللون (اختياري)"
        self.fields["size"].label = "المقاس (اختياري)"
        self.fields["color"].empty_label = "بدون لون"
        self.fields["size"].empty_label = "بدون مقاس"
        self.fields["stock_quantity"].help_text = "سيتم إنشاء كود المخزون تلقائيًا عند الحفظ."


class ProductImageForm(DashboardModelForm):
    class Meta:
        model = ProductImage
        fields = ("product", "color", "image", "alt_text", "alt_text_ar", "sort_order", "is_primary")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["alt_text"].label = "وصف الصورة بالإنجليزية"
        self.fields["alt_text"].required = False
        self.fields["color"].required = False
        self.fields["color"].empty_label = "صورة عامة لكل الألوان"
        self.fields["color"].help_text = "اختر اللون لتظهر هذه الصورة عند اختياره في المتجر."

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("alt_text"):
            product = cleaned.get("product") or (self.instance.product if self.instance.pk else None)
            color = cleaned.get("color") or (self.instance.color if self.instance.pk else None)
            prod_name = product.name if product else "Product"
            cleaned["alt_text"] = f"{prod_name} {color.name if color else ''}".strip()
        return cleaned


class ProductEditorImageForm(ProductImageForm):
    class Meta(ProductImageForm.Meta):
        fields = ProductImageForm.Meta.fields + ("is_product_hover", "is_color_hover")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("is_color_hover") and not cleaned.get("color"):
            self.add_error("is_color_hover", "اختر لون الصورة أولًا.")
        elif cleaned.get("is_color_hover") and cleaned.get("is_primary"):
            self.add_error("is_color_hover", "اختر صورة مختلفة عن الصورة الرئيسية لهذا اللون.")
        return cleaned


class ProductEditorImageFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        product_hover_selected = False
        color_hovers = set()
        for form in self.forms:
            cleaned = form.cleaned_data
            if not cleaned or cleaned.get("DELETE"):
                continue
            if cleaned.get("is_product_hover"):
                if product_hover_selected:
                    form.add_error("is_product_hover", "اختر صورة هوفر واحدة للمنتج.")
                product_hover_selected = True
            if cleaned.get("is_color_hover"):
                color = cleaned["color"]
                if color in color_hovers:
                    form.add_error("is_color_hover", "اختر صورة هوفر واحدة لهذا اللون.")
                color_hovers.add(color)

    def save(self, commit=True):
        if commit:
            # Release selections before saving to allow swaps in either row order.
            changed_ids = [
                form.instance.pk for form in self.initial_forms
                if {"is_product_hover", "is_color_hover", "color", "DELETE"}.intersection(form.changed_data)
            ]
            if changed_ids:
                self.get_queryset().filter(pk__in=changed_ids).update(is_product_hover=False, is_color_hover=False)
        return super().save(commit=commit)


class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    widget = MultipleImageInput(attrs={"accept": "image/jpeg,image/png,image/webp", "multiple": True})

    def clean(self, data, initial=None):
        clean_one = super().clean
        if not data:
            return []
        items = data if isinstance(data, (list, tuple)) else [data]
        return [clean_one(item, initial) for item in items if item]


class ProductColorImagesUploadForm(forms.Form):
    color = forms.ModelChoiceField(label="لون الصور", queryset=Color.objects.all(), required=False, empty_label="عام / كل الألوان")
    images = MultipleImageField(label="صور اللون", required=False)
    primary_index = forms.IntegerField(required=False, min_value=0, widget=forms.HiddenInput)
    hover_index = forms.IntegerField(required=False, min_value=0, widget=forms.HiddenInput)

    def clean(self):
        cleaned = super().clean()
        images = cleaned.get("images") or []
        primary_index = cleaned.get("primary_index") or 0
        hover_index = cleaned.get("hover_index")
        if images:
            if primary_index >= len(images):
                self.add_error("primary_index", "اختيار الصورة الرئيسية غير صالح.")
            if hover_index is not None and (hover_index >= len(images) or hover_index == primary_index):
                self.add_error("hover_index", "اختر صورة هوفر مختلفة عن الصورة الرئيسية.")
        return cleaned


class BaseProductColorImagesFormSet(BaseFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        seen = set()
        for form in self.forms:
            cleaned = form.cleaned_data
            if cleaned.get("DELETE") or not cleaned.get("images"):
                continue
            color = cleaned.get("color")
            if color in seen:
                form.add_error("color", "استخدم مجموعة صور واحدة لكل لون.")
            seen.add(color)


ProductColorImagesFormSet = formset_factory(
    ProductColorImagesUploadForm, formset=BaseProductColorImagesFormSet, extra=1, can_delete=True,
)


ProductVariantFormSet = inlineformset_factory(
    Product, ProductVariant, form=ProductVariantForm, extra=1, can_delete=True,
)
ProductImageFormSet = inlineformset_factory(
    Product, ProductImage, form=ProductEditorImageForm, formset=ProductEditorImageFormSet, extra=1, can_delete=True,
)


class NewsletterSubscriberForm(DashboardModelForm):
    class Meta:
        model = NewsletterSubscriber
        fields = ("email", "is_active")


class ContactMessageStatusForm(DashboardModelForm):
    class Meta:
        model = ContactMessage
        fields = ("status",)


class OrderDetailsForm(DashboardModelForm):
    class Meta:
        model = Order
        fields = ("customer_name", "customer_phone", "customer_email", "governorate", "area", "address_line", "address_details", "notes")
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}


class OrderWorkflowForm(DashboardModelForm):
    TRANSITIONS = {
        "pending_confirmation": {"pending_confirmation", "confirmed", "cancelled"},
        "new": {"new", "confirmed", "cancelled"},
        "confirmed": {"confirmed", "preparing", "cancelled"},
        "preparing": {"preparing", "shipped", "cancelled"},
        "shipped": {"shipped", "delivered"},
        "delivered": {"delivered", "returned"},
        "cancelled": {"cancelled"},
        "returned": {"returned"},
    }
    note = forms.CharField(
        label="ملاحظة التحديث", required=False,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "مثال: تم التواصل مع العميل وتأكيد العنوان"}),
    )

    class Meta:
        model = Order
        fields = ("status", "payment_status")
        labels = {"status": "حالة الطلب", "payment_status": "حالة الدفع"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            allowed = self.TRANSITIONS.get(self.instance.status, {self.instance.status})
            self.fields["status"].choices = [(value, label) for value, label in Order.STATUS if value in allowed]


class StoreSettingsForm(DashboardModelForm):
    class Meta:
        model = StoreSettings
        exclude = ("updated_at",)
        widgets = {
            "hero_title": forms.Textarea(attrs={"rows": 2, "placeholder": "يمكن تقسيم العنوان إلى سطرين"}),
            "hero_description": forms.Textarea(attrs={"rows": 3}),
            "business_hours": forms.TextInput(attrs={"placeholder": "مثال: يوميًا من 10 صباحًا إلى 8 مساءً"}),
            "announcement_text": forms.TextInput(attrs={"placeholder": "اتركه فارغًا لإخفاء شريط الإعلان"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("brand_tagline", "hero_kicker", "hero_title", "hero_description", "announcement_text", "business_hours"):
            self.fields[field].label = f"{self.fields[field].label} بالإنجليزية"


class InfoPageContentForm(DashboardModelForm):
    class Meta:
        model = InfoPageContent
        fields = ("page", "title", "title_ar", "intro", "intro_ar", "body", "body_ar")
        widgets = {"intro": forms.Textarea(attrs={"rows": 3}), "body": forms.Textarea(attrs={"rows": 10})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("title", "intro", "body"):
            self.fields[field].label = f"{self.fields[field].label} بالإنجليزية"
        if self.instance.pk:
            self.fields["page"].disabled = True


class TeamMemberForm(forms.ModelForm):
    password1 = forms.CharField(
        label="كلمة المرور الجديدة", required=False,
        widget=forms.PasswordInput(attrs={"class": "dash-input", "autocomplete": "new-password"}),
        help_text="مطلوبة عند إنشاء مستخدم جديد، واتركها فارغة عند التعديل للاحتفاظ بكلمة المرور الحالية.",
    )
    password2 = forms.CharField(
        label="تأكيد كلمة المرور", required=False,
        widget=forms.PasswordInput(attrs={"class": "dash-input", "autocomplete": "new-password"}),
    )
    can_manage_dashboard = forms.BooleanField(label="السماح باستخدام لوحة التحكم", required=False)
    whatsapp_number = forms.CharField(
        label="واتساب إشعارات الطلبات", required=False, max_length=16,
        widget=forms.TextInput(attrs={"dir": "ltr", "inputmode": "tel", "placeholder": "01XXXXXXXXX"}),
        help_text="أدخل رقمًا مصريًا أو دوليًا دون مسافات. تصل الطلبات للحساب النشط المصرّح له بالإدارة فقط. امسح الرقم لإيقاف التنبيهات.",
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "is_active")
        labels = {
            "username": "اسم المستخدم", "first_name": "الاسم الأول", "last_name": "اسم العائلة",
            "email": "البريد الإلكتروني", "is_active": "الحساب نشط",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "dash-input")
        if self.instance.pk:
            self.fields["can_manage_dashboard"].initial = User.objects.with_perm(
                "orders.manage_orders", is_active=None
            ).filter(pk=self.instance.pk).exists()
            self.initial["whatsapp_number"] = getattr(getattr(self.instance, "admin_whatsapp", None), "number", "")

    def clean_whatsapp_number(self):
        number = self.cleaned_data["whatsapp_number"]
        if not number:
            return ""
        try:
            number = normalize_admin_number(number)
        except ValueError:
            raise forms.ValidationError("أدخل رقم موبايل مصري أو دولي صحيحًا دون مسافات.")
        if AdminWhatsApp.objects.filter(number=number).exclude(user=self.instance.pk).exists():
            raise forms.ValidationError("رقم واتساب مسجل لحساب آخر. استخدم رقمًا مختلفًا لكل عضو.")
        return number

    def clean(self):
        cleaned = super().clean()
        password1, password2 = cleaned.get("password1"), cleaned.get("password2")
        if cleaned.get("whatsapp_number") and not (self.instance.is_superuser or cleaned.get("can_manage_dashboard")):
            if cleaned["whatsapp_number"] == self.initial.get("whatsapp_number"):
                cleaned["whatsapp_number"] = ""
            else:
                self.add_error("whatsapp_number", "فعّل صلاحية استخدام لوحة التحكم لاستقبال إشعارات الطلبات.")
        if not self.instance.pk and not password1:
            self.add_error("password1", "كلمة المرور مطلوبة للمستخدم الجديد.")
        if password1 != password2:
            self.add_error("password2", "كلمتا المرور غير متطابقتين.")
        if password1:
            try:
                validate_password(password1, self.instance)
            except ValidationError as error:
                self.add_error("password1", error)
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password1"):
            user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
            permission = Permission.objects.get(codename="manage_orders", content_type__app_label="orders")
            if self.cleaned_data.get("can_manage_dashboard"):
                user.user_permissions.add(permission)
            elif not user.is_superuser:
                user.user_permissions.remove(permission)
            number = self.cleaned_data["whatsapp_number"]
            if number:
                AdminWhatsApp.objects.update_or_create(user=user, defaults={"number": number})
            else:
                AdminWhatsApp.objects.filter(user=user).delete()
        return user


class OfferBannerForm(DashboardModelForm):
    class Meta:
        model = OfferBanner
        fields = ["title_ar", "title_en", "image", "product", "sort_order", "is_active"]
