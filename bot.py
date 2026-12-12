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
from pathlib import Path

env = Path(__file__).resolve().parent/".env"
if env.exists():
    for k,v in (line.split("=",1) for line in env.read_text().splitlines() if "=" in line and not line.lstrip().startswith("#")):
        os.environ[k.strip()]=v.strip().strip("''").strip('""')
ADMIN = os.getenv("ADMIN_NAME", "el admin")
TZ = ZoneInfo("America/Argentina/Buenos_Aires")
DB_PATH = os.getenv("DB_PATH", "dledles.db")
WAHA_URL = os.getenv("WAHA_URL", "http://localhost:3000")
WAHA_SESSION = os.getenv("WAHA_SESSION", "default")
WAHA_API_KEY = os.getenv("WAHA_API_KEY", "")
GROUP_ID = os.getenv("GROUP_ID", "")  # ej: 120363...@g.us ; vacío = cualquier grupo

FAIL = 10**6  # puntaje interno de "no lo resolvió" (X); nunca gana medalla ni entra en rankings
SUMMARY_TIME = os.getenv("SUMMARY_TIME", "23:58")  # HH:MM, hora de Argentina
# ---------------------------------------------------------------------------
# JUEGOS: para agregar uno nuevo, sumá una entrada con un regex con grupos
# nombrados (?P<puzzle>...) y (?P<score>...).
# La clave tiene que ir en minúsculas, sin acentos ni símbolos: es lo que se
# escribe en el comando (!wordle, !sizeitup, !minicriptico...).
# "mayor_es_mejor": True si gana el puntaje más alto (ej: Perceptle).
# Sin la clave, gana el puntaje más bajo (intentos).
# ---------------------------------------------------------------------------
GAMES = {
    "wordle": {
        "nombre": "Wordle",
        "regex": r"wordle\D+(?P<puzzle>[\d.,]+)\s+(?P<score>[1-6X])/6",
        "weblink": "https://www.nytimes.com/games/wordle/index.html",
    },
    "pedantle": {
        "nombre": "Pedantle",
        "regex": r"pedantle\D+#(?P<puzzle>[\d.,]+)\D+(?P<score>[\d.,]+)\D+",
        "weblink": "https://pedantle.certitudes.org/",
    },
    "krillion": {
        "nombre": "Krillion",
        "regex": r"Krillion\s+#(?P<puzzle>[\d.,]+)\D+(?P<score>[\d.,]+)",
        "mayor_es_mejor": True,
        "weblink": "https://krillion.io/",
    },
    "perceptle": {
        "nombre": "Perceptle",
        "regex": r"Perceptle\s+#(?P<puzzle>[\d.,]+)\D+(?P<score>[\d.,]+)\D+",
        "mayor_es_mejor": True,
        "weblink": "https://perceptle.com/",
    },
    "pedantango": {
        "nombre": "Pedantango",
        "regex": r"Pedantango\s+#(?P<puzzle>[\d.,]+)\D+(?P<score>[\d.,]+)\D+",
        "weblink": "https://pedantango.compil.ar/",
    },
    "4x3": {
        "nombre": "4x3",
        "regex": (
            r"(?P<puzzle>[A-Za-z]+\s+\d{1,2},\s*\d{4}|\d{1,2}\s+de\s+[^\W\d_]+\s+de\s+\d{4})"
            r"\s+(?P<score>\d+)\s*points?\b"
        ),
        "mayor_es_mejor": True,
        "fecha": True,
        "weblink": "https://www.hankgreen.com/fourbythree/",
    },
    "sizeitup": {
        "nombre": "Size it Up",
        "regex": r"Size\s+It\s+Up\s+#(?P<puzzle>\d+)\s+Score:\s*(?P<score>\d+)/500",
        "mayor_es_mejor": True,
        "weblink": "https://magnitudle.com/size-it-up",
    },
    "poople": {
        "nombre": "Poople",
        "regex": r"Poople\s+#(?P<puzzle>[\d.,]+)\s+(?P<score>\d+|X)\s*/\s*\d+",
        "weblink": "poople.io",
    },
    "boludle": {
        "nombre": "Boludle",
        "regex": r"Boludle\D+#(?P<puzzle>[\d.,]+)\s+(?P<score>[1-6X])/6",
        "weblink": "https://www.boludle.com/",
    },
    "cluesbysam": {
        "nombre": "Clues by Sam",
        "regex": (
            r"#CluesBySam,\s*(?P<puzzle>[A-Za-z]+\s+\d{1,2}\w*\s+\d{4}\s*\([^)]+\))"
            r".*?\b(?:in\s+)?(?P<score>(?:\d+:)?\d{1,2}:\d{2}|(?:less\s+than\s+)?\d+\s+minutes?)\b"
        ),
        "tiempo": True,
        "weblink": "https://cluesbysam.com/",
    },
    "metazooa": {
        "nombre": "Metazooa",
        "regex": r"Animal\D*#(?P<puzzle>[\d.,]+).*?\b(?:was|in)\s+(?P<score>stumped|\d+)\b",
        "weblink": "https://metazooa.com/play/daily",
    },
    "huedle": {
        "nombre": "Huedle",
        "regex": r"\bHuedle\s+#(?P<puzzle>[\d.,]+).*?⭐\s*(?P<score>[\d.,]+)\s*/\s*1000",
        "mayor_es_mejor": True,
        "weblink": "https://www.huedle.uk/",
    },
    "minicriptico": {
        "nombre": "Mini Críptico",
        "regex": r"Mini\s+Cr[ií]ptico\s+#(?P<puzzle>[\d.,]+).*?⛳\s*(?P<score>\d+)\s+ayudas?",
        "weblink": "https://minicriptico.com",
    },
    "maptap": {
        "nombre": "MapTap",
        "regex": r"maptap\.gg\s+(?P<puzzle>[A-Za-z]+\s+\d{1,2}(?:\s*,\s*\d{4})?).*?Final\s+score:\s*(?P<score>[\d.,]+)",
        "mayor_es_mejor": True,
        "weblink": "https://www.maptap.gg",
    },
    "chainle": {
        "nombre": "Chainle",
        "regex": r"\bChainle\s+#(?P<puzzle>[\d.,]+).*?Beat\s+(?P<score>[\d.,]+)\s*%",
        "mayor_es_mejor": True,
        "weblink": "https://chainle.io",
    },
    "catfishing": {
        "nombre": "Catfishing",
        "regex": r"catfishing\.net\s*#(?P<puzzle>[\d.,]+)\s*-\s*(?P<score>\d+|X)\s*/\s*\d+",
        "weblink": "https://catfishing.net",
    },
}


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS players(
        id INTEGER PRIMARY KEY, jid TEXT UNIQUE, name TEXT);
    CREATE TABLE IF NOT EXISTS results(
        id INTEGER PRIMARY KEY,
        player_id INTEGER NOT NULL REFERENCES players(id),
        game TEXT NOT NULL, puzzle TEXT NOT NULL, day TEXT NOT NULL,
        score INTEGER NOT NULL, is_ft INTEGER NOT NULL DEFAULT 0,
        ft_with TEXT DEFAULT '',
        UNIQUE(player_id, game, puzzle));
    """)
    return con


DAY_CUTOFF_HOUR = 2  # antes de esta hora cuenta como el día anterior


def today():
    return (datetime.now(TZ) - timedelta(hours=DAY_CUTOFF_HOUR)).date().isoformat()


def yesterday():
    return (date.fromisoformat(today()) - timedelta(days=1)).isoformat()


MEDALS = ["🥇", "🥈", "🥉"]


def lower_is_better(game):
    return not GAMES.get(game, {}).get("mayor_es_mejor", False)


def medal_map(scores, lower_better=True):
    """scores: puntajes de un puzzle. Devuelve {puntaje: medalla}.
    Los empates comparten medalla y los fallos (>= FAIL) no entran."""
    ok = sorted({s for s in scores if s < FAIL}, reverse=not lower_better)
    return {s: MEDALS[i] for i, s in enumerate(ok[:3])}


def show(score, game=None):
    if score >= FAIL:
        return "X"
    if game and GAMES.get(game, {}).get("tiempo"):
        h, rest = divmod(int(score), 3600)
        m, sec = divmod(rest, 60)
        return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"
    return str(score)


def number_of(jid):
    return re.sub(r"\D", "", jid.split("@")[0]) if jid else ""


def learn_name(con, sender, name):
    if not (sender and name):
        return
    get_player(con, sender, name)


def get_player(con, jid, name=None):
    row = con.execute("SELECT * FROM players WHERE jid=?", (jid,)).fetchone()
    if row is None:
        con.execute("INSERT INTO players(jid, name) VALUES(?,?)", (jid, name or number_of(jid)))
        con.commit()
        return con.execute("SELECT * FROM players WHERE jid=?", (jid,)).fetchone()
    if name and row["name"] == number_of(jid) and name != row["name"]:
        con.execute("UPDATE players SET name=? WHERE id=?", (name, row["id"]))
        con.commit()
        row = con.execute("SELECT * FROM players WHERE id=?", (row["id"],)).fetchone()
    return row


def find_player(con, token):
    t = token.lstrip("@").lower()
    for p in con.execute("SELECT * FROM players"):
        if p["name"].lower().startswith(t) or number_of(p["jid"]).endswith(t):
            return p
    return None


def parse_score(raw):
    """Texto del puntaje -> int, float, FAIL (X) o None si no se entiende.

    "12" -> 12 | "X" -> FAIL | "85.5" o "85,5" -> 85.5 (hasta 2 decimales)
    "1,234" o "1.234" -> 1234 (separador de miles: grupos de 3 dígitos)
    """
    raw = raw.strip(".,").strip()  # un punto o coma de fin de oración
    if raw.upper() in ("X", "STUMPED"):
        return FAIL

    t = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})", raw)
    if t:  # tiempo -> segundos
        return int(t.group(1) or 0) * 3600 + int(t.group(2)) * 60 + int(t.group(3))

    m_min = re.fullmatch(r"(?:less\s+than\s+)?(\d+)\s+minutes?", raw, re.IGNORECASE)
    if m_min:
        mins = int(m_min.group(1))
        if raw.lower().startswith("less than"):
            return max(1, mins * 60 - 1)  # ej: <10 min -> 599s (09:59)
        return mins * 60

    if re.fullmatch(r"\d+", raw):
        return int(raw)
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", raw):
        return int(re.sub(r"[.,]", "", raw))
    if re.fullmatch(r"\d+[.,]\d{1,2}", raw):
        return float(raw.replace(",", "."))
    return None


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
        m = re.search(g["regex"], text, re.I | re.S)
        if m:
            score = parse_score(m.group("score"))
            if score is None:
                return None  # el juego se reconoció pero el puntaje no se entiende
            puzzle = re.sub(r"[.,]", "", m.group("puzzle"))
            if g.get("fecha"):
                puzzle = normalize_date(m.group("puzzle")) or puzzle
            return key, puzzle, score
    return None


# ------------------------------- resultados --------------------------------
RESULT_EMOJI = r"[🟩🟨⬛⬜🟦🟥🟧🟪🟫]"


def looks_like_result(text):
    """¿Parece que pegaron un resultado, y no que charlan sobre un juego?
    Un resultado tiene un "#123", un "4/6" o una grilla de emojis."""
    return bool(re.search(r"#\s*\d|\d\s*/\s*\d", text) or len(re.findall(RESULT_EMOJI, text)) >= 4)


def handle_result(con, sender, name, text, mentions):

    parsed = parse_game(text)
    if not parsed:
        low = text.lower()
        for g in GAMES.values():
            if g["nombre"].lower() in low and looks_like_result(text):
                return (
                    f"⚠️ Hay algun error en el mensaje y no puedo leer el resultado de tu {g['nombre']} de hoy."
                    " Revisa el mensaje (que aparezca tal cual lo pega el juego) y reintentalo"
                )
        if len(re.findall(RESULT_EMOJI, text)) >= 4:
            return (
                "⚠️ Parece un resultado pero no conozco ese juego. "
                f"Con !juegos ves los que conozco. Pingea a {ADMIN} si queres que agreguemos uno."
            )
        return None
    game, puzzle, score = parsed
    me = get_player(con, sender, name)

    # ft: "ft Juan", "ft @Juan y Ana", o menciones de WhatsApp
    partners, unknown = {}, []
    m = re.search(r"(?im)\bft\.?[ :]+(.+)$", text)
    if m:
        for w in re.split(r"[,\s&+]+", m.group(1)):
            if not w or w.lower() == "y":
                continue
            p = find_player(con, w)
            if p and p["id"] != me["id"]:
                partners[p["id"]] = p
            elif not p:
                unknown.append(w)
    for jid in mentions or []:
        if jid != sender:
            p = get_player(con, jid)
            partners[p["id"]] = p
    unknown = [
        u for u in unknown if not any(pp["name"].lower().startswith(u.lstrip("@").lower()) for pp in partners.values())
    ]

    is_ft = 1 if partners else 0
    group = [me] + list(partners.values())
    day = today()
    inserted = []
    for p in group:
        others = ", ".join(x["name"] for x in group if x["id"] != p["id"])
        cur = con.execute(
            "INSERT OR IGNORE INTO results(player_id,game,puzzle,day,score,is_ft,ft_with)" " VALUES(?,?,?,?,?,?,?)",
            (p["id"], game, puzzle, day, score, is_ft, others),
        )
        if cur.rowcount:
            inserted.append(p)
    con.commit()

    gname = GAMES[game]["nombre"]
    if not inserted:
        return f"⚠️ Ya tenía cargado tu {gname} #{puzzle}, no lo pisé."

    msgs = []
    skipped = [p["name"] for p in group if p not in inserted]
    if skipped:
        msgs.append(f"⚠️ {', '.join(skipped)} ya tenía(n) cargado este juego, no lo pisé.")
    if unknown:
        msgs.append(f"⚠️ No conozco a: {', '.join(unknown)} " "(tiene que haber mandado algún resultado antes).")

    # match: >=2 personas, mismo puntaje, sin ft, y no es un fallo
    if not is_ft and score < FAIL:
        same = con.execute(
            "SELECT p.name FROM results r JOIN players p ON p.id=r.player_id "
            "WHERE r.game=? AND r.puzzle=? AND r.score=? AND r.is_ft=0",
            (game, puzzle, score),
        ).fetchall()
        if len(same) >= 2:
            msgs.append(
                f"🎯 ¡MATCH en {gname}! " f"{' y '.join(r['name'] for r in same)} sacaron {show(score, game)}."
            )
    return "\n".join(msgs) or None


# --------------------------------- comandos --------------------------------
def streaks(days):
    """days: fechas 'YYYY-MM-DD' en las que jugó. Devuelve (racha_actual, mejor_racha).
    La racha actual no se corta hasta que pasa un día entero sin jugar."""
    ds = sorted({date.fromisoformat(d) for d in days})
    if not ds:
        return 0, 0
    best = run = 1
    for a, b in zip(ds, ds[1:]):
        run = run + 1 if (b - a).days == 1 else 1
        best = max(best, run)
    if (date.fromisoformat(today()) - ds[-1]).days > 1:
        return 0, best
    cur = 1
    for i in range(len(ds) - 1, 0, -1):
        if (ds[i] - ds[i - 1]).days == 1:
            cur += 1
        else:
            break
    return cur, best


def cmd_ayuda(con):
    return (
        "- *!ayuda* : este mismo mensaje.\n"
        "- *!juegos* : lista de los juegos que conozco.\n"
        "- *!resumen* : resumen de resultados de todos los jugadores/juegos de hoy. Con *!resumen ayer*,  resumen del día anterior. *!resumen historico*, el top 5 histórico de cada juego.\n"
        "- *!<juego>* _(ej: !wordle)_ : resumen de hoy, de todos los jugadores, de ese juego. *!<juego> ayer* , el del día anterior. *!<juego> historico* , el top 10 histórico de ese juego.\n"
        "- Comandos de juegos: " + ", ".join(f"!{g}" for g in GAMES) + "\n"
        "- *!detalle <nombre>*: detalle de hoy de algún jugador. Podés omitir el nombre para preguntar el tuyo.\n |Incluye:partias totatles, medallero historico, matches historicos, racha, falta jugar hoy, reusltados d ehoy, records.\n"
        "- *!nombre <nombre>*, cambiás cómo te llamo.\n"
    )


def cmd_juegos(con):
    games= [f"- {GAMES[g]['nombre']} ({GAMES[g]['weblink']})" if GAMES[g].get("weblink") else GAMES[g]["nombre"]
        for g in GAMES]
    return "🎮 Juegos que conozco:\n" + "\n".join(games)


def _linea(r, game):
    ft = f" (ft {r['ft_with']})" if r["is_ft"] else ""
    return f"{r['name']}: {show(r['score'], game)}{ft}"


def _bloque_juego(g, game):
    """Resultados de UN juego en UN día, ordenados y con medallas."""
    lb = lower_is_better(game)
    # los fallos van al final en los dos sentidos
    g = sorted(g, key=lambda r: (r["score"] >= FAIL, r["score"] if lb else -r["score"], r["name"]))
    multi = len({r["player_id"] for r in g}) >= 2
    medals = medal_map((r["score"] for r in g), lb) if multi else {}
    out = [f"\n*{GAMES[game]['nombre']}* #{g[0]['puzzle']}"]
    out += [f"{medals.get(r['score'], '▫️')} {_linea(r, game)}" for r in g]
    return out


TOP_JUEGO = 10    # !<juego> historico
TOP_GENERAL = 5   # !resumen historico (por cada juego)


def _historico(con, game=None, limite=TOP_GENERAL):
    """Los `limite` mejores puntajes de cada juego (respeta mayor_es_mejor).
    Los fallos no entran; los empates se desempatan por fecha (el más viejo primero).
    Cada juego arranca con una línea de título."""
    sql = "SELECT r.*, p.name FROM results r JOIN players p ON p.id=r.player_id WHERE r.score<?"
    args = [FAIL]
    if game:
        sql += " AND r.game=?"
        args.append(game)
    rows = con.execute(sql, args).fetchall()

    out = []
    for gk in ([game] if game else GAMES):
        g = [r for r in rows if r["game"] == gk]
        if not g:
            continue
        lb = lower_is_better(gk)
        g.sort(key=lambda r: (r["score"] if lb else -r["score"], r["day"], r["name"]))
        g = g[:limite]
        medals = medal_map((r["score"] for r in g), lb)  # los empates comparten medalla
        out.append(f"\n*{GAMES[gk]['nombre']}*")
        out += [f"{medals.get(r['score'], '▫️')} {r['day']} #{r['puzzle']} · {_linea(r, gk)}" for r in g]
    return out


def cmd_resumen(con, day=None, game=None, historico=False):
    """
    cmd_resumen(con)                                -> resumen de hoy, todos los juegos
    cmd_resumen(con, yesterday())                   -> resumen de ayer
    cmd_resumen(con, game="wordle")                 -> hoy de ese juego
    cmd_resumen(con, game="wordle", historico=True) -> top 10 de ese juego
    cmd_resumen(con, historico=True)                -> top 5 de cada juego
    """
    day = day or today()
    cuando = "de hoy" if day == today() else "de ayer"

    if historico:
        limite = TOP_JUEGO if game else TOP_GENERAL
        out = _historico(con, game, limite)
        if not out:
            return "Todavía no hay resultados 🙈"
        if game:
            titulo = f"{GAMES[game]['nombre']}: top {limite} histórico"
            out = out[1:]  # saco el título interno del juego, ya está arriba
        else:
            titulo = f"Top {limite} histórico por juego"
        return "\n".join([f"📊 {titulo}"] + out)

    sql = ("SELECT r.*, p.name FROM results r JOIN players p ON p.id=r.player_id "
           "WHERE r.day=?")
    args = [day]
    if game:
        sql += " AND r.game=?"
        args.append(game)
    rows = con.execute(sql + " ORDER BY r.game, p.name", args).fetchall()

    if not rows and not game:
        return "Todavía no hay resultados hoy 🙈" if day == today() else f"No hay resultados del {day} 🙈"

    titulo = GAMES[game]["nombre"] if game else "Resumen"
    out = [f"📊 {titulo} {cuando} ({day})"]
    if not rows:  # solo pasa con game
        out.append(f"Todavía no hay resultados {cuando} 🙈")
    for gk in GAMES:
        g = [r for r in rows if r["game"] == gk]
        if g:
            out += _bloque_juego(g, gk)
    return "\n".join(out)


def cmd_detalle(con, sender, arg):
    if len(arg.split()) == 0:
        p = con.execute("SELECT * FROM players WHERE jid=?", (sender,)).fetchone()
        if not p and sender:
            p = find_player(con, number_of(sender))
    else:
        p = find_player(con, arg.split()[0])
    if not p:
        return f"No encuentro a '{arg}'"
    pid = p["id"]
    total = con.execute("SELECT COUNT(*) c FROM results WHERE player_id=?", (pid,)).fetchone()["c"]
    por_juego = con.execute(
        "SELECT game, COUNT(*) c, "
        "MIN(CASE WHEN score<? THEN score END) lo, MAX(CASE WHEN score<? THEN score END) hi "
        "FROM results WHERE player_id=? GROUP BY game",
        (FAIL, FAIL, pid),
    ).fetchall()

    # medallas: escalón denso por puzzle (respeta mayor_es_mejor), solo con >=2 jugadores y sin contar fallos
    medallero = {m: 0 for m in MEDALS}
    por_puzzle = {}
    for r in con.execute(
        "SELECT o.game, o.puzzle, o.player_id, o.score FROM results o "
        "WHERE EXISTS (SELECT 1 FROM results m WHERE m.player_id=? "
        "AND m.game=o.game AND m.puzzle=o.puzzle)",
        (pid,),
    ):
        por_puzzle.setdefault((r["game"], r["puzzle"]), []).append((r["player_id"], r["score"]))
    for (game, _puzzle), lst in por_puzzle.items():
        if game not in GAMES or len({pl for pl, _ in lst}) < 2:
            continue
        mine = next(s for pl, s in lst if pl == pid)
        if mine >= FAIL:
            continue
        medal = medal_map([s for _, s in lst], lower_is_better(game)).get(mine)
        if medal:
            medallero[medal] += 1

    matches = con.execute(
        "SELECT COUNT(*) c FROM results r WHERE r.player_id=? AND r.is_ft=0 AND r.score<? "
        "AND EXISTS(SELECT 1 FROM results o WHERE o.game=r.game AND o.puzzle=r.puzzle "
        "AND o.score=r.score AND o.is_ft=0 AND o.player_id<>r.player_id)",
        (pid, FAIL),
    ).fetchone()["c"]
    hoy = {r["game"] for r in con.execute("SELECT game FROM results WHERE player_id=? AND day=?", (pid, today()))}
    faltan = [
        f"{GAMES[g]['nombre']} ({GAMES[g]['weblink']})" if GAMES[g].get("weblink") else GAMES[g]["nombre"]
        for g in GAMES
        if g not in hoy
    ]

    filas = con.execute("SELECT game, day FROM results WHERE player_id=?", (pid,)).fetchall()
    racha, mejor_racha = streaks(r["day"] for r in filas)
    racha_juego = []
    for g in GAMES:
        c, _ = streaks(r["day"] for r in filas if r["game"] == g)
        if c:
            racha_juego.append(f"{GAMES[g]['nombre']} {c}")

    def mejor(r):
        return r["lo"] if lower_is_better(r["game"]) else r["hi"]

    out = [
        f"👤 *{p['name']}*",
        f"Partidas: {total}",
        "  ".join(f"{m} {n}" for m, n in medallero.items()),
        f"🎯 Matches: {matches}",
        f"🔥 Racha: {racha} día(s) (mejor: {mejor_racha})",
        "⏳ Falta jugar hoy: " + ("\n".join(faltan) or "nada, cebadito"),
        "\n",
    ]
    if racha_juego:
        out.append("🗓️ Racha por juego: \n-" + "\n -".join(racha_juego) + "\n")
    out.append(
        "🏆 Records: \n -"
        + (
            "\n -".join(
                f"{GAMES[r['game']]['nombre']} {show(mejor(r), r['game'])}"
                for r in por_juego
                if r["game"] in GAMES and mejor(r) is not None
            )
            or "—"
        )
    )
    return "\n".join(out)


def handle(sender, name, text, mentions=()):
    """Devuelve el texto a responder, o None si no hay nada que decir."""
    con = db()
    try:
        learn_name(con, sender, name)
        m = re.match(r"^[!/](\w+)\s*(.*)$", text.strip(), re.S)
        if m:
            cmd, arg = m.group(1).lower(), m.group(2).strip()
            a = arg.lower()
            if cmd == "resumen":
                if a == "ayer":
                    return cmd_resumen(con, yesterday())
                if a == "historico":
                    return cmd_resumen(con, historico=True)
                return cmd_resumen(con)
            if cmd == "juegos":
                return cmd_juegos(con)
            if cmd == "detalle":
                return cmd_detalle(con, sender, arg)
            if cmd == "nombre":
                return cmd_nombre(con, sender, name, arg)
            if cmd == "ayuda":
                return cmd_ayuda(con)
            if cmd in GAMES:
                if a == "historico":
                    return cmd_resumen(con, game=cmd, historico=True)
                return cmd_resumen(con, yesterday() if a == "ayer" else None, game=cmd)
            return None
        return handle_result(con, sender, name, text, mentions)
    finally:
        con.close()


def cmd_nombre(con, sender, name, arg):
    arg = arg.strip()
    if not arg:
        return "Usá: !nombre <como querés que te llame>"
    if len(arg) > 30:
        return "Ese nombre es muy largo (máximo 30 caracteres)."
    p = get_player(con, sender, name)
    con.execute("UPDATE players SET name=? WHERE id=?", (arg, p["id"]))
    con.commit()
    return f"Listo, ahora sos {arg} 👍"


# ------------------------------ webhook WAHA --------------------------------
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
                con = db()
                try:
                    text = cmd_resumen(con)
                finally:
                    con.close()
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