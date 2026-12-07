(function () {
    // Formularios que piden confirmación (ej: cancelar conteo)
    document.querySelectorAll("form[data-confirmar]").forEach(function (form) {
        form.addEventListener("submit", function (evento) {
            if (!window.confirm(form.dataset.confirmar)) {
                evento.preventDefault();
            }
        });
    });

    const formEscaneo = document.getElementById("form-escaneo");
    const tabla = document.getElementById("tabla-conteo");

    if (!formEscaneo || !tabla) {
        return;
    }

    const url = formEscaneo.dataset.url;
    const token = formEscaneo.querySelector("input[name=csrfmiddlewaretoken]").value;
    const codigo = document.getElementById("codigo-escaneo");
    const cantidad = document.getElementById("cantidad-escaneo");
    const mensaje = document.getElementById("mensaje-escaneo");
    const totalContados = document.getElementById("total-contados");
    const totalProductos = document.getElementById("total-productos");
    const filtroTexto = document.getElementById("filtro-texto");
    const filtroEstado = document.getElementById("filtro-estado");
    const mostrarStock = document.getElementById("mostrar-stock");

    function normalizar(texto) {
        return (texto || "")
            .toLowerCase()
            .normalize("NFD")
            .replace(/[̀-ͯ]/g, "")
            .trim();
    }

    function mostrarMensaje(texto, tipo) {
        mensaje.textContent = texto;
        mensaje.className = "mt-2 " + (tipo === "error" ? "text-danger fw-bold" : "text-success fw-bold");
    }

    function fila(id) {
        return tabla.querySelector('tr[data-detalle="' + id + '"]');
    }

    function pintarFila(tr) {
        const contada = tr.dataset.contada !== "";
        const diferencia = Number(tr.dataset.diferencia || 0);

        tr.classList.toggle("fila-contada", contada && diferencia === 0);
        tr.classList.toggle("fila-diferencia", contada && diferencia !== 0);
    }

    function actualizarFila(datos, resaltar) {
        let tr = fila(datos.id);

        // Producto que se agregó al conteo después de abrir la página
        if (!tr) {
            window.location.reload();
            return;
        }

        const contada = datos.contada === null ? "" : String(datos.contada);
        const diferencia = datos.diferencia === null ? "" : String(datos.diferencia);

        tr.dataset.contada = contada;
        tr.dataset.diferencia = diferencia;
        tr.querySelector(".input-contado").value = contada;
        tr.querySelector(".celda-stock").textContent = datos.stock;
        tr.querySelector(".celda-diferencia").textContent = diferencia === ""
            ? "—"
            : (datos.diferencia > 0 ? "+" + diferencia : diferencia);

        pintarFila(tr);

        if (resaltar) {
            tabla.querySelectorAll("tr.recien-contado").forEach(function (otra) {
                otra.classList.remove("recien-contado");
            });
            tr.classList.add("recien-contado");
            tr.scrollIntoView({ block: "nearest" });
        }

        aplicarFiltros();
    }

    function enviar(datos) {
        const cuerpo = new URLSearchParams(datos);

        return fetch(url, {
            method: "POST",
            headers: { "X-CSRFToken": token },
            body: cuerpo,
            credentials: "same-origin",
        }).then(function (respuesta) {
            return respuesta.json().catch(function () {
                return { ok: false, error: "Error del servidor (" + respuesta.status + ")." };
            });
        }).then(function (respuesta) {
            if (respuesta.ok) {
                totalContados.textContent = respuesta.contados;
                totalProductos.textContent = respuesta.total;
            }
            return respuesta;
        }).catch(function () {
            return { ok: false, error: "No se pudo conectar con el servidor. Revisa que siga encendido." };
        });
    }

    // Escaneo: la pistola escribe el código y manda Enter
    formEscaneo.addEventListener("submit", function (evento) {
        evento.preventDefault();

        const texto = codigo.value.trim();
        if (!texto) {
            codigo.focus();
            return;
        }

        const unidades = cantidad.value || "1";

        enviar({ codigo: texto, cantidad: unidades, modo: "sumar" }).then(function (respuesta) {
            if (respuesta.ok) {
                const d = respuesta.detalle;
                mostrarMensaje(
                    "+" + unidades + " " + d.nombre + " (" + d.sku + "). Contados: " + d.contada,
                    "ok"
                );
                actualizarFila(d, true);
            } else {
                mostrarMensaje(respuesta.error, "error");
            }

            codigo.value = "";
            cantidad.value = "1";
            codigo.focus();
        });
    });

    // Corrección a mano: el número escrito reemplaza lo contado
    tabla.addEventListener("change", function (evento) {
        const input = evento.target;
        if (!input.classList.contains("input-contado")) {
            return;
        }

        const datos = { detalle: input.dataset.detalle };

        if (input.value === "") {
            datos.modo = "quitar";
        } else {
            datos.modo = "fijar";
            datos.cantidad = input.value;
        }

        enviar(datos).then(function (respuesta) {
            if (respuesta.ok) {
                actualizarFila(respuesta.detalle, false);
                mostrarMensaje("Guardado: " + respuesta.detalle.nombre + ".", "ok");
            } else {
                mostrarMensaje(respuesta.error, "error");
            }
        });
    });

    // Enter en la tabla guarda y vuelve al escáner
    tabla.addEventListener("keydown", function (evento) {
        if (evento.key === "Enter" && evento.target.classList.contains("input-contado")) {
            evento.preventDefault();
            evento.target.blur();
            codigo.focus();
        }
    });

    tabla.addEventListener("click", function (evento) {
        const boton = evento.target.closest(".btn-quitar");
        if (!boton) {
            return;
        }

        enviar({ detalle: boton.dataset.detalle, modo: "quitar" }).then(function (respuesta) {
            if (respuesta.ok) {
                actualizarFila(respuesta.detalle, false);
                mostrarMensaje("Quitado: " + respuesta.detalle.nombre + " vuelve a quedar sin contar.", "ok");
            } else {
                mostrarMensaje(respuesta.error, "error");
            }
        });
    });

    function aplicarFiltros() {
        const termino = normalizar(filtroTexto.value);
        const estado = filtroEstado.value;

        tabla.querySelectorAll("tbody tr[data-detalle]").forEach(function (tr) {
            const contada = tr.dataset.contada !== "";
            const diferencia = Number(tr.dataset.diferencia || 0);
            let visible = !termino || normalizar(tr.dataset.texto).includes(termino);

            if (estado === "pendientes") {
                visible = visible && !contada;
            } else if (estado === "contados") {
                visible = visible && contada;
            } else if (estado === "diferencia") {
                visible = visible && contada && diferencia !== 0;
            }

            tr.hidden = !visible;
        });
    }

    filtroTexto.addEventListener("input", aplicarFiltros);
    filtroEstado.addEventListener("change", aplicarFiltros);

    mostrarStock.addEventListener("change", function () {
        tabla.classList.toggle("ocultar-stock", !mostrarStock.checked);
    });

    tabla.querySelectorAll("tbody tr[data-detalle]").forEach(pintarFila);
})();
