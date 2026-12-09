# GAMEHUB + SmartPass 360

Capa agregada sin modificar lo que ya funcionaba. Solo se añadieron archivos
nuevos y 3 líneas en `app.py`, 3 en `templates/base.html` y 1 en
`requirements.txt` (`qrcode[pil]`).

## Lo nuevo
- `smartpass.py`: validación, tablero, QR local y PWA.
- `/smartpass/escanear`: escáner con cámara o código pegado.
- `POST /api/smartpass/validar`: primer escaneo ACEPTADO -> UTILIZADO;
  segundo escaneo RECHAZADO (409) con la hora del primer uso.
- `/smartpass/tablero`: conteos ACTIVO / UTILIZADO / VENCIDO / CANCELADO
  y últimas reservas, con datos reales de MongoDB.
- `/smartpass/qr/<codigo>.png`: QR generado localmente, solo lleva el enlace
  con el token de la reserva.
- PWA: `/manifest.webmanifest`, `/sw.js`, `/offline`, iconos 192/512.

## Estados
activa/confirmada = ACTIVO, utilizado = UTILIZADO, vencida = VENCIDO,
cancelada = CANCELADO.

## Probar en Fedora
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 app.py
```
Flujo: tienda -> reservar -> confirmar -> abrir el pase QR ->
en otra pestaña `/smartpass/escanear` y validar -> repetir para ver el
rechazo -> `/smartpass/tablero`.

## Subir
GitHub sin `.env`, sin `.venv`, sin `.git` interno. En Render:
Build `pip install -r requirements.txt`, Start `gunicorn app:app`,
variable `MONGO_URI` en el panel.
