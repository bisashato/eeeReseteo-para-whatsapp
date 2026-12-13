# Bot de juegos diarios para WhatsApp

Registra los resultados de Wordle, Pedantle, Perceptle, Huedle, etc. que se mandan a un grupo,
y responde con resúmenes, rankings, medallas, matches y rachas. Usa [WAHA](https://waha.devlike.pro/)
como API de WhatsApp.

> WAHA es una API no oficial: WhatsApp puede restringir el número.
> Usá un número secundario, no el principal.

## Cómo funciona

- WAHA recibe los mensajes del grupo y los manda por webhook a `POST /webhook` (FastAPI).
- Si el mensaje empieza con `!` o `/`, se interpreta como comando.
- Si no, se intenta leer como resultado de algún juego (según los regex de `game_info.py`) y se guarda en SQLite (`dledles.db`) con peewee.
- Cada resultado se guarda una sola vez por jugador, juego y puzzle: si lo pegan de nuevo, el bot avisa y no lo pisa.
- Los días cambian a las 2 AM (hora de Argentina): un resultado cargado a la 1 AM cuenta para el día anterior.
- Todos los días a las 23:58 el bot manda el resumen al grupo (configurable con `SUMMARY_TIME`).

## Archivos

| Archivo | Para qué sirve |
|---|---|
| `bot2.py` | El bot: base de datos, comandos, lógica y webhook |
| `game_info.py` | Diccionario `GAMES` con los juegos soportados (regex, link, cómo se puntúa) |
| `games_messages.py` | Mensajes de ejemplo de cada juego, para los tests |
| `docker-compose.yml` | Levanta WAHA |
| `requirements.txt` | Dependencias de Python |

## Requisitos

- Docker y Docker Compose
- Python 3.10+
- WhatsApp Business (o WhatsApp) en un número secundario

## Instalación

1. Copiá `.env.example` a `.env` y completá `WAHA_API_KEY` (podés correr `openssl rand -hex 24`, que genera una secuencia de 24 caracteres criptográficamente seguros). Dejá `GROUP_ID` para el paso 4.

2. Levantá WAHA:
   ```bash
   docker compose up -d
   ```

3. Abrí http://localhost:3000/dashboard e iniciá la sesión `default`. Vas a necesitar el usuario y la contraseña
   (usá `docker logs <container> | grep -iE "user|password"` para encontrar `WAHA_DASHBOARD_PASSWORD`).
   Escaneá el QR desde WhatsApp Business con el número secundario.

4. Instalá dependencias y corré el bot para descubrir el id del grupo:
   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   set -a; source .env; set +a
   uvicorn bot:app --host 0.0.0.0 --port 8000
   ```
   Mandá un mensaje al grupo desde otro número: en la consola vas a ver
   `MSG: {'chat': '1203...@g.us', ...}`. Ese `chat` es el id del grupo.

5. Poné ese id en `.env` (`GROUP_ID=1203...@g.us`) y reiniciá el bot.
   Con `GROUP_ID` vacío el bot responde en cualquier grupo (y no manda el resumen diario).

Para desarrollo podés agregar `--reload` al comando de `uvicorn`; en producción no.

## Variables de entorno

| Variable | Default | Qué hace |
|---|---|---|
| `WAHA_API_KEY` | (vacío) | Clave para hablar con WAHA |
| `WAHA_URL` | `http://localhost:3000` | Dirección de WAHA |
| `WAHA_SESSION` | `default` | Sesión de WAHA a usar |
| `GROUP_ID` | (vacío) | Id del grupo (`...@g.us`). Vacío = cualquier grupo |
| `SUMMARY_TIME` | `23:58` | Hora (HH:MM, Argentina) del resumen diario automático |
| `DB_PATH` | `dledles.db` | Archivo de la base de datos |
| `ADMIN_NAME` | `el admin` | Nombre al que se le pide agregar juegos nuevos |

## Comandos

Funcionan con `!` o con `/`.

| Comando | Qué hace |
|---|---|
| `!ayuda` | Lista de comandos |
| `!juegos` (o `!listdles`) | Juegos soportados, con su link |
| `!resumen` | Resultados de hoy de todos los juegos, con medallas |
| `!resumen ayer` | Resultados de ayer |
| `!resumen historico` | Top 10 de resultados históricos de cada juego |
| `!<juego>` (ej: `!wordle`, `!huedle`) | Resultados de hoy de ese juego |
| `!<juego> ayer` | Resultados de ayer de ese juego |
| `!<juego> historico` | Top 10 histórico de ese juego |
| `!stats [nombre]` | Estadísticas de un jugador: partidas, medallas, matches, rachas, records y qué le falta jugar hoy (sin nombre: las tuyas) |
| `!nombre <nombre>` | Cambia cómo te llama el bot y bajo qué nombre se guardan tus resultados |

El nombre del juego en `!<juego>` es la clave de `GAMES` en `game_info.py`, siempre en minúscula (`!sizeitup`, `!cluesbysam`, `!4x3`).

## Medallas y matches

- Las medallas 🥇🥈🥉 se reparten por puntaje (si hay empate, comparten medalla) y solo si jugaron al menos 2 personas ese puzzle.
- En los juegos donde gana el puntaje más alto (Perceptle, Krillion, Huedle, etc.) se ordena de mayor a menor; en el resto, de menor a mayor.
- Un fallo (`X`) nunca gana medalla.
- 🎯 **Match**: dos o más personas sacan exactamente el mismo puntaje en el mismo puzzle (sin ft).

## ft (jugar en equipo)

Agregá una línea `ft Ana` (o `ft Ana y Beto`) al pegar el resultado, o mencioná con @.
Los ft comparten el puntaje y la medalla. Solo se puede hacer ft con alguien que ya haya mandado algún resultado antes.

## Agregar un juego

1. Sumá una entrada en `GAMES` (en `game_info.py`). La clave tiene que ir **en minúscula**, porque es lo que se guarda en la base y lo que se usa como comando:
   ```python
   "mijuego": {
       "nombre": "Mi Juego",
       "regex": r"Mi Juego\s+#(?P<puzzle>[\d.,]+)\s+(?P<score>\d+)",
       "weblink": "https://mijuego.com",
       "mayor_es_mejor": True,   # opcional: gana el puntaje más alto
       "tiempo": True,           # opcional: el score es un tiempo (mm:ss)
       "fecha": True,            # opcional: el puzzle es una fecha, se normaliza a AAAA-MM-DD
   }
   ```
   El regex necesita los grupos nombrados `(?P<puzzle>...)` y `(?P<score>...)`.
2. Sumá un generador de mensaje de ejemplo en `games_messages.py` y registralo en `GENERADORES` (con la misma clave que en `GAMES`): el test lo exige.

> Si renombrás o cambiás a minúscula la clave de un juego que ya tiene resultados guardados, hay que actualizar la base
> (por ejemplo `update results set game = lower(game);`). Si no, esos resultados no aparecen en los resúmenes.

## Tests

```bash
python test_bot.py
```