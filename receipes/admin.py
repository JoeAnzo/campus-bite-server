from django.contrib import admin,messages
from django.db.models import Sum
from django import forms
from django.shortcuts import redirect,render
from django.urls import path

from .models import Ingredient,MarketIngredientMap,Recipe,RecipeIngredient
from .services.csv_import import (
    import_ingredients_csv,
    import_recipe_ingredients_csv,
    import_recipes_csv
)

# Register your models here.

class SingleCsvUploadForm(forms.Form):
    csv_file = forms.FileField(label="select CSV file")

class RecipeBundleUploadForm(forms.Form):
    recipes_csv = forms.FileField(label="1. recipes.csv", required=False)
    items_csv = forms.FileField(label="2. recipes_ingredients.csv", required=False)

class MarketIngredientMapInline(admin.TabularInline):
    model = MarketIngredientMap
    extra = 1
    autocomplete_fields = ["market_item"]

@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    change_list_template = "admin/recipes/ingredient_changelist.html"
    list_display = ("food_code","name","food_state","food_group","energy_kcal","protein_g")
    list_filter = ("food_group","food_state")
    search_fields = ("food_code","name")
    ordering = ("food_code",)
    inlines = [MarketIngredientMapInline]

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path("upload-csv/",self.admin_site.admin_view(self.upload_csv_view),name="recipes_ingredient_upload_csv"),

        ]
        return custom_urls + urls

    def upload_csv_view(self, request):
        if request.method == "POST":
            form = SingleCsvUploadForm(request.POST, request.FILES)
            if form.is_valid():
                try:
                    count = import_ingredients_csv(request.FILES["csv_file"])
                    self.message_user(request, f"Successfully imported {count} ingredients.", messages.SUCCESS)
                    return redirect("..")
                except Exception as exc:
                    self.message_user(request, f"Import failed: {exc}", messages.ERROR)
        else:
            form = SingleCsvUploadForm()

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Upload Ingredients CSV",
            "form": form,
        }
        return render(request, "admin/recipes/csv_upload_form.html", context)


@admin.register(MarketIngredientMap)
class MarketIngredientMapAdmin(admin.ModelAdmin):
    list_display = ("market_item","ingredient","grams_per_market_unit")
    search_fields = ("market_item__item_name","ingredient__name","ingredient__food_code")
    autocomplete_fields = ["market_item","ingredient"]

class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 3
    autocomplete_fields = ["ingredient"]
    fields = ("ingredient","proportion","quantity_g","display_note")

@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    change_list_template = "admin/recipes/recipe_changelist.html"
    list_display = ("recipe_code","name","recipe_type","meal_category","standard_serving_g","total_proportion","estimated_kcal","is_active")
    list_filter = ("recipe_type","meal_category","is_active")
    search_fields = ("recipe_code","name")
    list_editable = ("is_active",)
    inlines = [RecipeIngredientInline]

    def get_urls(self):
        urls =  super().get_urls()
        custom_urls = [
            path("upload-csv/",self.admin_site.admin_view(self.upload_csv_view),name="recipe_upload_csv"),
        ]
        return custom_urls + urls

    def upload_csv_view(self, request):
        if request.method == "POST":
            form = RecipeBundleUploadForm(request.POST, request.FILES)
            if form.is_valid():
                try:
                    rec_file = request.FILES.get("recipes_csv")
                    item_file = request.FILES.get("items_csv")
                    if not rec_file and not item_file:
                        self.message_user(request, "Please upload at least one CSV file.", messages.WARNING)
                    else:
                        msgs = []
                        if rec_file:
                            rec_count = import_recipes_csv(rec_file)
                            msgs.append(f"{rec_count} recipes")
                        if item_file:
                            item_count, skipped = import_recipe_ingredients_csv(item_file)
                            msgs.append(f"{item_count} recipe ingredients (skipped {skipped})")
                        self.message_user(request, f"Imported {', '.join(msgs)}.", messages.SUCCESS)
                        return redirect("..")
                except Exception as exc:
                    self.message_user(request, f"Import failed: {exc}", messages.ERROR)
        else:
            form = RecipeBundleUploadForm()

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Upload Recipes & Ingredients CSV",
            "form": form,
        }
        return render(request, "admin/recipes/csv_upload_form.html", context)

    @admin.display(description="Total Proportion")
    def total_proportion(self, obj):
        total = obj.items.aggregate(total=Sum("proportion"))["total"]
        return f"{total:.3f}" if total is not None else "-"

    @admin.display(description="Est. Calories (kcal)")
    def estimated_kcal(self, obj):
        total_kcal = sum(
            (
                (item.quantity_g / 100) * item.ingredient.energy_kcal
                if item.quantity_g is not None
                else 0
            )
            for item in obj.items.select_related("ingredient").all()
        )
        return f"{total_kcal:.0f} Kcal"

