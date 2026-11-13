# GAMEHUB

Aplicación web social para jugadores, construida con Flask y MongoDB.

## Preparación local

1. Instala Python 3.11 o posterior.
2. Abre una terminal dentro de la carpeta `GAMEHUB` y crea el entorno:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

   En Windows: `.venv\\Scripts\\activate`.

3. Copia `.env.example` como `.env` y configura `MONGO_URI`, `MONGO_DB` y `SECRET_KEY`.
4. Inicia la aplicación:

   ```bash
   python app.py
   ```

5. Abre `http://127.0.0.1:5000`.

No subas `.env`, credenciales ni el entorno `.venv` a GitHub.

## Despliegue en Render

- Build Command: `pip install -r requirements.txt`
- Start Command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 60`
- Variables principales: `MONGO_URI`, `MONGO_DB`, `SECRET_KEY`, `COOKIE_SECURE=true`.
- Opcional para los QR: `APP_BASE_URL=https://nombre-de-tu-aplicacion.onrender.com`.
- Configura también el usuario y la lista de IP permitidas desde el panel de MongoDB Atlas. El código no puede modificar las reglas de acceso del clúster.

## Funciones de GAMEHUB

### Catálogo, tienda y logros

- Catálogo con búsqueda, filtro de categorías, fichas y administración restringida a usuarios con rol `admin`.
- Favoritos y perfil de usuario.
- Logros, puntos y banners guardados por usuario en MongoDB.
- Tienda, carrito y confirmación de compra de demostración. No hay pasarela de pago ni se realizan cobros reales.

Para crear un administrador, registra una cuenta y cambia su campo `rol` de `usuario` a `admin` en la colección `usuarios` de la base configurada.

### Códigos QR de la tienda

- Cada producto de la tienda tiene un código QR (botón **Ver código QR** en su tarjeta).
- El QR guarda la dirección `/ficha/<id del producto>`. Al escanearlo, Flask consulta MongoDB y muestra la ficha pública con los datos **actuales** (precio, unidades disponibles y estado).
- Cualquier usuario con sesión puede publicar productos desde **Tienda > Publicar producto** (nombre, descripción, categoría, precio y unidades). El producto aparece en la tienda y su QR se genera automáticamente.
- La imagen del QR se obtiene de `api.qrserver.com`, por lo que se necesita Internet.
- Para escanear desde un celular usa la app publicada en Render. Si el QR no trae la dirección correcta, agrega la variable `APP_BASE_URL=https://nombre-de-tu-aplicacion.onrender.com`.
- La ficha pública no pide sesión: no escribas datos privados en los productos.
- Quien publicó un producto (o un administrador) puede **editarlo** o **eliminarlo** desde su tarjeta en la tienda. Editar conserva el mismo QR y la ficha muestra los datos nuevos. Eliminar oculta el producto, cancela sus reservas activas y deja de funcionar su QR; el documento se conserva en MongoDB (`activo: false`) para no perder el historial de compras.

### Fechas y horas

- MongoDB guarda todas las fechas en UTC. El servidor las envía con la marca `Z` y `static/js/fechas.js` las convierte a la zona horaria, idioma y formato 12/24 h del dispositivo (laptop, PC o celular), como WhatsApp o Facebook.
- En plantillas se usa el filtro `{{ fecha|fecha_local }}` (o `{{ fecha|fecha_local('fecha') }}`); en las respuestas JSON se usa la función `iso_utc()`. No uses `strftime` para mostrar horas al usuario.

### Amigos y comunidad

- Envío, aceptación, rechazo y eliminación de amistades.
- Descubrir y buscar jugadores desde la sección Amigos; se respetan los perfiles privados.
- Perfiles públicos con foto, portada, biografía y publicaciones visibles según privacidad.
- Publicaciones, comentarios, respuestas y reacciones guardados en MongoDB.
- Guardado privado de publicaciones.
- Grupos públicos y privados, con categorías de juego/franquicia/género/general, miembros, publicaciones, comentarios y herramientas básicas de moderación.
- Visor ampliado de imágenes en publicaciones, perfiles, grupos y conversaciones.
- Notificaciones de solicitudes, mensajes, comentarios, reacciones y actividad de grupos.

### Mensajes, presencia y llamadas

- Conversaciones privadas entre amigos, con consultas periódicas para recibir mensajes sin recargar.
- Respuestas citadas, enlaces, archivos y notas de voz grabadas desde el navegador.
- Fondo de chat individual para cada cuenta.
- Estado en línea y última conexión con opción de ocultarlos.
- Llamadas de voz y videollamadas WebRTC integradas en el encabezado del chat. Requieren HTTPS (o `localhost`) y permisos de micrófono/cámara.
- Se usa señalización almacenada en MongoDB y un servidor STUN público. Para llamadas confiables entre redes distintas, configura un servicio TURN propio:

  ```env
  TURN_URL=turn:tu-servidor:3478
  TURN_USERNAME=usuario-turn
  TURN_CREDENTIAL=credencial-turn
  ```

  Sin TURN, algunas redes, NAT o firewalls pueden impedir la conexión aunque la interfaz y WebRTC estén disponibles.

### Personalización y experiencia visual

- Fondo predeterminado de GAMEHUB y fondos personalizados por usuario (imagen o video).
- Música personalizable en MP3, control de reproducción y volumen. El navegador puede requerir una interacción antes de reproducir audio.
- Modos visuales Normal, Inmersivo, Rendimiento y Personalizado.
- Modo RTX visual: activa efectos web según el navegador; no es ray tracing físico de NVIDIA ni depende de una tarjeta RTX.
- Partículas, parallax, brillos, ondas al pulsar, cursor gamer y transiciones. Respeta la preferencia de reducir animaciones del sistema.
- Menú lateral expandible/compacto y diseño adaptado a móviles.
- Intro cinematográfica opcional que un administrador puede cargar desde Ajustes.
- Preferencias visuales con guardado automático.

### Perfiles de plataformas

El perfil permite guardar enlaces públicos de Steam, PlayStation, Xbox, Discord, Twitch y Nintendo. Esto **no** inicia sesión en esas plataformas ni consulta automáticamente estadísticas, juegos o logros. Para una conexión real por API se necesita autorización, credenciales y cumplimiento de las condiciones de cada proveedor.

## Archivos y límites

Los adjuntos admitidos tienen un límite de 5 MB por archivo. La validación se realiza en el servidor y en el navegador. Los archivos se guardan como datos Base64 dentro de MongoDB, por lo que esta estrategia es adecuada para pruebas o volúmenes pequeños. Para una comunidad con muchos usuarios y archivos conviene migrar los medios a almacenamiento externo o GridFS, evitando acercarse al límite de tamaño BSON de MongoDB.

## Seguridad y servicios opcionales

- Contraseñas almacenadas mediante hash, limitación básica de intentos de inicio de sesión, sesiones permanentes con control de versión, cierre de sesiones, cabeceras de seguridad y cookies HTTPOnly/SameSite.
- Configura `COOKIE_SECURE=true` en Render bajo HTTPS; usa `false` solamente en desarrollo local HTTP.
- Verificación de correo opcional mediante SMTP:

  ```env
  MAIL_SERVER=smtp.tu-proveedor.com
  MAIL_PORT=587
  MAIL_USERNAME=tu-cuenta
  MAIL_PASSWORD=tu-clave
  MAIL_FROM=cuenta@tu-dominio.com
  MAIL_USE_TLS=true
  ```

- Acceso opcional con Google OAuth; requiere configurar `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET` en Google Cloud Console y la URL de callback de tu sitio.
- La protección de Atlas, contraseñas de la base y reglas de red se administran desde MongoDB Atlas; nunca compartas sus credenciales.

## Actualizaciones y limitaciones conocidas

- Mensajes, presencia, notificaciones y avisos de comunidad se actualizan mediante consultas periódicas a Flask/MongoDB; no se usa WebSockets.
- Las llamadas WebRTC requieren permisos de dispositivos, HTTPS y TURN para mejorar la conectividad entre redes.
- Las plataformas de videojuegos están enlazadas mediante URL pública, no conectadas por API en esta versión.
- La tienda y el carrito son demostrativos y no procesan pagos.
- La verificación por correo y Google OAuth permanecen desactivadas hasta configurar sus credenciales.
- Los archivos se alojan dentro de documentos de MongoDB; para producción con muchos archivos se recomienda almacenamiento externo.
