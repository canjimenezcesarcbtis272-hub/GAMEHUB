#imports necesarios para el funcionamiento de la app
import os
import re
import math
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import quote
from dotenv import load_dotenv
import base64
from functools import wraps
from email.message import EmailMessage
import smtplib
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

from bson import ObjectId
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, abort
from pymongo import MongoClient, DESCENDING
from pymongo.errors import PyMongoError
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
from markupsafe import Markup

load_dotenv()

app = Flask(__name__)
# Detrás de Render el servidor recibe las peticiones por un proxy. Con esto Flask reconoce
# el https real y los enlaces de los códigos QR salen con la dirección pública correcta.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.secret_key = os.environ.get("SECRET_KEY", "clave-local-gamehub-cambiar-en-produccion")
# Cada archivo puede pesar hasta 5 MB; se deja margen para los datos multipart.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "false").lower() == "true"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=14)


# Fechas y horas
# MongoDB guarda todas las fechas en UTC. El servidor NO sabe en qué zona horaria está cada persona,
# así que envía la fecha en UTC (con la "Z") y el navegador de cada dispositivo la convierte a su
# hora local (static/js/fechas.js), igual que WhatsApp o Facebook.
def iso_utc(valor):
    if not isinstance(valor, datetime):
        return ""
    if valor.tzinfo is not None:
        valor = valor.astimezone(timezone.utc).replace(tzinfo=None)
    return valor.isoformat(timespec="milliseconds") + "Z"


@app.template_filter("fecha_local")
def fecha_local(valor, formato="inteligente"):
    # Uso en plantillas: {{ publicacion.fecha|fecha_local }}  o  {{ fecha|fecha_local('fecha') }}
    if not isinstance(valor, datetime):
        return ""
    respaldo = valor.strftime("%d/%m/%Y %H:%M") + " UTC"  # solo se ve si el navegador no ejecuta JavaScript
    return Markup('<time class="gh-fecha" datetime="{}" data-formato="{}">{}</time>').format(iso_utc(valor), formato, respaldo)



# OAuth de Google y verificación por correo son opcionales: requieren credenciales propias.
try:
    from authlib.integrations.flask_client import OAuth
    oauth = OAuth(app)
    google = oauth.register(
        name="google",
        client_id=os.environ.get("GOOGLE_CLIENT_ID"),
        client_secret=os.environ.get("GOOGLE_CLIENT_SECRET"),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"}
    ) if os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET") else None
except ImportError:
    oauth = None
    google = None

GOOGLE_AUTH_READY = google is not None
MAIL_READY = bool(os.environ.get("MAIL_SERVER") and os.environ.get("MAIL_USERNAME") and os.environ.get("MAIL_PASSWORD"))
email_serializer = URLSafeTimedSerializer(app.secret_key)


def enviar_verificacion_correo(correo):
    token = email_serializer.dumps(correo, salt="gamehub-email-verification")
    enlace = url_for("verificar_correo", token=token, _external=True)
    mensaje = EmailMessage()
    mensaje["Subject"] = "Verifica tu correo de GAMEHUB"
    mensaje["From"] = os.environ.get("MAIL_FROM", os.environ.get("MAIL_USERNAME"))
    mensaje["To"] = correo
    mensaje.set_content(f"Confirma tu correo para activar tu cuenta de GAMEHUB: {enlace}\n\nEl enlace vence en una hora.")
    servidor = os.environ.get("MAIL_SERVER")
    puerto = int(os.environ.get("MAIL_PORT", "587"))
    with smtplib.SMTP(servidor, puerto, timeout=15) as smtp:
        if os.environ.get("MAIL_USE_TLS", "true").lower() == "true":
            smtp.starttls()
        smtp.login(os.environ.get("MAIL_USERNAME"), os.environ.get("MAIL_PASSWORD"))
        smtp.send_message(mensaje)


@app.errorhandler(413)
def archivo_demasiado_grande(_error):
    mensaje = "El archivo supera el límite máximo de 5 MB."
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify(ok=False, message=mensaje), 413
    flash(mensaje, "error")
    return redirect(request.referrer or url_for("inicio"))

MONGO_URI = os.environ.get("MONGO_URI")
MONGO_DB = os.environ.get("MONGO_DB", "gamehub_db")

if not MONGO_URI:
    raise RuntimeError("Falta configurar MONGO_URI en el archivo .env")

cliente = MongoClient(MONGO_URI, serverSelectionTimeoutMS=10000)
base_datos = cliente[MONGO_DB]
videojuegos = base_datos["videojuegos"]
usuarios = base_datos["usuarios"]
publicaciones = base_datos["publicaciones"]
productos_tienda = base_datos["productos_tienda"]
reservas = base_datos["reservas"]
compras = base_datos["compras"]
solicitudes_amistad = base_datos["solicitudes_amistad"]
notificaciones = base_datos["notificaciones"]
grupos = base_datos["grupos"]
publicaciones_grupo = base_datos["publicaciones_grupo"]
llamadas = base_datos["llamadas"]
senales_llamada = base_datos["senales_llamada"]
configuracion_sitio = base_datos["configuracion_sitio"]
intentos_login = base_datos["intentos_login"]

# SmartPass 360: capa agregada, no cambia las rutas existentes.
from smartpass import init_smartpass
init_smartpass(app, base_datos)

ESTADOS = ["Disponible", "En desarrollo"]

# Datos temporales para mostrar portadas y fichas de juegos.
JUEGOS_DEMO = {
    "Minecraft": {"imagen": "https://cdn.cloudflare.steamstatic.com/steam/apps/1672970/header.jpg", "descripcion": "Explora mundos, construye y sobrevive usando tu creatividad.", "plataformas": "PC, consolas y móviles", "desarrollador": "Mojang Studios", "lanzamiento": "2011", "modos": "Un jugador y multijugador", "requisitos": "Consultar la edición y plataforma elegida."},
    "VALORANT": {"imagen": "https://images.igdb.com/igdb/image/upload/t_cover_big/co2mvt.jpg", "descripcion": "Shooter táctico por equipos con agentes y habilidades únicas.", "plataformas": "PC", "desarrollador": "Riot Games", "lanzamiento": "2020", "modos": "Multijugador competitivo", "requisitos": "Windows; consulta los requisitos oficiales."},
    "Elden Ring": {"imagen": "https://cdn.cloudflare.steamstatic.com/steam/apps/1245620/header.jpg", "descripcion": "Aventura de rol y acción en un mundo de fantasía oscura.", "plataformas": "PC, PlayStation y Xbox", "desarrollador": "FromSoftware", "lanzamiento": "2022", "modos": "Un jugador y cooperativo", "requisitos": "Consulta los requisitos oficiales para PC."},
    "Stardew Valley": {"imagen": "https://cdn.cloudflare.steamstatic.com/steam/apps/413150/header.jpg", "descripcion": "Administra una granja, conoce personajes y explora cuevas.", "plataformas": "PC, consolas y móviles", "desarrollador": "ConcernedApe", "lanzamiento": "2016", "modos": "Un jugador y cooperativo", "requisitos": "Requisitos bajos en PC."},
    "Rocket League": {"imagen": "https://cdn.cloudflare.steamstatic.com/steam/apps/252950/header.jpg", "descripcion": "Partidos de fútbol con coches propulsados por cohetes.", "plataformas": "PC y consolas", "desarrollador": "Psyonix", "lanzamiento": "2015", "modos": "Un jugador y multijugador", "requisitos": "Consulta la ficha oficial de tu plataforma."},
    "Cyberpunk 2077": {"imagen": "https://cdn.cloudflare.steamstatic.com/steam/apps/1091500/header.jpg", "descripcion": "RPG de mundo abierto ambientado en Night City.", "plataformas": "PC, PlayStation y Xbox", "desarrollador": "CD PROJEKT RED", "lanzamiento": "2020", "modos": "Un jugador", "requisitos": "Requiere PC de gama media o superior."},
    "Hades II": {"imagen": "https://cdn.cloudflare.steamstatic.com/steam/apps/1145350/header.jpg", "descripcion": "Combate roguelike mitológico en una aventura de acción.", "plataformas": "PC y consolas compatibles", "desarrollador": "Supergiant Games", "lanzamiento": "2024 (acceso anticipado)", "modos": "Un jugador", "requisitos": "Consulta los requisitos oficiales."},
    "The Legend of Zelda: Tears of the Kingdom": {"imagen": "https://images.igdb.com/igdb/image/upload/t_cover_big/co5vmg.jpg", "descripcion": "Explora Hyrule y resuelve desafíos con nuevas habilidades.", "plataformas": "Nintendo Switch", "desarrollador": "Nintendo", "lanzamiento": "2023", "modos": "Un jugador", "requisitos": "No aplica a PC; exclusivo de Nintendo Switch."},
    "Hollow Knight: Silksong": {"imagen": "https://cdn.cloudflare.steamstatic.com/steam/apps/1030300/header.jpg", "descripcion": "Aventura de acción y exploración en un reino desconocido.", "plataformas": "PC y consolas compatibles", "desarrollador": "Team Cherry", "lanzamiento": "2025", "modos": "Un jugador", "requisitos": "Consulta los requisitos oficiales."},
    "Fortnite": {"imagen": "https://images.igdb.com/igdb/image/upload/t_cover_big/co6g3s.jpg", "descripcion": "Juego de acción con modos competitivos, construcción y eventos.", "plataformas": "PC, consolas y móviles compatibles", "desarrollador": "Epic Games", "lanzamiento": "2017", "modos": "Multijugador", "requisitos": "Consulta los requisitos oficiales."},
    "Grand Theft Auto V": {"imagen": "https://cdn.cloudflare.steamstatic.com/steam/apps/271590/header.jpg", "descripcion": "Aventura de mundo abierto en Los Santos.", "plataformas": "PC, PlayStation y Xbox", "desarrollador": "Rockstar North", "lanzamiento": "2013", "modos": "Un jugador y GTA Online", "requisitos": "Consulta los requisitos oficiales de la edición."},
    "Roblox": {"imagen": "https://images.igdb.com/igdb/image/upload/t_cover_big/co8v5k.jpg", "descripcion": "Plataforma con experiencias creadas por su comunidad.", "plataformas": "PC, consolas y móviles compatibles", "desarrollador": "Roblox Corporation", "lanzamiento": "2006", "modos": "Experiencias multijugador", "requisitos": "Consulta los requisitos oficiales."}
}
CATEGORIAS = ["Acción", "Aventura", "Shooter", "RPG", "Estrategia", "Deportes", "Simulación", "Indie", "Otro"]


def es_amigo(usuario, otro_id):
    return bool(usuario and str(otro_id) in [str(x) for x in usuario.get("amigos", [])])


def crear_notificacion(receptor_id, tipo, titulo, texto, enlace, emisor_id=None):
    if not receptor_id or (emisor_id and str(receptor_id) == str(emisor_id)):
        return
    notificaciones.insert_one({
        "receptor_id": str(receptor_id),
        "emisor_id": str(emisor_id) if emisor_id else None,
        "tipo": tipo,
        "titulo": titulo[:90],
        "texto": texto[:220],
        "enlace": enlace,
        "leida": False,
        "fecha": datetime.utcnow()
    })


def clave_conversacion(usuario_id, otro_id):
    return "_".join(sorted([str(usuario_id), str(otro_id)]))


def puede_chatear(usuario, otro):
    return bool(usuario and otro and es_amigo(usuario, otro["_id"]) and es_amigo(otro, usuario["_id"]))


def usuario_en_linea(persona):
    preferencias = persona.get("preferencias", {})
    if preferencias.get("mostrar_estado_online", True) is False:
        return False
    ultima = persona.get("ultima_conexion")
    return bool(ultima and isinstance(ultima, datetime) and ultima >= datetime.utcnow() - timedelta(minutes=2))


def url_plataforma_valida(valor):
    valor = (valor or "").strip()
    return valor if valor.startswith(("https://", "http://")) and len(valor) <= 250 else ""


def usuario_actual():
    if "usuario_id" not in session:
        return None
    try:
        cuenta = usuarios.find_one({"_id": ObjectId(session["usuario_id"])}, {"password": 0})
        if not cuenta:
            return None
        version = int(cuenta.get("version_sesion", 0))
        if int(session.get("version_sesion", 0)) != version:
            session.clear()
            return None
        return cuenta
    except Exception:
        return None


def login_requerido(funcion):
    @wraps(funcion)
    def revisar(*args, **kwargs):
        if not usuario_actual():
            flash("Inicia sesión para continuar.", "info")
            return redirect(url_for("login"))
        return funcion(*args, **kwargs)
    return revisar


def admin_requerido(funcion):
    @wraps(funcion)
    def revisar(*args, **kwargs):
        usuario = usuario_actual()
        if not usuario or usuario.get("rol") != "admin":
            abort(403)
        return funcion(*args, **kwargs)
    return revisar


def guardar_adjunto(archivo, tamano_maximo=MAX_UPLOAD_BYTES):
    """Valida un archivo y lo prepara para guardarlo en MongoDB."""
    if not archivo or not archivo.filename:
        return None

    nombre = secure_filename(archivo.filename)
    extension = os.path.splitext(nombre)[1].lower()

    # Tipos de archivos permitidos para publicaciones y comentarios.
    tipos_permitidos = {
        # Imágenes
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",

        # Documentos
        ".pdf": "application/pdf",
        ".doc": "application/msword",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
        ".ppt": "application/vnd.ms-powerpoint",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",

        # Audio y video
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".ogg": "audio/ogg",
        ".wav": "audio/wav",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime"
    }

    if extension not in tipos_permitidos:
        raise ValueError(
            "Tipo de archivo no permitido. Usa imágenes, documentos, MP3 o videos MP4, WEBM y MOV."
        )

    # Lee el tamaño permitido más un byte para detectar archivos grandes.
    contenido = archivo.read(tamano_maximo + 1)

    if not contenido:
        raise ValueError("El archivo está vacío.")

    if len(contenido) > tamano_maximo:
        raise ValueError(f"El archivo no puede pesar más de {max(1, tamano_maximo // (1024 * 1024))} MB.")

    mime = tipos_permitidos[extension]

    # Convierte el archivo a Base64 para guardarlo en MongoDB.
    return {
        "nombre": nombre,
        "tipo": mime,
        "datos": "data:" + mime + ";base64," + base64.b64encode(contenido).decode("ascii")
    }


def datos_videojuego(formulario):
    nombre = formulario.get("nombre", "").strip()
    categoria = formulario.get("categoria", "").strip()
    estado = formulario.get("estado", "").strip()
    if not nombre or not categoria or not estado:
        raise ValueError("Completa todos los campos.")
    if len(nombre) > 100:
        raise ValueError("El nombre debe tener máximo 100 caracteres.")
    if categoria not in CATEGORIAS or estado not in ESTADOS:
        raise ValueError("Selecciona una categoría y un estado válidos.")
    return {"nombre": nombre, "categoria": categoria, "estado": estado}


@app.context_processor
def datos_globales():
    cuenta = usuario_actual()
    pendientes = notificaciones.count_documents({"receptor_id": str(cuenta["_id"]), "leida": False}) if cuenta else 0
    sitio = configuracion_sitio.find_one({"_id": "global"}) or {}
    return {
        "usuario": cuenta,
        "categorias": CATEGORIAS,
        "estados": ESTADOS,
        "notificaciones_pendientes": pendientes,
        "intro_gamehub": sitio.get("intro_video"),
        "google_auth_ready": GOOGLE_AUTH_READY
    }


# Inicio y catálogo de videojuegos
@app.route("/")
def inicio():
    if not usuario_actual():
        return redirect(url_for("login"))
    if videojuegos.count_documents({}) == 0:
        videojuegos.insert_many([
            {"nombre": "Minecraft", "categoria": "Aventura", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "VALORANT", "categoria": "Shooter", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "Elden Ring", "categoria": "RPG", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "Stardew Valley", "categoria": "Simulación", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "Hollow Knight: Silksong", "categoria": "Aventura", "estado": "En desarrollo", "creado": datetime.utcnow()},
            {"nombre": "Rocket League", "categoria": "Deportes", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "The Legend of Zelda: Tears of the Kingdom", "categoria": "Aventura", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "Cyberpunk 2077", "categoria": "RPG", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "Hades II", "categoria": "Acción", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "Fortnite", "categoria": "Shooter", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "Grand Theft Auto V", "categoria": "Acción", "estado": "Disponible", "creado": datetime.utcnow()},
            {"nombre": "Roblox", "categoria": "Aventura", "estado": "Disponible", "creado": datetime.utcnow()},
        ])
    termino = request.args.get("q", "").strip()
    categoria = request.args.get("categoria", "").strip()
    filtros = {}
    if termino:
        filtros["nombre"] = {"$regex": termino, "$options": "i"}
    if categoria in CATEGORIAS:
        filtros["categoria"] = categoria
    lista = list(videojuegos.find(filtros).sort("nombre", 1).limit(100))
    recientes = list(publicaciones.find({"visibilidad": "Público"}).sort("fecha", DESCENDING).limit(4))
    return render_template("home.html", videojuegos=lista, termino=termino, categoria=categoria, publicaciones=recientes, juegos_demo=JUEGOS_DEMO)


# Registro e inicio de sesión
@app.route("/login", methods=["GET", "POST"])
def login():
    # Comprueba los datos cuando se envía el formulario
    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()
        password = request.form.get("password", "")

        ip_hash = hashlib.sha256((request.remote_addr or "desconocida").encode("utf-8")).hexdigest()
        clave_intento = hashlib.sha256((correo + ip_hash + app.secret_key).encode("utf-8")).hexdigest()
        estado_intento = intentos_login.find_one({"_id": clave_intento}) or {"cantidad": 0}
        if estado_intento.get("bloqueado_hasta") and estado_intento["bloqueado_hasta"] > datetime.utcnow():
            flash("Demasiados intentos. Espera unos minutos antes de volver a intentarlo.", "error")
            return render_template("login.html"), 429

        cuenta = usuarios.find_one({"correo": correo})
        if cuenta and check_password_hash(cuenta["password"], password):
            if MAIL_READY and not cuenta.get("correo_verificado", False):
                try:
                    enviar_verificacion_correo(correo)
                    flash("Tu cuenta aún no está verificada. Te enviamos otro enlace de activación.", "error")
                except (OSError, smtplib.SMTPException):
                    flash("Tu cuenta aún no está verificada y el correo no pudo enviarse. Revisa la configuración SMTP.", "error")
                return render_template("login.html"), 403
            intentos_login.delete_one({"_id": clave_intento})
            session.clear()
            session.permanent = True
            session["usuario_id"] = str(cuenta["_id"])
            session["version_sesion"] = int(cuenta.get("version_sesion", 0))
            usuarios.update_one({"_id": cuenta["_id"]}, {"$set": {"ultima_conexion": datetime.utcnow()}})

            # Muestra un mensaje si el inicio de sesión fue correcto
            flash("Sesión iniciada correctamente.", "success")

            return redirect(url_for("inicio"))

        # Limita intentos fallidos para proteger las cuentas.
        cantidad = int(estado_intento.get("cantidad", 0)) + 1
        datos_intento = {"cantidad": cantidad, "actualizado": datetime.utcnow()}
        if cantidad >= 8:
            datos_intento["bloqueado_hasta"] = datetime.utcnow() + timedelta(minutes=15)
            datos_intento["cantidad"] = 0
        intentos_login.update_one({"_id": clave_intento}, {"$set": datos_intento}, upsert=True)
        flash("Correo o contraseña incorrectos. Inténtalo de nuevo.", "error")

    # Muestra la página de inicio de sesión
    return render_template("login.html")


@app.route("/registro", methods=["GET", "POST"])
def registro():
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        password = request.form.get("password", "")
        if not nombre or not correo or len(password) < 8:
            flash("Completa los campos. La contraseña debe tener al menos 8 caracteres.", "error")
        elif usuarios.find_one({"correo": correo}):
            flash("Ese correo ya está registrado.", "error")
        else:
            usuarios.insert_one({
                "nombre": nombre,
                "correo": correo,
                "password": generate_password_hash(password),
                "rol": "usuario",
                "favoritos": [],
                "puntos": 0,
                "logros": [],
                "banner": "",
                "amigos": [],
                "privacidad_perfil": "Público",
                "preferencias": {"modo_visual": "normal", "modo_rtx": "auto", "animaciones": "si", "mostrar_estado_online": True},
                "enlaces_plataformas": {},
                "guardados": [],
                "correo_verificado": not MAIL_READY,
                "fecha": datetime.utcnow()
            })
            if MAIL_READY:
                try:
                    enviar_verificacion_correo(correo)
                    flash("Cuenta creada. Revisa tu correo para activar el acceso.", "success")
                except (OSError, smtplib.SMTPException):
                    flash("La cuenta se creó, pero no se pudo enviar el correo. Revisa la configuración SMTP y vuelve a iniciar sesión para reenviar el enlace.", "error")
            else:
                flash("Cuenta creada. Ya puedes iniciar sesión. La verificación por correo se activa al configurar SMTP.", "success")
            return redirect(url_for("login"))
    return render_template("registro.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Sesión cerrada.", "info")
    return redirect(url_for("inicio"))


@app.route("/verificar-correo/<token>")
def verificar_correo(token):
    try:
        correo = email_serializer.loads(token, salt="gamehub-email-verification", max_age=3600)
    except SignatureExpired:
        flash("El enlace de verificación venció. Solicita uno nuevo.", "error")
        return redirect(url_for("login"))
    except BadSignature:
        abort(404)
    resultado = usuarios.update_one({"correo": correo}, {"$set": {"correo_verificado": True}})
    flash("Tu correo quedó verificado. Ya puedes iniciar sesión." if resultado.matched_count else "No encontramos esa cuenta.", "success" if resultado.matched_count else "error")
    return redirect(url_for("login"))


@app.route("/login/google")
def login_google():
    if not GOOGLE_AUTH_READY:
        abort(404)
    return google.authorize_redirect(url_for("login_google_callback", _external=True))


@app.route("/login/google/callback")
def login_google_callback():
    if not GOOGLE_AUTH_READY:
        abort(404)
    try:
        token = google.authorize_access_token()
        perfil_google = google.userinfo()
    except Exception:
        flash("No se pudo completar el acceso con Google.", "error")
        return redirect(url_for("login"))
    correo = str(perfil_google.get("email", "")).lower().strip()
    google_id = str(perfil_google.get("sub", ""))
    if not correo or not google_id or not perfil_google.get("email_verified"):
        flash("Google no confirmó una dirección de correo válida.", "error")
        return redirect(url_for("login"))
    cuenta = usuarios.find_one({"correo": correo})
    if cuenta and cuenta.get("google_id") not in [None, google_id]:
        abort(403)
    if not cuenta:
        nuevo = {"nombre": (perfil_google.get("name") or correo.split("@")[0])[:30], "correo": correo, "password": generate_password_hash(secrets.token_urlsafe(32)), "rol": "usuario", "favoritos": [], "puntos": 0, "logros": [], "banner": "", "amigos": [], "privacidad_perfil": "Público", "preferencias": {"modo_visual": "normal", "modo_rtx": "auto", "animaciones": "si", "mostrar_estado_online": True}, "enlaces_plataformas": {}, "guardados": [], "correo_verificado": True, "google_id": google_id, "fecha": datetime.utcnow()}
        creado = usuarios.insert_one(nuevo)
        cuenta = usuarios.find_one({"_id": creado.inserted_id})
    else:
        usuarios.update_one({"_id": cuenta["_id"]}, {"$set": {"google_id": google_id, "correo_verificado": True}})
    session.clear()
    session.permanent = True
    session["usuario_id"] = str(cuenta["_id"])
    session["version_sesion"] = int(cuenta.get("version_sesion", 0))
    usuarios.update_one({"_id": cuenta["_id"]}, {"$set": {"ultima_conexion": datetime.utcnow()}})
    return redirect(url_for("inicio"))


# CRUD del catálogo, solo para administrador
@app.route("/juegos/nuevo", methods=["GET", "POST"])
@admin_requerido
def nuevo_videojuego():
    if request.method == "POST":
        try:
            datos = datos_videojuego(request.form)
            datos["creado"] = datetime.utcnow()
            videojuegos.insert_one(datos)
            flash("Videojuego agregado.", "success")
            return redirect(url_for("inicio"))
        except ValueError as error:
            flash(str(error), "error")
    return render_template("juego_form.html", titulo="Agregar videojuego", juego={})


@app.route("/juegos/<id>/editar", methods=["GET", "POST"])
@admin_requerido
def editar_videojuego(id):
    if not ObjectId.is_valid(id):
        abort(404)
    juego = videojuegos.find_one({"_id": ObjectId(id)})
    if not juego:
        abort(404)
    if request.method == "POST":
        try:
            datos = datos_videojuego(request.form)
            videojuegos.update_one({"_id": juego["_id"]}, {"$set": datos})
            flash("Videojuego actualizado.", "success")
            return redirect(url_for("inicio"))
        except ValueError as error:
            flash(str(error), "error")
    return render_template("juego_form.html", titulo="Editar videojuego", juego=juego)


@app.route("/juegos/<id>/eliminar", methods=["POST"])
@admin_requerido
def eliminar_videojuego(id):
    if not ObjectId.is_valid(id):
        abort(404)
    videojuegos.delete_one({"_id": ObjectId(id)})
    flash("Videojuego eliminado.", "success")
    return redirect(url_for("inicio"))


@app.route("/juegos/<id>/favorito", methods=["POST"])
@login_requerido
def favorito(id):
    if not ObjectId.is_valid(id):
        abort(404)
    juego = videojuegos.find_one({"_id": ObjectId(id)})
    if not juego:
        abort(404)
    usuario = usuario_actual()
    juego_id = str(juego["_id"])
    if juego_id in usuario.get("favoritos", []):
        usuarios.update_one({"_id": usuario["_id"]}, {"$pull": {"favoritos": juego_id}})
    else:
        usuarios.update_one({"_id": usuario["_id"]}, {"$addToSet": {"favoritos": juego_id}})
    return redirect(request.referrer or url_for("inicio"))


# Publicaciones, comentarios y reacciones de la comunidad
@app.route("/comunidad", methods=["GET", "POST"])
def comunidad():
    if request.method == "POST":
        if not usuario_actual():
            return redirect(url_for("login"))
        texto = request.form.get("contenido", "").strip()
        visibilidad = request.form.get("visibilidad", "Público")
        try:
            adjunto = guardar_adjunto(request.files.get("adjunto"))
            if (texto or adjunto) and len(texto) <= 1000 and visibilidad in ["Público", "Privado"]:
                autor = usuario_actual()
                publicaciones.insert_one({
                    "usuario_id": str(autor["_id"]),
                    "autor": autor["nombre"],
                    "contenido": texto,
                    "adjunto": adjunto,
                    "visibilidad": visibilidad,
                    "likes": [],
                    "comentarios": [],
                    "fecha": datetime.utcnow()
                })
                flash("Publicación creada.", "success")
            else:
                flash("Escribe una publicación o adjunta un archivo. El texto admite hasta 1000 caracteres.", "error")
        except ValueError as error:
            flash(str(error), "error")
        return redirect(url_for("comunidad"))
    usuario = usuario_actual()
    filtro = {"visibilidad": "Público"}
    if usuario:
        filtro = {"$or": [{"visibilidad": "Público"}, {"usuario_id": str(usuario["_id"])}]}
    lista = list(publicaciones.find(filtro).sort("fecha", DESCENDING).limit(50))
    return render_template("comunidad.html", publicaciones=lista)


@app.route("/publicaciones/<id>/comentarios", methods=["POST"])
@login_requerido
def comentar(id):
    if not ObjectId.is_valid(id):
        abort(404)
    post = publicaciones.find_one({"_id": ObjectId(id)})
    if not post:
        abort(404)
    texto = request.form.get("contenido", "").strip()
    comentario_padre = request.form.get("comentario_padre", "").strip()
    try:
        adjunto = guardar_adjunto(request.files.get("adjunto"))
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("comunidad") + "#post-" + id)
    if not texto and not adjunto:
        flash("Escribe un comentario o adjunta un archivo.", "error")
        return redirect(url_for("comunidad") + "#post-" + id)
    if len(texto) > 600:
        flash("El comentario debe tener máximo 600 caracteres.", "error")
        return redirect(url_for("comunidad") + "#post-" + id)
    autor = usuario_actual()
    nuevo = {"id": str(ObjectId()), "usuario_id": str(autor["_id"]), "autor": autor["nombre"], "contenido": texto, "adjunto": adjunto, "fecha": datetime.utcnow(), "respuestas": []}
    if comentario_padre:
        publicaciones.update_one({"_id": post["_id"], "comentarios.id": comentario_padre}, {"$push": {"comentarios.$.respuestas": nuevo}})
    else:
        publicaciones.update_one({"_id": post["_id"]}, {"$push": {"comentarios": nuevo}})
    crear_notificacion(post.get("usuario_id"), "comentario", "Nueva respuesta" if comentario_padre else "Nuevo comentario", f"{autor.get('nombre', 'Un jugador')} comentó en tu publicación.", url_for("comunidad") + "#post-" + id, str(autor["_id"]))
    flash("Respuesta agregada." if comentario_padre else "Comentario agregado.", "success")
    return redirect(url_for("comunidad") + "#post-" + id)


@app.route("/publicaciones/<id>/editar", methods=["GET", "POST"])
@login_requerido
def editar_publicacion(id):
    if not ObjectId.is_valid(id):
        abort(404)
    post = publicaciones.find_one({"_id": ObjectId(id)})
    usuario = usuario_actual()
    if not post:
        abort(404)
    if post.get("usuario_id") != str(usuario["_id"]):
        abort(403)
    if request.method == "POST":
        texto = request.form.get("contenido", "").strip()
        visibilidad = request.form.get("visibilidad", "Público")
        try:
            archivo_nuevo = request.files.get("adjunto")
            adjunto = guardar_adjunto(archivo_nuevo) if archivo_nuevo and archivo_nuevo.filename else post.get("adjunto")
            if not texto and not adjunto:
                raise ValueError("La publicación necesita texto o un archivo.")
            if len(texto) > 1000 or visibilidad not in ["Público", "Privado"]:
                raise ValueError("Revisa el texto y la visibilidad de la publicación.")
            publicaciones.update_one({"_id": post["_id"]}, {"$set": {"contenido": texto, "adjunto": adjunto, "visibilidad": visibilidad, "editada": datetime.utcnow()}})
            flash("Publicación actualizada.", "success")
            return redirect(url_for("comunidad") + "#post-" + id)
        except ValueError as error:
            flash(str(error), "error")
    return render_template("editar_publicacion.html", post=post)


@app.route("/publicaciones/<id>/eliminar", methods=["POST"])
@login_requerido
def eliminar_publicacion(id):
    if not ObjectId.is_valid(id):
        abort(404)
    post = publicaciones.find_one({"_id": ObjectId(id)})
    if not post:
        abort(404)
    usuario = usuario_actual()
    if post.get("usuario_id") != str(usuario["_id"]):
        abort(403)
    publicaciones.delete_one({"_id": post["_id"]})
    flash("Publicación eliminada.", "success")
    return redirect(url_for("comunidad"))


@app.route("/publicaciones/<post_id>/comentarios/<comentario_id>/editar", methods=["GET", "POST"])
@login_requerido
def editar_comentario(post_id, comentario_id):
    if not ObjectId.is_valid(post_id):
        abort(404)
    post = publicaciones.find_one({"_id": ObjectId(post_id)})
    if not post:
        abort(404)
    usuario = usuario_actual()
    comentario = next((c for c in post.get("comentarios", []) if c.get("id") == comentario_id), None)
    if not comentario:
        abort(404)
    if comentario.get("usuario_id") != str(usuario["_id"]):
        abort(403)
    if request.method == "POST":
        texto = request.form.get("contenido", "").strip()
        if not texto or len(texto) > 600:
            flash("El comentario debe tener entre 1 y 600 caracteres.", "error")
        else:
            publicaciones.update_one({"_id": post["_id"], "comentarios.id": comentario_id}, {"$set": {"comentarios.$.contenido": texto, "comentarios.$.editada": datetime.utcnow()}})
            flash("Comentario actualizado.", "success")
            return redirect(url_for("comunidad") + "#post-" + post_id)
    return render_template("editar_comentario.html", post=post, comentario=comentario)


@app.route("/publicaciones/<post_id>/comentarios/<comentario_id>/eliminar", methods=["POST"])
@login_requerido
def eliminar_comentario(post_id, comentario_id):
    if not ObjectId.is_valid(post_id):
        abort(404)
    post = publicaciones.find_one({"_id": ObjectId(post_id)})
    if not post:
        abort(404)
    usuario = usuario_actual()
    comentario = next((c for c in post.get("comentarios", []) if c.get("id") == comentario_id), None)
    if not comentario:
        abort(404)
    if comentario.get("usuario_id") != str(usuario["_id"]):
        abort(403)
    publicaciones.update_one({"_id": post["_id"]}, {"$pull": {"comentarios": {"id": comentario_id}}})
    flash("Comentario eliminado.", "success")
    return redirect(url_for("comunidad") + "#post-" + post_id)


@app.route("/publicaciones/<id>/like", methods=["POST"])
@login_requerido
def dar_like(id):
    if not ObjectId.is_valid(id):
        abort(404)
    post = publicaciones.find_one({"_id": ObjectId(id)})
    if not post:
        abort(404)
    uid = str(usuario_actual()["_id"])
    if uid in post.get("likes", []):
        publicaciones.update_one({"_id": post["_id"]}, {"$pull": {"likes": uid}})
    else:
        publicaciones.update_one({"_id": post["_id"]}, {"$addToSet": {"likes": uid}})
        crear_notificacion(post.get("usuario_id"), "reaccion", "Nueva reacción", f"{usuario_actual().get('nombre', 'Un jugador')} reaccionó a tu publicación.", url_for("comunidad") + "#post-" + id, uid)
    return redirect(request.referrer or url_for("comunidad"))


# Tienda de demostración, reservas temporales y carrito
DURACION_RESERVA_MINUTOS = 5


def id_visitante_reservas():
    # Cada navegador mantiene su propio folio de reservas en la sesión.
    if not session.get("reserva_id"):
        import uuid
        session["reserva_id"] = uuid.uuid4().hex
    return session["reserva_id"]


def preparar_productos_tienda():
    # Agrega stock inicial a los productos antiguos que todavía no tienen inventario.
    productos_tienda.update_many(
        {"stock": {"$exists": False}},
        {"$set": {"stock": 5, "reservadas": 0}}
    )
    productos_tienda.update_many(
        {"reservadas": {"$exists": False}},
        {"$set": {"reservadas": 0}}
    )


def liberar_reservas_vencidas():
    # Libera reservas expiradas y devuelve sus unidades al inventario disponible.
    ahora = datetime.utcnow()
    vencidas = list(reservas.find({"estado": "activa", "vence_en": {"$lte": ahora}}))
    for reserva in vencidas:
        resultado = reservas.update_one(
            {"_id": reserva["_id"], "estado": "activa", "vence_en": {"$lte": ahora}},
            {"$set": {"estado": "vencida", "finalizada_en": ahora}}
        )
        if resultado.modified_count:
            productos_tienda.update_one(
                {"_id": reserva["recurso_id"]},
                {"$inc": {"reservadas": -int(reserva.get("cantidad", 1))}}
            )


def reservas_visitante_actuales():
    # Solo muestra reservas activas del navegador que está usando la página.
    ahora = datetime.utcnow()
    activas = list(reservas.find({
        "reserva_id": id_visitante_reservas(),
        "estado": "activa",
        "vence_en": {"$gt": ahora}
    }).sort("creada_en", -1))
    for reserva in activas:
        # El tiempo restante lo calcula el SERVIDOR. Así el contador no depende de la hora
        # (ni de la zona horaria) de la computadora o del teléfono del visitante.
        faltan = (reserva["vence_en"] - ahora).total_seconds()
        reserva["segundos_restantes"] = max(1, math.ceil(faltan))
        asegurar_codigo_reserva(reserva)
        reserva["enlace_publico"] = enlace_publico_reserva(reserva["codigo"])
        reserva["enlace_qr"] = enlace_qr(reserva["enlace_publico"], 220)
    return activas


# Códigos QR de los productos de la tienda
# Cada producto tiene un _id en MongoDB. Con ese _id se forma una dirección pública (/ficha/<id>),
# el QR guarda esa dirección y, al escanearlo, Flask consulta MongoDB y muestra los datos actuales.
UMBRAL_ULTIMAS_UNIDADES = 2
MAX_PRODUCTOS_POR_USUARIO = 50
CATEGORIAS_TIENDA = ["Accesorios", "Audio", "Consolas", "Videojuegos", "Periféricos", "Coleccionables", "Otro"]


def enlace_publico_producto(producto_id):
    # Si defines APP_BASE_URL (por ejemplo https://tu-app.onrender.com) se usa esa dirección.
    ruta = url_for("ficha_producto", producto_id=str(producto_id))
    base_configurada = os.environ.get("APP_BASE_URL", "").strip().rstrip("/")
    if base_configurada:
        return f"{base_configurada}{ruta}"
    return url_for("ficha_producto", producto_id=str(producto_id), _external=True)


def asegurar_codigo_reserva(reserva):
    # Las reservas creadas antes de esta función no tienen código; se les asigna uno al verlas.
    if not reserva.get("codigo"):
        reserva["codigo"] = secrets.token_urlsafe(12)
        reservas.update_one(
            {"_id": reserva["_id"], "codigo": {"$exists": False}},
            {"$set": {"codigo": reserva["codigo"]}}
        )
        # Si otra petición se adelantó, se usa el código que quedó guardado.
        guardada = reservas.find_one({"_id": reserva["_id"]}, {"codigo": 1})
        reserva["codigo"] = guardada["codigo"]
    return reserva["codigo"]


def enlace_publico_reserva(codigo):
    ruta = url_for("ver_reserva", codigo=codigo)
    base_configurada = os.environ.get("APP_BASE_URL", "").strip().rstrip("/")
    if base_configurada:
        return f"{base_configurada}{ruta}"
    return url_for("ver_reserva", codigo=codigo, _external=True)


def enlace_qr(destino, tamano=260):
    # La imagen del QR la genera api.qrserver.com (necesita Internet), igual que en la guía.
    destino_codificado = quote(destino, safe="")
    return (
        "https://api.qrserver.com/v1/create-qr-code/"
        f"?size={tamano}x{tamano}&margin=12&data={destino_codificado}"
    )


def disponibilidad_producto(producto):
    # Unidades que realmente se pueden reservar ahora y estado que se muestra al público.
    disponibles = max(0, int(producto.get("stock", 0)) - int(producto.get("reservadas", 0)))
    if disponibles == 0:
        estado = "Agotado"
    elif disponibles <= UMBRAL_ULTIMAS_UNIDADES:
        estado = "Últimas unidades"
    else:
        estado = "Disponible"
    return disponibles, estado


def puede_gestionar_producto(usuario, producto):
    # Solo quien publicó el producto o un administrador puede editarlo o eliminarlo.
    if not usuario:
        return False
    if usuario.get("rol") == "admin":
        return True
    return bool(producto.get("vendedor_id")) and producto["vendedor_id"] == str(usuario["_id"])


def producto_gestionable_o_error(producto_id):
    """Devuelve (usuario, producto) o aborta con 404/403."""
    if not ObjectId.is_valid(producto_id):
        abort(404)
    producto = productos_tienda.find_one({"_id": ObjectId(producto_id), "activo": True})
    if not producto:
        abort(404)
    usuario = usuario_actual()
    if not puede_gestionar_producto(usuario, producto):
        abort(403)
    return usuario, producto


@app.route("/tienda", methods=["GET"])
def tienda():
    if productos_tienda.count_documents({}) == 0:
        productos_tienda.insert_many([
            {"nombre": "Mouse gamer", "descripcion": "Mouse para juegos", "precio": 249.00, "categoria": "Accesorios", "activo": True, "stock": 5, "reservadas": 0},
            {"nombre": "Alfombrilla gamer", "descripcion": "Superficie para mouse", "precio": 159.00, "categoria": "Accesorios", "activo": True, "stock": 5, "reservadas": 0},
            {"nombre": "Audífonos gamer", "descripcion": "Audífonos para jugar", "precio": 499.00, "categoria": "Audio", "activo": True, "stock": 5, "reservadas": 0},
        ])
    preparar_productos_tienda()
    liberar_reservas_vencidas()
    productos = list(productos_tienda.find({"activo": True}).sort("nombre", 1))
    actual = usuario_actual()
    for producto in productos:
        # Cada producto (los de demostración y los que publiquen los usuarios) recibe su QR.
        producto["enlace_publico"] = enlace_publico_producto(producto["_id"])
        producto["enlace_qr"] = enlace_qr(producto["enlace_publico"])
        producto["puede_gestionar"] = puede_gestionar_producto(actual, producto)
    mis_reservas = reservas_visitante_actuales()
    productos_reservados = {str(r["recurso_id"]): r for r in mis_reservas}
    return render_template(
        "tienda.html",
        productos=productos,
        productos_reservados=productos_reservados,
        nuevo_id=request.args.get("nuevo", ""),
    )


@app.route("/ficha/<producto_id>")
def ficha_producto(producto_id):
    # Página pública a la que lleva el QR. No requiere iniciar sesión y siempre lee MongoDB.
    if not ObjectId.is_valid(producto_id):
        abort(404)
    preparar_productos_tienda()
    liberar_reservas_vencidas()
    producto = productos_tienda.find_one({"_id": ObjectId(producto_id), "activo": True})
    if not producto:
        abort(404)
    disponibles, estado = disponibilidad_producto(producto)
    enlace = enlace_publico_producto(producto["_id"])
    return render_template(
        "ficha_producto.html",
        producto=producto,
        disponibles=disponibles,
        estado=estado,
        enlace_publico=enlace,
        enlace_qr=enlace_qr(enlace, 220),
        puede_gestionar=puede_gestionar_producto(usuario_actual(), producto),
    )


@app.route("/reserva/<codigo>")
def ver_reserva(codigo):
    # Página pública a la que lleva el QR de una reserva. Se entra con el código secreto de la reserva
    # (no con el _id), así nadie puede adivinar reservas ajenas. Siempre lee MongoDB.
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", codigo):
        abort(404)
    liberar_reservas_vencidas()
    reserva = reservas.find_one({"codigo": codigo})
    if not reserva:
        abort(404)
    producto = productos_tienda.find_one({"_id": reserva.get("recurso_id")}) or {}
    titular = None
    if reserva.get("usuario_id") and ObjectId.is_valid(reserva["usuario_id"]):
        titular = usuarios.find_one({"_id": ObjectId(reserva["usuario_id"])}, {"nombre": 1})
    cantidad = max(1, int(reserva.get("cantidad", 1)))
    precio = float(producto.get("precio", 0) or 0)
    estado = reserva.get("estado", "activa")
    etiquetas = {
        "activa": "Reserva activa",
        "confirmada": "Reserva confirmada",
        "vencida": "Reserva vencida",
        "cancelada": "Reserva cancelada",
    }
    segundos = 0
    if estado == "activa" and reserva.get("vence_en"):
        segundos = max(0, math.ceil((reserva["vence_en"] - datetime.utcnow()).total_seconds()))
    enlace = enlace_publico_reserva(codigo)
    return render_template(
        "reserva_qr.html",
        reserva=reserva,
        estado=estado,
        estado_texto=etiquetas.get(estado, estado.capitalize()),
        producto=producto,
        producto_nombre=reserva.get("producto_nombre") or producto.get("nombre", "Producto"),
        categoria=producto.get("categoria", ""),
        precio=precio,
        cantidad=cantidad,
        total=precio * cantidad,
        titular_nombre=(titular or {}).get("nombre", "Usuario de GAMEHUB"),
        segundos_restantes=segundos,
        folio=str(reserva["_id"])[-8:].upper(),
        enlace_publico=enlace,
        enlace_qr=enlace_qr(enlace, 220),
    )


def leer_datos_producto(formulario, stock_minimo=1):
    """Valida el formulario de producto. Devuelve (datos, error)."""
    nombre = " ".join(formulario.get("nombre", "").split())
    descripcion = formulario.get("descripcion", "").strip()
    categoria = " ".join(formulario.get("categoria", "").split())
    precio_texto = formulario.get("precio", "").strip().replace(",", ".")
    stock_texto = formulario.get("stock", "").strip()

    if not all((nombre, descripcion, categoria, precio_texto, stock_texto)):
        return None, "Completa todos los campos del producto."
    if len(nombre) > 80:
        return None, "El nombre puede tener máximo 80 caracteres."
    if len(descripcion) > 500:
        return None, "La descripción puede tener máximo 500 caracteres."
    if len(categoria) > 40:
        return None, "La categoría puede tener máximo 40 caracteres."
    try:
        precio = Decimal(precio_texto)
    except InvalidOperation:
        return None, "Escribe un precio válido, por ejemplo 249.90."
    if not precio.is_finite() or precio <= 0 or precio > Decimal("999999.99"):
        return None, "El precio debe ser mayor que 0 y no pasar de 999,999.99 MXN."
    if not stock_texto.isdigit():
        return None, "Las unidades disponibles deben ser un número entero."
    stock = int(stock_texto)
    if stock < stock_minimo or stock > 9999:
        return None, f"Las unidades disponibles deben estar entre {stock_minimo} y 9,999."
    return {
        "nombre": nombre,
        "descripcion": descripcion,
        "categoria": categoria,
        "precio": float(round(precio, 2)),
        "stock": stock,
    }, None


@app.route("/tienda/nuevo", methods=["GET", "POST"])
@login_requerido
def nuevo_producto():
    usuario = usuario_actual()
    categorias = list(dict.fromkeys(
        CATEGORIAS_TIENDA + [c for c in productos_tienda.distinct("categoria", {"activo": True}) if c]
    ))
    datos_form = request.form if request.method == "POST" else {}
    if request.method == "POST":
        datos, error = leer_datos_producto(request.form)
        if not error and productos_tienda.count_documents({"vendedor_id": str(usuario["_id"]), "activo": True}) >= MAX_PRODUCTOS_POR_USUARIO:
            error = f"Alcanzaste el máximo de {MAX_PRODUCTOS_POR_USUARIO} productos publicados."
        if error:
            flash(error, "error")
            return render_template("producto_form.html", categorias_tienda=categorias, form=datos_form), 400
        ahora = datetime.utcnow()
        resultado = productos_tienda.insert_one({
            **datos,
            "activo": True,
            "reservadas": 0,
            "vendedor_id": str(usuario["_id"]),
            "vendedor_nombre": usuario.get("nombre", ""),
            "creado_en": ahora,
            "actualizado": ahora,
        })
        flash("Producto publicado. Su código QR ya está disponible.", "success")
        nuevo_id = str(resultado.inserted_id)
        return redirect(url_for("tienda", nuevo=nuevo_id) + f"#producto-{nuevo_id}")
    return render_template("producto_form.html", categorias_tienda=categorias, form=datos_form)


@app.route("/tienda/<producto_id>/editar", methods=["GET", "POST"])
@login_requerido
def editar_producto(producto_id):
    _usuario, producto = producto_gestionable_o_error(producto_id)
    liberar_reservas_vencidas()
    producto = productos_tienda.find_one({"_id": producto["_id"]})  # datos al día tras liberar reservas
    reservadas = max(0, int(producto.get("reservadas", 0)))
    categorias = list(dict.fromkeys(
        CATEGORIAS_TIENDA + [c for c in productos_tienda.distinct("categoria", {"activo": True}) if c]
    ))
    if request.method == "POST":
        datos, error = leer_datos_producto(request.form, stock_minimo=0)
        if not error and datos["stock"] < reservadas:
            error = f"Ahora mismo hay {reservadas} unidad(es) reservada(s); no puedes dejar menos unidades que esas."
        if error:
            flash(error, "error")
            return render_template("producto_form.html", categorias_tienda=categorias, form=request.form,
                                   modo="editar", producto=producto, reservadas=reservadas), 400
        productos_tienda.update_one(
            {"_id": producto["_id"], "activo": True},
            {"$set": {**datos, "actualizado": datetime.utcnow()}}
        )
        flash("Producto actualizado. Su QR sigue siendo el mismo y la ficha ya muestra los datos nuevos.", "success")
        return redirect(url_for("tienda") + f"#producto-{producto['_id']}")
    form = {
        "nombre": producto.get("nombre", ""),
        "descripcion": producto.get("descripcion", ""),
        "categoria": producto.get("categoria", ""),
        "precio": "%.2f" % float(producto.get("precio", 0)),
        "stock": producto.get("stock", 0),
    }
    return render_template("producto_form.html", categorias_tienda=categorias, form=form,
                           modo="editar", producto=producto, reservadas=reservadas)


@app.route("/tienda/<producto_id>/eliminar", methods=["POST"])
@login_requerido
def eliminar_producto(producto_id):
    _usuario, producto = producto_gestionable_o_error(producto_id)
    ahora = datetime.utcnow()
    # Se cancelan las reservas activas para que nadie pueda confirmar la compra de un producto eliminado.
    reservas.update_many(
        {"recurso_id": producto["_id"], "estado": "activa"},
        {"$set": {"estado": "cancelada", "finalizada_en": ahora}}
    )
    # El producto se oculta (activo=False) en lugar de borrar el documento, para conservar el historial
    # de compras. Desaparece de la tienda y del carrito, y su código QR deja de abrir la ficha.
    productos_tienda.update_one(
        {"_id": producto["_id"]},
        {"$set": {"activo": False, "reservadas": 0, "eliminado_en": ahora, "actualizado": ahora}}
    )
    flash(f"Producto «{producto.get('nombre', '')}» eliminado. Su código QR ya no funciona.", "success")
    return redirect(url_for("tienda"))


@app.route("/reservas/crear/<id>", methods=["POST"])
@login_requerido
def crear_reserva(id):
    if not ObjectId.is_valid(id):
        abort(404)
    preparar_productos_tienda()
    liberar_reservas_vencidas()
    visitante = id_visitante_reservas()
    producto_id = ObjectId(id)
    existente = reservas.find_one({"reserva_id": visitante, "recurso_id": producto_id, "estado": "activa"})
    if existente and existente.get("vence_en", datetime.min) > datetime.utcnow():
        flash("Ya tienes una reserva activa para este producto.", "info")
        return redirect(url_for("tienda"))

    ahora = datetime.utcnow()
    vence = ahora + timedelta(minutes=DURACION_RESERVA_MINUTOS)
    # Solo reserva si hay stock disponible. La condición se evalúa de forma atómica en MongoDB.
    try:
        # La reserva y el stock se guardan juntos para evitar inconsistencias.
        with cliente.start_session() as mongo_session:
            with mongo_session.start_transaction():
                producto = productos_tienda.find_one_and_update(
                    {"_id": producto_id, "activo": True, "$expr": {"$gt": ["$stock", {"$ifNull": ["$reservadas", 0]}]}},
                    {"$inc": {"reservadas": 1}},
                    return_document=True,
                    session=mongo_session
                )
                if not producto:
                    flash("No hay unidades disponibles de este producto. Otro usuario pudo reservar la última.", "error")
                    return redirect(url_for("tienda"))
                reservas.insert_one({
                    "reserva_id": visitante,
                    "recurso_id": producto_id,
                    "producto_nombre": producto["nombre"],
                    "cantidad": 1,
                    "estado": "activa",
                    "creada_en": ahora,
                    "vence_en": vence,
                    "usuario_id": session.get("usuario_id"),
                    "codigo": secrets.token_urlsafe(12)  # va dentro del QR de la reserva
                }, session=mongo_session)
    except PyMongoError:
        flash("No se pudo crear la reserva. Intenta nuevamente.", "error")
        return redirect(url_for("tienda"))
    flash(f"Producto reservado durante {DURACION_RESERVA_MINUTOS} minutos.", "success")
    return redirect(url_for("tienda"))


@app.route("/reservas/cancelar/<id>", methods=["POST"])
@login_requerido
def cancelar_reserva(id):
    if not ObjectId.is_valid(id):
        abort(404)
    reserva = reservas.find_one({"_id": ObjectId(id), "reserva_id": id_visitante_reservas(), "estado": "activa"})
    if not reserva:
        flash("La reserva ya no está activa.", "info")
        return redirect(url_for("tienda"))
    ahora = datetime.utcnow()
    try:
        with cliente.start_session() as mongo_session:
            with mongo_session.start_transaction():
                resultado = reservas.update_one(
                    {"_id": reserva["_id"], "estado": "activa"},
                    {"$set": {"estado": "cancelada", "finalizada_en": ahora}},
                    session=mongo_session
                )
                if resultado.modified_count:
                    productos_tienda.update_one(
                        {"_id": reserva["recurso_id"]},
                        {"$inc": {"reservadas": -int(reserva.get("cantidad", 1))}},
                        session=mongo_session
                    )
        if resultado.modified_count:
            flash("Reserva cancelada. La unidad volvió a estar disponible.", "success")
    except PyMongoError:
        flash("No se pudo cancelar la reserva. Intenta de nuevo.", "error")
    return redirect(url_for("tienda"))


@app.route("/reservas/confirmar/<id>", methods=["POST"])
@login_requerido
def confirmar_reserva(id):
    if not ObjectId.is_valid(id):
        abort(404)
    liberar_reservas_vencidas()
    reserva = reservas.find_one({"_id": ObjectId(id), "reserva_id": id_visitante_reservas(), "estado": "activa", "vence_en": {"$gt": datetime.utcnow()}})
    if not reserva:
        flash("La reserva venció o ya no está disponible. Intenta reservar otra vez.", "error")
        return redirect(url_for("tienda"))

    ahora = datetime.utcnow()
    try:
        with cliente.start_session() as mongo_session:
            with mongo_session.start_transaction():
                resultado = reservas.update_one(
                    {"_id": reserva["_id"], "estado": "activa", "vence_en": {"$gt": ahora}},
                    {"$set": {"estado": "confirmada", "confirmada_en": ahora}},
                    session=mongo_session
                )
                if not resultado.modified_count:
                    flash("La reserva ya fue utilizada o venció.", "error")
                    return redirect(url_for("tienda"))
                producto = productos_tienda.find_one_and_update(
                    {"_id": reserva["recurso_id"], "reservadas": {"$gte": 1}, "stock": {"$gte": 1}},
                    {"$inc": {"stock": -1, "reservadas": -1}},
                    return_document=True,
                    session=mongo_session
                )
                if not producto:
                    raise ValueError("El inventario ya no está disponible")
                compras.insert_one({
                    "usuario_id": session.get("usuario_id"),
                    "producto_id": producto["_id"],
                    "producto_nombre": producto["nombre"],
                    "cantidad": 1,
                    "precio": producto["precio"],
                    "tipo": "compra_demo",
                    "estado": "confirmada",
                    "creada_en": ahora,
                    "reserva_codigo": reserva.get("codigo"),
                    "reserva_id": reserva["_id"]
                }, session=mongo_session)
    except ValueError:
        flash("No se pudo confirmar: el inventario cambió. Revisa la tienda.", "error")
        return redirect(url_for("tienda"))
    except PyMongoError:
        flash("No se pudo confirmar la reserva. Intenta de nuevo.", "error")
        return redirect(url_for("tienda"))
    flash("Reserva confirmada. Se registró una compra de demostración; no se realizó ningún cobro.", "success")
    return redirect(url_for("tienda"))


@app.route("/compras")
@login_requerido
def mis_compras():
    # Cada compra se guarda como un registro independiente para conservar su historial.
    lista_compras = list(compras.find(
        {"usuario_id": session["usuario_id"]}
    ).sort("creada_en", -1).limit(100))
    for compra in lista_compras:
        if compra.get("reserva_codigo"):
            compra["reserva_enlace"] = enlace_publico_reserva(compra["reserva_codigo"])
            compra["reserva_qr"] = enlace_qr(compra["reserva_enlace"], 200)
    return render_template("mis_compras.html", compras=lista_compras)


@app.route("/compras/cancelar/<compra_id>", methods=["POST"])
@login_requerido
def cancelar_compra(compra_id):
    if not ObjectId.is_valid(compra_id):
        abort(404)

    ahora = datetime.utcnow()
    compra = compras.find_one_and_update(
        {
            "_id": ObjectId(compra_id),
            "usuario_id": session["usuario_id"],
            "$or": [{"estado": {"$in": ["activa", "confirmada"]}}, {"estado": {"$exists": False}}]
        },
        {"$set": {"estado": "cancelada", "cancelada_en": ahora}},
        return_document=False
    )
    if not compra:
        flash("Esta compra ya fue cancelada o no se puede cancelar.", "error")
        return redirect(url_for("mis_compras"))

    # Al cancelar una compra de demostración, la unidad vuelve al inventario.
    productos_tienda.update_one(
        {"_id": compra.get("producto_id")},
        {"$inc": {"stock": int(compra.get("cantidad", 1))}}
    )
    if compra.get("reserva_id"):
        reservas.update_one(
            {"_id": compra["reserva_id"], "estado": "confirmada"},
            {"$set": {"estado": "cancelada", "finalizada_en": ahora}}
        )
    flash("Compra cancelada. El producto volvió al inventario disponible.", "success")
    return redirect(url_for("mis_compras"))


@app.route("/carrito")
@login_requerido
def carrito():
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    elementos = []
    total = 0
    for item in usuario.get("carrito", []):
        if ObjectId.is_valid(item.get("producto_id", "")):
            producto = productos_tienda.find_one({"_id": ObjectId(item["producto_id"]), "activo": True})
            if producto:
                cantidad = max(1, min(int(item.get("cantidad", 1)), 99))
                subtotal = producto["precio"] * cantidad
                elementos.append({"producto": producto, "cantidad": cantidad, "subtotal": subtotal})
                total += subtotal
    return render_template("carrito.html", elementos=elementos, total=total)


@app.route("/carrito/agregar/<id>", methods=["POST"])
@login_requerido
def agregar_carrito(id):
    if not ObjectId.is_valid(id):
        abort(404)
    producto = productos_tienda.find_one({"_id": ObjectId(id), "activo": True})
    if not producto:
        abort(404)
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    carrito_usuario = usuario.get("carrito", [])
    item = next((x for x in carrito_usuario if x.get("producto_id") == id), None)
    if item:
        usuarios.update_one({"_id": usuario["_id"], "carrito.producto_id": id}, {"$inc": {"carrito.$.cantidad": 1}})
    else:
        usuarios.update_one({"_id": usuario["_id"]}, {"$push": {"carrito": {"producto_id": id, "cantidad": 1}}})
    flash("Producto agregado al carrito.", "success")
    return redirect(request.referrer or url_for("tienda"))


@app.route("/carrito/actualizar/<id>", methods=["POST"])
@login_requerido
def actualizar_carrito(id):
    cantidad = request.form.get("cantidad", "1")
    if not ObjectId.is_valid(id) or not cantidad.isdigit():
        abort(400)
    cantidad = int(cantidad)
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])} )
    if cantidad <= 0:
        usuarios.update_one({"_id": usuario["_id"]}, {"$pull": {"carrito": {"producto_id": id}}})
        flash("Producto quitado del carrito.", "success")
    else:
        usuarios.update_one({"_id": usuario["_id"], "carrito.producto_id": id}, {"$set": {"carrito.$.cantidad": min(cantidad, 99)}})
        flash("Cantidad actualizada.", "success")
    return redirect(url_for("carrito"))


@app.route("/carrito/vaciar", methods=["POST"])
@login_requerido
def vaciar_carrito():
    usuarios.update_one({"_id": ObjectId(session["usuario_id"])}, {"$set": {"carrito": []}})
    flash("Carrito vaciado.", "success")
    return redirect(url_for("carrito"))


@app.route("/carrito/confirmar", methods=["POST"])
@login_requerido
def confirmar_compra():
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    if not usuario.get("carrito"):
        flash("Tu carrito está vacío.", "error")
        return redirect(url_for("carrito"))
    # La tienda es una demostración: registra la compra, pero no procesa pagos.
    ahora = datetime.utcnow()
    elementos = []
    inventario_actualizado = []
    for item in usuario.get("carrito", []):
        producto_id = item.get("producto_id", "")
        if not ObjectId.is_valid(producto_id):
            continue
        cantidad = max(1, min(int(item.get("cantidad", 1)), 99))
        producto = productos_tienda.find_one_and_update(
            {"_id": ObjectId(producto_id), "activo": True, "stock": {"$gte": cantidad}},
            {"$inc": {"stock": -cantidad}},
            return_document=True
        )
        if not producto:
            # Si un producto falla, se revierte el inventario descontado de los anteriores.
            for id_producto, unidades in inventario_actualizado:
                productos_tienda.update_one({"_id": id_producto}, {"$inc": {"stock": unidades}})
            flash("No hay suficiente inventario para completar tu compra. Revisa el carrito.", "error")
            return redirect(url_for("carrito"))
        inventario_actualizado.append((producto["_id"], cantidad))
        elementos.append({
            "usuario_id": str(usuario["_id"]),
            "producto_id": producto["_id"],
            "producto_nombre": producto.get("nombre", "Producto"),
            "cantidad": cantidad,
            "precio": producto.get("precio", 0),
            "tipo": "compra_demo",
            "estado": "activa",
            "creada_en": ahora
        })

    if elementos:
        compras.insert_many(elementos)
    usuarios.update_one({"_id": usuario["_id"]}, {"$set": {"carrito": []}})
    flash("Compra de demostración completada. No se realizó ningún cobro. Puedes consultarla o cancelarla en Mis compras.", "success")
    return redirect(url_for("mis_compras"))


# Perfil editable y preferencias de privacidad
@app.route("/perfil", methods=["GET", "POST"])
@login_requerido
def perfil():
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        privacidad = request.form.get("privacidad_perfil", "Público")
        descripcion = request.form.get("descripcion", "").strip()[:250]
        cambios = {}
        if not nombre or len(nombre) > 30:
            flash("El nombre debe tener entre 1 y 30 caracteres.", "error")
            return redirect(url_for("perfil"))
        if privacidad not in ["Público", "Privado", "Amigos"]:
            privacidad = "Público"
        imagen = request.files.get("foto_perfil")
        if imagen and imagen.filename:
            try:
                adjunto = guardar_adjunto(imagen)
                if not adjunto or not adjunto["tipo"].startswith("image/"):
                    raise ValueError("La foto de perfil debe ser una imagen.")
                cambios["foto_perfil"] = adjunto["datos"]
            except ValueError as error:
                flash(str(error), "error")
                return redirect(url_for("perfil"))
        enlaces = {
            "steam": url_plataforma_valida(request.form.get("steam")),
            "playstation": url_plataforma_valida(request.form.get("playstation")),
            "xbox": url_plataforma_valida(request.form.get("xbox")),
            "discord": url_plataforma_valida(request.form.get("discord")),
            "twitch": url_plataforma_valida(request.form.get("twitch")),
            "nintendo": url_plataforma_valida(request.form.get("nintendo"))
        }
        cambios.update({"nombre": nombre, "descripcion": descripcion, "privacidad_perfil": privacidad, "enlaces_plataformas": enlaces})
        portada = request.files.get("portada_perfil")
        if portada and portada.filename:
            try:
                adjunto_portada = guardar_adjunto(portada)
                if not adjunto_portada or not adjunto_portada["tipo"].startswith("image/"):
                    raise ValueError("La portada debe ser una imagen.")
                cambios["portada_perfil"] = adjunto_portada["datos"]
            except ValueError as error:
                flash(str(error), "error")
                return redirect(url_for("perfil"))
        usuarios.update_one({"_id": usuario["_id"]}, {"$set": cambios})
        flash("Perfil actualizado.", "success")
        return redirect(url_for("perfil"))
    usuario = usuarios.find_one({"_id": usuario["_id"]})
    favoritos = []
    for juego_id in usuario.get("favoritos", []):
        if ObjectId.is_valid(juego_id):
            juego = videojuegos.find_one({"_id": ObjectId(juego_id)})
            if juego:
                favoritos.append(juego)
    return render_template("perfil.html", cuenta=usuario, favoritos=favoritos, juegos_demo=JUEGOS_DEMO)


# Mostrar la ficha completa de un videojuego
# Ficha con información adicional del videojuego
@app.route("/juegos/<id>")
@login_requerido
def detalle_videojuego(id):
    if not ObjectId.is_valid(id):
        abort(404)
    juego = videojuegos.find_one({"_id": ObjectId(id)})
    if not juego:
        abort(404)
    detalle = JUEGOS_DEMO.get(juego.get("nombre"), {})
    return render_template("detalle_juego.html", juego=juego, detalle=detalle)


# Ver logros y canjear banners de demostración
# Puntos, logros y banners canjeables
@app.route("/logros", methods=["GET", "POST"])
@login_requerido
def logros():
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    recompensas = [{"id": "banner-neon", "nombre": "Banner Neón", "precio": 50, "valor": "neon"}, {"id": "banner-pixel", "nombre": "Banner Pixel", "precio": 100, "valor": "pixel"}, {"id": "banner-cyber", "nombre": "Banner Cyber", "precio": 150, "valor": "cyber"}]
    if request.method == "POST":
        accion = request.form.get("accion", "")
        if accion == "reclamar":
            logros_usuario = usuario.get("logros", [])
            if "primer-paso" not in logros_usuario:
                usuarios.update_one({"_id": usuario["_id"]}, {"$inc": {"puntos": 25}, "$addToSet": {"logros": "primer-paso"}})
                flash("Logro desbloqueado: Primer paso (+25 puntos).", "success")
            else:
                flash("Ese logro ya fue reclamado.", "info")
        elif accion.startswith("canjear:"):
            premio = next((r for r in recompensas if r["id"] == accion.split(":", 1)[1]), None)
            if premio and usuario.get("puntos", 0) >= premio["precio"]:
                usuarios.update_one({"_id": usuario["_id"]}, {"$inc": {"puntos": -premio["precio"]}, "$set": {"banner": premio["valor"]}})
                flash("Banner canjeado y equipado en tu perfil.", "success")
            else:
                flash("No tienes suficientes puntos para ese banner.", "error")
        return redirect(url_for("logros"))
    usuario = usuarios.find_one({"_id": usuario["_id"]})
    return render_template("logros.html", cuenta=usuario, recompensas=recompensas)



# Descubrir se integra dentro de Amigos para mantener la navegación en un solo lugar.
@app.route("/descubrir")
@login_requerido
def descubrir():
    return redirect(url_for("amigos", vista="sugerencias"))


@app.route("/usuarios/<usuario_id>")
@login_requerido
def perfil_publico(usuario_id):
    if not ObjectId.is_valid(usuario_id):
        abort(404)
    persona = usuarios.find_one({"_id": ObjectId(usuario_id)}, {"password": 0})
    if not persona:
        abort(404)
    actual = usuario_actual()
    actual_id = str(actual["_id"])
    persona_id = str(persona["_id"])
    es_amigo = persona_id in actual.get("amigos", [])
    privacidad = persona.get("privacidad_perfil", "Público")
    if privacidad == "Privado" or (privacidad == "Amigos" and not es_amigo and actual_id != persona_id):
        abort(403)
    solicitud_enviada = solicitudes_amistad.find_one({"emisor_id": actual_id, "receptor_id": persona_id, "estado": "pendiente"})
    solicitud_recibida = solicitudes_amistad.find_one({"emisor_id": persona_id, "receptor_id": actual_id, "estado": "pendiente"})
    posts = list(publicaciones.find({"usuario_id": persona_id, "visibilidad": "Público"}).sort("fecha", DESCENDING).limit(20))
    return render_template(
        "perfil_publico.html",
        persona=persona,
        publicaciones=posts,
        es_amigo=es_amigo,
        solicitud_enviada=bool(solicitud_enviada),
        solicitud_recibida=bool(solicitud_recibida),
        en_linea=usuario_en_linea(persona)
    )


# Preferencias personales, fondos y música de cada cuenta.
@app.route("/configuracion", methods=["GET", "POST"])
@login_requerido
def configuracion():
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    preferencias = usuario.get("preferencias", {})

    if request.method == "POST":
        accion = request.form.get("accion", "guardar_visual")
        if accion == "guardar_visual":
            modo_rtx = request.form.get("modo_rtx", "auto")
            modo_visual = request.form.get("modo_visual", "normal")
            animaciones = request.form.get("animaciones", "si")
            intensidad = request.form.get("intensidad", "normal")
            acento = request.form.get("acento", "cyan")
            if modo_rtx not in ["auto", "on", "off"]:
                modo_rtx = "auto"
            if modo_visual not in ["normal", "inmersivo", "rendimiento", "personalizado"]:
                modo_visual = "normal"
            if animaciones not in ["si", "no"]:
                animaciones = "si"
            if intensidad not in ["suave", "normal", "intensa"]:
                intensidad = "normal"
            if acento not in ["cyan", "violeta", "verde", "rojo"]:
                acento = "cyan"

            cambios = {
                "preferencias.modo_rtx": modo_rtx,
                "preferencias.modo_visual": modo_visual,
                "preferencias.animaciones": animaciones,
                "preferencias.intensidad": intensidad,
                "preferencias.acento": acento,
                "preferencias.efectos.particulas": request.form.get("particulas") == "on",
                "preferencias.efectos.parallax": request.form.get("parallax") == "on",
                "preferencias.efectos.brillo": request.form.get("brillo") == "on",
                "preferencias.efectos.ripple": request.form.get("ripple") == "on",
                "preferencias.efectos.cursor": request.form.get("cursor_gamer") == "on",
                "preferencias.musica_activa": request.form.get("musica_activa") == "on",
                "preferencias.mostrar_estado_online": request.form.get("mostrar_estado_online") == "on",
                "preferencias.confirmaciones_lectura": request.form.get("confirmaciones_lectura") == "on"
            }
            volumen = request.form.get("volumen_musica", "35")
            cambios["preferencias.volumen_musica"] = max(0, min(int(volumen), 100)) if volumen.isdigit() else 35
            usuarios.update_one({"_id": usuario["_id"]}, {"$set": cambios})
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify(ok=True, message="Preferencias guardadas automáticamente.")
            flash("Tus preferencias se guardaron correctamente.", "success")

        elif accion == "subir_fondo":
            archivo = request.files.get("fondo_personalizado")
            try:
                adjunto = guardar_adjunto(archivo)
                if not adjunto or not (adjunto["tipo"].startswith("image/") or adjunto["tipo"].startswith("video/")):
                    raise ValueError("El fondo debe ser una imagen o un video compatible.")
                usuarios.update_one({"_id": usuario["_id"]}, {"$set": {"preferencias.fondo_personalizado": adjunto}})
                flash("Tu fondo personalizado se guardó correctamente.", "success")
            except ValueError as error:
                flash(str(error), "error")

        elif accion == "restaurar_fondo":
            usuarios.update_one({"_id": usuario["_id"]}, {"$unset": {"preferencias.fondo_personalizado": ""}})
            flash("Se restauró el fondo predeterminado de GAMEHUB.", "success")

        elif accion == "subir_musica":
            archivo = request.files.get("musica_personalizada")
            try:
                adjunto = guardar_adjunto(archivo)
                if not adjunto or adjunto["tipo"] != "audio/mpeg":
                    raise ValueError("Selecciona un archivo MP3.")
                usuarios.update_one({"_id": usuario["_id"]}, {"$set": {
                    "preferencias.musica": adjunto,
                    "preferencias.musica_activa": True
                }})
                flash("Tu música se guardó correctamente.", "success")
            except ValueError as error:
                flash(str(error), "error")

        elif accion == "quitar_musica":
            usuarios.update_one({"_id": usuario["_id"]}, {"$unset": {"preferencias.musica": ""}, "$set": {"preferencias.musica_activa": False}})
            flash("Se quitó la música personalizada.", "success")

        return redirect(url_for("configuracion"))

    usuario = usuarios.find_one({"_id": usuario["_id"]})
    preferencias = usuario.get("preferencias", {})
    return render_template("configuracion.html", preferencias=preferencias)


# Administrar amistades, solicitudes, búsqueda y sugerencias de jugadores.
@app.route("/amigos", methods=["GET", "POST"])
@login_requerido
def amigos():
    actual = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    actual_id = str(actual["_id"])
    vista = request.args.get("vista", "inicio")
    vistas_validas = {"inicio", "solicitudes", "sugerencias", "todos", "buscar"}
    if vista not in vistas_validas:
        vista = "inicio"

    if request.method == "POST":
        accion = request.form.get("accion", "")
        otro_id = request.form.get("usuario_id", "")
        vista_regreso = request.form.get("vista", "inicio")
        if vista_regreso not in vistas_validas:
            vista_regreso = "inicio"

        if not ObjectId.is_valid(otro_id) or otro_id == actual_id:
            flash("No se pudo completar la solicitud.", "error")
            return redirect(url_for("amigos", vista=vista_regreso))

        otro = usuarios.find_one({"_id": ObjectId(otro_id)})
        if not otro:
            flash("Ese usuario ya no existe.", "error")
            return redirect(url_for("amigos", vista=vista_regreso))

        mis_amigos = actual.get("amigos", [])
        if accion == "enviar":
            privacidad = otro.get("privacidad_perfil", "Público")
            if privacidad != "Público" and str(otro_id) not in mis_amigos:
                flash("No puedes enviar una solicitud a este perfil.", "error")
            elif otro_id in mis_amigos:
                flash("Ya son amigos.", "info")
            elif solicitudes_amistad.find_one({"emisor_id": actual_id, "receptor_id": otro_id}):
                flash("Ya enviaste una solicitud a este usuario.", "info")
            elif solicitudes_amistad.find_one({"emisor_id": otro_id, "receptor_id": actual_id}):
                flash("Este usuario ya te envió una solicitud. Puedes aceptarla en Solicitudes.", "info")
            else:
                solicitudes_amistad.insert_one({
                    "emisor_id": actual_id,
                    "receptor_id": otro_id,
                    "estado": "pendiente",
                    "fecha": datetime.utcnow()
                })
                crear_notificacion(otro_id, "amistad", "Nueva solicitud de amistad", f"{actual.get('nombre', 'Un jugador')} quiere conectar contigo.", url_for("amigos", vista="solicitudes"), actual_id)
                flash("Solicitud de amistad enviada.", "success")

        elif accion in ["aceptar", "rechazar"]:
            solicitud_id = request.form.get("solicitud_id", "")
            solicitud = solicitudes_amistad.find_one({"_id": ObjectId(solicitud_id)}) if ObjectId.is_valid(solicitud_id) else None
            if not solicitud or solicitud.get("receptor_id") != actual_id or solicitud.get("emisor_id") != otro_id:
                flash("La solicitud ya no está disponible.", "error")
            elif accion == "aceptar":
                usuarios.update_one({"_id": actual["_id"]}, {"$addToSet": {"amigos": otro_id}})
                usuarios.update_one({"_id": otro["_id"]}, {"$addToSet": {"amigos": actual_id}})
                solicitudes_amistad.delete_one({"_id": solicitud["_id"]})
                crear_notificacion(otro_id, "amistad_aceptada", "Solicitud aceptada", f"{actual.get('nombre', 'Un jugador')} aceptó tu solicitud.", url_for("conversacion", amigo_id=actual_id), actual_id)
                flash("Ahora son amigos.", "success")
            else:
                solicitudes_amistad.delete_one({"_id": solicitud["_id"]})
                flash("Solicitud rechazada.", "info")

        elif accion == "eliminar":
            if otro_id in mis_amigos:
                usuarios.update_one({"_id": actual["_id"]}, {"$pull": {"amigos": otro_id}})
                usuarios.update_one({"_id": otro["_id"]}, {"$pull": {"amigos": actual_id}})
                flash("La persona se eliminó de tu lista de amigos.", "success")
            else:
                flash("Esta persona ya no está en tu lista de amigos.", "info")

        return redirect(url_for("amigos", vista=vista_regreso))

    termino = request.args.get("q", "").strip()[:40]
    if termino:
        vista = "buscar"

    ids_amigos = [str(x) for x in actual.get("amigos", [])]
    ids_amigos_obj = [ObjectId(x) for x in ids_amigos if ObjectId.is_valid(x)]
    solicitudes_recibidas = list(solicitudes_amistad.find({"receptor_id": actual_id, "estado": "pendiente"}).sort("fecha", DESCENDING))
    solicitudes_enviadas = list(solicitudes_amistad.find({"emisor_id": actual_id, "estado": "pendiente"}).sort("fecha", DESCENDING))
    ids_recibidas = [s.get("emisor_id") for s in solicitudes_recibidas]
    ids_enviadas = [s.get("receptor_id") for s in solicitudes_enviadas]

    proyeccion = {"password": 0, "correo": 0}
    lista_amigos = list(usuarios.find({"_id": {"$in": ids_amigos_obj}}, proyeccion).sort("nombre", 1))
    for amigo in lista_amigos:
        amigo_id = str(amigo["_id"])
        amigo["amigos_mutuos"] = len(set(ids_amigos).intersection(amigo.get("amigos", [])))

    for solicitud in solicitudes_recibidas:
        solicitud["emisor"] = usuarios.find_one({"_id": ObjectId(solicitud["emisor_id"])}, proyeccion)
    for solicitud in solicitudes_enviadas:
        solicitud["receptor"] = usuarios.find_one({"_id": ObjectId(solicitud["receptor_id"])}, proyeccion)

    filtro_visible = {"$or": [
        {"privacidad_perfil": "Público"},
        {"privacidad_perfil": {"$exists": False}}
    ]}
    filtro_base = {"_id": {"$ne": actual["_id"]}}
    ids_bloqueados = set(ids_amigos + ids_recibidas + ids_enviadas)

    personas_busqueda = []
    if termino:
        filtro_busqueda = {
            "$and": [
                filtro_base,
                filtro_visible,
                {"nombre": {"$regex": re.escape(termino), "$options": "i"}}
            ]
        }
        personas_busqueda = list(usuarios.find(filtro_busqueda, proyeccion).sort("nombre", 1).limit(30))

    filtro_sugerencias = {
        "$and": [
            filtro_base,
            filtro_visible,
            {"_id": {"$nin": [ObjectId(x) for x in ids_bloqueados if ObjectId.is_valid(x)]}}
        ]
    }
    sugerencias = list(usuarios.find(filtro_sugerencias, proyeccion).sort("fecha", DESCENDING).limit(24))

    for persona in sugerencias + personas_busqueda:
        persona["amigos_mutuos"] = len(set(ids_amigos).intersection(persona.get("amigos", [])))

    return render_template(
        "amigos.html",
        vista=vista,
        termino=termino,
        personas_busqueda=personas_busqueda,
        sugerencias=sugerencias,
        lista_amigos=lista_amigos,
        recibidas=solicitudes_recibidas,
        enviadas=solicitudes_enviadas,
        ids_amigos=ids_amigos,
        ids_solicitudes_enviadas=ids_enviadas,
        ids_solicitudes_recibidas=ids_recibidas
    )


# Lista de amigos de demostración y conversaciones guardadas
# Lista de amigos y acceso a mensajes privados
@app.route("/mensajes", methods=["GET", "POST"])
@login_requerido
def mensajes():
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    if request.method == "POST":
        nombre = request.form.get("amigo", "").strip()
        return redirect(url_for("amigos", q=nombre))
    chats = base_datos["mensajes"]
    amigos = []
    for amigo_id in usuario.get("amigos", []):
        if ObjectId.is_valid(amigo_id):
            amigo = usuarios.find_one({"_id": ObjectId(amigo_id)}, {"password": 0, "correo": 0})
            if amigo:
                clave = clave_conversacion(str(usuario["_id"]), amigo_id)
                ultimo = chats.find_one({"conversacion": clave}, sort=[("fecha", DESCENDING)])
                no_leidos = chats.count_documents({"conversacion": clave, "receptor": str(usuario["_id"]), "leido": False})
                amigo["en_linea"] = usuario_en_linea(amigo)
                amigo["ultimo_mensaje"] = (ultimo or {}).get("contenido") or ((ultimo or {}).get("adjunto") or {}).get("nombre") or "Sin mensajes todavía"
                amigo["ultimo_mensaje_fecha"] = (ultimo or {}).get("fecha")
                amigo["mensajes_no_leidos"] = no_leidos
                amigos.append(amigo)
    amigos.sort(key=lambda persona: persona.get("ultimo_mensaje_fecha") or datetime.min, reverse=True)
    return render_template("mensajes.html", amigos=amigos, cuenta=usuario)

@app.route("/mensajes/<amigo_id>", methods=["GET", "POST"])
@login_requerido
def conversacion(amigo_id):
    if not ObjectId.is_valid(amigo_id):
        abort(404)
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    amigo = usuarios.find_one({"_id": ObjectId(amigo_id)}, {"password": 0})
    if not puede_chatear(usuario, amigo):
        abort(404)
    clave = clave_conversacion(str(usuario["_id"]), amigo_id)
    chats = base_datos["mensajes"]
    if request.method == "POST":
        texto = request.form.get("contenido", "").strip()
        if texto and len(texto) <= 2000:
            chats.insert_one({"conversacion": clave, "emisor": str(usuario["_id"]), "receptor": amigo_id, "contenido": texto, "adjunto": None, "fecha": datetime.utcnow(), "leido": False})
            crear_notificacion(amigo_id, "mensaje", "Nuevo mensaje", f"{usuario.get('nombre', 'Un jugador')} te envió un mensaje.", url_for("conversacion", amigo_id=str(usuario["_id"])), str(usuario["_id"]))
        return redirect(url_for("conversacion", amigo_id=amigo_id))
    historial = list(chats.find({"conversacion": clave}).sort("fecha", 1).limit(200))
    historial_ids = [str(m["_id"]) for m in historial]
    fondo_chat_actual = usuario.get("preferencias", {}).get("fondos_chats", {}).get(amigo_id)
    return render_template("conversacion.html", amigo=amigo, historial=historial, cuenta=usuario, ultimo_mensaje=historial_ids[-1] if historial_ids else "", fondo_chat_actual=fondo_chat_actual, amigo_en_linea=usuario_en_linea(amigo), turn_url=os.environ.get("TURN_URL", ""), turn_username=os.environ.get("TURN_USERNAME", ""), turn_credential=os.environ.get("TURN_CREDENTIAL", ""))


# Seguridad de cuenta: cambio de contraseña y cierre de otras sesiones.
@app.route("/cuenta/seguridad", methods=["POST"])
@login_requerido
def actualizar_seguridad():
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    actual = request.form.get("password_actual", "")
    nueva = request.form.get("password_nueva", "")
    if not check_password_hash(usuario.get("password", ""), actual):
        flash("La contraseña actual no coincide.", "error")
        return redirect(url_for("configuracion"))
    if len(nueva) < 8:
        flash("La nueva contraseña debe tener al menos 8 caracteres.", "error")
        return redirect(url_for("configuracion"))
    usuarios.update_one({"_id": usuario["_id"]}, {"$set": {"password": generate_password_hash(nueva)}, "$inc": {"version_sesion": 1}})
    session.clear()
    flash("Contraseña actualizada. Inicia sesión nuevamente.", "success")
    return redirect(url_for("login"))


@app.route("/cuenta/sesiones/cerrar", methods=["POST"])
@login_requerido
def cerrar_otras_sesiones():
    usuario_id = ObjectId(session["usuario_id"])
    usuarios.update_one({"_id": usuario_id}, {"$inc": {"version_sesion": 1}})
    session.clear()
    flash("Se cerraron las sesiones anteriores. Inicia sesión de nuevo.", "success")
    return redirect(url_for("login"))


# Notificaciones, publicaciones guardadas y grupos de la comunidad.
@app.route("/notificaciones")
@login_requerido
def ver_notificaciones():
    uid = str(usuario_actual()["_id"])
    lista = list(notificaciones.find({"receptor_id": uid}).sort("fecha", DESCENDING).limit(100))
    notificaciones.update_many({"receptor_id": uid, "leida": False}, {"$set": {"leida": True}})
    return render_template("notificaciones.html", lista=lista)


@app.route("/api/notificaciones")
@login_requerido
def api_notificaciones():
    uid = str(usuario_actual()["_id"])
    lista = list(notificaciones.find({"receptor_id": uid, "leida": False}).sort("fecha", DESCENDING).limit(8))
    return jsonify({"pendientes": notificaciones.count_documents({"receptor_id": uid, "leida": False}), "items": [{"titulo": n.get("titulo"), "texto": n.get("texto"), "enlace": n.get("enlace"), "fecha": iso_utc(n.get("fecha"))} for n in lista]})


@app.route("/publicaciones/<post_id>/guardar", methods=["POST"])
@login_requerido
def guardar_publicacion(post_id):
    if not ObjectId.is_valid(post_id):
        abort(404)
    post = publicaciones.find_one({"_id": ObjectId(post_id), "visibilidad": "Público"})
    usuario = usuario_actual()
    if not post:
        abort(404)
    guardados = [str(x) for x in usuario.get("guardados", [])]
    if post_id in guardados:
        usuarios.update_one({"_id": usuario["_id"]}, {"$pull": {"guardados": post_id}})
        flash("Publicación quitada de guardados.", "info")
    else:
        usuarios.update_one({"_id": usuario["_id"]}, {"$addToSet": {"guardados": post_id}})
        flash("Publicación guardada.", "success")
    return redirect(request.referrer or url_for("guardados"))


@app.route("/guardados")
@login_requerido
def guardados():
    usuario = usuario_actual()
    ids = [ObjectId(x) for x in usuario.get("guardados", []) if ObjectId.is_valid(str(x))]
    lista = list(publicaciones.find({"_id": {"$in": ids}, "visibilidad": "Público"}).sort("fecha", DESCENDING))
    return render_template("guardados.html", publicaciones=lista)


@app.route("/grupos", methods=["GET", "POST"])
@login_requerido
def lista_grupos():
    usuario = usuario_actual()
    uid = str(usuario["_id"])
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()[:300]
        privacidad = request.form.get("privacidad", "Público")
        tema = request.form.get("tema", "General")
        if not nombre or len(nombre) > 60 or privacidad not in ["Público", "Privado"] or tema not in ["Juego", "Franquicia", "Género", "General"]:
            flash("Revisa el nombre, tema y privacidad del grupo.", "error")
        else:
            existente = grupos.find_one({"nombre_normalizado": nombre.casefold()})
            if existente:
                flash("Ya existe un grupo con ese nombre.", "error")
            else:
                grupos.insert_one({"nombre": nombre, "nombre_normalizado": nombre.casefold(), "descripcion": descripcion, "tema": tema, "privacidad": privacidad, "creador_id": uid, "miembros": [uid], "moderadores": [uid], "fecha": datetime.utcnow()})
                flash("Grupo creado correctamente.", "success")
        return redirect(url_for("lista_grupos"))
    mis_grupos = list(grupos.find({"miembros": uid}).sort("fecha", DESCENDING).limit(50))
    publicos = list(grupos.find({"privacidad": "Público", "miembros": {"$ne": uid}}).sort("fecha", DESCENDING).limit(50))
    return render_template("grupos.html", mis_grupos=mis_grupos, publicos=publicos)


@app.route("/grupos/<grupo_id>", methods=["GET", "POST"])
@login_requerido
def detalle_grupo(grupo_id):
    if not ObjectId.is_valid(grupo_id):
        abort(404)
    grupo = grupos.find_one({"_id": ObjectId(grupo_id)})
    if not grupo:
        abort(404)
    usuario = usuario_actual()
    uid = str(usuario["_id"])
    miembro = uid in grupo.get("miembros", [])
    moderadores = grupo.get("moderadores", [grupo.get("creador_id")])
    es_moderador = uid in moderadores or uid == grupo.get("creador_id")
    es_creador = uid == grupo.get("creador_id")
    if grupo.get("privacidad") == "Privado" and not miembro:
        abort(403)
    if request.method == "POST":
        accion = request.form.get("accion", "")
        if accion == "unirse" and not miembro and grupo.get("privacidad") == "Público":
            grupos.update_one({"_id": grupo["_id"]}, {"$addToSet": {"miembros": uid}})
            flash("Te uniste al grupo.", "success")
        elif accion == "salir" and miembro and not es_creador:
            grupos.update_one({"_id": grupo["_id"]}, {"$pull": {"miembros": uid, "moderadores": uid}})
            flash("Saliste del grupo.", "info")
        elif accion == "publicar" and miembro:
            contenido = request.form.get("contenido", "").strip()[:1200]
            try:
                adjunto = guardar_adjunto(request.files.get("adjunto"))
                if (contenido or adjunto) and len(contenido) <= 1200:
                    publicaciones_grupo.insert_one({"grupo_id": grupo_id, "usuario_id": uid, "autor": usuario.get("nombre", "Jugador"), "contenido": contenido, "adjunto": adjunto, "fecha": datetime.utcnow(), "comentarios": []})
                    flash("Publicación compartida en el grupo.", "success")
                else:
                    flash("Escribe algo o adjunta un archivo.", "error")
            except ValueError as error:
                flash(str(error), "error")
        elif accion == "comentar" and miembro:
            post_id = request.form.get("post_id", "")
            texto = request.form.get("contenido", "").strip()
            post = publicaciones_grupo.find_one({"_id": ObjectId(post_id), "grupo_id": grupo_id}) if ObjectId.is_valid(post_id) else None
            if post and texto and len(texto) <= 500:
                nuevo = {"id": str(ObjectId()), "usuario_id": uid, "autor": usuario.get("nombre", "Jugador"), "contenido": texto, "fecha": datetime.utcnow()}
                publicaciones_grupo.update_one({"_id": post["_id"]}, {"$push": {"comentarios": nuevo}})
                crear_notificacion(post.get("usuario_id"), "grupo", "Comentario en tu grupo", f"{usuario.get('nombre', 'Un jugador')} respondió en una publicación.", url_for("detalle_grupo", grupo_id=grupo_id), uid)
        elif accion == "eliminar_publicacion" and es_moderador:
            post_id = request.form.get("post_id", "")
            if ObjectId.is_valid(post_id):
                publicaciones_grupo.delete_one({"_id": ObjectId(post_id), "grupo_id": grupo_id})
                flash("Publicación eliminada por moderación.", "success")
        elif accion == "cambiar_moderador" and es_creador:
            objetivo = request.form.get("usuario_id", "")
            if objetivo in grupo.get("miembros", []) and objetivo != grupo.get("creador_id"):
                if objetivo in moderadores:
                    grupos.update_one({"_id": grupo["_id"]}, {"$pull": {"moderadores": objetivo}})
                    flash("Se retiraron los permisos de moderación.", "info")
                else:
                    grupos.update_one({"_id": grupo["_id"]}, {"$addToSet": {"moderadores": objetivo}})
                    flash("Se asignaron permisos de moderación.", "success")
        elif accion == "eliminar_grupo" and es_creador:
            publicaciones_grupo.delete_many({"grupo_id": grupo_id})
            grupos.delete_one({"_id": grupo["_id"]})
            flash("El grupo y sus publicaciones fueron eliminados.", "success")
            return redirect(url_for("lista_grupos"))
        return redirect(url_for("detalle_grupo", grupo_id=grupo_id))
    grupo["miembro_count"] = len(grupo.get("miembros", []))
    posts = list(publicaciones_grupo.find({"grupo_id": grupo_id}).sort("fecha", DESCENDING).limit(50)) if miembro or grupo.get("privacidad") == "Público" else []
    ids_miembros = [ObjectId(x) for x in grupo.get("miembros", []) if ObjectId.is_valid(x)]
    miembros_detalle = list(usuarios.find({"_id": {"$in": ids_miembros}}, {"password": 0, "correo": 0}).sort("nombre", 1))
    return render_template("grupo_detalle.html", grupo=grupo, posts=posts, miembro=miembro, es_moderador=es_moderador, es_creador=es_creador, moderadores=moderadores, miembros_detalle=miembros_detalle)


@app.route("/api/presencia/heartbeat", methods=["POST"])
@login_requerido
def presencia_heartbeat():
    usuario = usuario_actual()
    usuarios.update_one({"_id": usuario["_id"]}, {"$set": {"ultima_conexion": datetime.utcnow()}})
    return jsonify(ok=True)


@app.route("/api/presencia/<usuario_id>")
@login_requerido
def api_presencia(usuario_id):
    if not ObjectId.is_valid(usuario_id):
        abort(404)
    actual = usuario_actual()
    persona = usuarios.find_one({"_id": ObjectId(usuario_id)}, {"ultima_conexion": 1, "preferencias.mostrar_estado_online": 1})
    if not persona or not (es_amigo(actual, usuario_id) or str(actual["_id"]) == usuario_id):
        abort(403)
    privacidad_visible = persona.get("preferencias", {}).get("mostrar_estado_online", True) is not False
    ultima = persona.get("ultima_conexion") if privacidad_visible else None
    return jsonify(en_linea=usuario_en_linea(persona), visible=privacidad_visible, ultima_conexion=iso_utc(ultima) if ultima else None)


@app.route("/api/mensajes/<amigo_id>", methods=["GET", "POST"])
@login_requerido
def api_chat(amigo_id):
    if not ObjectId.is_valid(amigo_id):
        abort(404)
    usuario = usuario_actual()
    amigo = usuarios.find_one({"_id": ObjectId(amigo_id)}, {"password": 0})
    if not puede_chatear(usuario, amigo):
        abort(403)
    chats = base_datos["mensajes"]
    clave = clave_conversacion(usuario["_id"], amigo_id)
    if request.method == "POST":
        texto = request.form.get("contenido", "").strip()[:2000]
        archivo = request.files.get("adjunto")
        adjunto = None
        if archivo and archivo.filename:
            try:
                adjunto = guardar_adjunto(archivo)
            except ValueError as error:
                return jsonify(ok=False, message=str(error)), 400
            if request.form.get("nota_voz") == "si" and adjunto and adjunto.get("tipo") == "video/webm":
                adjunto["tipo"] = "audio/webm"
                adjunto["datos"] = adjunto["datos"].replace("data:video/webm;base64,", "data:audio/webm;base64,", 1)
        if not texto and not adjunto:
            return jsonify(ok=False, message="Escribe un mensaje o adjunta un archivo."), 400
        respuesta_a = request.form.get("responder_a", "")
        cita = None
        if ObjectId.is_valid(respuesta_a):
            original = chats.find_one({"_id": ObjectId(respuesta_a), "conversacion": clave})
            if original:
                cita = {"id": respuesta_a, "autor": "Tú" if original.get("emisor") == str(usuario["_id"]) else amigo.get("nombre", "Jugador"), "contenido": (original.get("contenido") or original.get("adjunto", {}).get("nombre", "Archivo adjunto"))[:180]}
        nuevo = {
            "conversacion": clave, "emisor": str(usuario["_id"]), "receptor": amigo_id,
            "contenido": texto, "adjunto": adjunto, "reply_to": cita,
            "fecha": datetime.utcnow(), "leido": False, "entregado": False
        }
        resultado = chats.insert_one(nuevo)
        crear_notificacion(amigo_id, "mensaje", "Nuevo mensaje", f"{usuario.get('nombre', 'Un jugador')} te envió un mensaje.", url_for("conversacion", amigo_id=str(usuario["_id"])), str(usuario["_id"]))
        nuevo["id"] = str(resultado.inserted_id)
        nuevo["fecha"] = iso_utc(nuevo["fecha"])
        nuevo["reply_to"] = cita
        nuevo["estado"] = "pendiente"
        return jsonify(ok=True, mensaje=nuevo), 201

    # Al consultar la conversación, los mensajes entrantes se entregan y se marcan como leídos.
    preferencias = usuario.get("preferencias", {})
    mostrar_lectura = preferencias.get("confirmaciones_lectura", True) is not False
    chats.update_many(
        {"conversacion": clave, "receptor": str(usuario["_id"]), "entregado": {"$ne": True}},
        {"$set": {"entregado": True}}
    )
    chats.update_many(
        {"conversacion": clave, "receptor": str(usuario["_id"]), "leido": False},
        {"$set": {"leido": True, "lectura_visible": mostrar_lectura}}
    )
    # Al estar dentro de esta conversación, se limpian solo sus avisos de mensajes.
    notificaciones.update_many(
        {"receptor_id": str(usuario["_id"]), "tipo": "mensaje", "emisor_id": amigo_id, "leida": False},
        {"$set": {"leida": True}}
    )

    after = request.args.get("after", "")
    consulta = {"conversacion": clave}
    if after and ObjectId.is_valid(after):
        consulta["_id"] = {"$gt": ObjectId(after)}
    lista = list(chats.find(consulta).sort("_id", 1).limit(100))
    serializados = []
    for m in lista:
        estado = "pendiente"
        if m.get("entregado") or m.get("leido"):
            estado = "leido" if m.get("leido") and m.get("lectura_visible", True) else "entregado"
        serializados.append({
            "id": str(m["_id"]), "emisor": m.get("emisor"),
            "contenido": m.get("contenido", ""), "adjunto": m.get("adjunto"),
            "reply_to": m.get("reply_to"), "fecha": iso_utc(m.get("fecha")),
            "estado": estado
        })
    # También devuelve cambios de estado de mensajes enviados anteriormente.
    estados = []
    for m in chats.find({"conversacion": clave, "emisor": str(usuario["_id"])}).sort("_id", -1).limit(100):
        estado = "pendiente"
        if m.get("entregado") or m.get("leido"):
            estado = "leido" if m.get("leido") and m.get("lectura_visible", True) else "entregado"
        estados.append({"id": str(m["_id"]), "estado": estado})
    return jsonify(mensajes=serializados, estados=estados)


@app.route("/api/mensajes/<amigo_id>/fondo", methods=["POST"])
@login_requerido
def fondo_chat(amigo_id):
    if not ObjectId.is_valid(amigo_id):
        abort(404)
    usuario = usuario_actual()
    amigo = usuarios.find_one({"_id": ObjectId(amigo_id)})
    if not puede_chatear(usuario, amigo):
        abort(403)
    archivo = request.files.get("fondo_chat")
    try:
        adjunto = guardar_adjunto(archivo)
        if not adjunto or not adjunto["tipo"].startswith("image/"):
            raise ValueError("El fondo del chat debe ser una imagen.")
        usuarios.update_one({"_id": usuario["_id"]}, {"$set": {f"preferencias.fondos_chats.{amigo_id}": adjunto["datos"]}})
        flash("El fondo de esta conversación se actualizó para tu cuenta.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("conversacion", amigo_id=amigo_id))


@app.route("/api/comunidad/pulso")
@login_requerido
def api_pulso_comunidad():
    ultimo = publicaciones.find({"visibilidad": "Público"}).sort("_id", DESCENDING).limit(1)
    post = next(iter(ultimo), None)
    return jsonify(ultimo_id=str(post["_id"]) if post else "")


@app.route("/api/llamadas/<amigo_id>", methods=["GET", "POST"])
@login_requerido
def api_llamadas(amigo_id):
    if not ObjectId.is_valid(amigo_id):
        abort(404)
    usuario = usuario_actual()
    amigo = usuarios.find_one({"_id": ObjectId(amigo_id)}, {"password": 0})
    if not puede_chatear(usuario, amigo):
        abort(403)
    uid = str(usuario["_id"])
    if request.method == "POST":
        datos = request.get_json(silent=True) or {}
        accion = datos.get("accion")
        llamada_id = datos.get("llamada_id", "")
        if accion == "iniciar":
            activa = llamadas.find_one({"$or": [{"emisor_id": uid, "receptor_id": amigo_id}, {"emisor_id": amigo_id, "receptor_id": uid}], "estado": {"$in": ["sonando", "activa"]}, "actualizada": {"$gte": datetime.utcnow() - timedelta(minutes=2)}})
            if activa:
                return jsonify(ok=False, message="Ya existe una llamada en curso.", llamada_id=str(activa["_id"])), 409
            llamada = {"emisor_id": uid, "receptor_id": amigo_id, "modo": "video" if datos.get("modo") == "video" else "audio", "estado": "sonando", "creada": datetime.utcnow(), "actualizada": datetime.utcnow()}
            nueva = llamadas.insert_one(llamada)
            llamada_id = str(nueva.inserted_id)
            crear_notificacion(amigo_id, "llamada", "Llamada entrante", f"{usuario.get('nombre', 'Un jugador')} te está llamando.", url_for("conversacion", amigo_id=uid), uid)
            return jsonify(ok=True, llamada_id=llamada_id, modo=llamada["modo"]), 201
        if not ObjectId.is_valid(llamada_id):
            return jsonify(ok=False, message="La llamada ya no está disponible."), 404
        llamada = llamadas.find_one({"_id": ObjectId(llamada_id), "$or": [{"emisor_id": uid, "receptor_id": amigo_id}, {"emisor_id": amigo_id, "receptor_id": uid}]})
        if not llamada:
            return jsonify(ok=False, message="No tienes acceso a esta llamada."), 403
        otro_id = llamada["receptor_id"] if llamada["emisor_id"] == uid else llamada["emisor_id"]
        if accion == "senal":
            tipo = datos.get("tipo")
            if tipo not in ["offer", "answer", "ice", "accept", "decline", "end"]:
                return jsonify(ok=False, message="Señal no válida."), 400
            payload = datos.get("payload")
            senales_llamada.insert_one({"llamada_id": llamada_id, "de_id": uid, "para_id": otro_id, "tipo": tipo, "payload": payload, "fecha": datetime.utcnow()})
            if tipo == "accept":
                llamadas.update_one({"_id": llamada["_id"]}, {"$set": {"estado": "activa", "actualizada": datetime.utcnow()}})
            elif tipo in ["decline", "end"]:
                llamadas.update_one({"_id": llamada["_id"]}, {"$set": {"estado": "finalizada", "finalizada": datetime.utcnow(), "actualizada": datetime.utcnow()}})
            return jsonify(ok=True)
        return jsonify(ok=False, message="Acción no válida."), 400

    uid_otro = amigo_id
    hace_dos_minutos = datetime.utcnow() - timedelta(minutes=2)
    activa = llamadas.find_one({"$or": [{"emisor_id": uid, "receptor_id": uid_otro}, {"emisor_id": uid_otro, "receptor_id": uid}], "estado": {"$in": ["sonando", "activa"]}, "actualizada": {"$gte": hace_dos_minutos}}, sort=[("actualizada", DESCENDING)])
    if activa:
        llamadas.update_one({"_id": activa["_id"]}, {"$set": {"actualizada": datetime.utcnow()}})
    after = request.args.get("after", "")
    llamada_consultada = request.args.get("llamada_id", "")
    consulta = {"para_id": uid, "de_id": uid_otro, "fecha": {"$gte": hace_dos_minutos}}
    if ObjectId.is_valid(llamada_consultada):
        consulta["llamada_id"] = llamada_consultada
    elif activa:
        consulta["llamada_id"] = str(activa["_id"])
    else:
        consulta["llamada_id"] = "__sin_llamada_activa__"
    if after and ObjectId.is_valid(after):
        consulta["_id"] = {"$gt": ObjectId(after)}
    senales = list(senales_llamada.find(consulta).sort("_id", 1).limit(50))
    respuesta = [{"id": str(x["_id"]), "llamada_id": x["llamada_id"], "tipo": x["tipo"], "payload": x.get("payload")} for x in senales]
    return jsonify(llamada={"id": str(activa["_id"]), "emisor_id": activa["emisor_id"], "modo": activa.get("modo", "audio"), "estado": activa.get("estado")} if activa else None, senales=respuesta)


@app.route("/admin/intro", methods=["POST"])
@admin_requerido
def administrar_intro():
    archivo = request.files.get("intro_video")
    accion = request.form.get("accion", "subir")
    if accion == "quitar":
        configuracion_sitio.update_one({"_id": "global"}, {"$unset": {"intro_video": ""}}, upsert=True)
        flash("Se quitó la presentación de entrada.", "success")
    elif archivo and archivo.filename:
        try:
            adjunto = guardar_adjunto(archivo)
            if not adjunto or adjunto.get("tipo") not in ["video/mp4", "video/webm", "video/quicktime"]:
                raise ValueError("La presentación debe ser un video MP4, WEBM o MOV de hasta 5 MB.")
            configuracion_sitio.update_one({"_id": "global"}, {"$set": {"intro_video": adjunto}}, upsert=True)
            flash("La presentación de entrada se actualizó.", "success")
        except ValueError as error:
            flash(str(error), "error")
    return redirect(url_for("configuracion"))


# API para consultar y administrar el catálogo en formato JSON
# API JSON para consultar y administrar el catálogo
@app.route("/api/videojuegos", methods=["GET", "POST"])
def api_videojuegos():
    if request.method == "GET":
        lista = list(videojuegos.find().sort("nombre", 1).limit(100))
        return jsonify([{"id": str(j["_id"]), "nombre": j["nombre"], "categoria": j["categoria"], "estado": j["estado"]} for j in lista])
    if not usuario_actual() or usuario_actual().get("rol") != "admin":
        return jsonify({"error": "Se requiere una sesión de administrador."}), 403
    datos = request.get_json(silent=True) or {}
    try:
        limpio = datos_videojuego(datos)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    resultado = videojuegos.insert_one(limpio)
    return jsonify({"id": str(resultado.inserted_id), **limpio}), 201


@app.route("/api/videojuegos/<id>", methods=["GET", "PUT", "DELETE"])
def api_videojuego(id):
    if not ObjectId.is_valid(id):
        return jsonify({"error": "ID no válido."}), 400
    juego = videojuegos.find_one({"_id": ObjectId(id)})
    if not juego:
        return jsonify({"error": "Videojuego no encontrado."}), 404
    if request.method == "GET":
        return jsonify({"id": str(juego["_id"]), "nombre": juego["nombre"], "categoria": juego["categoria"], "estado": juego["estado"]})
    if not usuario_actual() or usuario_actual().get("rol") != "admin":
        return jsonify({"error": "Se requiere una sesión de administrador."}), 403
    if request.method == "PUT":
        datos = request.get_json(silent=True) or {}
        try:
            limpio = datos_videojuego(datos)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
        videojuegos.update_one({"_id": juego["_id"]}, {"$set": limpio})
        return jsonify({"id": id, **limpio})
    videojuegos.delete_one({"_id": juego["_id"]})
    return jsonify({"mensaje": "Videojuego eliminado."})


@app.after_request
def cabeceras_seguridad(respuesta):
    respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
    respuesta.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    respuesta.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    respuesta.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
    if request.is_secure:
        respuesta.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return respuesta


@app.before_request
def revisar_origen_solicitudes():
    if request.method != "POST":
        return None
    origen = request.headers.get("Origin")
    if not origen:
        return None
    from urllib.parse import urlparse
    origen_host = urlparse(origen).netloc.lower()
    host_actual = request.host.lower()
    if origen_host and origen_host != host_actual:
        abort(403)
    return None


@app.errorhandler(403)
def prohibido(error):
    return render_template("error.html", codigo=403, mensaje="No tienes permiso para entrar en esta sección."), 403


@app.errorhandler(404)
def no_encontrado(error):
    return render_template("error.html", codigo=404, mensaje="No encontramos esa página o registro."), 404


@app.errorhandler(PyMongoError)
def error_mongo(error):
    return render_template("error.html", codigo=503, mensaje="No se pudo conectar con MongoDB. Revisa MONGO_URI y la conexión de Atlas."), 503


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=True)
