from rest_framework import viewsets, permissions,status
from rest_framework.response import Response
from django.core.exceptions import ValidationError
from .models import Category, Supplier, Product, StockMovement
from .serializers import (
    CategorySerializer, SupplierSerializer,
    ProductSerializer, StockMovementSerializer, LowStockProductSerializer,
)
from .services import register_movement, InsufficientStockError
from django.db.models import F
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    # Permite a cualquiera LEER (GET), pero solo a autenticados escribir.
    # Ajusta esto según tus necesidades.
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

class SupplierViewSet(viewsets.ModelViewSet):
    queryset = Supplier.objects.filter(is_active=True) # Solo proveedores activos
    serializer_class = SupplierSerializer

class ProductViewSet(viewsets.ModelViewSet):
    queryset = Product.objects.select_related('category', 'supplier').filter(is_active=True)
    serializer_class = ProductSerializer
    filterset_fields = ['category', 'supplier', 'is_active']
    search_fields = ['name', 'sku', 'description']
    ordering_fields = ['name', 'sale_price', 'stock_current']

    def get_serializer_class(self):
        """Usa un serializer específico para el endpoint de alertas."""
        if self.action == 'low_stock':
            return LowStockProductSerializer
        return ProductSerializer

    @extend_schema(
        summary="Productos con stock bajo",
        description=(
            "Devuelve los productos activos cuyo stock actual está en o por debajo "
            "del mínimo, ordenados por criticidad (agotados primero, luego por déficit). "
            "Incluye campos calculados: `deficit` y `severity` (CRITICAL, HIGH, MEDIUM)."
        ),
        responses={200: LowStockProductSerializer(many=True)},
    )
    @action(detail=False, methods=['get'], url_path='low-stock')
    def low_stock(self, request):
        """
        Lista de productos en riesgo de quiebre de stock.
        
        Orden de criticidad:
        1. stock_current ASC     → agotados (0) primero
        2. deficit DESC          → mayor faltante primero
        3. name ASC              → orden estable alfabético
        """
        queryset = (
            Product.objects
            .select_related('category', 'supplier')
            .filter(
                is_active=True,
                stock_minimum__gt=0,                     # sin mínimo no hay alerta
                stock_current__lte=F('stock_minimum'),  # en o por debajo del mínimo
            )
            .annotate(deficit=F('stock_minimum') - F('stock_current'))
            .order_by('stock_current', '-deficit', 'name')
        )

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

class StockMovementViewSet(viewsets.ModelViewSet):
    queryset = StockMovement.objects.select_related('product', 'user').all()
    serializer_class = StockMovementSerializer
    filterset_fields = ['product', 'movement_type']

    # Los movimientos son inmutables: solo GET y POST.
    http_method_names = ['get', 'post', 'head', 'options']

    def create(self, request, *args, **kwargs):
        """
        Sobrescribe el create() por defecto para delegar la creación
        al servicio transaccional, que también actualiza el stock.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            movement = register_movement(
                product_id=serializer.validated_data['product'].id,
                user=request.user,
                movement_type=serializer.validated_data['movement_type'],
                quantity=serializer.validated_data['quantity'],
                unit_price=serializer.validated_data['unit_price'],
                reference=serializer.validated_data.get('reference'),
                notes=serializer.validated_data.get('notes'),
            )
        except InsufficientStockError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        output_serializer = self.get_serializer(movement)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)