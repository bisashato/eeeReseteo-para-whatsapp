def wordle(puzzle, score):
    return f"Wordle {puzzle} {score}/6\n⬛🟨⬛⬛⬛\n🟩🟩🟩🟩🟩"


def pedantle(puzzle, guesses):
    return (
        f"i found #Pedantle #{puzzle} in {guesses} guesses\n",
        "🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟧🟧🟧🟧🟧🟧🟥🟥\n",
        "https://pedantle.certitudes.org/",
    )


def pedantango(puzzle, guesses):
    return (
        f"pedantango #{puzzle} lo saque en {guesses} intentos\n",
        "🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟧🟧🟧🟧🟧🟧🟥🟥\n",
        "https://pedantango.compil.ar",
    )


def perceptle(puzzle, pts):
    return (f"Perceptle #{puzzle} - A({pts})", "🔢 92  🎯 69  📐 99  🥁 93  ✂️ 100", "https://perceptle.com")


def krillion(puzzle, score):
    return (f"Krillion 6767 #{puzzle} ⭐\n", f"{score}", "🦑🦑🫧🫧🫧🐟🦑")

def cuatrox3(puzzle,score):
    return (f"{puzzle} \n{score} points - No mistakes",
            "🟦🟦🌟\n🟨🟨🌟\n🟩🌟🟩\n🟪🌟🟪\n",
            "https://4x3.fun",)

def sizeItUp(puzzle,score):
    return (f"Size It Up\n#{puzzle} \nScore:{score}/500",
            "🟥🟥🟥⬜⬜ 64\n🟥🟥🟥⬜⬜ 53\n🟥🟥⬜⬜⬜ 39\n🟥🟥🟥🟥⬜ 86\n🟥🟥⬜⬜⬜ 49\",
            "https://magnitudle.com/size-it-up")
