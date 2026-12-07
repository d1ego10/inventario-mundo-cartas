// Botones con data-confirmar="pregunta": piden confirmación antes de enviar.
(function () {
    document.querySelectorAll("[data-confirmar]").forEach(function (boton) {
        boton.addEventListener("click", function (evento) {
            if (!window.confirm(boton.dataset.confirmar)) {
                evento.preventDefault();
            }
        });
    });
})();
