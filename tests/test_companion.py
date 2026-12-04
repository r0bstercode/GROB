"""GROB als Hintergrundprogramm (GS9 = VT4): Seite wahlweise, Menue am Symbol, "Daten jetzt schreiben", nur eine Instanz,
Autostart wahlweise und die Bauteile fuer PyInstaller.

Nichts hier beruehrt die echte Registry, den Port des laufenden Sammlers oder Robs einstellungen.toml: Der Autostart bekommt eine
Attrappe als Ablage (autostart.Registry ist waehrend der Tests gesperrt), die Seite wird nur im ausgeschalteten Zustand gestartet.
"""

import contextlib
import io
import os
import shutil
import time
import unittest
from pathlib import Path

from handel import __main__ as befehle, autostart, dienst, konfig as konfigm, protokoll, sperre, tray
from tests import hilfe

T = 1796050000
PROJEKT = Path(__file__).resolve().parent.parent


def lage(preis=T - 600, daten=None):
    return dict(preis=preis, vergleich=dict(an=False, maerkte=0, seit=None, letzter=None, importe=0, tage=None, grenze=28, erinnern=False),
                daten=daten)


class Ordner(unittest.TestCase):
    def ordner(self, name):
        o = hilfe.neuer_ordner(name)
        self.addCleanup(shutil.rmtree, o, True)
        return o

    def dienst(self, seite=True):
        d = dienst.Dienst(hilfe.konfig(self.ordner("companion")))
        d.konfig.werte["fenster"]["seite"] = seite
        return d


class Einstellungen(unittest.TestCase):
    GRUND = hilfe.grund_text("C:/x", "A")

    def test_seite_ist_voreingestellt_an(self):
        k = konfigm.aus_text(self.GRUND)
        self.assertIs(k["fenster"]["seite"], True)               # nichts aendert sich, solange niemand umschaltet
        self.assertIs(k["fenster"]["tray"], True)

    def test_seite_aus_und_pruefung(self):
        self.assertIs(konfigm.aus_text(self.GRUND + "[fenster]\nseite = false\n")["fenster"]["seite"], False)
        for falsch in ("[fenster]\nseite = 0\n", "[fenster]\nseite = 'aus'\n"):
            with self.assertRaises(konfigm.KonfigFehler, msg=falsch):
                konfigm.aus_text(self.GRUND + falsch)

    def test_vorlage_hat_den_schalter(self):
        k = konfigm.aus_text(hilfe.beispiel_text())
        self.assertIs(k["fenster"]["seite"], True)
        self.assertIn("seite = true", (PROJEKT / "einstellungen.beispiel.toml").read_text(encoding="utf8"))


class Menue(unittest.TestCase):
    def test_mit_seite_wie_bisher_plus_schreiben(self):
        z = tray.menue(lage(daten=dict(installiert=True, zeit=T - 120)), T)
        self.assertEqual(z[:2], [(tray.UEBERSICHT, "Übersicht öffnen"), (tray.STATUS, "Status öffnen")])
        self.assertIn((None, "Daten.lua geschrieben %s" % time.strftime("%H:%M", time.localtime(T - 120))), z)
        self.assertIn((tray.VERGLEICH, "Vergleichsmärkte öffnen"), z)
        self.assertEqual(z[-3:], [("-", ""), (tray.SCHREIBEN, "Daten jetzt schreiben"), (tray.BEENDEN, "GROB beenden")])

    def test_ohne_seite_nichts_zum_oeffnen(self):
        z = tray.menue(lage(daten=dict(installiert=True, zeit=None)), T, seite=False)
        befehle_ = [b for b, _ in z]
        for b in (tray.UEBERSICHT, tray.STATUS, tray.VERGLEICH):
            self.assertNotIn(b, befehle_)
        self.assertIn((None, "Seite aus: nur Daten.lua"), z)
        self.assertIn((None, "Daten.lua: noch nicht geschrieben"), z)
        self.assertEqual(z[-2:], [(tray.SCHREIBEN, "Daten jetzt schreiben"), (tray.BEENDEN, "GROB beenden")])
        z = tray.menue(None, T, seite=False)
        self.assertIn((None, "Lage gerade nicht lesbar"), z)
        self.assertIn((tray.SCHREIBEN, "Daten jetzt schreiben"), z)

    def test_datenzeile(self):
        self.assertIsNone(tray.daten_zeile(None, T))
        self.assertEqual(tray.daten_zeile(dict(installiert=False, zeit=None), T), "Daten.lua: Addon nicht installiert")
        alt = T - 3 * 86400
        self.assertEqual(tray.daten_zeile(dict(installiert=True, zeit=alt), T),
                         "Daten.lua geschrieben %s" % time.strftime("%d.%m. %H:%M", time.localtime(alt)))

    def test_name_grob_im_tipp(self):
        self.assertTrue(tray.tooltip(None, T).startswith("GROB"))
        self.assertTrue(tray.tooltip(lage(), T).startswith("GROB sammelt"))
        self.assertEqual(tray.NAME, "GROB")


class Datenstand(Ordner):
    def konfig_mit_wow(self):
        o = self.ordner("companion_wow")
        k = hilfe.konfig(o)
        k.werte["pfade"]["wow"] = str(o / "wow")
        return k, o / "wow" / "Interface" / "AddOns" / "RobsHandelDaten"

    def test_ohne_addon(self):
        k, _ = self.konfig_mit_wow()
        self.assertEqual(tray.daten_stand(k), dict(installiert=False, zeit=None))

    def test_datenordner_mit_und_ohne_datei(self):
        k, daten = self.konfig_mit_wow()
        daten.mkdir(parents=True)
        (daten / "RobsHandelDaten.toc").write_text("## Interface: 1\n", encoding="utf8")
        self.assertEqual(tray.daten_stand(k), dict(installiert=True, zeit=None))
        (daten / "Daten.lua").write_text("RobsHandelDaten = {}\n", encoding="utf8")
        os.utime(daten / "Daten.lua", (T, T))
        self.assertEqual(tray.daten_stand(k), dict(installiert=True, zeit=T))


class Symbol(Ordner):
    def test_ohne_port_keine_seite(self):
        geoeffnet = []
        s = tray.Symbol(hilfe.konfig(), lambda: None, None, lage_holen=lambda: None, oeffne=geoeffnet.append)
        self.assertFalse(s.seite)
        s._oeffne("/")
        s._fuehre_aus(tray.UEBERSICHT)
        self.assertEqual(geoeffnet, [])
        s = tray.Symbol(hilfe.konfig(), lambda: None, 8765, lage_holen=lambda: None, oeffne=geoeffnet.append)
        self.assertTrue(s.seite)
        s._fuehre_aus(tray.STATUS)
        self.assertEqual(geoeffnet, ["http://127.0.0.1:8765/system"])

    def test_menuepunkte_schreiben_und_beenden(self):
        aufrufe = []
        s = tray.Symbol(hilfe.konfig(), lambda: aufrufe.append("beenden"), None, lage_holen=lambda: None,
                        schreiben=lambda: aufrufe.append("schreiben"))
        s._fuehre_aus(tray.SCHREIBEN)
        s._fuehre_aus(tray.BEENDEN)
        self.assertEqual(aufrufe, ["schreiben", "beenden"])

    def test_schreiben_legt_die_anforderung_ab(self):
        o = self.ordner("companion_symbol")
        s = tray.Symbol(hilfe.konfig(o), lambda: None, None, lage_holen=lambda: None)
        s._fuehre_aus(tray.SCHREIBEN)
        self.assertTrue((o / dienst.EXPORT_ANFORDERUNG).is_file())

    def test_fehler_beim_schreiben_wirft_nicht(self):
        s = tray.Symbol(hilfe.konfig(), lambda: None, None, lage_holen=lambda: None, schreiben=lambda: 1 / 0)
        gemeldet = []
        alt = tray.protokoll.fehler
        tray.protokoll.fehler = gemeldet.append
        try:
            s._fuehre_aus(tray.SCHREIBEN)
        finally:
            tray.protokoll.fehler = alt
        self.assertEqual(len(gemeldet), 1)


class Dienst(Ordner):
    def test_seite_aus_oeffnet_keinen_port(self):
        d = self.dienst(seite=False)
        d._starte_statusseite()
        self.assertIsNone(d.server)
        erhalten = []
        d._starte_tray(starter=lambda k, beenden, port: erhalten.append(port) or None)
        self.assertEqual(erhalten, [None])                    # das Symbol bietet nichts zum Oeffnen an
        d._schreibe_lauf_datei()
        self.assertIsNone(d.lauf_info()["port"])
        d._beende()

    def test_seite_an_gibt_den_port_weiter(self):
        d = self.dienst(seite=True)                           # ohne Server (nicht gestartet): der Port aus den Einstellungen
        erhalten = []
        d._starte_tray(starter=lambda k, beenden, port: erhalten.append(port) or None)
        self.assertEqual(erhalten, [8765])

    def test_daten_jetzt_schreiben(self):
        d = self.dienst()
        self.assertFalse(d._export_verlangt())
        dienst.fordere_export(d.daten, "Test")
        self.assertTrue(d._export_verlangt())
        start = time.monotonic()
        self.assertFalse(d._warte(30))                        # wartet nicht die vollen 30 s, und es ist kein Stopp
        self.assertLess(time.monotonic() - start, 5)
        gerufen = []
        d.lage_merker = ("alt",)
        d._werte_lage_aus = lambda: gerufen.append(d.lage_merker)
        d._schreibe_jetzt()
        self.assertEqual(gerufen, [None])                     # ohne Merker: es wird auf jeden Fall geschrieben
        self.assertFalse(d._export_verlangt())

    def test_stopp_geht_vor(self):
        d = self.dienst()
        dienst.fordere_export(d.daten)
        d._bitte_stopp()
        self.assertTrue(d._warte(30))
        d._beende()
        self.assertFalse(d._export_verlangt())
        self.assertFalse(d._stopp_verlangt())

    def test_zweiter_start_endet_sofort(self):
        d = self.dienst()
        alt = protokoll._DATEI
        self.addCleanup(setattr, protokoll, "_DATEI", alt)
        erster = sperre.Sperre(d.daten / "sammler.sperre")
        self.assertTrue(erster.nimm())
        try:
            self.assertEqual(d.lauf(), 2)
            self.assertIsNone(d.con)                          # nichts geoeffnet
            self.assertIn("Zweiter Start abgelehnt", (d.daten / "protokoll.log").read_text(encoding="utf8"))
            aus = io.StringIO()
            with contextlib.redirect_stdout(aus):
                self.assertEqual(befehle.befehl_lauf(d.konfig, []), 2)
            self.assertIn("GROB läuft schon", aus.getvalue())
        finally:
            erster.gib_frei()

    def test_oeffne_ohne_seite(self):
        k = hilfe.konfig(self.ordner("companion_oeffne"))
        k.werte["fenster"]["seite"] = False
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            self.assertEqual(befehle.befehl_oeffne(k, []), 0)      # Start.cmd haelt nicht mit "pause" an
        self.assertIn("ausgeschaltet", aus.getvalue())


class Ablage:
    """Attrappe fuer den Run-Schluessel."""

    def __init__(self, werte=None):
        self.werte = dict(werte or {})

    def lies(self, name):
        return self.werte.get(name)

    def schreibe(self, name, wert):
        self.werte[name] = wert

    def loesche(self, name):
        return self.werte.pop(name, None) is not None


class Autostart(unittest.TestCase):
    def setUp(self):
        alt = autostart.Registry

        def gesperrt(*a, **k):
            raise AssertionError("Tests duerfen die echte Registry nicht anfassen")
        autostart.Registry = gesperrt
        self.addCleanup(setattr, autostart, "Registry", alt)

    def befehl(self, args, ablage, zeile="ZEILE"):
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            code = befehle.befehl_autostart(hilfe.konfig(), args, ablage=ablage, zeile=zeile)
        return code, aus.getvalue()

    def test_befehlszeile_python(self):
        o = hilfe.neuer_ordner("companion_py")
        self.addCleanup(shutil.rmtree, o, True)
        (o / "python.exe").write_bytes(b"")
        (o / "pythonw.exe").write_bytes(b"")
        z = autostart.befehlszeile(projekt=r"C:\Pfad mit Leerzeichen\WoWTrader", exe=o / "python.exe", gepackt=False)
        self.assertTrue(z.startswith('"%s" -c "' % (o / "pythonw.exe")), z)       # ohne Fenster
        self.assertIn(r"os.chdir(r'C:\Pfad mit Leerzeichen\WoWTrader')", z)
        self.assertIn("main(['lauf'])", z)
        self.assertTrue(z.endswith('"'))

    def test_befehlszeile_laeuft_wirklich(self):
        """Der Code in der Zeile ist gueltiges Python (ohne ihn auszufuehren)."""
        z = autostart.befehlszeile(projekt=PROJEKT, exe=r"C:\x\pythonw.exe", gepackt=False)
        code = z.split(' -c "', 1)[1][:-1]
        compile(code, "autostart", "exec")

    def test_befehlszeile_gepackt_und_anfuehrungszeichen(self):
        self.assertEqual(autostart.befehlszeile(exe=r"C:\GROB\GROB-Companion.exe", gepackt=True), r'"C:\GROB\GROB-Companion.exe" lauf')
        with self.assertRaises(ValueError):
            autostart.befehlszeile(projekt="C:/Robs 'Ordner'", exe=r"C:\x\pythonw.exe", gepackt=False)

    def test_an_status_aus(self):
        a = Ablage({"Anderes": "x"})
        code, text = self.befehl(["status"], a)
        self.assertEqual(code, 0)
        self.assertIn("Autostart: aus", text)
        code, text = self.befehl(["an"], a)
        self.assertEqual((code, a.werte["GROB"]), (0, "ZEILE"))
        self.assertIn("autostart aus", text)
        self.assertIn("Autostart: an", self.befehl([], a)[1])                      # ohne Angabe: status
        self.assertIn("anderen Ordner", self.befehl(["status"], a, zeile="NEU")[1])
        self.assertEqual(self.befehl(["aus"], a)[1].strip(), "Autostart ist aus.")
        self.assertEqual(self.befehl(["aus"], a)[1].strip(), "Autostart war schon aus.")
        self.assertEqual(a.werte, {"Anderes": "x"})                                  # fremde Eintraege bleiben

    def test_falscher_aufruf(self):
        self.assertEqual(self.befehl(["vielleicht"], Ablage())[0], 1)

    def test_voreinstellung_aus(self):
        """Nichts in den Einstellungen oder im Start schaltet den Autostart ein; nur der Befehl."""
        self.assertNotIn("autostart", konfigm.STANDARD["fenster"])
        self.assertNotIn("handel autostart", (PROJEKT / "Start.cmd").read_text(encoding="utf8").lower())


class Bau(unittest.TestCase):
    BAU = PROJEKT / "bau"

    def test_bauteile_da_und_lesbar(self):
        for name in ("GROB-Companion.spec", "grob_start.py", "grob_konsole.py", "baue.cmd"):
            self.assertTrue((self.BAU / name).is_file(), name)
        for name in ("GROB-Companion.spec", "grob_start.py", "grob_konsole.py"):
            compile((self.BAU / name).read_text(encoding="utf8"), name, "exec")
        spec = (self.BAU / "GROB-Companion.spec").read_text(encoding="utf8")
        self.assertIn('contents_directory="."', spec)          # Daten neben der .exe, nicht im Temp-Ordner
        self.assertIn('collect_submodules("handel")', spec)
        self.assertNotIn('"einstellungen.toml"', spec)         # Robs Einstellungen kommen nie ins Paket
        self.assertIn('["lauf"]', (self.BAU / "grob_start.py").read_text(encoding="utf8"))
        self.assertTrue((PROJEKT / "doku" / "Companion-Bau.md").is_file())


if __name__ == "__main__":
    unittest.main()
