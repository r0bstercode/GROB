"""Erfolgsquote je Empfehlungsart (Roadmap C1; handel\\auswertung\\erfolgsquote.py, Reiter Analysen › Erfolgsquote) und die
Hinweise fuer das gebaute Programm (Einrichtung statt Entwicklerbefehlen) in analyseseiten und datenstandseiten.

Geprueft: Art aus dem Engine-Urteil; richtig wie im Backtest gegen den Zweitbesten mit der Wesentlichkeit; nicht messbar ohne
einen mit dem echten Preis bewerteten Teil; ein Fall je Einheit, Tag und Art; offen bis zum Horizont; unter fuenf Faellen keine
Quote; "von dir getan" aus ausgang_belegt; Einstellen nur mit beobachteter Einstellung; Umsetzung ohne Halten und Nachsehen;
die Quote wirkt nirgends auf Rang oder Empfehlungen; die Seite baut sich leer und voll nach den Regeln der Arbeitsansicht.
"""

import json
import pathlib
import sys
import unittest
from unittest import mock

from handel.auswertung import erfolgsquote as eq
from handel.fenster import analyseseiten, datenstandseiten
from tests import hilfe
from tests.test_ux_analysen import pruefe

T0 = 1796100000                 # 01.12.2026 (Ortszeit egal: alle Zeiten liegen weit auseinander)
TAG = 86400
WES = 10000


def gewaehlt(wirkung="verkaufen", urteil="sicher", item="i:1", teil="verkaufen", zweitbeste="halten"):
    return dict(wirkung=wirkung, urteil=urteil, wesentlich=WES, zweitbeste=zweitbeste,
                mix=[dict(teil=teil, item=item, menge=10, erwartet=1000 if teil == "halten" else None, preis=1000)])


def alternativen(zweit_teil="halten", item="i:1"):
    return [dict(name="halten", wert=50000, mix=[dict(teil=zweit_teil, item=item, menge=10, erwartet=1000)])]


class Fall(unittest.TestCase):
    """engine_fall auf einer Zeile wie aus der Tabelle (dict statt sqlite3.Row)."""

    def zeile(self, g, gw, zw, nachher=1100, verkauft=0, gekauft=0, alt=None, sigma=0):
        return dict(sigma=sigma, alternativen=json.dumps(alt if alt is not None else alternativen()),
                    ausgang_simuliert=json.dumps(dict(gewaehlt=gw, zweitbeste=zw, zweitbeste_name="halten")),
                    ausgang_preis=json.dumps({"i:1": dict(vorher=1000, nachher=nachher)}),
                    ausgang_belegt=json.dumps({"i:1": dict(verkauft=verkauft, erloes=0, gekauft=gekauft, kupfer=0)}))

    def test_art(self):
        self.assertEqual(eq.engine_art(dict(wirkung="verkaufen", urteil="sicher")), "einstellen")
        self.assertEqual(eq.engine_art(dict(wirkung="kaufen_jetzt", urteil="unsicher")), "wette")
        self.assertEqual(eq.engine_art(dict(wirkung="verarbeiten_verkaufen", urteil="sicher")), "herstellen")
        self.assertEqual(eq.engine_art(dict(wirkung="haendler", urteil="sicher")), "haendler")
        self.assertEqual(eq.engine_art(dict(wirkung="halten", urteil="sicher")), "halten")
        self.assertEqual(eq.engine_art(dict(wirkung="halten", urteil="nichts")), "egal")
        self.assertEqual(eq.engine_art(dict(wirkung="halten", urteil="gleichwertig")), "egal")
        self.assertEqual(eq.engine_art(dict(wirkung="halten", urteil="unklar")), "unklar")

    def test_richtig_mit_wesentlichkeit(self):
        g = gewaehlt()
        self.assertEqual(eq.engine_fall(self.zeile(g, 60000, 55000), g)[0], "richtig")
        self.assertEqual(eq.engine_fall(self.zeile(g, 60000, 60000 + WES), g)[0], "richtig")          # genau die Wesentlichkeit dahinter
        self.assertEqual(eq.engine_fall(self.zeile(g, 60000, 60001 + WES), g)[0], "falsch")

    def test_egal_und_gleichwertig(self):
        g = gewaehlt("halten", "nichts", teil="halten")
        self.assertEqual(eq.engine_fall(self.zeile(g, 50000, 50000 + WES - 1), g)[0], "richtig")
        self.assertEqual(eq.engine_fall(self.zeile(g, 50000, 50000 - WES), g)[0], "falsch")             # wesentlich besser ist auch falsch
        g = gewaehlt("halten", "gleichwertig", teil="halten")
        self.assertEqual(eq.engine_fall(self.zeile(g, 50000, 50000 + 3 * WES, sigma=3 * WES), g)[0], "richtig")
        self.assertEqual(eq.engine_fall(self.zeile(g, 50000, 50001 + 3 * WES, sigma=3 * WES), g)[0], "falsch")

    def test_nicht_messbar(self):
        g = gewaehlt("kaufen_jetzt", teil="kaufen_jetzt")
        ohne_halten = alternativen(zweit_teil="behalten")
        self.assertEqual(eq.engine_fall(self.zeile(g, 60000, 50000, alt=ohne_halten), g)[0], "nicht_messbar")   # alles "wie gerechnet"
        g = gewaehlt()
        self.assertEqual(eq.engine_fall(self.zeile(g, 60000, 50000, nachher=None), g)[0], "nicht_messbar")      # kein Preis danach
        self.assertEqual(eq.engine_fall(self.zeile(g, 60000, None), g)[0], "nicht_messbar")                    # kein Zweitbester
        self.assertEqual(eq.engine_fall(self.zeile(gewaehlt(urteil="unklar", wirkung="halten"), 1, 1), dict(wirkung="halten", urteil="unklar"))[0],
                         "ohne_urteil")

    def test_getan(self):
        g = gewaehlt()
        self.assertEqual(eq.engine_fall(self.zeile(g, 60000, 50000, verkauft=3), g)[1], True)
        self.assertEqual(eq.engine_fall(self.zeile(g, 60000, 50000), g)[1], False)
        h = gewaehlt("halten", teil="halten")
        self.assertEqual(eq.engine_fall(self.zeile(h, 60000, 50000), h)[1], True)            # halten: nichts verkauft
        self.assertEqual(eq.engine_fall(self.zeile(h, 60000, 50000, verkauft=1), h)[1], False)
        w = gewaehlt("kaufen_jetzt", teil="kaufen_jetzt")
        self.assertEqual(eq.engine_fall(self.zeile(w, 60000, 50000, gekauft=5), w)[1], True)

    def test_quote_erst_ab_fuenf(self):
        self.assertIsNone(eq.quote(4, 4))
        self.assertEqual(eq.quote(4, 5), 0.8)
        self.assertEqual(eq.MIN_FAELLE, 5)


class Umsetzung(unittest.TestCase):
    def test_ohne_halten_und_nachsehen(self):
        z = [dict(art="kaufen", status=s, erstmals=T0 + i) for i, s in enumerate(("erledigt", "teilweise", "verfallen", "offen", "erledigt", "abgelehnt"))]
        z += [dict(art="halten", status="gehalten", erstmals=T0), dict(art="pruefen", status="verfallen", erstmals=T0)]
        u = eq.umsetzung(z)
        self.assertEqual([x["art"] for x in u], ["kaufen"])
        x = u[0]
        self.assertEqual((x["empfohlen"], x["ja"], x["teilweise"], x["nein"], x["offen"], x["abgeschlossen"]), (6, 2, 1, 2, 1, 5))
        self.assertEqual(x["quote"], 0.6)
        self.assertIsNone(eq.umsetzung(z[:3])[0]["quote"])

    def test_einstellen_nur_beobachtet(self):
        r = eq._leer("eingestellt")
        zeilen = [dict(art="einstellen", eingestellt=5, verkauft=5, offen=False, erstmals=T0),
                  dict(art="einstellen", eingestellt=5, verkauft=0, offen=False, erstmals=T0),
                  dict(art="einstellen", eingestellt=0, verkauft=7, offen=False, erstmals=T0),         # Verkauf ohne Beobachtung zaehlt nicht
                  dict(art="einstellen", eingestellt=2, verkauft=0, offen=True, erstmals=T0 + TAG)]
        eq._eingestellt(zeilen, r)
        self.assertEqual((r["getan_faelle"], r["getan_richtig"], r["offen"]), (2, 1, 1))
        self.assertEqual(r["naechster"], T0 + TAG + 4 * TAG)

    def test_frueher_treffer_bleibt_offen_bis_zum_fensterende(self):
        """Ein Treffer vor Ablauf des Fensters zaehlt nicht frueher als ein Fehlschlag (sonst waere die Quote zu guenstig)."""
        r = eq._leer("eingestellt")
        eq._eingestellt([dict(art="einstellen", eingestellt=3, verkauft=3, offen=True, erstmals=T0)], r)
        self.assertEqual((r["getan_faelle"], r["getan_richtig"], r["offen"]), (0, 0, 1))
        jetzt = T0 + 10 * 3600
        chancen = [dict(quellzeit=T0, status="erreicht"),                          # nach 10 Stunden getroffen: noch offen
                   dict(quellzeit=T0 - 80 * 3600, status="erreicht"),              # Fenster vorbei: abgeschlossen
                   dict(quellzeit=T0 - 80 * 3600, status="verfehlt"),
                   dict(quellzeit=T0, status="ohne_daten")]                        # ohne Preis, Fenster laeuft noch: offen
        r = eq._leer("chance")
        with mock.patch.object(eq.marktdaten, "chancen_ausgang", return_value=chancen):
            eq._chancen(None, None, jetzt, 0, r)
        self.assertEqual((r["empfohlen"], r["faelle"], r["richtig"], r["offen"], r["nicht_messbar"]), (4, 2, 1, 2, 0))
        self.assertEqual(r["naechster"], T0 + eq.CHANCE_STUNDEN * 3600)


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("erfolgsquote")
        self.n = 0

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def entscheidung(self, einheit, zeit, g, gw=None, zw=None, fertig=True, belegt=None, horizont=7 * TAG):
        self.n += 1
        aus = (json.dumps(belegt or {}), json.dumps(dict(gewaehlt=gw, zweitbeste=zw, zweitbeste_name="halten")),
               json.dumps({"i:1": dict(vorher=1000, nachher=1100)}), zeit + horizont) if fertig else (None, None, None, None)
        with self.con:
            self.con.execute("INSERT INTO entscheidung (kennung, einheit, name, zeit, horizont_bis, fingerabdruck, eingaben, alternativen, gewaehlt, aktion, "
                             "qualitaet, annahmen, methode, ausgang_belegt, ausgang_simuliert, ausgang_preis, ausgang_zeit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             ("E|%s|%d|%d" % (einheit, zeit, self.n), einheit, "Tom Eiche", zeit, zeit + horizont, "x", "{}", json.dumps(alternativen()),
                              json.dumps(g), g["wirkung"], "ok", "[]", "engine-2") + aus)

    def test_faelle_je_tag_offen_und_quote(self):
        jetzt = T0 + 20 * TAG
        g = gewaehlt()
        for i in range(6):                                          # sechs Einheiten, je ein abgeschlossener Fall; fuenf richtig
            self.entscheidung("i:%d" % (10 + i), T0 + i * 3600, g, 60000, 50000 if i else 90000, belegt={"i:1": dict(verkauft=1 if i < 3 else 0)})
        self.entscheidung("i:10", T0 + 7200, g, 60000, 99999)        # dieselbe Einheit am selben Tag: kein neuer Fall
        self.entscheidung("i:20", jetzt - TAG, g, fertig=False)      # Horizont noch nicht vorbei
        self.entscheidung("i:21", T0, dict(wirkung="halten", urteil="unklar"), 1, 1)
        d = eq.stand(self.con, self.k, jetzt)
        r = next(x for x in d["arten"] if x["schluessel"] == "einstellen")
        self.assertEqual((r["empfohlen"], r["faelle"], r["richtig"], r["offen"]), (7, 6, 5, 1))
        self.assertAlmostEqual(r["quote"], 5 / 6)
        self.assertEqual(r["naechster"], jetzt - TAG + 7 * TAG)
        self.assertEqual((r["getan_faelle"], r["getan_richtig"]), (3, 2))
        self.assertIsNone(r["getan_quote"])                          # drei getane Faelle: zu wenig
        self.assertEqual(d["unklar"], 1)
        halten = next(x for x in d["arten"] if x["schluessel"] == "halten")
        self.assertEqual((halten["empfohlen"], halten["quote"]), (0, None))

    def test_leere_datenbank(self):
        d = eq.stand(self.con, self.k, T0)
        self.assertEqual(len(d["arten"]), len(eq.ARTEN))
        self.assertTrue(all(r["quote"] is None and r["faelle"] == 0 for r in d["arten"]))
        self.assertEqual(d["umsetzung"], [])

    def seite(self, jetzt):
        html = analyseseiten.seite_analysen(self.con, self.k, jetzt, "tok", "erfolg", {})
        pruefe(self, html, "Analysen")
        return html

    def test_seite_leer_und_voll(self):
        html = self.seite(T0)
        self.assertIn("<title>Analysen · Erfolgsquote", html)
        self.assertIn("zu wenig Fälle", html)
        self.assertIn("Was du umgesetzt hast", html)
        g = gewaehlt()
        for i in range(5):
            self.entscheidung("i:%d" % (10 + i), T0 + i * 3600, g, 60000, 50000)
        self.entscheidung("i:30", T0 + 2 * TAG, g, fertig=False)
        html = self.seite(T0 + 3 * TAG)
        self.assertIn("100 %", html)
        self.assertIn("5 von 5 abgeschlossenen Fällen richtig", html)       # Zaehler und Nenner am Info-Zeichen
        self.assertIn("der nächste schließt am", html)
        self.assertNotRegex(html, r"\bGewinn\b")

    def test_reiter_in_der_leiste(self):
        self.assertIn("erfolg", dict(analyseseiten.ANALYSEN))
        self.assertIn("href='/analysen?r=erfolg'", analyseseiten.seite_analysen(self.con, self.k, T0, "tok", "bilanz", {}))


class NurAnzeige(unittest.TestCase):
    def test_keine_wirkung_auf_rang(self):
        """Nur Anzeige (Seite und Spielfenster-Export) liest die Erfolgsquote; keine Rechnung (Empfehlungen, Engine) importiert sie."""
        wurzel = pathlib.Path(eq.__file__).resolve().parent.parent
        nutzer = sorted(p.relative_to(wurzel).as_posix() for p in wurzel.rglob("*.py") if "erfolgsquote" in p.read_text(encoding="utf8") and p.name != "erfolgsquote.py")
        self.assertEqual(nutzer, ["fenster/analyseseiten.py", "grobexport/__init__.py"])


class Hinweise(unittest.TestCase):
    """Im gebauten Programm (sys.frozen) der Weg ueber Einrichtung und Setup; aus dem Quelltext der bisherige Text."""

    def test_addon_weg(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertIn("Einrichtung › Addon installieren", analyseseiten._addon_weg())
            self.assertEqual(analyseseiten._befehl("import"), "GROB-Konsole.exe import")
            self.assertIn("Einrichtung › Addon installieren", datenstandseiten._addon_tun())
        self.assertFalse(getattr(sys, "frozen", False))
        self.assertIn("Addon-installieren.cmd", analyseseiten._addon_weg())
        self.assertEqual(analyseseiten._befehl("import"), "python -m handel import")
        self.assertEqual(datenstandseiten._addon_tun(), "einloggen, dann /reload")

    def test_addon_reiter_ohne_entwicklerbefehl(self):
        con, k, ordner = hilfe.neue_db("erfolgsquote_hinweis")
        try:
            u = dict(installiert=False, letzter=None)
            with mock.patch("handel.sammler.addon.uebersicht", return_value=u), mock.patch.object(analyseseiten, "_addon_dateien", return_value=""):
                quelle = analyseseiten._reiter_addon(con, k, T0, {})
                with mock.patch.object(sys, "frozen", True, create=True):
                    gebaut = analyseseiten._reiter_addon(con, k, T0, {})
        finally:
            hilfe.raeume_auf(con, ordner)
        self.assertIn("Addon-installieren.cmd doppelklicken", quelle)
        self.assertNotIn(".cmd", gebaut)
        self.assertIn("Einrichtung › Addon installieren", gebaut)


if __name__ == "__main__":
    unittest.main()
