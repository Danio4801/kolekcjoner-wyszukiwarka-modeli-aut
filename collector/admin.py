from django.contrib import admin

from .models import Manufacturer, Product, Scan, Source, Store

admin.site.site_header = "Kolekcjoner — administracja"
admin.site.register([Manufacturer, Store])


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("store", "manufacturer", "enabled", "last_success")
    readonly_fields = ("last_success",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "source", "price", "in_catalog", "first_seen")
    list_filter = ("source", "in_catalog")
    search_fields = ("name", "external_id")
    readonly_fields = ("search_name", "first_seen", "last_seen")


@admin.register(Scan)
class ScanAdmin(admin.ModelAdmin):
    list_display = ("source", "started_at", "success", "product_count", "new_count")
    readonly_fields = ("source", "started_at", "finished_at", "success", "product_count", "new_count", "error")

    def has_add_permission(self, request):
        return False
