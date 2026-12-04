(function () {
    if (typeof Chart === "undefined") {
        return;
    }

    const COLOR_BARRA = "#257de0";
    const COLOR_TEXTO = "#666666";
    const COLOR_GRILLA = "#ececec";

    const pesos = (valor) => "$" + Number(valor).toLocaleString("es-CL");

    const leerDatos = (id) => {
        const elemento = document.getElementById(id);
        return elemento ? JSON.parse(elemento.textContent) : null;
    };

    Chart.defaults.color = COLOR_TEXTO;
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;

    const opcionesBase = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false } },
    };

    // Ventas de los últimos 7 días (barras verticales, en pesos)
    const semana = leerDatos("datos-semana");
    const lienzoSemana = document.getElementById("graficoSemana");

    if (semana && lienzoSemana) {
        new Chart(lienzoSemana, {
            type: "bar",
            data: {
                labels: semana.etiquetas,
                datasets: [{
                    label: "Vendido",
                    data: semana.valores,
                    backgroundColor: COLOR_BARRA,
                    borderRadius: { topLeft: 4, topRight: 4 },
                    borderSkipped: "bottom",
                    maxBarThickness: 36,
                }],
            },
            options: {
                ...opcionesBase,
                plugins: {
                    ...opcionesBase.plugins,
                    tooltip: {
                        callbacks: { label: (ctx) => " " + pesos(ctx.parsed.y) },
                    },
                },
                scales: {
                    x: { grid: { display: false } },
                    y: {
                        beginAtZero: true,
                        border: { display: false },
                        grid: { color: COLOR_GRILLA },
                        ticks: { callback: (valor) => pesos(valor), maxTicksLimit: 5 },
                    },
                },
            },
        });
    }

    // Top 5 productos más vendidos del mes (barras horizontales, en unidades)
    const top = leerDatos("datos-top");
    const lienzoTop = document.getElementById("graficoTop");

    if (top && lienzoTop) {
        new Chart(lienzoTop, {
            type: "bar",
            data: {
                labels: top.etiquetas,
                datasets: [{
                    label: "Unidades",
                    data: top.valores,
                    backgroundColor: COLOR_BARRA,
                    borderRadius: { topRight: 4, bottomRight: 4 },
                    borderSkipped: "left",
                    maxBarThickness: 28,
                }],
            },
            options: {
                ...opcionesBase,
                indexAxis: "y",
                plugins: {
                    ...opcionesBase.plugins,
                    tooltip: {
                        callbacks: { label: (ctx) => " " + ctx.parsed.x + " unidades" },
                    },
                },
                scales: {
                    x: {
                        beginAtZero: true,
                        border: { display: false },
                        grid: { color: COLOR_GRILLA },
                        ticks: { precision: 0, maxTicksLimit: 5 },
                    },
                    y: { grid: { display: false } },
                },
            },
        });
    }
})();
