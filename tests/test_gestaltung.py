"""Gestaltung (Plan, Abschnitt 12): gemeinsame Zustandssprache, Bereiche, Karte mit grosser Zahl, drei Diagramme, Icons."""

import re
import unittest
import urllib.error
import urllib.request

from handel import icons
from handel.auswertung import chargen, lager, marktdaten
from handel.fenster import karten, lagerseiten, marktansicht, produktionseiten, seiten, server
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300
HELM, HELM_REZEPT = "i:12633", 16724             # Whitesoul Helm: fuenf Verkaeufe, alle vor dem ersten Stundenstand
PNG = icons.png(1, 1, bytes([10, 20, 30, 255]))


class GestaltungTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("gestalt")
        hilfe.einlesen(cls.con, cls.k, T)
        with cls.con:
            cls.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium','i:12359',1,1)")
            cls.con.execute("INSERT INTO rezept_zutat VALUES (16153,'i:10620',1)")
            cls.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (?,'Blacksmithing','Whitesoul Helm',?,1,1)", (HELM_REZEPT, HELM))
            cls.con.executemany("INSERT INTO rezept_zutat VALUES (?,?,?)", [(HELM_REZEPT, "i:12359", 20), ("i:12655", 4) and (HELM_REZEPT, "i:12655", 4)])
        cls.markt = lager.Markt(cls.con, cls.k)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    # ---- G1: gemeinsame Sprache ----
    def test_zustaende_haben_wort_farbe_und_zeichen(self):
        self.assertEqual(set(seiten.ZUSTAND), {"bereit", "eingestellt", "pruefen", "scan_alt", "unter_grenze", "reserviert", "variante", "haendler"})
        self.assertRegex(seiten.zustand("bereit"), r"^<span class='zustand gruen'>(✓ |<img class='sym g16' [^>]*>)Bereit</span>$")   # Bild aus dem Symbolsatz (S13), ohne Bild das Zeichen
        self.assertIn("Scan 12 min alt", seiten.zustand("scan_alt", 12))
        self.assertIn("zustand rot", seiten.zustand("unter_grenze"))
        self.assertIn("12 für Raid · 8 frei", seiten.posten_zustand(dict(aktion="ah", markierung=None, raid=12, reserviert=12, gesamt=20, menge=8)))
        self.assertIn("Preis prüfen", seiten.posten_zustand(dict(aktion="ah", markierung=None, scan=None, menge=5)))
        self.assertIn("Bereit", seiten.posten_zustand(dict(aktion="ah", markierung=None, scan=dict(zeit=1, zeilen=[]), menge=5)))
        self.assertIn("Unter Preisgrenze", seiten.posten_zustand(dict(aktion="halten", markierung=None, menge=5)))
        self.assertIn("Reserviert", seiten.posten_zustand(dict(aktion="ah", markierung="behalten", menge=5)))

    def test_addon_spricht_dieselben_woerter(self):
        # Fenster.lua entfiel mit Paket 5; mit ihm die Zustandswoerter "Bereit", "Unter Preisgrenze" und "Scan %d min alt" seiner
        # Einstellen-Liste. GROB (Am AH > Verkaufen: GrobAH.lua, Meldungen aus AHAktion.lua) spricht die uebrigen wie die Seite.
        ordner = hilfe.HIER.parent / "addon" / "RobsHandel"
        self.assertFalse((ordner / "Fenster.lua").exists())
        lua = "".join((ordner / n).read_text(encoding="utf8") for n in ("GrobAH.lua", "AHAktion.lua"))
        for schluessel in ("eingestellt", "pruefen", "variante"):
            wort = seiten.ZUSTAND[schluessel][0]
            self.assertIn('"%s' % wort.split(":")[0], lua, wort)

    # ---- G2 (seit UX1: Bereiche nach doku\UX-Redesign-Plan-2026-11-30.md, Abschnitt 3.1), alte Adressen ----
    def test_bereiche_und_alle_alten_adressen(self):
        self.assertEqual([b[1] for b in seiten.BEREICHE], ["Übersicht", "Handeln", "Lager", "Versorgung", "Listen", "Produktion", "Markt", "Kalender", "Aktivitäten",
                                                         "Analysen", "System"])
        html = lagerseiten.seite_lager(self.con, self.k, T, "tok", "bestand", {})
        leiste = html[html.index('<div class="bereiche">'):html.index("</nav>")]
        self.assertEqual(re.findall(r'<a class="(an)?" href="[^"]+">(\w+)</a>', leiste)[:4], [("", "Übersicht"), ("", "Handeln"), ("an", "Lager"), ("", "Versorgung")])
        self.assertEqual(re.findall(r'<a class="an" href="([^"]+)">', leiste), ["/lager"])                      # die alte Kennung "zeug" zeigt auf den Bereich Lager
        self.assertNotIn("unterleiste", leiste)                                                                   # ein Bereich, eine Seite: die Reiter stehen auf der Seite
        self.assertNotIn("/muster", seiten.rahmen("x", "", nav="jetzt").split("</nav>")[0])                    # Muster nur unter System
        self.assertIn('href="/muster">Muster</a>', seiten.rahmen("x", "", nav="status"))
        # Jede alte Seite hat ihren Platz: als eigene Adresse oder als Weiterleitung auf einen Reiter (UX3 bis UX6).
        adressen = [h for _, _, unter in seiten.BEREICHE for _, h, _ in unter] + sorted(seiten.ALT_ADRESSEN)
        self.assertEqual(sorted(set(seiten.ALT_NAV.values())), ["analysen", "handeln", "kalender", "lager", "markt", "produktion", "system", "versorgung"])
        for alt, neu in seiten.ALT_ADRESSEN.items():
            self.assertIn(neu.split("?")[0], [h for _, _, unter in seiten.BEREICHE for _, h, _ in unter], alt)
        for alt in ("/", "/besuch", "/zeug", "/herstellen", "/chargen", "/raidkorb", "/positionen", "/probe", "/markt", "/bilanz", "/termine", "/status", "/zeit",
                    "/empfehlungen", "/chancen", "/lagerhueter", "/versorgung", "/verbrauch", "/buffs", "/beschaffung", "/marktweit", "/woche", "/merkliste",
                    "/aktivitaeten", "/abschluss", "/historie", "/import"):
            self.assertIn(alt, adressen)                                                                          # jede alte Seite hat ihren Platz
        srv = server.starte(self.k, port=0)
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]
            for pfad in adressen + ["/markt?q=thorium", "/item?s=" + HELM, "/stand.json"]:
                self.assertEqual(urllib.request.urlopen(basis + pfad, timeout=60).status, 200, pfad)
            html = urllib.request.urlopen(basis + "/", timeout=20).read().decode("utf8")
            self.assertRegex(html, r'<a class="stand" href="/status"[^>]*>Preise [^<]+ alt<i class="punkt (gruen|gelb|rot)"></i></a>')
            # Bilder liefert der Server selbst aus, und nur Dateien, deren Name eine Zahl ist.
            (self.ordner / "icons").mkdir(exist_ok=True)
            (self.ordner / "icons" / "133111.png").write_bytes(PNG)
            r = urllib.request.urlopen(basis + "/icon/133111.png", timeout=20)
            self.assertEqual((r.headers["Content-Type"], r.read()), ("image/png", PNG))
            for pfad in ("/icon/999.png", "/icon/..%2Fhandel.sqlite", "/icon/abc.png", "/icon/1.png/../../handel.sqlite"):
                with self.assertRaises(urllib.error.HTTPError, msg=pfad) as c:
                    urllib.request.urlopen(basis + pfad, timeout=20)
                self.assertEqual(c.exception.code, 404, pfad)
        finally:
            srv.shutdown()
            srv.server_close()

    # ---- Icons und Platzhalter ----
    def test_bild_oder_platzhalter(self):
        self.assertEqual(seiten.icon(self.k, 4711, 3, "Whitesoul Helm"), "<div class='icon r3' title='kein Bild'>WH</div>")
        self.assertEqual(seiten.icon(self.k, None, None, "Thorium Ore", True), "<div class='icon r1 klein' title='kein Bild'>TO</div>")
        (self.ordner / "icons").mkdir(exist_ok=True)
        (self.ordner / "icons" / "4712.png").write_bytes(PNG)
        self.assertEqual(seiten.icon(self.k, 4712, 4, "X"), "<img class='icon r4' src='/icon/4712.png' alt=''>")
        self.assertIn("&lt;B&gt;", seiten.icon(self.k, None, 1, "<b>x <b>y").replace("&lt;&lt;", "&lt;B&gt;") + "&lt;B&gt;")
        # seit D-1: die alten Seiten Zeug, Markt und Chargen sind die Reiter Lager › Bestand, Markt › Suche und Produktion › Chargen
        for name, seite in (("jetzt", lambda: karten.seite_jetzt(self.con, self.k, T, "tok")),
                            ("lager", lambda: lagerseiten.seite_lager(self.con, self.k, T, "tok", "bestand", {})),
                            ("markt", lambda: marktansicht.seite_markt(self.con, self.k, T, "tok", "suche", {"q": ""})),
                            ("chargen", lambda: produktionseiten.seite_produktion(self.con, self.k, T, "tok", "chargen", {}))):
            html = seite()
            self.assertIn("class='icon", html, name)
            self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")                       # auch Bilder kommen nur von dieser Seite
        self.assertEqual(icons.png(2, 1, bytes(8))[:8], b"\x89PNG\r\n\x1a\n")

    # ---- G3: Rechnung je Empfehlung (seit D-1 ohne die alte Aktionskarte karten.karte) ----
    def test_karte_grosse_zahl_zwei_felder_rechnung(self):
        """Seit D-1 gibt es die Aktionskarte nicht mehr. Die Betraege und Saetze ihrer Rechnung stehen jetzt aufklappbar auf der Item-Seite
        (Rezepte: karten.rezept_warum, Lagerregel: karten.warum) und in der Liste Handeln. Weggefallen sind nur die Kartenform (grosse Zahl,
        zwei Felder) und die Saetze "Zu diesem Angebotspreis bleiben voraussichtlich" und "Zeitaufwand unbekannt"."""
        markt, posten = lager.lagerliste(self.con, self.k, T)
        rezepte = lager.herstellen(self.con, self.k, markt)
        schmelzen = [x for x in rezepte if x["zauber"] == 16153][0]
        ah = [p for p in posten if p["aktion"] == "ah"][0]
        haendler = [p for p in posten if p["aktion"] == "haendler"][0]
        v = karten.rezept_warum(schmelzen)
        for betrag in ("vorteil", "aufgegeben", "netto"):                                              # der Vorteil und beide Vergleichswerte
            self.assertIn(karten.geld(schmelzen[betrag]), v, betrag)
        erz = marktansicht.seite_item(self.con, self.k, T, "tok", "", {"s": "i:10620"})
        self.assertIn("Roh verkaufen oder verarbeiten", erz)
        self.assertIn(karten.geld(schmelzen["vorteil"]), erz)
        self.assertIn(v, erz)                                                                          # die Rechnung steht aufklappbar auf der Item-Seite
        h = marktansicht.seite_item(self.con, self.k, T, "tok", "", {"s": ah["item"]})
        self.assertIn("class='icon", h)
        for teil in (karten.geld(ah["gebuehr_einstellung"], "genau"), "Modellwert zum Normalpreis", "Sicherheit", "Regel 7"):
            self.assertIn(teil, h, teil)
        for seite in (karten.seite_jetzt(self.con, self.k, T, "tok"), marktansicht.seite_item(self.con, self.k, T, "tok", "", {"s": haendler["item"]})):
            self.assertIn(marktdaten.rechnen_geld(haendler["vorteil"]), seite)                        # der Vorteil des Haendlerpostens (Satz der Auswertung, alte Schreibweise)
        self.assertIn("<dt>Alternative</dt>", karten.seite_jetzt(self.con, self.k, T, "tok"))           # die Alternative steht in der Aufklappzeile

    # ---- G4: Diagramme ----
    def test_preisverlauf_zeigt_verkaeufe_vor_dem_ersten_stundenstand(self):
        html = marktansicht.seite_item(self.con, self.k, T, "tok", "", {"s": HELM})
        bild = html[html.index('<svg class="diagramm"'):]
        bild = bild[:bild.index("</svg>")]
        self.assertEqual(bild.count('<circle class="verkauf"'), 5)                                   # alle fuenf Verkaeufe als Punkte
        self.assertIn('<rect class="luecke"', bild)                                                  # die Zeit ohne Stundenstaende ist gekennzeichnet
        self.assertIn("keine Stundenstände vor", bild)
        self.assertRegex(bild, r"<title>verkauft zu [0-9.]+g \d\ds( \d\dc)? netto je Stück am \d\d\.\d\d\.")
        self.assertIn("class='icon", html.split("</h1>")[0])
        # Ohne eigene Geschaefte bleibt das Bild beim Zeitraum der Stundenstaende.
        ohne = seiten.diagramm([dict(zeit=T, da=True, min=100, akt=110)], 100)
        self.assertNotIn("luecke", ohne)

    def test_verkaufspunkt_fuehrt_zur_charge(self):
        con, k, ordner = hilfe.neue_db("punkt")
        try:
            preisdatei.verarbeite(con, k, hilfe.gelesen(hilfe.PREIS_2.read_bytes(), T), jetzt=T, pfad="a")
            tsm.verarbeite(con, k, hilfe.gelesen(hilfe.TSM_1.read_bytes(), T), jetzt=T, pfad="t")
            with con:
                con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (?,'Blacksmithing','Whitesoul Helm',?,1,1)", (HELM_REZEPT, HELM))
                con.execute("INSERT INTO rezept_zutat VALUES (?,?,?)", (HELM_REZEPT, "i:12359", 20))
            nr = chargen.lege_an(con, k, HELM_REZEPT, 1, T)
            with con:
                con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                            "VALUES ('PvP','verkauf',?,1,150000,'Kunde','Tom Eiche',?,'Auction',1,?)", (HELM, T + 900, T + 900))
            html = marktansicht.seite_item(con, k, T + 1000, "tok", "", {"s": HELM})
            self.assertEqual(html.count('<a href="/chargen#c%d"><circle class="verkauf"' % nr), 1)   # nur der zugeordnete Verkauf ist ein Link
            self.assertEqual(html.count('<circle class="verkauf"'), 6)
            seite = produktionseiten.seite_produktion(con, k, T + 1000, "tok", "chargen", {})
            # seit D-1: die Chargenliste ist Produktion › Chargen; seit S3 traegt dort jede Chargenzeile wieder die Kennung c<Nummer>,
            # das Sprungziel des Links /chargen#c<Nummer> (Item-Seite, Analysen).
            self.assertEqual(seite.count("id='c%d'" % nr), 1)
            self.assertIn("Abrechnung der Charge %d als Bild" % nr, seite)
            self.assertIn('aria-label="Abrechnung der Charge"', seite)
        finally:
            hilfe.raeume_auf(con, ordner)

    def test_angebot_je_preisstufe(self):
        zeilen = [(1000, 1, 0), (10000, 9, 0), (12000, 4, 1), (13000, 3, 2)]                          # eins billig, neun teuer, eigene, unklar
        html = seiten.angebot_balken(zeilen, 10)
        self.assertEqual(html.count("<rect x="), 4)
        self.assertEqual(html.count('class="bedarf"'), 2)                                            # die Fehlmenge reicht ueber zwei fremde Stufen
        self.assertIn("10 zu haben für zusammen <b>9g 10s</b>", html)                                # der Befund aus dem Review, auf einen Blick
        knapp = seiten.angebot_balken(zeilen, 20, abgeschnitten=True, anzahl=113)
        self.assertIn("10 Stück fehlen im Orderbuch", knapp)
        self.assertIn("Abgeschnitten: Gespeichert sind die 4 billigsten von 113 Preisstufen.", knapp)
        self.assertIn("Das Orderbuch ist leer.", seiten.angebot_balken([]))
        with self.con:
            c = self.con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit, abgeschnitten, anzahl) VALUES ('i:10620', ?, 'addon', ?, 1, 80)", (T, T))
            self.con.executemany("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,?,?,?,0)", [(c.lastrowid, i, 1600 + i, 5) for i in range(50)])
        seite = marktansicht.seite_item(self.con, self.k, T + 60, "tok", "", {"s": "i:10620"})
        self.assertIn("Deine Prüfung am AH", seite)                                                  # seit D-1 heisst der Abschnitt der Item-Seite so
        self.assertIn('aria-label="Angebot je Preisstufe"', seite)
        self.assertIn("50 billigsten von 80 Preisstufen", seite)

    def test_abrechnung_einer_charge_als_bild(self):
        c = dict(verkauft=1, stueck=2, einstand_bekannt=60000, erloes=150000, verlorene=8000, ueberschuss=150000 - 30000 - 8000, einstand_offen=[1], mehrdeutig=True)
        html = seiten.charge_balken(c)
        for teil in ("Erlös netto, verkauft", "− Einstand der verkauften Stück", "− verlorene Gebühren, geschätzt", "= Geldüberschuss", "15g 00s", "-3g 00s", "11g 20s",
                     "Einstand offen", "Mehrdeutig", "die Provision von 5 % ist darin schon abgezogen"):
            self.assertIn(teil, html, teil)
        self.assertEqual(html.count("<rect "), 4)


if __name__ == "__main__":
    unittest.main()
