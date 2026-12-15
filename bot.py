"""Bot de WhatsApp para resultados de juegos diarios (wordle, pedantle, etc.).

Corre como webhook (FastAPI) que recibe mensajes de WAHA (WhatsApp HTTP API).
Toda la lógica está en handle(), que no depende de WhatsApp (fácil de testear).
"""

import os
import re
import sqlite3
import traceback
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
import asyncio
from contextlib import asynccontextmanager
from game_info import GAMES
from peewee import SqliteDatabase, Model, CharField, IntegerField, FloatField, ForeignKeyField, fn, Case

ADMIN = os.getenv("ADMIN_NAME", "el admin")
TZ = ZoneInfo("America/Argentina/Buenos_Aires")
DB_PATH = os.getenv("DB_PATH", "dledles.db")
WAHA_URL = os.getenv("WAHA_URL", "http://localhost:3000")
WAHA_SESSION = os.getenv("WAHA_SESSION", "default")
WAHA_API_KEY = os.getenv("WAHA_API_KEY", "")
GROUP_ID = os.getenv("GROUP_ID", "")  # ej: 120363...@g.us ; vacío = cualquier grupo
FAIL = 10**6  # puntaje interno de "no lo resolvió" (X); nunca gana medalla ni entra en rankings
SUMMARY_TIME = os.getenv("SUMMARY_TIME", "23:58")  # HH:MM, hora de Argentina
DAY_CUTOFF_HOUR = 2  # antes de esta hora cuenta como el día anterior
MEDALS = ["🥇", "🥈", "🥉"]

MONTHS = {
    "january": 1,
    "enero": 1,
    "february": 2,
    "febrero": 2,
    "march": 3,
    "marzo": 3,
    "april": 4,
    "abril": 4,
    "may": 5,
    "mayo": 5,
    "june": 6,
    "junio": 6,
    "july": 7,
    "julio": 7,
    "august": 8,
    "agosto": 8,
    "september": 9,
    "septiembre": 9,
    "setiembre": 9,
    "october": 10,
    "octubre": 10,
    "november": 11,
    "noviembre": 11,
    "december": 12,
    "diciembre": 12,
}
RESULT_EMOJI = r"[🟩🟨⬛⬜🟦🟥🟧🟪🟫]"


def looks_like_result(text):
    """¿Parece que pegaron un resultado, y no que charlan sobre un juego?
    Un resultado tiene un "#123", un "4/6" o una grilla de emojis."""
    return bool(re.search(r"#\s*\d|\d\s*/\s*\d", text) or len(re.findall(RESULT_EMOJI, text)) >= 4)


# ---------deinir y crear database-----------------
db = SqliteDatabase(DB_PATH)


class Base(Model):
    class Meta:
        database = db


class Player(Base):
    jid = CharField(unique=True)
    name = CharField(null=True)

    class Meta:
        table_name = "players"


class Result(Base):
    player = ForeignKeyField(Player, backref="results")
    game = CharField()
    puzzle = CharField()
    day = CharField()
    score = FloatField()  # FloatField: con IntegerField peewee trunca los decimales (85.5 -> 85)
    is_ft = IntegerField(default=0)
    ft_with = CharField(default="")

    class Meta:
        table_name = "results"
        indexes = ((("player", "game", "puzzle"), True),)


db.create_tables([Player, Result], safe=True)
# -----------------------------------------------------

# ____________________________AUXILIARES________________________________________________


def today():
    """devuelve el dia de hoy"""
    return (datetime.now(TZ) - timedelta(hours=DAY_CUTOFF_HOUR)).date().isoformat()


def yesterday():
    """devuelve el dia de ayer"""
    return (date.fromisoformat(today()) - timedelta(days=1)).isoformat()


def higher_is_better(game):
    """asegura si un juego se mide por puntos (se bsca juntar puntos en vez de reoslver en menor cantidad de intentos)"""
    return GAMES.get(game, {}).get("mayor_es_mejor", False)


def number_of(jid: str):
    """toma un jid y devuelve solo el numero (lo anterior a la @)"""
    return re.sub(r"\D", "", jid.split("@")[0]) if jid else ""


def update_name(jid: str, name: str):
    """requiere que exista un jugador con jid = jid. actualiza el player.name a el name pasado como variable"""
    Player.update(name=name).where(Player.jid == jid).execute()


def get_player(jid, name=None):
    """Toma un jid y devuelve el jugador correspondiente. Si tiene anotado al jugador por su jid y se le pasa un nombre, actualiza esa información."""
    p, _ = Player.get_or_create(jid=jid, defaults={"name": name or number_of(jid)})
    if name and p.name == number_of(jid) and name != p.name:
        p.name = name  # actualizo el objeto que devuelvo (no solo la base) para que no quede el nombre viejo
        p.save()
    return p


def learn_name(sender, name):
    """si no tiene creado el objeto player del sender/name, lo crea."""
    if not (sender and name):
        return get_player(sender, name)


def show(score, game=None):
    """que texto mostrar para cada resultado. Si es un FAIL muestra X, si es de tipo TIEMPO pasa el score a formato hh:mm:ss o mm:ss, si no es nignuna de las dos devuelve str(score)"""
    if score >= FAIL:
        return "X"
    if game and GAMES.get(game, {}).get("tiempo"):
        h, rest = divmod(int(score), 3600)
        m, sec = divmod(rest, 60)
        return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"
    # FloatField devuelve 91.0 en vez de 91: se muestra sin ".0" si es entero
    return str(int(score)) if float(score).is_integer() else str(score)


def find_player(token):
    """busca a un jugador segun nombre en la db o jid (para matchear ft Juan o ft @juan (que envia el jid))"""
    t = token.lstrip("@").lower()
    for p in Player.select():
        if (p.name or "").lower().startswith(t) or number_of(p.jid).endswith(t):
            return p
    return None


def parse_score(raw):
    """Texto del puntaje -> int, float, FAIL (X) o None si no se entiende.

    "12" -> 12 | "X" -> FAIL | "85.5" o "85,5" -> 85.5 (hasta 2 decimales)
    "1,234" o "1.234" -> 1234 (separador de miles: grupos de 3 dígitos)
    """
    raw = raw.strip(".,").strip()  # un punto o coma de fin de oración
    if re.sub(r"\s+", " ", raw).upper() in ("X", "STUMPED", "OUT OF GUESSES"):
        return FAIL

    t = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})", raw)  # chequea que haga fullmatch con formato tiempo
    if t:  # tiempo -> segundos totales (pasa la cantidad de horas *3600 + minutos *60 + segundos)
        return (
            int(t.group(1) or 0) * 3600 + int(t.group(2)) * 60 + int(t.group(3))
        )  # groups(x) refiere al parentesis n° x que capturo el regex

    m_min = re.fullmatch(r"(?:less\s+than\s+)?(\d+)\s+minutes?", raw, re.IGNORECASE)
    if m_min:
        mins = int(m_min.group(1))
        if raw.lower().startswith("less than"):
            return max(1, mins * 60 - 1)  # ej: <10 min -> 599s (09:59)
        return mins * 60

    if re.fullmatch(r"\d+", raw):
        return int(raw)  # si son todos dígitos devuelve el int del score
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", raw):
        return int(re.sub(r"[.,]", "", raw))  # separador de miles (1,234 / 1.234): saca los separadores y devuelve int
    if re.fullmatch(r"\d+[.,]\d{1,2}", raw):
        return float(
            raw.replace(",", ".")
        )  # decimal con 1 o 2 decimales (85,5 / 85.25): cambia la coma por punto y devuelve float
    return None  # no coincide con ningún formato: el score no se entiende


def normalize_date(text):
    """'December 10, 2026' o '10 de diciembre de 2026' -> '2026-12-10'. None si no se entiende."""
    t = text.lower().strip()
    m = re.fullmatch(r"([^\W\d_]+)\s+(\d{1,2}),\s*(\d{4})", t)
    if m:
        mes, dia, anio = m.groups()
    else:
        m = re.fullmatch(r"(\d{1,2})\s+de\s+([^\W\d_]+)\s+de\s+(\d{4})", t)
        if not m:
            return None
        dia, mes, anio = m.groups()
    if mes not in MONTHS:
        return None
    return f"{int(anio):04d}-{MONTHS[mes]:02d}-{int(dia):02d}"


def parse_game(text):
    for key, g in GAMES.items():
        m = re.search(
            g["regex"], text, re.I | re.S
        )  # re.search() busca si un cierto regex (en este caso g["regex"] se encuentra en el texto que le pasamos. Devuelve  un objeto con group(0)= el texto que coincidio y group(x) el parentesis n° x que formo.  re.I ignora mayusculas/minuscuas y re.S hace que \n cuente como caracter cualquiera.
        if m:
            score = parse_score(m.group("score"))  # sirve porque en cada regex definimos los parentesis con nombre
            if score is None:
                return None  # el juego se reconoció pero el puntaje no se entiende
            puzzle = re.sub(
                r"[.,]", "", m.group("puzzle")
            )  # re.sub  reemplaza un texto por un patron dehun re.sub(busqueda, reemplazo, texto). Reemplazar por "" es igual a borrar.
            if g.get("fecha"):
                puzzle = (
                    normalize_date(m.group("puzzle")) or puzzle
                )  # y si el puzzle viene en forma de fecha se normalliza.
            return key, puzzle, score
    return None


def medal_map(scores, higher_better=False):
    """Dado una lista de resultados, arma el medallero correspondiente.Se arma un set par eliminar repetidos: como no matcheamos a personas, solo queremos ver los puntajes unicos y acomodarlos en el podio."""
    scores_unicos_ordenados = sorted({s for s in scores if s < FAIL}, reverse=higher_better)
    top = scores_unicos_ordenados[:3]
    medallero: dict[float, str] = {}
    for i in range(len(top)):
        medallero[top[i]] = MEDALS[i]
    return medallero


def best_score(game, player=None):
    """Mejor puntaje válido (sin fallos) guardado de un juego, global o de un jugador. None si no hay."""
    agg = fn.MAX(Result.score) if higher_is_better(game) else fn.MIN(Result.score)
    q = Result.select(agg).where((Result.game == game) & (Result.score < FAIL))
    if player is not None:
        q = q.where(Result.player == player)
    return q.scalar()


def is_better(new, old, game):
    """¿new supera a old? Sin marca anterior no hay récord que romper; un empate tampoco cuenta."""
    if old is None:
        return False
    return new > old if higher_is_better(game) else new < old


def handle_result(sender, name, text, mentions):
    parsed = parse_game(text)

    if (
        not parsed
    ):  # si no logro parsear el mensaje a un resultado real, chequea si puede ser un probelma de formato (detecta el nombre de un jeugo cargado en el mensaje) o si el mensjae parece un resultado pero no conoce el juego y devuelve el mensaje de error correspondietne.
        low = text.lower()
        for g in GAMES.values():
            if g["nombre"].lower() in low and looks_like_result(text):
                return (
                    f"⚠️ Hay algun error en el mensaje y no puedo leer el resultado de tu {g['nombre']} de hoy."
                    " Revisa el mensaje (que aparezca tal cual lo pega el juego) y reintentalo."
                )
        if looks_like_result(text):
            return (
                "⚠️ Parece un resultado pero no conozco ese juego. "
                f"Con !listdles ves los que conozco. Pingea a {ADMIN} si queres que agreguemos uno."
            )
        return None

    game, puzzle, score = parsed
    me = get_player(sender, name)
    day = today()

    # ft: "ft Juan", "ft @Juan y Ana", o menciones de WhatsApp
    partners, unknown = {}, []
    m = re.search(r"(?im)\bft\.?[ :]+(.+)$", text)
    if m:
        for w in re.split(r"[,\s&+]+", m.group(1)):
            if not w or w.lower() == "y":
                continue
            p = find_player(w)
            if p and p.id != me.id:
                partners[p.id] = p
            elif not p:
                unknown.append(w)
    for jid in mentions or []:
        if jid != sender:
            p = get_player(jid)
            partners[p.id] = p
    unknown = [
        u for u in unknown if not any(pp.name.lower().startswith(u.lstrip("@").lower()) for pp in partners.values())
    ]

    is_ft = 1 if partners else 0
    group = [me] + list(partners.values())

    prev_global = best_score(game)  # antes de insertar nada
    prev_personal = {}
    inserted = []
    for p in group:
        prev_personal[p.id] = best_score(game, p)
        others = ", ".join(x.name for x in group if x.id != p.id)
        _, creado = Result.get_or_create(
            player=p,
            game=game,
            puzzle=puzzle,
            defaults={"day": day, "score": score, "is_ft": is_ft, "ft_with": others},
        )
        if creado:
            inserted.append(p)

    gname = GAMES[game]["nombre"]
    if not inserted:
        return f"⚠️ Ya tenía cargado tu {gname} #{puzzle}, no lo pisé."
    msgs = []
    skipped = [p.name for p in group if p not in inserted]
    if skipped:
        msgs.append(f"⚠️ {', '.join(skipped)} ya tenía(n) cargado este juego, no lo pisé.")
    if unknown:
        msgs.append(f"⚠️ No conozco a: {', '.join(unknown)} " "(tiene que haber mandado algún resultado antes).")

    # récords: global (de todos los jugadores) o personal (solo si no fue global)
    if score < FAIL:
        if is_better(score, prev_global, game):
            msgs.append(
                f"🏆 ¡Nuevo record global en {gname}!\n De {unir([p.name for p in inserted])} "
                f"con {show(score, game)} (antes: {show(prev_global, game)})."
            )
        else:
            for p in inserted:
                if is_better(score, prev_personal[p.id], game):
                    msgs.append(
                        f"⭐ ¡Nuevo record personal de {p.name} en {gname}: {show(score, game)}! "
                        f"(antes: {show(prev_personal[p.id], game)})"
                    )
    # match: >=2 personas, mismo puntaje, sin ft, y no es un fallo
    if not is_ft and score < FAIL:
        same = list(
            Result.select(Result, Player)
            .join(Player)
            .where((Result.game == game) & (Result.puzzle == puzzle) & (Result.score == score) & (Result.is_ft == 0))
        )
        if len(same) >= 2:
            msgs.append(
                f"🎯 ¡MATCH en {gname}! " f"{' y '.join(r.player.name for r in same)} sacaron {show(score, game)}."
            )
    return "\n".join(msgs) or None


def streaks(days):
    """tomando una lista de dias que jugo, devuelve una tupla (racha, mejor_racha)"""
    # 1) Paso los textos a fechas, sin repetidas, y las ordeno de la más vieja a la más nueva
    fechas = []
    for texto in days:
        fecha = date.fromisoformat(texto)
        if fecha not in fechas:
            fechas.append(fecha)
    fechas.sort()

    # Si nunca jugó, no hay racha
    if len(fechas) == 0:
        return 0, 0

    # 2) Recorro las fechas contando cuántos días seguidos hay
    racha = 1  # racha que estoy contando ahora
    mejor_racha = 1  # la racha más larga que vi
    for i in range(1, len(fechas)):
        dias_de_diferencia = (fechas[i] - fechas[i - 1]).days
        if dias_de_diferencia == 1:
            racha = racha + 1  # jugó al día siguiente: sigue la racha
        else:
            racha = 1  # se salteó días: empieza una racha nueva
        if racha > mejor_racha:
            mejor_racha = racha

    # 3) Al terminar el bucle, "racha" es la racha en la que termina la última fecha.
    #    Pero solo cuenta como "actual" si jugó hoy o ayer.
    ultima_fecha = fechas[-1]
    dias_sin_jugar = (date.fromisoformat(today()) - ultima_fecha).days
    if dias_sin_jugar > 1:
        return 0, mejor_racha

    return racha, mejor_racha


def unir(nombres):
    # ["Ana"] -> "Ana" | ["Ana", "Juan"] -> "Ana y Juan" | ["A", "B", "C"] -> "A, B y C"
    if len(nombres) <= 1:
        return "".join(nombres)
    return ", ".join(nombres[:-1]) + " y " + nombres[-1]


def lista(items):
    """['a', 'b'] -> '• a\n• b'"""
    return "\n".join(f"• {i}" for i in items)


def linea_de_empate(rows):
    """rows: los resultados que tienen el mismo puntaje."""
    equipos = []
    vistos = set()
    for r in rows:
        nombres = {r.player.name}
        if r.is_ft:
            nombres |= set(r.ft_with.split(", "))  # ft_with = "Paula" o "Paula, Beto"
        clave = frozenset(nombres)
        if clave not in vistos:  # Ana y Paula son dos filas pero un solo equipo
            vistos.add(clave)
            equipos.append(" ft ".join(sorted(nombres)))
    return unir(equipos)


# _________________________COMANDOS___________________


def cmd_listdles():
    """devuelve todos los juegos que conoce con su link"""
    return "🎮 Juegos que conozco:\n" + "\n".join(f"• {g['nombre']} - {g['weblink']}" for g in GAMES.values())


def cmd_resumen(day=None, game=None):
    """Muestra un resumen del día de todos los juegos (todos los scores guardados de mejor a mayor)"""
    day = day or today()

    if game:
        results = list(Result.select(Result, Player).join(Player).where((Result.day == day) & (Result.game == game)))
    else:
        results = list(Result.select(Result, Player).join(Player).where(Result.day == day))
    if not results:
        return "Todavía no hay resultados hoy 🙈" if day == today() else f"No hay resultados del {day} 🙈"
    out = [f"📊 Resumen {'de hoy' if day == today() else 'de ayer'} ({day})"]
    for game in GAMES:
        g = [r for r in results if r.game == game]
        if not g:
            continue
        hb = higher_is_better(game)
        # los fallos van al final en los dos sentidos
        g.sort(key=lambda r: (r.score >= FAIL, -r.score if hb else r.score, r.player.name))
        multi = len({r.player_id for r in g}) >= 2
        medals = medal_map((r.score for r in g), hb) if multi else {}
        out.append(f"\n*{GAMES[game]['nombre']}* #{g[0].puzzle}")
        por_puntaje = {}
        for r in g:
            por_puntaje.setdefault(r.score, []).append(r)
        for puntaje, grupo in por_puntaje.items():
            medal = medals.get(puntaje, "▫️")
            out.append(f"{medal} {linea_de_empate(grupo)}: {show(puntaje, game)}")
    return "\n".join(out)


def cmd_resumen_historico(game=None):
    """Muestra un resumen hisotricos todos los juegos (top 10 scores guardados de mejor a mayor)"""
    if game:
        results = list(Result.select(Result, Player).join(Player).where(Result.game == game))
    else:
        results = list(Result.select(Result, Player).join(Player))
    if not results:
        return "Todavía no hay resultados 🙈"
    out = ["📊 Resumen historico"]
    for game in GAMES:
        g = [r for r in results if r.game == game]
        if not g:
            continue
        hb = higher_is_better(game)
        # los fallos van al final en los dos sentidos
        g.sort(key=lambda r: (r.score >= FAIL, -r.score if hb else r.score, r.player.name))
        g = g[:10]
        multi = len({r.player_id for r in g}) >= 2
        medals = medal_map((r.score for r in g), hb) if multi else {}
        out.append(f"\n*{GAMES[game]['nombre']}*")  # sin "#puzzle": el top mezcla partidas de distintos días
        por_puntaje = {}
        for r in g:
            por_puntaje.setdefault(r.score, []).append(r)
        for puntaje, grupo in por_puntaje.items():
            medal = medals.get(puntaje, "▫️")
            out.append(f"{medal} {linea_de_empate(grupo)}: {show(puntaje, game)}")
    return "\n".join(out)


def cmd_stats(sender, arg):
    """Detalle de un jugador. Sin nombre: el de quien escribe."""
    if len(arg.split()) == 0:
        p = Player.get_or_none(Player.jid == sender)
        if not p and sender:
            p = find_player(number_of(sender))
        if not p:
            return "Todavía no tenés partidas cargadas."
    else:
        p = find_player(arg.split()[0])
        if not p:
            return f"No encuentro a '{arg}'"

    filas = list(Result.select().where(Result.player == p))
    total = len(filas)

    # medallas: escalón denso por puzzle (respeta mayor_es_mejor), solo con >=2 jugadores y sin contar fallos
    # matches: otro jugador con el mismo puntaje, ninguno de los dos por ft
    medallero = {m: 0 for m in MEDALS}
    matches = 0
    for r in filas:
        if r.game not in GAMES or r.score >= FAIL:
            continue
        otros = list(Result.select().where((Result.game == r.game) & (Result.puzzle == r.puzzle)))
        if len({o.player_id for o in otros}) >= 2:
            medal = medal_map([o.score for o in otros], higher_is_better(r.game)).get(r.score)
            if medal:
                medallero[medal] += 1
        if not r.is_ft and any(o.player_id != r.player_id and not o.is_ft and o.score == r.score for o in otros):
            matches += 1

    hoy = {r.game for r in filas if r.day == today()}
    faltan = [
        f"{GAMES[g]['nombre']} ({GAMES[g]['weblink']})" if GAMES[g].get("weblink") else GAMES[g]["nombre"]
        for g in GAMES
        if g not in hoy
    ]

    racha, mejor_racha = streaks(r.day for r in filas)
    racha_juego = []
    for g in GAMES:
        c, _ = streaks(r.day for r in filas if r.game == g)
        if c:
            racha_juego.append(f"{GAMES[g]['nombre']} {c}")

    records = []
    for g in GAMES:
        validos = [r.score for r in filas if r.game == g and r.score < FAIL]
        if validos:
            best = max(validos) if higher_is_better(g) else min(validos)
            records.append(f"{GAMES[g]['nombre']} {show(best, g)}")

    out = [
        f"👤 *{p.name}*",
        f"Partidas jugadas (históricas): {total}",
        "  ".join(f"{m} {n}" for m, n in medallero.items()),
        f"🎯 Matches históricos: {matches}",
        f"🔥 Racha: {racha} día(s) (mejor: {mejor_racha})",
        ("⏳ Falta jugar hoy:\n" + lista(faltan)) if faltan else "⏳ Falta jugar hoy: nada, cebadito",
        "",
    ]
    if racha_juego:
        out.append("🗓️ Racha por juego:\n" + lista(racha_juego) + "\n")
    out.append("🏆 Records:\n" + (lista(records) or "—"))
    return "\n".join(out)


def cmd_nombre(sender, arg):
    arg = arg.strip()
    if not arg:
        return "Usá: !nombre <como querés que te llame>"
    if len(arg) > 30:
        return "Ese nombre es muy largo (máximo 30 caracteres)."
    p = get_player(sender)  # lo crea si todavía no existe (update_name solo actualiza uno existente)
    p.name = arg
    p.save()
    return f"Listo, ahora sos {arg} 👍"


def cmd_ayuda():
    return (
        "- *!ayuda* : este mismo mensaje.\n"
        "- *!juegos* :lista de los juegos disponibles.\n"
        "- *!resumen* : resumen de todos los jugadores de hoy. *!resumen ayer* muestra el resumen del día anterior y *!resumen historico* el top 10 de resultados históricos de cada juego.\n"
        "- *!<juego>* _(ej: !wordle)_ : resumen de hoy de ese juego. *!<juego> ayer* muestra el resumen del día anterior y *!<juego> historico* el top 10 de resultados históricos de ese juego.\n"
        "Comandos de juegos: " + ", ".join(f"!{g}" for g in GAMES) + "\n"
        "- *!stats <nombre>*, te paso el detalle al día de hoy de algún jugador. Inlcuye tambien que juegos le faltan jugar hoy y los resultados de los que ya jugó. Podés omitir el nombre para preguntar el tuyo.\n"
        "- *!nombre <nombre>*, cambiás cómo te llama el bot y bajo que nombre se guardan tus resulados.\n"
    )


def handle(sender, name, text, mentions=()):
    """Devuelve el texto a responder, o None si no hay nada que decir."""

    learn_name(sender, name)
    m = re.match(r"^[!/](\w+)\s*(.*)$", text.strip(), re.S)
    if m:
        cmd, arg = m.group(1).lower(), m.group(2).strip().lower()
        if cmd == "resumen":
            if arg == "ayer":
                return cmd_resumen(yesterday())
            elif arg in ("historico", "histórico"):
                return cmd_resumen_historico()
            return cmd_resumen()
        if cmd in ("listdles", "juegos"):
            return cmd_listdles()
        if cmd == "stats":
            return cmd_stats(sender, arg)
        if cmd == "nombre":
            return cmd_nombre(sender, m.group(2).strip())  # con las mayúsculas originales
        if cmd == "ayuda":
            return cmd_ayuda()
        if cmd in GAMES:
            if arg == "ayer":
                return cmd_resumen(yesterday(), cmd)
            elif arg in ("historico", "histórico"):
                return cmd_resumen_historico(cmd)
            return cmd_resumen(today(), cmd)
        return None
    return handle_result(sender, name, text, mentions)


# -----------------------webhook------------------
try:
    import requests
    from fastapi import FastAPI, Request

    async def daily_summary_loop():
        hh, mm = map(int, SUMMARY_TIME.split(":"))
        while True:
            now = datetime.now(TZ)
            target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
            await asyncio.sleep((target - now).total_seconds())
            try:
                text = await asyncio.to_thread(cmd_resumen)
                if GROUP_ID and not text.startswith("Todavía no"):
                    await asyncio.to_thread(send, GROUP_ID, text)
            except Exception:
                traceback.print_exc()

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(daily_summary_loop())
        yield
        task.cancel()

    app = FastAPI(lifespan=lifespan)

    def send(chat_id, text):
        headers = {"X-Api-Key": WAHA_API_KEY} if WAHA_API_KEY else {}
        try:
            r = requests.post(
                f"{WAHA_URL}/api/sendText",
                headers=headers,
                timeout=15,
                json={"session": WAHA_SESSION, "chatId": chat_id, "text": text},
            )
            print("ENVIO:", r.status_code, r.text[:200])
        except requests.RequestException as e:
            print("ERROR al enviar:", e)

    def _pick_name(p):
        d = p.get("_data") or {}
        return d.get("notifyName") or d.get("pushName") or p.get("pushName") or p.get("notifyName") or None

    @app.post("/webhook")
    async def webhook(req: Request):
        # temporal
        body = await req.json()
        print("RAW:", body)
        p = body.get("payload") or {}
        chat = p.get("from", "") or p.get("chatId") or ((p.get("_data") or {}).get("key") or {}).get("remoteJid")
        if p.get("fromMe"):
            return {"ok": True}
        sender = p.get("participant") or p.get("author") or (p.get("_data") or {}).get("author") or chat
        name = _pick_name(p)
        mentions = p.get("mentionedIds") or (p.get("_data") or {}).get("mentionedJidList") or []
        print(
            "MSG:",
            {"chat": chat, "sender": sender, "name": name, "mentions": mentions, "body": (p.get("body") or "")[:60]},
        )
        try:
            reply = handle(sender, name, p.get("body") or "", mentions)
        except Exception:  # un mensaje raro no debe tirar el webhook ni hacer que WAHA reintente
            traceback.print_exc()
            return {"ok": True}
        print("REPLY:", repr(reply))
        if reply:
            send(chat, reply)
        return {"ok": True}

except ImportError:  # permite testear handle() sin instalar nada
    pass
