from django.contrib.auth.models import AbstractUser
from django.db import models
import uuid

class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrador"
        SELLER = "SELLER", "Vendedor"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.SELLER)

    # Usamos el email como identificador de login en lugar del username
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]  # El username sigue siendo obligatorio para el superusuario

    def __str__(self):
        return self.email