# Bot de juegos diarios para WhatsApp

Registra los resultados de Wordle, Pedantle, etc. que se mandan a un grupo,
y responde con resúmenes, rankings y rachas. Usa [WAHA](https://waha.devlike.pro/)
como API de WhatsApp.

> WAHA es una API no oficial: WhatsApp puede restringir el número.
> Usá un número secundario, no el principal.

## Requisitos

- Docker y Docker Compose
- Python 3.10+
- WhatsApp Business (o WhatsApp) en un número secundario

## Instalación

1. Copiá `.env.example` a `.env` y completá `WAHA_API_KEY` (podes correr `openssl rand -hex 24`, lo que te genera una secuencia de 24 caracteres criptograficamente pseudo-seguros). Dejá `GROUP_ID` para el paso 4.

2. Levantá WAHA:
   ```bash
   docker compose up -d
   ```

3. Abrí http://localhost:3000/dashboard, iniciá la sesión `default`. Para esto vas a necesitar el usuario y la contraseña (usa `docker logs <container> | grep -iE "user|password" ` para buscar WAHA_DASHBOARD_PASSWORD)
   el QR desde WhatsApp Business con el número secundario.
4. Instalá dependencias y corré el bot para descubrir el id del grupo:
   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   set -a; source .env; set +a
   uvicorn bot:app --host 0.0.0.0 --port 8000
   ```
   Mandá un mensaje al grupo desde otro numero: en la consola vas a ver
   `MSG: {'chat': '1203...@g.us', ...}`. Ese `chat` es el id del grupo.
5. Poné ese id en `.env` (`GROUP_ID=1203...@g.us`) y reiniciá el bot.
   Con `GROUP_ID` vacío el bot responde en cualquier grupo.

Para desarrollo podés agregar `--reload` al comando de `uvicorn`;
en producción no.

## Comandos

| Comando | Qué hace |
|---|---|
| `!resumen` | Resultados de hoy, con medallas |
| `!listdles` | Juegos soportados |
| `!detalle [nombre]` | Estadísticas de un jugador (sin nombre: las tuyas) |
| `!nombre <nombre>` | Cambia cómo te llama el bot |

## ft (jugar en equipo)

Agregá una línea `ft Ana` (o `ft Ana y Beto`) al pegar el resultado,
o mencioná con @. Los ft comparten el puntaje y la medalla.

## Agregar un juego

Sumá una entrada en `GAMES` (en `bot.py`) con un regex que tenga los grupos nombrados `(?P<puzzle>...)` y `(?P<score>...)`.

## Tests

```bash
python test_bot.py
```