from django.apps import AppConfig


# apps/inventory/apps.py
class InventoryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.inventory"   # <-- Añade "apps."