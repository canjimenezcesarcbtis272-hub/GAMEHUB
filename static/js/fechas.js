/*
 * Fechas y horas en la hora del dispositivo (como WhatsApp o Facebook).
 *
 * El servidor envía cada fecha en UTC dentro de <time class="gh-fecha" datetime="...Z">.
 * Aquí se convierte a la zona horaria, el idioma y el formato 12/24 h del dispositivo
 * (laptop, PC, celular...), así que cada persona ve su propia hora.
 *
 * Formatos (atributo data-formato):
 *   inteligente (por defecto): "Hoy 8:05 p. m.", "Ayer 8:05 p. m." o "11/11/2026 8:05 p. m."
 *   completa:                  "11/11/2026 8:05 p. m."
 *   fecha:                     "11/11/2026"
 *   hora:                      "8:05 p. m."
 */
(function () {
    "use strict";

    const idioma = (navigator.languages && navigator.languages[0]) || navigator.language || "es-MX";

    function valida(fecha) {
        return fecha instanceof Date && !Number.isNaN(fecha.getTime());
    }

    function textoHora(fecha) {
        return fecha.toLocaleTimeString(idioma, { hour: "numeric", minute: "2-digit" });
    }

    function textoFecha(fecha) {
        return fecha.toLocaleDateString(idioma, { day: "2-digit", month: "2-digit", year: "numeric" });
    }

    function inicioDelDia(fecha) {
        return new Date(fecha.getFullYear(), fecha.getMonth(), fecha.getDate());
    }

    function formatear(fecha, formato) {
        if (!valida(fecha)) return "";
        if (formato === "fecha") return textoFecha(fecha);
        if (formato === "hora") return textoHora(fecha);
        if (formato === "completa") return `${textoFecha(fecha)} ${textoHora(fecha)}`;

        // "inteligente": se compara por días del calendario del propio dispositivo.
        const dias = Math.round((inicioDelDia(new Date()) - inicioDelDia(fecha)) / 86400000);
        if (dias === 0) return `Hoy ${textoHora(fecha)}`;
        if (dias === 1) return `Ayer ${textoHora(fecha)}`;
        return `${textoFecha(fecha)} ${textoHora(fecha)}`;
    }

    function aplicar(raiz) {
        (raiz || document).querySelectorAll("time.gh-fecha[datetime]").forEach((elemento) => {
            const fecha = new Date(elemento.getAttribute("datetime"));
            if (!valida(fecha)) return;
            elemento.textContent = formatear(fecha, elemento.dataset.formato || "inteligente");
            // Al pasar el cursor (o mantener pulsado) se ve la fecha y la hora completas.
            elemento.title = fecha.toLocaleString(idioma, { dateStyle: "full", timeStyle: "short" });
        });
    }

    window.GHFecha = { formatear, aplicar };

    // Se ejecuta de inmediato (el script está al final de la página) y se refresca cada minuto
    // para que "Hoy" y "Ayer" sigan siendo correctos si la página queda abierta pasada la medianoche.
    aplicar(document);
    window.setInterval(() => aplicar(document), 60000);
})();
