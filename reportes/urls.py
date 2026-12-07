from django.urls import path
from . import views

app_name = "reportes"

urlpatterns = [
    path("", views.panel, name="panel"),
    path("excel/", views.exportar_excel, name="exportar_excel"),
    path("pdf/", views.exportar_pdf, name="exportar_pdf"),
    path("catalogo/", views.exportar_catalogo, name="exportar_catalogo"),
    path("respaldo/", views.descargar_respaldo, name="respaldo"),
]