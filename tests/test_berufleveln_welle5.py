"""Beruf leveln, Welle 5 (04.12.2026): vorsichtiger Rueckverkauf (eigener Anteil am Wochenabsatz, duenne, alte und geschaetzte Preise
gekennzeichnet), Rezepte mit Abklingzeit nicht im Weg, Lehrer-Raenge mit vermuteter Charakterstufe und Warnung, keine "Tool"-Woerter."""

import unittest
from unittest import mock

from handel.auswertung import berufleveln as bl
from handel.sammler import charaktere
from tests import test_listenseiten as tls
from tests.test_berufleveln import Basis
from tests.test_versorgung import T


def zeile(**kw):
    m = dict(item="i:1", name="Stoff", N=10000, H=1000, vq=0.8, vpt=4.0, bop=False, zeiten={"N": T}, guete={"N": "gemessen", "vpt": "gemessen"},
             herkunft={"N": "tsm"})
    m.update(kw)
    return m


class Rueckverkauf(unittest.TestCase):
    def test_eigener_anteil_am_wochenabsatz(self):
        # 4 je Tag, 7 Tage, ein Viertel: 7 Stueck im AH, der Rest zum Haendlerpreis
        self.assertEqual(bl.ah_menge(zeile(), 50), 7)
        self.assertEqual(bl.ah_menge(zeile(), 3), 3)
        voll = bl.verkaufswert(zeile(), 7)
        self.assertEqual(bl.verkaufswert(zeile(), 50), voll + 43 * 1000)
        self.assertLess(voll, 7 * 10000 * 0.85)                         # 85 % des Normalpreises, minus Provision und Gebuehren
        # ohne Tageszahl, gebunden oder zu wenig Absatz: nur der Haendler
        self.assertEqual(bl.verkaufswert(zeile(vpt=None), 5), 5000)
        self.assertEqual(bl.verkaufswert(zeile(bop=True), 5), 5000)
        self.assertEqual(bl.ah_menge(zeile(vpt=0.5), 5), 0)
        self.assertEqual(bl.verkaufswert(zeile(vpt=0.5), 5), 5000)

    def test_unsicher_gekennzeichnet(self):
        p = bl.rueck_posten(zeile(), 10, T)
        self.assertEqual((p["menge"], p["ah"], p["unsicher"], p["quelle"], p["alter"]), (10, 7, [], "tsm", 0))
        self.assertEqual(bl.rueck_posten(zeile(vpt=0.9), 10, T)["unsicher"], ["duenn"])
        self.assertEqual(bl.rueck_posten(zeile(), 10, T + 9 * 86400)["unsicher"], ["alt"])
        self.assertEqual(bl.rueck_posten(zeile(guete={"N": "geschaetzt"}), 10, T)["unsicher"], ["geschaetzt"])
        # nur Haendler: sicher, nichts zu kennzeichnen
        self.assertEqual(bl.rueck_posten(zeile(vpt=0.5, zeiten={"N": T - 99 * 86400}), 10, T)["unsicher"], [])


class Raenge(unittest.TestCase):
    def test_noetige_raenge(self):
        self.assertEqual([r["ab"] for r in bl.raenge_noetig(1, 300, 75)], [75, 150, 225])
        self.assertEqual([r["ab"] for r in bl.raenge_noetig(1, 300, 150)], [150, 225])
        self.assertEqual([r["ab"] for r in bl.raenge_noetig(200, 225, 225)], [])
        self.assertEqual([r["ab"] for r in bl.raenge_noetig(55, 85)], [75])
        self.assertEqual([r["ab"] for r in bl.raenge_noetig(1, 60, gelernt=False)], [0])

    def test_texte(self):
        rr = bl.raenge_noetig(1, 300, 75)
        self.assertEqual(bl.rang_zeile(rr), "Ränge (vermutet): Geselle ab 75 (Level 10), Experte ab 150 (Level 20), Fachmann ab 225 (Level 35)")
        self.assertIn("ungeprüft", bl.rang_text(rr))
        self.assertIn("Rangkosten beim Lehrer nicht eingerechnet", bl.rang_text(rr))
        self.assertEqual(bl.stufe_warnung(rr, 23), "Achtung: Level 23 reicht nicht. Rang Fachmann ab Skill 225 braucht vermutlich Level 35.")
        self.assertEqual(bl.stufe_warnung(rr, 60), "")
        self.assertEqual(bl.stufe_warnung(rr, None), "")
        self.assertEqual(bl.rang_text([]), "")


class Rechnung(Basis):
    def test_raenge_und_warnung_in_der_rechnung(self):
        with self.con:
            charaktere.merke(self.con, "Rob", "PvP", T, "test", level=8)
        erg = self.rechne(55, 85)
        self.assertEqual(erg["stufe"], 8)
        self.assertEqual([r["ab"] for r in erg["raenge"]], [75])
        self.assertEqual(erg["warnungen"], ["Achtung: Level 8 reicht nicht. Rang Geselle ab Skill 75 braucht vermutlich Level 10."])
        self.assertTrue(any(h.startswith("Ränge (vermutet): Geselle ab 75 (Level 10)") for h in erg["hinweise"]))

    def test_abklingzeit_nicht_im_weg(self):
        ohne = self.rechne(1, 30)
        self.assertEqual({s["rezept"]["name"] for s in ohne["schritte"]}, {"Billig"})
        with mock.patch.object(bl, "ABKLINGZEIT", {"Billig"}):
            erg = self.rechne(1, 30)
        self.assertNotIn("Billig", {s["rezept"]["name"] for s in erg["schritte"]})
        self.assertTrue(any("Abklingzeit" in h and "Billig" in h for h in erg["hinweise"]), erg["hinweise"])
        self.assertTrue(bl.hat_abklingzeit(dict(zauber=1, name="Transmute: Arcanite")))
        self.assertTrue(bl.hat_abklingzeit(dict(zauber=1, name="Mooncloth")))
        self.assertFalse(bl.hat_abklingzeit(dict(zauber=1, name="Bolt of Runecloth")))

    def test_spalte_mit_posten(self):
        erg = self.rechne(1, 30)
        sp = bl.spalte(self.markt, "300", erg, jetzt=T)
        self.assertEqual(sp["rueckverkauf"], sum(x["wert"] for x in sp["rueck_posten"]))
        self.assertEqual(sp["rueckverkauf"], bl.rueckverkauf(self.markt, erg))
        self.assertGreaterEqual(sp["rueck_unsicher"], 0)

    def test_kein_tool_in_den_hinweisen(self):
        with self.con:
            self.con.execute("DELETE FROM rezept_alle")
        erg = self.rechne(1, 30)
        self.assertTrue(erg["hinweise"])
        for h in erg["hinweise"]:
            self.assertNotIn("Tool", h)


class Seite(Basis):
    seite, pruefe = tls.Seiten.seite, tls.Seiten.pruefe

    def test_seite_zeigt_raenge_warnung_und_rueckverkauf(self):
        from tests.test_berufsvorlage import lage
        with self.con:
            charaktere.merke(self.con, "Rob", "PvP", T, "test", level=8)
        with lage(10 ** 7):
            html = self.seite("beruf", bc="%s|alchemy" % self.c, zl="300")
        self.assertIn("Achtung: Level 8 reicht nicht. Rang Geselle ab Skill 75 braucht vermutlich Level 10.", html)
        self.assertIn("Ränge (vermutet): Geselle ab 75 (Level 10)", html)
        self.assertIn("Rangkosten beim Lehrer nicht eingerechnet", html)
        self.assertIn("ein Viertel dessen, was ein Auktionshaus", html)
        self.assertIn("Rückverkauf (bis 300), größte Posten: ", html)
        teil = html[html.index("<h2>Für Beruf leveln einkaufen"):]
        self.assertNotIn("Tool", teil[:teil.index("<footer")] if "<footer" in teil else teil)     # Navigation und Fuss gehoeren anderen


if __name__ == "__main__":
    unittest.main()
