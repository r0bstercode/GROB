"""Besuchsbewertung, gemeinsames Budget, Alarm, Positionen, Stand.md und stand.json, "Claude fragen" (Plan 7.6, 9.2, 9.3, 9.4, 11, 17.2)."""

import json
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

from handel import alarm, bericht, konfig as konfigm
from handel.auswertung import besuch, bilanz, lager, positionen, rechnen
from handel.fenster import analyseseiten, handelnseiten, karten, lagerseiten, marktansicht, seiten, server
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_auswertung import markt

T = hilfe.DL_2 + 300
MITTAG = int(time.mktime((2026, 11, 29, 10, 0, 0, 0, 0, -1)))


class Stand:
    """Ersatz fuer lager.Markt, wo nur die Zeit des Preisstands gebraucht wird."""
    def __init__(self, zeit):
        self.zeit = {"min": zeit}


def posten(item, menge, charakter="Rob-PvP", marke=None, **kw):
    p = lager.bewerte_posten(markt(item=item, name=item, **kw), menge)
    p["orte"] = {(charakter, "bank"): menge}
    p["markierung"] = marke
    return p


class BesuchTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("besuch")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def gold(self, charakter, kupfer):
        with self.con:
            self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('syndicator',?,?,?,?)", (charakter, T, kupfer, T))

    def test_wert_minuten_und_schwelle_nach_handrechnung(self):
        self.gold("Rob-PvP", 10_000_000)
        p = posten("i:1", 10, H=100, vpt=400.0)                       # 10 Stueck zu 1000 c, Quote 0,5 -> Chance 0,79
        b = besuch.bewerte(self.con, self.k, T, [p], Stand(T))
        c = b["charaktere"][0]
        netto = rechnen.erwartetes_netto(10, 1000, 0.5, 100, p["laufzeit"])[0]
        self.assertEqual(c["wert"], round(0.79 * (netto - 10 * 100)))
        self.assertAlmostEqual(c["minuten"], 1 + 1 + 0.5 + 0.3)
        self.assertFalse(b["lohnt"])                                  # unter dem Mindestwert von 3 g
        gross = posten("i:2", 100, H=100, N=10000, mv14=10000, akt=10000, min=10000, vpt=4000.0)
        b = besuch.bewerte(self.con, self.k, T, [p, gross], Stand(T))
        self.assertTrue(b["lohnt"])
        self.assertEqual(b["bester"]["name"], "Rob-PvP")
        self.assertGreaterEqual(b["bester"]["je_minute"], self.k["besuch"]["schwelle_kupfer_je_minute"])

    def test_behaltenes_und_haendlerware_zaehlen_nicht(self):
        self.gold("Rob-PvP", 10_000_000)
        liste = [posten("i:1", 100, marke="behalten", H=100, N=10000, mv14=10000, akt=10000, min=10000, vpt=4000.0),
                 posten("i:2", 10, H=950)]                            # Regel 3: Haendler
        b = besuch.bewerte(self.con, self.k, T, liste, Stand(T))
        self.assertFalse(b["lohnt"])
        self.assertEqual(sum(len(c["einstellungen"]) for c in b["charaktere"]), 0)

    def test_budget_drei_einstellungen_und_zu_kleine_kasse(self):
        """Die gezaehlten Einstellungen binden zusammen nie mehr Gold, als der Charakter hat (Plan 7.6)."""
        liste = [posten("i:%d" % i, 100, H=1000, N=10000 + i * 1000, mv14=10000 + i * 1000, akt=10000 + i * 1000, min=None, vpt=4000.0) for i in range(3)]
        gebuehren = sorted(rechnen.gebuehr(1000, 100, p["laufzeit"]) for p in liste)
        self.gold("Rob-PvP", gebuehren[0] + gebuehren[1])            # reicht fuer zwei, nicht fuer drei
        c = besuch.bewerte(self.con, self.k, T, liste, Stand(T))["charaktere"][0]
        self.assertEqual((len(c["einstellungen"]), len(c["wartet"])), (2, 1))
        self.assertLessEqual(c["gebuehren"], c["gold"])
        self.assertEqual([x["item"] for x in c["einstellungen"]], ["i:2", "i:1"])     # die wertvolleren zuerst
        self.assertEqual(c["wert"], sum(x["wert"] for x in c["einstellungen"]))

    def test_jeder_charakter_stellt_nur_ein_was_er_hat(self):
        self.gold("A-PvP", 10_000_000)
        self.gold("B-PvP", 10_000_000)
        p = posten("i:1", 100, H=100, N=10000, mv14=10000, akt=10000, min=10000, vpt=4000.0)
        p["orte"] = {("A-PvP", "bank"): 30, ("B-PvP", "tasche"): 70}
        b = besuch.bewerte(self.con, self.k, T, [p], Stand(T))
        je = {c["name"]: c for c in b["charaktere"]}
        self.assertEqual(je["B-PvP"]["einstellungen"][0]["menge"], 70)
        self.assertNotIn("A-PvP", je)                                 # die Menge wird nur einmal vergeben


def bewertung(wert=100000, items=("i:1", "i:2"), lohnt=True, preisstand=MITTAG):
    c = dict(name="Rob-PvP", wert=wert, minuten=4.0, einstellungen=[dict(item=i) for i in items])
    return dict(lohnt=lohnt, bester=c, charaktere=[c], preisstand=preisstand, schwelle=5000, mindestwert=30000)


class AlarmTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("alarm")
        self.k.werte["alarm"]["an"] = True
        self.gemeldet = []

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def lauf(self, jetzt, **kw):
        kw.setdefault("preisstand", jetzt - 600)
        return alarm.lauf(self.con, self.k, jetzt, bewertung(**kw), melder=lambda titel, text: self.gemeldet.append(text))

    def test_kein_zweiter_alarm_bei_gleicher_lage(self):
        self.assertIsNotNone(self.lauf(MITTAG))
        self.assertEqual(len(self.gemeldet), 1)
        for minuten in (1, 30, 61, 180):                              # neue Preisstaende, gleiche Lage: nichts
            self.assertIsNone(self.lauf(MITTAG + minuten * 60))
        self.assertIsNone(self.lauf(MITTAG + 61 * 60, wert=140000))   # gestiegen, aber nicht um die Haelfte
        self.assertEqual(len(self.gemeldet), 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM alarm").fetchone()[0], 1)

    def test_neue_lage_abstand_und_tagesgrenze(self):
        self.assertIsNotNone(self.lauf(MITTAG))
        self.assertIsNone(self.lauf(MITTAG + 30 * 60, items=("i:1", "i:2", "i:3")))       # neues Item, aber keine Stunde vergangen
        self.assertIsNotNone(self.lauf(MITTAG + 61 * 60, items=("i:1", "i:2", "i:3")))
        self.assertIsNotNone(self.lauf(MITTAG + 122 * 60, items=("i:1", "i:2", "i:3"), wert=150000))   # Wert um die Haelfte gestiegen
        self.assertIsNone(self.lauf(MITTAG + 190 * 60, items=("i:9",)))                   # der vierte am selben Tag
        self.assertEqual(len(self.gemeldet), 3)
        self.assertIsNotNone(self.lauf(MITTAG + 24 * 3600, items=("i:9",)))               # am naechsten Tag wieder

    def test_alte_preise_ruhezeit_und_kein_lohnender_besuch(self):
        self.assertIsNone(self.lauf(MITTAG, preisstand=MITTAG - 76 * 60))
        self.assertIsNone(self.lauf(MITTAG, lohnt=False))
        self.k.werte["alarm"]["ruhezeiten"] = ["09:00-11:00"]
        self.assertIsNone(self.lauf(MITTAG))
        self.k.werte["alarm"]["ruhezeiten"] = ["23:00-07:00"]
        self.assertTrue(alarm.in_ruhezeit(["23:00-07:00"], MITTAG + 14 * 3600))           # 00:00 Uhr, ueber Mitternacht
        self.assertIsNotNone(self.lauf(MITTAG))
        self.assertEqual(len(self.gemeldet), 1)

    def test_ausgeschaltet_bleibt_stumm_und_wird_vermerkt(self):
        self.k.werte["alarm"]["an"] = False
        a = self.lauf(MITTAG)
        self.assertEqual((a["laut"], self.gemeldet), (0, []))
        self.assertEqual(self.con.execute("SELECT laut FROM alarm").fetchone()[0], 0)
        self.assertIsNone(self.lauf(MITTAG + 61 * 60))                # auch stumm: gleiche Lage, kein zweiter Eintrag

    def test_nur_wenn_wow_laeuft(self):
        self.k.werte["alarm"]["nur_wenn_wow_laeuft"] = True
        b = bewertung(preisstand=MITTAG - 60)
        self.assertIsNone(alarm.pruefe(self.con, self.k, MITTAG, b, laeuft_wow=lambda: False)[0])
        self.assertIsNotNone(alarm.pruefe(self.con, self.k, MITTAG, b, laeuft_wow=lambda: True)[0])
        self.assertIsInstance(alarm.wow_laeuft(), bool)               # die Prozessliste ist lesbar

    def test_einstellungen(self):
        text = hilfe.beispiel_text()                                  # die ausgelieferte Vorlage, nicht Robs Datei
        self.assertFalse(konfigm.aus_text(text)["alarm"]["an"])       # Auslieferung: Alarm aus
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(text.replace("ruhezeiten = []", "ruhezeiten = ['nachts']"))
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(text.replace("an = false", "an = 1"))


class MitEchtenDatenTest(unittest.TestCase):
    """Bestand und Buchhaltung von 04:21, Preisstand von 06:21."""

    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("stand")
        hilfe.einlesen(cls.con, cls.k, T)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_besuch_bindet_nie_mehr_als_die_kasse(self):
        b = besuch.bewerte(self.con, self.k, T)
        self.assertEqual({c["name"] for c in b["charaktere"]}, {"Lager Dienst-PvP", "Tom Eichenlaub-PvP", "Tom Eiche-PvP"})
        for c in b["charaktere"]:
            self.assertLessEqual(c["gebuehren"], c["gold"])
            self.assertEqual(c["lohnt"], bool(c["einstellungen"]) and c["je_minute"] >= 5000 and c["wert"] >= 30000)
        ah = {p["item"]: p for p in lager.lagerliste(self.con, self.k, T)[1] if p["aktion"] == "ah"}
        for c in b["charaktere"]:
            for x in c["einstellungen"] + c["wartet"]:
                self.assertLessEqual(x["menge"], ah[x["item"]]["einstell_menge"])

    def test_wochen_ergeben_die_gesamtbilanz(self):
        wochen = bilanz.je_woche(self.con, "PvP")
        s = bilanz.summen(bilanz.je_item(self.con, "PvP"))
        for feld in ("erloes_ah", "erloes_haendler", "gewinn", "offen_erloes", "einstand_verkauft"):
            self.assertEqual(sum(w[feld] for w in wochen), s[feld], feld)
        self.assertEqual(sum(w["einkauf_ah"] + w["einkauf_haendler"] for w in wochen), s["einkauf"])
        self.assertEqual(sum(k for lose in bilanz.offene_lose(self.con, "PvP").values() for _, k, _, _ in lose), s["rest_einstand"])

    def test_positionen(self):
        liste = positionen.liste(self.con, self.k, T)
        self.assertTrue(liste)
        lose = bilanz.offene_lose(self.con, "PvP")
        for x in liste:
            self.assertLessEqual(x["menge"], x["gekauft_offen"])
            self.assertLessEqual(x["einstand"], sum(l[1] for l in lose[x["item"]]))
            self.assertIn(x["aktion"], ("mit_gewinn", "deckt", "unter_einstand", "raus", "behalten", "pruefen"))
            if x["aktion"] == "mit_gewinn":
                self.assertGreaterEqual(x["brutto"], x["deckung"] * 1.05)
        erz = {x["item"]: x for x in liste}["i:10620"]                # Thorium Ore: 583 gekauft, 77 liegen noch da
        self.assertEqual((erz["menge"], erz["gekauft_offen"]), (77, 583))

    def test_stand_json_entspricht_dem_aufbau(self):
        d = bericht.baue(self.con, self.k, T)
        self.assertEqual(bericht.pruefe(d), [])
        self.assertEqual(json.loads(json.dumps(d))["schema"], "handel-stand/1")
        self.assertLessEqual(len(d["empfehlungen"]["jetzt"]), 3)
        self.assertEqual(len(d["empfehlungen"]["lager"]), 89)
        self.assertTrue(all(k["grund"] for k in d["empfehlungen"]["abgelehnte_kandidaten"]))
        for p in d["empfehlungen"]["lager"]:                          # jede Empfehlung traegt ihre Eingangswerte
            self.assertEqual(set(p["eingang"]), {"min", "n", "akt", "mv14", "h60", "N", "rmv", "vpt", "vq", "H"})
        self.assertEqual(set(d["kopf"]["staende"]) >= {"min", "mv14", "h60", "rmv"}, True)
        kaputt = json.loads(json.dumps(d))
        del kaputt["kopf"]["staende"]
        kaputt["besuch"]["lohnt"] = "ja"
        kaputt["schema"] = "anders"
        self.assertEqual(len(bericht.pruefe(kaputt)), 3)

    def test_stand_dateien_und_frage(self):
        md, js = bericht.schreibe(self.con, self.k, T)
        self.assertEqual((md.parent, js.parent), (self.ordner / "berichte", self.ordner / "berichte"))
        text = md.read_text(encoding="utf8")
        for kopf in ("## Kopf", "## Ereignisse", "## Empfehlungen", "## Positionen", "## Abschlüsse", "## Papierkonto", "## Zeit"):
            self.assertIn(kopf, text)
        self.assertEqual(bericht.pruefe(json.loads(js.read_text(encoding="utf8"))), [])
        pfad, kopiert = bericht.schreibe_frage(self.con, self.k, "i:10620", T, zwischenablage=False)
        frage = pfad.read_text(encoding="utf8")
        self.assertFalse(kopiert)
        self.assertTrue(pfad.name.startswith("Frage_"))
        for teil in ("Thorium Ore", "Meine Frage", "## Kasse", "583 Stück", "Belegt an einer Abrechnung"):
            self.assertIn(teil, frage)

    def test_neue_seiten(self):
        # seit D-1: Besuch, Positionen, Markt und Termine sind die Reiter Handeln › Verkaufen (Besuch), Lager › Kapital, Markt › Suche und Analysen › Versuche
        html = dict(jetzt=karten.seite_jetzt(self.con, self.k, T, "tok"),
                    besuch=handelnseiten.seite_handeln(self.con, self.k, T, "tok", "verkaufen", {"v": "besuch"}),
                    positionen=lagerseiten.seite_lager(self.con, self.k, T, "tok", "kapital", {}),
                    markt=marktansicht.seite_markt(self.con, self.k, T, "tok", "suche", {}),
                    termine=analyseseiten.seite_analysen(self.con, self.k, T, "tok", "versuche", {}))
        html["suche"] = marktansicht.seite_markt(self.con, self.k, T, "tok", "suche", {"q": "thor%_'\"<b>"})
        html["thorium"] = marktansicht.seite_markt(self.con, self.k, T, "tok", "suche", {"q": "thorium"})
        html["item"] = marktansicht.seite_item(self.con, self.k, T, "tok", "", {"s": "i:10620"})
        for name, h in html.items():
            self.assertNotRegex(h, r"(src|href|action)=[\"']?(https?:)?//(?!www\.wowhead\.com/forever/item=\d+')", name)      # keine fremde Adresse
            self.assertNotIn("<script", seiten.ohne_skript(h), name)
        self.assertNotIn("<b>", html["suche"].split("</form>")[0].split("<form")[1])   # das Suchwort wird maskiert
        self.assertIn("Thorium Ore", html["thorium"])
        self.assertLessEqual(html["jetzt"].count("class='lage"), 1)                     # hoechstens eine grosse Statuszeile (Cockpit: nur bei fehlenden oder alten Daten)
        self.assertLessEqual(html["jetzt"].count("class='karte"), 3)
        self.assertEqual(html["jetzt"].count("<summary>Rechnung ansehen</summary>"), html["jetzt"].count("class='karte"))
        self.assertEqual(html["jetzt"].count("Claude fragen</button>"), html["jetzt"].count("class='karte"))
        self.assertIn("<b>Besuch lohnt sich</b>", html["besuch"])                     # seit D-1 als Kachel
        self.assertIn("Der Alarm ist <b>ausgeschaltet</b>", html["besuch"])
        self.assertIn("<svg class=\"diagramm\"", html["item"])
        self.assertIn("Für den Handel gekauft", html["positionen"])

    def test_gegenbeobachtung_auf_der_karte(self):
        """Ware, die teurer gekauft wurde, als sie heute bringt, traegt den Hinweis. Seit D-1 gibt es die Verkaufskarte nicht mehr;
        der Hinweis steht in Lager › Kapital an der Zeile des Items (Urteil "unter Einstand" mit dem Satz am Info-Zeichen)."""
        markt_, liste = lager.lagerliste(self.con, self.k, T)
        pos = {x["item"]: x for x in positionen.liste(self.con, self.k, T, markt_, liste)}
        faelle = [p for p in liste if p["aktion"] == "ah" and pos.get(p["item"], {}).get("aktion") in ("unter_einstand", "raus")]
        self.assertTrue(faelle)
        p = faelle[0]
        self.assertIn("unter dem Einstand", pos[p["item"]]["text"])
        h = lagerseiten.seite_lager(self.con, self.k, T, "tok", "kapital", {})
        zeile = h[h.index("href='/item?s=%s'" % p["item"]):]
        zeile = zeile[:zeile.index("</tr>")]
        self.assertIn("unter dem Einstand", zeile)

    def test_server_neue_wege(self):
        srv = server.starte(self.k, port=0)
        srv.zwischenablage = False
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]
            for pfad in ("/besuch", "/positionen", "/markt", "/markt?q=thorium", "/termine"):
                self.assertEqual(urllib.request.urlopen(basis + pfad, timeout=10).status, 200, pfad)
            j = json.load(urllib.request.urlopen(basis + "/stand.json", timeout=10))
            self.assertEqual(bericht.pruefe(j), [])
            daten = urllib.parse.urlencode(dict(token="falsch", item="i:10620")).encode()
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(urllib.request.Request(basis + "/frage", data=daten, method="POST"), timeout=10)
            self.assertEqual(c.exception.code, 403)
            vorher = len(list((self.ordner / "berichte").glob("Frage_*.md"))) if (self.ordner / "berichte").exists() else 0
            daten = urllib.parse.urlencode(dict(token=srv.token, item="i:10620")).encode()
            r = urllib.request.urlopen(urllib.request.Request(basis + "/frage", data=daten, method="POST"), timeout=10)
            self.assertIn("Frage_", r.read().decode("utf8"))
            self.assertEqual(len(list((self.ordner / "berichte").glob("Frage_*.md"))), vorher + 1)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
