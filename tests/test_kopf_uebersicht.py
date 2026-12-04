"""Kopf der Uebersicht (S1, S6, S7; doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md): Sammler-Status aus dem Herzschlag,
Versionen und Aenderungsliste, Lagerwert (eine Rechnung fuer Lagerseite, Uebersicht und Daten.lua), Tabelle lagerwert_tag mit
Nachfuellen, Graph Gold und Lagerwert mit Zeitraum, Abschnitt "kopf" in Daten.lua.
"""

import datetime
import json
import re
import types
import unittest
from unittest import mock

from handel import aenderungen, addon_export, addon_installation, kopfdaten, sammlerstatus
from handel.auswertung import lager, lagerwert, tagesabschluss
from handel.fenster import karten, lagerseiten, seiten
from handel.sammler import lua_tabelle
from tests import hilfe
from tests.test_addon import T, konfig_mit_spiel


class MitDaten(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, _, cls.ordner = hilfe.neue_db("kopf_uebersicht")
        cls.k = konfig_mit_spiel(cls.ordner)
        hilfe.einlesen(cls.con, cls.k, T)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def setUp(self):
        hilfe.feste_uhr(self, T)
        with self.con:
            self.con.execute("DELETE FROM lagerwert_tag")
            self.con.execute("DELETE FROM lauf")

    # ---- S1: Sammler-Status ----
    def _lauf(self, herzschlag, ende=None, pid=4711):
        with self.con:
            self.con.execute("INSERT INTO lauf (start, herzschlag, ende, pid, version) VALUES (?,?,?,?,?)", (T - 3600, herzschlag, ende, pid, "0.38.0"))

    def test_gruen_gelb_rot_aus_dem_herzschlag(self):
        preise = self.con.execute("SELECT MAX(download_time) FROM stand WHERE tag='AUCTIONDB_NON_COMMODITY_DATA' AND ausgewertet>0").fetchone()[0]
        jetzt = preise + 600
        self._lauf(jetzt - 50)
        l = sammlerstatus.lage(self.con, self.k, jetzt, herz=dict(zeit=jetzt - 4, takt=812, pid=4711))
        self.assertEqual((l["farbe"], l["laeuft"], l["alter"], l["takt"]), ("gruen", True, 4, 812))
        self.assertRegex(l["text"], r"^Sammler läuft – letzter Lauf vor 4 s, Preise von \d\d:\d\d$")
        # Herzschlag eines anderen Prozesses zaehlt nicht; der der Datenbank (50 s) gilt
        self.assertEqual(sammlerstatus.lage(self.con, self.k, jetzt, herz=dict(zeit=jetzt, pid=1))["alter"], 50)
        # Takt haengt: rot, auch wenn der Lauf nicht abgemeldet ist
        l = sammlerstatus.lage(self.con, self.k, jetzt + 600, herz={})
        self.assertEqual((l["farbe"], l["laeuft"]), ("rot", False))
        self.assertTrue(l["text"].startswith("Sammler läuft nicht – letzter Lauf "))
        self.assertIn("kein Herzschlag", l["gruende"][0])
        # Preise alt: gelb
        l = sammlerstatus.lage(self.con, self.k, preise + 3 * 3600, herz=dict(zeit=preise + 3 * 3600 - 2, pid=4711))
        self.assertEqual(l["farbe"], "gelb")
        self.assertIn("Sammler läuft, aber Preise seit 3 h nicht neu", l["text"])
        # Eine Quelle mit Fehler: gelb
        l = sammlerstatus.lage(self.con, self.k, jetzt, herz=dict(zeit=jetzt, pid=4711, quellen=dict(syndicator=dict(zeit=jetzt, ergebnis="fehler"))))
        self.assertEqual((l["farbe"], l["text"]), ("gelb", "Sammler läuft, aber syndicator ließ sich nicht lesen"))

    def test_abgemeldet_und_nie_gelaufen(self):
        l = sammlerstatus.lage(self.con, self.k, T, herz={})
        self.assertEqual((l["farbe"], l["text"]), ("rot", "Sammler läuft nicht – noch nie gelaufen"))
        self._lauf(T - 100, ende=T - 100)
        l = sammlerstatus.lage(self.con, self.k, T, herz=dict(zeit=T, pid=4711))
        self.assertEqual(l["farbe"], "rot")
        self.assertEqual(l["herzschlag"], T - 100)

    def test_kopfpunkt_wie_der_block(self):
        self._lauf(T - 10)
        l = sammlerstatus.lage(self.con, self.k, T, herz={})
        farbe, kurz, titel = sammlerstatus.kopfpunkt(l, T, seiten.dauer)
        self.assertEqual((farbe, titel), (l["farbe"], l["text"]))
        self.assertRegex(kurz, r"^Preise .+ alt$")
        seiten.kopf.status = (farbe, kurz, titel)
        try:
            html = seiten.rahmen("x", "")
        finally:
            seiten.kopf.status = None
        self.assertRegex(html, r'<a class="stand" href="/status" title="Sammler [^"]+">Preise [^<]+ alt<i class="punkt (gruen|gelb|rot)"></i></a>')

    def test_herzschlag_datei(self):
        q = types.SimpleNamespace(name="addon", letztes=dict(ergebnis="ok", hinweis=None), letztes_zeit=T - 5)
        nie = types.SimpleNamespace(name="tsm", letztes=None, letztes_zeit=None)
        sammlerstatus.schreibe(self.k.daten, 7, T - 100, [q, nie], jetzt=T)
        h = sammlerstatus.lies(self.k.daten)
        self.assertEqual((h["zeit"], h["takt"], h["start"]), (T, 7, T - 100))
        self.assertEqual(h["quellen"], {"addon": dict(zeit=T - 5, ergebnis="ok", hinweis="")})
        (self.k.daten / sammlerstatus.DATEI).write_text("kaputt", encoding="utf8")
        self.assertEqual(sammlerstatus.lies(self.k.daten), {})

    def test_dienst_schreibt_je_takt(self):
        from handel import dienst
        d = dienst.Dienst(self.k)
        d.gestartet = T - 60
        d._schreibe_herzschlag()
        d._schreibe_herzschlag()
        self.assertEqual(sammlerstatus.lies(self.k.daten)["takt"], 2)
        with mock.patch.object(sammlerstatus, "schreibe", side_effect=OSError("gesperrt")), mock.patch.object(dienst.protokoll, "fehler") as log:
            d._schreibe_herzschlag()
            d._schreibe_herzschlag()
        self.assertEqual(log.call_count, 1)                    # einmal gemeldet, der Sammler laeuft weiter

    # ---- S7: Lagerwert ----
    def test_eine_rechnung_fuer_lagerseite_und_uebersicht(self):
        d = lagerseiten.daten(self.con, self.k, T)
        seite = lagerwert.summe(d["bestand"])
        jetzt = lagerwert.berechne(self.con, self.k, T)
        self.assertGreater(seite["wert"], 0)
        for f in ("wert", "frei", "reserviert", "in_auktion", "posten"):
            self.assertEqual(jetzt[f], seite[f], f)
        self.assertIn(">Lagerwert</b><span>%s</span>" % seiten.e(seiten.geld(seite["wert"])), lagerseiten._kacheln(d))
        lw = kopfdaten.lagerkennzahl(self.con, self.k, T)
        self.assertEqual((lw["wert"], lw["frei"], lw["gestern"], lw["aenderung"]), (seite["wert"], seite["frei"], None, None))

    def test_tageswert_schreiben_gestern_und_aenderung(self):
        s = lagerwert.halte_fest(self.con, self.k, T)
        lagerwert.halte_fest(self.con, self.k, T + 60)               # derselbe Tag: ersetzt
        tage = lagerwert.tage(self.con)
        self.assertEqual(list(tage), [lagerwert.tag_text(T)])
        self.assertEqual((tage[lagerwert.tag_text(T)]["wert"], tage[lagerwert.tag_text(T)]["zeit"], tage[lagerwert.tag_text(T)]["quelle"]), (s["wert"], T + 60, "laufend"))
        gestern = (datetime.date.fromtimestamp(T) - datetime.timedelta(days=1)).isoformat()
        with self.con:
            lagerwert.schreibe_tag(self.con, gestern, s["wert"] - 12345, None, None, 3, T)
        lw = kopfdaten.lagerkennzahl(self.con, self.k, T)
        self.assertEqual((lw["gestern"], lw["aenderung"]), (s["wert"] - 12345, 12345))
        kachel = karten._kachel_lager(lw)
        self.assertEqual(kachel[0], "Lagerwert")
        self.assertEqual(kachel[2], "davon frei %s · seit gestern +%s" % (seiten.geld(lw["frei"], "kurz"), seiten.geld(12345, "kurz")))

    def test_nachfuellen_aus_bestandsaufnahmen(self):
        spaeter = T + 2 * 86400
        neu = lagerwert.nachfuellen(self.con, self.k, spaeter)
        self.assertEqual(neu, [lagerwert.tag_text(T), lagerwert.tag_text(T + 86400)])
        self.assertEqual(lagerwert.nachfuellen(self.con, self.k, spaeter), [])              # mehrfach ohne Folgen
        tage = lagerwert.tage(self.con)
        for t in neu:
            self.assertEqual((tage[t]["quelle"], tage[t]["frei"]), ("nachgefuellt", None))
            self.assertGreater(tage[t]["wert"], 0)
        # Ohne Bestandsaufnahme vor dem Tag: nichts
        self.assertIsNone(lagerwert.wert_bis(self.con, self.k, 1000))

    def test_ohne_tabelle(self):
        alt = hilfe.neuer_ordner("ohne_lagerwert")
        import sqlite3
        con = sqlite3.connect(str(alt / "x.sqlite"))
        con.row_factory = sqlite3.Row
        try:
            self.assertEqual(lagerwert.tage(con), {})
            self.assertEqual(lagerwert.nachfuellen(con, self.k, T), [])
        finally:
            con.close()

    def test_gold_je_tag_wie_tagesabschluss(self):
        tage = []
        for i in range(5):
            d = datetime.date.fromtimestamp(T) - datetime.timedelta(days=i)
            _, von, bis = tagesabschluss._grenzen(T, d.isoformat())
            tage.append((d, von, bis))
        je = tagesabschluss.gold_je_tag(self.con, tage)
        for d, von, bis in tage:
            self.assertEqual(je[d], tagesabschluss._gold(self.con, von, bis))

    # ---- Seite ----
    def test_kopfzeile_und_versionen(self):
        html = karten.seite_jetzt(self.con, self.k, T, "tok")
        kopf = re.search(r"<div class='banner kopfzeile[^']*'>(.*?)</div>", html, flags=re.S).group(1)
        self.assertIn("Sammler läuft nicht", kopf)
        self.assertIn("<a href='/aenderungen'>Programm %s · Addon %s</a>" % (kopfdaten.VERSION, addon_installation.toc_version(addon_installation.QUELLE)), kopf)
        self.assertNotIn("installieren", kopf)
        self.assertLess(html.index("kopfzeile"), html.index("<div class='kacheln'>"))           # oberster Block
        (self.k.addon_ordner).mkdir(parents=True, exist_ok=True)
        (self.k.addon_ordner / "RobsHandel.toc").write_text("## Title: GROB\n## Version: 0.0.1\n", encoding="utf8")
        try:
            v = addon_installation.versionen(self.k)
            self.assertEqual((v["installiert"], v["passt"]), ("0.0.1", False))
            html = karten.seite_jetzt(self.con, self.k, T, "tok")
            self.assertIn("Addon im Spielordner ist 0.0.1, neu ist %s – installieren" % v["neu"], html)
        finally:
            (self.k.addon_ordner / "RobsHandel.toc").unlink()

    def test_graph_zeitraum_und_tage(self):
        heute = datetime.date.fromtimestamp(T)
        with self.con:
            for i in range(1, 14):
                lagerwert.schreibe_tag(self.con, (heute - datetime.timedelta(days=i)).isoformat(), 1000000 + i * 10000, None, None, 5, T)
        for g, n in (("14", 14), ("30", 30), ("7", 7), ("x", 7)):
            html = karten.seite_jetzt(self.con, self.k, T, "tok", q=dict(g=g))
            self.assertIn("<h2>Gold, %d Tage" % n, html)
            block = html[html.index("<h2>Gold, %d Tage" % n):]
            block = block[:block.index("</section>")]
            self.assertIn("<a class='an' href='%s'>%d</a>" % ("/" if n == 7 else "/?g=%d" % n, n), block)
            self.assertEqual(block.count("<rect class=\"tag\""), n)                      # Kurzinfo je Tag
            self.assertEqual(len(re.findall(r"<li[ >]", block)), n)
            self.assertIn("<li class='heute'>", block)
            self.assertIn("class=\"lager\"", block)                                     # Lagerwert-Linie
            self.assertIn("Lagerwert <b>", block)
            self.assertNotIn(" style=", block)

    def test_hilfslinien_rund(self):
        self.assertEqual(karten._hilfslinien(900000, 3500000), [1000000, 2000000, 3000000])
        for lo, hi in ((5, 90000), (12345678, 12999999), (0, 10 ** 9)):
            w = karten._hilfslinien(lo, hi)
            self.assertLessEqual(len(w), 3)
            self.assertTrue(all(lo < x < hi for x in w))

    def test_aenderungen(self):
        liste = aenderungen.letzte()
        self.assertTrue(5 <= len(liste) <= aenderungen.HOECHSTENS)
        for x in liste:
            self.assertTrue(x["punkte"] and x["datum"])
        html = seiten.seite_aenderungen(self.con, self.k, T)
        self.assertIn("<h1>Was ist neu</h1>", html)
        self.assertEqual(html.count("<section class='aenderung'>"), len(liste))
        self.assertNotIn("RobsHandel", seiten.ohne_skript(html).split("<main>")[1])

    # ---- Daten.lua ----
    def test_kopf_abschnitt(self):
        lagerwert.halte_fest(self.con, self.k, T - 86400)
        d1 = addon_export.baue(self.con, self.k, T)
        d2 = addon_export.baue(self.con, self.k, T)
        self.assertEqual(addon_export.als_lua(d1), addon_export.als_lua(d2))                 # gleicher Stand, gleiche Bytes
        k = d1["kopf"]
        self.assertEqual(set(k), {"v", "tool", "addon", "preise", "lw", "lwFrei", "lwPosten", "lwGestern", "lwD", "gold", "goldGestern", "tage",
                                  "hg", "hgGrenze", "hgVerplant",
                                  "lwRes", "lwResPosten", "lwAuktion", "lwFreiPosten"})   # 03.12.2026: Lagerwert reserviert/in Auktion (Spielfenster-Exportfelder)
        for f in ("lwRes", "lwResPosten", "lwAuktion", "lwFreiPosten"):
            self.assertIsInstance(k[f], int, f)
        self.assertEqual((k["v"], k["tool"], k["addon"]), (kopfdaten.KOPF_FASSUNG, kopfdaten.VERSION, addon_installation.toc_version(addon_installation.QUELLE)))
        self.assertEqual(k["lwD"], k["lw"] - k["lwGestern"])
        t = k["tage"]
        self.assertEqual((t["n"], len(t["g"]), len(t["l"]), t["z"]), (30, 30, 30, [7, 14, 30]))
        self.assertEqual(t["l"][-1], k["lw"])
        self.assertEqual(t["g"][-1], k["gold"])
        self.assertEqual(t["von"], int(__import__("time").mktime((datetime.date.fromtimestamp(T) - datetime.timedelta(days=29)).timetuple())))
        self.assertIn("quittung", d1)
        self.assertEqual((d1["schema"], d1["addon_ab"]), (2, "0.26.0"))
        roh, bericht = addon_export.paket(d1)
        self.assertLessEqual(bericht["abschnitte"]["kopf"]["bytes"], bericht["abschnitte"]["kopf"]["budget"])
        zurueck = lua_tabelle.lies_globale(roh.decode("utf8"))["RobsHandelDaten"]["kopf"]
        self.assertEqual(zurueck["lw"], k["lw"])
        json.dumps(k)                                                                          # nur einfache Werte

    def test_kopf_neue_fassung_nur_mit_hinweis(self):
        """kopf.neu steht nur im Export, wenn die Update-Pruefung eine neuere Fassung kennt; ohne Hinweis bleibt Daten.lua byte-gleich."""
        from handel import VERSION, updatepruefung
        lagerwert.halte_fest(self.con, self.k, T - 86400)
        self.addCleanup(lambda: (self.con.execute("DELETE FROM meta WHERE schluessel=?", (updatepruefung.META,)), self.con.commit()))
        ohne = addon_export.als_lua(addon_export.baue(self.con, self.k, T))
        for gleich_oder_aelter in (VERSION, "0.0.1", None):
            updatepruefung._merke(self.con, T, gleich_oder_aelter, None)
            d = addon_export.baue(self.con, self.k, T)
            self.assertNotIn("neu", d["kopf"])
            self.assertEqual(addon_export.als_lua(d), ohne, gleich_oder_aelter)
        teile = updatepruefung.als_tupel(VERSION)
        neu = "%d.%d.0" % (teile[0], teile[1] + 1)
        updatepruefung._merke(self.con, T, neu, None)
        self.assertEqual(kopfdaten.neue_fassung(self.con, self.k), neu)
        d = addon_export.baue(self.con, self.k, T)
        self.assertEqual(d["kopf"]["neu"], neu)
        roh, bericht = addon_export.paket(d)
        self.assertLessEqual(bericht["abschnitte"]["kopf"]["bytes"], bericht["abschnitte"]["kopf"]["budget"])
        self.assertEqual(lua_tabelle.lies_globale(roh.decode("utf8"))["RobsHandelDaten"]["kopf"]["neu"], neu)
        mehr = len(addon_export.als_lua(d).encode("utf8")) - len(ohne.encode("utf8"))
        self.assertLessEqual(mehr, 20)                                                        # ein kurzes Feld
        # Schalter aus: kein Hinweis, kein Feld
        import copy
        from handel import konfig as konfigm
        werte = copy.deepcopy(self.k.werte)
        werte["schalter"]["update_pruefung"] = False
        aus = konfigm.Konfig(werte, "test-aus", self.k.pfad, self.ordner)
        self.assertIsNone(kopfdaten.neue_fassung(self.con, aus))
        # Fehler in der Update-Pruefung kostet nur das Feld
        with mock.patch.object(updatepruefung, "hinweis", side_effect=RuntimeError("kaputt")):
            self.assertIsNone(kopfdaten.neue_fassung(self.con, self.k))

    def test_handelsgold_eine_rechnung_fuer_seite_und_spiel(self):
        from handel.auswertung import empfehlungen
        daten = dict(toepfe=dict(handel=dict(einsatz=662143, grenze=3000000)))
        self.assertEqual(kopfdaten.handelsgold(daten), dict(frei=2337857, grenze=3000000, verplant=662143))
        self.assertEqual(kopfdaten.handelsgold(dict(toepfe=dict(handel=dict(einsatz=4000000, grenze=3000000))))["frei"], 0)   # nie negativ
        self.assertIsNone(kopfdaten.handelsgold(dict(toepfe=dict(handel=dict(einsatz=0, grenze=None)))))
        self.assertIsNone(kopfdaten.handelsgold(None))
        # S20: die Seite zeigt die Zahl nicht mehr (keine Kachel "Handelsgold frei"); der Export behaelt die Felder fuer aeltere Addons
        self.assertFalse(hasattr(karten, "_kachel_handel"))
        # Daten.lua: dieselben Zahlen wie die Engine; mit fertiger Liste wird nicht noch einmal gerechnet
        k = kopfdaten.abschnitt(self.con, self.k, T, daten=daten)
        self.assertEqual((k["hg"], k["hgGrenze"], k["hgVerplant"]), (2337857, 3000000, 662143))
        echt = kopfdaten.handelsgold(empfehlungen.liste(self.con, self.k, T))
        k = kopfdaten.abschnitt(self.con, self.k, T)
        self.assertEqual((k["hg"], k["hgGrenze"], k["hgVerplant"]), (echt["frei"], echt["grenze"], echt["verplant"]) if echt else (-1, -1, -1))
        # Engine kaputt oder Topf ohne Grenze: nur die drei Felder sind -1, der Abschnitt bleibt
        with mock.patch.object(empfehlungen, "liste", side_effect=RuntimeError("kaputt")):
            k = kopfdaten.abschnitt(self.con, self.k, T)
        self.assertEqual((k["hg"], k["hgGrenze"], k["hgVerplant"]), (-1, -1, -1))
        self.assertIn("lw", k)
        k = kopfdaten.abschnitt(self.con, self.k, T, daten=dict(toepfe={}))
        self.assertEqual(k["hg"], -1)

    def test_kopf_fehler_kostet_nur_den_abschnitt(self):
        with mock.patch.object(kopfdaten, "abschnitt", side_effect=RuntimeError("kaputt")):
            d = addon_export.baue(self.con, self.k, T)
        self.assertNotIn("kopf", d)
        self.assertIn("empfehlungen", d)


if __name__ == "__main__":
    unittest.main()
