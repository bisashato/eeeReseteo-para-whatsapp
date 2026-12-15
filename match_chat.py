"""
match_chat.py - Lee un chat exportado de WhatsApp (.txt) y carga en la DB real
los resultados que el bot no leyo, USANDO el parser y los modelos de bot.py
(mismos puntajes, mismos FAIL, mismo "ft", mismo corte de dia de las 2 AM).

Ponelo en la misma carpeta que bot.py y game_info.py.

    python3 match_chat.py chat.txt                  # DRY RUN: solo muestra
    python3 match_chat.py chat.txt --apply          # escribe (backup previo)
    python3 match_chat.py chat.txt --desde 2026-12-14 --hora-desde 12:00 --hora-hasta 20:00
"""
import argparse
import os
import re
import shutil
import sys
from collections import Counter
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------- CONFIG
DB_PATH = "dledles.db"

# nombre en el export de WhatsApp (minusculas) -> Player.name en la DB
ALIASES = {
    "daieron maozei": "Daeron",
    "daieron maozzei": "Daeron",
    "daieron maoozei": "Daeron",
    "daeron": "Daeron",
    "sasha": "Sasha",
    "tú": "Sasha",   # asi te llamas vos en tu propio export
    "tu": "Sasha",
    "froncisco fem": "Fran",
    "ale fem": "Ale",
    "ale": "Ale",
    "mel fisica fem": "Mel",
    "mel": "Mel",
    "aula fem": "Paula",
    "paula": "Paula",
    "cecilia fem": "Sofi",
    "sofi": "Sofi",
    "fron fem": "Fran",
    "fran": "Fran",
    "brunito": "Buno",
    "buno": "Buno",
}

# remitentes que NO son jugadores (el bot de export y el numero del propio bot)
IGNORAR_REMITENTES = {"leaderbordle", "+54 9 11 5606-2952"}
# respuestas del bot que se ven en el chat (empiezan con estos emojis)
PREFIJOS_BOT = ("📊", "⚠", "🏆", "⭐", "🎯", "🎮", "👤")


# ----------------------------------------------------------------- LECTURA DEL CHAT
LINEA_RE = re.compile(
    r"^\[?(\d{1,2})/(\d{1,2})/(\d{2,4}),?\s+(\d{1,2}):(\d{2})(?::\d{2})?"
    r"(?:\s*([ap])\.?\s?m\.?)?\]?\s*[-–]?\s*([^:]+?):\s(.*)$",
    re.I,
)


def leer_chat(path):
    crudos, actual = [], None
    with open(path, encoding="utf-8") as f:
        for linea in f:
            linea = (linea.replace("‎", "").replace(" ", " ")
                     .replace(" ", " ").rstrip("\n"))
            m = LINEA_RE.match(linea)
            if m:
                if actual:
                    crudos.append(actual)
                a, b, y, h, mi, ampm, quien, texto = m.groups()
                actual = {"f": (int(a), int(b), int(y)), "h": int(h), "mi": int(mi),
                          "ampm": (ampm or "").lower(), "quien": quien.strip(),
                          "texto": texto}
            elif actual:
                actual["texto"] += "\n" + linea  # mensaje multilinea (grilla)
    if actual:
        crudos.append(actual)

    mes_primero = any(c["f"][1] > 12 for c in crudos)
    dia_primero = any(c["f"][0] > 12 for c in crudos)
    if mes_primero and dia_primero:
        sys.exit("Fechas inconsistentes en el chat (formato mixto).")
    if not mes_primero and not dia_primero:
        print("Aviso: no pude distinguir dia/mes; asumo DIA/MES.")
    print("Formato de fecha detectado:", "MES/DIA" if mes_primero else "DIA/MES")

    mensajes = []
    for c in crudos:
        a, b, y = c["f"]
        d, mo = (b, a) if mes_primero else (a, b)
        y += 2000 if y < 100 else 0
        h = c["h"]
        if c["ampm"] == "p" and h < 12:
            h += 12
        elif c["ampm"] == "a" and h == 12:
            h = 0
        mensajes.append({"dt": datetime(y, mo, d, h, c["mi"]),
                         "quien": c["quien"], "texto": c["texto"]})
    return mensajes


def buscar_jugador(jugadores, nombre):
    """Nombre exacto, o si no, el unico jugador cuyo nombre EMPIEZA con eso
    (asi 'buno' encuentra 'buno 🤍❤️🤍')."""
    n = nombre.lower()
    if n in jugadores:
        return jugadores[n]
    cand = [p for k, p in jugadores.items() if k.startswith(n)]
    return cand[0] if len(cand) == 1 else None


# ----------------------------------------------------------------- MAIN
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chat")
    ap.add_argument("--db", default=DB_PATH)
    ap.add_argument("--bot-dir", default=HERE, help="carpeta con bot.py y game_info.py")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--desde", help="YYYY-MM-DD")
    ap.add_argument("--hasta", help="YYYY-MM-DD")
    ap.add_argument("--hora-desde", help="HH:MM")
    ap.add_argument("--hora-hasta", help="HH:MM")
    a = ap.parse_args()

    if not os.path.isfile(a.db):
        sys.exit(f"No existe la DB '{a.db}'. Pasá la ruta real con --db.")
    if not os.path.isfile(os.path.join(a.bot_dir, "bot.py")):
        sys.exit(f"No encuentro bot.py en '{a.bot_dir}'. Usá --bot-dir.")

    # bot.py abre la DB al importarse: le decimos cual con la variable que ya usa
    os.environ["DB_PATH"] = os.path.abspath(a.db)
    sys.path.insert(0, os.path.abspath(a.bot_dir))
    import bot  # noqa: E402  (importa tambien game_info)

    jugadores = {p.name.lower(): p for p in bot.Player.select() if p.name}

    if a.apply:
        bak = os.path.abspath(a.db) + "." + datetime.now().strftime("%Y%m%d_%H%M%S") + ".bak"
        shutil.copy2(a.db, bak)
        print(f"Backup: {bak}")

    cont = Counter()
    sin_jugador, sin_parsear, ft_desconocidos = set(), [], set()
    vistos = {}  # (jugador, juego, puzzle) -> score ya visto en ESTE chat (el bot tampoco pisa)

    for msg in leer_chat(a.chat):
        dt, quien, texto = msg["dt"], msg["quien"], msg["texto"]
        if quien.lower() in IGNORAR_REMITENTES or texto.lstrip().startswith(PREFIJOS_BOT):
            continue
        if re.match(r"^[!/]\w+", texto.strip()):  # comandos del bot
            continue
        if a.desde and dt.date() < datetime.fromisoformat(a.desde).date():
            continue
        if a.hasta and dt.date() > datetime.fromisoformat(a.hasta).date():
            continue
        if a.hora_desde and dt.strftime("%H:%M") < a.hora_desde:
            continue
        if a.hora_hasta and dt.strftime("%H:%M") > a.hora_hasta:
            continue

        parsed = bot.parse_game(texto)
        if not parsed:
            if bot.looks_like_result(texto):
                sin_parsear.append((dt, quien, texto.splitlines()[0][:80]))
            continue
        game, puzzle, score = parsed

        canon = ALIASES.get(quien.lower())
        me = buscar_jugador(jugadores, canon or quien)
        if not me:
            sin_jugador.add(quien)
            cont["sin_jugador"] += 1
            continue

        # "ft Juan y Ana" igual que handle_result (las menciones de WhatsApp no vienen en el export)
        partners = {}
        m = re.search(r"(?im)\bft\.?[ :]+(.+)$", texto)
        if m:
            for w in re.split(r"[,\s&+]+", m.group(1)):
                if not w or w.lower() == "y":
                    continue
                p = bot.find_player(w)
                if p and p.id != me.id:
                    partners[p.id] = p
                elif not p:
                    ft_desconocidos.add(w)
        is_ft = 1 if partners else 0
        group = [me] + list(partners.values())

        # el bot cuenta como "dia" hasta las 2 AM del dia siguiente
        day = (dt - timedelta(hours=bot.DAY_CUTOFF_HOUR)).date().isoformat()

        for p in group:
            k = (p.id, game, puzzle)
            if k in vistos:  # repetido dentro del chat: gana el primero, como en el bot
                cont["repetido_en_chat"] += 1
                if vistos[k] != score:
                    print(f"[REPETIDO CON OTRO PUNTAJE] {p.name} {game} #{puzzle}: "
                          f"primero {bot.show(vistos[k], game)}, despues {bot.show(score, game)} "
                          f"({dt:%m-%d %H:%M}) -> queda el primero")
                continue
            vistos[k] = score
            existe = bot.Result.get_or_none(
                (bot.Result.player == p) & (bot.Result.game == game) & (bot.Result.puzzle == puzzle)
            )
            if existe:
                cont["ya_estaba"] += 1
                if existe.score != score:
                    cont["distinto"] += 1
                    print(f"[DISTINTO] {p.name} {game} #{puzzle}: chat={bot.show(score, game)} "
                          f"DB={bot.show(existe.score, game)}")
                continue
            others = ", ".join(x.name for x in group if x.id != p.id)
            print(f"[NUEVO]    {dt:%Y-%m-%d %H:%M} (dia {day}) {p.name:8} {game} #{puzzle} "
                  f"{bot.show(score, game)}" + (f"  ft: {others}" if is_ft else ""))
            cont["nuevo"] += 1
            if a.apply:
                bot.Result.create(player=p, game=game, puzzle=puzzle, day=day,
                                  score=score, is_ft=is_ft, ft_with=others)

    print("\n--- RESUMEN ---")
    for k, v in cont.items():
        print(f"{k}: {v}")
    if sin_jugador:
        print("Remitentes sin jugador en DB (agregar a ALIASES):", sorted(sin_jugador))
    if ft_desconocidos:
        print("Nombres de 'ft' que no matchean con ningun jugador:", sorted(ft_desconocidos))
    if sin_parsear:
        print(f"\nParecen resultados pero bot.py tampoco los lee ({len(sin_parsear)}):")
        for dt, q, t in sin_parsear[:40]:
            print(f"  {dt:%Y-%m-%d %H:%M} {q}: {t}")
    if not a.apply:
        print("\nDRY RUN: no se escribio nada. Usa --apply para cargar.")


if __name__ == "__main__":
    sys.exit(main())