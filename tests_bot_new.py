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
