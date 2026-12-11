import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

import bot

MSG_LINE_RE = re.compile(
    r"\bMSG:\s*\{[^}]*'sender':\s*'([^']+)'[^}]*'name':\s*(?:'([^']*)'|\"([^\"]*)\"|None)"
)
PARTICIPANT_RE = re.compile(r"'participant':\s*'([^']+@lid)'")
PUSHNAME_RE = re.compile(r"'pushName':\s*'([^']*)'")

DEFAULT_MAP: dict[str, str] = {
    "paula": "121019427754208@lid",
    "meli": "249030844117003@lid",
    "Sofía": "85620793827494@lid",
    "Sasha": "173702050217997@lid",
}


def extract_jid_map_from_lines(lines) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in lines:
        m_msg = MSG_LINE_RE.search(line)
        if m_msg:
            sender = (m_msg.group(1) or "").strip()
            name = (m_msg.group(2) or m_msg.group(3) or "").strip()
            if sender and not sender.startswith("export_") and name:
                found[name] = sender
            continue

        if "RAW:" in line:
            m_part = PARTICIPANT_RE.search(line)
            m_name = PUSHNAME_RE.search(line)
            if m_part and m_name:
                sender = m_part.group(1).strip()
                name = m_name.group(1).strip()
                if sender and name:
                    found[name] = sender
    return found


def extract_jid_map_from_logs(log_paths: list[Path]) -> dict[str, str]:
    found: dict[str, str] = {}
    for path in log_paths:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            found.update(extract_jid_map_from_lines(f))
    return found


def pick_better_score(game: str, s1: int, s2: int) -> int:
    if s1 >= bot.FAIL:
        return s2
    if s2 >= bot.FAIL:
        return s1
    if bot.lower_is_better(game):
        return min(s1, s2)
    return max(s1, s2)


def merge_player(
    con: sqlite3.Connection,
    old_player_id: int,
    real_jid: str,
    real_name: str,
    apply: bool,
) -> None:
    old_row = con.execute("SELECT * FROM players WHERE id=?", (old_player_id,)).fetchone()
    if not old_row:
        return

    target_row = con.execute("SELECT * FROM players WHERE jid=?", (real_jid,)).fetchone()

    if not target_row:
        print(
            f"  -> Actualizar jugador id={old_player_id} ({old_row['name']}) "
            f"a jid='{real_jid}' (name='{real_name or old_row['name']}')"
        )
        if apply:
            con.execute(
                "UPDATE players SET jid=?, name=? WHERE id=?",
                (real_jid, real_name or old_row["name"], old_player_id),
            )
        return

    target_id = target_row["id"]
    if target_id == old_player_id:
        return

    print(
        f"  -> Fusionar jugador id={old_player_id} ({old_row['name']}) "
        f"en jugador real id={target_id} ({target_row['name']} | {real_jid})"
    )

    old_results = con.execute("SELECT * FROM results WHERE player_id=?", (old_player_id,)).fetchall()
    for r in old_results:
        existing = con.execute(
            "SELECT * FROM results WHERE player_id=? AND game=? AND puzzle=?",
            (target_id, r["game"], r["puzzle"]),
        ).fetchone()

        if not existing:
            print(f"     · Mover resultado {r['game']} #{r['puzzle']} ({r['day']}) -> player_id={target_id}")
            if apply:
                con.execute("UPDATE results SET player_id=? WHERE id=?", (target_id, r["id"]))
        else:
            best_score = pick_better_score(r["game"], existing["score"], r["score"])
            print(
                f"     · Resolver duplicado {r['game']} #{r['puzzle']}: "
                f"existente={existing['score']} vs export={r['score']} -> gana {best_score}"
            )
            if apply:
                con.execute("UPDATE results SET score=? WHERE id=?", (best_score, existing["id"]))
                con.execute("DELETE FROM results WHERE id=?", (r["id"],))

    remaining = con.execute("SELECT COUNT(*) c FROM results WHERE player_id=?", (old_player_id,)).fetchone()["c"]
    if remaining == 0:
        print(f"     · Eliminar jugador sintético id={old_player_id} ({old_row['jid']})")
        if apply:
            con.execute("DELETE FROM players WHERE id=?", (old_player_id,))


def run_unify(
    log_paths: list[Path],
    map_json: Path | None,
    use_stdin: bool,
    apply: bool,
) -> None:
    jid_by_name: dict[str, str] = dict(DEFAULT_MAP)

    if log_paths:
        jid_by_name.update(extract_jid_map_from_logs(log_paths))

    if use_stdin and not sys.stdin.isatty():
        jid_by_name.update(extract_jid_map_from_lines(sys.stdin))

    if map_json:
        if not map_json.exists():
            raise FileNotFoundError(f"No existe el archivo de mapeo: {map_json}")
        extra = json.loads(map_json.read_text(encoding="utf-8"))
        for k, v in extra.items():
            jid_by_name[k] = v

    print(f"Mapeos cargados ({len(jid_by_name)}):")
    for k, v in sorted(jid_by_name.items()):
        print(f"  '{k}' -> {v}")

    con = bot.db()
    try:
        export_players = con.execute(
            "SELECT * FROM players WHERE jid LIKE 'export_%' ORDER BY name"
        ).fetchall()

        print(f"\nJugadores exportados encontrados en DB: {len(export_players)}")
        for ep in export_players:
            matched_name = None
            matched_jid = None

            for log_name, log_jid in jid_by_name.items():
                if log_name.strip().lower() == ep["name"].strip().lower():
                    matched_name = log_name
                    matched_jid = log_jid
                    break

            if not matched_jid:
                for log_name, log_jid in jid_by_name.items():
                    if log_name.strip().lower().startswith(ep["name"].strip().lower()):
                        matched_name = log_name
                        matched_jid = log_jid
                        break

            if not matched_jid:
                print(f"[SIN MATCH] id={ep['id']} name='{ep['name']}' jid='{ep['jid']}'")
                continue

            print(f"[MATCH] '{ep['name']}' <-> '{matched_name}' ({matched_jid})")
            merge_player(con, ep["id"], matched_jid, matched_name, apply=apply)

        if apply:
            con.commit()
            print("\nCambios guardados en la base.")
        else:
            print("\nModo DRY-RUN: no se modificó la base. Pasá --apply para ejecutar.")
    finally:
        con.close()


def main():
    parser = argparse.ArgumentParser(
        description="Unifica jugadores del export hacia JIDs @lid usando un JSON de mapeo y/o logs."
    )
    parser.add_argument(
        "logs",
        nargs="*",
        type=Path,
        help="Archivos de log opcionales (ej: bot.log)",
    )
    parser.add_argument(
        "--map",
        type=Path,
        default=None,
        help="JSON con mapeos {'Nombre en export': 'jid@lid'}",
    )
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="Lee logs desde stdin si querés hacer pipe",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Aplica los cambios a SQLite (por defecto solo simula)",
    )
    args = parser.parse_args()
    run_unify(args.logs, args.map, args.stdin, args.apply)


if __name__ == "__main__":
    main()