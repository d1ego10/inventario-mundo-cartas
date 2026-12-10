from django.urls import path
from . import views
from . import views_caja

app_name = "ventas"

urlpatterns = [
    path("", views.nueva_venta, name="nueva"),
    path("escanear/", views.escanear_producto, name="escanear"),
    path("agregar/<int:pk>/", views.agregar_producto, name="agregar"),
    path("actualizar/<int:pk>/", views.actualizar_carrito, name="actualizar"),
    path("quitar/<int:pk>/", views.quitar_producto, name="quitar"),
    path("rapida/", views.agregar_rapido, name="agregar_rapido"),
    path("rapida/<int:item_id>/quitar/", views.quitar_rapido, name="quitar_rapido"),
    path("vaciar/", views.vaciar_carrito, name="vaciar"),
    path("confirmar/", views.confirmar_venta, name="confirmar"),
    path("historial/", views.historial_ventas, name="historial"),
    path("historial/<int:pk>/", views.detalle_venta, name="detalle"),
    path("historial/<int:pk>/anular/", views.anular_venta, name="anular"),
    path(
        "historial/<int:pk>/solicitar-anulacion/",
        views.solicitar_anulacion,
        name="solicitar_anulacion",
    ),
    path("anulaciones/", views.solicitudes_anulacion, name="solicitudes"),
    path(
        "anulaciones/<int:pk>/aprobar/",
        views.aprobar_solicitud,
        name="aprobar_solicitud",
    ),
    path(
        "anulaciones/<int:pk>/rechazar/",
        views.rechazar_solicitud,
        name="rechazar_solicitud",
    ),
    path("caja/", views_caja.caja_actual, name="caja"),
    path("caja/abrir/", views_caja.abrir_caja, name="caja_abrir"),
    path("caja/movimiento/", views_caja.movimiento_caja, name="caja_movimiento"),
    path("caja/cerrar/", views_caja.cerrar_caja, name="caja_cerrar"),
    path("caja/historial/", views_caja.historial_cajas, name="caja_historial"),
    path("caja/<int:pk>/", views_caja.detalle_caja, name="caja_detalle"),
]