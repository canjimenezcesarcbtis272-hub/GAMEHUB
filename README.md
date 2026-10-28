# GameHub

Catálogo de videojuegos y comunidad creado con Flask y MongoDB.

## Preparar el proyecto

1. Instala Python 3.11 o posterior.
2. Crea un entorno virtual e instala los paquetes:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

   En Windows, activa el entorno con `.venv\\Scripts\\activate`.

3. Configura la variable `MONGO_URI` con la cadena de MongoDB Atlas. No compartas esa cadena ni la subas a GitHub.
4. Configura `MONGO_DB=gamehub_db`.
5. Ejecuta `python app.py` y abre `http://127.0.0.1:5000`.

En Render configura `MONGO_URI`, `MONGO_DB` y `SECRET_KEY` en Environment. Usa `pip install -r requirements.txt` como Build Command y `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 60` como Start Command.

## Crear administrador

Registra una cuenta desde la página. Después, desde MongoDB Atlas, cambia el campo `rol` de esa cuenta de `usuario` a `admin` en la colección `usuarios`. No se crea un administrador público por defecto.

## Colecciones

- `videojuegos`: nombre, categoría y estado.
- `usuarios`: perfil, correo, contraseña cifrada y favoritos.
- `publicaciones`: publicaciones, adjuntos, comentarios, respuestas y likes.
- `productos_tienda`: productos de demostración con precio para el carrito.
- `usuarios`: también guarda el carrito de cada cuenta.

La contraseña se guarda con hash. Las imágenes se dejan fuera en esta primera versión.


## Comunidad y catálogo
- La primera visita muestra el inicio de sesión. Crea una cuenta desde “Crear cuenta”.
- Al abrir el catálogo por primera vez, si está vacío, se agregan juegos de ejemplo automáticamente.
- La comunidad permite publicar, comentar y responder. El botón + del campo de texto permite adjuntar imágenes, documentos PDF/DOC/DOCX/TXT/PPT/PPTX o archivos MP3 de hasta 2 MB. Los adjuntos se guardan como datos en MongoDB; para una plataforma pública con muchos archivos conviene usar almacenamiento externo.
- Para administrar el catálogo, registra una cuenta y cambia su campo `rol` a `admin` en la colección `usuarios` de `gamehub_db`. Las cuentas normales no pueden editar ni borrar juegos.
- Configura `MONGO_URI` y `SECRET_KEY` como variables de entorno en Render. No subas tu `.env` ni compartas la contraseña de Atlas.


## CRUD de la comunidad
- Cada usuario puede crear, consultar, editar y eliminar sus propias publicaciones.
- Los usuarios pueden editar y eliminar sus propios comentarios. Eliminar un comentario principal también elimina sus respuestas.
- Las publicaciones privadas solo aparecen para su autor. Las publicaciones públicas aparecen en el feed.
- El botón + permite adjuntar imagen, documento o MP3 dentro del formulario.

## Carrito de compras de demostración
- En Tienda se muestran accesorios de ejemplo y se pueden agregar al carrito.
- En Carrito se puede cambiar la cantidad, quitar productos poniendo cantidad 0, vaciar el carrito o confirmar una compra de prueba.
- No hay pasarela de pago ni cobros reales; es una demostración de las operaciones de agregar, consultar, actualizar y quitar productos.

## API JSON para la rúbrica
- `GET /api/videojuegos`: devuelve la lista de videojuegos en JSON.
- `POST /api/videojuegos`: crea un videojuego; requiere sesión de administrador y JSON con `nombre`, `categoria` y `estado`.
- `GET /api/videojuegos/<id>`: consulta un videojuego.
- `PUT /api/videojuegos/<id>`: actualiza sus campos; requiere administrador.
- `DELETE /api/videojuegos/<id>`: elimina el videojuego; requiere administrador.
- Los errores de validación devuelven un objeto JSON con el campo `error` y un código HTTP como 400, 403 o 404.


## Funciones añadidas en esta versión

- Catálogo con búsqueda por texto y filtro de categoría automático.
- Fichas de videojuegos con datos básicos y portadas temporales enlazadas desde la web.
- Perfil editable: nombre, descripción, foto y privacidad.
- Logro inicial de demostración, puntos y banners que se pueden canjear.
- Lista de amigos y mensajes guardados en MongoDB.
- Accesos de llamada y videollamada dentro de la conversación.
- CRUD del catálogo, publicaciones, comentarios y carrito de demostración.
- API JSON del catálogo con GET, POST, PUT y DELETE.

## Antes de publicar

1. Copia `.env.example` a `.env` para pruebas locales y configura `MONGO_URI`.
2. No subas `.env` a GitHub. En Render, agrega `MONGO_URI` y `SECRET_KEY` como variables de entorno.
3. Las portadas de esta versión se cargan desde enlaces externos para poder reemplazarlas durante la remodelación. Si los enlaces cambian o no hay conexión, algunas portadas pueden no mostrarse.
4. Los botones de llamada muestran la interfaz y el aviso de configuración, pero la llamada real entre dos usuarios aún requiere señalización WebRTC en el servidor y HTTPS.
5. Los puntos y banners son una demostración inicial; no son dinero ni compras reales.
6. Los datos de descripción de algunos juegos son temporales y deben verificarse antes de presentar el sitio como catálogo definitivo.

## Comentarios en el código

El código está dividido por funciones con comentarios breves para indicar qué hace cada bloque.
