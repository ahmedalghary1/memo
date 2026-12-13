from decimal import Decimal

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse

from apps.orders.models import AdminWhatsApp, Coupon, Order, OrderEvent, OrderItem
from apps.catalog.models import Category, Collection, Color, InventoryMovement, Product, ProductImage, ProductVariant, Size
from apps.core.models import ContactMessage, InfoPageContent, StoreSettings
from django.utils import timezone
from datetime import timedelta


class DashboardPermissionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("staff", password="StrongPass123!", is_staff=True)

    def grant_dashboard(self):
        self.user.user_permissions.add(Permission.objects.get(codename="manage_orders"))

    def test_dashboard_requires_explicit_permission(self):
        self.client.login(username="staff", password="StrongPass123!")
        self.assertEqual(self.client.get(reverse("dashboard:overview")).status_code, 403)
        self.grant_dashboard()
        self.assertEqual(self.client.get(reverse("dashboard:overview")).status_code, 200)

    def test_guest_dashboard_redirects_to_login(self):
        response = self.client.get(reverse("dashboard:overview"))
        self.assertRedirects(response, f"{reverse('dashboard:login')}?next={reverse('dashboard:overview')}")

    def test_authorized_staff_can_update_order_workflow(self):
        self.grant_dashboard()
        self.client.login(username="staff", password="StrongPass123!")
        order = Order.objects.create(
            subtotal=Decimal("700"), shipping_total=Decimal("70"), grand_total=Decimal("770"),
            customer_name="عميل كامل", customer_phone="0100000000", customer_email="guest@example.com",
            governorate="القاهرة", area="المعادي", address_line="شارع 1", address_details="الدور 2",
        )
        response = self.client.post(
            reverse("dashboard:order_update", args=[order.order_number]),
            {"status": "confirmed", "payment_status": "pending", "note": "تم تأكيد الطلب"},
        )
        order.refresh_from_db()
        self.assertRedirects(response, reverse("dashboard:order_detail", args=[order.order_number]))
        self.assertEqual(order.status, "confirmed")
        self.assertTrue(OrderEvent.objects.filter(order=order, status="confirmed", created_by=self.user).exists())

    def test_cancel_restores_stock_and_coupon_only_once(self):
        self.grant_dashboard()
        self.client.force_login(self.user)
        category = Category.objects.create(name="Test", slug="stock-test")
        product = Product.objects.create(name="Tee", slug="stock-tee", base_sku="ST", price=100, category=category, status="active")
        variant = ProductVariant.objects.create(product=product, sku="ST-1", stock_quantity=2)
        coupon = Coupon.objects.create(code="RESTORE", discount_type="fixed", value=10, starts_at=timezone.now()-timedelta(days=1), ends_at=timezone.now()+timedelta(days=1), uses=1)
        order = Order.objects.create(status="pending_confirmation", subtotal=100, grand_total=90, coupon=coupon, customer_name="Customer", customer_phone="0100000000", governorate="القاهرة", area="المعادي", address_line="Street")
        OrderItem.objects.create(order=order, variant=variant, variant_sku=variant.sku, product_name=product.name, quantity=1, unit_price=100, line_total=100)
        url = reverse("dashboard:order_update", args=[order.order_number])
        payload = {"status": "cancelled", "payment_status": "pending", "note": ""}
        self.client.post(url, payload)
        self.client.post(url, payload)
        variant.refresh_from_db()
        coupon.refresh_from_db()
        self.assertEqual(variant.stock_quantity, 3)
        self.assertEqual(coupon.uses, 0)
        self.assertEqual(InventoryMovement.objects.filter(variant=variant, movement_type="return").count(), 1)

    def test_revenue_counts_only_paid_orders(self):
        self.grant_dashboard()
        self.client.force_login(self.user)
        for state in ("pending", "paid"):
            Order.objects.create(status="confirmed", payment_status=state, subtotal=100, grand_total=100, customer_name="Customer", customer_phone="0100000000", governorate="القاهرة", area="المعادي", address_line="Street")
        response = self.client.get(reverse("dashboard:overview"))
        self.assertEqual(response.context["revenue"], 100)

    def test_invalid_order_status_jump_is_rejected(self):
        self.grant_dashboard()
        self.client.force_login(self.user)
        order = Order.objects.create(
            subtotal=Decimal("700"), shipping_total=Decimal("70"), grand_total=Decimal("770"),
            customer_name="Customer", customer_phone="0100000000", customer_email="guest@example.com",
            governorate="القاهرة", area="المعادي", address_line="Street",
        )
        self.client.post(
            reverse("dashboard:order_update", args=[order.order_number]),
            {"status": "shipped", "payment_status": "pending", "note": "skip"},
        )
        order.refresh_from_db()
        self.assertEqual(order.status, "new")

    def test_authorized_staff_can_update_store_settings(self):
        self.grant_dashboard()
        self.client.force_login(self.user)
        response = self.client.post(reverse("dashboard:settings"), {
            "brand_tagline": "Everyday essentials", "announcement_text": "New drop",
            "support_email": "support@example.com", "support_phone": "01000000000",
            "whatsapp_url": "", "instagram_url": "", "business_hours": "10-20",
            "standard_shipping": "80", "express_shipping": "140", "returns_days": "21",
        })
        self.assertRedirects(response, reverse("dashboard:settings"))
        settings = StoreSettings.load()
        self.assertEqual(settings.standard_shipping, Decimal("80"))
        self.assertEqual(settings.returns_days, 21)

    def test_dashboard_controls_home_hero_and_information_pages(self):
        self.grant_dashboard()
        self.client.force_login(self.user)
        listing = self.client.get(reverse("dashboard:data_section", args=["pages"]))
        self.assertContains(listing, "محتوى الصفحات")
        self.assertNotContains(listing, reverse("dashboard:section_create", args=["pages"]))
        self.assertEqual(InfoPageContent.objects.count(), 7)
        settings = StoreSettings.load()
        settings.hero_title = "عنوان جديد"
        settings.hero_description = "وصف جديد للمتجر"
        settings.save()
        self.assertContains(self.client.get(reverse("core:home")), "عنوان جديد")

        edited = InfoPageContent.objects.get(page="about")
        response = self.client.post(reverse("dashboard:section_edit", args=["pages", edited.pk]), {
            "page": "about", "title": "قصتنا", "intro": "مقدمة خاصة", "body": "تفاصيل خاصة",
        })
        self.assertRedirects(response, reverse("dashboard:section_edit", args=["pages", edited.pk]))
        page = self.client.get(reverse("core:info", args=["about"]))
        self.assertContains(page, "قصتنا")
        self.assertContains(page, "تفاصيل خاصة")

    def login_authorized(self):
        self.grant_dashboard()
        self.client.force_login(self.user)

    def test_category_delete_requires_dashboard_access_and_confirmation(self):
        category = Category.objects.create(name="Tops", slug="delete-empty-category")
        url = reverse("dashboard:category_delete", args=[category.pk])
        list_url = reverse("dashboard:data_section", args=["categories"])
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.login_authorized()

        self.assertContains(self.client.get(list_url), url)
        self.assertContains(self.client.get(reverse("dashboard:section_edit", args=["categories", category.pk])), url)
        self.assertContains(self.client.get(url), "حذف الفئة نهائيًا")
        self.assertTrue(Category.objects.filter(pk=category.pk).exists())
        self.assertRedirects(self.client.post(url), list_url)
        self.assertFalse(Category.objects.filter(pk=category.pk).exists())
        self.assertEqual(self.client.get(category.get_absolute_url()).status_code, 404)

    def test_category_delete_preserves_products_and_subcategories(self):
        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="delete-parent-category")
        child = Category.objects.create(name="Shirts", slug="delete-child-category", parent=category)
        product = Product.objects.create(name="Tee", slug="delete-category-tee", base_sku="CATEGORY-TEE", price=500, category=category)
        url = reverse("dashboard:category_delete", args=[category.pk])

        self.assertContains(self.client.get(url), "انقل المنتجات")
        self.assertRedirects(self.client.post(url), url)
        product.refresh_from_db()
        self.assertEqual(product.category_id, category.pk)

        product.category = child
        product.save(update_fields=["category"])
        self.assertContains(self.client.get(url), "انقل الفئات الفرعية")
        self.assertRedirects(self.client.post(url), url)
        child.refresh_from_db()
        self.assertEqual(child.parent_id, category.pk)

    def test_category_delete_cannot_turn_a_category_coupon_into_a_storewide_coupon(self):
        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="delete-coupon-category")
        other = Category.objects.create(name="Pants", slug="keep-coupon-category")
        coupon = Coupon.objects.create(code="CATEGORY-ONLY", discount_type="fixed", value=50, starts_at=timezone.now(), ends_at=timezone.now() + timedelta(days=1))
        coupon.categories.add(category)
        url = reverse("dashboard:category_delete", args=[category.pk])

        self.assertRedirects(self.client.post(url), url)
        self.assertTrue(coupon.categories.filter(pk=category.pk).exists())
        coupon.categories.add(other)
        self.assertRedirects(self.client.post(url), reverse("dashboard:data_section", args=["categories"]))
        self.assertEqual(list(coupon.categories.all()), [other])

    def test_products_list_counts_filtered_results_across_pages(self):
        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="count-tops")
        Product.objects.bulk_create([
            Product(name=f"Tee {index}", slug=f"count-tee-{index}", base_sku=f"COUNT-TEE-{index}", price=500,
                    category=category, status="active" if index < 26 else "draft")
            for index in range(28)
        ])
        response = self.client.get(reverse("dashboard:products"), {"q": "Tee", "status": "active", "page": 2})
        self.assertContains(response, "عدد المنتجات المطابقة <strong>26</strong>")
        self.assertEqual(len(response.context["products"]), 1)
        response = self.client.get(reverse("dashboard:products"), {"q": "missing-match"})
        self.assertContains(response, "عدد المنتجات المطابقة <strong>0</strong>")

    def test_products_list_shows_primary_thumbnail_and_handles_missing_image(self):
        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="thumbnail-tops")
        product = Product.objects.create(name="Tee", slug="thumbnail-tee", base_sku="THUMB-TEE", price=500, category=category, status="active")
        draft = Product.objects.create(name="Polo", slug="thumbnail-polo", base_sku="THUMB-POLO", price=500, category=category)
        alternate = ProductImage.objects.create(product=product, image="products/thumbnail-alt.webp", sort_order=0)
        primary = ProductImage.objects.create(product=product, image="products/thumbnail-primary.webp", sort_order=1, is_primary=True)

        response = self.client.get(reverse("dashboard:products"))
        self.assertContains(response, f'src="{primary.optimized_url}"', count=1)
        self.assertNotContains(response, f'src="{alternate.optimized_url}"')
        self.assertContains(response, "product-cell__image--empty", count=1)
        self.assertContains(response, f'href="{product.get_absolute_url()}" target="_blank"')
        self.assertContains(response, f'class="product-cell" href="{reverse("dashboard:product_edit", args=[draft.pk])}"')

    def test_product_delete_requires_dashboard_access_and_confirmation(self):
        category = Category.objects.create(name="Tops", slug="delete-tops")
        product = Product.objects.create(name="Tee", slug="delete-tee", base_sku="DEL-TEE", price=500, category=category, status="active")
        variant = ProductVariant.objects.create(product=product, stock_quantity=5)
        image = ProductImage.objects.create(product=product, image="products/delete-tee.webp")
        replacement = Product.objects.create(name="Polo", slug="keep-polo", base_sku="KEEP-POLO", price=500, category=category, status="active")
        replacement_variant = ProductVariant.objects.create(product=replacement, stock_quantity=5)
        url = reverse("dashboard:product_delete", args=[product.pk])
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.login_authorized()

        self.assertContains(self.client.get(reverse("dashboard:products")), url)
        self.assertContains(self.client.get(reverse("dashboard:product_edit", args=[product.pk])), url)
        self.assertContains(self.client.get(url), "تأكيد حذف المنتج")
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())
        self.client.post(reverse("cart:add"), {"variant_id": variant.pk})

        self.assertRedirects(self.client.post(url, {"action": "delete"}), reverse("dashboard:products"))
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        self.assertFalse(ProductImage.objects.filter(pk=image.pk).exists())
        self.assertFalse(ProductVariant.objects.filter(pk=variant.pk).exists())
        self.assertEqual(self.client.get(product.get_absolute_url()).status_code, 404)
        self.assertRedirects(self.client.post(reverse("cart:add"), {"variant_id": replacement_variant.pk}), reverse("cart:detail"))
        self.assertEqual(self.client.session["memo_cart"], {str(replacement_variant.pk): 1})

    def test_product_with_order_history_can_be_archived_and_keeps_its_order(self):
        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="history-tops")
        product = Product.objects.create(name="Tee", slug="history-tee", base_sku="HISTORY-TEE", price=500, category=category, status="active")
        variant = ProductVariant.objects.create(product=product)
        order = Order.objects.create(subtotal=500, grand_total=500, customer_name="Buyer", customer_phone="01000000000", address_line="Street")
        item = OrderItem.objects.create(order=order, variant=variant, product_name=product.name, variant_sku=variant.sku, unit_price=500, quantity=1, line_total=500)
        url = reverse("dashboard:product_delete", args=[product.pk])

        self.assertContains(self.client.get(url), "المنتج مرتبط بطلبات أو بحركات مخزون.")
        self.assertRedirects(self.client.post(url, {"action": "delete"}), url)
        product.refresh_from_db()
        self.assertEqual(product.status, "active")
        self.assertRedirects(self.client.post(url, {"action": "archive"}), reverse("dashboard:products"))
        product.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(product.status, "archived")
        self.assertEqual(item.variant_id, variant.pk)
        self.assertEqual(self.client.get(product.get_absolute_url()).status_code, 404)

    def test_product_delete_cannot_turn_a_product_coupon_into_a_storewide_coupon(self):
        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="coupon-tops")
        product = Product.objects.create(name="Tee", slug="coupon-tee", base_sku="COUPON-TEE", price=500, category=category)
        other = Product.objects.create(name="Polo", slug="coupon-polo", base_sku="COUPON-POLO", price=500, category=category)
        coupon = Coupon.objects.create(code="PRODUCT-ONLY", discount_type="fixed", value=50, starts_at=timezone.now(), ends_at=timezone.now() + timedelta(days=1))
        coupon.products.add(product)
        url = reverse("dashboard:product_delete", args=[product.pk])

        self.assertRedirects(self.client.post(url), url)
        self.assertTrue(coupon.products.filter(pk=product.pk).exists())
        coupon.products.add(other)
        self.assertRedirects(self.client.post(url), reverse("dashboard:products"))
        self.assertEqual(list(coupon.products.all()), [other])

    def test_dashboard_has_no_django_admin_dependency(self):
        self.login_authorized()
        response = self.client.get(reverse("dashboard:overview"))
        self.assertNotContains(response, "/django-admin/")

    def test_staff_can_create_unicode_category_and_product_natively(self):
        self.login_authorized()
        response = self.client.post(reverse("dashboard:section_create", args=["categories"]), {
            "name": "ملابس عربية", "slug": "ملابس-عربية", "description": "", "sort_order": 1,
            "seo_title": "", "seo_description": "", "visual_theme": "inherit", "is_active": "on",
        })
        category = Category.objects.get(slug="ملابس-عربية")
        self.assertRedirects(response, reverse("dashboard:section_edit", args=["categories", category.pk]))

        response = self.client.post(reverse("dashboard:product_create"), {
            "name": "Arabic Tee", "name_ar": "تيشيرت عربي", "slug": "تيشيرت-عربي", "base_sku": "AR-TEE",
            "category": category.pk, "short_description": "Cotton tee", "short_description_ar": "تيشيرت قطني",
            "description": "Soft cotton for every day.", "description_ar": "قطن ناعم لكل يوم.",
            "material": "Cotton", "material_ar": "قطن",
            "care_instructions": "Wash cold", "care_instructions_ar": "يغسل بماء بارد",
            "fit_notes": "Relaxed", "fit_notes_ar": "قَصّة مريحة",
            "model_info": "Model wears M", "model_info_ar": "الموديل يرتدي مقاس متوسط",
            "measurement_notes": "Length 70 cm", "measurement_notes_ar": "الطول 70 سم",
            "price": "500", "compare_at_price": "", "cost_price": "", "status": "active",
            "meta_title": "Arabic Tee", "meta_title_ar": "تيشيرت عربي",
            "meta_description": "A cotton tee", "meta_description_ar": "تيشيرت قطني",
        })
        product = Product.objects.get(slug="تيشيرت-عربي")
        self.assertEqual(product.name_ar, "تيشيرت عربي")
        self.assertEqual(product.description_ar, "قطن ناعم لكل يوم.")
        self.assertEqual(product.care_instructions_ar, "يغسل بماء بارد")
        self.assertEqual(product.meta_description_ar, "تيشيرت قطني")
        self.assertRedirects(response, reverse("dashboard:product_edit", args=[product.pk]))

        self.client.cookies["django_language"] = "ar"
        self.assertContains(self.client.get(product.get_absolute_url()), "تيشيرت عربي")
        self.client.cookies["django_language"] = "en"
        self.assertContains(self.client.get(product.get_absolute_url()), "Arabic Tee")

    def test_collection_can_mix_full_category_tree_and_specific_products(self):
        self.login_authorized()
        men = Category.objects.create(name="رجالي", slug="collection-men")
        trousers = Category.objects.create(name="بناطيل", slug="collection-trousers", parent=men)
        jeans = Category.objects.create(name="جينز", slug="collection-jeans", parent=trousers)
        extras = Category.objects.create(name="إضافات", slug="collection-extras")
        nested = Product.objects.create(name="بنطال", slug="collection-denim", base_sku="COL-DENIM", price=500, category=jeans, status="active")
        specific = Product.objects.create(name="حقيبة", slug="collection-bag", base_sku="COL-BAG", price=300, category=extras, status="active")
        response = self.client.post(reverse("dashboard:section_create", args=["collections"]), {
            "name": "تشكيلة جديدة", "slug": "mixed-drop", "description": "قطع مختارة",
            "categories": [men.pk], "products": [nested.pk, specific.pk],
            "starts_at": "", "ends_at": "", "is_active": "on", "sort_order": 0,
            "seo_title": "", "seo_description": "",
        })
        collection = Collection.objects.get(slug="mixed-drop")
        self.assertRedirects(response, reverse("dashboard:section_edit", args=["collections", collection.pk]))
        self.assertEqual(list(collection.categories.values_list("pk", flat=True)), [men.pk])
        self.assertEqual(set(collection.products.values_list("pk", flat=True)), {nested.pk, specific.pk})
        self.assertEqual(set(collection.product_queryset().values_list("pk", flat=True)), {nested.pk, specific.pk})
        page = self.client.get(collection.get_absolute_url())
        self.assertEqual(page.context["page_obj"].paginator.count, 2)
        self.assertContains(page, "بنطال")
        self.assertContains(page, "حقيبة")
        self.assertContains(self.client.get(reverse("catalog:collections")), collection.get_absolute_url())
        self.assertContains(self.client.get(reverse("core:home")), collection.get_absolute_url())
        collection.is_active = False
        collection.save()
        self.assertEqual(self.client.get(collection.get_absolute_url()).status_code, 404)

    def test_inventory_edit_creates_audit_movement(self):
        self.login_authorized()
        category = Category.objects.create(name="فئة", slug="فئة")
        product = Product.objects.create(name="قطعة", slug="قطعة", base_sku="P-1", price=100, category=category, status="active")
        color = Color.objects.create(name="أسود", slug="أسود", hex_code="#000000")
        size = Size.objects.create(name="وسط", slug="وسط")
        variant = ProductVariant.objects.create(product=product, color=color, size=size, sku="P-1-B-M", stock_quantity=3)
        response = self.client.post(reverse("dashboard:section_edit", args=["inventory", variant.pk]), {
            "product": product.pk, "color": color.pk, "size": size.pk, "sku": variant.sku,
            "stock_quantity": 8, "price_override": "", "is_active": "on", "low_stock_threshold": 3,
        })
        self.assertRedirects(response, reverse("dashboard:section_edit", args=["inventory", variant.pk]))
        movement = InventoryMovement.objects.get(variant=variant)
        self.assertEqual(movement.quantity, 5)
        self.assertEqual(movement.created_by, self.user)

    def test_inventory_can_be_created_without_options_or_manual_sku(self):
        self.login_authorized()
        category = Category.objects.create(name="إكسسوارات", slug="إكسسوارات")
        product = Product.objects.create(
            name="حقيبة", slug="حقيبة", base_sku="BAG-1", price=500,
            category=category, status="active",
        )
        response = self.client.post(reverse("dashboard:section_create", args=["inventory"]), {
            "product": product.pk, "color": "", "size": "", "stock_quantity": 12,
            "price_override": "", "is_active": "on", "low_stock_threshold": 3,
        })
        variant = ProductVariant.objects.get(product=product)
        self.assertRedirects(response, reverse("dashboard:section_edit", args=["inventory", variant.pk]))
        self.assertEqual(variant.sku, "BAG-1")
        self.assertIsNone(variant.color)
        self.assertIsNone(variant.size)

    def test_product_editor_saves_colour_size_stock_and_colour_image_together(self):
        import base64
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="editor-tops")
        product = Product.objects.create(name="Tee", slug="editor-tee", base_sku="EDIT-TEE", price=500, category=category, status="active")
        color = Color.objects.create(name="Black", slug="editor-black", hex_code="#000000")
        size = Size.objects.create(name="M", slug="editor-m")
        editor = self.client.get(reverse("dashboard:product_edit", args=[product.pk]))
        self.assertContains(editor, "data-variant-builder")
        self.assertContains(editor, "المقاسات المتاحة")
        image = SimpleUploadedFile(
            "black.png",
            base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="),
            content_type="image/png",
        )
        payload = {
            "name": product.name, "slug": product.slug, "base_sku": product.base_sku,
            "name_ar": "تيشيرت",
            "category": category.pk, "short_description": "", "description": "", "material": "",
            "care_instructions": "", "fit_notes": "", "model_info": "", "measurement_notes": "",
            "price": "500", "compare_at_price": "", "cost_price": "", "status": "active",
            "meta_title": "", "meta_description": "",
            "variants-TOTAL_FORMS": "1", "variants-INITIAL_FORMS": "0", "variants-MIN_NUM_FORMS": "0", "variants-MAX_NUM_FORMS": "1000",
            "variants-0-color": str(color.pk), "variants-0-size": str(size.pk), "variants-0-stock_quantity": "7",
            "variants-0-price_override": "", "variants-0-is_active": "on", "variants-0-low_stock_threshold": "2",
            "images-TOTAL_FORMS": "1", "images-INITIAL_FORMS": "0", "images-MIN_NUM_FORMS": "0", "images-MAX_NUM_FORMS": "1000",
            "images-0-color": str(color.pk), "images-0-image": image, "images-0-alt_text": "Black tee", "images-0-alt_text_ar": "تيشيرت أسود",
            "images-0-sort_order": "0", "images-0-is_primary": "on",
        }

        response = self.client.post(reverse("dashboard:product_edit", args=[product.pk]), payload)

        self.assertRedirects(response, reverse("dashboard:product_edit", args=[product.pk]))
        product.refresh_from_db()
        self.assertEqual(product.name_ar, "تيشيرت")
        self.assertTrue(ProductVariant.objects.filter(product=product, color=color, size=size, stock_quantity=7).exists())
        self.assertTrue(ProductImage.objects.filter(product=product, color=color, alt_text="Black tee", alt_text_ar="تيشيرت أسود").exists())

    def test_product_editor_saves_and_replaces_product_and_color_hover_images(self):
        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="hover-tops")
        product = Product.objects.create(name="Tee", slug="hover-tee", base_sku="HOVER-TEE", price=500, category=category, status="active")
        black = Color.objects.create(name="Black", slug="hover-black", hex_code="#000000")
        blue = Color.objects.create(name="Blue", slug="hover-blue", hex_code="#0000ff")
        for color in (black, blue):
            ProductVariant.objects.create(product=product, color=color, stock_quantity=5)
        images = [
            ProductImage.objects.create(product=product, image=f"products/{name}.webp", color=color, is_primary=primary)
            for name, color, primary in (
                ("hover-front", black, True), ("hover-black-back", black, False),
                ("hover-black-side", black, False), ("hover-blue-front", blue, True),
                ("hover-blue-back", blue, False), ("hover-general", None, False),
            )
        ]
        self.assertEqual(product.secondary_image, images[1])
        url = reverse("dashboard:product_edit", args=[product.pk])
        editor = self.client.get(url)
        self.assertContains(editor, "صورة هوفر المنتج")
        self.assertContains(editor, "صورة هوفر اللون")
        payload = {
            "name": product.name, "slug": product.slug, "base_sku": product.base_sku,
            "category": category.pk, "price": "500", "status": "active",
            "variants-TOTAL_FORMS": "2", "variants-INITIAL_FORMS": "2",
            "images-TOTAL_FORMS": len(images), "images-INITIAL_FORMS": len(images),
            "images-2-is_color_hover": "on", "images-4-is_color_hover": "on", "images-5-is_product_hover": "on",
        }
        for index, variant in enumerate(product.variants.all()):
            payload.update({
                f"variants-{index}-id": variant.pk, f"variants-{index}-color": variant.color_id,
                f"variants-{index}-stock_quantity": 5, f"variants-{index}-low_stock_threshold": 3,
                f"variants-{index}-is_active": "on",
            })
        for index, image in enumerate(images):
            payload.update({
                f"images-{index}-id": image.pk, f"images-{index}-color": image.color_id or "",
                f"images-{index}-sort_order": 0, f"images-{index}-is_primary": "on" if image.is_primary else "",
            })

        self.assertRedirects(self.client.post(url, payload), url)
        self.assertEqual(product.secondary_image, images[5])
        card = self.client.get(category.get_absolute_url())
        self.assertContains(card, f'data-product-hover="{images[5].optimized_url}"')
        for image in (images[2], images[4]):
            self.assertContains(card, f'data-hover-image="{image.optimized_url}"')

        payload["images-1-is_color_hover"] = "on"
        response = self.client.post(url, payload)
        self.assertContains(response, "اختر صورة هوفر واحدة لهذا اللون.")
        payload.pop("images-2-is_color_hover")
        payload.pop("images-5-is_product_hover")
        payload["images-1-is_product_hover"] = "on"
        self.assertRedirects(self.client.post(url, payload), url)
        self.assertEqual(product.secondary_image, images[1])
        self.assertEqual({option["color"].pk: option["hover_image"] for option in product.card_color_options}, {
            black.pk: images[1], blue.pk: images[4],
        })

    def test_new_product_saves_quick_color_options_and_multiple_image_batches(self):
        import base64
        from tempfile import TemporaryDirectory
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="multi-batch-tops")
        other_color = Color.objects.create(name="Black", slug="multi-batch-black", hex_code="#000000")
        create_url = reverse("dashboard:product_create")
        color_url = reverse("dashboard:product_color_create")
        editor = self.client.get(create_url)
        self.assertContains(editor, "data-quick-color-form")
        self.assertContains(editor, "data-add-image-batch")
        color_data = {"quick-color-name": "Deep Blue", "quick-color-name_ar": "أزرق داكن", "quick-color-hex_code": "#262d5f"}
        created = self.client.post(color_url, color_data)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["name"], "أزرق داكن")
        color = Color.objects.get(pk=created.json()["id"])
        self.assertEqual(color.slug, "deep-blue")
        self.assertEqual(self.client.post(color_url, color_data).status_code, 409)

        def upload(name):
            data = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
            return SimpleUploadedFile(name, data, content_type="image/png")

        payload = {
            "name": "Two Colors", "name_ar": "لونان", "slug": "two-colors", "base_sku": "TWO-COLORS",
            "category": category.pk, "price": 500, "status": "active",
            "variants-TOTAL_FORMS": 1, "variants-INITIAL_FORMS": 0,
            "variants-0-color": color.pk, "variants-0-stock_quantity": 4, "variants-0-is_active": "on",
            "variants-0-low_stock_threshold": 3,
            "images-TOTAL_FORMS": 0, "images-INITIAL_FORMS": 0,
            "batch-TOTAL_FORMS": 2, "batch-INITIAL_FORMS": 0,
            "batch-0-color": color.pk, "batch-0-images": [upload("blue-front.png"), upload("blue-back.png")],
            "batch-0-primary_index": 1, "batch-0-hover_index": 0,
            "batch-1-color": other_color.pk, "batch-1-images": [upload("black-front.png")],
        }
        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            response = self.client.post(create_url, payload)
            product = Product.objects.get(slug="two-colors")
            self.assertRedirects(response, reverse("dashboard:product_edit", args=[product.pk]))
            self.assertTrue(product.variants.filter(color=color, stock_quantity=4).exists())
            self.assertEqual(product.images.count(), 3)
            self.assertEqual(product.images.get(color=color, is_primary=True).image.name, "products/blue-back.webp")
            self.assertTrue(product.images.filter(color=color, is_color_hover=True).exists())
            self.assertTrue(product.images.filter(color=other_color, is_primary=True).exists())

    def test_product_editor_saves_batch_images_properly(self):
        import base64
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="batch-tops")
        product = Product.objects.create(name="Batch Tee", slug="batch-tee", base_sku="BATCH-TEE", price=500, category=category, status="active")
        color = Color.objects.create(name="Navy", slug="batch-navy", hex_code="#000080")
        image = SimpleUploadedFile(
            "navy.png",
            base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="),
            content_type="image/png",
        )
        payload = {
            "name": product.name, "slug": product.slug, "base_sku": product.base_sku,
            "name_ar": "تيشيرت كحلي",
            "category": category.pk, "price": "500", "status": "active",
            "variants-TOTAL_FORMS": "0", "variants-INITIAL_FORMS": "0", "variants-MIN_NUM_FORMS": "0", "variants-MAX_NUM_FORMS": "1000",
            "images-TOTAL_FORMS": "0", "images-INITIAL_FORMS": "0", "images-MIN_NUM_FORMS": "0", "images-MAX_NUM_FORMS": "1000",
            "batch-color": str(color.pk),
            "batch-images": [image],
            "batch-primary_index": "0",
        }
        response = self.client.post(reverse("dashboard:product_edit", args=[product.pk]), payload)
        self.assertRedirects(response, reverse("dashboard:product_edit", args=[product.pk]))
        self.assertTrue(ProductImage.objects.filter(product=product, color=color, is_primary=True).exists())
        saved_img = ProductImage.objects.filter(product=product, color=color).first()
        self.assertTrue(saved_img.image)
        self.assertTrue(saved_img.image.storage.exists(saved_img.image.name))

    def test_order_detail_shows_product_images_and_live_store_links(self):
        self.login_authorized()
        category = Category.objects.create(name="Tops", slug="order-photo-tops")
        product = Product.objects.create(name="Tee", slug="order-photo-tee", base_sku="ORDER-TEE", price=500, category=category, status="active")
        archived = Product.objects.create(name="Polo", slug="order-photo-polo", base_sku="ORDER-POLO", price=500, category=category, status="archived")
        color = Color.objects.create(name="Black", slug="order-photo-black", hex_code="#000000")
        variant = ProductVariant.objects.create(product=product, color=color)
        archived_variant = ProductVariant.objects.create(product=archived)
        primary = ProductImage.objects.create(product=product, image="products/order-photo-current.webp", is_primary=True)
        order = Order.objects.create(subtotal=2000, grand_total=2000, customer_name="Buyer", customer_phone="01000000000", address_line="Street")
        for name, sku, linked_variant, image in (
            ("Purchased tee", variant.sku, variant, "/media/products/order-photo-snapshot.webp"),
            ("Legacy tee", variant.sku, None, ""),
            ("Archived polo", archived_variant.sku, archived_variant, "/media/products/order-photo-archived.webp"),
            ("Missing product", "MISSING-SKU", None, ""),
        ):
            OrderItem.objects.create(order=order, variant=linked_variant, product_name=name, variant_sku=sku,
                                     product_image=image, unit_price=500, quantity=1, line_total=500)

        response = self.client.get(reverse("dashboard:order_detail", args=[order.order_number]))
        store_url = product.get_absolute_url() + "?color=order-photo-black"
        self.assertContains(response, f'href="{store_url}" target="_blank"', count=2)
        self.assertContains(response, 'src="/media/products/order-photo-snapshot.webp"')
        self.assertContains(response, f'src="{primary.optimized_url}"')
        self.assertContains(response, 'src="/media/products/order-photo-archived.webp"')
        self.assertNotContains(response, f'href="{archived.get_absolute_url()}"')
        self.assertContains(response, "product-cell__image--empty", count=1)

    def test_staff_can_edit_order_customer_details(self):
        self.login_authorized()
        order = Order.objects.create(
            subtotal=100, grand_total=100, customer_name="قديم", customer_phone="01000000000",
            customer_email="old@example.com", governorate="القاهرة", area="وسط البلد", address_line="شارع 1",
        )
        response = self.client.post(reverse("dashboard:order_details_update", args=[order.order_number]), {
            "customer_name": "اسم جديد", "customer_phone": "01111111111", "customer_email": "new@example.com",
            "governorate": "الجيزة", "area": "الدقي", "address_line": "شارع 2", "address_details": "الدور 3", "notes": "اتصال قبل الوصول",
        })
        order.refresh_from_db()
        self.assertRedirects(response, reverse("dashboard:order_detail", args=[order.order_number]))
        self.assertEqual(order.customer_name, "اسم جديد")
        self.assertTrue(OrderEvent.objects.filter(order=order, note__contains="بيانات العميل").exists())

    def test_staff_can_review_and_close_contact_message(self):
        self.login_authorized()
        contact = ContactMessage.objects.create(name="عميل", email="client@example.com", subject="سؤال", message="تفاصيل السؤال")
        response = self.client.post(reverse("dashboard:section_edit", args=["messages", contact.pk]), {"status": "closed"})
        contact.refresh_from_db()
        self.assertRedirects(response, reverse("dashboard:section_edit", args=["messages", contact.pk]))
        self.assertEqual(contact.status, "closed")

    def test_only_superuser_can_manage_team_and_create_dashboard_user(self):
        self.login_authorized()
        response = self.client.get(reverse("dashboard:team"))
        self.assertEqual(response.status_code, 403)

        owner = User.objects.create_superuser("owner", "owner@example.com", "StrongPass123!")
        self.client.force_login(owner)
        response = self.client.post(reverse("dashboard:team_member_create"), {
            "username": "operator", "first_name": "عضو", "last_name": "الفريق",
            "email": "operator@example.com", "is_active": "on",
            "password1": "AnotherStrong123!", "password2": "AnotherStrong123!",
            "can_manage_dashboard": "on",
            "whatsapp_number": "٠١٢١٢٣٤٥٦٧٨",
        })
        self.assertEqual(response.status_code, 302)
        operator = User.objects.get(username="operator")
        self.assertTrue(operator.check_password("AnotherStrong123!"))
        self.assertTrue(operator.has_perm("orders.manage_orders"))
        self.assertEqual(operator.admin_whatsapp.number, "201212345678")
        self.assertContains(self.client.get(reverse("dashboard:team")), "•••• 5678")
        edit_url = reverse("dashboard:team_member_edit", args=[operator.pk])
        self.assertContains(self.client.get(edit_url), "201212345678")
        owner_url = reverse("dashboard:team_member_edit", args=[owner.pk])
        duplicate = self.client.post(owner_url, {
            "username": "owner", "is_active": "on", "whatsapp_number": "+201212345678",
        })
        self.assertContains(duplicate, "رقم واتساب مسجل لحساب آخر")
        response = self.client.post(edit_url, {
            "username": "operator", "is_active": "on", "can_manage_dashboard": "on",
            "whatsapp_number": "",
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(AdminWhatsApp.eligible().exists())
        self.client.force_login(operator)
        self.assertEqual(self.client.get(edit_url).status_code, 403)
