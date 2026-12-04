"""Oeffentliche Marktquelle: Netzschranke, Import ohne Duplikate, Fortsetzen nach Teilimport, Lueckenschluss, Quellenausfall.

Die Antworten unter tests\\daten\\oeffentlich sind echte, unveraenderte Antworten von Forever AH vom 29.11.2026 fuer das Haus
eu-2-113 (Haeuserliste und Marktuebersicht gekuerzt). Sie enthalten nur oeffentliche Marktdaten. Kein Test oeffnet eine Verbindung:
netz.TRANSPORT ist durch eine Attrappe ersetzt.
"""

import copy
import json
import re
import unittest
import urllib.parse

from handel import konfig as konfigm, netz
from handel.auswertung import importbericht, marktdaten
from handel.daten import db as dbm
from handel.fenster import analyseseiten, handelnseiten, marktansicht
from handel.sammler import oeffentlich
from tests import hilfe

PROBEN = hilfe.DATEN / "oeffentlich"
STAND = oeffentlich.zeit("2026-11-29T17:22:41Z")


def probe(name):
    return json.loads((PROBEN / name).read_text(encoding="utf8"))


class Attrappe:
    """Spielt Forever AH aus den Proben. verschiebung: Sekunden, um die der juengste Marktstand spaeter liegt (ein neuer Stand)."""

    def __init__(self):
        hilfe.braucht(PROBEN)         # Mitschnitte von Forever AH: nicht im oeffentlichen Paket
        self.anfragen = []
        self.verschiebung = 0
        self.stoerung = None          # Funktion (pfad) -> None | (status, kopf, bytes) | Exception

    def __call__(self, url, zeitlimit):
        teile = urllib.parse.urlsplit(url)
        assert teile.scheme == "https" and teile.hostname == "forever-ah.com", url
        q = {k: v[0] for k, v in urllib.parse.parse_qs(teile.query).items()}
        self.anfragen.append((teile.path, q))
        if self.stoerung:
            e = self.stoerung(teile.path)
            if isinstance(e, Exception):
                raise e
            if e is not None:
                return e
        return 200, {}, json.dumps(self.antwort(teile.path, q)).encode("utf8")

    def antwort(self, pfad, q):
        neu = oeffentlich.iso(STAND + self.verschiebung)
        if pfad == "/v1/houses":
            h = probe("houses.json")
            for x in h:
                if x["house_id"] == 113:
                    x["last_snapshot"] = neu
            return h
        if pfad == "/v1/houses/21/market":
            d = probe("market.json")
            limit, offset = int(q.get("limit", 50)), int(q.get("offset", 0))
            d["as_of"] = neu
            for r in d["rows"]:
                r["current"]["ts"] = neu
            d["rows"] = d["rows"][offset:offset + limit]
            return d
        m = re.fullmatch(r"/v1/houses/21/items/(\d+)/(history|auctions)", pfad)
        assert m, pfad
        if m.group(2) == "auctions":
            d = probe("auctions_12359.json")
            d["as_of"] = neu
            return d
        d = probe("history_hour_12359.json" if q.get("resolution") == "hour" else "history_day_12359.json")
        if q.get("resolution") == "hour":
            ab = oeffentlich.zeit(q["from"])
            d["points"] = [p for p in d["points"] if oeffentlich.zeit(p["ts"]) >= ab]
            if self.verschiebung:
                letzter = dict(d["points"][-1] if d["points"] else probe("history_hour_12359.json")["points"][-1])
                letzter["ts"] = neu
                d["points"].append(letzter)
        return d


class Basis(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("oeff")
        werte = copy.deepcopy(k.werte)
        werte["schalter"]["oeffentliche_quellen"] = True
        namen = [r["item"]["name"] for r in probe("market.json")["rows"][:3]]
        werte["quellen"].update(start_items=namen, start_rezepte=[], raidkorb_vorschlag=[])
        self.konfig = konfigm.Konfig(werte, "test-oeff", k.pfad, self.ordner)
        self.netz = Attrappe()
        self.schlaf = []
        self.alt = (netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND)
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.netz, self.schlaf.append, 0.0
        self.jetzt = STAND + 600

    def tearDown(self):
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.alt
        hilfe.raeume_auf(self.con, self.ordner)

    def zeilen(self):
        return {t: self.con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in
                ("oeff_stand", "oeff_preis", "oeff_kennzahl", "oeff_item", "oeff_buch", "oeff_buch_zeile", "oeff_warteschlange")}

    def lauf(self, **kw):
        return oeffentlich.lauf(self.con, self.konfig, jetzt=self.jetzt, **kw)


class Netzschranke(Basis):
    def test_ohne_schalter_kein_abruf(self):
        aus = hilfe.konfig(self.ordner)
        with self.assertRaises(netz.NetzSperre):
            netz.hole(aus, self.con, "foreverah", "houses")
        self.assertEqual(oeffentlich.lauf(self.con, aus, jetzt=self.jetzt)["ausfall"], "Schalter 2 (oeffentliche_quellen) ist aus")
        self.assertEqual(self.netz.anfragen, [])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM netz_abruf").fetchone()[0], 0)

    def test_nur_die_adressliste(self):
        self.assertEqual(netz.adresse("foreverah", "houses/21/market", {"limit": 200, "offset": 0}), "https://forever-ah.com/v1/houses/21/market?limit=200&offset=0")
        for anbieter, pfad, parameter in (("anderer", "houses", None), ("foreverah", "../etc", None), ("foreverah", "houses//x", None),
                                          ("foreverah", "houses?x=1", None), ("foreverah", "houses", {"q": "Tom Eiche"}), ("foreverah", "houses", {"Q": "1"}),
                                          ("foreverah", "https://boese.example/v1", None)):
            with self.assertRaises(netz.NetzSperre, msg=(anbieter, pfad, parameter)):
                netz.adresse(anbieter, pfad, parameter)
        with self.assertRaises(netz.NetzSperre):
            netz._transport("https://boese.example/v1/houses", 5)        # auch der Transport selbst nimmt nur die Liste
        self.assertEqual(self.netz.anfragen, [])

    def test_jeder_abruf_steht_im_protokoll(self):
        netz.hole(self.konfig, self.con, "foreverah", "houses")
        z = self.con.execute("SELECT anbieter, ziel, status, bytes FROM netz_abruf").fetchall()
        self.assertEqual([(r[0], r[1], r[2]) for r in z], [("foreverah", "https://forever-ah.com/v1/houses", 200)])
        self.assertGreater(z[0][3], 100)

    def test_retry_after_und_fehlerstatus(self):
        antworten = [(429, {"Retry-After": "7"}, b"zu viele"), None]
        self.netz.stoerung = lambda pfad: antworten.pop(0) if antworten else None
        self.assertIsInstance(netz.hole(self.konfig, self.con, "foreverah", "houses"), list)
        self.assertIn(7.0, self.schlaf)                                   # das Retry-After wurde abgewartet
        self.netz.stoerung = lambda pfad: (503, {}, b"kaputt")
        with self.assertRaises(netz.NetzFehler) as c:
            netz.hole(self.konfig, self.con, "foreverah", "houses")
        self.assertEqual(c.exception.status, 503)
        self.netz.stoerung = lambda pfad: (404, {}, b'{"error":"not found"}')
        vorher = len(self.netz.anfragen)
        with self.assertRaises(netz.NetzFehler):
            netz.hole(self.konfig, self.con, "foreverah", "houses")
        self.assertEqual(len(self.netz.anfragen), vorher + 1)             # 4xx wird nicht wiederholt
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM netz_abruf WHERE status<>200").fetchone()[0], 5)

    def test_schalter_in_den_einstellungen(self):
        text = hilfe.grund_text() + "[schalter]\noeffentliche_quellen = true\n"
        self.assertTrue(netz.an(konfigm.aus_text(text)))
        for name in ("lokale_ki", "cloud_anbieter"):
            with self.assertRaises(konfigm.KonfigFehler):
                konfigm.aus_text(text + "%s = true\n" % name)
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(text.replace("true", "'ja'"))


class Import(Basis):
    def test_erster_lauf_und_zweiter_ohne_duplikate(self):
        alt_seite = oeffentlich.SEITE
        oeffentlich.SEITE = 25                                            # drei Seiten zu 25, 25 und 10 Items
        try:
            e = self.lauf()
        finally:
            oeffentlich.SEITE = alt_seite
        self.assertIsNone(e["ausfall"])
        self.assertEqual(e["kennung"], "eu-2-113")
        self.assertEqual((e["uebersicht"]["neu"], e["uebersicht"]["items"], e["uebersicht"]["vollstaendig"]), (True, 60, True))
        self.assertEqual(sum(1 for p, _ in self.netz.anfragen if p.endswith("/market")), 3)
        self.assertEqual(e["warteschlange"]["bearbeitet"], 3)
        z = self.zeilen()
        self.assertEqual((z["oeff_stand"], z["oeff_item"], z["oeff_buch"], z["oeff_warteschlange"]), (1, 60, 3, 3))
        # 60 Punkte der Uebersicht, dazu je Item 364 Stundenpunkte; der juengste ist derselbe Marktstand und zaehlt einmal
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM oeff_preis WHERE aufloesung='h'").fetchone()[0], 60 + 3 * 363)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM oeff_preis WHERE aufloesung='h' AND herkunft='historie' AND bekannt_seit<zeit").fetchone()[0], 0)
        anfragen = len(self.netz.anfragen)
        e2 = self.lauf()
        self.assertFalse(e2["uebersicht"]["neu"])
        self.assertEqual(self.zeilen(), z)                                # kein Preis doppelt, nichts veraendert
        self.assertEqual(len(self.netz.anfragen), anfragen + 1)           # nur die Haeuserliste
        self.assertEqual(e2["warteschlange"]["bearbeitet"], 0)

    def test_null_unbekannt_und_nicht_angeboten_bleiben_verschieden(self):
        self.lauf(hoechstens=0)
        m = marktdaten.markt(self.con, self.konfig)
        u = marktdaten.uebersicht(self.con, m)
        self.assertEqual(len(u), 60)
        self.assertNotIn(12359, u)                                        # nicht in diesem (gekuerzten) Stand: kein Eintrag, kein Preis 0
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM oeff_preis WHERE min_unit=0").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT vollstaendig FROM oeff_stand").fetchone()[0], 1)

    def test_uebersicht_nimmt_die_punkte_des_stands_auch_vor_der_quellzeit(self):
        """Befund 01.12.2026 (doku\\Autonomie-Marktquelle-2026-12-01.md 2.4): Die Punkte eines Stands tragen die Zeit, zu der der Anbieter
        das Item zuletzt sah (161 s oder eine Stunde vor der Quellzeit). Mit +-5 s sah die Uebersicht nur ein Fuenftel."""
        with self.con:
            mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, bekannt_seit) VALUES ('x','k','eu-0-0','Test',1)").lastrowid
            q1, q2 = 1_000_000, 1_000_000 + 2 * 3600
            for q in (q1, q2):
                self.con.execute("INSERT INTO oeff_stand (markt_id, quellzeit, bekannt_seit, items, vollstaendig, methode) VALUES (?,?,?,4,1,'t')", (mid, q, q + 60))

            def punkt(item, zeit, herkunft="uebersicht", preis=100):
                self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, menge, auktionen, herkunft, bekannt_seit) "
                                 "VALUES (?,?,'h',?,?,?,5,5,?,?)", (mid, item, zeit, preis, preis, herkunft, zeit + 60))
            punkt(1, q1)                                   # nur im alten Stand
            punkt(2, q1 - 100, preis=50)
            punkt(2, q2 - 161, preis=70)                   # die meisten Items: kurz vor der Quellzeit
            punkt(3, q2)                                   # genau zur Quellzeit
            punkt(4, q2 - 3650)                            # mehr als eine Stunde davor, aber nach dem vorigen Stand
            punkt(5, q2 - 1000, "historie")                # nachgeladene Historie: nicht angeboten
            punkt(6, q2, "historie")                       # nachgeladen genau zur Quellzeit: belegt den Platz des Stands
        m = dict(id=mid)
        u = marktdaten.uebersicht(self.con, m)
        self.assertEqual(sorted(u), [2, 3, 4, 6])
        self.assertEqual((u[2]["min"], u[2]["zeit"]), (70, q2))                                # juengster Punkt, zeit ist die Quellzeit
        self.assertEqual(sorted(marktdaten.uebersicht(self.con, m, q1)), [1, 2])               # erster Stand: eine Stunde davor
        self.assertEqual(marktdaten.stand_fenster(self.con, m, q2), (q1 + 5, q2 + 5))

    def test_neustart_nach_teilimport(self):
        e = self.lauf(hoechstens=1)                                       # Abbruch nach dem ersten Item
        self.assertEqual(e["warteschlange"]["bearbeitet"], 1)
        self.assertEqual(e["schlange"]["ohne_historie"], 2)
        erstes = self.con.execute("SELECT item_id FROM oeff_warteschlange WHERE hist_geladen IS NOT NULL").fetchone()[0]
        punkte = self.con.execute("SELECT COUNT(*) FROM oeff_preis WHERE item_id=?", (erstes,)).fetchone()[0]
        e = self.lauf()                                                   # neuer Start: setzt bei den beiden uebrigen fort
        self.assertEqual(e["warteschlange"]["bearbeitet"], 2)
        self.assertEqual(e["schlange"], dict(gesamt=3, ohne_historie=0, mit_fehler=0, noch_faellig=0))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM oeff_preis WHERE item_id=?", (erstes,)).fetchone()[0], punkte)
        historien = [p for p, q in self.netz.anfragen if p.endswith("/history") and q.get("resolution") == "hour"]
        self.assertEqual(len(historien), len(set(historien)))             # kein Item wurde zweimal geholt

    def test_abbruch_mitten_in_einem_item_schreibt_nichts_halbes(self):
        self.lauf(hoechstens=0)
        vorher = self.zeilen()
        self.netz.stoerung = lambda pfad: (500, {}, b"x") if pfad.endswith("/auctions") else None
        e = self.lauf()
        self.assertTrue(e["ausfall"])
        z = self.zeilen()
        self.assertEqual((z["oeff_preis"], z["oeff_buch"]), (vorher["oeff_preis"], 0))       # die schon geholte Historie des Items wurde nicht gespeichert
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM oeff_warteschlange WHERE hist_geladen IS NOT NULL").fetchone()[0], 0)
        self.netz.stoerung = None
        self.assertEqual(self.lauf()["schlange"]["noch_faellig"], 0)

    def test_zeitluecke_wird_gezielt_nachgeholt(self):
        self.assertTrue(oeffentlich.hat_luecke(1000, [4600, 8200, 20000], 20000))
        self.assertFalse(oeffentlich.hat_luecke(1000, [4600, 8200], 8200))
        self.assertTrue(oeffentlich.hat_luecke(1000, [], 1000 + 3 * 3600))
        self.lauf()
        self.netz.anfragen.clear()
        self.netz.verschiebung = 3 * 3600                                 # der Rechner war drei Stunden aus: zwei Marktstaende fehlen
        self.jetzt += 3 * 3600
        e = self.lauf()
        self.assertTrue(e["uebersicht"]["neu"])
        nachgeholt = [(p, q) for p, q in self.netz.anfragen if p.endswith("/history") and q.get("resolution") == "hour"]
        self.assertEqual(len(nachgeholt), 3)
        for _, q in nachgeholt:                                           # nur der fehlende Zeitraum, nicht wieder 61 Tage
            self.assertEqual(oeffentlich.zeit(q["from"]), STAND - 3600)
        self.assertEqual(e["schlange"]["noch_faellig"], 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM oeff_stand").fetchone()[0], 2)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM (SELECT markt_id, item_id, aufloesung, zeit FROM oeff_preis GROUP BY 1,2,3,4 HAVING COUNT(*)>1)").fetchone()[0], 0)

    def test_quellenausfall_laesst_vorhandenes_stehen(self):
        self.lauf()
        vorher = self.zeilen()
        self.netz.stoerung = lambda pfad: OSError("getaddrinfo failed")
        e = self.lauf()
        self.assertIn("keine Antwort", e["ausfall"])
        self.assertEqual(self.zeilen(), vorher)
        m = marktdaten.markt(self.con, self.konfig)
        self.assertEqual(len(marktdaten.uebersicht(self.con, m)), 60)     # die Auswertung arbeitet mit dem vorhandenen Stand weiter
        self.assertEqual(self.con.execute("SELECT stufe FROM zustand WHERE quelle='oeffentlich' ORDER BY id DESC LIMIT 1").fetchone()[0], "warnung")
        z = importbericht.zahlen(self.con, self.konfig, self.jetzt)
        self.assertEqual(z["abrufe"]["fehler"][0]["status"], None)        # Quelle, Fehler und Zeit stehen im Protokoll
        self.assertTrue(z["laeufe"][-1]["ausfall"])

    def test_falscher_markt_wird_abgewiesen(self):
        self.konfig.werte["markt"]["realm"] = "PvP-Alliance"
        self.assertIn("Fraktion", self.lauf()["ausfall"])
        self.assertEqual(self.zeilen()["oeff_stand"], 0)

    def test_andere_tabellen_bleiben_unberuehrt(self):
        fremd = [z[0] for z in self.con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'oeff%' AND name NOT IN ('netz_abruf','zustand')")]
        vorher = {t: self.con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in fremd}
        self.lauf()
        self.assertEqual({t: self.con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in fremd}, vorher)   # auch papier_lauf, stand, buchung


class Auswertung(Basis):
    def test_preisstufen_aus_echtem_orderbuch(self):
        d = probe("auctions_12359.json")
        zeilen, menge, ohne = oeffentlich.stufen(d["rows"])
        self.assertEqual(menge + ohne, sum(r["quantity"] * r.get("count", 1) for r in d["rows"]))
        self.assertEqual(zeilen, sorted(zeilen))
        self.assertEqual(zeilen[0][:2], (1792, 455))                      # Thorium Bar am 29.11. 18:22: 366 + 85 + 4 Stueck zu 17 s 92 c
        x = marktdaten.mischpreis(zeilen, 20)
        self.assertEqual((x["kupfer"], x["rest"], x["grenzpreis"], len(x["stufen"])), (20 * 1792, 0, 1792, 1))
        x = marktdaten.mischpreis(zeilen, 1000)
        self.assertEqual(x["gedeckt"], 1000)
        self.assertEqual(x["kupfer"], sum(p * n for p, n in x["stufen"]))
        self.assertGreater(x["kupfer"], 1000 * 1792)                      # der Mischpreis liegt ueber dem Mindestpreis
        self.assertGreater(len(x["stufen"]), 1)
        x = marktdaten.mischpreis(zeilen, menge + 500)
        self.assertEqual((x["gedeckt"], x["rest"]), (menge, 500))         # nicht gedeckter Bedarf wird ausgewiesen
        self.assertEqual(marktdaten.mischpreis(zeilen, 1000, grenze=1792)["gedeckt"], 455)

    def test_ohne_ankerpruefung_keine_hinweise(self):
        e = self.lauf()
        self.assertIn("nicht pruefbar", e["anker"]["text"])               # in der Testdatenbank gibt es keinen TSM-Stand
        d = importbericht.baue(self.con, self.konfig, self.jetzt)
        self.assertFalse(d["geprueft"])
        self.assertEqual((d["chancen"], d["pruefliste"]), ([], []))
        self.assertIn("nicht bestanden", importbericht.bericht_md(d))

    def test_seiten_und_berichte(self):
        self.lauf()
        item = self.con.execute("SELECT item_id FROM oeff_warteschlange").fetchone()[0]
        seiten_ = dict(marktweit=marktansicht.seite_markt(self.con, self.konfig, self.jetzt, "t", "ah", {}),
                       chancen=handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {}),
                       imp=analyseseiten.seite_system(self.con, self.konfig, self.jetzt, "t", "import", {}),
                       item=marktansicht.seite_item(self.con, self.konfig, self.jetzt, "t", "", {"s": "i:%d" % item, "n": str(40)}))
        for name, html in seiten_.items():
            self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//(?!www\.wowhead\.com/forever/item=\d+')", name)          # die Seiten laden nichts von fremden Adressen
        self.assertIn("Forever AH", seiten_["marktweit"])                                     # die Quelle ist genannt
        for zeichen in ("class='goldbild preisgraph'", "Stundenpunkte von", "40 Stück"):      # S3: Preis je Tag statt Stundenpunkt-Graph
            self.assertIn(zeichen, seiten_["item"])
        self.assertIn("eu-2-113", seiten_["imp"])
        pfade = importbericht.schreibe(self.con, self.konfig, self.jetzt)
        self.assertEqual([p.name for p in pfade], ["Importprotokoll.md", "Marktbericht.md", "marktbericht.json"])
        j = json.loads(pfade[2].read_text(encoding="utf8"))
        self.assertEqual(j["schema"], importbericht.SCHEMA)
        self.assertEqual(j["import_"]["stunden"]["marktstaende"], 364)
        self.assertEqual(j["import_"]["stunden"]["fehlende_stunden"], 2)                      # die zwei Luecken des Anbieters vom 18. und 25.11.


if __name__ == "__main__":
    unittest.main()
