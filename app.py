#imports necesarios para el funcionamiento de la app
import os
import re
from dotenv import load_dotenv
import base64
from datetime import datetime
from functools import wraps

from bson import ObjectId
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, abort
from pymongo import MongoClient, DESCENDING
from pymongo.errors import PyMongoError
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "clave-local-gamehub-cambiar-en-produccion")
# Permite solicitudes de hasta 7 MB para adjuntar archivos de hasta 5 MB.
app.config["MAX_CONTENT_LENGTH"] = 7 * 1024 * 1024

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
solicitudes_amistad = base_datos["solicitudes_amistad"]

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


def usuario_actual():
    if "usuario_id" not in session:
        return None
    try:
        return usuarios.find_one({"_id": ObjectId(session["usuario_id"])}, {"password": 0})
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


def guardar_adjunto(archivo):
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
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime"
    }

    if extension not in tipos_permitidos:
        raise ValueError(
            "Tipo de archivo no permitido. Usa imágenes, documentos, MP3 o videos MP4, WEBM y MOV."
        )

    # Lee como máximo 5 MB más un byte para detectar archivos grandes.
    tamano_maximo = 5 * 1024 * 1024
    contenido = archivo.read(tamano_maximo + 1)

    if not contenido:
        raise ValueError("El archivo está vacío.")

    if len(contenido) > tamano_maximo:
        raise ValueError("El archivo no puede pesar más de 5 MB.")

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
    return {"usuario": usuario_actual(), "categorias": CATEGORIAS, "estados": ESTADOS}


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

        # Busca la cuenta usando el correo
        cuenta = usuarios.find_one({"correo": correo})

        # Verifica si la cuenta existe y la contraseña coincide
        if cuenta and check_password_hash(cuenta["password"], password):
            session["usuario_id"] = str(cuenta["_id"])

            # Muestra un mensaje si el inicio de sesión fue correcto
            flash("Sesión iniciada correctamente.", "success")

            return redirect(url_for("inicio"))

        # Muestra un mensaje si los datos son incorrectos
        flash("Correo o contraseña incorrectos. Inténtalo de nuevo.", "error")

    # Muestra la página de inicio de sesión
    return render_template("login.html")


@app.route("/registro", methods=["GET", "POST"])
def registro():
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        password = request.form.get("password", "")
        if not nombre or not correo or len(password) < 6:
            flash("Completa los campos. La contraseña debe tener al menos 6 caracteres.", "error")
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
                "fecha": datetime.utcnow()
            })
            flash("Cuenta creada. Ya puedes iniciar sesión.", "success")
            return redirect(url_for("login"))
    return render_template("registro.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Sesión cerrada.", "info")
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
    return redirect(url_for("comunidad"))


# Tienda de demostración y carrito de compras
@app.route("/tienda", methods=["GET"])
def tienda():
    if productos_tienda.count_documents({}) == 0:
        productos_tienda.insert_many([
            {"nombre": "Mouse gamer", "descripcion": "Mouse para juegos", "precio": 249.00, "categoria": "Accesorios", "activo": True},
            {"nombre": "Alfombrilla gamer", "descripcion": "Superficie para mouse", "precio": 159.00, "categoria": "Accesorios", "activo": True},
            {"nombre": "Audífonos gamer", "descripcion": "Audífonos para jugar", "precio": 499.00, "categoria": "Audio", "activo": True},
        ])
    productos = list(productos_tienda.find({"activo": True}).sort("nombre", 1))
    return render_template("tienda.html", productos=productos)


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
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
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
    # Es una confirmación de prueba; no procesa pagos reales.
    usuarios.update_one({"_id": usuario["_id"]}, {"$set": {"carrito": []}})
    flash("Compra de demostración completada. No se realizó ningún cobro.", "success")
    return redirect(url_for("tienda"))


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
        cambios.update({"nombre": nombre, "descripcion": descripcion, "privacidad_perfil": privacidad})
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


# Buscar usuarios y administrar solicitudes de amistad
@app.route("/amigos", methods=["GET", "POST"])
@login_requerido
def amigos():
    actual = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    actual_id = str(actual["_id"])

    if request.method == "POST":
        accion = request.form.get("accion", "")
        otro_id = request.form.get("usuario_id", "")

        if not ObjectId.is_valid(otro_id) or otro_id == actual_id:
            flash("No se pudo completar la solicitud.", "error")
            return redirect(url_for("amigos"))

        otro = usuarios.find_one({"_id": ObjectId(otro_id)})
        if not otro:
            flash("Ese usuario ya no existe.", "error")
            return redirect(url_for("amigos"))

        mis_amigos = actual.get("amigos", [])

        if accion == "enviar":
            if otro_id in mis_amigos:
                flash("Ya son amigos.", "info")
            elif solicitudes_amistad.find_one({"emisor_id": actual_id, "receptor_id": otro_id}):
                flash("Ya enviaste una solicitud a este usuario.", "info")
            elif solicitudes_amistad.find_one({"emisor_id": otro_id, "receptor_id": actual_id}):
                flash("Este usuario ya te envió una solicitud. Puedes aceptarla abajo.", "info")
            else:
                solicitudes_amistad.insert_one({
                    "emisor_id": actual_id,
                    "receptor_id": otro_id,
                    "estado": "pendiente",
                    "fecha": datetime.utcnow()
                })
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
                flash("Ahora son amigos.", "success")
            else:
                solicitudes_amistad.delete_one({"_id": solicitud["_id"]})
                flash("Solicitud rechazada.", "info")

        return redirect(url_for("amigos"))

    termino = request.args.get("q", "").strip()[:40]
    resultados = []
    if termino:
        patron = re.escape(termino)
        resultados = list(usuarios.find({
            "nombre": {"$regex": patron, "$options": "i"},
            "_id": {"$ne": actual["_id"]}
        }, {"nombre": 1, "foto_perfil": 1, "descripcion": 1}).limit(20))

    ids_amigos = actual.get("amigos", [])
    ids_amigos_obj = [ObjectId(x) for x in ids_amigos if ObjectId.is_valid(x)]
    lista_amigos = list(usuarios.find({"_id": {"$in": ids_amigos_obj}}, {"nombre": 1, "foto_perfil": 1}))

    recibidas = list(solicitudes_amistad.find({"receptor_id": actual_id, "estado": "pendiente"}).sort("fecha", DESCENDING))
    for solicitud in recibidas:
        solicitud["emisor"] = usuarios.find_one({"_id": ObjectId(solicitud["emisor_id"])}, {"nombre": 1, "foto_perfil": 1})

    enviadas = list(solicitudes_amistad.find({"emisor_id": actual_id, "estado": "pendiente"}).sort("fecha", DESCENDING))
    for solicitud in enviadas:
        solicitud["receptor"] = usuarios.find_one({"_id": ObjectId(solicitud["receptor_id"])}, {"nombre": 1, "foto_perfil": 1})

    ids_solicitudes_enviadas = [solicitud["receptor_id"] for solicitud in enviadas]
    ids_solicitudes_recibidas = [solicitud["emisor_id"] for solicitud in recibidas]
    return render_template(
        "amigos.html",
        termino=termino,
        resultados=resultados,
        lista_amigos=lista_amigos,
        recibidas=recibidas,
        enviadas=enviadas,
        ids_amigos=ids_amigos,
        ids_solicitudes_enviadas=ids_solicitudes_enviadas,
        ids_solicitudes_recibidas=ids_solicitudes_recibidas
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
    amigos = []
    for amigo_id in usuario.get("amigos", []):
        if ObjectId.is_valid(amigo_id):
            amigo = usuarios.find_one({"_id": ObjectId(amigo_id)}, {"password": 0})
            if amigo:
                amigos.append(amigo)
    return render_template("mensajes.html", amigos=amigos, cuenta=usuario)


@app.route("/mensajes/<amigo_id>", methods=["GET", "POST"])
@login_requerido
def conversacion(amigo_id):
    if not ObjectId.is_valid(amigo_id):
        abort(404)
    usuario = usuarios.find_one({"_id": ObjectId(session["usuario_id"])})
    amigo = usuarios.find_one({"_id": ObjectId(amigo_id)}, {"password": 0})
    if not amigo or amigo_id not in usuario.get("amigos", []):
        abort(404)
    clave = "_".join(sorted([str(usuario["_id"]), amigo_id]))
    chats = base_datos["mensajes"]
    if request.method == "POST":
        texto = request.form.get("contenido", "").strip()
        if texto and len(texto) <= 1000:
            chats.insert_one({"conversacion": clave, "emisor": str(usuario["_id"]), "receptor": amigo_id, "contenido": texto, "fecha": datetime.utcnow()})
        return redirect(url_for("conversacion", amigo_id=amigo_id))
    historial = list(chats.find({"conversacion": clave}).sort("fecha", 1).limit(200))
    return render_template("conversacion.html", amigo=amigo, historial=historial, cuenta=usuario)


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
