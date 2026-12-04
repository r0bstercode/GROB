"""S15 angeschlossen: Seite "Aktivitaeten" zeigt die weiteren Zonen einer Runde mit Anteil und hat das Feld "Zone korrigieren"
(POST /runde_korrektur mit art=zone, leer = zuruecknehmen); im Addon nutzen GrobAktivitaeten.lua und GildeRunden.lua die Zone der
Taetigkeit (RH.RundeZone aus Journal.lua) statt des Startorts. Beispieldaten nur im Test (Start in Orgrimmar, geangelt in Mount Hyjal).
"""

import re
import unittest
import urllib.parse
import urllib.request

from handel.auswertung import journal
from handel.fenster import aktivitaetenseiten, server
from handel.sammler import addon
from tests import hilfe
from tests.test_grob_fenster import funktionen, ohne_kommentare, text
from tests.test_journal import ROB, T0, lua
from tests.test_rundenzone import HYJAL, ORG, angeln
from tests.test_ux_analysen import pruefe

JETZT = T0 + 20000


class SeiteAktivitaeten(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("rundenzone_seite")
        e = [(0, "ein", dict(ORG, login=1))] + angeln(1200, 2, dict(zone="Orgrimmar")) + angeln(1300, 6, HYJAL)
        addon.verarbeite(self.con, self.k, hilfe.gelesen(lua(e)), jetzt=JETZT)
        self.erste = self.con.execute("SELECT erste_nr FROM runde").fetchone()[0]

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def seite(self):
        html = aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, JETZT, "tok", "runden", {})
        pruefe(self, html, "Aktivitäten")
        return html

    def zone_formular(self, html):
        f = [x for x in re.findall(r"<form\b.*?</form>", html, flags=re.S) if "value='zone'" in x]
        self.assertEqual(len(f), 1)
        return f[0]

    def test_weitere_zone_mit_anteil_und_feld(self):
        html = self.seite()
        self.assertIn("Mount Hyjal · Nordrassil (auch Orgrimmar 25 %)", html)
        self.assertNotIn("von Hand gesetzt", html)
        f = self.zone_formular(html)
        for teil in ("method='post'", "action='/runde_korrektur'", "name='token' value='tok'", "name='charakter' value='%s'" % ROB,
                     "Zone korrigieren", "name='zone'", "value=''", "placeholder='Mount Hyjal'", "<button name='nr' value='%d'>Zone speichern</button>" % self.erste):
            self.assertIn(teil, f, teil)

    def test_von_hand_gesetzt(self):
        journal.korrigiere_zone(self.con, ROB, self.erste, "Ashenvale", JETZT)
        html = self.seite()
        self.assertIn("Ashenvale (auch Mount Hyjal 75 %, Orgrimmar 25 %), von Hand gesetzt", html)
        self.assertIn("value='Ashenvale'", self.zone_formular(html))

    def test_ohne_weitere_zone_kein_zusatz(self):
        journal.korrigiere_zone(self.con, ROB, self.erste, "", JETZT)
        with self.con:
            self.con.execute("DELETE FROM meta WHERE schluessel=?", (journal.ZONEN_MEHRERE,))
        html = self.seite()
        self.assertNotIn("(auch ", html)
        self.assertIn("Mount Hyjal · Nordrassil", html)

    def test_fremder_text_wird_maskiert(self):
        boese = "<script>x</script>'"
        journal.korrigiere_zone(self.con, ROB, self.erste, boese, JETZT)
        html = aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, JETZT, "tok", "runden", {})
        self.assertNotIn("<script>x", html)
        self.assertNotIn("value='<script", html)

    def test_formular_ueber_den_server(self):
        srv = server.starte(self.k, port=0)
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]

            def sende(**felder):
                felder.update(token=srv.token, charakter=ROB, art="zone", nr=str(self.erste))
                return urllib.request.urlopen(urllib.request.Request(basis + "/runde_korrektur", data=urllib.parse.urlencode(felder).encode(),
                                                                     method="POST"), timeout=10).read().decode("utf8")
            antwort = sende(zone="  Ashenvale ")
            self.assertIn("<title>Aktivitäten", antwort)                                # weitergeleitet auf die Seite
            self.assertEqual(self.con.execute("SELECT zone FROM runde").fetchone()[0], "Ashenvale")
            self.assertIn("von Hand gesetzt", antwort)
            sende(zone="")                                                               # leer: zurueckgenommen
            self.assertEqual(tuple(self.con.execute("SELECT zone, unterzone FROM runde").fetchone()), ("Mount Hyjal", "Nordrassil"))
            # teilen/verbinden laufen weiter wie bisher
            urllib.request.urlopen(urllib.request.Request(basis + "/runde_korrektur", data=urllib.parse.urlencode(dict(
                token=srv.token, charakter=ROB, art="verbinden", nr=str(self.erste))).encode(), method="POST"), timeout=10).read()
            self.assertEqual(self.con.execute("SELECT COUNT(*) FROM runde_korrektur WHERE art='verbinden'").fetchone()[0], 1)
        finally:
            srv.shutdown()
            srv.server_close()


class AddonZone(unittest.TestCase):
    def test_grob_aktivitaeten_zeigt_die_zone_der_taetigkeit(self):
        teile = dict(funktionen(ohne_kommentare(text("GrobAktivitaeten.lua"))))
        lauf = teile["LaufText"]
        self.assertNotIn("GetRealZoneText", lauf)
        self.assertIn("pcall(RH.RundeZone, r)", lauf)
        self.assertIn('TF("auch_zone", zweite, anteil)', lauf)
        roh = text("GrobAktivitaeten.lua")
        self.assertIn('auch_zone = "auch %s %d %%",', roh)
        self.assertIn('auch_zone = "also %s %d%%",', roh)

    def test_gilde_runden_merkt_keinen_startort(self):
        roh = ohne_kommentare(text("GildeRunden.lua"))
        self.assertNotIn("GetRealZoneText", roh)
        teile = dict(funktionen(roh))
        self.assertIn("db.lauf = { b = r.beginn }", teile["Pruefe"])
        self.assertIn("pcall(RH.RundeZone, r)", teile["Abschluss"])
        paket = teile["Paket"]
        self.assertNotIn("z2", paket)                                                  # zweite Zone bleibt lokal
        self.assertNotIn("za", paket)


if __name__ == "__main__":
    unittest.main()
