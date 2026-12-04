(function () {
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
