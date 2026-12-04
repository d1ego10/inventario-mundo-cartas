(function () {
    document.querySelectorAll("[data-enviar-al-cambiar]").forEach(function (control) {
        control.addEventListener("change", function () {
            control.form.submit();
        });
    });
})();
