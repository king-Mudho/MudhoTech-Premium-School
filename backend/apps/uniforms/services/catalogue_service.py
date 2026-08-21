"""
The uniform catalogue, and the stock behind it.

★ A variant does not keep its own stock. Creating one creates the backing
`inventory.Item`, so a shirt in the uniform shop is the same object the
storekeeper receives, counts, values and transfers. Legacy kept
`uniformitem.quantity varchar(200)` and `originalqnty` on the catalogue row —
a second stock system that `item_stock` knew nothing about, with no cost, no
movement history and no guard against going negative.

BR-UNI-009  A variant's stock is its item's stock.
BR-UNI-010  Attributes are fields, not group/value text pairs.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils.text import slugify

from apps.core.fields import ZERO
from apps.uniforms.models import UniformProduct, UniformVariant

QUANTUM = Decimal("0.0001")

#: The item category uniform stock is filed under, so the storekeeper's reports
#: and the shop's agree without a second taxonomy.
UNIFORM_CATEGORY = "Uniforms"


class CatalogueError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def uniform_category():
    """The single category uniforms live in, created on first use."""
    from apps.inventory.models import ItemCategory

    category, _ = ItemCategory.objects.get_or_create(
        name=UNIFORM_CATEGORY,
        defaults={"description": "Stock sold through the uniform shop."},
    )
    return category


def _item_code(product, size, colour, style, gender):
    """
    A stable, readable stock code — `UNI-SHIRT-M-WHITE`.

    Legacy had no code on `uniformitem` at all: an item was identified by its
    name plus six `varchar` group/value columns.
    """
    bits = [product.code]
    for part in (size, colour, style):
        if part:
            bits.append(slugify(part).upper()[:8])
    if gender and gender != "any":
        bits.append(gender.upper()[:4])
    base = "-".join(bits)[:32]

    from apps.inventory.models import Item

    code = base
    suffix = 1
    while Item.all_objects.filter(code=code).exists():
        tail = f"-{suffix}"
        code = f"{base[: 32 - len(tail)]}{tail}"
        suffix += 1
    return code


@transaction.atomic
def create_variant(
    *,
    product,
    size="",
    colour="",
    style="",
    gender="any",
    selling_price,
    unit_cost=ZERO,
    reorder_level=0,
    user=None,
) -> UniformVariant:
    """
    Add a sellable version of a garment, and the stock item behind it.

    ★ Cost and price are separate numbers on separate objects. Legacy stored
    `costprice` and `sellingprice` side by side as `varchar(200)`, so a price
    could be "12.50 each" and nothing would object.
    """
    from apps.inventory.models import Item

    selling_price = _q(selling_price)
    unit_cost = _q(unit_cost)
    if selling_price < ZERO or unit_cost < ZERO:
        raise CatalogueError("negative_money", "Prices cannot be negative.")

    duplicate = UniformVariant.objects.filter(
        product=product, size=size, colour=colour, style=style, gender=gender
    ).exists()
    if duplicate:
        raise CatalogueError(
            "variant_exists",
            f"{product.name} already has that size, colour and style.",
        )

    item = Item.objects.create(
        code=_item_code(product, size, colour, style, gender),
        name=" ".join(b for b in [product.name, size, colour, style] if b)[:200],
        category=uniform_category(),
        unit="each",
        unit_cost=unit_cost,
        reorder_level=reorder_level,
        description=f"Uniform variant of {product.code}",
        created_by=user,
        updated_by=user,
    )
    return UniformVariant.objects.create(
        product=product,
        item=item,
        size=size,
        colour=colour,
        style=style,
        gender=gender,
        selling_price=selling_price,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def set_price(*, variant, selling_price, user=None) -> UniformVariant:
    """
    Reprice a variant.

    Sales already made keep the price they were charged at, because
    `UniformSaleLine.unit_price` was copied at the time — legacy read the
    current `sellingprice` whenever it rendered a past sale, so a price change
    silently restated history.
    """
    selling_price = _q(selling_price)
    if selling_price < ZERO:
        raise CatalogueError("negative_money", "A price cannot be negative.")
    variant.selling_price = selling_price
    variant.updated_by = user
    variant.save(update_fields=["selling_price", "updated_by", "updated_at"])
    return variant


@transaction.atomic
def set_cost(*, variant, unit_cost, user=None) -> UniformVariant:
    """Cost belongs to the stock item, not to the shop's price list."""
    unit_cost = _q(unit_cost)
    if unit_cost < ZERO:
        raise CatalogueError("negative_money", "A cost cannot be negative.")
    variant.item.unit_cost = unit_cost
    variant.item.updated_by = user
    variant.item.save(update_fields=["unit_cost", "updated_by", "updated_at"])
    return variant


@transaction.atomic
def deactivate_variant(*, variant, user=None) -> UniformVariant:
    """
    Take a variant off sale without touching its stock or its history.

    Legacy deleted the `uniformitem` row, which left every past `uniformpos` row
    referring to an item that no longer existed — the sale could still be listed
    but no longer said what had been sold.
    """
    if variant.sale_lines.filter(sale__status="draft").exists():
        raise CatalogueError(
            "variant_in_draft_sale",
            f"{variant.label} is in an open sale. Complete or discard it first.",
        )
    variant.is_active = False
    variant.updated_by = user
    variant.save(update_fields=["is_active", "updated_by", "updated_at"])

    variant.item.is_active = False
    variant.item.save(update_fields=["is_active", "updated_at"])
    return variant


def stock_levels(*, store=None, low_only=False, product=None, as_of=None):
    """
    What the shop has on the shelf, at cost and at retail.

    Legacy's `Unifstocklevel` read `uniformitem.quantity` — a `varchar(200)` on
    the catalogue row that only the uniform module ever wrote to, and which no
    stock movement had to agree with. This reads the real ledger.
    """
    from apps.inventory.services import stock_service

    variants = UniformVariant.objects.select_related("product", "item").filter(
        is_active=True
    )
    if product is not None:
        variants = variants.filter(product=product)

    rows = []
    cost_value = ZERO
    retail_value = ZERO
    for variant in variants:
        on_hand = stock_service.stock_on_hand(variant.item, store=store, as_of=as_of)
        if low_only and on_hand > variant.item.reorder_level:
            continue
        at_cost = _q(variant.item.unit_cost * on_hand)
        at_retail = _q(variant.selling_price * on_hand)
        rows.append(
            {
                "variant": variant.pk,
                "code": variant.item.code,
                "product": variant.product.name,
                "size": variant.size,
                "colour": variant.colour,
                "style": variant.style,
                "gender": variant.get_gender_display(),
                "on_hand": on_hand,
                "reorder_level": variant.item.reorder_level,
                "below_reorder": on_hand <= variant.item.reorder_level,
                "unit_cost": _q(variant.item.unit_cost),
                "selling_price": variant.selling_price,
                "value_at_cost": at_cost,
                "value_at_retail": at_retail,
            }
        )
        cost_value += at_cost
        retail_value += at_retail

    return {
        "as_of": as_of,
        "rows": rows,
        "total_at_cost": cost_value,
        "total_at_retail": retail_value,
    }
