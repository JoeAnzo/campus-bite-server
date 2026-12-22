import csv
import io
from decimal import Decimal,InvalidOperation
from django.db import transaction
from ..models import Ingredient,Recipe,RecipeIngredient

def to_decimal(value,default=None):
    if value is None or str(value).strip() == "":
        return default
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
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
            food_code,
            defaults={
                "name": row["name"].strip(),
                "food_state":row.get("food_state","").strip(),
                "food_group":row.get("food_group","").strip(),
                "density_g_per_ml":to_decimal(row.get("density_g_per_ml")),
                "edible_portion_factor":to_decimal(row.get("edible_portion_factor"),Decimal("1.000")),
                "water_g":to_decimal(row.get("water_g")),
                "energy_kcal":to_decimal(row.get("energy_kcal"),Decimal("0")),
                "protein_g":to_decimal(row.get("protein_g"),Decimal("0")),
                "lipid_total_g":to_decimal(row.get("lipid_total_g"),Decimal("0")),
                "carbohydrate_g":to_decimal(row.get("carbohydrate_g"),Decimal("0")),
                "fibre_g":to_decimal(row.get("fibre_g"),Decimal("0")),
                "calcium_mg":to_decimal(row.get("calcium_mg")),
                "iron_mg":to_decimal(row.get("iron_mg")),
                "zinc_mg":to_decimal(row.get("zinc_mg")),
                "vit_c_mg":to_decimal(row.get("vit_c_mg")),
                "vit_a_rae_mcg":to_decimal(row.get("vit_a_rae_mcg")),
                "folate_total_mcg":to_decimal(row.get("folate_total_mcg")),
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
        Ingredient.objects.update_or_create(
            recipe_code=recipe_code,
            defaults={
                "name":row["name"].strip(),
                "recipe_type":row.get("recipe_type","standard"),
                "standard_serving_g":int(row.get("standard_serving_g") or 350),
                "meal_category":row.get("meal_category","").strip(),
                "prep_time_minutes":int(row.get("prep_time_minutes") or 30),
                "instructions":row.get("instructions","").strip(),
                "is_active":str(row.get("is_active","True")).strip().lower() in ("true", "1", "yes"),
            },
        )

        count += 1
    return count

@transaction.atomic
def import_recipe_ingredients_csv(file_obj) -> tuple[int, int]:
    decoded = file_obj.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(decoded))
    imported,skipped = 0, 0

    for row in reader:
        recipe = Recipe.objects.filter(recipe_code=(row.get("recipe_code") or "").strip()).first()
        ingredient = Ingredient.objects.filter(food_code=(row.get("food_code") or "").strip()).first()
        if not recipe or not ingredient:
            skipped += 1
            continue

        proportion = to_decimal(row.get("proportion"))
        quantity_g = to_decimal(row.get("quantity_g"))
        if quantity_g is None and proportion is not None:
            quantity_g = (proportion * Decimal(recipe.standard_serving_g)).quantize(Decimal("0.01"))

        RecipeIngredient.objects.update_or_create(
            recipe=recipe,
            ingredient=ingredient,
            defaults={
                "proportion":proportion,
                "quantity_g":quantity_g,
                "display_note":row.get("display_note","").strip(),
            },
        )
        imported += 1
    return imported,skipped
            
                                       
