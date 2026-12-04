"""Merkzettel fuer einen Rechenlauf (handel.rechenlauf): gilt nur innerhalb von einmal(), ist danach weg, auch nach einer Ausnahme,
und kein Ergebnis reicht in den naechsten Lauf. Dazu: kopie schuetzt das gemerkte Ergebnis vor Aenderungen der Aufrufer, und
addon_export.baue rechnet in einem Lauf."""

import threading
import unittest

from handel import rechenlauf
from handel.auswertung import rechnen


class Zaehler:
    def __init__(self):
        self.n = 0


Z = Zaehler()


@rechenlauf.gemerkt
def doppelt(x, faktor=2):
    Z.n += 1
    return [x * faktor]


@rechenlauf.gemerkt(kopie=True)
def tabelle(con, profil=None):
    Z.n += 1
    return dict(con=con, zeilen=[dict(a=1)], profil=profil)


@rechenlauf.gemerkt
def scheitert(x):
    Z.n += 1
    raise ValueError(x)


@rechenlauf.gemerkt(kopie=True)
def unkopierbar():
    Z.n += 1
    return [threading.Lock()]


class Merkzettel(unittest.TestCase):
    def setUp(self):
        Z.n = 0

    def test_ohne_lauf_rechnet_jeder_aufruf(self):
        self.assertFalse(rechenlauf.aktiv())
        a, b = doppelt(3), doppelt(3)
        self.assertEqual((a, b, Z.n), ([6], [6], 2))
        self.assertIsNot(a, b)
        self.assertEqual(rechenlauf.anzahl(), 0)

    def test_im_lauf_einmal_je_argumentsatz(self):
        with rechenlauf.einmal():
            self.assertTrue(rechenlauf.aktiv())
            a = doppelt(3)
            self.assertIs(doppelt(3), a)
            self.assertIs(doppelt(3, 2), a)                 # Vorgabe ergaenzt: derselbe Aufruf
            self.assertIs(doppelt(x=3), a)
            self.assertEqual(doppelt(3, 3), [9])            # anderes Argument: neu gerechnet
            self.assertEqual(doppelt(3.0), [6.0])           # 3.0 ist nicht 3 (Typ zaehlt)
            self.assertEqual(Z.n, 3)
            self.assertEqual(rechenlauf.anzahl(), 3)

    def test_nach_dem_lauf_leer_und_kein_uebertrag(self):
        with rechenlauf.einmal():
            a = doppelt(4)
        self.assertFalse(rechenlauf.aktiv())
        self.assertEqual(rechenlauf.anzahl(), 0)
        with rechenlauf.einmal():
            b = doppelt(4)
            self.assertIsNot(b, a)                          # der zweite Lauf rechnet selbst
        self.assertEqual(Z.n, 2)
        self.assertIsNot(doppelt(4), b)                     # und ohne Lauf ohnehin

    def test_ausnahme_im_lauf_raeumt_auf(self):
        with self.assertRaises(RuntimeError):
            with rechenlauf.einmal():
                doppelt(5)
                raise RuntimeError("weg")
        self.assertFalse(rechenlauf.aktiv())
        self.assertEqual(rechenlauf.anzahl(), 0)
        with rechenlauf.einmal():
            doppelt(5)
        self.assertEqual(Z.n, 2)

    def test_ausnahme_wird_nicht_gemerkt(self):
        with rechenlauf.einmal():
            for _ in range(2):
                with self.assertRaises(ValueError):
                    scheitert(1)
            self.assertEqual(rechenlauf.anzahl(), 0)
        self.assertEqual(Z.n, 2)

    def test_verschachtelt_gilt_der_aeussere(self):
        with rechenlauf.einmal():
            a = doppelt(6)
            with rechenlauf.einmal():
                self.assertIs(doppelt(6), a)
            self.assertTrue(rechenlauf.aktiv())             # der innere Block beendet den aeusseren nicht
            self.assertIs(doppelt(6), a)
        self.assertFalse(rechenlauf.aktiv())
        self.assertEqual(Z.n, 1)

    def test_kopie_schuetzt_vor_aenderungen(self):
        con = object()
        with rechenlauf.einmal():
            a = tabelle(con)
            a["zeilen"][0]["a"] = 99
            a["neu"] = 1
            b = tabelle(con)
            self.assertEqual(b["zeilen"], [dict(a=1)])
            self.assertNotIn("neu", b)
            self.assertIs(b["con"], con)                    # Argumente werden nicht kopiert
            b["zeilen"].append(2)
            self.assertEqual(tabelle(con)["zeilen"], [dict(a=1)])
        self.assertEqual(Z.n, 1)

    def test_kleine_dicts_nach_inhalt_andere_nach_identitaet(self):
        con = object()
        with rechenlauf.einmal():
            tabelle(con, dict(id=1, name="P"))
            tabelle(con, dict(id=1, name="P"))              # gleicher Inhalt, anderes dict: Treffer
            self.assertEqual(Z.n, 1)
            tabelle(con, dict(id=2, name="P"))
            tabelle(object())                               # andere Verbindung
            self.assertEqual(Z.n, 3)
            gross = dict(liste=list(range(rechenlauf.KLEIN + 1)))
            tabelle(con, gross)
            tabelle(con, dict(liste=list(range(rechenlauf.KLEIN + 1))))   # zu gross: nach Identitaet, also neu
            tabelle(con, gross)
            self.assertEqual(Z.n, 5)

    def test_nicht_kopierbar_wird_nicht_gemerkt(self):
        with rechenlauf.einmal():
            unkopierbar()
            unkopierbar()
            self.assertEqual(rechenlauf.anzahl(), 0)
        self.assertEqual(Z.n, 2)

    def test_anderer_thread_sieht_den_lauf_nicht(self):
        gesehen = []
        with rechenlauf.einmal():
            doppelt(7)
            t = threading.Thread(target=lambda: gesehen.append((rechenlauf.aktiv(), doppelt(7))))
            t.start()
            t.join()
        self.assertEqual(gesehen, [(False, [14])])
        self.assertEqual(Z.n, 2)

    def test_quote_laesst_sich_kopieren(self):
        import copy
        q = rechnen.Quote(0.4, 5, 3)
        k = copy.deepcopy(q)
        self.assertEqual((float(k), k.verkauft, k.abgelaufen, k.p), (0.4, 5, 3, q.p))


class ExportImLauf(unittest.TestCase):
    def test_baue_rechnet_in_einem_lauf_und_raeumt_auf(self):
        from unittest import mock
        from handel import addon_export
        gesehen = []
        Z.n = 0

        def _baue(con, konfig, jetzt, zettel):
            gesehen.append(rechenlauf.aktiv())
            doppelt(1)
            doppelt(1)
            raise RuntimeError("Abbruch im Export")
        with mock.patch.object(addon_export, "_baue", _baue):
            with self.assertRaises(RuntimeError):
                addon_export.baue(None, None, 0)
        self.assertEqual(gesehen, [True])
        self.assertFalse(rechenlauf.aktiv())
        self.assertEqual((Z.n, rechenlauf.anzahl()), (1, 0))


if __name__ == "__main__":
    unittest.main()
