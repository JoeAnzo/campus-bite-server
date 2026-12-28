from dj_rest_auth.registration.serializers import RegisterSerializer
from dj_rest_auth.serializers import PasswordResetSerializer
from allauth.account.utils import user_pk_to_url_str
from django.conf import settings
from rest_framework import serializers
from django.contrib.auth import get_user_model
from urllib.parse import urlencode
from .models import MarketPrice, UserProfile
from decimal import Decimal
from rest_framework import serializers
from .models import Ingredient, MarketPrice, Recipe, RecipeIngredient


User = get_user_model()

class CustomRegisterSerializer(RegisterSerializer):
    def validate_email(self, email):
        email = email.strip().lower()

        # 2. Custom Duplicate Email Message (replaces allauth's default message)
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("This email is already in use. Please log in or use another email.")

        # 3. Optional: Custom Email Regex or Domain Restriction
        # Example: Block disposable emails or enforce a specific format
        if not email.endswith(('.com', '.org', '.net', '.ug')):
            raise serializers.ValidationError("Please enter a valid email address with an allowed domain.")

        return email


class CustomPasswordResetSerializer(PasswordResetSerializer):
    def validate_email(self, value):
        value = value.strip().lower()
        # Optional: By default, dj-rest-auth succeeds silently even if the email doesn't exist (for security).
        # If you WANT to tell the user the email wasn't found, uncomment below:
        # if not User.objects.filter(email__iexact=value).exists():
        #     raise serializers.ValidationError("No account found with this email address.")
        return super().validate_email(value)

    def get_email_options(self):
        def frontend_reset_url(request, user, temp_key):
            query = urlencode({
                'uid': user_pk_to_url_str(user),
                'token': temp_key,
            })
            return f'{settings.FRONTEND_URL}/reset-password?{query}'

        return {'url_generator': frontend_reset_url}


class EmailOTPVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.RegexField(r'^\d{4}$')

    def validate_email(self, value):
        return value.strip().lower()


class EmailOTPResendSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class MarketPlaceSerializer(serializers.ModelSerializer):
    is_custom = serializers.SerializerMethodField()

    class Meta:
        model = MarketPrice
        fields = [
            'id',
            'item_name',
            'category',
            'price',
            'unit',
            'quantity',
            'image_url',
            'currency',
            'is_custom',
            'updated_at'
        ]

        read_only_fields = ['id', 'is_custom', 'updated_at']

    def get_is_custom(self,obj):
        return obj.user is not None

class UserProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    full_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    has_password = serializers.SerializerMethodField()
    auth_provider = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = [
            'id',
            'username',
            'full_name',
            'email',
            'avatar_url',
            'has_password',
            'auth_provider'
        ]

        read_only_fields = ['id', 'username', 'email', 'has_password', 'auth_provider']

    def update(self, instance, validated_data):
        full_name = validated_data.pop('full_name', None)
        if full_name is not None:
            name_parts = full_name.strip().split(maxsplit=1)
            instance.user.first_name = name_parts[0] if name_parts else ''
            instance.user.last_name = name_parts[1] if len(name_parts) > 1 else ''
            instance.user.save(update_fields=['first_name', 'last_name'])
        return super().update(instance, validated_data)

    def get_has_password(self, obj):
        return obj.user.has_usable_password()

    def get_auth_provider(self, obj):
        social = obj.user.socialaccount_set.first()
        return social.provider if social else 'email'


class RecipeIngredientSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="ingredient.name", read_only=True)
    local_name = serializers.CharField(source="ingredient.local_name", read_only=True)
    estimated_cost_ugx = serializers.SerializerMethodField()

    class Meta:
        model = RecipeIngredient
        fields = ["id", "name", "local_name", "amount_grams", "display_amount", "estimated_cost_ugx"]

    def get_estimated_cost_ugx(self, obj):
        market_item = obj.ingredient.market_item
        if not market_item:
            return None

        overrides_map = self.context.get("user_overrides", {})
        effective_item = overrides_map.get(market_item.id, market_item)

        total_grams = Decimal(effective_item.quantity) * obj.ingredient.gram_equivalent
        if total_grams <= 0:
            return Decimal("0.00")

        cost = (obj.amount_grams / total_grams) * effective_item.price
        return round(cost, 2)


class RecipeSerializer(serializers.ModelSerializer):
    ingredients = RecipeIngredientSerializer(many=True, read_only=True)
    total_cost_ugx = serializers.SerializerMethodField()
    nutrition_summary = serializers.SerializerMethodField()

    class Meta:
        model = Recipe
        fields = [
            "id",
            "slug",
            "title",
            "local_name",
            "category",
            "servings",
            "prep_time_minutes",
            "instructions",
            "total_cost_ugx",
            "nutrition_summary",
            "ingredients",
        ]

    def get_total_cost_ugx(self, obj):
        overrides_map = self.context.get("user_overrides", {})
        total = Decimal("0.00")

        for item in obj.ingredients.all():
            market_item = item.ingredient.market_item
            if not market_item:
                continue
            effective_item = overrides_map.get(market_item.id, market_item)
            total_grams = Decimal(effective_item.quantity) * item.ingredient.gram_equivalent
            if total_grams > 0:
                total += (item.amount_grams / total_grams) * effective_item.price

        return round(total, 2)

    def get_nutrition_summary(self, obj):
        calories = protein = carbs = fat = Decimal("0.00")
        for item in obj.ingredients.all():
            factor = item.amount_grams / Decimal("100")
            calories += factor * item.ingredient.calories_per_100g
            protein += factor * item.ingredient.protein_g
            carbs += factor * item.ingredient.carbs_g
            fat += factor * item.ingredient.fat_g

        return {
            "calories": round(calories, 1),
            "protein_g": round(protein, 1),
            "carbs_g": round(carbs, 1),
            "fat_g": round(fat, 1),
        }
