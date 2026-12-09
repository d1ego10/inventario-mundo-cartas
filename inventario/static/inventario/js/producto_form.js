(function () {
    // El porcentaje de descuento solo se edita con el interruptor encendido
    const activarDescuento = document.getElementById("id_descuento_activo");
    const descuento = document.getElementById("id_descuento");

    if (activarDescuento && descuento) {
        const actualizarDescuento = function () {
            descuento.readOnly = !activarDescuento.checked;
            descuento.classList.toggle("bg-light", !activarDescuento.checked);
        };

        activarDescuento.addEventListener("change", function () {
            actualizarDescuento();

            if (activarDescuento.checked) {
                descuento.focus();
                descuento.select();
            }
        });

        actualizarDescuento();
    }

    const campoCodigo = document.getElementById("id_codigo_barras");

    if (!campoCodigo) {
        return;
    }

    campoCodigo.addEventListener("keydown", function (evento) {
        if (evento.key !== "Enter") {
            return;
        }

        evento.preventDefault();

        const campos = Array.from(
            campoCodigo.form.querySelectorAll("input, select, textarea")
        ).filter((campo) => campo.type !== "hidden" && !campo.disabled);

        const siguiente = campos[campos.indexOf(campoCodigo) + 1];

        if (siguiente) {
            siguiente.focus();
        }
    });
})();
