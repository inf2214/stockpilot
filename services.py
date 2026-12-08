from django.db import transaction
from django.core.exceptions import ValidationError

from .models import Product, StockMovement


class InsufficientStockError(ValidationError):
    """Se lanza cuando una salida deja el stock en negativo."""
    pass


def register_movement(
    *,
    product_id: int,
    user,
    movement_type: str,
    quantity: int,
    unit_price,
    reference: str | None = None,
    notes: str | None = None,
) -> StockMovement:
    """
    Registra un movimiento de stock y actualiza el stock del producto
    de forma atómica, protegiendo contra condiciones de carrera.

    Reglas de negocio:
    - ENTRY suma al stock.
    - EXIT resta al stock, pero solo si hay suficiente disponible.
    - El movimiento y la actualización del stock ocurren en una sola transacción.
    """
    with transaction.atomic():
        # 1. Bloquea la fila del producto hasta que termine la transacción.
        #    select_for_update() requiere estar dentro de un atomic().
        product = Product.objects.select_for_update().get(pk=product_id)

        # 2. Valida la regla de negocio según el tipo de movimiento.
        if movement_type == StockMovement.MovementType.EXIT:
            if product.stock_current < quantity:
                raise InsufficientStockError(
                    f"Stock insuficiente para '{product.name}'. "
                    f"Disponible: {product.stock_current}, solicitado: {quantity}."
                )
            product.stock_current -= quantity
        elif movement_type == StockMovement.MovementType.ENTRY:
            product.stock_current += quantity
        else:
            raise ValidationError(f"Tipo de movimiento inválido: {movement_type}")

        # 3. Guarda solo el campo que cambió (más seguro y eficiente).
        product.save(update_fields=["stock_current", "updated_at"])

        # 4. Crea el movimiento inmutable (snapshot del precio actual).
        movement = StockMovement.objects.create(
            product=product,
            user=user,
            movement_type=movement_type,
            quantity=quantity,
            unit_price=unit_price,
            reference=reference,
            notes=notes,
        )

        return movement