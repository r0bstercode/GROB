"""Die Grenzfaelle der einen Geldregel (D-G3, doku\\Gestaltung-Regeln.md Abschnitt 5) an EINER Stelle fuer Seite und Spiel.

FAELLE laufen gegen das Addon (tests\\test_geldregel_addon.py: Kern.lua RH.Geld) und gegen die Seite (tests\\test_geldregel_seite.py:
handel\\geld.py text, dazu das Skript der Seite). LESEN laufen gegen den Leser der Eingabefelder auf beiden Seiten (ListenEdit.lua
Liste.LiesGeld und handel\\geld.py lies). Wer hier etwas aendert, aendert es fuer beide; auseinanderlaufen koennen sie so nicht.
"""

# kupfer -> (regel, genau, kurz)
FAELLE = [
    (0, "0c", "0c", "0c"),
    (1, "1c", "1c", "1c"),
    (99, "99c", "99c", "99c"),
    (100, "1s", "1s", "1s"),
    (101, "1s 01c", "1s 01c", "1s 01c"),
    (1761, "17s 61c", "17s 61c", "17s 61c"),
    (9999, "99s 99c", "99s 99c", "99s 99c"),
    (10000, "1g 00s", "1g 00s", "1g 00s"),
    (10049, "1g 00s", "1g 00s 49c", "1g 00s"),
    (10050, "1g 01s", "1g 00s 50c", "1g 01s"),
    (19999, "2g 00s", "1g 99s 99c", "2g 00s"),          # Rundung bei ...99c: auf das naechste Silber, ueber die Goldgrenze
    (120500, "12g 05s", "12g 05s", "12g 05s"),
    (8934812, "893g 48s", "893g 48s 12c", "893g"),
    (999950, "100g 00s", "99g 99s 50c", "100g"),       # kurz: ab gerundeten 100 g nur ganzes Gold
    (999949, "99g 99s", "99g 99s 49c", "99g 99s"),
    (12340500, "1.234g 05s", "1.234g 05s", "1.234g"),
    (123456789012, "12.345.678g 90s", "12.345.678g 90s 12c", "12.345.679g"),
    (-1761, "-17s 61c", "-17s 61c", "-17s 61c"),
    (-8934812, "-893g 48s", "-893g 48s 12c", "-893g"),
    (-0.4, "0c", "0c", "0c"),                           # kein "-0c"
    (99.5, "1s", "1s", "1s"),                           # Bruchteile: auf ganzes Kupfer gerundet
]

# Eingabe eines Geldfelds -> Kupfer; None = Fehler (der Wert wird nicht geschrieben, ein Satz erklaert es)
LESEN = [
    ("16g", 160000), ("52s", 5200), ("75c", 75), (" 75c ", 75), ("16g 50s", 165000), ("16g 50s 20c", 165020),
    ("16G50S20C", 165020), ("1600c", 1600), ("12g 05s", 120500), ("50s", 5000), ("1.234g", 12340000),
    ("1.234g 05s 12c", 12340512), ("12.345g", 123450000), ("893g 48s 12c", 8934812),
    ("1600", 16000000), ("12,5", 125000), ("12.5", 125000), ("1,25", 12500), ("0", 0), ("1000000g", 10000000000),
    ("16x", None), ("5g 3g", None), ("g", None), ("-5g", None), ("-5", None), ("1,2,3", None), ("1000001g", None), ("1.23g", None),
    ("1.2345g", None), (".234g", None), ("1..234g", None), ("12g 50", None), ("1e3", None), ("zwölf", None), ("12 g 50 s x", None),
]
