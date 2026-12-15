# ---------------------------------------------------------------------------
# JUEGOS: para agregar uno nuevo, sumá una entrada con un regex con grupos
# nombrados (?P<puzzle>...) y (?P<score>...).
# "mayor_es_mejor": True si gana el puntaje más alto (ej: Perceptle).
# "tiempo":True si el resultado se mide por tiempo en resolverlo en vez de un numero entero de intentos/puntos.
# Sin esas claves, se considera que se toman puntos/intentos y que gana el mas bajo.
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
    "4x3": {
        "nombre": "4x3",
        "regex": (
            r"(?P<puzzle>[A-Za-z]+\s+\d{1,2},\s*\d{4}|\d{1,2}\s+de\s+[^\W\d_]+\s+de\s+\d{4})"
            r"\s+(?P<score>\d+(?=\s*points?\b)|Out\s+of\s+guesses)"
        ),
        "mayor_es_mejor": True,
        "fecha": True,
        "weblink": "https://www.hankgreen.com/fourbythree/",
    },
    "chainle": {
        "nombre": "Chainle",
        "regex": r"\bChainle\s+#(?P<puzzle>[\d.,]+)[^\d\n]*?(?P<score>[\d.,]+)\s*🔗",
        "mayor_es_mejor": True,
        "weblink": "https://chainle.io",
    },
    "catfishing": {
        "nombre": "Catfishing",
        "regex": r"catfishing\.net\s*#(?P<puzzle>[\d.,]+)\s*-\s*(?P<score>\d+|X)\s*/\s*\d+",
        "weblink": "https://catfishing.net",
    },
    "colorfle": {
        "nombre": "Colorfle",
        "regex": r"Colorfle\s+#?(?P<puzzle>[\d.,]+)\s+(?:\([^)]*\)\s*)?(?P<score>[1-6X])/6",
        "weblink": "https://colorfle.com/",
    },
    "crayondle": {
        "nombre": "Crayondle",
        "regex": r"Crayondle\s+(?P<puzzle>\d{4}-\d{2}-\d{2}).*?(?P<score>\d+(?:[.,]\d+)?)\s*%",
        "mayor_es_mejor": True,
        "weblink": "https://www.crayondle.com",
    },
    "dialed": {
        "nombre": "Dialed Color",
        "regex": r"Color\s+Daily\s*[—–-]\s*(?P<puzzle>[A-Za-z]+\s+\d{1,2})\s+(?P<score>\d+(?:[.,]\d+)?)\s*/\s*50",
        "mayor_es_mejor": True,
        "weblink": "https://dialed.gg/color",
    },
    "neograms": {
        "nombre": "Neograms",
        "regex": r"Neograms.*?⏱\W*(?P<score>(?:\d+:)?\d{1,2}:\d{2}).*?\bid=(?P<puzzle>\d+)",
        "tiempo": True,
        "weblink": "https://neograms.app/",
    },
    "dailyakari": {
        "nombre": "Daily Akari",
        "regex": r"Daily\s+Akari\D*(?P<puzzle>\d+).*?Solved!\W*(?P<score>(?:\d+:)?\d{1,2}:\d{2})",
        "tiempo": True,
        "weblink": "https://dailyakari.com/",
    },
    "dialedsound": {
        "nombre": "Dialed Sound",
        "regex": r"Sound\s+Daily\s*[—–-]\s*(?P<puzzle>[A-Za-z]+\s+\d{1,2})\s+(?P<score>\d+(?:[.,]\d+)?)\s*/\s*50",
        "mayor_es_mejor": True,
        "weblink": "https://dialed.gg/sound",
    },
    "wordle_es": {
        "nombre": "Wordle Español",
        "regex": r"wordle(?:\s+espa[ñn]ol)?\D+(?P<puzzle>[\d.,]+)\s+[—–-]\s*(?P<score>[1-6X])/6",
        "weblink": "",  # poné acá el link del sitio que usan
    },
}
