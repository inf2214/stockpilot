from django.apps import AppConfig


# apps/users/apps.py
class UsersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.users"   # <-- Añade "apps."