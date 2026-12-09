"""Tests de la lógica del bot (sin WhatsApp).

    python test_bot.py          # corre todos los tests
    python test_bot.py demo     # imprime las respuestas del bot en una conversación de ejemplo

Cada test usa una DB temporal propia y una fecha fija (HOY): no tocan dledles.db
ni dependen del día en que se corren. Los tests del webhook se saltean solos si
no están instalados fastapi, requests y httpx.
"""

import os
import sqlite3
import sys
import tempfile
import unittest
import warnings
from unittest.mock import patch

warnings.filterwarnings("ignore", message=".*httpx.*")

# Por las dudas: que importar bot nunca apunte a la DB real.
os.environ["DB_PATH"] = os.path.join(tempfile.gettempdir(), "dledles_test_import.db")

import bot  # noqa: E402

HOY = "2026-12-10"

JUAN = ("111@c.us", "Juan")
ANA = ("222@c.us", "Ana")
BETO = ("333@c.us", "Beto")
CAMI = ("444@c.us", "Cami")
DANI = ("555@c.us", "Dani")


# ------------------------- mensajes como los pega cada juego ------------------------
def wordle(puzzle, score):
    return f"Wordle {puzzle} {score}/6\n⬛🟨⬛⬛⬛\n🟩🟩🟩🟩🟩"


def pedantle(puzzle, guesses):
    return f"i found #Pedantle #{puzzle} lo resolví en {guesses} guesses"


def pedantango(puzzle, guesses):
    return f"Pedantango #{puzzle} lo resolví en {guesses} guesses"


def perceptle(puzzle, pts):
    return f"Perceptle #{puzzle} 🎯 {pts}%"


def krillion(puzzle, score):
    return f"Krillion #{puzzle} ⭐ {score}"


# ============================ funciones puras (sin DB) ============================
class TestParse(unittest.TestCase):
    def test_wordle(self):
        self.assertEqual(bot.parse_game(wordle("1,234", 4)), ("wordle", "1234", 4))

    def test_wordle_puntos_y_mayusculas(self):
        self.assertEqual(bot.parse_game("WORDLE 1.234 2/6"), ("wordle", "1234", 2))

    def test_wordle_fallo(self):
        self.assertEqual(bot.parse_game(wordle(5, "X")), ("wordle", "5", bot.FAIL))
        self.assertEqual(bot.parse_game("Wordle 5 x/6"), ("wordle", "5", bot.FAIL))

    def test_pedantle(self):
        self.assertEqual(bot.parse_game(pedantle(55, 12)), ("pedantle", "55", 12))

    def test_pedantle_con_texto_antes(self):
        self.assertEqual(bot.parse_game("🧩 " + pedantle(55, 12)), ("pedantle", "55", 12))

    def test_krillion_perceptle_pedantango(self):
        self.assertEqual(bot.parse_game(krillion(10, 5)), ("krillion", "10", 5))
        self.assertEqual(bot.parse_game(perceptle(7, 90)), ("perceptle", "7", 90))
        self.assertEqual(bot.parse_game(pedantango(5, 7)), ("pedantango", "5", 7))

    def test_pedantle_no_roba_otros_juegos(self):
        for texto in (krillion(10, 5), perceptle(7, 90), pedantango(5, 7)):
            self.assertNotEqual(bot.parse_game(texto)[0], "pedantle", texto)

    def test_no_es_resultado(self):
        self.assertIsNone(bot.parse_game("hola, ¿cómo andan?"))
        self.assertIsNone(bot.parse_game(""))

    def test_puntaje_con_decimales(self):
        self.assertEqual(bot.parse_game(perceptle(7, "85.5")), ("perceptle", "7", 85.5))
        self.assertEqual(bot.parse_game(perceptle(7, "85,5")), ("perceptle", "7", 85.5))
        self.assertEqual(bot.parse_game(perceptle(7, "85.25")), ("perceptle", "7", 85.25))

    def test_puntaje_con_separador_de_miles(self):
        self.assertEqual(bot.parse_game(pedantle(55, "1,234")), ("pedantle", "55", 1234))
        self.assertEqual(bot.parse_game(pedantle(55, "1.234")), ("pedantle", "55", 1234))

    def test_puntaje_con_punto_al_final_de_la_oracion(self):
        self.assertEqual(bot.parse_game("Pedantle #55 lo resolví en 12."), ("pedantle", "55", 12))

    def test_puntaje_ilegible_no_explota(self):
        self.assertIsNone(bot.parse_game(perceptle(7, "1.2.3")))


class TestParseScore(unittest.TestCase):
    def test_validos(self):
        casos = {"12": 12, "X": bot.FAIL, "x": bot.FAIL, "85.5": 85.5, "85,5": 85.5, "1,234": 1234, "12.": 12}
        for raw, esperado in casos.items():
            self.assertEqual(bot.parse_score(raw), esperado, raw)

    def test_invalidos(self):
        for raw in ("1.2.3", "abc", "", "1,2345,6", "."):
            self.assertIsNone(bot.parse_score(raw), raw)


class TestMedalMap(unittest.TestCase):
    def test_escalones_densos(self):
        # 3, 3, 4, 5 -> oro, oro, plata, bronce (no oro, oro, bronce)
        self.assertEqual(bot.medal_map([3, 3, 4, 5]), {3: "🥇", 4: "🥈", 5: "🥉"})

    def test_empates_comparten_medalla(self):
        self.assertEqual(bot.medal_map([4, 4, 4]), {4: "🥇"})
        self.assertEqual(bot.medal_map([2, 3, 3]), {2: "🥇", 3: "🥈"})

    def test_solo_tres_escalones(self):
        self.assertEqual(set(bot.medal_map([1, 2, 3, 4, 5]).values()), {"🥇", "🥈", "🥉"})
        self.assertNotIn(4, bot.medal_map([1, 2, 3, 4, 5]))

    def test_fallos_no_entran(self):
        self.assertEqual(bot.medal_map([2, bot.FAIL]), {2: "🥇"})
        self.assertEqual(bot.medal_map([bot.FAIL, bot.FAIL]), {})

    def test_fallo_no_ocupa_escalon(self):
        # con un X en el medio, el 5 sigue siendo plata
        self.assertEqual(bot.medal_map([3, bot.FAIL, 5]), {3: "🥇", 5: "🥈"})

    def test_mayor_es_mejor(self):
        self.assertEqual(bot.medal_map([10, 20, 20, 30], lower_better=False), {30: "🥇", 20: "🥈", 10: "🥉"})

    def test_vacio(self):
        self.assertEqual(bot.medal_map([]), {})


class TestHelpers(unittest.TestCase):
    def test_lower_is_better(self):
        self.assertTrue(bot.lower_is_better("wordle"))
        self.assertTrue(bot.lower_is_better("pedantle"))
        self.assertFalse(bot.lower_is_better("perceptle"))
        self.assertTrue(bot.lower_is_better("juego_que_no_existe"))

    def test_show(self):
        self.assertEqual(bot.show(4), "4")
        self.assertEqual(bot.show(bot.FAIL), "X")

    def test_number_of(self):
        self.assertEqual(bot.number_of("5491112345678@c.us"), "5491112345678")
        self.assertEqual(bot.number_of("1203630@g.us"), "1203630")
        self.assertEqual(bot.number_of(None), "")
        self.assertEqual(bot.number_of(""), "")


class TestStreaks(unittest.TestCase):
    def racha(self, dias, hoy):
        with patch.object(bot, "today", lambda: hoy):
            return bot.streaks(dias)

    def test_sin_dias(self):
        self.assertEqual(self.racha([], HOY), (0, 0))

    def test_racha_hasta_hoy(self):
        self.assertEqual(self.racha(["2026-12-08", "2026-12-09", "2026-12-10"], HOY), (3, 3))

    def test_no_se_corta_si_todavia_no_jugo_hoy(self):
        # jugó hasta ayer: la racha sigue viva
        self.assertEqual(self.racha(["2026-12-08", "2026-12-09"], HOY), (2, 2))

    def test_se_corta_despues_de_un_dia_entero_sin_jugar(self):
        self.assertEqual(self.racha(["2026-12-07", "2026-12-08"], HOY), (0, 2))

    def test_mejor_racha_pasada(self):
        dias = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-09", "2026-12-10"]
        self.assertEqual(self.racha(dias, HOY), (2, 3))

    def test_dias_repetidos_cuentan_una_vez(self):
        self.assertEqual(self.racha(["2026-12-10", "2026-12-10"], HOY), (1, 1))


# ================================= con DB temporal =================================
class BotTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(self.path)  # que sqlite la cree de cero
        self.hoy = HOY
        for p in (
            patch.object(bot, "DB_PATH", self.path),
            patch.object(bot, "today", lambda: self.hoy),
            patch.object(bot, "ADMIN", "Sasha"),
            patch("builtins.print"),  # el bot imprime MSG/REPLY/ENVIO: no ensuciar la salida
        ):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: os.path.exists(self.path) and os.remove(self.path))

    def say(self, who, text, day=None, mentions=()):
        """Manda un mensaje como `who` (jid, nombre) y devuelve la respuesta del bot."""
        jid, name = who
        previo, self.hoy = self.hoy, day or self.hoy
        try:
            return bot.handle(jid, name, text, mentions)
        finally:
            self.hoy = previo

    def results(self):
        con = sqlite3.connect(self.path)
        rows = con.execute(
            "SELECT p.name, r.game, r.puzzle, r.score, r.is_ft, r.ft_with, r.day "
            "FROM results r JOIN players p ON p.id=r.player_id ORDER BY r.id"
        ).fetchall()
        con.close()
        return rows

    def players(self):
        if not os.path.exists(self.path):  # nadie llamó a db() todavía
            return []
        con = sqlite3.connect(self.path)
        rows = con.execute("SELECT jid, name FROM players ORDER BY id").fetchall()
        con.close()
        return rows


class TestResultados(BotTest):
    def test_primer_resultado_se_guarda_sin_respuesta(self):
        self.assertIsNone(self.say(JUAN, wordle("1,234", 4)))
        self.assertEqual(self.results(), [("Juan", "wordle", "1234", 4, 0, "", HOY)])

    def test_fallo_se_guarda_como_fail(self):
        self.say(CAMI, wordle(1, "X"))
        self.assertEqual(self.results()[0][3], bot.FAIL)

    def test_resultado_duplicado_no_se_pisa(self):
        self.say(JUAN, wordle(1, 4))
        r = self.say(JUAN, wordle(1, 2))
        self.assertIn("Ya tenía cargado tu Wordle #1", r)
        self.assertEqual([x[3] for x in self.results()], [4])

    def test_mismo_juego_otro_puzzle_es_otro_resultado(self):
        self.say(JUAN, wordle(1, 4))
        self.assertIsNone(self.say(JUAN, wordle(2, 3)))
        self.assertEqual(len(self.results()), 2)

    def test_guarda_el_dia_actual(self):
        self.say(JUAN, wordle(1, 4), day="2026-12-05")
        self.assertEqual(self.results()[0][6], "2026-12-05")

    def test_mensaje_comun_se_ignora(self):
        self.assertIsNone(self.say(JUAN, "hola, ¿cómo andan?"))
        self.assertEqual(self.results(), [])

    def test_juego_desconocido_con_emojis(self):
        r = self.say(JUAN, "Foodle 5/6\n🟩🟩🟩🟩🟩")
        self.assertIn("no conozco ese juego", r)
        self.assertIn("Sasha", r)  # nombre del admin, no la palabra "{admin}"
        self.assertNotIn("{", r)
        self.assertEqual(self.results(), [])

    def test_juego_conocido_con_formato_roto(self):
        r = self.say(JUAN, "Wordle 1,234 4/7\n🟩🟩🟩🟩🟩")
        self.assertIn("Wordle", r)
        self.assertIn("error en el mensaje", r)
        self.assertEqual(self.results(), [])

    def test_aviso_si_pegan_el_numero_pero_falta_el_puntaje(self):
        self.assertIn("error en el mensaje", self.say(JUAN, "Pedantle #55 ??"))

    def test_charla_sobre_un_juego_no_dispara_avisos(self):
        for charla in (
            "¿alguien hizo el wordle?",
            "Wordle de hoy, la rompí",
            "hoy el pedantle me costó 40 minutos",
            "mañana jugamos al perceptle y al krillion",
            "el wordle de ayer estuvo difícil jaja",
        ):
            self.assertIsNone(self.say(JUAN, charla), charla)
        self.assertEqual(self.results(), [])

    def test_puntaje_ilegible_avisa_en_vez_de_romper(self):
        r = self.say(JUAN, perceptle(7, "1.2.3"))
        self.assertIn("error en el mensaje", r)
        self.assertEqual(self.results(), [])

    def test_puntaje_con_decimales_se_guarda(self):
        self.assertIsNone(self.say(JUAN, perceptle(7, "85.5")))
        self.assertEqual(self.results()[0][3], 85.5)

    def test_comas_y_puntos_en_el_numero_de_puzzle(self):
        self.say(JUAN, wordle("1.234", 4))
        self.say(ANA, wordle("1,234", 4))
        self.assertEqual({x[2] for x in self.results()}, {"1234"})


class TestMatch(BotTest):
    def test_dos_con_el_mismo_puntaje(self):
        self.say(JUAN, wordle(1, 4))
        r = self.say(ANA, wordle(1, 4))
        self.assertIn("MATCH", r)
        self.assertIn("Wordle", r)
        self.assertIn("Juan", r)
        self.assertIn("Ana", r)
        self.assertIn("sacaron 4", r)

    def test_tres_con_el_mismo_puntaje(self):
        self.say(JUAN, wordle(1, 4))
        self.say(ANA, wordle(1, 4))
        r = self.say(BETO, wordle(1, 4))
        for nombre in ("Juan", "Ana", "Beto"):
            self.assertIn(nombre, r)

    def test_distinto_puntaje_no_hay_match(self):
        self.say(JUAN, wordle(1, 4))
        self.assertIsNone(self.say(ANA, wordle(1, 3)))

    def test_distinto_puzzle_no_hay_match(self):
        self.say(JUAN, wordle(1, 4))
        self.assertIsNone(self.say(ANA, wordle(2, 4)))

    def test_dos_fallos_no_son_match(self):
        self.say(JUAN, wordle(1, "X"))
        self.assertIsNone(self.say(ANA, wordle(1, "X")))

    def test_match_en_otro_juego(self):
        self.say(JUAN, pedantle(55, 12))
        r = self.say(DANI, pedantle(55, 12))
        self.assertIn("MATCH en Pedantle", r)
        self.assertIn("sacaron 12", r)

    def test_ft_no_cuenta_para_match(self):
        self.say(JUAN, wordle(1, 4))
        self.say(ANA, "hola")
        self.say(BETO, "hola")
        # Ana y Beto juegan juntos con 4: no hay match con Juan
        r = self.say(ANA, wordle(1, 4) + "\nft Beto")
        self.assertIsNone(r)

    def test_con_ft_el_que_manda_no_hace_match(self):
        self.say(JUAN, wordle(1, 4))
        self.say(ANA, "hola")
        r = self.say(BETO, wordle(1, 4) + "\nft Ana")
        self.assertNotIn("MATCH", r or "")


class TestDecimales(BotTest):
    def test_medallas_y_resumen_con_decimales(self):
        self.say(JUAN, perceptle(7, "85.5"))
        self.say(ANA, perceptle(7, 85))
        out = self.say(JUAN, "!resumen")
        self.assertIn("🥇 Juan: 85.5", out)
        self.assertIn("🥈 Ana: 85", out)

    def test_match_con_decimales_iguales(self):
        self.say(JUAN, perceptle(7, "85.5"))
        r = self.say(ANA, perceptle(7, "85,5"))  # punto o coma: mismo puntaje
        self.assertIn("sacaron 85.5", r)

    def test_record_con_decimales(self):
        self.say(JUAN, perceptle(7, "85.5"))
        self.say(JUAN, perceptle(8, "70"))
        self.assertIn("-Perceptle 85.5", self.say(JUAN, "!detalle juan"))


class TestFt(BotTest):
    def test_ft_con_jugador_conocido_carga_a_los_dos(self):
        self.say(ANA, "hola")
        self.assertIsNone(self.say(BETO, wordle(1, 3) + "\nft Ana"))
        self.assertEqual(
            self.results(),
            [("Beto", "wordle", "1", 3, 1, "Ana", HOY), ("Ana", "wordle", "1", 3, 1, "Beto", HOY)],
        )

    def test_ft_alcanza_con_haber_hablado_en_el_grupo(self):
        # el bot registra a cualquiera que escriba con nombre, no hace falta haber mandado un resultado
        self.say(ANA, "buen día")
        self.say(BETO, wordle(1, 3) + "\nft Ana")
        self.assertEqual(len(self.results()), 2)

    def test_ft_con_varios_y_conectores(self):
        for p in (ANA, CAMI):
            self.say(p, "hola")
        self.say(BETO, wordle(1, 3) + "\nft Ana y Cami")
        self.assertEqual({x[0] for x in self.results()}, {"Beto", "Ana", "Cami"})
        self.assertTrue(all(x[4] == 1 for x in self.results()))

    def test_ft_sin_importar_mayusculas_ni_arroba(self):
        self.say(ANA, "hola")
        self.say(BETO, wordle(1, 3) + "\nFT @ana")
        self.assertEqual({x[0] for x in self.results()}, {"Beto", "Ana"})

    def test_ft_con_mencion_de_whatsapp(self):
        self.say(JUAN, "hola")
        self.say(BETO, wordle(1, 3), mentions=[JUAN[0]])
        self.assertEqual({x[0] for x in self.results()}, {"Beto", "Juan"})

    def test_mencion_a_desconocido_lo_crea(self):
        self.say(BETO, wordle(1, 3), mentions=["999@c.us"])
        self.assertEqual({x[0] for x in self.results()}, {"Beto", "999"})

    def test_mencionarse_a_si_mismo_se_ignora(self):
        self.say(BETO, wordle(1, 3), mentions=[BETO[0]])
        self.assertEqual(self.results(), [("Beto", "wordle", "1", 3, 0, "", HOY)])

    def test_ft_con_uno_mismo_se_ignora(self):
        self.say(BETO, wordle(1, 3) + "\nft Beto")
        self.assertEqual(self.results(), [("Beto", "wordle", "1", 3, 0, "", HOY)])

    def test_ft_con_desconocido_avisa_pero_carga_al_que_manda(self):
        r = self.say(BETO, wordle(1, 3) + "\nft Zed")
        self.assertIn("No conozco a: Zed", r)
        self.assertEqual(len(self.results()), 1)

    def test_ft_con_alguien_que_ya_cargo_ese_juego_no_lo_pisa(self):
        self.say(ANA, wordle(1, 4))
        r = self.say(BETO, wordle(1, 3) + "\nft Ana")
        self.assertIn("Ana ya tenía", r)
        por_nombre = {x[0]: x for x in self.results()}
        self.assertEqual(por_nombre["Ana"][3], 4)  # el de Ana no cambió
        self.assertEqual(por_nombre["Beto"][3], 3)

    def test_ft_con_fallo(self):
        self.say(JUAN, "hola")
        self.say(CAMI, wordle(1, "X") + "\nft juan")
        self.assertTrue(all(x[3] == bot.FAIL for x in self.results()))

    def test_ft_es_por_prefijo_de_nombre(self):
        self.say(ANA, "hola")
        self.say(BETO, wordle(1, 3) + "\nft An")
        self.assertEqual({x[0] for x in self.results()}, {"Beto", "Ana"})


class TestJugadores(BotTest):
    def test_se_aprende_el_nombre_aunque_el_primer_mensaje_no_lo_traiga(self):
        self.say(("666@c.us", None), wordle(1, 4))
        self.assertEqual(self.players(), [("666@c.us", "666")])
        self.say(("666@c.us", "Lucho"), "hola")
        self.assertEqual(self.players(), [("666@c.us", "Lucho")])

    def test_hablar_registra_al_jugador(self):
        self.say(JUAN, "hola")
        self.assertEqual(self.players(), [JUAN])

    def test_nombre_elegido_con_comando_no_se_pisa_con_el_de_whatsapp(self):
        self.say(JUAN, "!nombre Pepe")
        self.say(JUAN, "hola")  # WhatsApp sigue diciendo "Juan"
        self.assertEqual(self.players(), [("111@c.us", "Pepe")])


class TestResumen(BotTest):
    def test_sin_resultados(self):
        self.assertIn("Todavía no hay resultados", self.say(JUAN, "!resumen"))

    def test_un_solo_jugador_no_lleva_medalla(self):
        self.say(JUAN, wordle(1, 4))
        out = self.say(JUAN, "!resumen")
        self.assertIn("▫️ Juan: 4", out)
        self.assertNotIn("🥇", out)

    def test_empate_comparte_oro(self):
        self.say(JUAN, wordle(1, 4))
        self.say(ANA, wordle(1, 4))
        out = self.say(JUAN, "!resumen")
        self.assertIn("🥇 Ana: 4", out)
        self.assertIn("🥇 Juan: 4", out)
        self.assertNotIn("🥈", out)

    def test_podio_completo_con_empates(self):
        for who, s in ((JUAN, 3), (ANA, 3), (BETO, 4), (CAMI, 5), (DANI, 6)):
            self.say(who, wordle(1, s))
        out = self.say(JUAN, "!resumen")
        for linea in ("🥇 Ana: 3", "🥇 Juan: 3", "🥈 Beto: 4", "🥉 Cami: 5", "▫️ Dani: 6"):
            self.assertIn(linea, out)

    def test_fallo_no_lleva_medalla_y_va_al_final(self):
        self.say(CAMI, wordle(1, "X"))
        self.say(ANA, wordle(1, 5))
        self.say(JUAN, wordle(1, 4))
        out = self.say(JUAN, "!resumen")
        self.assertIn("🥇 Juan: 4", out)
        self.assertIn("🥈 Ana: 5", out)  # el X no ocupó escalón
        self.assertIn("▫️ Cami: X", out)
        self.assertTrue(out.index("Juan: 4") < out.index("Ana: 5") < out.index("Cami: X"))

    def test_si_fallan_todos_nadie_lleva_medalla(self):
        self.say(JUAN, wordle(1, "X"))
        self.say(ANA, wordle(1, "X"))
        out = self.say(JUAN, "!resumen")
        self.assertIn("▫️ Juan: X", out)
        self.assertIn("▫️ Ana: X", out)
        self.assertNotIn("🥇", out)

    def test_uno_que_resuelve_y_uno_que_falla_el_que_resolvio_lleva_oro(self):
        self.say(JUAN, wordle(1, 6))
        self.say(CAMI, wordle(1, "X"))
        out = self.say(JUAN, "!resumen")
        self.assertIn("🥇 Juan: 6", out)
        self.assertIn("▫️ Cami: X", out)

    def test_mayor_es_mejor_ordena_y_premia_al_mas_alto(self):
        self.say(JUAN, perceptle(7, 70))
        self.say(ANA, perceptle(7, 90))
        out = self.say(JUAN, "!resumen")
        self.assertIn("🥇 Ana: 90", out)
        self.assertIn("🥈 Juan: 70", out)
        self.assertTrue(out.index("Ana: 90") < out.index("Juan: 70"))

    def test_menor_es_mejor_por_defecto_ordena_y_premia_al_mas_bajo(self):
        self.say(JUAN, pedantle(55, 30))
        self.say(ANA, pedantle(55, 12))
        out = self.say(JUAN, "!resumen")
        self.assertIn("🥇 Ana: 12", out)
        self.assertIn("🥈 Juan: 30", out)

    def test_secciones_por_juego_con_su_puzzle(self):
        self.say(JUAN, wordle("1,234", 4))
        self.say(JUAN, pedantle(55, 12))
        out = self.say(JUAN, "!resumen")
        self.assertIn("*Wordle* #1234", out)
        self.assertIn("*Pedantle* #55", out)

    def test_muestra_ft(self):
        self.say(JUAN, "hola")
        self.say(BETO, wordle(1, 3) + "\nft Juan")
        out = self.say(JUAN, "!resumen")
        self.assertIn("Beto: 3 (ft Juan)", out)
        self.assertIn("Juan: 3 (ft Beto)", out)

    def test_solo_cuenta_los_resultados_de_hoy(self):
        self.say(JUAN, wordle(1, 4), day="2026-12-09")
        self.assertIn("Todavía no hay resultados", self.say(JUAN, "!resumen"))


class TestDetalle(BotTest):
    def detalle(self, quien="juan"):
        return self.say(JUAN, f"!detalle {quien}")

    def test_jugador_inexistente(self):
        self.assertIn("No encuentro a 'zzz'", self.detalle("zzz"))

    def test_sin_argumento_muestra_el_propio(self):
        self.say(JUAN, wordle(1, 4))
        out = self.say(JUAN, "!detalle")
        self.assertIn("👤 *Juan*", out)
        self.assertIn("Partidas: 1", out)

    def test_se_puede_buscar_por_numero(self):
        self.say(JUAN, wordle(1, 4))
        self.assertIn("👤 *Juan*", self.detalle("111"))

    def test_medallas_con_empates_y_escalones_densos(self):
        for who, s in ((JUAN, 3), (ANA, 4), (BETO, 4), (CAMI, 5), (DANI, 6)):
            self.say(who, wordle(1, s))
        self.assertIn("🥇 1  🥈 0  🥉 0", self.detalle("juan"))
        self.assertIn("🥇 0  🥈 1  🥉 0", self.detalle("ana"))
        self.assertIn("🥇 0  🥈 1  🥉 0", self.detalle("beto"))  # empata con Ana: misma plata
        self.assertIn("🥇 0  🥈 0  🥉 1", self.detalle("cami"))
        self.assertIn("🥇 0  🥈 0  🥉 0", self.detalle("dani"))

    def test_medallas_respetan_mayor_es_mejor(self):
        for who, s in ((JUAN, 70), (ANA, 90), (BETO, 90), (CAMI, 50)):
            self.say(who, perceptle(7, s))
        self.assertIn("🥇 1  🥈 0  🥉 0", self.detalle("ana"))
        self.assertIn("🥇 1  🥈 0  🥉 0", self.detalle("beto"))
        self.assertIn("🥇 0  🥈 1  🥉 0", self.detalle("juan"))
        self.assertIn("🥇 0  🥈 0  🥉 1", self.detalle("cami"))

    def test_sin_rivales_no_hay_medalla(self):
        self.say(JUAN, wordle(1, 2))
        self.assertIn("🥇 0  🥈 0  🥉 0", self.detalle())

    def test_fallo_no_da_medalla_ni_ocupa_escalon(self):
        self.say(CAMI, wordle(1, "X"))
        self.say(JUAN, wordle(1, 6))
        self.assertIn("🥇 1  🥈 0  🥉 0", self.detalle("juan"))
        self.assertIn("🥇 0  🥈 0  🥉 0", self.detalle("cami"))

    def test_medallas_se_acumulan_entre_puzzles_y_juegos(self):
        self.say(JUAN, wordle(1, 3))
        self.say(ANA, wordle(1, 4))
        self.say(JUAN, wordle(2, 5))
        self.say(ANA, wordle(2, 2))
        self.say(JUAN, perceptle(7, 90))
        self.say(ANA, perceptle(7, 70))
        self.assertIn("🥇 2  🥈 1  🥉 0", self.detalle("juan"))
        self.assertIn("🥇 1  🥈 2  🥉 0", self.detalle("ana"))

    def test_records_menor_para_la_mayoria_y_mayor_para_perceptle(self):
        self.say(JUAN, wordle(1, 5))
        self.say(JUAN, wordle(2, 3))
        self.say(JUAN, perceptle(7, 70))
        self.say(JUAN, perceptle(8, 80))
        out = self.detalle()
        self.assertIn("-Wordle 3", out)
        self.assertIn("-Perceptle 80", out)
        self.assertNotIn("-Wordle 5", out)
        self.assertNotIn("-Perceptle 70", out)

    def test_record_ignora_los_fallos(self):
        self.say(JUAN, wordle(1, 5))
        self.say(JUAN, wordle(2, "X"))
        self.assertIn("-Wordle 5", self.detalle())

    def test_cuenta_partidas_y_por_juego(self):
        self.say(JUAN, wordle(1, 5))
        self.say(JUAN, wordle(2, 3))
        self.say(JUAN, pedantle(55, 12))
        out = self.detalle()
        self.assertIn("Partidas: 3", out)
        por_juego = out.split("Por juego: ")[1].split(", ")
        self.assertCountEqual(por_juego, ["Wordle 2", "Pedantle 1"])

    def test_matches(self):
        self.say(JUAN, wordle(1, 4))
        self.say(ANA, wordle(1, 4))
        self.say(JUAN, wordle(2, 3))
        self.say(ANA, wordle(2, 5))
        self.assertIn("Matches: 1", self.detalle("juan"))

    def test_los_ft_no_cuentan_como_match(self):
        self.say(JUAN, wordle(1, 4))
        self.say(ANA, "hola")
        self.say(BETO, wordle(1, 4) + "\nft Ana")
        self.assertIn("Matches: 0", self.detalle("juan"))

    def test_racha(self):
        self.say(JUAN, wordle(1, 4), day="2026-12-08")
        self.say(JUAN, wordle(2, 4), day="2026-12-09")
        self.say(JUAN, wordle(3, 4), day="2026-12-10")
        self.say(JUAN, pedantle(55, 12), day="2026-12-10")
        out = self.detalle()
        self.assertIn("Racha: 3 día(s) (mejor: 3)", out)
        self.assertIn("-Wordle 3\n -Pedantle 1", out)

    def test_racha_cortada(self):
        self.say(JUAN, wordle(1, 4), day="2026-12-01")
        self.say(JUAN, wordle(2, 4), day="2026-12-02")
        self.assertIn("Racha: 0 día(s) (mejor: 2)", self.detalle())

    def test_falta_jugar_hoy(self):
        self.say(JUAN, wordle(1, 4))
        out = self.detalle()
        self.assertIn("Falta jugar hoy: Pedantle, Krillion, Perceptle, Pedantango", out)
        self.assertNotIn("Falta jugar hoy: Wordle", out)

    def test_si_jugo_todo_no_falta_nada(self):
        for texto in (wordle(1, 4), pedantle(55, 12), krillion(10, 5), perceptle(7, 90), pedantango(5, 7)):
            self.say(JUAN, texto)
        self.assertIn("nada, cebadito", self.detalle())


class TestComandos(BotTest):
    def test_listdles(self):
        out = self.say(JUAN, "!listdles")
        for g in bot.GAMES.values():
            self.assertIn(g["nombre"], out)

    def test_barra_y_mayusculas(self):
        self.assertIn("Todavía no hay resultados", self.say(JUAN, "/resumen"))
        self.assertIn("Todavía no hay resultados", self.say(JUAN, "!RESUMEN"))

    def test_comando_desconocido_no_responde(self):
        self.assertIsNone(self.say(JUAN, "!foo"))

    def test_nombre(self):
        self.assertEqual(self.say(JUAN, "!nombre Pepe"), "Listo, ahora sos Pepe 👍")
        self.assertEqual(self.players(), [("111@c.us", "Pepe")])
        self.say(JUAN, wordle(1, 4))
        self.assertIn("👤 *Pepe*", self.say(JUAN, "!detalle pepe"))

    def test_nombre_vacio_muestra_ayuda(self):
        self.assertIn("Usá: !nombre", self.say(JUAN, "!nombre"))

    def test_nombre_muy_largo(self):
        self.assertIn("muy largo", self.say(JUAN, "!nombre " + "x" * 31))
        self.assertEqual(self.players(), [JUAN])

    def test_nombre_de_30_caracteres_va(self):
        self.assertIn("Listo", self.say(JUAN, "!nombre " + "x" * 30))

    def test_el_comando_no_se_toma_como_resultado(self):
        self.say(JUAN, "!resumen")
        self.assertEqual(self.results(), [])


# ================================ webhook (opcional) ================================
try:
    from fastapi.testclient import TestClient

    HAS_WEB = hasattr(bot, "app")
except ImportError:
    HAS_WEB = False


@unittest.skipUnless(HAS_WEB, "faltan fastapi, requests o httpx")
class TestWebhook(BotTest):
    def setUp(self):
        super().setUp()
        self.client = TestClient(bot.app)
        for p in (patch.object(bot, "send"), patch.object(bot, "GROUP_ID", "")):
            m = p.start()
            self.addCleanup(p.stop)
            if getattr(p, "attribute", "") == "send":
                self.send = m

    def post(self, chat="123@g.us", body="!listdles", **extra):
        payload = {"from": chat, "participant": "111@c.us", "body": body, "_data": {"notifyName": "Juan"}}
        payload.update(extra)
        return self.client.post("/webhook", json={"payload": payload})

    def test_responde_en_el_grupo(self):
        r = self.post()
        self.assertEqual(r.status_code, 200)
        self.send.assert_called_once()
        chat, texto = self.send.call_args.args
        self.assertEqual(chat, "123@g.us")
        self.assertIn("Juegos que conozco", texto)

    def test_resultado_sin_respuesta_no_envia_nada_pero_se_guarda(self):
        self.post(body=wordle(1, 4))
        self.send.assert_not_called()
        self.assertEqual(len(self.results()), 1)

    def test_aprende_el_nombre_de_notifyName(self):
        self.post(body=wordle(1, 4))
        self.assertEqual(self.players(), [JUAN])

    def test_ignora_privados(self):
        self.post(chat="111@c.us")
        self.send.assert_not_called()
        self.assertEqual(self.players(), [])

    def test_ignora_mis_propios_mensajes(self):
        self.post(fromMe=True)
        self.send.assert_not_called()
        self.assertEqual(self.players(), [])

    def test_filtra_por_group_id(self):
        with patch.object(bot, "GROUP_ID", "999@g.us"):
            self.post(chat="123@g.us")
            self.send.assert_not_called()
            self.post(chat="999@g.us")
            self.send.assert_called_once()

    def test_menciones(self):
        self.say(ANA, "hola")
        self.post(body=wordle(1, 3), mentionedIds=[ANA[0]])
        self.assertEqual({x[0] for x in self.results()}, {"Juan", "Ana"})

    def test_si_handle_explota_igual_responde_200_y_no_envia(self):
        with patch.object(bot, "handle", side_effect=RuntimeError("boom")), patch("traceback.print_exc"):
            r = self.post(body="lo que sea")
        self.assertEqual(r.status_code, 200)
        self.send.assert_not_called()

    def test_puntaje_con_decimales_por_webhook(self):
        r = self.post(body=perceptle(7, "85.5"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.results()[0][3], 85.5)

    def test_mensaje_vacio_no_rompe(self):
        r = self.post(body=None)
        self.assertEqual(r.status_code, 200)
        self.send.assert_not_called()

    def test_pick_name_prioriza_data_notifyName(self):
        self.assertEqual(bot._pick_name({"_data": {"notifyName": "A", "pushName": "B"}, "pushName": "C"}), "A")
        self.assertEqual(bot._pick_name({"pushName": "C"}), "C")
        self.assertIsNone(bot._pick_name({}))


# ===================================== demo ========================================
def demo():
    """Una conversación de ejemplo con las respuestas reales del bot."""
    bot.DB_PATH = tempfile.mktemp(suffix=".db")
    try:

        def show(titulo, texto):
            print(f"\n### {titulo}\n{texto}")

        show("Juan 4", bot.handle("111@c.us", "Juan", wordle("1,234", 4)))
        show("Ana 4 (match)", bot.handle("222@c.us", "Ana", wordle("1,234", 4)))
        show("Beto 3 ft Ana (Ana ya cargó)", bot.handle("333@c.us", "Beto", wordle("1,234", 3) + "\nft Ana"))
        show("Cami X ft juan", bot.handle("444@c.us", "Cami", "Wordle 1,234 X/6\nft juan"))
        show("Juan pedantle", bot.handle("111@c.us", "Juan", pedantle(55, 12)))
        show("Dani pedantle (match)", bot.handle("555@c.us", "Dani", pedantle(55, 12)))
        show("!resumen", bot.handle("1@c.us", "x", "!resumen"))
        show("!detalle juan", bot.handle("1@c.us", "x", "!detalle juan"))
        show("!listdles", bot.handle("1@c.us", "x", "!listdles"))
    finally:
        if os.path.exists(bot.DB_PATH):
            os.remove(bot.DB_PATH)


if __name__ == "__main__":
    if sys.argv[1:] == ["demo"]:
        demo()
    else:
        unittest.main()
