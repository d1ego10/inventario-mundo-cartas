// Instagram y Facebook no permiten abrir el chat con un mensaje escrito.
// Los enlaces con data-copiar-mensaje copian el mensaje antes de abrir el chat
// para que solo haya que pegarlo (Ctrl+V).
(function () {
    function copiarConRespaldo(texto) {
        var area = document.createElement("textarea");
        area.value = texto;
        area.setAttribute("readonly", "");
        area.className = "copiar-oculto";
        document.body.appendChild(area);
        area.select();

        try {
            document.execCommand("copy");
        } finally {
            document.body.removeChild(area);
        }
    }

    function copiar(texto) {
        if (navigator.clipboard && window.isSecureContext) {
            navigator.clipboard.writeText(texto).catch(function () {
                copiarConRespaldo(texto);
            });
        } else {
            copiarConRespaldo(texto);
        }
    }

    function mostrarAviso() {
        var aviso = document.getElementById("aviso-copiado");

        if (!aviso) {
            aviso = document.createElement("div");
            aviso.id = "aviso-copiado";
            aviso.className = "aviso-copiado alert alert-success py-2 px-3 mb-0";
            aviso.setAttribute("role", "status");
            aviso.textContent = "Mensaje copiado. Pégalo en el chat con Ctrl+V.";
            document.body.appendChild(aviso);
        }

        aviso.classList.remove("d-none");
        clearTimeout(aviso.temporizador);
        aviso.temporizador = setTimeout(function () {
            aviso.classList.add("d-none");
        }, 4000);
    }

    document.querySelectorAll("[data-copiar-mensaje]").forEach(function (enlace) {
        enlace.addEventListener("click", function () {
            copiar(enlace.dataset.copiarMensaje);
            mostrarAviso();
        });
    });
})();
