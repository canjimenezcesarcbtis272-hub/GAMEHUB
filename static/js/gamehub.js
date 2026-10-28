document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (!window.confirm(form.dataset.confirm)) {
                event.preventDefault();
            }
        });
    });

    document.querySelectorAll("textarea[maxlength]").forEach((campo) => {
        campo.addEventListener("input", () => {
            campo.classList.toggle("near-limit", campo.value.length > campo.maxLength * 0.9);
        });
    });

    document.querySelectorAll(".attachment-area").forEach((area) => {
        const button = area.querySelector(".add-attachment");
        const menu = area.querySelector(".attachment-menu");
        const label = area.querySelector(".selected-file");
        if (!button || !menu) return;

        button.addEventListener("click", () => {
            const abierto = button.getAttribute("aria-expanded") === "true";
            button.setAttribute("aria-expanded", String(!abierto));
            menu.hidden = abierto;
        });

        menu.querySelectorAll('input[type="file"]').forEach((input) => {
            input.addEventListener("change", () => {
                menu.querySelectorAll('input[type="file"]').forEach((otro) => {
                    if (otro !== input) otro.value = "";
                });
                if (label) label.textContent = input.files[0] ? input.files[0].name : "Adjuntar archivo (máx. 2 MB).";
                menu.hidden = true;
                button.setAttribute("aria-expanded", "false");
            });
        });
    });

});

// Actualizar la lista de juegos al escribir o cambiar de categoría.
document.addEventListener("DOMContentLoaded", () => {
    const formulario = document.querySelector("#filtros-catalogo");
    if (formulario) {
        const busqueda = formulario.querySelector("#busqueda-juego");
        const categoria = formulario.querySelector("#categoria-juego");
        const tarjetas = Array.from(document.querySelectorAll(".game-card[data-game-name]"));
        const sinCoincidencias = document.querySelector("#sin-coincidencias");
        const filtrar = () => {
            const texto = (busqueda?.value || "").trim().toLocaleLowerCase();
            const cat = categoria?.value || "";
            let visibles = 0;
            tarjetas.forEach((tarjeta) => {
                const coincideNombre = tarjeta.dataset.gameName.includes(texto);
                const coincideCategoria = !cat || tarjeta.dataset.gameCategory === cat;
                const mostrar = coincideNombre && coincideCategoria;
                tarjeta.hidden = !mostrar;
                if (mostrar) visibles += 1;
            });
            if (sinCoincidencias) sinCoincidencias.hidden = visibles !== 0;
        };
        if (busqueda) busqueda.addEventListener("input", filtrar);
        if (categoria) categoria.addEventListener("change", filtrar);
        filtrar();
    }

    // Mostrar la nota de configuración al pulsar los controles de llamada.
    document.querySelectorAll("[data-call]").forEach((boton) => {
        boton.addEventListener("click", () => {
            const aviso = document.querySelector("#call-notice");
            if (aviso) {
                aviso.hidden = false;
                aviso.scrollIntoView({ behavior: "smooth", block: "nearest" });
            }
        });
    });
});
