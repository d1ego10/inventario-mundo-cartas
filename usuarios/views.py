from django.contrib.auth import login, logout
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    SetPasswordForm,
)
from django.contrib.auth import update_session_auth_hash
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from inventario.listados import paginar
from .models import Perfil, Rol
from .permisos import es_administrador
from django.db import transaction
from .forms import CrearUsuarioForm, EditarUsuarioForm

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
                debe_cambiar_password=True,
            )

        messages.success(
            request,
            f"Usuario {usuario.username} creado. "
            "Deberá cambiar la contraseña al iniciar sesión por primera vez."
        )
        return redirect("usuarios:listar")

    return render(
        request,
        "usuarios/usuario_form.html",
        {"form": form},
    )


def verificar_admin(request):
    if not es_administrador(request.user):
        raise PermissionDenied


def obtener_usuario(pk):
    """Usuarios que el admin puede gestionar (los superusuarios no)."""
    return get_object_or_404(
        get_user_model().objects
        .filter(is_superuser=False)
        .select_related("perfil__rol"),
        pk=pk,
    )


@login_required
def editar_usuario(request, pk):
    verificar_admin(request)

    usuario = obtener_usuario(pk)
    perfil = getattr(usuario, "perfil", None)

    form = EditarUsuarioForm(
        request.POST if request.method == "POST" else None,
        instance=usuario,
        initial={"rol": perfil.rol if perfil else None},
    )

    if request.method == "POST" and form.is_valid():
        rol = form.cleaned_data["rol"]

        if usuario == request.user and rol.nombre != "Administrador":
            form.add_error(
                "rol",
                "No puedes quitarte el rol de Administrador a ti mismo."
            )
        else:
            with transaction.atomic():
                form.save()
                Perfil.objects.update_or_create(
                    user=usuario,
                    defaults={"rol": rol},
                )

            messages.success(request, f"Usuario {usuario.username} actualizado.")
            return redirect("usuarios:listar")

    return render(request, "usuarios/usuario_editar.html", {
        "form": form,
        "usuario": usuario,
    })


@login_required
@require_POST
def desactivar_usuario(request, pk):
    verificar_admin(request)

    usuario = obtener_usuario(pk)

    if usuario == request.user:
        messages.error(request, "No puedes desactivar tu propia cuenta.")
    else:
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])
        messages.success(
            request,
            f"Usuario {usuario.username} desactivado. Ya no podrá iniciar sesión."
        )

    return redirect("usuarios:listar")


@login_required
@require_POST
def reactivar_usuario(request, pk):
    verificar_admin(request)

    usuario = obtener_usuario(pk)
    usuario.is_active = True
    usuario.save(update_fields=["is_active"])
    messages.success(request, f"Usuario {usuario.username} reactivado.")

    return redirect("usuarios:listar")


@login_required
def restablecer_password(request, pk):
    """El admin le pone una contraseña temporal a otro usuario."""
    verificar_admin(request)

    usuario = obtener_usuario(pk)

    if usuario == request.user:
        return redirect("usuarios:cambiar_password")

    form = SetPasswordForm(
        usuario,
        request.POST if request.method == "POST" else None,
    )

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            Perfil.objects.filter(user=usuario).update(
                debe_cambiar_password=True
            )

        messages.success(
            request,
            f"Contraseña de {usuario.username} restablecida. "
            "Deberá cambiarla al iniciar sesión."
        )
        return redirect("usuarios:listar")

    return render(request, "usuarios/usuario_password.html", {
        "form": form,
        "usuario": usuario,
    })


@login_required
def cambiar_password(request):
    """Cada usuario cambia su propia contraseña (obligatorio si es temporal)."""
    perfil = getattr(request.user, "perfil", None)
    obligatorio = bool(perfil and perfil.debe_cambiar_password)

    form = PasswordChangeForm(
        request.user,
        request.POST if request.method == "POST" else None,
    )

    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        update_session_auth_hash(request, usuario)

        if perfil:
            perfil.debe_cambiar_password = False
            perfil.save(update_fields=["debe_cambiar_password"])

        messages.success(request, "Tu contraseña se cambió correctamente.")
        return redirect("inventario:inicio")

    return render(request, "usuarios/cambiar_password.html", {
        "form": form,
        "obligatorio": obligatorio,
    })
