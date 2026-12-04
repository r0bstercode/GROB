"""Chargen: Rechnung vor dem Herstellen, gespeicherte Charge, Ausgang aus der Buchhaltung (Review 2, erster Ausbau)."""

import json
import unittest
import urllib.error
import urllib.parse
import urllib.request

from handel.auswertung import chargen, lager, rechnen
from handel.fenster import karten, produktionseiten, seiten, server
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300
AXT, AXT_REZEPT = "i:250615", 1252364            # Thorium Poleaxe
ERZ, BARREN = "i:10620", "i:12359"


class ChargenTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("chargen")
        hilfe.einlesen(self.con, self.k, T)
        with self.con:
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (?,'Blacksmithing','Thorium Poleaxe',?,1,1)", (AXT_REZEPT, AXT))
            self.con.executemany("INSERT INTO rezept_zutat VALUES (?,?,?)", [(AXT_REZEPT, i, n) for i, n in ((BARREN, 20), ("i:251291", 6), ("i:249726", 10), ("i:12803", 4), ("i:8170", 4))])
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium',?,1,1)", (BARREN,))
            self.con.execute("INSERT INTO rezept_zutat VALUES (16153,?,1)", (ERZ,))
        self.markt = lager.Markt(self.con, self.k)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def verkauf(self, zeit, preis, menge=1, item=AXT, tabelle="buchung"):
        with self.con:
            if tabelle == "buchung":
                self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                                 "VALUES ('PvP','verkauf',?,1,?,'Kunde','Tom Eiche',?,'Auction',?,?)", (item, preis, zeit, menge, zeit))
            else:
                self.con.execute("INSERT INTO auktion_ende (realm, art, item, stack_size, player, time, quantity, bekannt_seit) VALUES ('PvP','abgelaufen',?,1,'Tom Eiche',?,?,?)",
                                 (item, zeit, menge, zeit))

    def test_rechnung_fuer_ein_weiteres_stueck(self):
        p = chargen.plan(self.con, self.k, self.markt, AXT_REZEPT, 1, T)
        prod = self.markt.zeile(AXT)
        self.assertEqual(p["netto"], rechnen.erwartetes_netto(1, prod["N"] * 0.95, prod["vq"], prod["H"], 24)[0])
        je = {t["item"]: t for t in p["teile"]}
        # 20 Thorium Bars fehlen, aber 77 Thorium Ore liegen frei: Die Barren werden selbst geschmolzen, nicht gekauft.
        barren = je[BARREN]
        self.assertEqual((barren["bedarf"], barren["eigen"], barren["fehlt"], barren["kauf"]), (20, 0, 0, None))
        self.assertEqual((barren["vorstufe"]["rezept"], barren["vorstufe"]["herstellungen"], barren["vorstufe"]["menge"]), ("Smelt Thorium", 20, 20))
        erz_wert = lager.bester_direkterloes(self.markt.zeile(ERZ), 20)[0]
        self.assertEqual(barren["vorstufe"]["alternativ"], erz_wert)
        # Was sonst fehlt, wird ueber die Preisstufen gekauft; ohne Pruefung ist das eine Schaetzung.
        rest = [t for t in p["teile"] if t["item"] != BARREN]
        self.assertTrue(all(t["fehlt"] == t["bedarf"] and t["kauf"]["rest"] == 0 for t in rest))
        self.assertEqual(p["zukauf"], sum(t["kauf"]["kupfer"] for t in rest))
        self.assertEqual(p["geschaetzt"], sum(t["bedarf"] for t in rest))
        self.assertEqual(p["alternativ"], erz_wert)
        self.assertEqual(p["vorteil"], p["netto"] - p["alternativ"] - p["zukauf"])
        self.assertEqual(p["unbekannt"], [])
        # Vier Stueck braeuchten 80 Barren; 77 Erz reichen fuer 77, drei werden gekauft.
        p4 = {t["item"]: t for t in chargen.plan(self.con, self.k, self.markt, AXT_REZEPT, 4, T)["teile"]}[BARREN]
        self.assertEqual((p4["vorstufe"]["menge"], p4["fehlt"], p4["kauf"]["menge"]), (77, 3, 3))
        self.assertIsNone(chargen.plan(self.con, self.k, self.markt, 999, 1, T))

    def test_reserviertes_erz_wird_nicht_verplant(self):
        karten.speichere_markierung(self.con, ERZ, "reserviert", T, "70")
        barren = {t["item"]: t for t in chargen.plan(self.con, self.k, self.markt, AXT_REZEPT, 1, T)["teile"]}[BARREN]
        self.assertEqual((barren["vorstufe"]["menge"], barren["fehlt"]), (7, 13))
        karten.speichere_markierung(self.con, ERZ, "behalten", T)
        barren = {t["item"]: t for t in chargen.plan(self.con, self.k, self.markt, AXT_REZEPT, 1, T)["teile"]}[BARREN]
        self.assertEqual((barren["vorstufe"], barren["fehlt"]), (None, 20))

    def test_fehlender_preis_wird_genannt(self):
        with self.con:
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (7,'Blacksmithing','Probe',?,1,1)", (AXT,))
            self.con.execute("INSERT INTO rezept_zutat VALUES (7,'i:999999999',2)")
        p = chargen.plan(self.con, self.k, self.markt, 7, 1, T)
        self.assertEqual((p["unbekannt"], p["vorteil"]), (["i:999999999"], None))

    def test_produktkarten_aus_eigenem_absatz(self):
        liste = chargen.produkte(self.con, self.k, self.markt, T)
        self.assertEqual([x["produkt"] for x in liste], [AXT])                                       # Thorium Bar hat Rob nie am AH verkauft
        x = liste[0]
        self.assertEqual((x["absatz"]["stueck"], x["absatz"]["erloes"]), (16, 2469447))               # Ausgangsdaten fuer Absatz und Preis
        self.assertEqual((x["im_lager"], x["in_auktion"], x["moeglich"]), (0, 0, 0))                 # ohne Zukauf am AH geht keines
        self.assertEqual(x["vorschlag"], 2)                                                          # 16 in drei Tagen verkauft, trotzdem klein anfangen
        self.assertEqual(chargen.liste(self.con, self.k, self.markt, T), [])                         # aus alten Verkaeufen entsteht kein Ausgang

    def test_charge_von_der_entscheidung_bis_zur_verkaufspost(self):
        p = chargen.plan(self.con, self.k, self.markt, AXT_REZEPT, 2, T)
        nr = chargen.lege_an(self.con, self.k, AXT_REZEPT, 2, T)
        c = chargen.liste(self.con, self.k, self.markt, T + 10)[0]
        self.assertEqual((c["id"], c["stueck"], c["status"], c["verkauft"], c["rest"], c["mehrdeutig"]), (nr, 2, "offen", 0, 2, False))
        self.assertEqual(c["entscheidung"]["vorteil"], p["vorteil"])                                 # die Rechnung von damals bleibt stehen
        # Das Erz stammt aus einem Kauf am AH: Sein Einstand ist bekannt. Die uebrigen Zutaten sind Zukauf.
        erz = [z for z in c["zutaten"] if z["item"] == ERZ]
        self.assertEqual((len(erz), erz[0]["menge"], erz[0]["herkunft"]), (1, 40, "gekauft"))
        self.assertEqual(erz[0]["einstand"], chargen.einstand_bekannt(self.con, "PvP", ERZ, 40)[1])
        self.assertEqual(sum(z["alternativ"] for z in c["zutaten"]), p["alternativ"])
        self.assertEqual(sum(z["einstand"] for z in c["zutaten"] if z["herkunft"] == "zukauf"), p["zukauf"])
        self.assertEqual(c["gebunden"], c["einstand_bekannt"])
        # Ohne Verkaufspost: gebundener Bestand und bisherige Kosten, kein Gewinn.
        html = produktionseiten.seite_produktion(self.con, self.k, T + 10, "tok", "chargen", {})
        self.assertIn("2 Stück, %s" % karten.geld(c["gebunden"]), html)
        # Eine Auktion laeuft ab, dann verkauft sich ein Stueck, spaeter das zweite.
        self.verkauf(T + 3600, 1, tabelle="auktion_ende")
        self.verkauf(T + 86400, 150000)
        c = chargen.liste(self.con, self.k, self.markt, T + 90000)[0]
        self.assertEqual((c["status"], c["verkauft"], c["erloes"], c["rest"], c["abgelaufen"]), ("teilweise verkauft", 1, 150000, 1, 1))
        verloren = rechnen.gebuehr(self.markt.zeile(AXT)["H"], 1, 24)
        self.assertEqual(c["verlorene"], verloren)
        self.assertEqual(c["ueberschuss"], 150000 - c["einstand_bekannt"] // 2 - verloren)
        self.assertEqual(c["mehrwert"], 150000 - (p["alternativ"] + p["zukauf"]) // 2 - verloren)
        self.assertAlmostEqual(c["tage_bis_verkauf"], 1.0)
        self.verkauf(T + 3 * 86400, 160000)
        c = chargen.liste(self.con, self.k, self.markt, T + 4 * 86400)[0]
        self.assertEqual((c["status"], c["verkauft"], c["erloes"], c["rest"], c["gebunden"]), ("verkauft", 2, 310000, 0, 0))
        # Ein dritter Verkauf gehoert zu keiner Charge und veraendert sie nicht; erneutes Rechnen verdoppelt nichts.
        self.verkauf(T + 5 * 86400, 170000)
        noch = chargen.liste(self.con, self.k, self.markt, T + 6 * 86400)[0]
        self.assertEqual((noch["verkauft"], noch["erloes"]), (2, 310000))
        self.assertEqual(chargen.liste(self.con, self.k, self.markt, T + 6 * 86400)[0]["ueberschuss"], noch["ueberschuss"])

    def test_zwei_chargen_aelteste_zuerst_und_storno(self):
        a = chargen.lege_an(self.con, self.k, AXT_REZEPT, 1, T)
        b = chargen.lege_an(self.con, self.k, AXT_REZEPT, 1, T + 1000)
        self.verkauf(T + 500, 150000)                                                                # vor der zweiten Charge verkauft: gehoert zur ersten
        je = {c["id"]: c for c in chargen.liste(self.con, self.k, self.markt, T + 2000)}
        self.assertEqual((je[a]["verkauft"], je[b]["verkauft"]), (1, 0))
        self.verkauf(T + 1500, 155000, 2)                                                            # zwei auf einmal: eines fuer die zweite, eines ohne Charge
        je = {c["id"]: c for c in chargen.liste(self.con, self.k, self.markt, T + 2000)}
        self.assertEqual((je[a]["erloes"], je[b]["verkauft"], je[b]["erloes"]), (150000, 1, 155000))
        self.assertFalse(chargen.storniere(self.con, 999, T))
        c = chargen.lege_an(self.con, self.k, AXT_REZEPT, 1, T + 3000)
        self.assertTrue(chargen.storniere(self.con, c, T + 3100))
        self.verkauf(T + 4000, 158000)
        je = {x["id"]: x for x in chargen.liste(self.con, self.k, self.markt, T + 5000)}
        self.assertEqual((je[c]["status"], je[c]["verkauft"]), ("storniert", 0))

    def test_altbestand_macht_die_zuordnung_mehrdeutig(self):
        with self.con:                                                                               # zwei Aexte liegen schon im Lager
            auf = self.con.execute("SELECT MAX(id) FROM bestand_aufnahme WHERE charakter='Tom Eiche-PvP'").fetchone()[0]
            self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item_id, item, menge, gebunden) VALUES (?,9999,'bank',250615,?,2,0)", (auf, AXT))
        nr = chargen.lege_an(self.con, self.k, AXT_REZEPT, 1, T)
        self.verkauf(T + 100, 150000, 2)                                                             # gehen auf den Altbestand
        c = chargen.liste(self.con, self.k, self.markt, T + 200)[0]
        self.assertEqual((c["id"], c["vorbestand"], c["mehrdeutig"], c["verkauft"]), (nr, 2, True, 0))
        self.verkauf(T + 300, 151000)
        self.assertEqual(chargen.liste(self.con, self.k, self.markt, T + 400)[0]["verkauft"], 1)

    def test_seite_und_eingaben(self):
        html = produktionseiten.seite_produktion(self.con, self.k, T, "tok", "chargen", {})
        # seit D-1 Produktion › Chargen; "Bisher verkauft" steht jetzt als Angabenliste
        for teil in ("Thorium Poleaxe", "<dt>Bisher verkauft</dt><dd>16 Stück", "Ein weiteres Stück", "davon selbst hergestellt", "Smelt Thorium", "Charge anlegen", "Noch keine Charge angelegt."):
            self.assertIn(teil, html, teil)
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
        self.assertNotIn("<script", seiten.ohne_skript(html))
        srv = server.starte(self.k, port=0)
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]

            def sende(pfad, **felder):
                return urllib.request.urlopen(urllib.request.Request(basis + pfad, data=urllib.parse.urlencode(felder).encode(), method="POST"), timeout=10).read().decode("utf8")
            self.assertEqual(urllib.request.urlopen(basis + "/chargen", timeout=10).status, 200)
            with self.assertRaises(urllib.error.HTTPError):
                sende("/charge", token="falsch", item=AXT, zauber=AXT_REZEPT, anzahl="1")
            self.assertEqual(self.con.execute("SELECT COUNT(*) FROM charge").fetchone()[0], 0)
            for kaputt in ("0", "abc", "9999", ""):
                self.assertIn("Nicht gespeichert", sende("/charge", token=srv.token, item=AXT, zauber=AXT_REZEPT, anzahl=kaputt))
            antwort = sende("/charge", token=srv.token, item=AXT, zauber=AXT_REZEPT, anzahl="2")
            self.assertIn("Charge 1 angelegt", antwort)
            self.assertIn("Erwartet beim Anlegen", antwort)             # seit UX5 in der Aufklappzeile der Ansicht Produktion
            self.assertEqual(tuple(self.con.execute("SELECT anzahl, stueck, vorbestand FROM charge").fetchone()), (2, 2, 0))
            self.assertIn("Charge storniert", sende("/charge_storno", token=srv.token, item=AXT, nummer="1"))
            self.assertIn("Nicht storniert", sende("/charge_storno", token=srv.token, item=AXT, nummer="1"))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
