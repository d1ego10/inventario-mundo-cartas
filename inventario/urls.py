from django.urls import path
from . import views

app_name = "inventario"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("categorias/", views.listar_categorias, name="categorias"),
    path("categorias/crear/", views.crear_categoria, name="categoria_crear"),
    path("categorias/editar/<int:pk>/", views.editar_categoria, name="categoria_editar"),
    path("productos/", views.listar_productos, name="productos"),
    path("productos/crear/", views.crear_producto, name="producto_crear"),
    path("productos/carga-masiva/", views.carga_productos, name="producto_carga"),
    path("productos/carga-masiva/plantilla/", views.plantilla_carga, name="producto_carga_plantilla"),
    path("productos/carga-masiva/confirmar/", views.confirmar_carga, name="producto_carga_confirmar"),
    path("productos/carga-masiva/cancelar/", views.cancelar_carga, name="producto_carga_cancelar"),
    path("productos/editar/<int:pk>/", views.editar_producto, name="producto_editar"),
    path("productos/desactivar/<int:pk>/", views.desactivar_producto, name="producto_desactivar"),
    path("mercaderia/", views.registrar_movimiento, name="mercaderia"),
    path("movimientos/", views.listar_movimientos, name="movimientos"),
    path("productos/<int:pk>/", views.detalle_producto, name="producto_detalle"),
    path("productos/reactivar/<int:pk>/", views.reactivar_producto, name="producto_reactivar"),
    path("proveedores/", views.listar_proveedores, name="proveedores"),
    path("proveedores/crear/", views.crear_proveedor, name="proveedor_crear"),
    path("proveedores/editar/<int:pk>/", views.editar_proveedor, name="proveedor_editar"),
    path("proveedores/desactivar/<int:pk>/", views.desactivar_proveedor, name="proveedor_desactivar"),
    path("proveedores/reactivar/<int:pk>/", views.reactivar_proveedor, name="proveedor_reactivar"),
]