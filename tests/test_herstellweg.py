"""S10 "Kaufliste: selbst herstellbare Ware nicht blind kaufen" (doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md 6f):
ein Vergleich (auswertung\\herstellweg.py) fuer Einkaufszettel, Engine und Kaufliste.

Belegt: der Bandage-Fall (herstellen billiger: das Produkt wird Aufgabe "herstellen", die FEHLENDEN Zutaten stehen auf dem Zettel und
in der Kaufliste mit "für n × Produkt"); fertig billiger (Kaufzeile bleibt, Grund "fertig billiger als herstellen (x gegen y)");
Zutaten teils im Lager (gekauft wird nur der Rest, die eigenen zaehlen mit dem entgangenen Erloes); Rezept kann kein eigener Charakter
(kaufen wie bisher, kein Vergleich); Weg von Hand gilt; Schwelle gegen Hin-und-her-Kippen und Wert der Herstellzeit; beide Sprachen.

Testmarkt wie tests\\test_vorratskauf.py; im Lager: 104 Runecloth, 17 Heavy Runecloth Bandage. Rezept 18630: 2 Runecloth -> 1 Bandage.
"""

import unittest
from unittest import mock

from handel import sprache
from handel.auswertung import empfehlungen, herstellweg, lager, versorgung, vorratskauf
from handel.grobexport import kaufliste
from tests import test_vorratskauf as tv
from tests.test_sprache_export import DEUTSCH

BANDAGE, STOFF = 14530, 14047
REZEPT = 18630
KATALOG = """
[[profil]]
kennung = "raid"
rang = 1
einheit = "Abend"
einheiten_je_woche = 2

[[item]]
name = "Heavy Runecloth Bandage"
platz = "Heilung"
herkunft = "%s"
mindest = 20
ziel = %d
hoechst = 80
"""


class Basis(unittest.TestCase):
    """Die Grundlage aus test_vorratskauf.Zettel (ohne deren Tests zu erben) mit Bandage-Katalog und Rezept."""
    herkunft, ziel = "herstellen", 40
    tearDown, verlauf, zettel, posten, warten = (tv.Zettel.tearDown, tv.Zettel.verlauf, tv.Zettel.zettel, tv.Zettel.posten, tv.Zettel.warten)

    def setUp(self):
        tv.Zettel.setUp(self)
        (self.ordner / "versorgung.toml").write_text(KATALOG % (self.herkunft, self.ziel), encoding="utf8")
        with self.con:
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit) VALUES (?,?,?,?,1,290,?)",
                             (REZEPT, "first-aid", "Heavy Runecloth Bandage", "i:%d" % BANDAGE, tv.T))
            self.con.execute("INSERT INTO rezept_alle_zutat VALUES (?,?,2)", (REZEPT, "i:%d" % STOFF))
        self.kann()

    def kann(self):
        with self.con:
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (REZEPT, "Tom--00B1C2D3", tv.T))

    def preis(self, item, p, buch=None):
        """Heute p je Stueck, Verlauf um p herum (Preislage normal, kein Horten), Orderbuch buch (sonst 300 Stueck zu p). Ein frueherer
        Verlauf des Items wird vorher entfernt."""
        with self.con:
            self.con.execute("DELETE FROM oeff_preis WHERE item_id=?", (item,))
            self.con.execute("DELETE FROM oeff_buch_zeile WHERE buch_id IN (SELECT id FROM oeff_buch WHERE item_id=?)", (item,))
            self.con.execute("DELETE FROM oeff_buch WHERE item_id=?", (item,))
        self.verlauf(item, p, buch=buch or [(p, 300)], preise=(p - 50, p + 50))

    def zutat_wert(self, n):
        return lager.bester_direkterloes(self.markt.zeile("i:%d" % STOFF), n)[0]

    def kaufliste(self, z):
        return {x["name"]: x for x in kaufliste.baue(self.con, self.k, tv.JETZT, markt=self.markt, engine={}, zettel=z).get("zeilen", [])}


class Bandage(Basis):
    def test_herstellen_billiger_produkt_wird_aufgabe(self):
        self.preis(BANDAGE, 1100)
        z = self.zettel()
        # 17 im Lager, Ziel 40: 23 Stueck. Fertig 23 x 11 s gegen 46 Runecloth aus dem Lager (entgangener Erloes): herstellen.
        self.assertNotIn("Heavy Runecloth Bandage", self.posten(z))
        h = {x["name"]: x for x in z["herstellen"]}["Heavy Runecloth Bandage"]
        self.assertEqual((h["menge"], h["herstellungen"], h["kosten_fertig"], h["kosten_herstellen"]), (23, 23, 23 * 1100, self.zutat_wert(46)))
        self.assertEqual([(x["item"], x["bedarf"], x["eigen"], x["fehlt"]) for x in h["zutaten"]], [("i:%d" % STOFF, 46, 46, 0)])
        self.assertIn("23 × Heavy Runecloth Bandage herstellen (aus dem Lager 46 Runecloth): herstellen billiger als fertig", h["grund"])
        self.assertEqual(h["kurz"], "Mindestbestand, selbst herstellen")
        self.assertNotIn("Runecloth", self.posten(z))                   # alles aus dem Lager: nichts zu kaufen
        # Die Engine macht daraus eine Aufgabe "herstellen"; der Stoff aus dem Lager geht dem Rohverkauf vor (_zutaten).
        s = versorgung.stand(self.con, self.k, tv.JETZT, self.markt)
        rr = [r for r in empfehlungen._aus_versorgung(self.con, self.k, tv.JETZT, s, z) if r["item"] == "i:%d" % BANDAGE and r["aktion"] != "behalten"]
        self.assertEqual([(r["aktion"], r["menge"], r["topf"], r["_zutaten"]) for r in rr], [("herstellen", 23, "versorgung", [("i:%d" % STOFF, 46)])])
        # In der Kaufliste steht die Bandage nicht mehr.
        self.assertNotIn("Heavy Runecloth Bandage", self.kaufliste(z))

    def test_zutaten_teils_im_lager_rest_in_der_kaufliste(self):
        (self.ordner / "versorgung.toml").write_text(KATALOG.replace("hoechst = 80", "hoechst = 120") % ("herstellen", 80), encoding="utf8")
        self.preis(BANDAGE, 1100)
        self.preis(STOFF, 480, buch=[(480, 10), (500, 500)])
        z = self.zettel()
        # Ziel 80, 17 da: 63 Stueck = 126 Runecloth; 104 aus dem Lager, 22 kaufen (10 zu 4,80 s, 12 zu 5 s).
        h = z["herstellen"][0]
        self.assertEqual([(x["eigen"], x["fehlt"], x["kupfer"]) for x in h["zutaten"]], [(104, 22, 10 * 480 + 12 * 500)])
        self.assertEqual(h["kosten_herstellen"], self.zutat_wert(104) + 10 * 480 + 12 * 500)
        p = self.posten(z)["Runecloth"]
        self.assertEqual((p["menge"], p["kosten"], p["grenze"], p["regel"], p["fuer"]), (22, 10 * 480 + 12 * 500, 500, "mindest", [[63, "Heavy Runecloth Bandage"]]))
        self.assertIn("22 Stück kaufen für 63 × Heavy Runecloth Bandage", p["grund"])
        self.assertEqual(p["kurz"], "Zutat für Heavy Runecloth Bandage")
        self.assertIn(p, z["posten"])
        self.assertEqual(z["summe"]["kosten"], sum(x["kosten"] or 0 for x in z["posten"]))
        kl = self.kaufliste(z)
        self.assertNotIn("Heavy Runecloth Bandage", kl)
        self.assertEqual((kl["Runecloth"]["bedarf"], kl["Runecloth"]["warum"]), (22, "für 63 × Heavy Runecloth Bandage"))
        # Die Engine kauft die Zutat ueber den Zettel (Quelle versorgung) mit Grenze und Einsatz.
        s = versorgung.stand(self.con, self.k, tv.JETZT, self.markt)
        r = [r for r in empfehlungen._aus_versorgung(self.con, self.k, tv.JETZT, s, z) if r["item"] == "i:%d" % STOFF][0]
        self.assertEqual((r["aktion"], r["menge"], r["grenze"], r["einsatz"], r["warum"]), ("kaufen", 22, 500, 10 * 480 + 12 * 500, [p["grund"]]))

    def test_fertig_billiger_bleibt_kaufzeile_mit_grund(self):
        self.preis(BANDAGE, 500)
        z = self.zettel()
        self.assertEqual(z["herstellen"], [])
        p = self.posten(z)["Heavy Runecloth Bandage"]
        grund = "fertig billiger als herstellen (%s gegen %s)" % (herstellweg._geld(23 * 500), herstellweg._geld(self.zutat_wert(46)))
        self.assertIn(grund, p["grund"])
        self.assertEqual(p["kurz"], "Mindestbestand, fertig billiger")
        self.assertEqual(p["vergleich"], dict(weg="kaufen", fertig=23 * 500, herstellen=self.zutat_wert(46), grund=grund))
        self.assertEqual(self.kaufliste(z)["Heavy Runecloth Bandage"]["warum"], grund)

    def test_schwelle_und_herstellzeit(self):
        # Fertig knapp billiger als herstellen: der Ausgangsweg des Katalogs (herstellen) bleibt, solange der Unterschied unter 5 % / 50 s liegt.
        wert = self.zutat_wert(46)
        preis = (wert - 2000) // 23 + 1                                    # fertig etwa 20 s billiger
        self.preis(BANDAGE, preis)
        z = self.zettel()
        self.assertEqual([x["name"] for x in z["herstellen"]], ["Heavy Runecloth Bandage"])
        self.assertIn("fertig spart zu wenig", z["herstellen"][0]["grund"])
        # Ohne Schwelle kippt es zum Kaufen
        self.k.werte["herstellen_oder_kaufen"] = dict(wechsel_anteil=0, wechsel_kupfer=0, herstellzeit_kupfer=0)
        z = self.zettel()
        self.assertEqual(z["herstellen"], [])
        self.assertIn("fertig billiger als herstellen", self.posten(z)["Heavy Runecloth Bandage"]["grund"])

    def test_herstellzeit_zaehlt_mit(self):
        self.preis(BANDAGE, 1100)
        self.k.werte["herstellen_oder_kaufen"] = dict(wechsel_anteil=0.05, wechsel_kupfer=5000, herstellzeit_kupfer=1000)
        z = self.zettel()
        # 23 Herstellungen x 10 s Zeit: herstellen wird teurer als fertig (23 x 11 s)
        self.assertEqual(z["herstellen"], [])
        p = self.posten(z)["Heavy Runecloth Bandage"]
        self.assertEqual(p["vergleich"]["herstellen"], self.zutat_wert(46) + 23 * 1000)

    def test_weg_von_hand_gilt(self):
        self.preis(BANDAGE, 1100)
        with mock.patch.object(vorratskauf, "_hand_wege", return_value={"i:%d" % BANDAGE: "kaufen"}):
            z = self.zettel()
        self.assertEqual(z["herstellen"], [])
        p = self.posten(z)["Heavy Runecloth Bandage"]
        self.assertIn("Weg von Hand: kaufen", p["grund"])
        self.preis(BANDAGE, 500)                    # fertig viel billiger, aber von Hand: herstellen
        with mock.patch.object(vorratskauf, "_hand_wege", return_value={"i:%d" % BANDAGE: "herstellen"}):
            z = self.zettel()
        self.assertEqual([(x["name"], x["menge"]) for x in z["herstellen"]], [("Heavy Runecloth Bandage", 23)])
        self.assertIn("Weg von Hand: herstellen", z["herstellen"][0]["grund"])

    def test_englisch(self):
        self.preis(BANDAGE, 1100)
        (self.ordner / "versorgung.toml").write_text(KATALOG.replace("hoechst = 80", "hoechst = 120") % ("herstellen", 80), encoding="utf8")
        self.preis(STOFF, 480, buch=[(480, 500)])
        with sprache.mit_sprache("en"):
            z = self.zettel()
            kl = self.kaufliste(z)
        h, p = z["herstellen"][0], self.posten(z)["Runecloth"]
        self.assertIn("Craft 63 × Heavy Runecloth Bandage (from stock 104 Runecloth; buy 22 Runecloth): crafting cheaper than ready-made", h["grund"])
        self.assertEqual((h["kurz"], p["kurz"], kl["Runecloth"]["warum"]), ("minimum stock, craft yourself", "reagent for Heavy Runecloth Bandage",
                                                                             "for 63 × Heavy Runecloth Bandage"))
        for text in (h["grund"], h["kurz"], p["grund"], p["kurz"], kl["Runecloth"]["warum"]):
            self.assertIsNone(DEUTSCH.search(text.replace("Runecloth", "")), text)
        self.preis(BANDAGE, 500)
        with sprache.mit_sprache("en"):
            z = self.zettel()
            kl = self.kaufliste(z)
        self.assertTrue(kl["Heavy Runecloth Bandage"]["warum"].startswith("ready-made cheaper than crafting ("))
        self.assertIsNone(DEUTSCH.search(self.posten(z)["Heavy Runecloth Bandage"]["grund"]))

    def test_gleiche_daten_gleicher_zettel(self):
        self.preis(BANDAGE, 1100)
        self.assertEqual(self.zettel(), self.zettel())


class Wagen(Basis):
    """Derselbe Vergleich fuer Listen der Engine (Wagen, Handlisten, fremde Vorlagen; empfehlungen._eigenbedarf)."""

    def zeilen(self, **felder):
        from handel.auswertung import listen
        w = listen.lege_liste_an(self.con, "wagen", "Charge", tv.T, besitzer="account", zweck="frei")
        listen.setze_zeile(self.con, w, "i:%d" % BANDAGE, tv.T, menge=70, **felder)
        rr = empfehlungen._aus_listen(self.con, self.k, tv.JETZT, self.markt)[0]
        return {(r["aktion"], r["item"]): r for r in rr}

    def test_wagen_herstellen_mit_zutaten(self):
        self.preis(BANDAGE, 1300)
        self.preis(STOFF, 480, buch=[(480, 500)])
        je = self.zeilen()
        self.assertNotIn(("kaufen", "i:%d" % BANDAGE), je)
        h = je[("herstellen", "i:%d" % BANDAGE)]
        n = h["menge"]
        self.assertGreater(n, 52)
        self.assertEqual(h["_zutaten"], [("i:%d" % STOFF, 104)])
        self.assertIn("herstellen billiger als fertig", h["warum"][-1])
        k = je[("kaufen", "i:%d" % STOFF)]
        self.assertEqual((k["menge"], k["grenze"], k["einsatz"], k["kurz"]), (2 * n - 104, 480, (2 * n - 104) * 480, "Zutat für Heavy Runecloth Bandage"))
        self.assertIn("für %d × Heavy Runecloth Bandage" % n, k["grund"])

    def test_wagen_weg_von_hand(self):
        self.preis(BANDAGE, 1300)
        je = self.zeilen(weg="kaufen")
        self.assertNotIn(("herstellen", "i:%d" % BANDAGE), je)
        self.assertIn(("kaufen", "i:%d" % BANDAGE), je)
        self.assertNotIn(("kaufen", "i:%d" % STOFF), je)


class RezeptUnbekannt(Basis):
    def kann(self):
        pass                                                              # kein eigener Charakter kann das Rezept

    def test_kaufen_wie_bisher(self):
        self.preis(BANDAGE, 1100)
        z = self.zettel()
        p = self.posten(z)["Heavy Runecloth Bandage"]
        self.assertEqual((z["herstellen"], p["menge"], p["kosten"]), ([], 23, 23 * 1100))
        self.assertNotIn("herstellen", p["grund"])
        self.assertNotIn("vergleich", p)
        v = herstellweg.vergleiche(self.con, self.k, self.markt, "i:%d" % BANDAGE, 23, tv.JETZT, basis="herstellen")
        self.assertEqual((v["weg"], v["verglichen"], v["grund"]), ("kaufen", False, ""))


class AusgangKaufen(Basis):
    herkunft = "ah"

    def test_wechsel_nur_ab_schwelle(self):
        # Ausgangsweg kaufen: herstellen gilt erst, wenn es um mindestens 5 % und 50 s billiger ist.
        wert = self.zutat_wert(46)
        preis = (wert + 2000) // 23                                       # herstellen etwa 20 s billiger: zu wenig
        self.preis(BANDAGE, preis)
        z = self.zettel()
        self.assertEqual(z["herstellen"], [])
        self.assertIn("herstellen spart zu wenig", self.posten(z)["Heavy Runecloth Bandage"]["grund"])
        self.preis(BANDAGE, 1300)                  # herstellen deutlich billiger (mehr als 50 s und 5 %): herstellen
        self.assertEqual([x["name"] for x in self.zettel()["herstellen"]], ["Heavy Runecloth Bandage"])


class GemeinsamesLager(Basis):
    """Brauchen zwei Herstell-Aufgaben dieselbe Zutat, nimmt jede nur, was die vorige noch frei laesst (feste Reihenfolge)."""

    def test_zweiter_vergleich_sieht_den_rest(self):
        self.preis(BANDAGE, 1300)
        self.preis(STOFF, 480, buch=[(480, 500)])
        verbraucht = {}
        a = herstellweg.vergleiche(self.con, self.k, self.markt, "i:%d" % BANDAGE, 30, tv.JETZT, verbraucht=verbraucht)
        b = herstellweg.vergleiche(self.con, self.k, self.markt, "i:%d" % BANDAGE, 30, tv.JETZT, verbraucht=verbraucht)
        self.assertEqual([(z["eigen"], z["fehlt"]) for z in a["zutaten"]], [(60, 0)])
        self.assertEqual([(z["eigen"], z["fehlt"]) for z in b["zutaten"]], [(44, 16)])        # 104 im Lager, 60 schon vergeben
        self.assertEqual(verbraucht, {"i:%d" % STOFF: 104})
        # Ohne gemeinsames Lager saehe jeder Vergleich alle 104
        c = herstellweg.vergleiche(self.con, self.k, self.markt, "i:%d" % BANDAGE, 30, tv.JETZT)
        self.assertEqual([(z["eigen"], z["fehlt"]) for z in c["zutaten"]], [(60, 0)])

    def test_kaufen_verbraucht_nichts(self):
        self.preis(BANDAGE, 1100)
        verbraucht = {}
        v = herstellweg.vergleiche(self.con, self.k, self.markt, "i:%d" % BANDAGE, 30, tv.JETZT, hand="kaufen", verbraucht=verbraucht)
        self.assertEqual((v["weg"], verbraucht), ("kaufen", {}))

    def test_zettel_gibt_verbrauch_an_die_listen_weiter(self):
        self.preis(BANDAGE, 1300)
        self.preis(STOFF, 480, buch=[(480, 500)])
        z = self.zettel()
        self.assertEqual(z["verbraucht"], {"i:%d" % STOFF: 46})               # 23 Bandagen aus dem Lager
        from handel.auswertung import listen
        w = listen.lege_liste_an(self.con, "wagen", "Charge", tv.T, besitzer="account", zweck="frei")
        listen.setze_zeile(self.con, w, "i:%d" % BANDAGE, tv.T, menge=70)
        rr = empfehlungen._aus_listen(self.con, self.k, tv.JETZT, self.markt, z["verbraucht"])[0]
        je = {(r["aktion"], r["item"]): r for r in rr}
        h = je[("herstellen", "i:%d" % BANDAGE)]
        self.assertEqual(h["_zutaten"], [("i:%d" % STOFF, 104 - 46)])             # der Rest nach dem Zettel
        self.assertEqual(je[("kaufen", "i:%d" % STOFF)]["menge"], 2 * h["menge"] - 58)
        self.assertEqual(z["verbraucht"], {"i:%d" % STOFF: 46})               # der Zettel selbst bleibt, wie er ist


class EngineZutat(Basis):
    """Zutaten einer Herstell-Aufgabe fallen nicht weg, wenn die Wirtschaftsengine ueber ihr Item entscheidet."""

    def roh(self, eigene=False):
        """Zeilen des Zettels: 63 Bandagen herstellen, 22 Runecloth kaufen. eigene=False: die Aufgabe nimmt keine Zutat aus dem Lager
        (wie die Soothing Spices des Heiltranks, die ganz gekauft werden); sonst traegt sie die 104 eigenen Runecloth."""
        (self.ordner / "versorgung.toml").write_text(KATALOG.replace("hoechst = 80", "hoechst = 120") % ("herstellen", 80), encoding="utf8")
        self.preis(BANDAGE, 1100)
        self.preis(STOFF, 480, buch=[(480, 500)])
        z = self.zettel()
        s = versorgung.stand(self.con, self.k, tv.JETZT, self.markt)
        rr = [r for r in empfehlungen._aus_versorgung(self.con, self.k, tv.JETZT, s, z) if r["aktion"] in ("kaufen", "herstellen")]
        for r in rr:
            if r["aktion"] == "herstellen" and not eigene:
                r["_zutaten"] = []
        return rr

    def test_aufgabe_weg_zutat_weg(self):
        # Nimmt die Aufgabe eigene Runecloth und entscheidet die Engine ueber Runecloth, faellt die Aufgabe weg (alte Regel) und mit ihr die Zutat
        roh = empfehlungen._engine_ersetzt(self.roh(eigene=True), {"i:%d" % STOFF: "Engine"})
        self.assertEqual(sorted((r["aktion"], bool(r.get("_ersetzt"))) for r in roh), [("herstellen", True), ("kaufen", True)])

    def engine_kauf(self, n):
        r = empfehlungen.neu("kaufen", "i:%d" % STOFF, "Runecloth", tv.JETZT, "engine", "handel", "%d Stück kaufen." % n, rang=empfehlungen.HANDEL,
                             menge=n, topf="handel", grenze=480, einsatz=n * 480, bestand=104)
        r["warum"] = ["Engine"]
        return r

    def test_zutat_bleibt_rest_ersetzt(self):
        roh = self.roh()
        satz = "Wirtschaftsengine entscheidet Kette: halten (k1)."
        roh = empfehlungen._engine_ersetzt(roh, {"i:%d" % STOFF: satz})
        r = [x for x in roh if x["item"] == "i:%d" % STOFF][0]
        self.assertNotIn("_ersetzt", r)
        self.assertEqual(r["menge"], 22)
        self.assertIn("Zutat einer Herstell-Aufgabe: bleibt, obwohl gilt: " + satz, r["warum"])
        # Eine gewoehnliche Vorratszeile desselben Items ersetzt die Engine weiter
        v = dict(r, _zutat_menge=None, warum=[])
        v.pop("_zutat_fuer")
        self.assertEqual(empfehlungen._engine_ersetzt([v], {"i:%d" % STOFF: satz})[0]["_ersetzt"], satz)

    def test_nur_der_zutatenteil_bleibt(self):
        r = self.roh()
        r = dict([x for x in r if x["item"] == "i:%d" % STOFF][0], warum=[])
        r.update(menge=40, _zutat_menge=22, einsatz=40 * 480)                  # 18 Stueck eigener Vorratsbedarf, 22 Zutat
        r = empfehlungen._engine_ersetzt([r], {"i:%d" % STOFF: "Engine"})[0]
        self.assertNotIn("_ersetzt", r)
        self.assertEqual((r["menge"], r["einsatz"], r["grund"], r["kurz"]),
                         (22, 22 * 480, "22 Stück kaufen für 63 × Heavy Runecloth Bandage.", "Zutat für Heavy Runecloth Bandage"))

    def test_nicht_doppelt_gekauft(self):
        roh = empfehlungen._engine_ersetzt(self.roh(), {"i:%d" % STOFF: "Engine"}) + [self.engine_kauf(30)]
        liste, verdraengt, _ = empfehlungen.ordne(roh, self.k, tv.JETZT)
        kauf = [r for r in liste if r["item"] == "i:%d" % STOFF and r["aktion"] == "kaufen"]
        self.assertEqual(len(kauf), 1)
        self.assertEqual(kauf[0]["menge"], 30)                                 # die groessere Menge, nicht 22 + 30
        self.assertTrue(any(v["item"] == "i:%d" % STOFF and "Eine Kaufzeile je Item" in v["verdraengt_durch"] for v in verdraengt))
        self.assertIn("herstellen", [r["aktion"] for r in liste if r["item"] == "i:%d" % BANDAGE])


class Seite(Basis):
    def test_tabelle_herstellen(self):
        from handel import geld
        from handel.fenster import versorgungseiten
        self.preis(BANDAGE, 1100)
        z = self.zettel()
        s = versorgung.stand(self.con, self.k, tv.JETZT, self.markt)
        html = str(versorgungseiten._tabelle_herstellen(self.k, z, s, {}))
        for text in ("Produkt", "Menge", "Kosten", "gegen fertig kaufen", "Heavy Runecloth Bandage", "46 Runecloth"):
            self.assertIn(text, html)
        h = z["herstellen"][0]
        for kupfer in (h["kosten_herstellen"], h["kosten_fertig"]):
            self.assertIn(geld.text(kupfer, "genau"), html)
        self.assertEqual(versorgungseiten._tabelle_herstellen(self.k, dict(z, herstellen=[]), s, {}), "")

    def test_reiter_einkauf_zeigt_herstellen(self):
        from handel.fenster import versorgungseiten
        self.preis(BANDAGE, 1100)
        html = str(versorgungseiten._reiter_einkauf(self.con, self.k, tv.JETZT, {}, {}))
        self.assertIn("<h2>Herstellen</h2>", html)


class Vergleich(Basis):
    def test_vergleich_direkt(self):
        self.preis(BANDAGE, 1100)
        v = herstellweg.vergleiche(self.con, self.k, self.markt, "i:%d" % BANDAGE, 30, tv.JETZT, basis="kaufen")
        self.assertEqual((v["weg"], v["fertig"], v["herstellen"], v["herstellungen"], v["verglichen"]), ("herstellen", 33000, self.zutat_wert(60), 30, True))
        self.assertEqual(v["kurz"], "herstellen billiger")
        v = herstellweg.vergleiche(self.con, self.k, self.markt, "i:%d" % BANDAGE, 30, tv.JETZT, basis="kaufen", hand="kaufen")
        self.assertEqual((v["weg"], v["hand"]), ("kaufen", True))
        self.assertEqual(herstellweg.werte(self.k), dict(wechsel_anteil=0.05, wechsel_kupfer=5000, herstellzeit_kupfer=0))


if __name__ == "__main__":
    unittest.main()
