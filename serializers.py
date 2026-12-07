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