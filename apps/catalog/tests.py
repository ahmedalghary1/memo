from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import NoReverseMatch, reverse
from django.conf import settings
from django.utils import translation

from .models import Category, Product, ProductVariant


class CategoryHierarchyTests(TestCase):
    def setUp(self):
        self.men = Category.objects.create(name="رجالي", slug="catalog-men")
        self.trousers = Category.objects.create(name="بناطيل", slug="trousers", parent=self.men)
        self.jeans = Category.objects.create(name="جينز", slug="jeans", parent=self.trousers)
        self.product = Product.objects.create(
            name="بنطال جينز", slug="denim", base_sku="DENIM-1",
            price=Decimal("900"), category=self.jeans, status="active",
        )

    def test_three_levels_are_supported(self):
        self.jeans.full_clean()
        self.assertEqual(self.jeans.depth, 2)
        self.assertEqual(self.jeans.ancestors, [self.men, self.trousers])

    def test_fourth_level_is_rejected(self):
        fourth = Category(name="سكيني", slug="skinny", parent=self.jeans)
        with self.assertRaises(ValidationError):
            fourth.full_clean()

    def test_category_page_responds_for_nested_category(self):
        response = self.client.get(reverse("catalog:category", args=[self.jeans.slug]))
        self.assertEqual(response.status_code, 200)

    def test_kids_theme_is_inherited_by_nested_categories(self):
        kids = Category.objects.create(name="Kids", slug="kids-test", visual_theme="kids")
        tops = Category.objects.create(name="Tops", slug="kids-tops-test", parent=kids)

        response = self.client.get(tops.get_absolute_url())

        self.assertEqual(tops.resolved_visual_theme, "kids")
        self.assertContains(response, 'class="theme-kids')
        self.assertContains(response, "images/memo-kids-logo.jpeg")
        self.assertContains(response, "Big smiles. Bold colours. Little originals.")
        self.assertContains(response, "Little looks are on the way.")

    def test_parent_category_includes_products_from_third_level(self):
        response = self.client.get(reverse("catalog:category", args=[self.men.slug]))
        self.assertContains(response, self.product.name)

    def test_sidebar_renders_expandable_tree_and_opens_active_path(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ar"
        response = self.client.get(reverse("catalog:category", args=[self.jeans.slug]))
        self.assertContains(response, 'class="category-tree"')
        self.assertContains(response, 'class="category-tree__branch"', count=2)
        self.assertContains(response, "عرض كل رجالي")
        self.assertContains(response, "عرض كل بناطيل")

    def test_header_menu_shows_nested_active_categories(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ar"
        hidden = Category.objects.create(name="مخفي", slug="hidden", parent=self.men, is_active=False)
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'class="menu-category"', count=2)
        self.assertContains(response, f'href="{self.jeans.get_absolute_url()}"')
        self.assertContains(response, "عرض كل رجالي")
        self.assertNotContains(response, f'href="{hidden.get_absolute_url()}"')

    def test_unicode_category_and_product_slugs_resolve(self):
        category = Category.objects.create(name="تيشيرتات", slug="تيشيرتات")
        product = Product.objects.create(
            name="تيشيرت عربي", slug="تيشيرت-عربي", base_sku="AR-TEE-1",
            price=Decimal("500"), category=category, status="active",
        )
        self.assertEqual(category.get_absolute_url(), "/shop/category/%D8%AA%D9%8A%D8%B4%D9%8A%D8%B1%D8%AA%D8%A7%D8%AA/")
        self.assertEqual(product.get_absolute_url(), "/shop/product/%D8%AA%D9%8A%D8%B4%D9%8A%D8%B1%D8%AA-%D8%B9%D8%B1%D8%A8%D9%8A/")
        self.assertEqual(self.client.get(category.get_absolute_url()).status_code, 200)
        self.assertEqual(self.client.get(product.get_absolute_url()).status_code, 200)

    def test_unicode_slug_converter_rejects_spaces_and_accepts_arabic(self):
        valid_url = reverse("catalog:category", args=["ملابس-رجالي_2026"])
        self.assertEqual(valid_url, "/shop/category/%D9%85%D9%84%D8%A7%D8%A8%D8%B3-%D8%B1%D8%AC%D8%A7%D9%84%D9%8A_2026/")
        with self.assertRaises(NoReverseMatch):
            reverse("catalog:category", args=["ملابس رجالي"])

    def test_all_slug_models_accept_arabic_values(self):
        from .models import Collection, Color, Size

        objects = [
            Collection(name="الصيف", slug="مجموعة-الصيف"),
            Color(name="أزرق", slug="أزرق", hex_code="#0000FF"),
            Size(name="كبير", slug="كبير"),
        ]
        for obj in objects:
            obj.full_clean()

    def test_variant_options_are_optional_and_sku_is_generated(self):
        variant = ProductVariant.objects.create(product=self.product, stock_quantity=8)
        self.assertEqual(variant.sku, "DENIM-1")
        with translation.override("ar"):
            self.assertEqual(variant.option_label, "بدون خيارات")

    def test_product_without_options_can_be_selected_on_detail_page(self):
        variant = ProductVariant.objects.create(product=self.product, stock_quantity=8)
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, f'"id":{variant.pk}')
        self.assertNotContains(response, "اختر اللون والمقاس لمعرفة التوفر")

    def test_product_detail_swatch_image_and_plain_color(self):
        from .models import Color

        two_tone = Color.objects.create(
            name="White and navy", slug="white-navy", hex_code="#142644",
            swatch_image="swatches/white-navy.png",
        )
        plain = Color.objects.create(name="Sand", slug="sand", hex_code="#D2B48C")
        for color in (two_tone, plain):
            ProductVariant.objects.create(product=self.product, color=color, stock_quantity=2)

        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, f"--swatch-image:url('{two_tone.swatch_image.url}')", count=2)
        self.assertContains(response, f'style="--swatch:{plain.hex_code}"', count=2)

    def test_filters_match_one_available_variant(self):
        from .models import Color, Size

        black = Color.objects.create(name="Black", slug="filter-black", hex_code="#000000")
        white = Color.objects.create(name="White", slug="filter-white", hex_code="#FFFFFF")
        small = Size.objects.create(name="S", slug="filter-s")
        large = Size.objects.create(name="L", slug="filter-l")
        ProductVariant.objects.create(product=self.product, color=black, size=small, stock_quantity=0)
        ProductVariant.objects.create(product=self.product, color=white, size=large, stock_quantity=5)

        url = reverse("catalog:list")
        wrong_combination = self.client.get(url, {"color": black.slug, "size": large.slug})
        self.assertNotIn(self.product, wrong_combination.context["page_obj"].object_list)

        out_of_stock = self.client.get(url, {"color": black.slug, "size": small.slug, "available": "1"})
        self.assertNotIn(self.product, out_of_stock.context["page_obj"].object_list)

        matching = self.client.get(url, {"color": white.slug, "size": large.slug, "available": "1"})
        self.assertIn(self.product, matching.context["page_obj"].object_list)

    def test_invalid_price_filter_does_not_crash_shop(self):
        response = self.client.get(reverse("catalog:list"), {"price_min": "abc", "price_max": "NaN"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.product, response.context["page_obj"].object_list)

    def test_product_detail_selects_requested_color_and_marks_color_images(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import Color, ProductImage, Size

        black = Color.objects.create(name="Black", slug="black-detail", hex_code="#000000")
        sand = Color.objects.create(name="Sand", slug="sand-detail", hex_code="#D8C3A5")
        medium = Size.objects.create(name="M", slug="m-detail")
        ProductVariant.objects.create(product=self.product, color=black, size=medium, stock_quantity=4)
        ProductVariant.objects.create(product=self.product, color=sand, size=medium, stock_quantity=4)
        image = SimpleUploadedFile("sand.gif", b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;", content_type="image/gif")
        ProductImage.objects.create(product=self.product, color=sand, image=image, alt_text="Sand view")

        response = self.client.get(self.product.get_absolute_url(), {"color": sand.slug})

        self.assertEqual(response.context["selected_color"], sand)
        self.assertContains(response, 'value="sand-detail" data-label="Sand" checked')
        self.assertContains(response, 'data-gallery-color="sand-detail"')
