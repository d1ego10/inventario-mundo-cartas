// Grupos del menú lateral: recuerda cuáles dejaste abiertos o cerrados.
// Se carga justo después del menú para que no se vea un parpadeo.
(function () {
    const CLAVE = "menu-grupo:";

    document.querySelectorAll("details.menu-grupo[data-grupo]").forEach(function (grupo) {
        const clave = CLAVE + grupo.dataset.grupo;
        let guardado = null;

        try {
            guardado = window.localStorage.getItem(clave);
        } catch (error) {
            // Sin localStorage (modo privado estricto): todos quedan abiertos
        }

        // El grupo de la página actual siempre se muestra abierto
        const tieneActiva = grupo.querySelector("a.active") !== null;

        if (guardado === "cerrado" && !tieneActiva) {
            grupo.open = false;
        }

        grupo.addEventListener("toggle", function () {
            try {
                window.localStorage.setItem(clave, grupo.open ? "abierto" : "cerrado");
            } catch (error) {
                // No se pudo guardar: no pasa nada
            }
        });
    });
})();
