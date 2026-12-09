import pytest
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.inventory.models import Category, Supplier, Product, StockMovement
from apps.inventory.services import register_movement, InsufficientStockError

User = get_user_model()


# ─────────────────────────────────────────────────────────────
# Fixtures: datos reutilizables para todos los tests
# ─────────────────────────────────────────────────────────────

@pytest.fixture
def user(db):
    """Un usuario de prueba."""
    return User.objects.create_user(
        username="testuser",
        email="test@example.com",
        password="testpass123",
    )


@pytest.fixture
def category(db):
    return Category.objects.create(name="Bebidas")


@pytest.fixture
def supplier(db):
    return Supplier.objects.create(name="Proveedor Test")


@pytest.fixture
def product(db, category, supplier):
    """Un producto con stock 10 y mínimo 3."""
    return Product.objects.create(
        sku="TEST-001",
        name="Producto Test",
        category=category,
        supplier=supplier,
        cost_price=Decimal("1.00"),
        sale_price=Decimal("2.00"),
        stock_current=10,
        stock_minimum=3,
    )


# ─────────────────────────────────────────────────────────────
# Tests del servicio register_movement
# ─────────────────────────────────────────────────────────────

class TestRegisterMovement:

    def test_entry_increases_stock(self, user, product):
        """Una ENTRY de 5 debe sumar 5 al stock."""
        register_movement(
            product_id=product.id,
            user=user,
            movement_type=StockMovement.MovementType.ENTRY,
            quantity=5,
            unit_price=Decimal("1.00"),
        )
        product.refresh_from_db()
        assert product.stock_current == 15  # 10 + 5

    def test_exit_decreases_stock(self, user, product):
        """Una EXIT de 4 debe restar 4 al stock."""
        register_movement(
            product_id=product.id,
            user=user,
            movement_type=StockMovement.MovementType.EXIT,
            quantity=4,
            unit_price=Decimal("2.00"),
        )
        product.refresh_from_db()
        assert product.stock_current == 6  # 10 - 4

    def test_exit_with_insufficient_stock_raises(self, user, product):
        """Una EXIT mayor al stock debe lanzar InsufficientStockError."""
        with pytest.raises(InsufficientStockError):
            register_movement(
                product_id=product.id,
                user=user,
                movement_type=StockMovement.MovementType.EXIT,
                quantity=999,
                unit_price=Decimal("2.00"),
            )

    def test_failed_exit_does_not_modify_stock(self, user, product):
        """Si la EXIT falla, el stock no debe cambiar (atomicidad)."""
        with pytest.raises(InsufficientStockError):
            register_movement(
                product_id=product.id,
                user=user,
                movement_type=StockMovement.MovementType.EXIT,
                quantity=999,
                unit_price=Decimal("2.00"),
            )
        product.refresh_from_db()
        assert product.stock_current == 10  # sin cambios

    def test_failed_exit_does_not_create_movement(self, user, product):
        """Si la EXIT falla, no debe quedar un movimiento huérfano (atomicidad)."""
        count_before = StockMovement.objects.count()
        with pytest.raises(InsufficientStockError):
            register_movement(
                product_id=product.id,
                user=user,
                movement_type=StockMovement.MovementType.EXIT,
                quantity=999,
                unit_price=Decimal("2.00"),
            )
        assert StockMovement.objects.count() == count_before

    def test_multiple_movements_accumulate_correctly(self, user, product):
        """Varios movimientos deben acumularse correctamente."""
        register_movement(
            product_id=product.id, user=user,
            movement_type=StockMovement.MovementType.ENTRY,
            quantity=5, unit_price=Decimal("1.00"),
        )
        register_movement(
            product_id=product.id, user=user,
            movement_type=StockMovement.MovementType.EXIT,
            quantity=3, unit_price=Decimal("2.00"),
        )
        register_movement(
            product_id=product.id, user=user,
            movement_type=StockMovement.MovementType.ENTRY,
            quantity=2, unit_price=Decimal("1.00"),
        )
        product.refresh_from_db()
        assert product.stock_current == 14  # 10 + 5 - 3 + 2

    def test_movement_stores_snapshot_of_unit_price(self, user, product):
        """El unit_price del movimiento no debe cambiar si el producto cambia de precio."""
        movement = register_movement(
            product_id=product.id, user=user,
            movement_type=StockMovement.MovementType.ENTRY,
            quantity=1, unit_price=Decimal("99.99"),
        )
        # Cambiamos el precio del producto
        product.cost_price = Decimal("0.01")
        product.save()

        movement.refresh_from_db()
        assert movement.unit_price == Decimal("99.99")  # snapshot intacto

    def test_movement_assigns_user_correctly(self, user, product):
        """El movimiento debe quedar asociado al usuario que lo registró."""
        movement = register_movement(
            product_id=product.id, user=user,
            movement_type=StockMovement.MovementType.ENTRY,
            quantity=1, unit_price=Decimal("1.00"),
        )
        assert movement.user == user

    def test_invalid_movement_type_raises(self, user, product):
        """Un tipo de movimiento inválido debe lanzar ValidationError."""
        with pytest.raises(ValidationError):
            register_movement(
                product_id=product.id, user=user,
                movement_type="INVALID",
                quantity=1, unit_price=Decimal("1.00"),
            )

    def test_nonexistent_product_raises(self, user):
        """Un product_id inexistente debe lanzar Product.DoesNotExist."""
        with pytest.raises(Product.DoesNotExist):
            register_movement(
                product_id=999999, user=user,
                movement_type=StockMovement.MovementType.ENTRY,
                quantity=1, unit_price=Decimal("1.00"),
            )


# ─────────────────────────────────────────────────────────────
# Tests del modelo (propiedades y restricciones)
# ─────────────────────────────────────────────────────────────

class TestProductModel:

    def test_is_low_stock_true_when_at_minimum(self, product):
        product.stock_current = 3  # igual al mínimo
        assert product.is_low_stock is True

    def test_is_low_stock_true_when_below_minimum(self, product):
        product.stock_current = 1  # por debajo del mínimo
        assert product.is_low_stock is True

    def test_is_low_stock_false_when_above_minimum(self, product):
        product.stock_current = 10
        assert product.is_low_stock is False