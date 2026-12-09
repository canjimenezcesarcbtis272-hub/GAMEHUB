# Capa SmartPass 360 para GAMEHUB (archivo nuevo, no modifica lo existente).
# Se conecta a las colecciones que GAMEHUB ya usa: "reservas" y "compras".
# Estados de la guía: ACTIVO, UTILIZADO, VENCIDO, CANCELADO.
# Mapeo desde los estados actuales de GAMEHUB:
#   activa / confirmada -> ACTIVO | utilizado -> UTILIZADO
#   vencida -> VENCIDO            | cancelada -> CANCELADO
import io
import re
import secrets
from datetime import datetime

from flask import jsonify, render_template, request, send_file, session

MAPA_ESTADOS = {
    "activa": "ACTIVO",
    "confirmada": "ACTIVO",
    "utilizado": "UTILIZADO",
    "vencida": "VENCIDO",
    "cancelada": "CANCELADO",
}


def estado_smartpass(reserva):
    return MAPA_ESTADOS.get(reserva.get("estado", "activa"), "ACTIVO")


def folio_publico(reserva):
    # Folio único y legible; se guarda en Mongo la primera vez que se pide.
    return reserva.get("folio_publico") or ("GH-" + str(reserva["_id"])[-8:].upper())


def init_smartpass(app, base_datos):
    reservas = base_datos["reservas"]
    compras = base_datos["compras"]

    def extraer_codigo(texto):
        texto = (texto or "").strip()
        m = re.search(r"/reserva/([A-Za-z0-9_-]{8,64})", texto)
        if m:
            return m.group(1)
        return texto if re.fullmatch(r"[A-Za-z0-9_-]{8,64}", texto) else ""

    @app.route("/smartpass/escanear")
    def smartpass_escanear():
        return render_template("smartpass_escanear.html")

    @app.route("/api/smartpass/validar", methods=["POST"])
    def smartpass_validar():
        datos = request.get_json(silent=True) or request.form
        codigo = extraer_codigo(datos.get("codigo") or datos.get("token") or "")
        if not codigo:
            return jsonify(ok=False, resultado="RECHAZADO", mensaje="Código no válido."), 400
        ahora = datetime.utcnow()
        # Validación atómica: solo pasa si sigue activa/confirmada y no venció.
        reserva = reservas.find_one_and_update(
            {"codigo": codigo, "estado": {"$in": ["activa", "confirmada"]}},
            {"$set": {
                "estado": "utilizado",
                "utilizado_en": ahora,
                "validado_por": session.get("usuario_id") or "validador",
                "folio_publico": "GH-" + secrets.token_hex(4).upper(),
            }},
            return_document=True,
        )
        if reserva:
            return jsonify(
                ok=True, resultado="ACEPTADO", estado="UTILIZADO",
                folio=folio_publico(reserva),
                producto=reserva.get("producto_nombre", "Producto"),
                utilizado_en=ahora.isoformat() + "Z",
                mensaje="Pase válido. Quedó marcado como UTILIZADO.",
            )
        existente = reservas.find_one({"codigo": codigo})
        if not existente:
            return jsonify(ok=False, resultado="RECHAZADO", mensaje="Ese pase no existe."), 404
        estado = estado_smartpass(existente)
        if estado == "UTILIZADO":
            cuando = existente.get("utilizado_en")
            return jsonify(
                ok=False, resultado="RECHAZADO", estado=estado,
                folio=folio_publico(existente),
                utilizado_en=cuando.isoformat() + "Z" if cuando else None,
                mensaje="Este pase ya fue utilizado. Segundo escaneo rechazado.",
            ), 409
        return jsonify(
            ok=False, resultado="RECHAZADO", estado=estado,
            folio=folio_publico(existente),
            mensaje=f"El pase está {estado} y no se puede validar.",
        ), 409

    @app.route("/smartpass/tablero")
    def smartpass_tablero():
        conteo = {"ACTIVO": 0, "UTILIZADO": 0, "VENCIDO": 0, "CANCELADO": 0}
        for fila in reservas.aggregate([{"$group": {"_id": "$estado", "n": {"$sum": 1}}}]):
            conteo[MAPA_ESTADOS.get(fila["_id"], "ACTIVO")] += fila["n"]
        total_compras = compras.count_documents({})
        ultimas = list(reservas.find({}).sort("creada_en", -1).limit(10))
        for r in ultimas:
            r["estado_sp"] = estado_smartpass(r)
            r["folio"] = folio_publico(r)
        return render_template(
            "smartpass_tablero.html", conteo=conteo,
            total_reservas=sum(conteo.values()), total_compras=total_compras,
            ultimas=ultimas,
        )

    @app.route("/smartpass/qr/<codigo>.png")
    def smartpass_qr(codigo):
        # QR generado localmente (sin API externa). Solo lleva el enlace con el token.
        import qrcode

        destino = request.url_root.rstrip("/") + "/reserva/" + codigo
        img = qrcode.make(destino)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return send_file(buf, mimetype="image/png")

    @app.route("/manifest.webmanifest")
    def smartpass_manifest():
        return jsonify({
            "name": "GAMEHUB SmartPass",
            "short_name": "GAMEHUB",
            "start_url": "/tienda",
            "display": "standalone",
            "background_color": "#0b1020",
            "theme_color": "#0b1020",
            "icons": [
                {"src": "/static/img/icon-192.png", "sizes": "192x192", "type": "image/png"},
                {"src": "/static/img/icon-512.png", "sizes": "512x512", "type": "image/png"},
            ],
        }), 200, {"Content-Type": "application/manifest+json"}

    @app.route("/sw.js")
    def smartpass_sw():
        js = (
            "const C='gamehub-v1';"
            "self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(['/offline'])))});"
            "self.addEventListener('fetch',e=>{e.respondWith(fetch(e.request).catch(()=>caches.match('/offline')))});"
        )
        return js, 200, {"Content-Type": "application/javascript"}

    @app.route("/offline")
    def smartpass_offline():
        return render_template("offline.html")
