(function () {
    const buscador = document.getElementById("buscar-producto");
    const lista = document.getElementById("id_producto");
    const ayuda = document.getElementById("buscar-producto-ayuda");
    const datosScript = document.getElementById("productos-busqueda");

    if (!buscador || !lista || !datosScript) {
        return;
    }

    const productos = JSON.parse(datosScript.textContent);
    const opciones = Array.from(lista.options);
    const opcionVacia = opciones.find((opcion) => opcion.value === "");
    const textoAyuda = ayuda.textContent;

    function normalizar(texto) {
        return (texto || "")
            .toLowerCase()
            .normalize("NFD")
            .replace(/[̀-ͯ]/g, "")
            .trim();
    }

    function coincide(producto, termino) {
        return normalizar(producto.nombre).includes(termino)
            || normalizar(producto.sku).includes(termino)
            || normalizar(producto.codigo).includes(termino);
    }

    function mostrarAyuda(texto, esError) {
        ayuda.textContent = texto;
        ayuda.classList.toggle("text-danger", Boolean(esError));
    }

    // Deja en la lista solo los productos con esos ids (null = todos)
    function mostrarOpciones(ids) {
        const seleccionado = lista.value;
        lista.innerHTML = "";

        if (opcionVacia) {
            lista.appendChild(opcionVacia);
        }

        opciones.forEach(function (opcion) {
            if (opcion.value && (ids === null || ids.has(Number(opcion.value)))) {
                lista.appendChild(opcion);
            }
        });

        lista.value = seleccionado;

        if (lista.value !== seleccionado) {
            lista.value = "";
        }
    }

    function elegir(producto) {
        mostrarOpciones(new Set([producto.id]));
        lista.value = String(producto.id);
        mostrarAyuda("Seleccionado: " + producto.nombre + " (" + producto.sku + ")", false);

        // Pasa al siguiente campo del formulario
        const campos = Array.from(
            lista.form.querySelectorAll("input, select, textarea")
        ).filter((campo) => campo.type !== "hidden" && !campo.disabled);
        const siguiente = campos[campos.indexOf(lista) + 1];

        if (siguiente) {
            siguiente.focus();
        }
    }

    buscador.addEventListener("input", function () {
        const termino = normalizar(buscador.value);

        if (!termino) {
            mostrarOpciones(null);
            mostrarAyuda(textoAyuda, false);
            return;
        }

        const encontrados = productos.filter((p) => coincide(p, termino));
        mostrarOpciones(new Set(encontrados.map((p) => p.id)));

        if (encontrados.length === 1) {
            lista.value = String(encontrados[0].id);
        }

        mostrarAyuda(
            encontrados.length === 0
                ? "No hay productos que coincidan."
                : encontrados.length + " producto(s) encontrado(s).",
            encontrados.length === 0
        );
    });

    buscador.addEventListener("keydown", function (evento) {
        if (evento.key !== "Enter") {
            return;
        }

        // El lector de códigos envía Enter: no debe enviar el formulario
        evento.preventDefault();

        const termino = normalizar(buscador.value);

        if (!termino) {
            return;
        }

        const exacto = productos.find(
            (p) => normalizar(p.codigo) === termino || normalizar(p.sku) === termino
        );
        const encontrados = productos.filter((p) => coincide(p, termino));

        if (exacto) {
            elegir(exacto);
        } else if (encontrados.length === 1) {
            elegir(encontrados[0]);
        } else if (encontrados.length === 0) {
            mostrarAyuda("No se encontró ningún producto con \"" + buscador.value.trim() + "\".", true);
            buscador.select();
        } else {
            mostrarAyuda(encontrados.length + " productos coinciden: elige uno en la lista.", false);
            lista.focus();
        }
    });
})();
