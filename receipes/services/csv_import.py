import csv
import io
from decimal import Decimal, InvalidOperation

from django.db import transaction

from ..models import Ingredient, Recipe, RecipeIngredient


def to_decimal(value, default=None):
    if value is None or str(value).strip() == "":
        return default
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return default


def to_positive_int(value, default):
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


@transaction.atomic
def import_ingredients_csv(file_obj) -> int:
    decoded = file_obj.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(decoded))
    count = 0
    for row in reader:
        food_code = (row.get("food_code") or "").strip()
        if not food_code:
            continue
        Ingredient.objects.update_or_create(
            food_code=food_code,
            defaults={
                "name": (row.get("name") or "").strip(),
                "food_state": (row.get("food_state") or "").strip(),
                "food_group": (row.get("food_group") or "").strip(),
                "density_g_per_ml": to_decimal(row.get("density_g_per_ml")),
                "editable_portion_factor": to_decimal(
                    row.get("editable_portion_factor")
                    or row.get("edible_portion_factor"),
                    Decimal("1.000"),
                ),
                "water_g": to_decimal(row.get("water_g")),
                "energy_kcal": to_decimal(row.get("energy_kcal"), Decimal("0")),
                "protein_g": to_decimal(row.get("protein_g"), Decimal("0")),
                "lipid_total_g": to_decimal(row.get("lipid_total_g"), Decimal("0")),
                "carbohydrate_g": to_decimal(row.get("carbohydrate_g"), Decimal("0")),
                "fibre_g": to_decimal(
                    row.get("fibre_g") or row.get("fiber_g"), Decimal("0")
                ),
                "calcium_mg": to_decimal(row.get("calcium_mg")),
                "iron_mg": to_decimal(row.get("iron_mg")),
                "zinc_mg": to_decimal(row.get("zinc_mg")),
                "vit_c_mg": to_decimal(row.get("vit_c_mg")),
                "vit_a_rae_mcg": to_decimal(row.get("vit_a_rae_mcg")),
                "folate_total_mcg": to_decimal(row.get("folate_total_mcg")),
            },
        )
        count += 1
    return count


@transaction.atomic
def import_recipes_csv(file_obj) -> int:
    decoded = file_obj.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(decoded))
    count = 0
    for row in reader:
        recipe_code = (row.get("recipe_code") or "").strip()
        if not recipe_code:
            continue
        Recipe.objects.update_or_create(
            recipe_code=recipe_code,
            defaults={
                "name": (row.get("name") or "").strip(),
                "recipe_type": row.get("recipe_type") or "standard",
                "standard_serving_g": to_positive_int(row.get("standard_serving_g"), 350),
                "meal_category": (row.get("meal_category") or "").strip(),
                "prep_time_minutes": to_positive_int(row.get("prep_time_minutes"), 30),
                "instructions": (row.get("instructions") or "").strip(),
                "is_active": (row.get("is_active") or "True").strip().lower()
                in ("true", "1", "yes"),
            },
        )
        count += 1
    return count


@transaction.atomic
def import_recipe_ingredients_csv(file_obj) -> tuple[int, int]:
    decoded = file_obj.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(decoded))
    imported, skipped = 0, 0

    for row in reader:
        recipe_code = (row.get("recipe_code") or "").strip()
        food_code = (row.get("food_code") or "").strip()
        recipe = Recipe.objects.filter(recipe_code=recipe_code).first()
        ingredient = Ingredient.objects.filter(food_code=food_code).first()
        if not recipe or not ingredient:
            skipped += 1
            continue

        proportion = to_decimal(row.get("proportion"))
        quantity_g = to_decimal(row.get("quantity_g"))
        if quantity_g is None and proportion is not None:
            quantity_g = (
                proportion * Decimal(recipe.standard_serving_g)
            ).quantize(Decimal("0.01"))
        if quantity_g is None or quantity_g < Decimal("0.1"):
            skipped += 1
            continue

        RecipeIngredient.objects.update_or_create(
            recipe=recipe,
            ingredient=ingredient,
            defaults={
                "proportion": proportion,
                "quantity_g": quantity_g,
                "display_note": (row.get("display_note") or "").strip(),
            },
        )
        imported += 1
    return imported, skipped
            
                                       
