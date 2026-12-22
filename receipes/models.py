from django.db import models
from django.core.validators import MinValueValidator

# Create your models here.

class Ingredient(models.Model):
    food_code = models.CharField(max_length=20, unique=True,db_index=True)
    name = models.CharField(max_length=255)
    food_state = models.CharField(max_length=50, blank=True)
    food_group = models.CharField(max_length=100, blank=True)

    density_g_per_ml = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    editable_portion_factor = models.DecimalField(max_digits=4, decimal_places=3, null=True, default=1.000)

    water_g = models.DecimalField(max_digits=6,decimal_places=2,null=True,blank=True)
    energy_kcal = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    protein_g = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    lipid_total_g = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    carbohydrate_g = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    fibre_g = models.DecimalField(max_digits=6, decimal_places=2, default=0)

    calcium_mg = models.DecimalField(max_digits=7, decimal_places=2,null=True,blank=True)
    iron_mg = models.DecimalField(max_digits=6, decimal_places=2,null=True,blank=True)
    zinc_mg = models.DecimalField(max_digits=6, decimal_places=2,null=True,blank=True)
    vit_c_mg = models.DecimalField(max_digits=6, decimal_places=2,null=True,blank=True)
    vit_a_rae_mcg = models.DecimalField(max_digits=6, decimal_places=2,null=True,blank=True)
    folate_total_mcg = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)

    def __str__(self):
        return f"{self.food_code} - {self.name}"

class MarketIngredientMap(models.Model):
    market_item = models.OneToOneField(
        "api.MarketPrice",
        on_delete=models.CASCADE,
        related_name="nutrition_map",
    )
    ingredient = models.ForeignKey(
        Ingredient,
        on_delete=models.PROTECT,
        related_name="market_mappings",
    )
    grams_per_market_unit = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
        help_text="Raw weight in grams for 1 unit of MarketPrice (e.g., 1 kg = 1000g)",
    )

    def __str__(self):
        return f"{self.market_item} -> {self.ingredient.name}"

class Recipe(models.Model):
    RECIPE_TYPES = [
        ("standard","Standard"),
        ("standard_modified","Standard Modified"),
        ("custom","User/App Custom"),
    ]

    recipe_code = models.CharField(max_length=20,unique=True,null=True,blank=True)
    name = models.CharField(max_length=255)
    recipe_type = models.CharField(max_length=30,choices=RECIPE_TYPES,default="standard")
    standard_serving_g = models.PositiveIntegerField(default=350)

    meal_category = models.CharField(max_length=50,blank=True)
    prep_time_minutes = models.PositiveIntegerField(default=30)
    instructions = models.TextField(blank=True)
    image_url = models.URLField(blank=True, null=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name

class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE,related_name="items")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT,related_name="used_in_recipes")
    proportion = models.DecimalField(max_digits=6,decimal_places=4,null=True,blank=True)
    quantity_g = models.DecimalField(max_digits=7,decimal_places=2, validators=[MinValueValidator(0.1)])
    display_note = models.CharField(max_length=100,blank=True)

    class Meta:
        unique_together = ("recipe","ingredient")

    def save(self,*args,**kwargs):
        if self.quantity_g is None and self.proportion is not None:
            self.quantity_g = self.proportion * self.recipe.standard_serving_g
        super().save(*args,**kwargs)





    
