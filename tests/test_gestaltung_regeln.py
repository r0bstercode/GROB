"""Gestaltungsregeln Seite <-> Spiel (Schritt S2c, doku\\Gestaltung-Regeln.md; Plan doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md 4.2).

Haelt drei Regeln fest, gelesen aus den Quellen (nicht aus der Doku):
  a) Jede Farbe der Farbtabelle hat in CSS (seiten.STIL) und in GrobBausteine.lua denselben Hex-Wert.
  b) Jeder Baustein, der als "gibt es" oder "weicht ab" gefuehrt ist, existiert auf beiden Seiten (Funktionsname).
  c) Bereiche und Reiter heissen auf beiden Seiten gleich und stehen in derselben Reihenfolge, soweit doku\\Paritaet.md
     "voll" oder "kompakt" sagt. (test_grob_fenster prueft nur die Schluessel im Spiel, test_gestaltung nur die Bereiche der Seite.)

Bekannte Abweichungen stehen unten als benannte Ausnahmen mit Grund. Wird eine angeglichen, schlaegt der Test fehl, bis die
Ausnahme hier geloescht ist: So verschwinden sie beim Umbau (S2d) Stueck fuer Stueck und kommen nicht unbemerkt zurueck.
"""

import re
import unittest
from pathlib import Path

from handel.fenster import (aktivitaetenseiten, analyseseiten, bausteine, handelnseiten, kalenderseiten, karten, lagerseiten,
                            listenseiten, marktansicht, produktionseiten, seiten, versorgungseiten)

PROJEKT = Path(__file__).resolve().parent.parent
ADDON = PROJEKT / "addon" / "RobsHandel"
DOKU = PROJEKT / "doku" / "Gestaltung-Regeln.md"


def lua(name):
    return (ADDON / name).read_text(encoding="utf8")


# ---------------------------------------------------------------------------
# a) Farben: Name -> (Quelle in CSS, Quelle in Lua). CSS: ("var", "gruen") = --gruen in :root, ("klasse", "q2") = .q2{color:...}.
#    Lua: ("GB", "GRUEN") = Konstante GB.GRUEN, ("Q", 2) = GB.QUALITAET[2].
# ---------------------------------------------------------------------------

FARBEN = {
    "gruen": (("var", "gruen"), ("GB", "GRUEN")),
    "gelb": (("var", "gelb"), ("GB", "GELB")),
    "rot": (("var", "rot"), ("GB", "ROT")),
    "leise": (("var", "leise"), ("GB", "GRAU")),
    "blau": (("var", "blau"), ("GB", "BLAU")),
    "gold": (("var", "gold"), ("GB", "GOLD")),
    "text": (("var", "text"), ("GB", "WEISS")),
    "hintergrund": (("var", "bg"), ("GB", "HINTERGRUND")),
    "karte": (("var", "karte"), ("GB", "KARTE")),
    "rand": (("var", "rand"), ("GB", "RAND")),
    "tief": (("var", "tief"), ("GB", "TIEF")),
    "q0": (("klasse", "q0"), ("Q", 0)),
    "q1": (("klasse", "q1"), ("Q", 1)),
    "q2": (("klasse", "q2"), ("Q", 2)),
    "q3": (("klasse", "q3"), ("Q", 3)),
    "q4": (("klasse", "q4"), ("Q", 4)),
    "q5": (("klasse", "q5"), ("Q", 5)),
}

# Bekannte Abweichungen (Gestaltung-Regeln.md, Abschnitt 1). Nicht ohne Robs Entscheidung angleichen.
# q2 bis q5 sind seit D-G2 (Rob, 03.12.2026) auf beiden Seiten die Farben des Clients: keine Ausnahme mehr.
FARB_AUSNAHMEN = {}


def css_farben():
    stil = seiten.STIL
    wurzel = re.search(r":root\{([^}]*)\}", stil).group(1)
    aus = {("var", n): w.lower() for n, w in re.findall(r"--([\w-]+):#([0-9a-fA-F]{6})", wurzel)}
    for n, w in re.findall(r"\.(q\d)\{color:#([0-9a-fA-F]{6})\}", stil):
        aus[("klasse", n)] = w.lower()
    return aus


def lua_farben():
    roh = lua("GrobBausteine.lua")
    aus = {}
    for namen, werte in re.findall(r'(?m)^((?:GB\.[A-Z]+,\s*)*GB\.[A-Z]+)\s*=\s*((?:"[0-9a-fA-F]{6}",\s*)*"[0-9a-fA-F]{6}")\s*$', roh):
        n = [x.strip()[3:] for x in namen.split(",")]
        w = re.findall(r'"([0-9a-fA-F]{6})"', werte)
        if len(n) == len(w):
            aus.update({("GB", a): b.lower() for a, b in zip(n, w)})
    q = re.search(r"(?m)^GB\.QUALITAET = \{(.*)\}$", roh).group(1)
    aus.update({("Q", int(i)): w.lower() for i, w in re.findall(r'\[(\d)\] = "([0-9a-fA-F]{6})"', q)})
    return aus


class Farben(unittest.TestCase):
    def test_jede_farbe_gleich_in_css_und_lua(self):
        css, spiel = css_farben(), lua_farben()
        for name, (c, l) in FARBEN.items():
            with self.subTest(name):
                self.assertIn(c, css, "CSS-Quelle fehlt")
                self.assertIn(l, spiel, "Lua-Konstante fehlt")
                if name in FARB_AUSNAHMEN:
                    self.assertNotEqual(css[c], spiel[l], "%s ist angeglichen: Ausnahme in FARB_AUSNAHMEN loeschen" % name)
                else:
                    self.assertEqual(css[c], spiel[l])

    def test_ausnahmen_nur_fuer_bekannte_farben(self):
        self.assertLessEqual(set(FARB_AUSNAHMEN), set(FARBEN))

    def test_farbtabelle_der_doku_nennt_jede_farbe(self):
        doku = DOKU.read_text(encoding="utf8")
        css, spiel = css_farben(), lua_farben()
        for name, (c, l) in FARBEN.items():
            with self.subTest(name):
                self.assertRegex(doku, r"\| %s \|" % re.escape(name))
                self.assertIn(css[c], doku.lower())


# ---------------------------------------------------------------------------
# b) Baustein-Paare: (Name, Seite "modul.funktion" oder None, Spiel "GB.Funktion" oder None, Zustand)
#    Zustand: "gleich" (beide da, dieselbe Regel, geprueft), "gibt es" (beide da, gleich gemeint), "weicht ab" (beide da, Abweichung in der Doku), "fehlt" (eine Seite fehlt).
# ---------------------------------------------------------------------------

BAUSTEINE = (
    ("Itemzeile", "bausteine.item", "GB.BaueItemZeile", "weicht ab"),
    ("Item-Bild", "seiten.icon", "GB.SetzeIcon", "weicht ab"),
    ("Kennzahl", "seiten.kacheln", "GB.BaueKennzahl", "weicht ab"),
    ("Kachelreihe", "seiten.kacheln", "GB.BaueKachelReihe", "gibt es"),      # S2d
    ("Statuszeile", "karten._block_kopf", "GB.BaueStatusZeile", "gibt es"),
    ("Leer", "bausteine.leer", "GB.BaueLeer", "gibt es"),
    ("Kurzinfo", "bausteine.info", "GB.BaueTippText", "weicht ab"),
    ("Kuerzen", "bausteine.kuerze", "GB.BaueTippText", "gibt es"),
    ("Reiter", "bausteine.reiter", "GB.BaueKnopf", "weicht ab"),
    ("Bestandsbalken", "bausteine.balken", "GB.BaueBestandBalken", "weicht ab"),
    ("Zustand", "seiten.zustand", "GB.Status", "weicht ab"),
    ("Geld", "seiten.geld", "GB.Geld", "gleich"),             # D-G3 umgesetzt: eine Regel, Abschnitt 5
    ("Datenstand", "bausteine.datenstand", "GB.StandText", "gibt es"),
    ("Dauer", "seiten.dauer", "GB.Dauer", "weicht ab"),
    ("Alter", "seiten.vor", "GB.Alter", "weicht ab"),
    ("Preisverlauf gross", "seiten.diagramm", "GB.BaueVerlauf", "weicht ab"),
    ("Liniengraph", "karten._block_gold", "GB.BaueLinienGraph", "gibt es"),
    ("Verweis", "bausteine.verweis", "GB.BaueAktion", "weicht ab"),
    ("Tabelle", "bausteine.tabelle", "GB.BaueTabelle", "weicht ab"),       # S2d: Blaettern statt Rollen, Tooltip statt Aufklappen
    ("Aufklappen", "bausteine.detail", None, "fehlt"),
    ("Filterleiste", "bausteine.filterleiste", "GB.BaueFilterLeiste", "gibt es"),   # S2d
    ("Belegwort", "bausteine.beleg", "GB.Beleg", "gibt es"),               # S2d
    ("Zahl", "seiten.zahl", "GB.Zahl", "gleich"),                         # S2d, tests\test_grob_s2d_bausteine.py
    ("Beruf", "bausteine.beruf", None, "fehlt"),
    ("Preisgraph klein", "bausteine.sparkline", "GB.BaueSparkline", "weicht ab"),
    ("Auswahl", None, "GB.BaueAuswahl", "fehlt"),   # Aufklappliste; die Seite hat nur das HTML-<select>, keine Funktion
    ("Abschnitt", None, "GB.BaueAbschnitt", "fehlt"),
    ("Karte", None, "GB.BaueKarte", "fehlt"),       # die Seite hat .karte/.block nur als CSS, keine Funktion; im Spiel GB.BaueKarte/GB.FuelleKarte
    ("Drei Betraege", None, "GB.BaueDreiBetraege", "fehlt"),
)
ZUSTAENDE = ("gleich", "gibt es", "weicht ab", "fehlt")
MODULE = {"bausteine": bausteine, "seiten": seiten, "karten": karten}


def seite_da(pfad):
    modul, name = pfad.split(".")
    return callable(getattr(MODULE[modul], name, None))


def spiel_da(pfad):
    return re.search(r"(?m)^function %s\(" % re.escape(pfad), lua("GrobBausteine.lua")) is not None


class Bausteine(unittest.TestCase):
    def test_paare_existieren(self):
        for name, seite, spiel, zustand in BAUSTEINE:
            with self.subTest(name):
                self.assertIn(zustand, ZUSTAENDE)
                if zustand in ("gleich", "gibt es", "weicht ab"):
                    self.assertTrue(seite and seite_da(seite), seite)
                    self.assertTrue(spiel and spiel_da(spiel), spiel)
                else:
                    # "fehlt": genau eine Seite ist genannt und da. Kommt das Gegenstueck, hier eintragen und Zustand aendern.
                    self.assertEqual((seite is None) + (spiel is None), 1)
                    if seite:
                        self.assertTrue(seite_da(seite), seite)
                    if spiel:
                        self.assertTrue(spiel_da(spiel), spiel)

    def test_gb_fuelle_zu_jedem_baue(self):
        """Zu einem Paar-Baustein im Spiel gehoert die Fuell-Funktion, wo es sie gibt (Bauen einmal, Fuellen je Zeichnen)."""
        for _, _, spiel, _ in BAUSTEINE:
            if spiel and spiel.startswith("GB.Baue") and spiel not in ("GB.BaueTippText", "GB.BaueKnopf", "GB.BaueAktion", "GB.BaueLeer",
                                                                     "GB.BaueAbschnitt", "GB.BaueAuswahl"):
                gegen = spiel.replace("GB.Baue", "GB.Fuelle")
                if spiel in ("GB.BaueVerlauf", "GB.BaueLinienGraph"):
                    gegen = spiel.replace("GB.Baue", "GB.Zeichne")
                with self.subTest(spiel):
                    self.assertTrue(spiel_da(gegen), gegen)

    def test_geld_ist_gleich(self):
        """Keine Ausnahme mehr fuer Geld: die drei Arten gibt es auf beiden Seiten, die Doku fuehrt das Paar als gleich."""
        for art, gb in (("regel", "GB.Geld"), ("genau", "GB.GeldGenau"), ("kurz", "GB.Kurz")):
            with self.subTest(art):
                self.assertIn(art, seiten.GELDARTEN)
                self.assertTrue(spiel_da(gb), gb)
        doku = DOKU.read_text(encoding="utf8")
        self.assertIn("| Geld | `seiten.geld` | `GB.Geld`/`GB.GeldGenau`/`GB.Kurz` | gleich |", doku)
        self.assertNotIn("| Seite `seiten.geld` | Spiel `GB.Geld`", doku)       # die alte Tabelle "Heute" ist weg

    def test_doku_regel_auswahl_und_knopf(self):
        """Welle 5: die Aufklappliste steht als Zeile in der Tabelle, die Regel "nicht durchschalten" und "Rahmen und Grund" im Text."""
        doku = DOKU.read_text(encoding="utf8")
        self.assertIn("| Auswahl | – (`<select>` im HTML) | `GB.BaueAuswahl`", doku)
        self.assertIn("nie durch Durchschalten", doku)
        self.assertIn("Knöpfe haben Rahmen und Grund", doku)

    def test_doku_fuehrt_jedes_paar(self):
        doku = DOKU.read_text(encoding="utf8")
        for name, seite, spiel, zustand in BAUSTEINE:
            with self.subTest(name):
                self.assertIn(name, doku)
                for p in (seite, spiel):
                    if p:
                        self.assertIn(p.split(".")[-1], doku)


# ---------------------------------------------------------------------------
# c) Bereiche und Reiter: Namen (deutsch) und Reihenfolge gleich, soweit das Ziel im Spiel "voll" oder "kompakt" ist
# ---------------------------------------------------------------------------

# Reiter der Seite mit Ziel "nein" im Spiel (doku\Paritaet.md, Abschnitt 2): fehlen im Spiel mit Absicht.
ZIEL_NEIN = {
    ("markt", "Ganzes AH"): "Leistung: ~7.000 Items mit Orderbuechern sind zu gross fuer Daten.lua",
    ("analysen", "Historie"): "Technik und Rueckschau",
    ("analysen", "Probekonto"): "Messlatte, nicht Spielen",
    ("analysen", "Versuche"): "Technik",
    ("analysen", "Marktvergleich"): "Technik, nur ueber den Companion",
    ("system", "Import"): "Einrichtung gehoert zum Companion",
    ("system", "Addon"): "Technik",
    ("system", "Muster"): "Entwicklerseite",
    ("system", "Einrichtung"): "Einrichtung gehoert zum Programm (Addon installieren, Fassung, Zweck)",
}
# Bereiche nur im Spiel (bekannte Abweichungen). "gilde" verschwindet, wenn die Seite einen Bereich Gilde bekommt.
NUR_SPIEL = {
    "am_ah": "Bedienung am Auktionshaus (Kaufen, Verkaufen, Meine Auktionen); auf der Seite verteilt auf Handeln und Listen, "
             "bleibt nur im Spiel (Paritaet.md: 'Nur im Spiel')",
    "gilde": "Paritaet.md: Ziel voll, braucht keinen Companion; die Seite hat den Bereich noch nicht (GS11-GS13)",
}


def seite_reiter():
    """{bereich: [Reitertitel]} der Seite in Reihenfolge der Leiste."""
    quellen = {"handeln": handelnseiten.REITER, "lager": lagerseiten.REITER, "versorgung": versorgungseiten.REITER,
               "listen": listenseiten.REITER, "produktion": produktionseiten.REITER, "markt": marktansicht.REITER,
               "kalender": kalenderseiten.REITER, "aktivitaeten": aktivitaetenseiten.REITER, "analysen": analyseseiten.ANALYSEN}
    aus = {b: [t for _, t in quellen[b]] if b in quellen else [] for b, _, _ in seiten.BEREICHE}
    # System: Reiter der Seite /system, dann die weiteren Unterseiten der Leiste (Datenstand, Muster)
    # Analysen: der Zeitstrahl ist auf der Seite eine Unterseite der Leiste, im Spiel ein Reiter (S12)
    aus["analysen"] += [t for k, _, t in dict((b, u) for b, _, u in seiten.BEREICHE)["analysen"][1:]]
    aus["system"] = [t for _, t in analyseseiten.SYSTEM] + [t for k, _, t in dict((b, u) for b, _, u in seiten.BEREICHE)["system"][1:]]
    return aus


def spiel_reiter():
    """[(bereich, Bereichsname, [Reitertitel])] aus Grob.lua und den deutschen Texten in GrobSprache.lua."""
    sprache = lua("GrobSprache.lua")
    de = dict(re.findall(r'(?m)^  (\w+) = "(.*)",$', sprache[sprache.index("local DE = {"):sprache.index("local EN = {")]))
    aus = []
    for b, reiter in re.findall(r'(?m)^  \{ "(\w+)", \{([^}]*)\} \},', lua("Grob.lua")):
        aus.append((b, de["bereich_" + b], [de["reiter_" + r] for r in re.findall(r'"(\w+)"', reiter)]))
    return aus


class BereicheUndReiter(unittest.TestCase):
    def test_bereiche_gleich_benannt_und_geordnet(self):
        seite = [(k, n) for k, n, _ in seiten.BEREICHE]
        spiel = [(k, n) for k, n, _ in spiel_reiter() if k not in NUR_SPIEL]
        self.assertEqual(spiel, seite)

    def test_nur_spiel_ist_wirklich_nur_im_spiel(self):
        seite = {k for k, _, _ in seiten.BEREICHE}
        spiel = {k for k, _, _ in spiel_reiter()}
        for k in NUR_SPIEL:
            with self.subTest(k):
                self.assertIn(k, spiel)
                self.assertNotIn(k, seite, "%s gibt es jetzt auf der Seite: Ausnahme in NUR_SPIEL loeschen" % k)

    def test_reiter_gleich_benannt_und_geordnet(self):
        seite = seite_reiter()
        for b, _, reiter in spiel_reiter():
            if b in NUR_SPIEL:
                continue
            with self.subTest(b):
                soll = [t for t in seite[b] if (b, t) not in ZIEL_NEIN]
                self.assertEqual(reiter, soll)

    def test_ziel_nein_steht_auf_der_seite(self):
        seite = seite_reiter()
        for (b, t) in ZIEL_NEIN:
            with self.subTest((b, t)):
                self.assertIn(t, seite[b])


if __name__ == "__main__":
    unittest.main()
