// Cierre de caja: suma el conteo en vivo, muestra la diferencia y lo que queda en caja.
(function () {
    var formulario = document.getElementById("form-cierre");

    if (!formulario) {
        return;
    }

    var esperado = parseInt(formulario.dataset.esperado, 10) || 0;
    var inicial = parseInt(formulario.dataset.inicial, 10) || 0;
    var entradas = formulario.querySelectorAll("[data-denominacion]");
    var totalContado = document.getElementById("total-contado");
    var resumenContado = document.getElementById("resumen-contado");
    var diferencia = document.getElementById("diferencia");
    var guardado = document.getElementById("efectivo-guardado");
    var quedaEnCaja = document.getElementById("queda-en-caja");
    var botonSugerido = document.getElementById("usar-sugerido");
    var montoSugerido = document.getElementById("monto-sugerido");
    var sugerido = 0;

    function pesos(numero) {
        var signo = numero < 0 ? "-" : "";
        return signo + "$" + String(Math.abs(numero)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    }

    function actualizar() {
        var contado = 0;

        entradas.forEach(function (entrada) {
            var valor = parseInt(entrada.dataset.denominacion, 10);
            var cantidad = parseInt(entrada.value, 10) || 0;
            var subtotal = valor * cantidad;

            contado += subtotal;
            formulario.querySelector("[data-subtotal='" + valor + "']").textContent = pesos(subtotal);
        });

        totalContado.textContent = pesos(contado);
        resumenContado.textContent = pesos(contado);

        var resta = contado - esperado;
        diferencia.classList.remove("text-success", "text-danger");

        if (resta === 0) {
            diferencia.textContent = "Cuadra";
            diferencia.classList.add("text-success");
        } else if (resta > 0) {
            diferencia.textContent = "Sobran " + pesos(resta);
            diferencia.classList.add("text-danger");
        } else {
            diferencia.textContent = "Faltan " + pesos(-resta);
            diferencia.classList.add("text-danger");
        }

        // Sugerencia: guardar todo menos la caja inicial (no se aplica sola)
        sugerido = Math.max(contado - inicial, 0);
        montoSugerido.textContent = pesos(sugerido);
        botonSugerido.disabled = sugerido === 0;

        guardado.max = contado;
        quedaEnCaja.textContent = pesos(contado - (parseInt(guardado.value, 10) || 0));
    }

    entradas.forEach(function (entrada) {
        entrada.addEventListener("input", actualizar);
    });

    guardado.addEventListener("input", actualizar);

    botonSugerido.addEventListener("click", function () {
        guardado.value = sugerido;
        actualizar();
    });

    actualizar();
})();

// Ventas por vendedor: ancho de cada barra según su porcentaje
(function () {
    document.querySelectorAll("[data-ancho]").forEach(function (barra) {
        barra.style.width = (parseInt(barra.dataset.ancho, 10) || 0) + "%";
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
