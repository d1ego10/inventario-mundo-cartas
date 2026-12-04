from django.urls import path
from . import views

app_name = "usuarios"

urlpatterns = [
    path("", views.listar_usuarios, name="listar"),
    path("crear/", views.crear_usuario, name="crear"),
    path("editar/<int:pk>/", views.editar_usuario, name="editar"),
    path("desactivar/<int:pk>/", views.desactivar_usuario, name="desactivar"),
    path("reactivar/<int:pk>/", views.reactivar_usuario, name="reactivar"),
    path("restablecer/<int:pk>/", views.restablecer_password, name="restablecer"),
    path("cambiar-password/", views.cambiar_password, name="cambiar_password"),
    path("login/", views.iniciar_sesion, name="login"),
    path("logout/", views.cerrar_sesion, name="logout"),
]