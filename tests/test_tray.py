"""Symbol im Infobereich (handel\\tray.py) und Erinnerung an die Vergleichsmaerkte.

Getestet wird alles ohne Fenster: Texte unter dem Mauszeiger und im Menue, die .ico-Datei, die Erinnerungsregel (0 = nie), die
Pruefung der Einstellungen, dass ein scheiternder Start den Sammler nicht aufhaelt, die Zeile auf der Startseite und die Zeile
unter System › Status. Der Teil mit Windows laeuft nur mit einer Desktop-Sitzung (sonst uebersprungen) und nur kurz.
"""

import os
import struct
import sys
import time
import unittest

from handel import dienst, konfig as konfigm, tray
from handel.fenster import analyseseiten, karten
from handel.sammler import vergleich
from tests import hilfe

T = 1796050000
TAG = 86400
MAERKTE = [dict(schluessel=18, kennung="eu-2-110", name="EU PvP Allianz"), dict(schluessel=22, kennung="eu-2-114", name="EU Normal Horde"),
           dict(schluessel=5, kennung="us-2-113", name="US PvP Horde")]


def konfig_mit_vergleich(ordner=None, an=True, tage=28):
    k = hilfe.konfig(ordner)
    k.werte["schalter"]["oeffentliche_quellen"] = True
    k.werte["vergleich"].update(an=an, maerkte=list(MAERKTE), erinnern_nach_tagen=tage)
    return k


def vgl(an=True, n=3, seit=None, tage=None, erinnern=False):
    return dict(an=an, maerkte=n if an else 0, seit=seit, letzter=seit, importe=1 if seit else 0, tage=tage, grenze=28, erinnern=erinnern)


def lage(preis=T - 600, **kw):
    return dict(preis=preis, vergleich=vgl(**kw))


class Texte(unittest.TestCase):
    def test_frisch_mit_vergleich(self):
        self.assertEqual(tray.tooltip(lage(seit=T - TAG), T), "GROB sammelt · eigener Markt + 3 Vergleichsmärkte")

    def test_frisch_ein_markt_und_ohne_vergleich(self):
        self.assertEqual(tray.tooltip(lage(n=1, seit=T), T), "GROB sammelt · eigener Markt + 1 Vergleichsmarkt")
        self.assertEqual(tray.tooltip(lage(an=False), T), "GROB sammelt · eigener Markt")

    def test_alte_und_fehlende_preise(self):
        self.assertEqual(tray.tooltip(lage(preis=T - 3 * 3600 - 60), T), "GROB · Preise 3 Std. alt")
        self.assertEqual(tray.tooltip(lage(preis=T - 5 * TAG), T), "GROB · Preise 5 Tage alt")
        self.assertEqual(tray.tooltip(lage(preis=None), T), "GROB · keine Preise")
        self.assertEqual(tray.tooltip(None, T), "GROB sammelt")
        # an der Grenze der Startseite (150 Minuten) noch frisch
        self.assertTrue(tray.tooltip(lage(preis=T - 150 * 60), T).startswith("GROB sammelt"))

    def test_tooltip_unter_der_grenze_von_windows(self):
        l = lage(n=10 ** 60)
        self.assertLessEqual(len(tray.tooltip(l, T)), tray.TIPP_HOECHSTENS)
        self.assertLess(tray.TIPP_HOECHSTENS, 128)

    def test_menue_frisch(self):
        z = tray.menue(lage(preis=T - 600, seit=T - 2 * TAG), T)
        texte = [t for _, t in z]
        self.assertEqual(texte[:2], ["Übersicht öffnen", "Status öffnen"])
        self.assertEqual(texte[2], "Eigener Markt: Preise von %s" % time.strftime("%H:%M", time.localtime(T - 600)))
        self.assertEqual(texte[3], "Vergleichsmärkte: 3 laufen seit %s" % time.strftime("%d.%m.", time.localtime(T - 2 * TAG)))
        self.assertEqual(z[2][0], None)                       # Infozeilen sind grau (kein Befehl)
        self.assertEqual(z[3][0], None)
        self.assertEqual(z[4], (tray.VERGLEICH, "Vergleichsmärkte öffnen"))
        self.assertEqual(z[5], (tray.EINRICHTUNG, "Einrichtung öffnen"))
        self.assertEqual(z[6][0], "-")
        self.assertEqual(z[-1], (tray.BEENDEN, "GROB beenden"))
        self.assertEqual(tray.PFAD, {tray.UEBERSICHT: "/", tray.STATUS: "/system", tray.VERGLEICH: "/analysen?r=vergleich",
                                     tray.EINRICHTUNG: "/einrichtung"})

    def test_menue_aus_ohne_daten_und_alte_preise(self):
        self.assertIn((None, "Vergleichsmärkte: aus"), tray.menue(lage(an=False), T))
        self.assertIn((None, "Vergleichsmärkte: 3 eingetragen, noch keine Daten"), tray.menue(lage(), T))
        self.assertIn((None, "Eigener Markt: noch keine Preise"), tray.menue(lage(preis=None), T))
        alt = T - 3 * TAG
        self.assertIn((None, "Eigener Markt: Preise von %s" % time.strftime("%d.%m. %H:%M", time.localtime(alt))), tray.menue(lage(preis=alt), T))
        self.assertIn((None, "Lage gerade nicht lesbar"), tray.menue(None, T))

    def test_menue_mit_faelliger_erinnerung(self):
        z = tray.menue(lage(seit=T - 30 * TAG, tage=30, erinnern=True), T)
        self.assertIn((None, "Vergleichsmärkte laufen seit 30 Tagen (3 Realms). Weiter aufzeichnen?"), z)


class Symboldatei(unittest.TestCase):
    PNG = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", 16, 16, 8, 6, 0, 0, 0) + b"\0\0\0\0" + b"rest"

    def test_kopf_und_eingebettetes_png(self):
        ico = tray.ico_aus_png(self.PNG)
        reserviert, typ, anzahl = struct.unpack("<HHH", ico[:6])
        self.assertEqual((reserviert, typ, anzahl), (0, 1, 1))
        b, h, farben, r, ebenen, bits, groesse, versatz = struct.unpack("<BBBBHHII", ico[6:22])
        self.assertEqual((b, h, farben, r, ebenen, bits), (16, 16, 0, 0, 1, 32))
        self.assertEqual((groesse, versatz), (len(self.PNG), 22))
        self.assertEqual(ico[versatz:versatz + groesse], self.PNG)

    def test_256_steht_als_null_und_falsches_wird_abgewiesen(self):
        png = self.PNG[:16] + struct.pack(">II", 256, 256) + self.PNG[24:]
        self.assertEqual(tray.ico_aus_png(png)[6:8], b"\0\0")
        with self.assertRaises(ValueError):
            tray.ico_aus_png(self.PNG[:16] + struct.pack(">II", 300, 16) + self.PNG[24:])
        with self.assertRaises(ValueError):
            tray.ico_aus_png(b"GIF89a" + b"\0" * 40)

    def test_programmsymbol_statt_muenzbild(self):
        """S19: Infobereich und Fenster nehmen das gezeichnete Programmsymbol, unabhaengig vom Datenordner."""
        self.assertEqual(tray.symbol(), tray.SYMBOL)
        self.assertEqual(tray.SYMBOL.name, "grob.ico")
        self.assertEqual(tray.baue_ico(hilfe.konfig()), tray.SYMBOL)

    def test_symbolgroesse_je_skalierung(self):
        self.assertEqual([tray.symbolgroesse(d) for d in (96, 120, 144, 192, None, 0)], [16, 20, 24, 32, 16, 16])


class Erinnerung(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("tray")
        self.k.werte["schalter"]["oeffentliche_quellen"] = True
        self.k.werte["vergleich"].update(an=True, maerkte=list(MAERKTE), erinnern_nach_tagen=28)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def stand(self, bekannt_seit, markt_id=1):
        with self.con:
            self.con.execute("INSERT INTO vgl_stand (markt_id, quellzeit, bekannt_seit, items, angefragt, methode) VALUES (?,?,?,?,?,?)",
                             (markt_id, bekannt_seit - 100, bekannt_seit, 40, 50, vergleich.METHODE))

    def test_regel(self):
        l = vergleich.lage(self.con, self.k, T)
        self.assertEqual((l["an"], l["maerkte"], l["seit"], l["erinnern"]), (True, 3, None, False))      # noch keine Daten
        self.stand(T - 28 * TAG + 60)
        self.stand(T - 3600, 2)
        l = vergleich.lage(self.con, self.k, T)
        self.assertEqual((l["seit"], l["letzter"], l["importe"], l["tage"], l["erinnern"]), (T - 28 * TAG + 60, T - 3600, 2, 27, False))
        self.assertIsNone(vergleich.erinnerung_text(l))
        l = vergleich.lage(self.con, self.k, T + 60)                     # genau 28 Tage
        self.assertTrue(l["erinnern"])
        self.assertEqual(vergleich.erinnerung_text(l), "Vergleichsmärkte laufen seit 28 Tagen (3 Realms). Weiter aufzeichnen?")

    def test_null_heisst_nie_und_aus_heisst_keine_erinnerung(self):
        self.stand(T - 400 * TAG)
        self.k.werte["vergleich"]["erinnern_nach_tagen"] = 0
        self.assertFalse(vergleich.lage(self.con, self.k, T)["erinnern"])
        self.k.werte["vergleich"]["erinnern_nach_tagen"] = 28
        self.assertTrue(vergleich.lage(self.con, self.k, T)["erinnern"])
        self.k.werte["vergleich"]["an"] = False
        l = vergleich.lage(self.con, self.k, T)
        self.assertEqual((l["an"], l["maerkte"], l["erinnern"]), (False, 0, False))
        self.k.werte["vergleich"]["an"] = True
        self.k.werte["schalter"]["oeffentliche_quellen"] = False           # ohne Schalter 2 laeuft der Vergleich nicht
        self.assertFalse(vergleich.lage(self.con, self.k, T)["erinnern"])

    def test_tray_lage_aus_der_datenbank(self):
        self.stand(T - TAG)
        l = tray.lage(self.con, self.k, T)
        self.assertIsNone(l["preis"])
        self.assertEqual(tray.tooltip(l, T), "GROB · keine Preise")
        self.assertIn((None, "Vergleichsmärkte: 3 laufen seit %s" % time.strftime("%d.%m.", time.localtime(T - TAG))), tray.menue(l, T))

    def test_startseite_zeile_erst_ab_der_schwelle(self):
        self.stand(T - 10 * TAG)
        html = karten.seite_jetzt(self.con, self.k, T, "tok", daten=None)
        self.assertNotIn("Weiter aufzeichnen", html)
        self.assertNotIn("Vergleichsmärkte laufen", html)
        html = karten.seite_jetzt(self.con, self.k, T + 20 * TAG, "tok", daten=None)
        self.assertIn("Vergleichsmärkte laufen seit 30 Tagen (3 Realms). <a href='/analysen?r=vergleich'>Weiter aufzeichnen?</a>", html)
        self.assertIn("[vergleich] an = false", html)                    # im Info-Zeichen: abschalten
        self.assertIn("erinnern_nach_tagen", html)                       # und spaeter erinnern
        self.assertEqual(html.count("Weiter aufzeichnen?"), 1)
        self.k.werte["vergleich"]["erinnern_nach_tagen"] = 0
        self.assertNotIn("Weiter aufzeichnen", karten.seite_jetzt(self.con, self.k, T + 20 * TAG, "tok", daten=None))

    def test_status_zeile(self):
        self.stand(T - 2 * TAG)
        self.stand(T - 3600, 2)
        z = analyseseiten._zeile_vergleich(self.con, self.k, T)
        self.assertEqual(len(z), 1)
        self.assertTrue(z[0]["zellen"][0].startswith("Vergleichsmärkte (3, seit "))
        self.assertEqual(z[0]["zellen"][3], 2)
        html = analyseseiten.seite_system(self.con, self.k, T, reiter="status")
        self.assertIn("Vergleichsmärkte (3, seit", html)
        self.k.werte["vergleich"]["an"] = False
        self.assertEqual(analyseseiten._zeile_vergleich(self.con, self.k, T)[0]["zellen"][0], "Vergleichsmärkte")


class Einstellungen(unittest.TestCase):
    GRUND = hilfe.grund_text("C:/x", "A")

    def test_standard(self):
        k = konfigm.aus_text(self.GRUND)
        self.assertIs(k["fenster"]["tray"], True)
        self.assertEqual(k["vergleich"]["erinnern_nach_tagen"], 28)

    def test_pruefung(self):
        self.assertIs(konfigm.aus_text(self.GRUND + "[fenster]\ntray = false\n")["fenster"]["tray"], False)
        self.assertEqual(konfigm.aus_text(self.GRUND + "[vergleich]\nerinnern_nach_tagen = 0\n")["vergleich"]["erinnern_nach_tagen"], 0)
        for falsch in ("[fenster]\ntray = 1\n", "[fenster]\ntray = 'ja'\n", "[vergleich]\nerinnern_nach_tagen = -1\n",
                       "[vergleich]\nerinnern_nach_tagen = true\n", "[vergleich]\nerinnern_nach_tagen = 2.5\n"):
            with self.assertRaises(konfigm.KonfigFehler, msg=falsch):
                konfigm.aus_text(self.GRUND + falsch)

    def test_vorlage(self):
        k = konfigm.aus_text(hilfe.beispiel_text())             # die ausgelieferte Vorlage, nicht Robs Datei
        self.assertIn(k["fenster"]["tray"], (True, False))
        self.assertGreaterEqual(k["vergleich"]["erinnern_nach_tagen"], 0)


class StartImSammler(unittest.TestCase):
    """Der Sammler startet das Symbol in _starte_tray; nichts davon darf ihn aufhalten."""

    def dienst(self):
        ordner = hilfe.neuer_ordner("tray_dienst")
        self.addCleanup(__import__("shutil").rmtree, ordner, True)
        return dienst.Dienst(hilfe.konfig(ordner))

    def test_scheiternder_start_wirft_nicht(self):
        d = self.dienst()
        aufrufe = []

        def kaputt(*a):
            aufrufe.append(a)
            raise OSError("kein Infobereich")
        d._starte_tray(starter=kaputt)
        self.assertEqual(len(aufrufe), 1)
        self.assertIsNone(d.tray)
        d._beende()                                 # Beenden ohne Symbol geht auch

    def test_abgeschaltet_startet_nichts(self):
        d = self.dienst()
        d.konfig.werte["fenster"]["tray"] = False
        d._starte_tray(starter=lambda *a: self.fail("darf nicht starten"))
        self.assertIsNone(d.tray)

    def test_start_mit_port_und_stopp_beim_beenden(self):
        d = self.dienst()
        gestoppt = []

        class Attrappe:
            def stoppe(self):
                gestoppt.append(1)
        erhalten = []
        d._starte_tray(starter=lambda k, beenden, port: erhalten.append((beenden, port)) or Attrappe())
        self.assertEqual(erhalten[0][1], 8765)
        erhalten[0][0]()                            # "Sammler beenden" legt die Anforderungsdatei ab wie Stopp.cmd
        self.assertTrue(d._stopp_verlangt())
        d._beende()
        self.assertEqual(gestoppt, [1])
        self.assertFalse(d._stopp_verlangt())

    def test_fehler_beim_stoppen_haelt_das_beenden_nicht_auf(self):
        d = self.dienst()

        class Kaputt:
            def stoppe(self):
                raise RuntimeError("weg")
        d.tray = Kaputt()
        d._bitte_stopp()
        d._beende()                                 # wirft nicht und raeumt den Rest trotzdem auf
        self.assertFalse(d._stopp_verlangt())

    def test_fehler_im_faden_wird_einmal_gemeldet(self):
        s = tray.Symbol(hilfe.konfig(), lambda: None, 1, lage_holen=lambda: 1 / 0)
        gemeldet = []
        alt = tray.protokoll.fehler
        tray.protokoll.fehler = gemeldet.append
        try:
            s._auffrischen(nur_lage=True)
            s._auffrischen(nur_lage=True)
        finally:
            tray.protokoll.fehler = alt
        self.assertEqual(len(gemeldet), 1)
        self.assertEqual(s.tipp, "GROB sammelt")


def _desktop():
    """True, wenn eine Desktop-Sitzung da ist (Windows, interaktive Fensterstation, Explorer mit Taskleiste)."""
    if sys.platform != "win32" or os.environ.get("HANDEL_KEIN_DESKTOP"):
        return False
    try:
        import ctypes
        u = ctypes.WinDLL("user32")
        u.FindWindowW.restype = ctypes.c_void_p
        u.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        return bool(u.FindWindowW("Shell_TrayWnd", None))
    except Exception:
        return False


@unittest.skipUnless(_desktop(), "keine Desktop-Sitzung mit Taskleiste")
class Windows(unittest.TestCase):
    """Legt das Symbol wirklich an (wenige Sekunden) und entfernt es wieder. Beruehrt weder Sperre noch Port des Sammlers."""

    def test_anlegen_und_entfernen(self):
        ordner = hilfe.neuer_ordner("tray_win")
        try:
            s = tray.Symbol(hilfe.konfig(ordner), lambda: None, 1, lage_holen=lambda: lage(seit=T), oeffne=lambda adresse: None)
            s.starte()
            self.assertTrue(s.warte_bereit(10))
            self.assertTrue(s.ergebnisse.get("NIM_ADD"), s.ergebnisse)
            self.assertTrue(s.angelegt)
            s.stoppe()
            self.assertFalse(s.faden.is_alive())
            self.assertTrue(s.ergebnisse.get("NIM_DELETE"), s.ergebnisse)
            self.assertIsNone(s.hwnd)
        finally:
            import shutil
            shutil.rmtree(ordner, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
