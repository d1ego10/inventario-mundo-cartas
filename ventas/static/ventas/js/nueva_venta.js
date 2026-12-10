(function () {
    document.querySelectorAll("[data-enviar-al-cambiar]").forEach(function (control) {
        control.addEventListener("change", function () {
            control.form.submit();
        });
    });
})();

// Venta rápida: los botones de sugerencia escriben la descripción
(function () {
    var descripcion = document.getElementById("rapida-descripcion");
    var precio = document.getElementById("rapida-precio");

    if (!descripcion || !precio) {
        return;
    }

    document.querySelectorAll("[data-sugerencia]").forEach(function (boton) {
        boton.addEventListener("click", function () {
            descripcion.value = boton.dataset.sugerencia + " ";
            descripcion.focus();
            descripcion.setSelectionRange(descripcion.value.length, descripcion.value.length);
        });
    });
})();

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

// Medio de pago: muestra "Paga con" solo en efectivo y calcula el vuelto.
(function () {
    var formulario = document.getElementById("form-pago");
    var bloqueEfectivo = document.getElementById("pago-efectivo");

    if (!formulario || !bloqueEfectivo) {
        return;
    }

    var total = parseInt(formulario.dataset.total, 10) || 0;
    var montoRecibido = document.getElementById("monto-recibido");
    var vuelto = document.getElementById("vuelto");
    var botonExacto = document.getElementById("monto-exacto");

    function formatearPesos(numero) {
        var signo = numero < 0 ? "-" : "";
        var texto = String(Math.abs(numero)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
        return signo + "$" + texto;
    }

    function actualizarVuelto() {
        if (montoRecibido.value === "") {
            vuelto.textContent = "—";
            vuelto.classList.remove("text-danger");
            return;
        }

        var diferencia = (parseInt(montoRecibido.value, 10) || 0) - total;
        vuelto.textContent = diferencia < 0
            ? "Faltan " + formatearPesos(-diferencia)
            : formatearPesos(diferencia);
        vuelto.classList.toggle("text-danger", diferencia < 0);
    }

    function actualizarMedio() {
        var elegido = formulario.querySelector("input[name='medio_pago']:checked");
        var esEfectivo = elegido && elegido.value === "EFECTIVO";

        bloqueEfectivo.classList.toggle("d-none", !esEfectivo);
        montoRecibido.required = Boolean(esEfectivo);
        montoRecibido.min = esEfectivo ? total : 0;

        if (esEfectivo) {
            montoRecibido.focus();
        }
    }

    formulario.querySelectorAll("input[name='medio_pago']").forEach(function (opcion) {
        opcion.addEventListener("change", actualizarMedio);
    });

    montoRecibido.addEventListener("input", actualizarVuelto);

    botonExacto.addEventListener("click", function () {
        montoRecibido.value = total;
        actualizarVuelto();
    });

    actualizarMedio();
})();
