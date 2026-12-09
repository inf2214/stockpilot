from rest_framework import serializers
from .models import Category, Supplier, Product, StockMovement
from django.contrib.auth import get_user_model

User = get_user_model()

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'description']

class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ['id', 'name', 'contact_name', 'email', 'phone', 'is_active']

class ProductSerializer(serializers.ModelSerializer):
    # Campos de solo lectura que muestran información relacionada
    category_name = serializers.CharField(source='category.name', read_only=True)
    supplier_name = serializers.CharField(source='supplier.name', read_only=True)
    is_low_stock = serializers.BooleanField(read_only=True) # Usa la @property del modelo

    class Meta:
        model = Product
        fields = [
            'id', 'sku', 'name', 'description', 'category', 'category_name',
            'supplier', 'supplier_name', 'cost_price', 'sale_price',
            'stock_current', 'stock_minimum', 'is_low_stock', 'is_active',
            'created_at', 'updated_at'
        ]
        # 'category' y 'supplier' son los IDs que se usan para escribir (POST/PUT).
        # 'category_name' y 'supplier_name' son para leer, más amigables.

class StockMovementSerializer(serializers.ModelSerializer):
    # Mostramos el nombre del producto y del usuario en lugar de sus IDs al leer
    product_name = serializers.CharField(source='product.name', read_only=True)
    user_email = serializers.CharField(source='user.email', read_only=True)

    class Meta:
        model = StockMovement
        fields = [
            'id', 'product', 'product_name', 'user', 'user_email',
            'movement_type', 'quantity', 'unit_price', 'reference',
            'notes', 'created_at'
        ]
        read_only_fields = ['user'] # El usuario se asigna automáticamente
        
class LowStockProductSerializer(ProductSerializer):
    """
    Serializer para el endpoint de alertas.
    Extiende ProductSerializer con campos calculados de criticidad.
    """
    deficit = serializers.IntegerField(read_only=True)  # viene de la anotación en la query
    severity = serializers.SerializerMethodField()

    class Meta(ProductSerializer.Meta):
        fields = ProductSerializer.Meta.fields + ['deficit', 'severity']

    def get_severity(self, obj):
        """
        Clasifica la criticidad del producto:
        - CRITICAL: stock agotado (0 unidades). No se puede vender nada.
        - HIGH: stock en o por debajo de la mitad del mínimo. Urgente.
        - MEDIUM: stock por debajo del mínimo pero por encima de la mitad. Advertencia.
        """
        if obj.stock_current == 0:
            return 'CRITICAL'
        if obj.stock_current <= obj.stock_minimum * 0.5:
            return 'HIGH'
        return 'MEDIUM'