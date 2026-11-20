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
                if (label) label.textContent = input.files[0] ? input.files[0].name : "Adjuntar archivo (máx. 5 MB).";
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


// Aplica las preferencias graficas guardadas para la cuenta.
document.addEventListener("DOMContentLoaded", () => {
    const cuerpo = document.body;
    const modo = cuerpo.dataset.rtx || "off";
    const animaciones = cuerpo.dataset.animaciones || "si";
    const reducirMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const lienzoWebGL = document.createElement("canvas");
    const puedeUsarEfectos = Boolean(
        lienzoWebGL.getContext("webgl") || lienzoWebGL.getContext("experimental-webgl")
    );

    if (modo === "on" || (modo === "auto" && puedeUsarEfectos)) {
        cuerpo.classList.add("rtx-enabled");
    }
    if (animaciones === "no" || reducirMovimiento) {
        cuerpo.classList.add("no-animations");
    }
});

// Permite abrir y cerrar la vista rápida del perfil, especialmente en pantallas táctiles.
document.addEventListener("DOMContentLoaded", () => {
    const botonesPerfil = document.querySelectorAll("[data-profile-preview-toggle]");

    botonesPerfil.forEach((boton) => {
        boton.addEventListener("click", (evento) => {
            evento.stopPropagation();
            const contenedor = boton.closest(".gh-preview-wrap");
            if (!contenedor) return;

            const estabaAbierto = contenedor.classList.contains("is-open");
            document.querySelectorAll(".gh-preview-wrap.is-open").forEach((abierto) => {
                abierto.classList.remove("is-open");
                const control = abierto.querySelector("[data-profile-preview-toggle]");
                if (control) control.setAttribute("aria-expanded", "false");
            });

            if (!estabaAbierto) {
                contenedor.classList.add("is-open");
                boton.setAttribute("aria-expanded", "true");
            }
        });
    });

    document.addEventListener("click", (evento) => {
        if (evento.target.closest(".gh-preview-wrap")) return;
        document.querySelectorAll(".gh-preview-wrap.is-open").forEach((abierto) => {
            abierto.classList.remove("is-open");
            const control = abierto.querySelector("[data-profile-preview-toggle]");
            if (control) control.setAttribute("aria-expanded", "false");
        });
    });

    document.addEventListener("keydown", (evento) => {
        if (evento.key !== "Escape") return;
        document.querySelectorAll(".gh-preview-wrap.is-open").forEach((abierto) => {
            abierto.classList.remove("is-open");
            const control = abierto.querySelector("[data-profile-preview-toggle]");
            if (control) {
                control.setAttribute("aria-expanded", "false");
                control.focus();
            }
        });
    });
});

// Controla el menú lateral y conserva si el usuario lo dejó compacto.
document.addEventListener("DOMContentLoaded", () => {
    const cuerpo = document.body;
    const botonMenu = document.querySelector("#gh-menu-toggle");
    const fondoMenu = document.querySelector("#gh-sidebar-backdrop");
    const esMovil = window.matchMedia("(max-width: 700px)");

    const actualizarBoton = () => {
        if (!botonMenu) return;
        const abierto = cuerpo.classList.contains("gh-menu-open");
        const compacto = cuerpo.classList.contains("menu-collapsed");
        botonMenu.setAttribute("aria-expanded", String(esMovil.matches ? abierto : !compacto));
        botonMenu.setAttribute("aria-label", esMovil.matches ? (abierto ? "Cerrar menú" : "Abrir menú") : (compacto ? "Expandir menú" : "Contraer menú"));
    };

    try {
        if (localStorage.getItem("gamehub-menu-compacto") === "si" && !esMovil.matches) {
            cuerpo.classList.add("menu-collapsed");
        }
    } catch (error) {
        // El menú sigue funcionando aunque el navegador no permita guardar preferencias locales.
    }

    botonMenu?.addEventListener("click", () => {
        if (esMovil.matches) {
            cuerpo.classList.toggle("gh-menu-open");
        } else {
            cuerpo.classList.toggle("menu-collapsed");
            try {
                localStorage.setItem("gamehub-menu-compacto", cuerpo.classList.contains("menu-collapsed") ? "si" : "no");
            } catch (error) {
                // No se necesita almacenamiento para usar el menú.
            }
        }
        actualizarBoton();
    });

    fondoMenu?.addEventListener("click", () => {
        cuerpo.classList.remove("gh-menu-open");
        actualizarBoton();
    });

    esMovil.addEventListener?.("change", () => {
        cuerpo.classList.remove("gh-menu-open");
        actualizarBoton();
    });
    actualizarBoton();
});

// Aplica los efectos visuales elegidos en la cuenta sin cambiar el fondo base.
document.addEventListener("DOMContentLoaded", () => {
    const cuerpo = document.body;
    const modo = cuerpo.dataset.visualMode || "normal";
    const intensidad = cuerpo.dataset.intensidad || "normal";
    const reducirMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const animaciones = cuerpo.dataset.animaciones !== "no" && !reducirMovimiento;

    const opciones = {
        particulas: cuerpo.dataset.particulas === "si",
        parallax: cuerpo.dataset.parallax === "si",
        brillo: cuerpo.dataset.brillo !== "no",
        ripple: cuerpo.dataset.ripple !== "no",
        cursor: cuerpo.dataset.cursor === "si"
    };

    if (modo === "inmersivo") {
        opciones.particulas = true;
        opciones.parallax = true;
        opciones.brillo = true;
        opciones.ripple = true;
    }
    if (modo === "rendimiento") {
        cuerpo.classList.add("gh-mode-performance");
        opciones.particulas = false;
        opciones.parallax = false;
        opciones.brillo = false;
        opciones.ripple = false;
        opciones.cursor = false;
    }

    cuerpo.classList.add(`gh-intensity-${intensidad === "intensa" ? "strong" : intensidad === "suave" ? "soft" : "normal"}`);
    const acento = cuerpo.dataset.acento;
    if (["violeta", "verde", "rojo"].includes(acento)) cuerpo.classList.add(`gh-accent-${acento === "violeta" ? "purple" : acento}`);

    if (!animaciones) cuerpo.classList.add("no-animations");
    if (animaciones) cuerpo.classList.add("gh-page-transition");
    if (animaciones && opciones.brillo) cuerpo.classList.add("gh-glow-effects");
    if (animaciones && opciones.parallax && modo !== "rendimiento") cuerpo.classList.add("gh-parallax-enabled");
    if (animaciones && opciones.ripple && modo !== "rendimiento") cuerpo.classList.add("gh-ripple-enabled");
    if (animaciones && opciones.cursor && modo !== "rendimiento" && window.matchMedia("(pointer: fine)").matches) {
        cuerpo.classList.add("gh-cursor-enabled");
    }

    const capaParticulas = document.querySelector("#gh-particles");
    if (animaciones && opciones.particulas && modo !== "rendimiento" && capaParticulas) {
        for (let i = 0; i < 20; i += 1) {
            const particula = document.createElement("span");
            particula.className = "gh-particle";
            particula.style.left = `${Math.random() * 100}%`;
            particula.style.top = `${35 + Math.random() * 65}%`;
            particula.style.animationDelay = `${Math.random() * 10}s`;
            particula.style.animationDuration = `${8 + Math.random() * 8}s`;
            capaParticulas.appendChild(particula);
        }
    }

    const brilloCursor = document.querySelector("#gh-cursor-glow");
    if (brilloCursor && cuerpo.classList.contains("gh-cursor-enabled")) {
        window.addEventListener("pointermove", (evento) => {
            brilloCursor.style.left = `${evento.clientX}px`;
            brilloCursor.style.top = `${evento.clientY}px`;
        }, { passive: true });
    }

    if (cuerpo.classList.contains("gh-parallax-enabled")) {
        window.addEventListener("pointermove", (evento) => {
            const x = (evento.clientX / Math.max(window.innerWidth, 1) - 0.5) * -10;
            const y = (evento.clientY / Math.max(window.innerHeight, 1) - 0.5) * -10;
            cuerpo.style.setProperty("--parallax-x", `${x}px`);
            cuerpo.style.setProperty("--parallax-y", `${y}px`);
        }, { passive: true });
    }

    if (cuerpo.classList.contains("gh-ripple-enabled")) {
        document.querySelectorAll(".button, .gh-sidebar-nav > a").forEach((control) => {
            control.addEventListener("click", (evento) => {
                const rectangulo = control.getBoundingClientRect();
                const diametro = Math.max(rectangulo.width, rectangulo.height) * 1.4;
                const onda = document.createElement("span");
                onda.className = "gh-ripple-wave";
                onda.style.width = `${diametro}px`;
                onda.style.height = `${diametro}px`;
                onda.style.left = `${evento.clientX - rectangulo.left - diametro / 2}px`;
                onda.style.top = `${evento.clientY - rectangulo.top - diametro / 2}px`;
                control.appendChild(onda);
                onda.addEventListener("animationend", () => onda.remove(), { once: true });
            });
        });
    }
});

// El navegador puede bloquear el inicio automático de audio; el usuario siempre puede iniciarlo.
document.addEventListener("DOMContentLoaded", () => {
    const audio = document.querySelector("#gh-background-audio");
    const boton = document.querySelector("#gh-music-toggle");
    const volumen = document.querySelector("#gh-music-volume");
    if (!audio || !boton) return;

    const actualizarEstado = () => {
        const reproduciendo = !audio.paused;
        boton.textContent = reproduciendo ? "Ⅱ" : "▶";
        boton.setAttribute("aria-label", reproduciendo ? "Pausar música" : "Reproducir música");
    };

    if (volumen) {
        audio.volume = Math.max(0, Math.min(1, Number(volumen.value) / 100));
        volumen.addEventListener("input", () => {
            audio.volume = Math.max(0, Math.min(1, Number(volumen.value) / 100));
        });
    }

    boton.addEventListener("click", async () => {
        if (audio.paused) {
            try {
                await audio.play();
            } catch (error) {
                boton.textContent = "▶";
            }
        } else {
            audio.pause();
        }
        actualizarEstado();
    });

    audio.addEventListener("play", actualizarEstado);
    audio.addEventListener("pause", actualizarEstado);
    if (document.body.dataset.musicaActiva === "si") {
        audio.play().then(actualizarEstado).catch(() => actualizarEstado());
    }
});

// Reduce el trabajo visual en equipos configurados en modo rendimiento.
document.addEventListener("DOMContentLoaded", () => {
    const cuerpo = document.body;
    const videoFondo = document.querySelector(".gh-custom-background video");
    if (videoFondo && (cuerpo.dataset.visualMode === "rendimiento" || window.matchMedia("(prefers-reduced-motion: reduce)").matches)) {
        videoFondo.pause();
    }
});

// Marca la sección actual en el menú principal.
document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".gh-sidebar-nav > a").forEach((enlace) => {
        try {
            if (new URL(enlace.href, window.location.origin).pathname === window.location.pathname) {
                enlace.classList.add("active");
                enlace.setAttribute("aria-current", "page");
            }
        } catch (error) {
            // Ignora enlaces que no se puedan interpretar.
        }
    });
});


// Guarda automáticamente las preferencias visuales cuando cambia un control.
document.addEventListener("DOMContentLoaded", () => {
    const formulario = document.querySelector("[data-autosave-form]");
    if (!formulario) return;

    const estado = formulario.querySelector("[data-autosave-status]");
    let temporizador = null;
    let colaGuardado = Promise.resolve();

    const guardar = () => {
        if (temporizador) window.clearTimeout(temporizador);
        if (estado) estado.textContent = "Guardando cambios...";

        temporizador = window.setTimeout(() => {
            const datos = new FormData(formulario);
            colaGuardado = colaGuardado
                .catch(() => undefined)
                .then(() => fetch(formulario.action || window.location.href, {
                    method: "POST",
                    body: datos,
                    headers: { "X-Requested-With": "XMLHttpRequest" }
                }))
                .then(async (respuesta) => {
                    const resultado = await respuesta.json();
                    if (!respuesta.ok || !resultado.ok) {
                        throw new Error(resultado.message || "No se pudieron guardar los cambios.");
                    }
                    if (estado) estado.textContent = "✓ Cambios guardados automáticamente.";
                })
                .catch((error) => {
                    if (estado) estado.textContent = error.message || "No se pudieron guardar los cambios.";
                });
        }, 350);
    };

    formulario.addEventListener("change", guardar);
    formulario.querySelectorAll('input[type="range"]').forEach((control) => {
        control.addEventListener("input", guardar);
    });
    formulario.addEventListener("submit", (evento) => {
        evento.preventDefault();
        guardar();
    });
});

// Muestra nombres de archivos, valida el límite y sube fondos/música al seleccionarlos.
document.addEventListener("DOMContentLoaded", () => {
    const limiteArchivo = 5 * 1024 * 1024;

    document.querySelectorAll('input[type="file"]').forEach((entrada) => {
        entrada.addEventListener("change", () => {
            const archivo = entrada.files && entrada.files[0];
            const contenedor = entrada.closest("label") || entrada.parentElement;
            const nombre = contenedor?.querySelector("[data-file-name]");
            const formulario = entrada.closest("form");
            const estado = formulario?.querySelector("[data-upload-status]");

            if (!archivo) {
                if (nombre) nombre.textContent = "Sin archivo seleccionado";
                return;
            }

            if (archivo.size > limiteArchivo) {
                window.alert("El archivo supera el límite máximo de 5 MB.");
                entrada.value = "";
                if (nombre) nombre.textContent = "Sin archivo seleccionado";
                if (estado) estado.textContent = "Selecciona un archivo de máximo 5 MB.";
                return;
            }

            if (nombre) nombre.textContent = archivo.name;

            if (formulario?.hasAttribute("data-auto-upload")) {
                if (estado) estado.textContent = "Subiendo archivo...";
                const boton = formulario.querySelector("button[type='submit']");
                if (boton) boton.disabled = true;
                window.setTimeout(() => formulario.submit(), 120);
            }
        });
    });
});


// Herramientas sociales: chat en vivo, presencia, llamadas y visor de imágenes.
document.addEventListener("DOMContentLoaded", () => {
    const body = document.body;
    const usuarioId = body.dataset.userId;

    // Mantiene la presencia del usuario actualizada.
    if (usuarioId) {
        const heartbeat = () => fetch("/api/presencia/heartbeat", { method: "POST", headers: { "X-Requested-With": "XMLHttpRequest" } }).catch(() => undefined);
        heartbeat();
        window.setInterval(heartbeat, 30000);
    }

    // Actualiza el contador de notificaciones sin recargar la página.
    const actualizarNotificaciones = async () => {
        const badge = document.querySelector("#notification-count");
        const topBadge = document.querySelector("#notification-count-top");
        if (!badge && !topBadge) return;
        try {
            const response = await fetch("/api/notificaciones", { headers: { "X-Requested-With": "XMLHttpRequest" } });
            if (!response.ok) return;
            const data = await response.json();
            [badge, topBadge].filter(Boolean).forEach((elemento) => {
                elemento.textContent = data.pendientes > 99 ? "99+" : String(data.pendientes);
                elemento.hidden = !data.pendientes;
            });
        } catch (_) { /* Se reintentará en la siguiente consulta. */ }
    };
    actualizarNotificaciones();
    if (usuarioId) window.setInterval(actualizarNotificaciones, 12000);

    // Presentación cinematográfica opcional, administrada desde la cuenta admin.
    const intro = document.querySelector("#gh-intro-overlay");
    const introVideo = document.querySelector("#gh-intro-video");
    const introSkip = document.querySelector("#gh-intro-skip");
    if (intro && window.sessionStorage.getItem("gh-intro-seen") === "1") intro.hidden = true;
    if (introSkip && intro) {
        introSkip.addEventListener("click", () => {
            intro.hidden = true;
            window.sessionStorage.setItem("gh-intro-seen", "1");
            if (introVideo) introVideo.pause();
        });
    }
    if (introVideo) introVideo.addEventListener("ended", () => {
        intro.hidden = true;
        window.sessionStorage.setItem("gh-intro-seen", "1");
    });

    // Visor ampliado para imágenes publicadas y compartidas.
    const lightbox = document.querySelector("#gh-lightbox") || (() => {
        const node = document.createElement("div");
        node.className = "gh-lightbox";
        node.id = "gh-lightbox";
        node.hidden = true;
        node.setAttribute("role", "dialog");
        node.setAttribute("aria-modal", "true");
        node.innerHTML = '<button type="button" id="gh-lightbox-close" aria-label="Cerrar">×</button><img id="gh-lightbox-image" alt="Imagen ampliada">';
        document.body.appendChild(node);
        return node;
    })();
    const lightboxImage = lightbox.querySelector("#gh-lightbox-image");
    const cerrarVisor = () => { lightbox.hidden = true; if (lightboxImage) lightboxImage.removeAttribute("src"); };
    lightbox.querySelector("#gh-lightbox-close")?.addEventListener("click", cerrarVisor);
    lightbox.addEventListener("click", (event) => { if (event.target === lightbox) cerrarVisor(); });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") cerrarVisor(); });
    document.addEventListener("click", (event) => {
        const imagen = event.target.closest("img[data-lightbox]");
        if (!imagen) return;
        event.preventDefault();
        lightboxImage.src = imagen.currentSrc || imagen.src;
        lightbox.hidden = false;
    });

    // Chat con consulta periódica para recibir mensajes sin recargar la vista.
    const chat = document.querySelector("#gh-chat");
    if (!chat) return;
    const endpoint = chat.dataset.chatEndpoint;
    const callEndpoint = chat.dataset.callEndpoint;
    const friendId = chat.dataset.friendId;
    const myId = chat.dataset.myId;
    const history = document.querySelector("#chat-history");
    const compose = document.querySelector("#chat-compose");
    const messageInput = document.querySelector("#chat-message-input");
    const fileInput = document.querySelector("#chat-attachment");
    const recordButton = document.querySelector("#record-voice");
    const recordStatus = document.querySelector("#chat-record-status");
    let afterMessage = history?.dataset.after || "";
    let afterSignal = "";
    const replyId = document.querySelector("#chat-reply-id");
    const replyPreview = document.querySelector("#gh-reply-preview");
    const replyPreviewText = document.querySelector("#gh-reply-preview-text");
    document.addEventListener("click", (event) => {
        const button = event.target.closest("[data-reply-message]");
        if (!button || !chat.contains(button)) return;
        if (replyId) replyId.value = button.dataset.replyMessage || "";
        if (replyPreviewText) replyPreviewText.textContent = `Respondiendo a ${button.dataset.replyAuthor || "Jugador"}`;
        if (replyPreview) replyPreview.hidden = false;
        messageInput?.focus();
    });
    document.querySelector("#gh-reply-cancel")?.addEventListener("click", () => {
        if (replyId) replyId.value = "";
        if (replyPreview) replyPreview.hidden = true;
    });

    const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
    const linkify = (text) => {
        const safe = escapeHtml(text);
        return safe.replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>');
    };
    const dibujarMensaje = (mensaje) => {
        if (!history || history.querySelector(`[data-message-id="${mensaje.id}"]`)) return;
        const bubble = document.createElement("article");
        bubble.className = `chat-bubble ${mensaje.emisor === myId ? "mine" : "theirs"}`;
        bubble.dataset.messageId = mensaje.id;
        bubble.dataset.senderId = mensaje.emisor || "";
        if (mensaje.reply_to) {
            const cita = document.createElement("div");
            cita.className = "gh-quoted-message";
            const autor = document.createElement("strong"); autor.textContent = mensaje.reply_to.autor || "Mensaje citado";
            const textoCita = document.createElement("span"); textoCita.textContent = mensaje.reply_to.contenido || "";
            cita.append(autor, textoCita); bubble.appendChild(cita);
        }
        const contenido = document.createElement("p");
        contenido.innerHTML = linkify(mensaje.contenido || "");
        bubble.appendChild(contenido);
        const archivo = mensaje.adjunto;
        if (archivo?.datos) {
            let visual;
            if ((archivo.tipo || "").startsWith("image/")) {
                visual = document.createElement("img"); visual.src = archivo.datos; visual.alt = "Imagen compartida"; visual.className = "gh-chat-attachment"; visual.dataset.lightbox = "";
            } else if ((archivo.tipo || "").startsWith("audio/") || archivo.tipo === "video/webm") {
                visual = document.createElement("audio"); visual.controls = true; visual.preload = "none"; visual.src = archivo.datos;
            } else if ((archivo.tipo || "").startsWith("video/")) {
                visual = document.createElement("video"); visual.controls = true; visual.src = archivo.datos; visual.className = "gh-chat-attachment";
            } else {
                visual = document.createElement("a"); visual.href = archivo.datos; visual.download = archivo.nombre || "archivo"; visual.textContent = `Descargar ${archivo.nombre || "archivo"}`;
            }
            bubble.appendChild(visual);
        }
        const time = document.createElement("small");
        if (mensaje.fecha) {
            const marca = document.createElement("time");
            marca.className = "gh-fecha"; marca.setAttribute("datetime", mensaje.fecha);
            time.appendChild(marca);
            window.GHFecha?.aplicar(time);
        }
        const replyButton = document.createElement("button");
        replyButton.type = "button"; replyButton.className = "gh-reply-button"; replyButton.dataset.replyMessage = mensaje.id; replyButton.dataset.replyAuthor = mensaje.emisor === myId ? "Tú" : "Jugador"; replyButton.textContent = "Responder";
        time.append(" ", replyButton);
        if (mensaje.emisor === myId) {
            const estado = document.createElement("span");
            estado.className = "gh-message-status";
            estado.dataset.messageStatus = mensaje.id;
            estado.textContent = mensaje.estado === "leido" ? "✓✓" : mensaje.estado === "entregado" ? "✓✓" : "◷";
            if (mensaje.estado === "leido") estado.classList.add("is-read");
            time.append(" ", estado);
        }
        bubble.appendChild(time);
        history.appendChild(bubble);
        history.scrollTop = history.scrollHeight;
        afterMessage = mensaje.id;
        history.dataset.after = afterMessage;
    };

    const consultarMensajes = async () => {
        try {
            const response = await fetch(`${endpoint}?after=${encodeURIComponent(afterMessage)}`);
            if (!response.ok) return;
            const data = await response.json();
            (data.mensajes || []).forEach(dibujarMensaje);
            (data.estados || []).forEach((item) => {
                const marca = history?.querySelector(`[data-message-status="${item.id}"]`);
                if (!marca) return;
                marca.textContent = item.estado === "leido" || item.estado === "entregado" ? "✓✓" : "◷";
                marca.classList.toggle("is-read", item.estado === "leido");
            });
        } catch (_) { /* La consulta vuelve a intentarse automáticamente. */ }
    };
    history?.scrollTo({ top: history.scrollHeight });
    window.setInterval(consultarMensajes, 2500);

    compose?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const data = new FormData(compose);
        if (!String(data.get("contenido") || "").trim() && !fileInput?.files?.length) return;
        const submit = compose.querySelector("button[type='submit']");
        if (submit) submit.disabled = true;
        try {
            const response = await fetch(endpoint, { method: "POST", body: data, headers: { "X-Requested-With": "XMLHttpRequest" } });
            const result = await response.json();
            if (!response.ok || !result.ok) throw new Error(result.message || "No se pudo enviar el mensaje.");
            dibujarMensaje(result.mensaje);
            compose.reset();
            if (replyId) replyId.value = "";
            if (replyPreview) replyPreview.hidden = true;
        } catch (error) {
            if (recordStatus) recordStatus.textContent = error.message;
        } finally { if (submit) submit.disabled = false; }
    });

    // Nota de voz grabada desde el navegador.
    let recorder = null;
    let audioChunks = [];
    let audioStream = null;
    recordButton?.addEventListener("click", async () => {
        if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
            if (recordStatus) recordStatus.textContent = "Este navegador no permite grabar audio.";
            return;
        }
        if (recorder && recorder.state === "recording") { recorder.stop(); return; }
        try {
            audioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
            audioChunks = [];
            // Se elige un formato que el navegador realmente pueda grabar.
            const formatos = [
                { mime: "audio/webm;codecs=opus", tipo: "audio/webm", extension: "webm" },
                { mime: "audio/ogg;codecs=opus", tipo: "audio/ogg", extension: "ogg" },
                { mime: "audio/mp4", tipo: "audio/mp4", extension: "m4a" }
            ];
            const formato = formatos.find((item) => MediaRecorder.isTypeSupported(item.mime));
            recorder = formato ? new MediaRecorder(audioStream, { mimeType: formato.mime }) : new MediaRecorder(audioStream);
            const mimeReal = recorder.mimeType || formato?.mime || "audio/webm";
            const extension = formato?.extension || (mimeReal.includes("ogg") ? "ogg" : mimeReal.includes("mp4") ? "m4a" : "webm");
            recorder.addEventListener("dataavailable", (event) => { if (event.data.size) audioChunks.push(event.data); });
            recorder.addEventListener("stop", async () => {
                audioStream?.getTracks().forEach((track) => track.stop());
                const blob = new Blob(audioChunks, { type: mimeReal });
                if (blob.size > 5 * 1024 * 1024) { if (recordStatus) recordStatus.textContent = "La nota supera 5 MB."; recordButton.textContent = "🎙 Nota de voz"; return; }
                const data = new FormData();
                data.append("adjunto", blob, `nota-voz.${extension}`);
                data.append("nota_voz", "si");
                try {
                    const response = await fetch(endpoint, { method: "POST", body: data });
                    const result = await response.json();
                    if (!response.ok || !result.ok) throw new Error(result.message || "No se pudo enviar la nota.");
                    dibujarMensaje(result.mensaje);
                    if (recordStatus) recordStatus.textContent = "Nota de voz enviada.";
                } catch (error) { if (recordStatus) recordStatus.textContent = error.message; }
                recordButton.textContent = "🎙 Nota de voz";
            });
            recorder.start();
            recordButton.textContent = "■ Detener grabación";
            if (recordStatus) recordStatus.textContent = "Grabando… pulsa de nuevo para detener.";
        } catch (_) { if (recordStatus) recordStatus.textContent = "No se concedió permiso para usar el micrófono."; }
    });

    // Fondo de chat independiente para cada usuario.
    document.querySelector("#chat-background-file")?.addEventListener("change", (event) => {
        const archivo = event.target.files?.[0];
        if (!archivo) return;
        if (archivo.size > 5 * 1024 * 1024) { alert("El archivo supera 5 MB."); event.target.value = ""; return; }
        event.target.closest("form")?.submit();
    });

    // Llamadas de voz y video mediante WebRTC y señalización guardada en MongoDB.
    const incomingPanel = document.querySelector("#incoming-call");
    const incomingLabel = document.querySelector("#incoming-call-label");
    const callStatus = document.querySelector("#call-status");
    const callStage = document.querySelector("#call-stage");
    const remoteVideo = document.querySelector("#remote-video");
    const localVideo = document.querySelector("#local-video");
    let peer = null;
    let localStream = null;
    const remoteAudio = document.createElement("audio");
    remoteAudio.autoplay = true;
    remoteAudio.playsInline = true;
    remoteAudio.setAttribute("aria-label", "Audio de la llamada");
    remoteAudio.style.display = "none";
    callStage?.appendChild(remoteAudio);
    let activeCallId = null;
    let activeMode = "audio";
    let pendingOffer = null;
    let queuedCandidates = [];
    let callPollRunning = false;

    const callConfig = { iceServers: [{ urls: ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"] }] };
    if (chat.dataset.turnUrl) callConfig.iceServers.push({ urls: [chat.dataset.turnUrl], username: chat.dataset.turnUsername, credential: chat.dataset.turnCredential });
    const sendCall = async (payload) => {
        const response = await fetch(callEndpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.message || "No se pudo establecer la llamada.");
        return data;
    };
    const enviarSenal = (tipo, payload = null) => activeCallId ? sendCall({ accion: "senal", llamada_id: activeCallId, tipo, payload }).catch(() => undefined) : Promise.resolve();
    const prepararDispositivos = async () => {
        if (!navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) throw new Error("Las llamadas necesitan un navegador compatible y HTTPS (o localhost).");
        localStream = await navigator.mediaDevices.getUserMedia({ audio: true, video: activeMode === "video" });
        if (localVideo) { localVideo.srcObject = localStream; localVideo.hidden = activeMode !== "video"; }
        if (remoteVideo) remoteVideo.hidden = activeMode !== "video";
        if (callStage) callStage.hidden = false;
    };
    const crearConexion = () => {
        peer = new RTCPeerConnection(callConfig);
        localStream?.getTracks().forEach((track) => peer.addTrack(track, localStream));
        peer.ontrack = (event) => {
            const stream = event.streams[0] || new MediaStream([event.track]);
            if (remoteAudio.srcObject !== stream) {
                remoteAudio.srcObject = stream;
                remoteAudio.play().catch(() => {
                    if (callStatus) { callStatus.hidden = false; callStatus.textContent = "La llamada está conectada, pero el navegador bloqueó el audio. Toca la pantalla e intenta de nuevo."; }
                });
            }
            if (remoteVideo && activeMode === "video") remoteVideo.srcObject = stream;
        };
        peer.onicecandidate = (event) => { if (event.candidate) enviarSenal("ice", event.candidate.toJSON()); };
        peer.onconnectionstatechange = () => {
            if (peer && ["failed", "disconnected"].includes(peer.connectionState) && callStatus) callStatus.textContent = "La conexión está inestable. Comprueba tu red o configura un servidor TURN.";
        };
    };
    const agregarCandidatos = async () => {
        if (!peer?.remoteDescription) return;
        for (const candidate of queuedCandidates) { try { await peer.addIceCandidate(new RTCIceCandidate(candidate)); } catch (_) { /* Candidato no válido para esta sesión. */ } }
        queuedCandidates = [];
    };
    const limpiarLlamada = () => {
        if (peer) { peer.ontrack = null; peer.onicecandidate = null; peer.close(); peer = null; }
        localStream?.getTracks().forEach((track) => track.stop());
        localStream = null; queuedCandidates = []; pendingOffer = null; activeCallId = null;
        if (localVideo) localVideo.srcObject = null;
        if (remoteVideo) remoteVideo.srcObject = null;
        remoteAudio.pause();
        remoteAudio.srcObject = null;
        if (callStage) callStage.hidden = true;
        if (incomingPanel) incomingPanel.hidden = true;
    };
    const iniciarLlamada = async (modo) => {
        if (activeCallId) return;
        activeMode = modo;
        try {
            await prepararDispositivos();
            const inicio = await sendCall({ accion: "iniciar", modo });
            activeCallId = inicio.llamada_id;
            crearConexion();
            const oferta = await peer.createOffer();
            await peer.setLocalDescription(oferta);
            await enviarSenal("offer", peer.localDescription.toJSON());
            if (callStatus) callStatus.hidden = false, callStatus.textContent = modo === "video" ? "Videollamada iniciada. Esperando respuesta…" : "Llamada de voz iniciada. Esperando respuesta…";
        } catch (error) { limpiarLlamada(); if (callStatus) { callStatus.hidden = false; callStatus.textContent = error.message; } }
    };
    document.querySelectorAll("[data-call]").forEach((button) => button.addEventListener("click", () => iniciarLlamada(button.dataset.call === "video" ? "video" : "audio")));
    document.querySelector("#accept-call")?.addEventListener("click", async () => {
        if (!pendingOffer?.payload) return;
        try {
            activeCallId = pendingOffer.llamada_id;
            activeMode = pendingOffer.modo || "audio";
            await prepararDispositivos();
            crearConexion();
            await peer.setRemoteDescription(new RTCSessionDescription(pendingOffer.payload));
            await agregarCandidatos();
            await enviarSenal("accept");
            const respuesta = await peer.createAnswer();
            await peer.setLocalDescription(respuesta);
            await enviarSenal("answer", peer.localDescription.toJSON());
            if (callStatus) { callStatus.hidden = false; callStatus.textContent = "Llamada conectando…"; }
            if (incomingPanel) incomingPanel.hidden = true;
        } catch (error) { if (callStatus) { callStatus.hidden = false; callStatus.textContent = error.message; } limpiarLlamada(); }
    });
    document.querySelector("#decline-call")?.addEventListener("click", async () => { if (pendingOffer) await sendCall({ accion: "senal", llamada_id: pendingOffer.llamada_id, tipo: "decline" }).catch(() => undefined); limpiarLlamada(); });
    document.querySelector("#end-call")?.addEventListener("click", async () => { await enviarSenal("end"); limpiarLlamada(); if (callStatus) { callStatus.hidden = false; callStatus.textContent = "Llamada finalizada."; } });
    document.querySelector("#toggle-mic")?.addEventListener("click", (event) => { const tracks = localStream?.getAudioTracks() || []; tracks.forEach((track) => track.enabled = !track.enabled); event.currentTarget.textContent = tracks[0]?.enabled === false ? "Activar micrófono" : "Silenciar micrófono"; });
    document.querySelector("#toggle-camera")?.addEventListener("click", (event) => { const tracks = localStream?.getVideoTracks() || []; tracks.forEach((track) => track.enabled = !track.enabled); event.currentTarget.textContent = tracks[0]?.enabled === false ? "Activar cámara" : "Apagar cámara"; });

    const consultarSenales = async () => {
        if (callPollRunning) return;
        callPollRunning = true;
        try {
            const callToPoll = activeCallId || pendingOffer?.llamada_id || "";
            const response = await fetch(`${callEndpoint}?after=${encodeURIComponent(afterSignal)}&llamada_id=${encodeURIComponent(callToPoll)}`);
            if (!response.ok) return;
            const data = await response.json();
            if (data.llamada && data.llamada.emisor_id === friendId && data.llamada.estado === "sonando" && !activeCallId && !pendingOffer && incomingPanel) {
                activeMode = data.llamada.modo || "audio";
                pendingOffer = { llamada_id: data.llamada.id, modo: activeMode, payload: null };
                incomingPanel.hidden = false;
                const acceptButton = document.querySelector("#accept-call"); if (acceptButton) acceptButton.disabled = true;
                if (incomingLabel) incomingLabel.textContent = activeMode === "video" ? "Videollamada entrante" : "Llamada de voz entrante";
            }
            for (const signal of data.senales || []) {
                afterSignal = signal.id;
                if (signal.tipo === "offer") {
                    pendingOffer = { llamada_id: signal.llamada_id, modo: activeMode, payload: signal.payload };
                    if (incomingPanel) incomingPanel.hidden = false;
                    const acceptButton = document.querySelector("#accept-call"); if (acceptButton) acceptButton.disabled = false;
                    if (incomingLabel) incomingLabel.textContent = activeMode === "video" ? "Videollamada entrante" : "Llamada de voz entrante";
                } else if (signal.tipo === "answer" && peer && !peer.remoteDescription) {
                    await peer.setRemoteDescription(new RTCSessionDescription(signal.payload));
                    await agregarCandidatos();
                    if (callStatus) callStatus.textContent = "Conectado.";
                } else if (signal.tipo === "ice") {
                    if (peer?.remoteDescription) { try { await peer.addIceCandidate(new RTCIceCandidate(signal.payload)); } catch (_) { /* Se ignora candidato incompatible. */ } }
                    else queuedCandidates.push(signal.payload);
                } else if (signal.tipo === "end" || signal.tipo === "decline") {
                    limpiarLlamada();
                    if (callStatus) { callStatus.hidden = false; callStatus.textContent = signal.tipo === "decline" ? "La llamada fue rechazada." : "La otra persona finalizó la llamada."; }
                }
            }
        } catch (_) { /* La señalización se vuelve a consultar. */ }
        finally { callPollRunning = false; }
    };
    window.setInterval(consultarSenales, 1000);

    // Estado en línea de la persona con la que conversas.
    const presence = document.querySelector("#chat-presence");
    const refreshPresence = async () => {
        try {
            const response = await fetch(`/api/presencia/${encodeURIComponent(friendId)}`);
            if (!response.ok) return;
            const data = await response.json();
            if (presence) {
                if (data.en_linea) presence.textContent = "En línea";
                else if (!data.visible) presence.textContent = "Estado oculto";
                else if (data.ultima_conexion) {
                    const fecha = new Date(data.ultima_conexion);
                    presence.textContent = `Última conexión: ${window.GHFecha ? window.GHFecha.formatear(fecha) : fecha.toLocaleString()}`;
                } else presence.textContent = "Aún sin actividad";
                presence.classList.toggle("is-online", data.en_linea);
            }
        } catch (_) { /* Se actualizará más tarde. */ }
    };
    refreshPresence();
    window.setInterval(refreshPresence, 15000);
});

// Avisa si hay publicaciones nuevas en la comunidad sin reemplazar el contenido actual.
document.addEventListener("DOMContentLoaded", () => {
    const aviso = document.querySelector("#gh-feed-update");
    if (!aviso) return;
    const boton = document.querySelector("#gh-feed-refresh");
    const consultar = async () => {
        try {
            const response = await fetch("/api/comunidad/pulso");
            if (!response.ok) return;
            const data = await response.json();
            const primerPost = document.querySelector("[data-post-id]")?.dataset.postId || "";
            if (data.ultimo_id && data.ultimo_id !== primerPost) aviso.hidden = false;
        } catch (_) { /* Se vuelve a consultar más adelante. */ }
    };
    boton?.addEventListener("click", () => window.location.reload());
    consultar();
    window.setInterval(consultar, 15000);
});


// Reproduce el siguiente audio consecutivo de la misma persona, sin saltar al otro participante.
document.addEventListener("ended", (event) => {
    const audioActual = event.target;
    if (!(audioActual instanceof HTMLAudioElement)) return;
    const burbujaActual = audioActual.closest(".chat-bubble");
    if (!burbujaActual) return;
    const autor = burbujaActual.dataset.senderId;
    let siguiente = burbujaActual.nextElementSibling;
    while (siguiente) {
        if (siguiente.classList?.contains("chat-bubble")) {
            if (siguiente.dataset.senderId !== autor) return;
            const audioSiguiente = siguiente.querySelector("audio");
            if (audioSiguiente) {
                audioSiguiente.play().catch(() => {});
                return;
            }
        }
        siguiente = siguiente.nextElementSibling;
    }
}, true);

// Oculta la barra superior al desplazarse hacia abajo y la muestra al subir.
document.addEventListener("DOMContentLoaded", () => {
    const barra = document.querySelector(".gh-topbar");
    if (!barra) return;
    let ultimaPosicion = window.scrollY;
    let programado = false;
    window.addEventListener("scroll", () => {
        if (programado) return;
        programado = true;
        window.requestAnimationFrame(() => {
            const actual = window.scrollY;
            const diferencia = actual - ultimaPosicion;
            if (actual < 40 || diferencia < -5) {
                document.body.classList.remove("gh-topbar-hidden");
            } else if (diferencia > 7 && actual > 100) {
                document.body.classList.add("gh-topbar-hidden");
            }
            ultimaPosicion = Math.max(0, actual);
            programado = false;
        });
    }, { passive: true });
});
