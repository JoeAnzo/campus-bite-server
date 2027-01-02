import uuid
import secrets
from datetime import timedelta
from django.conf import settings
from django.core.validators import MinValueValidator
from django.utils import timezone

from django.db import models

# Create your models here.

from django.db import models


class MarketUnit(models.TextChoices):
    # Weight
    KG = "kg", "Kilogram (kg)"
    GRAM = "g", "Gram (g)"
    TONNE = "tonne", "Metric Tonne (1000kg)"

    # Volume & Liquids
    LITER = "L", "Liter (L)"
    MILLILITER = "ml", "Milliliter (ml)"
    JERRYCAN_20L = "jerrycan_20l", "Jerrycan (20L)"
    JERRYCAN_5L = "jerrycan_5l", "Jerrycan (5L)"

    # Count & Packaging
    PIECE = "piece", "Piece / Single Item"
    PACK = "pack", "Pack / Packet"
    DOZEN = "dozen", "Dozen (12)"
    TRAY = "tray", "Tray (e.g., Eggs)"
    CRATE = "crate", "Crate (e.g., Soda / Tomatoes)"
    BOX = "box", "Box / Carton"

    # Local Market & Produce Units
    BUNCH = "bunch", "Bunch (e.g., Matooke)"
    CLUSTER = "cluster", "Cluster / Hand (e.g., Bananas)"
    SACK = "sack", "Sack / Bag (e.g., 50kg–100kg)"
    BASIN = "basin", "Basin (Karai)"
    TIN = "tin", "Tin (Debbe / 20L)"
    HEAP = "heap", "Heap / Pile (Fungu)"
    CUP = "cup", "Cup / Mug"
    BOTTLE = "bottle", "Bottle"
    ROLL = "roll", "Roll"






class MarketPrice(models.Model):
    CATEGORY_CHOICES = [
        ("grains", "Grains"),
        ("proteins", "Proteins"),
        ("veggies", "Veggies"),
        ("other", "Other"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="user_overrides"
    )

    parent_item = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="market_prices"
    )

    item_name = models.CharField(max_length=150)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default="other")
    price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    unit = models.CharField(
        max_length=20,
        choices=MarketUnit.choices,
        default=MarketUnit.KG,
    )
    image_url = models.URLField(max_length=500, null=True,blank=True)
    currency = models.CharField(max_length=10,default="UGX")

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user','parent_item'],
                condition=models.Q(parent_item__isnull=False),
                name='unique_user_item_override'
            )
        ]

    def __str__(self):
        owner = self.user.email if self.user else "DEFAULT"
        return f"{self.item_name} ({self.price} {self.currency}/{self.unit} - [{owner}])"




class Ingredient(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=100, unique=True)
    name = models.CharField(max_length=150)
    local_name = models.CharField(max_length=150, blank=True)

    # Links to the global default MarketPrice item (user=None)
    market_item = models.ForeignKey(
        "api.MarketPrice",  # Change to MarketPrice if in the same models.py
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        limit_choices_to={"user__isnull": True},
        related_name="ingredients",
    )
    gram_equivalent = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=1000.00,
        help_text="Weight in grams for 1 unit of the linked MarketPrice item (e.g., 1000 for 1 kg, 50 for 1 egg)",
    )

    # Standard nutrition per 100g
    calories_per_100g = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    protein_g = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    carbs_g = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    fat_g = models.DecimalField(max_digits=7, decimal_places=2, default=0)

    def __str__(self):
        return f"{self.name} ({self.local_name})" if self.local_name else self.name


class Recipe(models.Model):
    CATEGORY_CHOICES = [
        ("breakfast", "Breakfast"),
        ("lunch", "Lunch"),
        ("dinner", "Dinner"),
        ("snack", "Snack"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=120, unique=True)
    title = models.CharField(max_length=200)
    local_name = models.CharField(max_length=200, blank=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="lunch")
    servings = models.PositiveIntegerField(default=1)
    prep_time_minutes = models.PositiveIntegerField(default=30)
    instructions = models.TextField(blank=True)

    def __str__(self):
        return self.title


class RecipeIngredient(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipe = models.ForeignKey(
        Recipe, on_delete=models.CASCADE, related_name="ingredients"
    )
    ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="recipe_usages"
    )
    amount_grams = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        help_text="Raw weight in grams used in this recipe (e.g., 250.00)",
    )
    display_amount = models.CharField(
        max_length=100,
        help_text="Human-readable measure shown in UI (e.g., '4 fingers', '1 cup', '2 tbsp')",
    )

    class Meta:
        unique_together = ("recipe", "ingredient")

    def __str__(self):
        return f"{self.recipe.title} - {self.display_amount} {self.ingredient.name}"






class UserProfile(models.Model):
    DIET_GOAL_CHOICES = [
        ("remain_fit", "Remain Fit"),
        ("gain_weight", "Gain Weight"),
    ]
    BUDGET_PERIOD_CHOICES = [
        ("daily", "Daily"),
        ("weekly", "Weekly"),
        ("monthly", "Monthly"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="campusbite_profile",
    )
    avatar_url = models.URLField(max_length=500, null=True, blank=True)
    diet_goal = models.CharField(max_length=20, choices=DIET_GOAL_CHOICES, default="remain_fit")
    budget_period = models.CharField(max_length=15, choices=BUDGET_PERIOD_CHOICES, default="weekly")
    budget_price = models.PositiveIntegerField(default=35000)
    currency = models.CharField(max_length=10, default="UGX")
    allergies = models.JSONField(default=list, blank=True)
    favorite_foods = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def full_name(self):
        return self.user.get_full_name().strip()

    def __str__(self):
        return f"Profile for {self.user}"


class ShoppingListItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.UUIDField(db_index=True)
    market_price = models.ForeignKey(
        "MarketPrice",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="shopping_items",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="shopping_items",
    )
    item_name = models.CharField(max_length=150)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit = models.CharField(max_length=50, choices=MarketUnit.choices)
    estimated_price = models.PositiveIntegerField(default=0, blank=True)
    currency = models.CharField(max_length=10, default="UGX")
    is_bought = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "client_id"],
                name="unique_user_client_item",
            ),
        ]


class PantryItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="pantry_items",
    )
    market_price = models.ForeignKey(
        "MarketPrice",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pantry_items",
    )
    item_name = models.CharField(max_length=150)
    status = models.CharField(
        max_length=20,
        choices=[("plenty", "Plenty"), ("low", "Low"), ("out", "Out")],
        default="plenty",
    )
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit = models.CharField(max_length=30, choices=MarketUnit.choices, default=MarketUnit.PIECE)
    price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=10, default="UGX")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "market_price"],
                condition=models.Q(market_price__isnull=False),
                name="unique_user_market_pantry_item",
            ),
        ]


class EmailOTP(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_otp"
    )
    code = models.CharField(max_length=4)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def generate_for_user(cls, user):
        code = f"{secrets.randbelow(10**4):04d}"
        otp, _ = cls.objects.update_or_create(
            user=user,
            defaults={"code": code, "attempts": 0, "sent_at": timezone.now()},
        )
        return otp

    def is_expired(self):
        return timezone.now() >= self.sent_at + timedelta(minutes=10)

    def can_resend(self):
        return timezone.now() >= self.sent_at + timedelta(seconds=60)