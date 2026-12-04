"""Vergleichsmaerkte: Import ohne Duplikate, Trennung der Maerkte, Netzschranke, Ausfall im Sammler, Auswertung, Seite.

Die Antworten unter tests\\daten\\vergleich sind echte, unveraenderte Antworten von Forever AH vom 30.11.2026 08:21 UTC fuer das
Haus eu-2-110 (Schluessel 18): der Korb mit 50 angefragten Items (45 angeboten) und das Orderbuch von Flask of the Titans.
Haeuserliste und Verlauf stammen aus tests\\daten\\oeffentlich (29.11.2026). Den Korb des zweiten Markts (Schluessel 22) leitet
die Attrappe aus dem ersten ab (Preise mal 0,8); er ist also keine Aufnahme. Kein Test oeffnet eine Verbindung.
"""

import copy
import json
import re
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from handel import dienst, konfig as konfigm, netz
from handel.auswertung import importbericht, marktdaten, vergleich as vg
from handel.daten import db as dbm
from handel.fenster import analyseseiten, seiten
from handel.sammler import oeffentlich, vergleich
from tests import hilfe
from tests.test_oeffentlich import Attrappe as EigeneAttrappe, probe
from tests.test_ux_analysen import pruefe, textbloecke

PROBEN = hilfe.DATEN / "vergleich"
STAND = oeffentlich.zeit("2026-11-30T08:21:51Z")
IDS = [13510, 7068, 12359, 13457]                 # im Korb von eu-2-110 angeboten
FLASK_18 = 254690                                 # billigstes Angebot von Flask of the Titans in eu-2-110


def korb_probe():
    return json.loads((PROBEN / "korb_18.json").read_text(encoding="utf8"))


class Attrappe:
    """Spielt Forever AH fuer die Vergleichsmaerkte. verschiebung: Sekunden, um die der juengste Stand spaeter liegt."""

    def __init__(self):
        hilfe.braucht(PROBEN, hilfe.DATEN / "oeffentlich")       # Mitschnitte von Forever AH: nicht im oeffentlichen Paket
        self.anfragen = []
        self.verschiebung = 0
        self.stoerung = None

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
                x["last_snapshot"] = neu
            return h
        m = re.fullmatch(r"/v1/houses/(\d+)/market", pfad)
        if m:
            d = korb_probe()
            ids = {int(x) for x in q["ids"].split(",")}
            d["rows"] = [r for r in d["rows"] if r["item"]["item_id"] in ids]
            d["as_of"] = d["house"]["last_snapshot"] = neu
            for r in d["rows"]:
                r["current"]["ts"] = neu
            if m.group(1) == "22":
                d["house"].update(house_key=22, house_id=114, name="Horde Auction House")
                for r in d["rows"]:
                    r["current"] = {k: (int(v * 0.8) if k.endswith("_unit") else v) for k, v in r["current"].items()}
            d["total"] = len(d["rows"])
            return d
        m = re.fullmatch(r"/v1/houses/(\d+)/items/(\d+)/(history|auctions)", pfad)
        assert m, pfad
        if m.group(3) == "auctions":
            d = json.loads((PROBEN / "buch_18_13510.json").read_text(encoding="utf8"))
            d["as_of"] = neu
            for r in d["rows"]:
                r["house_key"] = int(m.group(1))
            return d
        if q.get("resolution") == "hour":
            d = probe("history_hour_12359.json")
            ab = oeffentlich.zeit(q["from"])
            d["points"] = [p for p in d["points"] if oeffentlich.zeit(p["ts"]) >= ab]
            return d
        return probe("history_day_12359.json")


def konfig_vergleich(ordner, maerkte=None, **v):
    k = hilfe.konfig(ordner)
    werte = copy.deepcopy(k.werte)
    werte["schalter"]["oeffentliche_quellen"] = True
    werte["quellen"].update(start_items=[], start_rezepte=[], raidkorb_vorschlag=[], vorrat_items=[])
    werte["vergleich"] = dict(konfigm.STANDARD["vergleich"], maerkte=maerkte if maerkte is not None else [
        dict(schluessel=18, kennung="eu-2-110", name="EU PvP Allianz"), dict(schluessel=22, kennung="eu-2-114", name="EU Normal Horde")],
        items_zusatz=list(IDS), buch_items=[13510])
    werte["vergleich"].update(v)
    return konfigm.Konfig(werte, "test-vergleich", k.pfad, ordner)


class Basis(unittest.TestCase):
    def setUp(self):
        self.con, _, self.ordner = hilfe.neue_db("vergleich")
        self.konfig = konfig_vergleich(self.ordner)
        self.netz = Attrappe()
        self.alt = (netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND)
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.netz, (lambda s: None), 0.0
        self.jetzt = STAND + 600

    def tearDown(self):
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.alt
        hilfe.raeume_auf(self.con, self.ordner)

    def runde(self, jetzt=None, **kw):
        with mock.patch.object(dbm, "jetzt", return_value=jetzt or self.jetzt):
            return vergleich.runde(self.con, self.konfig, jetzt=jetzt or self.jetzt, **kw)

    def zeilen(self, praefix="vgl_"):
        tabellen = [z[0] for z in self.con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ?", (praefix + "%",))]
        return {t: self.con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in tabellen if t not in ("vgl_lauf",)}


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------

class Import(Basis):
    def test_korb_buch_und_verlauf(self):
        e = self.runde()
        self.assertIsNone(e["ausfall"], e)
        self.assertEqual((e["koerbe"], e["buecher"], e["maerkte"]), (2, 2, ["eu-2-110", "eu-2-114"]))
        korb = [a for a in self.netz.anfragen if a[0].endswith("/market")]
        self.assertEqual(len(korb), 2)                                                     # ein Korb je Markt: eine Anfrage
        self.assertEqual(sorted(int(x) for x in korb[0][1]["ids"].split(",")), sorted(IDS))
        self.assertNotIn("/v1/houses/33/market", [a[0] for a in self.netz.anfragen])        # nie das Sammelhaus
        self.assertNotIn("/v1/houses/21/market", [a[0] for a in self.netz.anfragen])        # nie der eigene Markt
        m18 = self.con.execute("SELECT id FROM vgl_markt WHERE schluessel='18'").fetchone()[0]
        flask = self.con.execute("SELECT min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, herkunft FROM vgl_preis WHERE markt_id=? AND item_id=13510 AND zeit=?",
                                 (m18, STAND)).fetchone()
        self.assertEqual(tuple(flask), (FLASK_18, 254890, 254890, 255482, 95, 29, "korb"))   # wie in der Recherche gemessen
        m = dict(self.con.execute("SELECT * FROM vgl_markt WHERE schluessel='18'").fetchone())
        self.assertEqual((m["kennung"], m["region"], m["ruleset"], m["haus"], m["fraktion"], m["kurz"]), ("eu-2-110", "eu", 2, 110, "Allianz", "EU PvP Allianz"))
        k = self.con.execute("SELECT market_value, sold_per_day, methode_anbieter FROM vgl_kennzahl WHERE markt_id=? AND item_id=13510", (m18,)).fetchone()
        self.assertEqual((k[0], round(k[1], 1), k[2]), (222033, 48.2, None))               # der Anbieter nennt keine Methodenfassung
        self.assertIn("ohne Fassung", self.con.execute("SELECT anbieter_methode FROM vgl_stand WHERE markt_id=?", (m18,)).fetchone()[0])
        b = self.con.execute("SELECT id, auktionen, menge, menge_gespeichert FROM vgl_buch WHERE markt_id=? AND item_id=13510", (m18,)).fetchone()
        self.assertEqual(tuple(b[1:]), (29, 95, 95))
        self.assertEqual(self.con.execute("SELECT preis, menge FROM vgl_buch_zeile WHERE buch_id=? ORDER BY preis LIMIT 1", (b[0],)).fetchone()[0], FLASK_18)
        self.assertGreater(self.con.execute("SELECT COUNT(*) FROM vgl_preis WHERE herkunft='historie'").fetchone()[0], 300)   # Verlauf ab Beginn des Anbieters
        self.assertGreater(self.con.execute("SELECT COUNT(*) FROM vgl_tag").fetchone()[0], 10)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM netz_abruf").fetchone()[0], len(self.netz.anfragen))   # jede Anfrage im Protokoll
        self.assertEqual(self.con.execute("SELECT stufe FROM zustand WHERE quelle='vergleich' ORDER BY id DESC").fetchone()[0], "ok")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM vgl_lauf WHERE ende IS NOT NULL").fetchone()[0], 1)

    def test_wiederholt_ohne_duplikate(self):
        self.runde()
        vorher = self.zeilen()
        n = len(self.netz.anfragen)
        e = self.runde(self.jetzt + 60)
        self.assertEqual(self.zeilen(), vorher)                                             # nichts doppelt
        self.assertEqual(e["koerbe"], 0)
        self.assertEqual(len(self.netz.anfragen) - n, 1)                                    # nur die Haeuserliste: kein Korb ohne neuen Stand
        self.netz.verschiebung = 1800                                                       # neuer Stand, aber der Korb ist erst 30 Minuten alt
        self.assertEqual(self.runde(self.jetzt + 1800)["koerbe"], 0)
        self.netz.verschiebung = 3600
        e = self.runde(self.jetzt + 3600)
        self.assertEqual((e["koerbe"], e["buecher"]), (2, 2))
        self.assertEqual(self.zeilen()["vgl_stand"], vorher["vgl_stand"] + 2)
        # Zweimal derselbe Korb (etwa nach einem Neustart): gleiche Zeilen
        vorher = self.zeilen()
        m = vergleich.pruefe_maerkte(self.con, self.konfig, probe("houses.json"), self.jetzt)[0][0]
        d = korb_probe()
        self.assertFalse(vergleich.speichere_korb(self.con, m, oeffentlich.zeit(d["as_of"]) + 3600, d["rows"], 4, self.jetzt)["neu"])
        self.assertEqual(self.zeilen(), vorher)

    def test_korb_aus_namen_und_zusatz(self):
        with self.con:
            self.con.execute("INSERT INTO oeff_item (item_id, name, bekannt_seit) VALUES (13511, 'Flask of Distilled Wisdom', 1)")
        self.konfig.werte["quellen"]["vorrat_items"] = ["Flask of Distilled Wisdom", "Gibt es nicht"]
        ids, fehlt = vergleich.korb(self.con, self.konfig)
        self.assertEqual(ids, sorted(IDS + [13511]))
        self.assertEqual(fehlt, ["Gibt es nicht"])

    def test_sammelhaus_und_eigenes_haus_abgewiesen(self):
        self.konfig.werte["vergleich"]["maerkte"] = [dict(schluessel=33, kennung="eu-2-0", name="Alle"), dict(schluessel=21, kennung="eu-2-113", name="Wir"),
                                                     dict(schluessel=18, kennung="eu-2-114", name="Falsch"), dict(schluessel=999, kennung="eu-2-999", name="Fehlt")]
        e = self.runde()
        self.assertEqual((e["maerkte"], len(e["abgewiesen"])), ([], 4))
        self.assertEqual([a[0] for a in self.netz.anfragen], ["/v1/houses"])                # nur die Haeuserliste
        self.assertEqual(self.zeilen()["vgl_markt"], 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM zustand WHERE quelle='vergleich' AND text LIKE 'Vergleichsmarkt abgewiesen%'").fetchone()[0], 4)

    def test_einstellungen_pruefen(self):
        text = hilfe.beispiel_text()          # die Vorlage fuer neue Nutzer (eigenes Haus eu-2-113), nicht Robs einstellungen.toml
        k = konfigm.aus_text(text)
        self.assertEqual((k["vergleich"]["maerkte"], k["vergleich"]["items_zusatz"]), ([], []))     # ohne eingetragene Maerkte wird nichts geholt
        ohne = text[:text.index("\n[vergleich]") + 1]
        self.assertNotIn("maerkte", ohne)
        gut = dict(an="true", maerkte="[{ schluessel = 18, kennung = 'eu-2-110', name = 'EU PvP Allianz' }]", items_zusatz="[7068]", sekunden_je_runde="150")
        self.assertEqual(konfigm.aus_text(ohne + "[vergleich]\n" + "".join("%s = %s\n" % kv for kv in gut.items()))["vergleich"]["items_zusatz"], [7068])
        for name, wert in (("maerkte", "[{ schluessel = 21, kennung = 'eu-2-113', name = 'Wir' }]"), ("maerkte", "[{ schluessel = 18, kennung = 'EU 110', name = 'x' }]"),
                           ("maerkte", "[{ schluessel = 18, kennung = 'eu-2-110' }]"), ("items_zusatz", "['Flask']"), ("sekunden_je_runde", "900"), ("an", "'ja'")):
            werte = dict(gut, **{name: wert})
            with self.subTest(name=name, wert=wert), self.assertRaises(konfigm.KonfigFehler):
                konfigm.aus_text(ohne + "[vergleich]\n" + "".join("%s = %s\n" % kv for kv in werte.items()))


# ---------------------------------------------------------------------------
# Netzschranke und Ausfall
# ---------------------------------------------------------------------------

class Schranke(Basis):
    def test_schalter_aus_kein_abruf(self):
        for abschnitt, name in (("schalter", "oeffentliche_quellen"), ("vergleich", "an")):
            k = konfig_vergleich(self.ordner)
            k.werte[abschnitt][name] = False
            with self.subTest(aus=name):
                self.assertEqual(vergleich.runde(self.con, k, jetzt=self.jetzt)["ausfall"], "aus")
        self.assertEqual(vergleich.runde(self.con, konfig_vergleich(self.ordner, maerkte=[]), jetzt=self.jetzt)["ausfall"], "aus")
        self.assertEqual(self.netz.anfragen, [])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM netz_abruf").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM vgl_lauf").fetchone()[0], 0)

    def test_nur_die_adressliste(self):
        self.runde()
        self.assertTrue(all(a[0].startswith("/v1/") for a in self.netz.anfragen))
        self.assertEqual(netz.ERLAUBT, {"foreverah": ("forever-ah.com", "/v1/")})            # keine neue Adresse
        quelle = (hilfe.HIER.parent / "handel" / "sammler" / "vergleich.py").read_text(encoding="utf8")
        self.assertNotRegex(quelle, r"urllib\.request|http\.client|socket")

    def test_quelle_faellt_aus(self):
        self.netz.stoerung = lambda pfad: OSError("getaddrinfo failed") if "/items/" in pfad else None
        e = self.runde()
        self.assertIn("keine Antwort", e["ausfall"])
        self.assertEqual(e["koerbe"], 2)                                                    # was schon da war, bleibt
        self.assertEqual(self.con.execute("SELECT stufe FROM zustand WHERE quelle='vergleich' ORDER BY id DESC").fetchone()[0], "warnung")

    def test_zeitbudget(self):
        uhr = iter(range(0, 10000, 40))                                                     # jede Abfrage der Uhr: 40 s spaeter
        e = self.runde(uhr=lambda: next(uhr))
        self.assertTrue(e["abgebrochen"])
        self.assertLess(len(self.netz.anfragen), 6)
        self.assertIn("Rest in der naechsten Runde", self.con.execute("SELECT text FROM zustand WHERE quelle='vergleich' ORDER BY id DESC").fetchone()[0])


class Sammler(Basis):
    """Die Vergleichsmaerkte haengen am Faden des eigenen Markts (oeffentlich.schleife) und koennen ihn nicht aufhalten."""

    def schleife(self, ergebnis, danach):
        """Eine Runde der Schleife: Sie endet beim ersten Warten."""
        aufrufe, gewartet = [], []

        def lauf(con, konfig, **kw):
            aufrufe.append("lauf")
            if isinstance(ergebnis, Exception):
                raise ergebnis
            return dict(ergebnis)
        with mock.patch.object(oeffentlich, "lauf", side_effect=lauf), mock.patch.object(marktdaten, "halte_chancen"), \
                mock.patch("handel.auswertung.invest_historie.halte"), mock.patch.object(oeffentlich.protokoll, "fehler") as fehler:
            oeffentlich.schleife(self.konfig, lambda: bool(gewartet), pause=gewartet.append, danach=lambda *a: (aufrufe.append("danach"), danach(*a)))
        return aufrufe, fehler

    def test_fehler_im_vergleich_haelt_den_eigenen_markt_nicht_auf(self):
        def kaputt(con, konfig, stopp):
            raise RuntimeError("kaputt")
        aufrufe, fehler = self.schleife(dict(ausfall=None, snapshot=STAND), kaputt)
        self.assertEqual(aufrufe, ["lauf", "danach"])                                       # erst der eigene Markt, dann der Vergleich
        self.assertIn("Vergleichsmaerkte", fehler.call_args[0][0])

    def test_kein_vergleich_nach_ausfall_des_eigenen_markts(self):
        aufrufe, _ = self.schleife(dict(ausfall="Quelle antwortet nicht"), lambda *a: None)
        self.assertEqual(aufrufe, ["lauf"])
        aufrufe, _ = self.schleife(RuntimeError("eigener Lauf kaputt"), lambda *a: None)
        self.assertEqual(aufrufe, ["lauf"])

    def test_dienst_faengt_jeden_fehler(self):
        with mock.patch.object(vergleich, "runde", side_effect=RuntimeError("kaputt")), mock.patch.object(dienst.protokoll, "fehler") as fehler:
            dienst._vergleichsmaerkte(self.con, self.konfig, lambda: False)
        fehler.assert_called_once()

    def test_wartezeit_wird_nicht_laenger(self):
        """Die Dauer des Vergleichs geht von der Wartezeit ab: Die Schleife wartet bis zum selben Zeitpunkt wie ohne ihn."""
        uhr = [0.0]
        danach = []

        def langsam(con, konfig, stopp):
            danach.append(uhr[0])
            uhr[0] += 200

        def pause(s):
            uhr[0] += s
        with mock.patch.object(oeffentlich, "lauf", return_value=dict(ausfall=None, snapshot=None)), mock.patch.object(marktdaten, "halte_chancen"), \
                mock.patch("handel.auswertung.invest_historie.halte"), mock.patch.object(oeffentlich.time, "monotonic", side_effect=lambda: uhr[0]):
            oeffentlich.schleife(self.konfig, lambda: uhr[0] >= 300, pause=pause, danach=langsam)
        self.assertEqual((danach, uhr[0]), ([0.0], 300.0))                                 # 300 s Wartezeit, davon 200 s Vergleich


# ---------------------------------------------------------------------------
# Trennung: kein bestehender Abfrageweg liefert einen fremden Preis
# ---------------------------------------------------------------------------

class Trennung(Basis):
    def eigene_zahlen(self, m):
        u = marktdaten.uebersicht(self.con, m)
        return (json.dumps(u, sort_keys=True, default=str), json.dumps(marktdaten.reihe(self.con, m, 12359), sort_keys=True, default=str),
                json.dumps(marktdaten.reihe(self.con, m, 13510), sort_keys=True, default=str))

    def test_fremde_preise_nie_im_eigenen_markt(self):
        eigen = EigeneAttrappe()
        netz.TRANSPORT = eigen
        oeffentlich.lauf(self.con, self.konfig, jetzt=STAND)
        m = marktdaten.markt(self.con, self.konfig)
        vorher = self.eigene_zahlen(m)
        oeff = {t: self.con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in ("oeff_markt", "oeff_stand", "oeff_preis", "oeff_kennzahl", "oeff_buch", "oeff_item")}
        bericht = importbericht.zahlen(self.con, self.konfig, STAND + 600)
        netz.TRANSPORT = self.netz
        self.runde()
        self.assertGreater(self.zeilen()["vgl_preis"], 0)
        self.assertEqual(self.eigene_zahlen(m), vorher)                                     # Uebersicht und Reihen des eigenen Markts unveraendert
        self.assertEqual({t: self.con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in oeff}, oeff)    # keine Zeile in oeff_*
        nachher = importbericht.zahlen(self.con, self.konfig, STAND + 600)
        self.assertEqual({k: v for k, v in nachher.items() if k not in ("abrufe",)}, {k: v for k, v in bericht.items() if k not in ("abrufe",)})
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM oeff_preis WHERE min_unit=?", (FLASK_18,)).fetchone()[0], 0)
        self.assertEqual(oeffentlich.markt_lokal(self.con, self.konfig)["kennung"], "eu-2-113")

    def test_keine_bestehende_abfrage_kennt_vgl_tabellen(self):
        """Vom Aufbau her: Nur die Module des Vergleichs und das Schema nennen die Tabellen vgl_*."""
        handel = hilfe.HIER.parent / "handel"
        erlaubt = {handel / "sammler" / "vergleich.py", handel / "auswertung" / "vergleich.py", handel / "fenster" / "vergleichseiten.py", handel / "daten" / "db.py"}
        treffer = sorted(str(p.relative_to(handel)) for p in handel.rglob("*.py") if p not in erlaubt and "vgl_" in p.read_text(encoding="utf8"))
        self.assertEqual(treffer, [])
        for p in erlaubt - {handel / "daten" / "db.py"}:
            text = p.read_text(encoding="utf8")
            with self.subTest(datei=p.name):                                                 # und sie schreiben nie in oeff_*
                self.assertNotRegex(text, r"(INSERT|UPDATE|DELETE|REPLACE)[^\"']*\boeff_")


# ---------------------------------------------------------------------------
# Auswertung
# ---------------------------------------------------------------------------

TAG = 86400
T0 = 1795996800                                    # 2026-11-30 00:00 UTC


def reihe_schreiben(con, tabelle, markt_id, item, preise, bis=T0, extra=None):
    """Stundenpunkte: preise je Tag (aeltester zuerst), 24 Punkte je Tag, letzter Tag endet bei bis."""
    tage = len(preise)
    zeilen = []
    for n, p in enumerate(preise):
        for h in range(24):
            zeilen.append((markt_id, item, bis - (tage - n) * TAG + h * 3600 + 3600, p))
    with con:
        if tabelle == "oeff_preis":
            con.executemany("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'uebersicht',1)", zeilen)
        else:
            con.executemany("INSERT INTO vgl_preis (markt_id, item_id, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,?,?,'korb',1)", zeilen)


class Regel(unittest.TestCase):
    def test_befund(self):
        self.assertEqual(vg.befund(0.20, [0.15, 0.30], 2), "überall")
        self.assertEqual(vg.befund(0.01, [0.02, -0.03], 2), "überall")                   # alle ruhig
        self.assertEqual(vg.befund(0.20, [0.01, -0.10], 2), "nur bei uns")
        self.assertEqual(vg.befund(0.20, [0.10, 0.0], 2), "uneinheitlich")
        self.assertEqual(vg.befund(0.0, [0.10, 0.20], 2), "uneinheitlich")                 # wir ruhig, andere bewegt
        self.assertEqual(vg.befund(None, [0.1, 0.1], 2), "zu wenig Daten")
        self.assertEqual(vg.befund(0.2, [0.1, None], 2), "zu wenig Daten")                 # nur ein Markt mit Aenderung
        self.assertEqual(vg.befund(0.2, [0.1], 1), "überall")                              # nur ein Markt eingetragen
        self.assertEqual(vg.befund(-0.05, [-0.05, -0.2], 2), "überall")                    # genau 5 % zaehlt als Bewegung

    def test_kennzahlen(self):
        punkte = [(T0 - (8 - d) * TAG + h * 3600 + 3600, 100 + 10 * (d == 7)) for d in range(8) for h in range(24)]
        w = vg.kennzahlen(punkte)
        self.assertEqual((w["preis"], w["jetzt"], w["vor7"]), (110, 110, 100))
        self.assertAlmostEqual(w["aenderung"], 0.10)
        self.assertIsNone(vg.kennzahlen(punkte[-30:])["aenderung"])                       # keine 7 Tage: keine Angabe
        self.assertEqual(vg.median([3, 1, None, 2, 4]), 2.5)


class Auswertung(unittest.TestCase):
    def setUp(self):
        self.con, _, self.ordner = hilfe.neue_db("vergleich_ausw")
        self.k = konfig_vergleich(self.ordner, items_zusatz=[13510, 7068, 12359])
        with self.con:
            self.con.execute("INSERT INTO oeff_markt (id, anbieter, schluessel, kennung, name, bekannt_seit) VALUES (1,'foreverah','21','eu-2-113','Horde Auction House',1)")
            for i, s, k, n in ((1, "18", "eu-2-110", "Alliance Auction House"), (2, "22", "eu-2-114", "Horde Auction House")):
                self.con.execute("INSERT INTO vgl_markt (id, anbieter, schluessel, kennung, region, ruleset, haus, name, kurz, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,1)",
                                 (i, "foreverah", s, k, "eu", 2, int(k[-3:]), n, k))
            self.con.executemany("INSERT INTO oeff_item (item_id, name, bekannt_seit) VALUES (?,?,1)", [(13510, "Flask of the Titans"), (7068, "Elemental Fire"), (12359, "Thorium Bar")])
            self.con.execute("INSERT INTO vgl_lauf (beginn, ende) VALUES (?,?)", (T0 - 100, T0 - 50))
            self.con.execute("INSERT INTO vgl_stand (markt_id, quellzeit, bekannt_seit, items, angefragt, methode) VALUES (1,?,?,3,3,'vergleich-1')", (T0, T0))
        # Flask: ueberall +20 %, Elemental Fire: nur bei uns +30 %, Thorium Bar: bei uns 20 Tage, anderswo erst 3 Tage
        for tabelle, mid, faktor in (("oeff_preis", 1, 1.0), ("vgl_preis", 1, 1.1), ("vgl_preis", 2, 0.8)):
            reihe_schreiben(self.con, tabelle, mid, 13510, [int(250000 * faktor)] * 12 + [int(300000 * faktor)])
            reihe_schreiben(self.con, tabelle, mid, 7068, [int(7000 * faktor)] * 12 + [int((9100 if tabelle == "oeff_preis" else 7000) * faktor)])
            reihe_schreiben(self.con, tabelle, mid, 12359, [1800] * (20 if tabelle == "oeff_preis" else 3))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_befund_je_item(self):
        d = vg.auswerten(self.con, self.k, T0 + 600)
        je = {x["item_id"]: x for x in d["items"]}
        self.assertEqual((je[13510]["befund"], je[7068]["befund"], je[12359]["befund"]), ("überall", "nur bei uns", "zu wenig Daten"))
        f = je[13510]
        self.assertAlmostEqual(f["eigen"]["aenderung"], 0.2)
        self.assertAlmostEqual(f["je_markt"][2]["aenderung"], 0.2)
        self.assertEqual(f["eigen"]["preis"], 300000)
        self.assertEqual(f["bezug_von"], T0 - 13 * TAG + 3600)                              # spaetester erster Punkt aller Maerkte
        self.assertEqual(f["je_markt"][1]["referenz"], 275000)                              # Median der ersten sieben Tage, eu-2-110
        self.assertAlmostEqual(f["je_markt"]["eigen"]["seit_referenz"], 0.2)
        norm = [w for _, w in f["normiert"][2] if w is not None]
        self.assertAlmostEqual(norm[-1], 1.2)
        self.assertEqual(d["seit"], T0 - 13 * TAG + 3600)                                   # aeltester Punkt der Vergleichsmaerkte
        self.assertEqual(je[12359]["bezug_von"], T0 - 3 * TAG + 3600)

    def test_seite(self):
        html = analyseseiten.seite_analysen(self.con, self.k, T0 + 600, "tok", "vergleich")
        pruefe(self, html, "Analysen")
        self.assertIn("<title>Analysen · Marktvergleich</title>", html)
        self.assertIn("href='/analysen?r=vergleich'", html)
        self.assertEqual([x for x in textbloecke(html) if len(x) > 120], [])              # kein langer Textblock sichtbar
        self.assertNotIn("<form", html)
        self.assertNotIn("<button", html)
        self.assertEqual(len(re.findall(r"<div class='kachel(?:\s[^']*)?'>", html)), 4)
        self.assertEqual(html.count("id='vergleich'"), 1)                                   # eine Tabelle
        kopf = html[html.index("id='vergleich'"):html.index("</thead>", html.index("id='vergleich'"))]
        self.assertEqual(re.findall(r"<th scope='col'[^>]*>([^<]+)", kopf), ["Item", "Preis bei uns", "7 Tage bei uns", "EU PvP Allianz", "EU Normal Horde", "Befund"])
        self.assertEqual(html.count("<tbody><tr>"), 3)                                     # eine Zeile je Item
        for wort in ("überall", "nur bei uns", "zu wenig Daten"):
            self.assertIn(">%s</span>" % wort, html)
        self.assertIn("Alle Realms öffnen die Raids am selben Tag", html)                  # am Info-Zeichen
        self.assertIn("Wiederholung, kein Vorlauf", " ".join(textbloecke(html)))
        self.assertIn("<svg class=\"spark\"", html)                                         # Verlaeufe in der Aufklappzeile
        self.assertIn("+20 %", html)
        for verboten in ("Prognose:", "Empfehlung:", "Wahrscheinlichkeit:"):
            self.assertNotIn(verboten, " ".join(textbloecke(html)))
        tabelle = html[html.index("id='vergleich'"):html.index("</table>", html.index("id='vergleich'"))]
        self.assertNotRegex(re.sub(r"<tr class='detail'>.*?</tr>", "", tabelle, flags=re.S), r"<td>[^<]{40,}</td>")   # kein Satz in einer Zelle

    def test_leer(self):
        con, _, ordner = hilfe.neue_db("vergleich_leer")
        try:
            for k, satz in ((konfig_vergleich(ordner), "Noch keine Vergleichsdaten"), (hilfe.konfig(ordner), "Schalter 2")):
                html = analyseseiten.seite_analysen(con, k, T0, "tok", "vergleich")
                pruefe(self, html, "Analysen")
                self.assertIn(satz, html)
        finally:
            hilfe.raeume_auf(con, ordner)


if __name__ == "__main__":
    unittest.main()
