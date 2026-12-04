"""Welle 4, Agent "Aufraeumen" (03.12.2026):

  S18      Itemseite: Link "Auf Wowhead ansehen" (handel\\fenster\\marktseiten.py WOWHEAD_ITEM, marktansicht.seite_item), im Spiel der
           Knopf "Wowhead" mit einem Feld zum Kopieren (addon\\RobsHandel\\GrobMarkt.lua WOWHEAD_ITEM). Das Programm ruft nichts ab.
  Schema   Tabelle raid_ausnahme steht im Schema (handel\\daten\\db.py), gleich wie fall._RAID_TABELLE; alte Datenbanken bekommen sie
           beim naechsten richte_ein.
  Client   Frischer Client ohne Interface\\AddOns: der Kopierschritt legt Interface und AddOns im erkannten Spielordner an, nie
           ausserhalb (schranke.lege_addons_ordner_an, addon_installation.plane/installiere).
"""

import re
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from handel import addon_installation, konfig as konfigm, netz, schranke
from handel.auswertung.engine import fall
from handel.daten import db as dbm
from handel.fenster import marktansicht, marktseiten
from tests import hilfe
from tests.test_grob_bereiche_mka import HARNESS, LUA, QUELLE

PROJEKT = Path(__file__).resolve().parent.parent
MARKT_LUA = PROJEKT / "addon" / "RobsHandel" / "GrobMarkt.lua"


# ---------------------------------------------------------------------------
# S18 Wowhead
# ---------------------------------------------------------------------------

class Wowhead(unittest.TestCase):
    def test_eine_adresse_in_python_und_lua(self):
        self.assertEqual(marktseiten.WOWHEAD_ITEM, "https://www.wowhead.com/forever/item=%d")
        lua = MARKT_LUA.read_text(encoding="utf8")
        self.assertEqual(re.findall(r'(?m)^local WOWHEAD_ITEM = "(.*)"$', lua), [marktseiten.WOWHEAD_ITEM])
        self.assertEqual(lua.count("wowhead.com"), 1)                              # nur die eine Konstante

    def test_adresse_und_link(self):
        self.assertEqual(marktseiten.wowhead_adresse(13510), "https://www.wowhead.com/forever/item=13510")
        self.assertEqual(marktseiten.wowhead_adresse("13510"), "https://www.wowhead.com/forever/item=13510")
        for falsch in (None, "", "x", 0, -5, "i:13510"):
            self.assertIsNone(marktseiten.wowhead_adresse(falsch), falsch)
            self.assertEqual(marktseiten.wowhead_link(falsch), "")
        link = marktseiten.wowhead_link(13510)
        self.assertIn("href='https://www.wowhead.com/forever/item=13510'", link)
        self.assertIn("target='_blank'", link)                                      # Programmfenster: Standardbrowser
        self.assertIn("rel='noopener noreferrer'", link)
        self.assertIn("Auf Wowhead ansehen", link)

    def test_programmfenster_oeffnet_neue_fenster_im_browser(self):
        quelle = (PROJEKT / "handel" / "programmfenster.py").read_text(encoding="utf8")
        self.assertIn('webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True', quelle)

    def test_itemseite_zeigt_link_ohne_netzabruf(self):
        con, k, ordner = hilfe.neue_db("wowhead")
        try:
            def verboten(*a, **kw):
                raise AssertionError("Netzabruf beim Bauen der Itemseite")
            with mock.patch.object(urllib.request, "urlopen", verboten), mock.patch.object(socket, "create_connection", verboten), \
                    mock.patch.object(netz, "hole", verboten, create=True):
                html = marktansicht.seite_item(con, k, 1796000000, "tok", "", {"s": "i:13510"})
                pet = marktansicht.seite_item(con, k, 1796000000, "tok", "", {"s": "p:123"})
            self.assertIn("https://www.wowhead.com/forever/item=13510", html)
            self.assertIn("target='_blank'", html)
            self.assertNotIn("wowhead", pet.lower())                                # Haustier-Schluessel: keine Itemseite
        finally:
            hilfe.raeume_auf(con, ordner)

    def test_netzschranke_unberuehrt(self):
        self.assertNotIn("wowhead", (PROJEKT / "handel" / "netz.py").read_text(encoding="utf8").lower())
        quelle = (PROJEKT / "handel" / "fenster" / "marktseiten.py").read_text(encoding="utf8")
        teil = quelle[quelle.index("WOWHEAD_ITEM ="):quelle.index("def _texturen")]
        self.assertNotRegex(teil, r"netz\.|urlopen|urllib|socket|http\.client")

    def test_spiel_knopf_und_feld(self):
        lua = MARKT_LUA.read_text(encoding="utf8")
        baue = lua[lua.index("local function BaueProfil("):lua.index("local function BaueMarkt(")]
        for teil in ('GB.BaueAktion(pr, "wowhead"', '"OnEscapePressed"', "HighlightText()", "ClearFocus()", 'HookScript("OnHide"'):
            self.assertIn(teil, baue, teil)
        klick = lua[lua.index("local function WowheadKlick("):lua.index("local function SucheGeaendert(")]
        self.assertIn("GB.Kampf()", klick)
        self.assertIn("SetFocus()", klick)
        self.assertNotRegex(klick, r"CreateFrame")                                   # kein Neubau beim Klick


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class WowheadImSpiel(unittest.TestCase):
    """Rauchtest mit der Attrappe aus test_grob_bereiche_mka: Itemseite oeffnen, Knopf druecken, Feld zeigt die Adresse, Esc schliesst."""

    ZUSATZ = r"""
karten, tabellen, reihen, filter = {}, {}, {}, {}
local mw = bereiche.markt[1](wurzel)
mw:Show()
bereiche.markt[2](mw, "suche", { item = 13510 })
local pr = mw.profil
Aus("ww.knopf", tostring(pr.wowhead.text._text))
Aus("ww.vorher", tostring(pr.wowheadFeld._shown))
local f0 = zaehler.frame
pr.wowhead._scripts.OnClick(pr.wowhead)
Aus("ww.neu", zaehler.frame - f0)
Aus("ww.zeigt", tostring(pr.wowheadFeld._shown))
Aus("ww.text", tostring(pr.wowheadFeld.feld._text))
pr.wowheadFeld.feld._scripts.OnTextChanged(pr.wowheadFeld.feld, true)
pr.wowheadFeld.feld._text = "x"
pr.wowheadFeld.feld._scripts.OnTextChanged(pr.wowheadFeld.feld, true)
Aus("ww.nur_lesen", tostring(pr.wowheadFeld.feld._text))
pr.wowheadFeld.feld._scripts.OnEscapePressed(pr.wowheadFeld.feld)
Aus("ww.esc", tostring(pr.wowheadFeld._shown))
pr.wowhead._scripts.OnClick(pr.wowhead)
kampf = true
pr.wowhead._scripts.OnClick(pr.wowhead)
kampf = false
Aus("ww.kampf_laesst", tostring(pr.wowheadFeld._shown))
pr.wowhead._scripts.OnClick(pr.wowhead)
Aus("ww.zweiter_klick", tostring(pr.wowheadFeld._shown))
-- Strg+C: Strg gedrueckt, C runter (kopiert), Strg schon los, C hoch -> Feld zu
local feld = pr.wowheadFeld.feld
local strg = false
IsControlKeyDown = function() return strg end
pr.wowhead._scripts.OnClick(pr.wowhead)
strg = true
feld._scripts.OnKeyDown(feld, "LCTRL")
feld._scripts.OnKeyDown(feld, "C")
feld._scripts.OnChar(feld, "c")
Aus("ww.strg_c_unten", tostring(pr.wowheadFeld._shown))
strg = false
feld._scripts.OnKeyUp(feld, "C")
Aus("ww.strg_c", tostring(pr.wowheadFeld._shown))
-- C allein (ohne Strg) hoch: nichts; eine getippte Taste ohne Strg schliesst
pr.wowhead._scripts.OnClick(pr.wowhead)
feld._scripts.OnKeyUp(feld, "C")
Aus("ww.c_allein", tostring(pr.wowheadFeld._shown))
feld._scripts.OnChar(feld, "w")
Aus("ww.getippt", tostring(pr.wowheadFeld._shown))
-- Fokus auf anderem Weg verloren: Feld zu
pr.wowhead._scripts.OnClick(pr.wowhead)
feld._scripts.OnEditFocusLost(feld)
Aus("ww.fokus_weg", tostring(pr.wowheadFeld._shown))
"""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as ordner:
            skript = Path(ordner) / "ww.lua"
            skript.write_text(HARNESS + cls.ZUSATZ, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript), str(QUELLE), "enUS"], capture_output=True, text=True, timeout=60, encoding="utf8")
        if r.returncode != 0:
            raise AssertionError(r.stderr or r.stdout)
        cls.w = dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z)

    def test_knopf_feld_und_esc(self):
        w = self.w
        self.assertEqual(w["ww.knopf"], "Wowhead")
        self.assertEqual(w["ww.vorher"], "false")
        self.assertEqual(w["ww.neu"], "0")
        self.assertEqual(w["ww.zeigt"], "true")
        self.assertEqual(w["ww.text"], "https://www.wowhead.com/forever/item=13510")
        self.assertEqual(w["ww.nur_lesen"], "https://www.wowhead.com/forever/item=13510")
        self.assertEqual(w["ww.esc"], "false")
        self.assertEqual(w["ww.kampf_laesst"], "true")                              # im Kampf: Klick tut nichts
        self.assertEqual(w["ww.zweiter_klick"], "false")                            # zweiter Klick schliesst

    def test_fokus_wird_nicht_festgehalten(self):
        w = self.w
        self.assertEqual(w["ww.strg_c_unten"], "true")                              # erst kopieren lassen
        self.assertEqual(w["ww.strg_c"], "false")                                   # nach Strg+C zu, auch wenn Strg zuerst los ist
        self.assertEqual(w["ww.c_allein"], "true")
        self.assertEqual(w["ww.getippt"], "false")                                  # wer loslaeuft, tippt nicht ins Feld
        self.assertEqual(w["ww.fokus_weg"], "false")


# ---------------------------------------------------------------------------
# Schema: raid_ausnahme
# ---------------------------------------------------------------------------

def _spalten(con, tabelle):
    return [tuple(z)[1:] for z in con.execute("PRAGMA table_info(%s)" % tabelle)]


class SchemaRaidAusnahme(unittest.TestCase):
    def setUp(self):
        self.ordner = hilfe.neuer_ordner("schema_raid")

    def tearDown(self):
        shutil.rmtree(self.ordner, ignore_errors=True)

    def test_neue_datenbank_hat_die_tabelle_wie_fall(self):
        con = dbm.oeffne(self.ordner / "neu.sqlite")
        vergleich = sqlite3.connect(":memory:")
        vergleich.execute(fall._RAID_TABELLE)
        self.assertEqual(_spalten(con, "raid_ausnahme"), _spalten(vergleich, "raid_ausnahme"))
        con.close()

    def test_alte_datenbank_bekommt_sie_beim_naechsten_start(self):
        pfad = self.ordner / "alt.sqlite"
        con = dbm.oeffne(pfad)
        con.execute("INSERT INTO meta (schluessel, wert) VALUES ('probe', 'bleibt')")
        con.execute("DROP TABLE raid_ausnahme")                       # Stand vor Welle 4: die Tabelle fehlt
        con.commit()
        con.close()
        con = dbm.oeffne(pfad)                                         # wie der Sammler beim Start (dienst.oeffne_mit_sicherung)
        self.assertEqual(_spalten(con, "raid_ausnahme")[0][:2], ("item", "TEXT"))
        self.assertEqual(dbm.meta_lies(con, "probe"), "bleibt")
        self.assertEqual(dbm.offene_umbauten(con), [])                  # eine neue leere Tabelle braucht keine Sicherung vorher
        con.close()

    def test_vorhandene_ausnahmen_bleiben_und_setzen_geht(self):
        pfad = self.ordner / "mit.sqlite"
        con = sqlite3.connect(str(pfad))
        con.execute(fall._RAID_TABELLE)                                # so legte fall.setze_raid_ausnahme sie bisher an
        con.execute("INSERT INTO raid_ausnahme VALUES ('i:13510', 'k1', 2000, 1000)")
        con.commit()
        con.close()
        con = dbm.oeffne(pfad)
        self.assertEqual(fall.raid_ausnahmen(con, 1500), {"i:13510": dict(termin="k1", bis=2000, seit=1000)})
        termin = dict(kennung="k2", ende=5000)
        fall.setze_raid_ausnahme(con, "i:999", 1500, termin)
        self.assertEqual(sorted(fall.raid_ausnahmen(con, 1500)), ["i:13510", "i:999"])
        con.close()


# ---------------------------------------------------------------------------
# Frischer Client: Interface\AddOns fehlt
# ---------------------------------------------------------------------------

def konfig_frisch(ordner, merkmal="Wow.exe"):
    """Spielordner _forever_ unter tests\\tmp ohne Interface; merkmal "Wow.exe", "WTF" oder None (kein Spielordner)."""
    spiel = ordner / "spiel" / "_forever_"
    spiel.mkdir(parents=True)
    if merkmal == "Wow.exe":
        (spiel / "Wow.exe").write_bytes(b"")
    elif merkmal == "WTF":
        (spiel / "WTF").mkdir()
    werte = konfigm._mische(konfigm.STANDARD, hilfe.werte_fuer_test(spiel))
    return konfigm.Konfig(werte, "test", ordner / "einstellungen.toml", ordner), spiel


class FrischerClient(unittest.TestCase):
    def setUp(self):
        self.ordner = hilfe.neuer_ordner("frisch")

    def tearDown(self):
        shutil.rmtree(self.ordner, ignore_errors=True)

    def test_plan_und_installation_legen_addons_an(self):
        for merkmal in ("Wow.exe", "WTF"):
            with self.subTest(merkmal=merkmal):
                ordner = self.ordner / merkmal
                k, spiel = konfig_frisch(ordner, merkmal)
                plan = addon_installation.plane(k)
                self.assertIsNone(plan["fehler"])
                self.assertTrue(plan["addons_anlegen"])
                self.assertFalse((spiel / "Interface").exists())               # der Plan liest nur
                plan = addon_installation.installiere(k, wow_laeuft=False)
                self.assertIsNone(plan["fehler"])
                self.assertTrue((spiel / "Interface" / "AddOns" / "RobsHandel" / "RobsHandel.toc").is_file())
                self.assertTrue((spiel / "Interface" / "AddOns" / "RobsHandelDaten" / "Daten.lua").is_file())
                self.assertEqual(sorted(p.name for p in (spiel / "Interface" / "AddOns").iterdir()), ["RobsHandel", "RobsHandelDaten"])
                self.assertEqual(sorted(p.name for p in (spiel / "Interface").iterdir()), ["AddOns"])
                self.assertFalse(addon_installation.plane(k)["addons_anlegen"])  # beim zweiten Mal ist er da

    def test_ohne_spielordner_nichts_anlegen(self):
        k, spiel = konfig_frisch(self.ordner, None)
        plan = addon_installation.plane(k)
        self.assertIn("gibt es nicht", plan["fehler"])
        plan = addon_installation.installiere(k, wow_laeuft=False)
        self.assertTrue(plan["fehler"])
        self.assertEqual(list(spiel.iterdir()), [])
        with self.assertRaises(schranke.SchreibSperre):
            schranke.lege_addons_ordner_an(spiel)
        with self.assertRaises(schranke.SchreibSperre):
            schranke.installiere_addon_datei(spiel / "Interface" / "AddOns" / "RobsHandel", "Kern.lua", b"x", ["Kern.lua"])
        with self.assertRaises(schranke.SchreibSperre):
            schranke.schreibe_datenordner(spiel / "Interface" / "AddOns" / "RobsHandelDaten", "Daten.lua", b"x", anlegen=True)
        self.assertEqual(list(spiel.iterdir()), [])

    def test_schranke_legt_nur_interface_und_addons_an(self):
        k, spiel = konfig_frisch(self.ordner)
        ziel = schranke.lege_addons_ordner_an(spiel)
        self.assertEqual(ziel, (spiel / "Interface" / "AddOns").resolve())
        self.assertEqual(sorted(p.name for p in spiel.iterdir()), ["Interface", "Wow.exe"])
        self.assertEqual(schranke.lege_addons_ordner_an(spiel), ziel)          # zweimal: nichts Neues

    def test_laufender_export_legt_nichts_an(self):
        k, spiel = konfig_frisch(self.ordner)
        with self.assertRaises(schranke.SchreibSperre):
            schranke.schreibe_datenordner(k.addon_daten_ordner, "Daten.lua", b"x")              # ohne anlegen (addon_export)
        with self.assertRaises(schranke.SchreibSperre):
            schranke.schreibe_addon_daten(k.addon_ordner, b"x", anlegen=True)
        self.assertFalse((spiel / "Interface").exists())

    def test_einzelne_dateien_legen_addons_im_spielordner_an(self):
        k, spiel = konfig_frisch(self.ordner, "WTF")
        schranke.installiere_addon_datei(k.addon_ordner, "Kern.lua", b"-- x\n", ["Kern.lua"])
        self.assertTrue((spiel / "Interface" / "AddOns" / "RobsHandel" / "Kern.lua").is_file())

    def test_interface_als_datei_bricht_ab(self):
        k, spiel = konfig_frisch(self.ordner)
        (spiel / "Interface").write_bytes(b"")
        self.assertTrue(addon_installation.plane(k)["fehler"])
        with self.assertRaises((schranke.SchreibSperre, OSError)):
            schranke.lege_addons_ordner_an(spiel)

    def test_fremder_ordner_mit_falschem_spielordner(self):
        """Der Spielordner aus den Einstellungen und der Ordner ueber Interface\\AddOns muessen derselbe sein."""
        k, spiel = konfig_frisch(self.ordner)
        anderer = self.ordner / "anderer"
        anderer.mkdir()
        (anderer / "Wow.exe").write_bytes(b"")
        with mock.patch.object(type(k), "addon_ordner", new_callable=mock.PropertyMock, return_value=anderer / "Interface" / "AddOns" / "RobsHandel"):
            self.assertTrue(addon_installation.plane(k)["fehler"])
        self.assertFalse((anderer / "Interface").exists())


if __name__ == "__main__":
    unittest.main()
