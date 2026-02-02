"""Admin models"""

# Django
from django.contrib import admin

# AA Industry Tool
from industry_tool.models import (
    Blueprint,
    Material,
    BuildJob,
    BuildClaim,
    StockItem,
    IndustryStructure,
    BuildPayout,
    JobTag,
)


@admin.register(Blueprint)
class BlueprintAdmin(admin.ModelAdmin):
    list_display = ("name", "blueprint_type", "produced_item_name", "material_efficiency")
    list_filter = ("blueprint_type", "material_efficiency")
    search_fields = ("name", "produced_item_name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("material_name", "blueprint", "quantity", "is_reaction")
    list_filter = ("is_reaction",)
    search_fields = ("material_name", "blueprint__name")


@admin.register(BuildJob)
class BuildJobAdmin(admin.ModelAdmin):
    list_display = ("item_name", "quantity", "status", "priority", "created_by")
    list_filter = ("status", "priority", "created_at")
    search_fields = ("item_name", "created_by__username")
    readonly_fields = ("created_at", "updated_at", "completed_at")
    fieldsets = (
        ("Job Information", {
            "fields": ("created_by", "blueprint", "item_name", "quantity")
        }),
        ("Status", {
            "fields": ("status", "priority", "approved_by")
        }),
        ("Pricing", {
            "fields": ("build_cost", "sell_price", "profit")
        }),
        ("Details", {
            "fields": ("notes", "fit_data", "estimated_completion")
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at", "completed_at"),
            "classes": ("collapse",)
        }),
    )


@admin.register(BuildClaim)
class BuildClaimAdmin(admin.ModelAdmin):
    list_display = ("claimed_by", "build_job", "quantity", "status", "claimed_at")
    list_filter = ("status", "claimed_at")
    search_fields = ("claimed_by__username", "build_job__item_name")
    readonly_fields = ("claimed_at", "started_at", "completed_at")


@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = ("item_name", "quantity", "available_quantity", "buffer_quantity")
    list_filter = ("is_exception",)
    search_fields = ("item_name",)
    fieldsets = (
        ("Item Information", {
            "fields": ("eve_type_id", "item_name")
        }),
        ("Stock Levels", {
            "fields": ("quantity", "buffer_quantity", "available_quantity")
        }),
        ("Configuration", {
            "fields": ("is_exception",)
        }),
    )


@admin.register(IndustryStructure)
class IndustryStructureAdmin(admin.ModelAdmin):
    list_display = ("name", "structure_type", "system", "is_default")
    list_filter = ("structure_type", "is_default")
    search_fields = ("name", "system")


@admin.register(BuildPayout)
class BuildPayoutAdmin(admin.ModelAdmin):
    list_display = ("character", "payout_amount", "status", "minutes_worked")
    list_filter = ("status", "calculated_at")
    search_fields = ("character__username",)
    readonly_fields = ("calculated_at", "paid_at")


@admin.register(JobTag)
class JobTagAdmin(admin.ModelAdmin):
    list_display = ("build_job", "tag_type", "tag_value")
    list_filter = ("tag_type",)
    search_fields = ("tag_value",)
