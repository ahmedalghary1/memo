import re
from contextlib import closing
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Prefetch
from django.utils.text import slugify
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.utils.exceptions import InvalidFileException

from apps.catalog.models import Category, Product, ProductImage, ProductVariant, Size


COLUMNS = {
    "base_sku": "الكود", "name_ar": "اسم المنتج بالعربي", "name": "اسم المنتج بالإنجليزي",
    "category_ar": "القسم بالعربي", "category": "القسم بالإنجليزي",
    "sizes_ar": "المقاسات", "sizes": "المقاسات بالإنجليزي",
    "price": "سعر البيع", "imported_quantity": "الكمية الإجمالية",
    "short_description_ar": "الوصف المختصر بالعربي", "short_description": "الوصف المختصر بالإنجليزي",
    "description_ar": "الوصف الكامل بالعربي", "description": "الوصف الكامل بالإنجليزي",
}


def unique_slug(model, name):
    base = slugify(name, allow_unicode=True)[:50].strip("-") or "item"
    candidate = base
    number = 1
    while model.objects.filter(slug=candidate).exists():
        number += 1
        suffix = f"-{number}"
        candidate = base[:50-len(suffix)] + suffix
    return candidate


def named_option(model, name, arabic):
    if not name:
        raise ValueError("الاسم بالإنجليزية مطلوب للقسم والمقاس.")
    options = list(model.objects.filter(name__iexact=name)[:2])
    if len(options) > 1:
        raise ValueError(f"يوجد أكثر من خيار بنفس الاسم: {name}")
    if options:
        option = options[0]
        if arabic and not option.name_ar:
            option.name_ar = arabic
            option.full_clean()
            option.save(update_fields=["name_ar"])
        return option
    option = model(name=name, name_ar=arabic, slug=unique_slug(model, name))
    option.full_clean()
    option.save()
    return option


def add_product(data):
    sku = data["base_sku"]
    if not sku:
        raise ValueError("كود المنتج مطلوب.")
    if Product.objects.filter(base_sku__iexact=sku).exists():
        return False
    category = named_option(Category, data.pop("category"), data.pop("category_ar"))
    sizes = [s.strip() for s in re.split("[,،]", data.pop("sizes")) if s.strip()]
    sizes_ar = [s.strip() for s in re.split("[,،]", data.pop("sizes_ar")) if s.strip()]
    if sizes_ar and len(sizes) != len(sizes_ar):
        raise ValueError("عدد المقاسات بالعربي والإنجليزي مختلف.")
    product = Product(**data, category=category, slug=unique_slug(Product, sku), status="draft")
    product.imported_quantity = data["imported_quantity"] or None
    product.full_clean()
    if product.price < 0:
        raise ValueError("سعر البيع يجب أن يكون صفرًا أو أكبر.")
    product.save()
    for i, name in enumerate(sizes):
        size = named_option(Size, name, sizes_ar[i] if sizes_ar else "")
        ProductVariant.objects.get_or_create(product=product, size=size)
    return True


@transaction.atomic
def import_products(upload):
    if not upload or not upload.name.lower().endswith(".xlsx"):
        raise ValueError("اختر ملف Excel بصيغة xlsx.")
    try:
        with ZipFile(upload) as archive:
            if sum(item.file_size for item in archive.infolist()) > 64 * 1024 * 1024:
                raise ValueError("حجم محتويات الملف أكبر من 64 ميجابايت.")
        with closing(load_workbook(upload, read_only=True, keep_links=False)) as workbook:
            if "Products" not in workbook.sheetnames:
                raise ValueError("ورقة Products غير موجودة.")
            sheet = workbook["Products"]
            sheet.reset_dimensions()
            rows = sheet.iter_rows(values_only=True)
            headers = [str(v).strip() for v in next(rows, ())]
            for title in COLUMNS.values():
                if headers.count(title) != 1:
                    raise ValueError(f"العمود مطلوب مرة واحدة: {title}")
            indexes = {key: headers.index(title) for key, title in COLUMNS.items()}
            created = skipped = 0
            for number, row in enumerate(rows, 2):
                data = {key: str(row[i]).strip() if i < len(row) and row[i] is not None else ""
                        for key, i in indexes.items()}
                if not any(data.values()):
                    continue
                try:
                    if add_product(data):
                        created += 1
                    else:
                        skipped += 1
                except (ValueError, ValidationError) as exc:
                    raise ValueError(f"خطأ في الصف {number}: {exc}") from exc
            return created, skipped
    except (BadZipFile, InvalidFileException, KeyError, OSError, ParseError, SyntaxError, EOFError) as exc:
        raise ValueError("تعذرت قراءة ملف Excel.") from exc


def append_row(sheet, values):
    cells = []
    for value in values:
        cell = WriteOnlyCell(sheet, value=value)
        if isinstance(value, str):
            cell.data_type = "s"
        cells.append(cell)
    sheet.append(cells)


def export_products(output):
    workbook = Workbook(write_only=True)
    products, variants, images = [workbook.create_sheet(name) for name in ("Products", "Variants", "Images")]
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "B2"
        sheet.sheet_view.rightToLeft = True
    append_row(products, [*COLUMNS.values(), "الحالة", "المخزون الحالي", "سعر المقارنة", "التكلفة"])
    append_row(variants, ["كود المنتج", "كود الخيار", "اللون بالعربي", "اللون بالإنجليزي", "كود اللون",
                          "المقاس بالعربي", "المقاس بالإنجليزي", "المخزون", "السعر الخاص", "نشط", "حد المخزون المنخفض"])
    append_row(images, ["كود المنتج", "اللون بالعربي", "اللون بالإنجليزي", "رابط الصورة",
                        "الوصف بالعربي", "الوصف بالإنجليزي", "رئيسية", "الترتيب"])
    catalog = Product.objects.select_related("category").prefetch_related(
        Prefetch("variants", queryset=ProductVariant.objects.select_related("color", "size").order_by("pk")),
        Prefetch("images", queryset=ProductImage.objects.select_related("color")),
    ).order_by("pk")
    for product in catalog.iterator(chunk_size=200):
        sizes = {}
        stock = 0
        for variant in product.variants.all():
            color, size = variant.color, variant.size
            if size:
                sizes[size.pk] = size
            stock += variant.stock_quantity
            append_row(variants, [product.base_sku, variant.sku, color and color.name_ar,
                                  color and color.name, color and color.hex_code, size and size.name_ar,
                                  size and size.name, variant.stock_quantity, variant.price_override,
                                  variant.is_active, variant.low_stock_threshold])
        append_row(products, [product.base_sku, product.name_ar, product.name, product.category.name_ar,
                              product.category.name, ", ".join(s.name_ar or s.name for s in sizes.values()),
                              ", ".join(s.name for s in sizes.values()), product.price, product.imported_quantity,
                              product.short_description_ar, product.short_description, product.description_ar,
                              product.description, product.get_status_display(), stock, product.compare_at_price,
                              product.cost_price])
        for image in product.images.all():
            append_row(images, [product.base_sku, image.color and image.color.name_ar, image.color and image.color.name,
                                image.image.url if image.image else "", image.alt_text_ar, image.alt_text,
                                image.is_primary, image.sort_order])
    workbook.save(output)
