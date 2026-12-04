"""Raidkorb: Einkaufszettel je Raid, Reservierung aus der Sollmenge, vier Wege je Fehlmenge, Raidkasse (Review 2, zweiter Ausbau)."""

import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

from handel.auswertung import besuch, lager, positionen, raidkorb
from handel.fenster import karten, lagerseiten, server, versorgungseiten
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300
TRANK = "i:13455"          # Greater Stoneshield Potion: 7 im Lager
ELIXIR = "i:9206"          # Elixir of Greater Strength: 16 im Lager
ERZ = "i:10620"


class RaidkorbTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("raid")
        hilfe.einlesen(self.con, self.k, T)
        self.markt = lager.Markt(self.con, self.k)
        self.frist = time.strftime("%Y-%m-%d", time.localtime(T + 5 * 86400))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def scan(self, item, zeilen, zeit=T):
        with self.con:
            c = self.con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES (?,?,'hand',?)", (item, zeit, zeit))
            self.con.executemany("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,?,?,?,?)", [(c.lastrowid, i, p, m, e) for i, (p, m, e) in enumerate(zeilen)])

    def stand(self):
        return raidkorb.stand(self.con, self.k, self.markt, T + 60)

    def test_zettel_deckung_und_fehlmenge(self):
        self.assertEqual(lager.bestand_je_item(self.con)[TRANK]["menge"], 7)
        r = raidkorb.lege_an(self.con, "Onyxia", self.frist, T)
        raidkorb.setze_zeile(self.con, r, TRANK, 10)
        raidkorb.setze_zeile(self.con, r, ELIXIR, 6)
        raid = self.stand()[0]
        je = {z["item"]: z for z in raid["zeilen"]}
        self.assertEqual((je[TRANK]["soll"], je[TRANK]["vorhanden"], je[TRANK]["gedeckt"], je[TRANK]["fehlt"]), (10, 7, 7, 3))
        self.assertEqual((je[ELIXIR]["gedeckt"], je[ELIXIR]["fehlt"], je[ELIXIR]["wege"]), (6, 0, None))
        self.assertEqual(raid["fehlend"], 1)
        self.assertTrue(5 <= raid["tage"] <= 6)                      # die Frist gilt bis zum Ende ihres Tages
        # Aendern und Entfernen
        raidkorb.setze_zeile(self.con, r, TRANK, 12, 9)
        raidkorb.setze_zeile(self.con, r, ELIXIR, 0)
        raid = self.stand()[0]
        self.assertEqual([(z["item"], z["soll"], z["verbrauch"], z["fehlt"]) for z in raid["zeilen"]], [(TRANK, 12, 9, 5)])
        for name, frist in (("", ""), ("X", "morgen"), ("X", "2026-13-40")):
            with self.assertRaises(ValueError):
                raidkorb.lege_an(self.con, name, frist, T)
        with self.assertRaises(ValueError):
            raidkorb.setze_zeile(self.con, 999, TRANK, 1)

    def test_fuer_den_raid_vorgesehenes_wird_nicht_verkauft_oder_verarbeitet(self):
        """Abnahme aus dem Review: Die Raidmenge wird aus den Verkaufsaktionen herausgerechnet."""
        vorher = {p["item"]: p for p in lager.lagerliste(self.con, self.k, T)[1]}
        self.assertEqual((vorher[ELIXIR]["menge"], vorher[ERZ]["menge"]), (16, 77))
        r = raidkorb.lege_an(self.con, "Onyxia", self.frist, T)
        raidkorb.setze_zeile(self.con, r, ELIXIR, 6)                 # 6 von 16 fuer den Raid: 10 bleiben frei
        raidkorb.setze_zeile(self.con, r, TRANK, 10)                 # mehr als da ist: nichts bleibt frei
        raidkorb.setze_zeile(self.con, r, ERZ, 70)                   # auch Material laesst sich vorsehen
        markt, posten = lager.lagerliste(self.con, self.k, T)
        je = {p["item"]: p for p in posten}
        self.assertEqual((je[ELIXIR]["menge"], je[ELIXIR]["gesamt"], je[ELIXIR]["raid"], je[ELIXIR]["markierung"]), (10, 16, 6, None))
        self.assertEqual((je[TRANK]["raid"], je[TRANK]["markierung"]), (7, "reserviert"))
        self.assertLessEqual(je[ELIXIR].get("einstell_menge") or 0, 10)
        frei = lager.freier_bestand(self.con)
        self.assertEqual((frei[ELIXIR]["menge"], frei[ERZ]["menge"], TRANK in frei), (10, 7, False))
        b = besuch.bewerte(self.con, self.k, T, posten, markt)
        for c in b["charaktere"]:
            for x in c["einstellungen"] + c["wartet"]:
                self.assertNotEqual(x["item"], TRANK)
                if x["item"] == ELIXIR:
                    self.assertLessEqual(x["menge"], 10)
        akt = lager.aktionen(posten, lager.herstellen(self.con, self.k, markt), 3)
        self.assertNotIn(TRANK, [a["daten"].get("item") for a in akt])
        # Zusammen mit einer Festlegung von Hand: beides zaehlt.
        karten.speichere_markierung(self.con, ELIXIR, "reserviert", T, "4")
        self.assertEqual(lager.freier_bestand(self.con)[ELIXIR]["menge"], 6)
        # Nach dem Abschliessen ist alles wieder frei.
        self.assertTrue(raidkorb.schliesse(self.con, r, T + 100))
        self.assertFalse(raidkorb.schliesse(self.con, r, T + 200))
        frei = lager.freier_bestand(self.con)
        self.assertEqual((frei[ELIXIR]["menge"], frei[TRANK]["menge"], frei[ERZ]["menge"]), (12, 7, 77))

    def test_vier_wege_fuer_die_fehlmenge(self):
        with self.con:                                                # das Rezept kennt nur die Liste aller Berufe: Vorschau
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit) VALUES (17570,'alchemy','Greater Stoneshield Potion',?,1,280,1)", (TRANK,))
            self.con.executemany("INSERT INTO rezept_alle_zutat VALUES (17570,?,?)", [("i:10620", 3), ("i:8925", 1)])
        r = raidkorb.lege_an(self.con, "Onyxia", self.frist, T)
        raidkorb.setze_zeile(self.con, r, TRANK, 10)
        m = self.markt.zeile(TRANK)
        w = self.stand()[0]["zeilen"][0]["wege"]
        # Ohne Pruefung: Schaetzung zum Mindestpreis der Preisdatei.
        self.assertEqual((w["kaufen"]["menge"], w["kaufen"]["kupfer"], w["kaufen"]["geschaetzt"], w["kaufen"]["geprueft"]), (3, 3 * m["min"], 3, None))
        self.assertEqual((w["herstellen"], w["teil"], w["guenstigster"], w["kosten"]), (None, None, "kaufen", 3 * m["min"]))
        self.assertEqual((w["vorschau"]["rezept"], w["vorschau"]["beruf"], w["vorschau"]["herstellungen"]), ("Greater Stoneshield Potion", "alchemy", 3))
        self.assertAlmostEqual(w["beobachten"]["tage"], 5, delta=1)
        self.assertAlmostEqual(w["beobachten"]["ueber_normal"], m["min"] / m["N"] - 1)
        # Mit Pruefung: echte Preisstufen; die Teilmenge nimmt nur, was hoechstens der Normalpreis kostet.
        self.scan(TRANK, [(m["N"] - 100, 1, 0), (m["N"] + 5000, 1, 0), (m["N"] + 9000, 5, 0), (10, 9, 1)])
        w = self.stand()[0]["zeilen"][0]["wege"]
        self.assertEqual((w["kaufen"]["menge"], w["kaufen"]["kupfer"], w["kaufen"]["geschaetzt"]), (3, 3 * m["N"] + 13900, 0))
        self.assertEqual((w["teil"]["menge"], w["teil"]["kupfer"]), (1, m["N"] - 100))
        # Zu wenig im AH: Der Rest ist nicht zu haben, und der Raid nennt das Item.
        self.scan(TRANK, [(m["N"], 2, 0)], T + 30)
        raid = self.stand()[0]
        w = raid["zeilen"][0]["wege"]
        self.assertEqual((w["kaufen"]["menge"], w["kaufen"]["rest"], w["guenstigster"], raid["unbekannt"]), (2, 1, None, ["Greater Stoneshield Potion"]))

    def test_selbst_herstellen_als_weg(self):
        with self.con:                                                # Rob kann das Erz schmelzen; Barren stehen auf dem Zettel
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium','i:12359',1,1)")
            self.con.execute("INSERT INTO rezept_zutat VALUES (16153,?,1)", (ERZ,))
        r = raidkorb.lege_an(self.con, "Schmied", "", T)
        raidkorb.setze_zeile(self.con, r, "i:12359", 10)
        z = self.stand()[0]["zeilen"][0]
        h = z["wege"]["herstellen"]
        self.assertEqual((z["fehlt"], h["rezept"], h["herstellungen"], h["zukauf"], h["unbekannt"]), (10, "Smelt Thorium", 10, 0, []))
        self.assertEqual(h["kupfer"], lager.bester_direkterloes(self.markt.zeile(ERZ), 10)[0])       # kostet, was das Erz direkt gebracht haette
        self.assertEqual(z["wege"]["guenstigster"], "herstellen" if h["kupfer"] < z["wege"]["kaufen"]["kupfer"] else "kaufen")
        self.assertIsNone(self.stand()[0]["tage"])                                                   # ohne Frist

    def test_zwei_raids_teilen_den_bestand_nach_frist(self):
        spaet = raidkorb.lege_an(self.con, "Später", time.strftime("%Y-%m-%d", time.localtime(T + 9 * 86400)), T)
        frueh = raidkorb.lege_an(self.con, "Früher", self.frist, T)
        raidkorb.setze_zeile(self.con, spaet, TRANK, 5)
        raidkorb.setze_zeile(self.con, frueh, TRANK, 5)
        raids = self.stand()
        self.assertEqual([(x["name"], x["zeilen"][0]["gedeckt"], x["zeilen"][0]["fehlt"]) for x in raids], [("Früher", 5, 0), ("Später", 2, 3)])
        self.assertEqual(lager.raid_bedarf(self.con)[TRANK], 10)

    def test_raidkasse_abschliessen_und_kopie(self):
        gold = sum(k for k, _ in besuch.gold_je_charakter(self.con).values())
        self.assertEqual(raidkorb.raidkasse(self.con, self.k, self.markt, T)["kupfer"], 0)
        r = raidkorb.lege_an(self.con, "Onyxia", self.frist, T)
        raidkorb.setze_zeile(self.con, r, TRANK, 10)
        kasse = raidkorb.raidkasse(self.con, self.k, self.markt, T)
        self.assertEqual((kasse["kupfer"], kasse["geschaetzt"], kasse["raids"]), (3 * self.markt.zeile(TRANK)["min"], True, 1))
        html = versorgungseiten.seite_versorgung(self.con, self.k, T, "tok", "raidzettel", {})
        self.assertIn(karten.geld(gold - kasse["kupfer"]), html)                                    # erst der Rest ist frei
        self.assertIn("Die Raidkasse ist kein Handelskapital", html)                                 # seit D-1 Versorgung › Raidzettel
        kapital = lagerseiten.seite_lager(self.con, self.k, T, "tok", "kapital", {})                 # seit D-1 Lager › Kapital (Kurzinfo)
        self.assertIn("Für 1 offene Raids sind noch %s zu beschaffen (teils geschätzt); das ist kein Handelskapital" % karten.geld(kasse["kupfer"]), kapital)
        self.assertIn("Danach bleiben %s." % karten.geld(gold - kasse["kupfer"]), kapital)
        # Was fuer den Korb gekauft wurde, ist messbar; es ist kein Handelsposten.
        with self.con:
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                             "VALUES ('PvP','kauf',?,1,2500,'Haendler','Tom Eiche',?,'Auction',3,?)", (TRANK, T + 30, T + 30))
        z = self.stand()[0]["zeilen"][0]
        self.assertEqual((z["gekauft"], z["gekauft_kupfer"]), (3, 7500))
        pos = {p["item"]: p for p in positionen.liste(self.con, self.k, T + 60)}
        self.assertIn("Für einen Raid vorgesehen", pos[TRANK]["text"])
        # Nach dem Raid: Verbrauch eintragen, abschliessen, als naechsten Raid kopieren.
        raidkorb.setze_zeile(self.con, r, TRANK, 10, 8)
        raidkorb.schliesse(self.con, r, T + 100)
        neu = raidkorb.lege_an(self.con, "Onyxia 2", "", T + 200, vorlage=r)
        raids = raidkorb.stand(self.con, self.k, self.markt, T + 300)
        self.assertEqual([(x["id"], x["erledigt"] is None, x["zeilen"][0]["soll"]) for x in raids], [(neu, True, 8), (r, False, 10)])
        self.assertEqual(lager.raid_bedarf(self.con), {TRANK: 8})

    def test_item_finden(self):
        self.assertEqual(raidkorb.finde_item(self.con, "greater stoneshield potion"), (TRANK, "Greater Stoneshield Potion"))
        self.assertEqual(raidkorb.finde_item(self.con, "i:13455")[0], TRANK)
        self.assertEqual(raidkorb.finde_item(self.con, "Savory Turtle")[1], "Savory Turtle Stew")       # eindeutiger Teil des Namens
        with self.assertRaises(ValueError) as c:
            raidkorb.finde_item(self.con, "Potion")
        self.assertIn("Mehrere Items passen", str(c.exception))
        for kaputt in ("", "gibtesnichtxyz", "100%_"):
            with self.assertRaises(ValueError):
                raidkorb.finde_item(self.con, kaputt)

    def test_seite_und_eingaben(self):
        html = versorgungseiten.seite_versorgung(self.con, self.k, T, "tok", "raidzettel", {})
        self.assertIn("Neuer Raid", html)
        srv = server.starte(self.k, port=0)
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]

            def sende(pfad, **felder):
                return urllib.request.urlopen(urllib.request.Request(basis + pfad, data=urllib.parse.urlencode(felder).encode(), method="POST"), timeout=10).read().decode("utf8")
            self.assertEqual(urllib.request.urlopen(basis + "/raidkorb", timeout=10).status, 200)
            with self.assertRaises(urllib.error.HTTPError):
                sende("/raid", token="falsch", name="X", frist="")
            self.assertIn("Nicht gespeichert", sende("/raid", token=srv.token, name="", frist=""))
            self.assertIn("Raid angelegt", sende("/raid", token=srv.token, name="Onyxia <b>", frist=self.frist))
            antwort = sende("/raid_zeile", token=srv.token, raid="1", name="Greater Stoneshield Potion", soll="10")
            self.assertIn("Zeile gespeichert: Greater Stoneshield Potion", antwort)
            for teil in ("Onyxia &lt;b&gt;", "Vier Wege für 3 × Greater Stoneshield Potion", "Jetzt fertig kaufen", "Teilmenge absichern", "Bis zur Frist beobachten",
                         "heute am günstigsten", "+ Elixir of Greater Strength (16)"):
                self.assertIn(teil, antwort, teil)
            self.assertNotIn("<b>", antwort.split("<h2>")[1].split("</h2>")[0].replace("<span", ""))
            self.assertNotRegex(antwort, r"(src|href|action)=[\"']?(https?:)?//")
            self.assertIn("Mehrere Items passen", sende("/raid_zeile", token=srv.token, raid="1", name="Potion", soll="1"))
            self.assertIn("Nicht gespeichert", sende("/raid_zeile", token=srv.token, raid="1", item=TRANK, soll="viele"))
            sende("/raid_zeile", token=srv.token, raid="1", item=TRANK, soll="10", verbrauch="8")       # Verbrauch nach dem Raid
            sende("/raid_zeile", token=srv.token, raid="1", item=ELIXIR, soll="16")                     # Klick auf einen Vorschlag
            self.assertEqual([tuple(z) for z in self.con.execute("SELECT item, menge, verbraucht FROM liste_zeile WHERE geloescht IS NULL ORDER BY item")],
                             [(TRANK, 10, 8), (ELIXIR, 16, 0)])
            antwort = sende("/raid_ende", token=srv.token, raid="1", kopie="1")
            self.assertIn("Raid abgeschlossen", antwort)
            self.assertEqual([tuple(z) for z in self.con.execute("SELECT r.name, z.item, z.menge FROM liste r JOIN liste_zeile z ON z.liste_id=r.id "
                                                                 "WHERE r.erledigt IS NULL AND r.art='wagen' AND z.geloescht IS NULL ORDER BY z.item")],
                             [("Onyxia <b> (nächster)", TRANK, 8), ("Onyxia <b> (nächster)", ELIXIR, 16)])
            self.assertIn("Nicht abgeschlossen", sende("/raid_ende", token=srv.token, raid="1", kopie="0"))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
