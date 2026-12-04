"""Versorgung, Stufen V2 bis V4: die Arbeitsansicht Versorgung (seit D-1 statt der alten Seite) und der Hinweis auf "Heute" gegen
einen von Hand gebauten Stand und Zettel.

Die Rechnung (handel.auswertung.versorgung und .vorratskauf) ist hier nicht beteiligt; die Werte sind Beispiele und stehen nur im Test.
"""

import re
import sys
import types
import unittest
import urllib.request
from unittest import mock

from handel.fenster import karten, seiten, server, versorgungseiten
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe

T0 = 1796100000
MODUL = "handel.auswertung.versorgung"
KAUF = "handel.auswertung.vorratskauf"
NEU_JE_ITEM = ("je_abend", "kosten_je_abend", "kosten_je_stunde")


def _item(name, zustand, platz, bestand, mindest, ziel, **mehr):
    i = dict(schluessel="i:%d" % mehr.get("item_id", 1), item_id=1, name=name, qualitaet=1, platz=platz, wirkung_text=None, dauer_min=60,
             ausschluss=None, cooldown=None, nach_tod=None, im_raid=None, herkunft="ah", gebunden=False, beleg="nachgelesen", quelle="Wowhead",
             gemessen=None, bestand=bestand, orte={}, mindest=mindest, ziel=ziel, hoechst=ziel * 2, zustand=zustand, stapel=5, plaetze_ziel=1,
             preis=10000, kosten_mindest=0, kosten_ziel=0, je_woche=mindest, reicht_wochen=bestand / mindest if mindest else None, verbrauch={"raid": 1.0})
    i.update(mehr)
    return i


def beispiel():
    """Jeder Zustand einmal, ein gebundenes Farm-Item ohne Preis, ein gemessenes Item, eine vermutete und eine gemessene Ueberschneidung,
    ein Profil ohne Reichweite. Dazu (V3) Verbrauch und Kosten je Abend bei drei Items und eine Gruppe von Alternativen."""
    items = [
        _item("Flask of the Titans", "fehlt", "Flask", 0, 4, 8, item_id=13510, qualitaet=1, dauer_min=120, wirkung_text="+400 HP", beleg="nachgelesen",
              preis=250000, kosten_mindest=1000000, kosten_ziel=2000000, stapel=20, nach_tod=True,
              je_abend=2.0, kosten_je_abend=500000, kosten_je_stunde=166700),
        _item("Elixir of the Phalanx", "unter Mindest", "Elixier Schutz", 4, 16, 32, item_id=250329, wirkung_text="+120 Rüstung", beleg="vermutet",
              preis=10125, kosten_mindest=121500, kosten_ziel=283500, orte={("Tom Eiche-Forever", "tasche"): 4},
              gemessen=dict(wirkung="+400 HP, +500 Rüstung", dauer_min=30, raid="hält", tod="geht verloren"),
              je_abend=6.5, kosten_je_abend=70000, kosten_je_stunde=27000),
        _item("Juju Power", "unter Ziel", "Elixier Stärke", 10, 8, 16, item_id=12451, wirkung_text="+30 Stärke", herkunft="farmen", gebunden=True, beleg="vermutet",
              preis=None, kosten_mindest=None, kosten_ziel=None, im_raid=False, je_abend=3, kosten_je_abend=None, kosten_je_stunde=None),
        _item("Major Healing Potion", "gedeckt", "Trank", 40, 16, 32, item_id=13446, wirkung_text="1050 bis 1750 Leben"),
        _item("Dense Sharpening Stone", "über Höchst", "Waffe", 70, 12, 24, item_id=12404),
        _item("Tom & <Jerry's> \"Stew\"", "kein Bedarf", "Speise", 0, 0, 0, item_id=99999, reicht_wochen=None, je_woche=0, preis=500),
    ]
    return dict(
        fehler=[],
        allgemein=dict(stunden_je_abend=3, tode_je_abend=2, mindest_wochen=1, ziel_wochen=2, hoechst_wochen=4),
        profile=[dict(kennung="raid", name="Raid", rang=1, einheit="Abend", einheiten_je_woche=2, reicht=0.5, engpass="Flask of the Titans", deckung=0.4),
                 dict(kennung="farmen", name="Farmen", rang=3, einheit="Stunde", einheiten_je_woche=0, reicht=None, engpass=None, deckung=0.0),
                 dict(kennung="dungeon", name="Dungeon", rang=2, einheit="Run", einheiten_je_woche=3, reicht=7.25, engpass="Juju Power", deckung=1.0)],
        items=items,
        konflikte=[dict(gruppe="schutz", items=["Elixir of the Phalanx", "Elixir of Greater Defense"], beleg="vermutet"),
                   dict(gruppe="staerke", items=["Juju Power", "Elixir of Giants"], beleg="gemessen: überschreibt")],
        summe=dict(kosten_mindest=1121500, kosten_ziel=2283500, plaetze=9, gold=5000000, unbekannt=["Juju Power"],
                   kosten_je_abend=570000, kosten_je_woche=1140000),
        alternativen=[dict(gruppe="Rüstung & <HP>", zeilen=[
            dict(name="Elixir of Greater Defense", item_id=8951, wirkung_text="+250 Rüstung", beleg="nachgelesen", dauer_min=60, preis=1000,
                 kosten_je_stunde=1000, gewaehlt=False),
            dict(name="Elixir of the Phalanx", item_id=250329, wirkung_text="+400 HP, +500 Rüstung", beleg="gemessen", dauer_min=60, preis=10125,
                 kosten_je_stunde=27000, gewaehlt=True),
            dict(name="Ohne Preis", item_id=None, wirkung_text=None, beleg=None, dauer_min=None, preis=None, kosten_je_stunde=None, gewaehlt=False)])],
    )


def ohne_neue_schluessel():
    """Stand, wie ihn ein aelteres Rechenmodul liefert: ohne je_abend, Kosten je Abend und Alternativen."""
    s = beispiel()
    for i in s["items"]:
        for k in NEU_JE_ITEM:
            i.pop(k, None)
    s["summe"].pop("kosten_je_abend")
    s["summe"].pop("kosten_je_woche")
    s.pop("alternativen")
    return s


def _zeile(name, item_id, menge, **mehr):
    z = dict(item_id=item_id, schluessel="i:%d" % item_id, name=name, qualitaet=1, platz="Flask", menge=menge, grenze=None, kosten=None,
             regel="mindest", grund="Für den Mindestbestand bis zur Frist.", preis=None, mitte=None, abstand=None, tage=14,
             zustand_preis="normal", tiefe=dict(menge=None, naechster=None), geprueft=T0 - 600, bestand=0, mindest=4, ziel=8, hoechst=16, zustand="fehlt")
    z.update(mehr)
    return z


def beispiel_zettel():
    """Zwei Posten (einer guenstig und geprueft, mit zu duennem Orderbuch; einer teuer und nur geschaetzt), drei Wartende
    (gefarmt, zu wenig Daten, und ein Name zum Maskieren)."""
    return dict(
        fehler=[],
        frist=dict(datum="2026-12-07", tage=6.6),
        posten=[
            _zeile("Flask of the Titans", 13510, 4, grenze=260000, kosten=1000000, preis=250000, mitte=280000, abstand=-0.107, zustand_preis="günstig",
                   tiefe=dict(menge=2, naechster=300000), bestand=0, mindest=4, ziel=8),
            _zeile("Elixir of the Phalanx", 250329, 12, grenze=11000, kosten=121500, regel="billig", grund="Billig: Auffüllen kostet weniger als 10 g.",
                   preis=10125, mitte=8100, abstand=0.25, zustand_preis="teuer", tiefe=dict(menge=40, naechster=12000), geprueft=None,
                   bestand=4, mindest=16, ziel=32, zustand="unter Mindest"),
        ],
        warten=[
            _zeile("Juju Power", 12451, 0, regel="warten", grund="Wird gefarmt, nicht gekauft.", zustand_preis="zu wenig Daten", bestand=10, mindest=8, ziel=16),
            _zeile("Greater Fire Protection Potion", 13457, 0, regel="warten", grund="Erst 3 Tage Verlauf; bis zur Frist ist noch Zeit.",
                   zustand_preis="zu wenig Daten", tage=3, bestand=0, mindest=10, ziel=20),
            _zeile("Tom & <Jerry's>", 99999, 0, regel="warten", grund="<script>x</script>", zustand_preis="normal", abstand=0.001, bestand=0, mindest=1, ziel=2),
        ],
        summe=dict(kosten=1121500, posten=2, stueck=16, gold=5000000),
    )


def beispiel_verlauf():
    return [dict(tag="2026-11-30", item_id=13510, name="Flask of the Titans", regel="mindest", menge=4, grenze=260000, preis=250000,
                 gekauft_stueck=4, gekauft_kupfer=1000000),
            dict(tag="2026-12-01", name="<i>X</i>", menge=2, gekauft_stueck=0),
            dict(name="Nur ein Name")]


def modul_kauf(zettel=None, verlauf=None, fehler=False):
    """Ein Ersatz fuer handel.auswertung.vorratskauf. Merkt sich, welcher Stand uebergeben wurde."""
    m = types.ModuleType(KAUF)
    m.gesehen = []

    def zettel_(con, konfig, jetzt, stand=None):
        m.gesehen.append(stand)
        if fehler:
            raise RuntimeError("kaputt")
        return zettel
    m.zettel = zettel_
    m.verlauf = lambda con, konfig, jetzt, tage=30: verlauf if verlauf is not None else []
    return m


class Seite(unittest.TestCase):
    """Die Zahlen der alten Seite /versorgung auf der Arbeitsansicht Versorgung (Vorrat und Einkauf). Die alte Seite ist seit D-1
    entfernt; ihre Darstellung im Einzelnen pruefen test_ux_versorgung (dieselben Beispiele), hier bleiben die Zahlen."""

    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("versorgung_seite")

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def seite(self, reiter, stand=None, zettel=None):
        """Ohne Rechenmodul des Einkaufszettels; so haengt der Test nicht an der echten Rechnung."""
        with mock.patch.dict(sys.modules, {KAUF: None}):
            return versorgungseiten.seite_versorgung(self.con, self.k, T0, "tok", reiter, {},
                                                     daten=dict(stand=stand or beispiel(), zettel=zettel or beispiel_zettel(), verlauf=beispiel_verlauf()))

    def test_kennzahlen_und_kosten_je_abend(self):
        html = self.seite("vorrat")
        for zahl in ("57g 00s", "je Woche 114g",                                   # ein Raidabend, eine Woche bei 2 Abenden
                     "bis Ziel 228g", "Von deinem Gold (500g 00s) bleiben danach 271g 65s.", "0,5 Abende",
                     "2 Stück, 50g 00s, je Raidstunde 16g 67s", "6,5 Stück, 7g 00s, je Raidstunde 2g 70s", "0,2 Wochen bei 16 je Woche"):
            self.assertIn(zahl, html, zahl)
        for wort in ("Fehlt", "Unter Mindest", "Unter Ziel", "Gedeckt", "Über Höchst", "Kein Bedarf"):
            self.assertIn(wort, html, wort)

    def test_einkaufszettel(self):
        html = self.seite("einkauf")
        for teil in ("noch 6 Tage", "Zusammen 112g 15s", "Im Orderbuch liegen zu diesem Preis nur 2 Stück. Das nächste kostet 30g 00s je Stück.",
                     "387g 85s"):
            self.assertIn(teil, html, teil)
        self.assertNotIn("<form", html)
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")

    def test_navigation_und_adresse(self):
        # UX1: eigener Bereich "Versorgung" (vorher Teil der Werkbank)
        bereich = [k for k, _, _ in [b for b in seiten.BEREICHE if b[0] == "versorgung"][0][2]]
        self.assertEqual(bereich, ["versorgung"])                    # seit UX5 eine Seite mit Reitern; Verbrauch, Buffs und Raidkorb leiten dorthin
        self.assertEqual([seiten.ALT_ADRESSEN[a] for a in ("/verbrauch", "/buffs", "/raidkorb")], ["/versorgung?r=verbrauch", "/versorgung?r=buffs", "/versorgung?r=raidzettel"])
        html = self.seite("vorrat")
        leiste = html[html.index('<div class="bereiche">'):html.index("</nav>")]
        self.assertEqual(re.findall(r'<a class="an" href="([^"]+)">', leiste), ["/versorgung"])
        self.assertIn("<title>Versorgung", html)
        srv = server.starte(self.k, port=0)
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]
            for pfad in ("/versorgung", "/buffs", "/raidkorb"):
                r = urllib.request.urlopen(basis + pfad, timeout=20)
                self.assertEqual(r.status, 200, pfad)
                if pfad == "/versorgung":
                    self.assertIn("<h1>Versorgung", r.read().decode("utf8"))
        finally:
            srv.shutdown()
            srv.server_close()


class Heute(unittest.TestCase):
    """Der Hinweis "Versorgung" auf der Seite "Heute": mit Zettel, ohne Zettel, ohne Katalog, mit kaputter Rechnung."""
    T = hilfe.DL_2 + 300

    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("versorgung_heute")
        hilfe.einlesen(cls.con, cls.k, cls.T)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def heute(self, stand=None, kauf=None, stand_fehler=False):
        rechnung = types.ModuleType(MODUL)

        def stand_(con, konfig, jetzt, markt=None):
            if stand_fehler:
                raise RuntimeError("kaputt")
            return stand

        rechnung.stand = stand_
        rechnung.reserviert = lambda con, konfig: {}
        with mock.patch.dict(sys.modules, {MODUL: rechnung, KAUF: kauf}):
            return karten.seite_jetzt(self.con, self.k, self.T, "tok")

    # Seit dem Cockpit (C4) steht die Versorgung als Kachel oben auf der Startseite (Plan 12, Punkt 3); der Hinweis aus V5 ist weg.
    # Seit UX2: Kachel ohne Saetze; die fehlenden Posten stehen im Block "Versorgung" darunter, die Frist als "Nächster Termin".
    def kachel(self, html, titel="Posten gedeckt"):
        self.assertEqual(html.count("<b>%s</b>" % titel), 1)
        return html[html.index("<b>%s</b>" % titel):].split("</div>")[0]

    def test_mit_zettel(self):
        html = self.heute(beispiel(), modul_kauf(beispiel_zettel()))
        h = self.kachel(html)
        self.assertIn("<span>3 von 5</span>", h)                                                      # kein Prozent
        self.assertIn("Rest 112g", h)                                   # kleine Zeile der Kennzahl: kurz
        block = html[html.index("<h2>Versorgung"):].split("</section>")[0]
        for name in ("Flask of the Titans", "Elixir of the Phalanx"):
            self.assertIn(name, block)
        self.assertIn("Mindestbestand bis 7.12.", self.kachel(html, "Nächster Termin"))                # Frist aus den Einstellungen
        r = self.kachel(html, "Raid")
        self.assertIn("reicht für 0,5 Abende", r)
        self.assertIn("knapp: Flask of the Titans", r)
        self.assertNotIn("Versorgung.</b>", html)

    def test_ohne_zettel(self):
        for kauf in (None, modul_kauf(fehler=True)):                                                    # Modul des Zettels fehlt oder ist kaputt
            h = self.kachel(self.heute(beispiel(), kauf))
            self.assertIn("<span>3 von 5</span>", h)

    def test_ohne_katalog_oder_kaputt_steht_nichts(self):
        leer = dict(fehler=["Die Datei versorgung.toml fehlt."], allgemein={}, profile=[], items=[], konflikte=[], summe={})
        for html in (self.heute(leer, modul_kauf(beispiel_zettel())), self.heute(stand_fehler=True), self.heute(None)):
            self.assertIn("<title>Übersicht</title>", html)
            self.assertIn("<ul class='leiste'>", html)                                                 # UX2: statt "Dein Lager auf einen Blick"
            self.assertNotIn("Versorgung.</b>", html)
            self.assertNotIn("Traceback", html)

    def test_echte_rechnung_ohne_katalog(self):
        html = karten.seite_jetzt(self.con, self.k, self.T, "tok")                                         # im Testordner liegt keine versorgung.toml
        self.assertIn("<ul class='leiste'>", html)
        self.assertNotIn("Versorgung.</b>", html)


if __name__ == "__main__":
    unittest.main()
