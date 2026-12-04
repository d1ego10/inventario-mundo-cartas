from .models import Perfil


def es_administrador(user):
    """Superusuario de Django o usuario con rol Administrador."""
    if not user.is_authenticated:
        return False

    return user.is_superuser or Perfil.objects.filter(
        user=user,
        rol__nombre="Administrador"
    ).exists()


def puede_vender(user):
    """Superusuario, Administrador o Vendedor."""
    if not user.is_authenticated:
        return False

    return user.is_superuser or Perfil.objects.filter(
        user=user,
        rol__nombre__in=["Administrador", "Vendedor"]
    ).exists()
