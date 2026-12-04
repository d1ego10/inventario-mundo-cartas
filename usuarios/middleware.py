from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class CambioPasswordObligatorioMiddleware:
    """
    Si el usuario tiene una contraseña temporal (perfil.debe_cambiar_password),
    lo lleva a "Crea tu nueva contraseña" en cualquier página que intente abrir.
    Solo deja pasar esa página, cerrar sesión y los archivos estáticos.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user

        if user.is_authenticated:
            perfil = getattr(user, "perfil", None)

            if perfil and perfil.debe_cambiar_password:
                pagina_cambio = reverse("usuarios:cambiar_password")
                permitidas = (
                    pagina_cambio,
                    reverse("usuarios:logout"),
                    "/" + settings.STATIC_URL.lstrip("/"),
                    "/" + settings.MEDIA_URL.lstrip("/"),
                )

                if not request.path.startswith(permitidas):
                    return redirect(pagina_cambio)

        return self.get_response(request)
