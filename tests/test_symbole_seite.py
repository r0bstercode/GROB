"""Symbolsatz auf der Seite (S13 zweite Haelfte, S11 "gleich in Programm und Spiel"; doku\\Gestaltung-Regeln.md "Symbolsatz").

- Vollstaendig (S13 "Absicherung"): jeder Menuebereich, jede Taetigkeit, jeder Beruf, jede Aktion und jeder Zustand, den die Seite
  kennt, hat einen Eintrag in symbole.toml; die Woerter der Seite finden ihn. Fehlende Begriffe stehen als bekannte Luecke in LUECKEN
  (eingetragen werden sie in symbole.toml, nicht hier); eine neue Luecke macht den Test rot.
- Menue: je Bereich dasselbe Bild wie im Spiel (bereich_<kennung>, Grob.lua GB.SymPfad), 18 px, per CSS vor dem Namen.
- Muenzen: Bilder aus dem Symbolsatz; der Text der Betraege bleibt byte-gleich (Export, Tests, Protokoll).
- Symbol vor dem Wort ueber die Bausteine (Spaltenart aktion, spalte(symbole=), filterleiste, kacheln, zustand); ohne style-Attribut,
  gleiche Groesse je Zeilenart; das Skript setzt fuer uebrige Woerter dieselben Bilder aus derselben Liste.
"""

import re
import unittest
from unittest import mock

from handel import geld, symbole
from handel.auswertung import historie, rundenhistorie, zeitstrahl as zs
from handel.fenster import (aktivitaetenseiten, analyseseiten, bausteine as b, datenstandseiten, handelnseiten, karten, lagerseiten,
                            listenseiten, produktionseiten, seiten, versorgungseiten)
from tests import hilfe

# Begriffe, die die Seite kennt, fuer die symbole.toml noch keinen Eintrag hat (03.12.2026). Eintragen macht der Symbolsatz
# (symbole.toml, Agent "Aufraeumen"); danach die Zeile hier streichen.
# Stand 04.12.2026: alle vier frueheren Luecken (aktion_herstellen_lassen, aktion_beobachten, taetigkeit_draussen, taetigkeit_quest)
# sind eingetragen.
LUECKEN = set()


def seite_kennt():
    """{begriff: wort der Seite} fuer alles, was die Seite als Aktion, Taetigkeit, Beruf, Zustand oder Menuebereich zeigt."""
    k = {}
    for tabelle in (handelnseiten.AKTION_WORT, karten.AKTION_WORT, karten.AKTION_NAME, historie.ART_NAME):
        for x, w in tabelle.items():
            k["aktion_" + x] = w
    for x, w in lagerseiten.EMPFEHLUNG:
        k["aktion_" + x] = w
    for x, w in list(produktionseiten.WEG_WORT.items()) + list(listenseiten.WEG_WORT.items()):
        if x != "offen":                                         # "offen" ist kein Weg, sondern "noch kein Urteil"
            k["aktion_" + x.replace(" ", "_")] = w
    for x in ("kaufen", "einstellen", "herstellen", "behalten", "farmen", "pruefen"):      # die Aktionen aus dem Auftrag (S13)
        k.setdefault("aktion_" + x, x)
    for x, w in list(aktivitaetenseiten.ART.items()) + list(analyseseiten.ART_RUNDE.items()):
        k["taetigkeit_" + x] = w
    for x in rundenhistorie.ARTEN:
        k.setdefault("taetigkeit_" + x, x)
    k.update({"taetigkeit_raid": "Raidabend", "taetigkeit_dungeon": "Dungeon-Run", "taetigkeit_draussen": "draußen", "taetigkeit_quest": "Quest"})
    for x, w in datenstandseiten.BERUF_WORT.items():
        k[symbole.nach_wort(w, ("beruf",)) or symbole.beruf_begriff(x)] = w
    for x, (w, _, _) in seiten.ZUSTAND.items():
        k["zustand_" + x] = w
    for x in ("ok", "warnung", "fehler", "unterwegs", "post"):                             # die Zustaende aus dem Auftrag (S13)
        k.setdefault("zustand_" + x, x)
    for x, name, _ in seiten.BEREICHE:
        k["bereich_" + x] = name
    for begriff in zs.ART_SYMBOL.values():
        if begriff:
            k.setdefault(begriff, begriff)
    return k


class Vollstaendig(unittest.TestCase):
    def test_jeder_begriff_der_seite_hat_einen_eintrag(self):
        alle = symbole.alle()
        fehlt = {k for k in seite_kennt() if k not in alle}
        self.assertEqual(fehlt - LUECKEN, set(), "neue Begriffe ohne Eintrag in symbole.toml")

    def test_luecken_sind_noch_luecken(self):
        """Ist eine Luecke geschlossen, steht sie hier nicht mehr (sonst bleibt die Liste veraltet stehen)."""
        geschlossen = {k for k in LUECKEN if k in symbole.alle()}
        self.assertEqual(geschlossen, set(), "in symbole.toml eingetragen: aus LUECKEN streichen")

    def test_woerter_der_seite_finden_ihr_symbol(self):
        """Was als einzelnes Wort in Tabellen und Filtern steht, findet seinen Begriff ueber das Wort (Spaltenart aktion, filterleiste)."""
        for tabelle in (handelnseiten.AKTION_WORT, karten.AKTION_WORT, karten.AKTION_NAME, historie.ART_NAME):
            for x, w in tabelle.items():
                with self.subTest(w):
                    gefunden = symbole.nach_wort(w, b.AKTION_GRUPPEN)
                    self.assertIsNotNone(gefunden)
                    self.assertEqual(symbole.eintrag(gefunden)["quelle"], symbole.eintrag("aktion_" + x)["quelle"])   # dasselbe Bild
        for w in list(aktivitaetenseiten.ART.values()) + ["Raidabend", "Dungeon-Run"]:
            self.assertTrue(symbole.nach_wort(w, ("taetigkeit",)), w)
        for w in datenstandseiten.BERUF_WORT.values():
            self.assertTrue(symbole.nach_wort(w, ("beruf",)), w)

    def test_menue_wie_im_spiel(self):
        """Jeder Bereich der Seite und des Spiels hat sein Symbol; die Seite zeigt dasselbe Bild wie GB.SymPfad('bereich_...')."""
        for kennung, _, unter in seiten.BEREICHE:
            with self.subTest(kennung):
                e = symbole.eintrag("bereich_" + kennung)
                self.assertIsNotNone(e)
                if "datei" in e and symbole._bild_da(e["datei"], None):
                    self.assertIn('.bereiche a[href="%s"]::before{background-image:url(/icon/%d.png)' % (unter[0][1], e["datei"]), seiten.STIL)


class Marke(unittest.TestCase):
    def test_bild_ohne_style_mit_klasse(self):
        with mock.patch.object(symbole, "_bild_da", return_value=True):
            m = symbole.marke("aktion_kaufen", 16)
            self.assertRegex(m, r"^<img class='sym g16' src='/icon/\d+\.png' alt='' aria-hidden='true' title='Kaufen'>$")
            self.assertIn("class='sym g22 rand'", symbole.marke("beruf_alchemy", 22))      # Rahmen des Icons abgeschnitten (CSS .rand)
            self.assertIn("class='sym g18", symbole.marke("bereich_lager", 18))
            self.assertIn("class='sym g16", symbole.marke("aktion_kaufen", 14))            # naechste erlaubte Groesse
            for m in (symbole.marke("aktion_kaufen"), symbole.marke("aktion_einstellen")):
                self.assertNotIn("style=", m)

    def test_zeichen_per_css_nicht_als_text(self):
        z = symbole.marke("aktion_einstellen", 16)
        self.assertEqual(z, "<span class='sym z g16 t-text' data-z='›' aria-hidden='true' title='Einstellen'></span>")
        self.assertIn("span.sym.z::before{content:attr(data-z)}", seiten.STIL)
        for klasse in symbole.FARB_KLASSE.values():
            self.assertIn(".%s{" % klasse, seiten.STIL.replace("}.", "}\n."))

    def test_unbekannt_oder_ohne_bild_leer(self):
        self.assertEqual(symbole.marke("gibt_es_nicht"), "")
        self.assertEqual(symbole.marke(None), "")
        self.assertEqual(symbole.marke("aktion_kaufen", "kaputt"), "")
        with mock.patch.object(symbole, "_bild_da", return_value=False):
            self.assertEqual(symbole.marke("aktion_kaufen"), "")

    def test_nach_wort(self):
        self.assertEqual(symbole.nach_wort("Kaufen"), "aktion_kaufen")
        self.assertEqual(symbole.nach_wort("  kaufen "), "aktion_kaufen")
        self.assertEqual(symbole.nach_wort("Alchemie"), "beruf_alchemy")
        self.assertEqual(symbole.nach_wort("Angeln", ("taetigkeit",)), "taetigkeit_angeln")
        self.assertEqual(symbole.nach_wort("Farmen"), "aktion_farmen")                    # Aktion vor Taetigkeit
        self.assertEqual(symbole.nach_wort("Farmen", ("taetigkeit",)), "taetigkeit_farmen")
        self.assertIsNone(symbole.nach_wort("Kaufen", ("beruf",)))
        self.assertIsNone(symbole.nach_wort("Thorium Bar"))
        self.assertIsNone(symbole.nach_wort(None))
        for w, begriff in symbole.ALIAS.items():
            self.assertIn(begriff, symbole.alle(), w)


class Bausteine(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(symbole, "_bild_da", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_spalte_setzt_das_symbol_vor_das_wort(self):
        html = b.tabelle([b.spalte("Aktion", "aktion"), b.spalte("Zweck"), b.spalte("Tätigkeit", symbole=("taetigkeit",))],
                         [b.zeile("Kaufen", "Kaufen", "Angeln"), b.zeile("Nachsehen", "x", "Dungeon"), b.zeile(b.Html("<b>Kaufen</b>"), None, "Mars")])
        self.assertIn("<td class='a'>Kaufen</td>", html)                         # Spalte aktion bleibt Text: das Skript setzt das Symbol
        zellen = re.findall(r"<td[^>]*>(.*?)</td>", html)
        self.assertEqual(zellen[1], "Kaufen")                                     # Textspalte: kein Symbol
        self.assertRegex(zellen[2], r"^<img class='sym g16 rand'[^>]*>Angeln$")    # davor, ohne Tooltip
        self.assertEqual(zellen[3], "Nachsehen")
        self.assertIn("Nachsehen", symbole.wort_bilder())                         # ... das Skript kennt das Wort (ALIAS -> aktion_pruefen)
        self.assertEqual(b.tabelle([b.spalte("Aktion", "aktion", symbole=b.AKTION_GRUPPEN)], [b.zeile("Kaufen")]).count("class='sym g16'"), 1)
        self.assertEqual(zellen[6], "<b>Kaufen</b>")                              # Html bleibt, wie es ist
        self.assertEqual(zellen[8], "Mars")                                       # unbekannt: nur das Wort
        self.assertNotIn("style=", html)

    def test_wort_und_symbol(self):
        self.assertRegex(b.wort("Halten", "aktion_halten"), r"^<img class='sym g16'[^>]*>Halten$")
        self.assertEqual(b.wort("<x>", "gibt_es_nicht"), "&lt;x&gt;")
        self.assertEqual(b.wort("Thorium"), "Thorium")
        self.assertIn("title='Gold'", b.symbol("geld_gold"))                     # allein: das Wort steht im Tooltip

    def test_filterleiste(self):
        html = b.filterleiste([("Tätigkeit", [("alle", "/a", True), ("Angeln", "/a?a=angeln", False), ("Alchemie", "/a?b=1", False)])])
        self.assertIn("href='/a?a=angeln'><img class='sym g16", html)
        self.assertIn("href='/a?b=1'><img class='sym g16 rand", html)
        self.assertIn("aria-current='true'>alle</a>", html)

    def test_kachel_mit_symbol_vor_dem_titel(self):
        html = seiten.kacheln([("Posten gedeckt", "4 von 16", "nichts fehlt", "gruen", "bereich_versorgung"), ("Gold", "1g", "")])
        self.assertRegex(html, r"<div class='kachel gruen ms'><b>Posten gedeckt</b><span>4 von 16</span><small>nichts fehlt</small><img class='sym g16' src='/icon/\d+\.png' alt='' aria-hidden='true'></div>")
        self.assertIn(".kachel.ms>.sym{position:absolute", seiten.STIL)       # steht im Bild links vor dem Titel
        self.assertIn("<b>Gold</b>", html)

    def test_zustand_mit_symbol_sonst_zeichen(self):
        self.assertRegex(seiten.zustand("bereit"), r"^<span class='zustand gruen'><img class='sym g16' src='/icon/\d+\.png' alt='' aria-hidden='true'>Bereit</span>$")
        self.assertIn("data-z='-'", seiten.zustand("unter_grenze"))              # Zeichen aus dem Symbolsatz (schlicht)
        with mock.patch.object(symbole, "_bild_da", return_value=False):
            self.assertEqual(seiten.zustand("bereit"), "<span class='zustand gruen'>✓ Bereit</span>")   # ohne Bild: das alte Zeichen

    def test_seiten_setzen_den_begriff_nach_schluessel(self):
        """Wo die Seite den Schluessel kennt, nimmt sie den Begriff wie das Spiel ("aktion_" .. aktion), nicht das Wort."""
        self.assertEqual(handelnseiten._aktion_wort({"aktion": "pruefen"}), "Nachsehen")   # Handeln: Text, Symbol vom Skript
        for wort in handelnseiten.AKTION_WORT.values():
            self.assertIn(wort, symbole.wort_bilder(), wort)                      # jedes Aktionswort der Seite bekommt eins
        h = lagerseiten._aktion("Händler/behalten", "haendler_oder_behalten")
        self.assertIn("/icon/%d.png" % symbole.eintrag("aktion_haendler_oder_behalten")["datei"], h)
        self.assertEqual(lagerseiten._aktion("–", None), "–")
        self.assertIn("class='sym", produktionseiten._urteil("Herstellen", "")[0])
        self.assertNotIn("class='sym", produktionseiten._urteil("lohnt", "")[0])


class MenueUndMuenzen(unittest.TestCase):
    def test_menue_markup_bleibt_der_name(self):
        if not (hilfe.HIER.parent / "daten" / "icons").is_dir():      # Bilder aus dem eigenen Spiel, nur auf einem eingerichteten Rechner
            self.skipTest("keine Spiel-Icons unter daten\\icons (frischer Checkout, öffentliches Paket)")
        html = seiten.rahmen("x", "", nav="lager")
        leiste = html[html.index('<div class="bereiche">'):html.index("</nav>")]
        self.assertIn('<a class="an" href="/lager">Lager</a>', leiste)          # das Symbol steht per CSS davor, der Link bleibt der Name
        regel = re.search(r'(\.bereiche a\[href="/"\]::before[^{]*)\{content:"";display:inline-block;width:18px;height:18px', seiten.STIL)
        self.assertIsNotNone(regel)                                              # 18 px wie die Regel "Menue"

    def test_muenzen_aus_dem_symbolsatz_text_bleibt(self):
        for k, begriff in (("g", "geld_gold"), ("s", "geld_silber"), ("c", "geld_kupfer")):
            self.assertIn(".mz.%s{background-color:#" % k, seiten.STIL)
            self.assertIn("background-image:url(/icon/%d.png)}" % symbole.eintrag(begriff)["datei"], seiten.STIL)
        self.assertEqual(geld.text(8934812), "893g 48s")                         # Textform (Export, Tests, Protokoll) unveraendert
        self.assertEqual(seiten.geld(8934812, "genau"), "893g 48s 12c")
        self.assertIn("function muenzen(", seiten.SKRIPT)

    def test_skript_nimmt_dieselbe_liste(self):
        woerter = symbole.wort_bilder()
        m = re.search(r"var SY=(\{.*?\});", seiten.SKRIPT)
        import json
        self.assertEqual(json.loads(m.group(1)), json.loads(json.dumps(woerter, sort_keys=True)))
        if "Kaufen" in woerter:                                                  # das Wort wie in der Liste geschrieben
            self.assertEqual(woerter["Kaufen"], ["i", symbole.eintrag("aktion_kaufen")["datei"], 0])
        self.assertEqual(woerter.get("Einstellen"), ["z", "t-text", "›"])
        self.assertNotIn("einstellen", woerter)
        self.assertIn("SY[(z.textContent||\"\").trim()]", seiten.SKRIPT)       # genauer Vergleich, kein toLowerCase
        self.assertNotIn(".style", seiten.SKRIPT)                                # keine Stilangaben am Element
        self.assertNotIn(".sy{", seiten.STIL)                                    # die alte, eigene Bildliste (icons.SYMBOLE) ist weg


class Musterseite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("symbole_seite")

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_muster_zeigt_symbole_ohne_style(self):
        html = b.seite_muster(self.con, self.k, hilfe.DL_2)
        self.assertIn("<h2>Symbole</h2>", html)
        self.assertNotIn(" style=", html)


if __name__ == "__main__":
    unittest.main()
