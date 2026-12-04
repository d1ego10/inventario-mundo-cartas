from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from inventario.listados import paginar
from .models import Perfil, Rol
from .permisos import es_administrador
from django.db import transaction
from .forms import CrearUsuarioForm

# Create your views here.



def iniciar_sesion(request):
    if request.user.is_authenticated:
        return redirect("inventario:inicio")

    form = AuthenticationForm(
        request=request,
        data=request.POST if request.method == "POST" else None,
    )

    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect("inventario:inicio")

    return render(request, "usuarios/login.html", {"form": form})


@require_POST
def cerrar_sesion(request):
    logout(request)
    return redirect("usuarios:login")

@login_required
def listar_usuarios(request):
    es_admin = es_administrador(request.user)

    if not es_admin:
        raise PermissionDenied

    usuarios = (
        get_user_model().objects
        .filter(is_superuser=False)
        .select_related("perfil__rol")
    )

    buscar = request.GET.get("buscar", "").strip()
    rol = request.GET.get("rol", "")
    estado = request.GET.get("estado", "")

    if buscar:
        usuarios = usuarios.filter(
            Q(username__icontains=buscar) |
            Q(first_name__icontains=buscar) |
            Q(last_name__icontains=buscar)
        )

    rol_id = int(rol) if rol.isdigit() else None

    if rol_id:
        usuarios = usuarios.filter(perfil__rol_id=rol_id)

    if estado == "activo":
        usuarios = usuarios.filter(is_active=True)
    elif estado == "inactivo":
        usuarios = usuarios.filter(is_active=False)

    pagina, parametros = paginar(request, usuarios.order_by("username"))

    return render(
        request,
        "usuarios/usuario_listar.html",
        {
            "usuarios": pagina,
            "pagina": pagina,
            "parametros": parametros,
            "roles": Rol.objects.all().order_by("nombre"),
            "buscar": buscar,
            "rol_seleccionado": rol_id,
            "estado_seleccionado": estado,
        },
    )
    
@login_required
def crear_usuario(request):
    es_admin = es_administrador(request.user)

    if not es_admin:
        raise PermissionDenied

    form = CrearUsuarioForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            usuario = form.save()

            Perfil.objects.create(
                user=usuario,
                rol=form.cleaned_data["rol"],
            )

        return redirect("usuarios:listar")

    return render(
        request,
        "usuarios/usuario_form.html",
        {"form": form},
    )