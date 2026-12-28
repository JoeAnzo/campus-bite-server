import csv
import io
from decimal import Decimal
from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect, render
from django.urls import path
from api.models import MarketPrice
from .models import Ingredient, Recipe, RecipeIngredient
from django.contrib import admin
from django import forms
from django.utils.html import format_html
from .models import MarketPrice, UserProfile
from .storage import upload_image_to_neon
# Register your models here.

class MarketPriceAdminForm(forms.ModelForm):
    image_file = forms.ImageField(
        required=False,
        label="upload Item Image",
        help_text="Select an image to upload to Neon Storage (overwrites Image URL)"
    )

    class Meta:
        model = MarketPrice
        fields = "__all__"

@admin.register(MarketPrice)
class MarketPriceAdmin(admin.ModelAdmin):
    form = MarketPriceAdminForm

    list_display = (
        'item_name',
        'category',
        'price',
        'currency',
        'quantity',
        'unit',
        'owner_type',
        'updated_at',
    )

    list_filter = ('category','currency','unit',('user',admin.EmptyFieldListFilter))
    search_fields=('item_name','user__email','user__username')
    readonly_fields = ('id','image_preview','updated_at')

    fieldsets = (
        ('Item Details',{
            'fields':('item_name','category','price','currency','quantity','unit','image_preview','image_file','image_url')
        }),
        ('Ownership & Copy-on-write',{
            'fields':('user','parent_item'),
            'description':'Leave User blank to create a Global Default item visible to all users.'
        }),
        ('Metadata', {
            'fields':('id','updated_at'),
            'classes':('collapse',)
        })
    )

    def save_model(self, request, obj, form, change):
        uploaded_file = form.cleaned_data.get("image_file")
        if uploaded_file:
            obj.image_url = upload_image_to_neon(uploaded_file, folder="market-items")
        super().save_model(request, obj, form, change)

    @admin.display(description='Image')
    def image_preview(self,obj):
        if obj.image_url:
            return format_html(
                '<img src="{}" style="width:48px; height:48px; border-radius:6px; object-fit: cover;"/>',
                obj.image_url
            )
        return "No image"

    @admin.display(description='Owner', ordering='user')
    def owner_type(self, obj):
        return obj.user.email if obj.user else "GLOBAL DEFAULT"


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'user_email', 'avatar_preview')
    search_fields = ('user__username', 'user__email')
    readonly_fields = ('avatar_preview',)

    @admin.display(description='Email', ordering='user__email')
    def user_email(self, obj):
        return obj.user.email

    @admin.display(description='Avatar')
    def avatar_preview(self, obj):
        if obj.avatar_url:
            return format_html(
                '<img src="{}" style="width:48px; height:48px; border-radius:50%; object-fit: cover;"/>',
                obj.avatar_url,
            )
        return "No avatar"



class CsvImportForm(forms.Form):
    csv_file = forms.FileField(label="Select CSV File")


class CsvImportMixin:
    change_list_template = "admin/csv_change_list.html"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "import-csv/",
                self.admin_site.admin_view(self.import_csv),
                name=f"{self.model._meta.app_label}_{self.model._meta.model_name}_import_csv",
            ),
        ]
        return custom_urls + urls

    def parse_csv_rows(self, request):
        csv_file = request.FILES["csv_file"]
        decoded = csv_file.read().decode("utf-8-sig")
        return list(csv.DictReader(io.StringIO(decoded)))


@admin.register(Ingredient)
class IngredientAdmin(CsvImportMixin, admin.ModelAdmin):
    list_display = ("slug", "name", "local_name", "market_item", "gram_equivalent", "calories_per_100g", "protein_g")
    search_fields = ("slug", "name", "local_name")

    def import_csv(self, request):
        if request.method == "POST":
            form = CsvImportForm(request.POST, request.FILES)
            if form.is_valid():
                rows = self.parse_csv_rows(request)
                created_count = 0
                for row in rows:
                    market_item = MarketPrice.objects.filter(
                        item_name__iexact=row.get("market_item_name", "").strip(),
                        user__isnull=True,
                    ).first()

                    _, created = Ingredient.objects.update_or_create(
                        slug=row["slug"].strip(),
                        defaults={
                            "name": row["name"].strip(),
                            "local_name": row.get("local_name", "").strip(),
                            "market_item": market_item,
                            "gram_equivalent": Decimal(row.get("gram_equivalent") or 1000),
                            "calories_per_100g": Decimal(row.get("calories_per_100g") or 0),
                            "protein_g": Decimal(row.get("protein_g") or 0),
                            "carbs_g": Decimal(row.get("carbs_g") or 0),
                            "fat_g": Decimal(row.get("fat_g") or 0),
                        },
                    )
                    if created:
                        created_count += 1
                self.message_user(request, f"Imported {len(rows)} ingredients ({created_count} new).", messages.SUCCESS)
                return redirect("..")
        return render(request, "admin/csv_form.html", {"form": CsvImportForm(), "title": "Import Ingredients CSV"})


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1
    autocomplete_fields = ["ingredient"]


@admin.register(Recipe)
class RecipeAdmin(CsvImportMixin, admin.ModelAdmin):
    list_display = ("slug", "title", "local_name", "category", "servings", "prep_time_minutes")
    list_filter = ("category",)
    search_fields = ("slug", "title", "local_name")
    inlines = [RecipeIngredientInline]

    def import_csv(self, request):
        if request.method == "POST":
            form = CsvImportForm(request.POST, request.FILES)
            if form.is_valid():
                rows = self.parse_csv_rows(request)
                created_count = 0
                for row in rows:
                    _, created = Recipe.objects.update_or_create(
                        slug=row["slug"].strip(),
                        defaults={
                            "title": row["title"].strip(),
                            "local_name": row.get("local_name", "").strip(),
                            "category": row.get("category", "lunch").strip(),
                            "servings": int(row.get("servings") or 1),
                            "prep_time_minutes": int(row.get("prep_time_minutes") or 30),
                            "instructions": row.get("instructions", "").strip(),
                        },
                    )
                    if created:
                        created_count += 1
                self.message_user(request, f"Imported {len(rows)} recipes ({created_count} new).", messages.SUCCESS)
                return redirect("..")
        return render(request, "admin/csv_form.html", {"form": CsvImportForm(), "title": "Import Recipes CSV"})


@admin.register(RecipeIngredient)
class RecipeIngredientAdmin(CsvImportMixin, admin.ModelAdmin):
    list_display = ("recipe", "ingredient", "amount_grams", "display_amount")
    search_fields = ("recipe__title", "ingredient__name")

    def import_csv(self, request):
        if request.method == "POST":
            form = CsvImportForm(request.POST, request.FILES)
            if form.is_valid():
                rows = self.parse_csv_rows(request)
                imported = 0
                for row in rows:
                    recipe = Recipe.objects.filter(slug=row["recipe_slug"].strip()).first()
                    ingredient = Ingredient.objects.filter(slug=row["ingredient_slug"].strip()).first()
                    if recipe and ingredient:
                        RecipeIngredient.objects.update_or_create(
                            recipe=recipe,
                            ingredient=ingredient,
                            defaults={
                                "amount_grams": Decimal(row["amount_grams"]),
                                "display_amount": row.get("display_amount", "").strip(),
                            },
                        )
                        imported += 1
                self.message_user(request, f"Linked {imported} recipe ingredients.", messages.SUCCESS)
                return redirect("..")
        return render(request, "admin/csv_form.html", {"form": CsvImportForm(), "title": "Import Recipe Ingredients CSV"})
