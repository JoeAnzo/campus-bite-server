from dj_rest_auth.registration.serializers import RegisterSerializer
from dj_rest_auth.serializers import PasswordResetSerializer
from allauth.account.utils import user_pk_to_url_str
from django.conf import settings
from rest_framework import serializers
from django.contrib.auth import get_user_model
from urllib.parse import urlencode
from .models import MarketPrice, MarketUnit, PantryItem, ShoppingListItem, UserProfile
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
    daily_budget = serializers.SerializerMethodField()
    user_id = serializers.IntegerField(source='user.id', read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            'id',
            'user_id',
            'username',
            'full_name',
            'email',
            'avatar_url',
            'diet_goal',
            'budget_period',
            'budget_price',
            'daily_budget',
            'currency',
            'allergies',
            'favorite_foods',
            'has_password',
            'auth_provider'
        ]

        read_only_fields = ['id', 'user_id', 'username', 'email', 'daily_budget', 'has_password', 'auth_provider']

    def validate_allergies(self, value):
        return self._validate_tags(value)

    def validate_favorite_foods(self, value):
        return self._validate_tags(value)

    @staticmethod
    def _validate_tags(value):
        if not isinstance(value, list):
            raise serializers.ValidationError('Expected a list of strings.')
        normalized = []
        seen = set()
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise serializers.ValidationError('Tags must be non-empty strings.')
            tag = item.strip()
            if tag.casefold() not in seen:
                seen.add(tag.casefold())
                normalized.append(tag)
        return normalized

    def get_daily_budget(self, obj):
        if obj.budget_period == 'weekly':
            return obj.budget_price // 7
        if obj.budget_period == 'monthly':
            return obj.budget_price // 30
        return obj.budget_price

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


def resolve_market_price(user, item_name):
    if not item_name:
        return None
    name = item_name.strip()
    if not name:
        return None
    return (
        MarketPrice.objects.filter(user=user, item_name__iexact=name).first()
        or MarketPrice.objects.filter(user__isnull=True, item_name__iexact=name).first()
    )


class ShoppingListItemSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    category = serializers.SerializerMethodField()

    class Meta:
        model = ShoppingListItem
        fields = [
            'id', 'client_id', 'market_price', 'item_name', 'display_name',
            'quantity', 'unit', 'estimated_price', 'currency', 'is_bought',
            'image_url', 'category', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'display_name', 'image_url', 'category', 'created_at', 'updated_at']

    def get_display_name(self, obj):
        return obj.market_price.item_name if obj.market_price else obj.item_name

    def get_image_url(self, obj):
        return obj.market_price.image_url if obj.market_price else None

    def get_category(self, obj):
        return obj.market_price.category if obj.market_price else 'Other'

    def create(self, validated_data):
        request = self.context.get('request')
        if not validated_data.get('market_price') and request:
            validated_data['market_price'] = resolve_market_price(request.user, validated_data.get('item_name'))
        return super().create(validated_data)


class PantryItemSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    category = serializers.SerializerMethodField()

    class Meta:
        model = PantryItem
        fields = [
            'id', 'market_price', 'item_name', 'display_name', 'status',
            'quantity', 'unit', 'price', 'currency', 'image_url', 'category', 'updated_at',
        ]
        read_only_fields = ['id', 'display_name', 'image_url', 'category', 'updated_at']

    def get_display_name(self, obj):
        return obj.market_price.item_name if obj.market_price else obj.item_name

    def get_image_url(self, obj):
        return obj.market_price.image_url if obj.market_price else None

    def get_category(self, obj):
        return obj.market_price.category if obj.market_price else 'Other'

    def create(self, validated_data):
        request = self.context.get('request')
        if not validated_data.get('market_price') and request:
            validated_data['market_price'] = resolve_market_price(request.user, validated_data.get('item_name'))
        if validated_data.get('market_price') and not validated_data.get('item_name'):
            validated_data['item_name'] = validated_data['market_price'].item_name
        return super().create(validated_data)


class ShoppingListSyncItemSerializer(serializers.Serializer):
    client_id = serializers.UUIDField()
    market_price = serializers.UUIDField(required=False, allow_null=True)
    item_name = serializers.CharField(max_length=150, required=False)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=1, required=False)
    unit = serializers.ChoiceField(choices=MarketUnit.choices, required=False)
    estimated_price = serializers.IntegerField(min_value=0, required=False)
    currency = serializers.CharField(max_length=10, required=False, default='UGX')
    is_bought = serializers.BooleanField(required=False, default=False)
    is_deleted = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if not attrs.get('is_deleted'):
            required_fields = ('item_name', 'quantity', 'unit')
            missing = [field for field in required_fields if field not in attrs]
            if missing:
                raise serializers.ValidationError({field: 'This field is required.' for field in missing})
        return attrs


class ShoppingListSyncSerializer(serializers.Serializer):
    items = ShoppingListSyncItemSerializer(many=True)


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
