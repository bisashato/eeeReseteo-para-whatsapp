import argparse
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import bot

# Soporta:
# 10/12/2026, 21:15 - Juan: texto
# [10/12/26, 9:15:02 p. m.] Juan: texto
HEADER_RE = re.compile(
    r"^\[?(\d{1,2}/\d{1,2}/\d{2,4}),\s+(\d{1,2}:\d{2}(?::\d{2})?(?:\s*[ap]\.?\s*m\.?)?)\]?\s*(?:-\s*)?([^:]+):\s*(.*)$",
    re.IGNORECASE,
)


def parse_dt(d_str: str, t_str: str, prefer_mdy: bool = False) -> datetime | None:
    t_clean = re.sub(r"\s+", " ", t_str.strip().lower())
    t_clean = t_clean.replace("a. m.", "am").replace("p. m.", "pm").replace("a.m.", "am").replace("p.m.", "pm")

    if prefer_mdy:
        date_fmts = ("%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%d/%m/%y")
    else:
        date_fmts = ("%d/%m/%Y", "%d/%m/%y", "%m/%d/%Y", "%m/%d/%y")

    time_fmts = ("%H:%M:%S", "%H:%M", "%I:%M:%S %p", "%I:%M %p")

    for df in date_fmts:
        for tf in time_fmts:
            try:
                dt = datetime.strptime(f"{d_str.strip()} {t_clean}", f"{df} {tf}")
                return dt.replace(tzinfo=bot.TZ)
            except ValueError:
                continue
    return None


def msg_day_str(dt: datetime) -> str:
    adjusted = dt.astimezone(bot.TZ) - timedelta(hours=bot.DAY_CUTOFF_HOUR)
    return adjusted.date().isoformat()


def load_messages(path: Path, cutoff: date, prefer_mdy: bool = False) -> list[dict]:
    msgs = []
    cur = None

    with path.open("r", encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.replace("\u202f", " ").replace("\xa0", " ").rstrip("\r\n")
            m = HEADER_RE.match(line)
            if m:
                if cur:
                    msgs.append(cur)
                d_str, t_str, sender, text = m.groups()
                cur = {
                    "dt": parse_dt(d_str, t_str, prefer_mdy=prefer_mdy),
                    "sender": sender.strip(),
                    "text": text,
                }
            elif cur is not None:
                cur["text"] += "\n" + line

    if cur:
        msgs.append(cur)

    return [m for m in msgs if m["dt"] is not None and m["dt"].date() <= cutoff]


def resolve_player(con: sqlite3.Connection, display_name: str):
    """Busca primero un jugador ya existente en DB por nombre exacto/prefijo;
    si no existe, crea uno con un JID sintético estable."""
    existing = bot.find_player(con, display_name)
    if existing:
        return existing

    slug = re.sub(r"[^a-z0-9]+", "_", display_name.lower()).strip("_") or "jugador"
    synthetic_jid = f"export_{slug}@s.whatsapp.net"
    return bot.get_player(con, synthetic_jid, display_name)


def extract_ft_partners(con: sqlite3.Connection, text: str, sender_id: int):
    partners = {}
    unknown = []
    m = re.search(r"(?im)\bft\.?[ :]+(.+)$", text)
    if not m:
        return partners, unknown

    for w in re.split(r"[,\s&+]+", m.group(1)):
        token = w.strip()
        if not token or token.lower() == "y":
            continue
        p = bot.find_player(con, token)
        if p and p["id"] != sender_id:
            partners[p["id"]] = p
        elif not p:
            unknown.append(token)
    return partners, unknown


def run_backfill(
    chat_path: Path,
    cutoff: date,
    apply: bool = False,
    prefer_mdy: bool = False,
) -> None:
    msgs = load_messages(chat_path, cutoff=cutoff, prefer_mdy=prefer_mdy)
    con = bot.db()

    detected = 0
    inserted = 0
    skipped_dupes = 0

    try:
        for msg in msgs:
            parsed = bot.parse_game(msg["text"])
            if not parsed:
                continue

            game, puzzle, score = parsed
            detected += 1
            day = msg_day_str(msg["dt"])

            me = resolve_player(con, msg["sender"])
            partners, unknown = extract_ft_partners(con, msg["text"], me["id"])
            is_ft = 1 if partners else 0
            group = [me] + list(partners.values())

            for p in group:
                others = ", ".join(x["name"] for x in group if x["id"] != p["id"])
                if not apply:
                    ft_info = f" (ft {others})" if is_ft else ""
                    unk_info = f" [sin match ft: {', '.join(unknown)}]" if unknown else ""
                    print(
                        f"[DRY-RUN] {day} | {p['name']} | {bot.GAMES[game]['nombre']} "
                        f"#{puzzle} -> {bot.show(score, game)}{ft_info}{unk_info}"
                    )
                    continue

                cur = con.execute(
                    "INSERT OR IGNORE INTO results(player_id,game,puzzle,day,score,is_ft,ft_with) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (p["id"], game, puzzle, day, score, is_ft, others),
                )
                if cur.rowcount:
                    inserted += 1
                else:
                    skipped_dupes += 1

        if apply:
            con.commit()
    finally:
        con.close()

    mode = "APLICADO" if apply else "DRY-RUN"
    print(f"\n--- Resumen ({mode}) ---")
    print(f"Mensajes revisados hasta {cutoff.isoformat()}: {len(msgs)}")
    print(f"Resultados detectados: {detected}")
    if apply:
        print(f"Filas insertadas: {inserted}")
        print(f"Filas omitidas (ya existían): {skipped_dupes}")
    else:
        print("Nada escrito en la base. Corré con --apply para guardar.")


def main():
    parser = argparse.ArgumentParser(
        description="Importa resultados históricos de un chat exportado de WhatsApp a dledles.db."
    )
    parser.add_argument(
        "chat_file",
        nargs="?",
        default="_chat.txt",
        help="Ruta al archivo .txt exportado de WhatsApp (default: _chat.txt)",
    )
    parser.add_argument(
        "--cutoff",
        default=date.today().isoformat(),
        help="Fecha límite YYYY-MM-DD inclusive (default: hoy)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Escribe los cambios en la base de datos (sin esto es dry-run)",
    )
    parser.add_argument(
        "--mdy",
        action="store_true",
        help="Prioriza formato de fecha MM/DD/YYYY si tu export viene así",
    )
    args = parser.parse_args()

    run_backfill(
        chat_path=Path(args.chat_file),
        cutoff=date.fromisoformat(args.cutoff),
        apply=args.apply,
        prefer_mdy=args.mdy,
    )


if __name__ == "__main__":
    main()
