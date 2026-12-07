from rest_framework import viewsets, permissions
from .models import Category, Supplier, Product, StockMovement
from .serializers import (
    CategorySerializer, SupplierSerializer,
    ProductSerializer, StockMovementSerializer
)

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
    # Habilitamos la búsqueda y el filtrado
    filterset_fields = ['category', 'supplier', 'is_active']
    search_fields = ['name', 'sku', 'description']
    ordering_fields = ['name', 'sale_price', 'stock_current']

    # Sobrescribimos la creación para asignar valores por defecto si es necesario,
    # pero en este caso, el serializer se encarga.

class StockMovementViewSet(viewsets.ModelViewSet):
    queryset = StockMovement.objects.select_related('product', 'user').all()
    serializer_class = StockMovementSerializer
    filterset_fields = ['product', 'movement_type']

    # Asigna automáticamente el usuario que hace la petición al crear el movimiento.
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    # Los movimientos son inmutables. Deshabilitamos la actualización y el borrado.
    http_method_names = ['get', 'post', 'head', 'options']