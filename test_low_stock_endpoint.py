import pytest
from decimal import Decimal
from rest_framework.test import APIClient
from rest_framework import status

from apps.inventory.models import Category, Supplier, Product
from django.contrib.auth import get_user_model

User = get_user_model()


# ─────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────

@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def authenticated_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


@pytest.fixture
def low_stock_products(db, category, supplier):
    """Crea productos con diferentes escenarios de stock."""
    return {
        'critical_zero': Product.objects.create(
            sku='LOW-001', name='Agotado Pequeño',
            category=category, supplier=supplier,
            cost_price=Decimal('1.00'), sale_price=Decimal('2.00'),
            stock_current=0, stock_minimum=5,
        ),
        'critical_zero_big': Product.objects.create(
            sku='LOW-002', name='Agotado Grande',
            category=category, supplier=supplier,
            cost_price=Decimal('1.00'), sale_price=Decimal('2.00'),
            stock_current=0, stock_minimum=100,
        ),
        'high_half': Product.objects.create(
            sku='LOW-003', name='Mitad del Mínimo',
            category=category, supplier=supplier,
            cost_price=Decimal('1.00'), sale_price=Decimal('2.00'),
            stock_current=5, stock_minimum=10,
        ),
        'medium_almost': Product.objects.create(
            sku='LOW-004', name='Casi en Mínimo',
            category=category, supplier=supplier,
            cost_price=Decimal('1.00'), sale_price=Decimal('2.00'),
            stock_current=8, stock_minimum=10,
        ),
        'ok_above': Product.objects.create(
            sku='OK-001', name='Stock Saludable',
            category=category, supplier=supplier,
            cost_price=Decimal('1.00'), sale_price=Decimal('2.00'),
            stock_current=20, stock_minimum=10,
        ),
        'inactive_low': Product.objects.create(
            sku='INACTIVE-001', name='Inactivo con Stock Bajo',
            category=category, supplier=supplier,
            cost_price=Decimal('1.00'), sale_price=Decimal('2.00'),
            stock_current=0, stock_minimum=5, is_active=False,
        ),
        'zero_minimum': Product.objects.create(
            sku='ZERO-MIN-001', name='Sin Mínimo',
            category=category, supplier=supplier,
            cost_price=Decimal('1.00'), sale_price=Decimal('2.00'),
            stock_current=0, stock_minimum=0,
        ),
    }


# ─────────────────────────────────────────────────────────────
# Tests del endpoint /api/products/low-stock/
# ─────────────────────────────────────────────────────────────

class TestLowStockEndpoint:

    def test_requires_authentication(self, api_client, db):
        """Sin autenticación, debe devolver 401."""
        response = api_client.get('/api/products/low-stock/')
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_excludes_products_above_minimum(self, authenticated_client, low_stock_products):
        """Los productos con stock por encima del mínimo no deben aparecer."""
        response = authenticated_client.get('/api/products/low-stock/')
        skus = [p['sku'] for p in response.data['results']]
        assert 'OK-001' not in skus

    def test_excludes_inactive_products(self, authenticated_client, low_stock_products):
        """Los productos inactivos no deben aparecer aunque tengan stock bajo."""
        response = authenticated_client.get('/api/products/low-stock/')
        skus = [p['sku'] for p in response.data['results']]
        assert 'INACTIVE-001' not in skus

    def test_excludes_products_with_zero_minimum(self, authenticated_client, low_stock_products):
        """Un producto con stock_minimum=0 no genera alerta."""
        response = authenticated_client.get('/api/products/low-stock/')
        skus = [p['sku'] for p in response.data['results']]
        assert 'ZERO-MIN-001' not in skus

    def test_returns_only_low_stock_products(self, authenticated_client, low_stock_products):
        """Solo deben aparecer los 4 productos realmente en alerta."""
        response = authenticated_client.get('/api/products/low-stock/')
        assert response.data['count'] == 4
        skus = {p['sku'] for p in response.data['results']}
        assert skus == {'LOW-001', 'LOW-002', 'LOW-003', 'LOW-004'}

    def test_ordering_by_criticality(self, authenticated_client, low_stock_products):
        """El orden debe ser: agotados primero, luego por déficit descendente."""
        response = authenticated_client.get('/api/products/low-stock/')
        skus = [p['sku'] for p in response.data['results']]
        # stock=0, deficit=100 → LOW-002
        # stock=0, deficit=5   → LOW-001
        # stock=5, deficit=5   → LOW-003
        # stock=8, deficit=2   → LOW-004
        assert skus == ['LOW-002', 'LOW-001', 'LOW-003', 'LOW-004']

    def test_severity_critical_when_zero_stock(self, authenticated_client, low_stock_products):
        """Stock=0 debe clasificar como CRITICAL."""
        response = authenticated_client.get('/api/products/low-stock/')
        by_sku = {p['sku']: p for p in response.data['results']}
        assert by_sku['LOW-001']['severity'] == 'CRITICAL'
        assert by_sku['LOW-002']['severity'] == 'CRITICAL'

    def test_severity_high_when_at_or_below_half_minimum(self, authenticated_client, low_stock_products):
        """Stock <= mínimo/2 (pero > 0) debe clasificar como HIGH."""
        response = authenticated_client.get('/api/products/low-stock/')
        by_sku = {p['sku']: p for p in response.data['results']}
        # LOW-003: stock=5, min=10 → 5 <= 5 → HIGH
        assert by_sku['LOW-003']['severity'] == 'HIGH'

    def test_severity_medium_when_below_minimum_but_above_half(self, authenticated_client, low_stock_products):
        """Stock entre mínimo/2 y mínimo debe clasificar como MEDIUM."""
        response = authenticated_client.get('/api/products/low-stock/')
        by_sku = {p['sku']: p for p in response.data['results']}
        # LOW-004: stock=8, min=10 → 8 > 5 → MEDIUM
        assert by_sku['LOW-004']['severity'] == 'MEDIUM'

    def test_deficit_calculated_correctly(self, authenticated_client, low_stock_products):
        """El déficit debe ser stock_minimum - stock_current."""
        response = authenticated_client.get('/api/products/low-stock/')
        by_sku = {p['sku']: p for p in response.data['results']}
        assert by_sku['LOW-001']['deficit'] == 5    # 5 - 0
        assert by_sku['LOW-002']['deficit'] == 100  # 100 - 0
        assert by_sku['LOW-003']['deficit'] == 5    # 10 - 5
        assert by_sku['LOW-004']['deficit'] == 2    # 10 - 8

    def test_returns_empty_when_no_low_stock(self, authenticated_client, db, category, supplier):
        """Si no hay productos en alerta, la respuesta debe estar vacía."""
        Product.objects.create(
            sku='OK-ONLY', name='Único Producto Sano',
            category=category, supplier=supplier,
            cost_price=Decimal('1.00'), sale_price=Decimal('2.00'),
            stock_current=100, stock_minimum=10,
        )
        response = authenticated_client.get('/api/products/low-stock/')
        assert response.data['count'] == 0
        assert response.data['results'] == []