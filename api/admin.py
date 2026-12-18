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
        'price',
        'currency',
        'quantity',
        'unit',
        'owner_type',
        'updated_at',
    )

    list_filter = ('currency','unit',('user',admin.EmptyFieldListFilter))
    search_fields=('item_name','user__email','user__username')
    readonly_fields = ('id','image_preview','updated_at')

    fieldsets = (
        ('Item Details',{
            'fields':('item_name','price','currency','quantity','unit','image_preview','image_file','image_url')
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
