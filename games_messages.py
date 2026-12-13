# -----GAME SCORES----


def wordle(puzzle, score):
    return f"Wordle {puzzle} {score}/6\n⬛🟨⬛⬛⬛\n🟩🟩🟩🟩🟩"


def pedantle(puzzle, guesses):
    return "\n".join(
        [
            f"i found #Pedantle #{puzzle} in {guesses} guesses",
            "🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟧🟧🟧🟧🟧🟧🟥🟥",
            "https://pedantle.certitudes.org/",
        ]
    )


def pedantango(puzzle, guesses):
    return "\n".join(
        [
            f"pedantango #{puzzle} lo saque en {guesses} intentos",
            "🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟧🟧🟧🟧🟧🟧🟥🟥",
            "https://pedantango.compil.ar",
        ]
    )


def perceptle(puzzle, score):
    return "\n".join(
        [
            f"Perceptle #{puzzle} - A({score})",
            "🔢 92  🎯 69  📐 99  🥁 93  ✂️ 100",
            "https://perceptle.com",
        ]
    )


def krillion(puzzle, score):
    return "\n".join(
        [
            f"Krillion 6767 #{puzzle} ⭐",
            f"{score}",
            "🦑🦑🫧🫧🫧🐟🦑",
        ]
    )


def cuatrox3(puzzle, score):
    return "\n".join(
        [
            f"{puzzle}",
            f"{score} points - No mistakes",
            "🟦🟦🌟\n🟨🟨🌟\n🟩🌟🟩\n🟪🌟🟪",
            "https://4x3.fun",
        ]
    )


def sizeItUp(puzzle, score):
    return "\n".join(
        [
            "Size It Up",
            f"#{puzzle}",
            "",
            f"Score: {score}/500",
            "",
            "🟥🟥🟥⬜⬜ 64",
            "🟥🟥🟥⬜⬜ 53",
            "🟥🟥⬜⬜⬜ 39",
            "🟥🟥🟥🟥⬜ 86",
            "🟥🟥⬜⬜⬜ 49",
            "",
            "https://magnitudle.com/size-it-up",
        ]
    )


def poople(puzzle, score, fecha="12/6"):
    return "\n".join(
        [
            f"Poople #{puzzle} {fecha}",
            "⬜⬜⬜⬜",
            "🟫🟫🟫⬜",
            f"{score}",
            "",
            "https://poople.io/",
        ]
    )


def boludle(puzzle, score):
    return "\n".join(
        [
            f"boludle.com #{puzzle} {score}",
            "",
            "⬜⬜⬜⬜🟨",
            "🟩🟩🟩🟩🟩",
            "",
            "#boludle",
        ]
    )


def cluesBySam(fecha, tiempo, dificultad="Tricky"):
    return (
        f"I solved the daily #CluesBySam, {fecha} ({dificultad}), {tiempo}\n"
        "🟩🟨🟩🟠\n"
        "🟩🟩🟩🟩\n"
        "🟩🟩🟨🟩\n"
        "🟨🟩🟩🟩\n"
        "🟩🟩🟩🟩\n"
        "https://cluesbysam.com"
    )


def huedle(puzzle, score, fecha="10 Dec 2026", tiempo="0:58", moves=11):
    return (
        f"🎨 Huedle #{puzzle}\n"
        f"📅 {fecha}\n"
        f"⭐ {score} / 1000\n"
        f"⏱️ {tiempo}\n"
        f"🔀 {moves} moves\n\n"
        "https://www.huedle.uk?ref=share"
    )


def miniCriptico(puzzle, score):
    return (
        f"Mini Críptico #{puzzle} · 11 dic 2026\n"
        f"⛳ {score} ayudas · par 1 🟢\n"
        "🔥 racha 1\n\n"
        "¿La resuelves? Desafía a tus amigos.\n"
        "https://minicriptico.com/?utm_source=share&utm_campaign=daily_148&utm_medium=copy"
    )


def mapTap(puzzle, score):
    return f"www.maptap.gg {puzzle}\n" "85💫 89🎉 94🏅 72🫢 84💫\n" f"Final score: {score}"


def chainle(puzzle, score, beat=85):
    return f"Chainle #{puzzle} · {score:,} 🔗\nBeat {beat}% of players\n🟩🟨🟩🟥🟩\nhttps://chainle.io"


def catfishing(puzzle, score):
    return "catfishing.net\n" f"#{puzzle} - {score}/10\n" "🐟🐟🐟🐈🐟\n" "🐟🐟🐟🐟🐟"


def metazooa(puzzle, score):
    return


# Un generador por cada juego de bot.GAMES: clave -> (función, argumentos de ejemplo).
# Al agregar un juego a bot.GAMES hay que sumarlo acá (el test lo exige).
GENERADORES = {
    "wordle": (wordle, (1234, 4)),
    "pedantle": (pedantle, (55, 12)),
    "pedantango": (pedantango, (5, 7)),
    "perceptle": (perceptle, (7, 90)),
    "krillion": (krillion, (10, 5)),
    "4x3": (cuatrox3, ("December 12, 2026", 91)),
    "Size-it-up": (sizeItUp, (5, 250)),
    "Poople": (poople, (5, "3/6")),
    "Boludle": (boludle, (5, "3/6")),
    "Metazooa": (metazooa, (1227, 19)),
    "cluesbysam": (cluesBySam, ("Dec 12th 2026", "04:44")),
    "huedle": (huedle, (10, 850)),
    "minicriptico": (miniCriptico, (148, 2)),
    "maptap": (mapTap, ("December 12", 424)),
    "chainle": (chainle, (77, 3587)),
    "catfishing": (catfishing, (40, 7)),
}
