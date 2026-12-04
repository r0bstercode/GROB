"""Speicherung der Tabelle entscheidung (1.12.2026): die grossen JSON-Spalten (eingaben, alternativen, gewaehlt, annahmen) gehen
zlib-komprimiert als BLOB hinein; alte Zeilen mit JSON-Text bleiben lesbar. Alle Leser (halte.lies/letzte/letzte_alle, engine.offene,
posten_urteile, Ausgang, Hysterese) liefern fuer beide Formen dasselbe.
"""

import json
import unittest

from handel.auswertung import engine
from handel.auswertung.engine import halte

from tests import test_engine as te

T0, TAG, ORB = te.T0, te.TAG, te.ORB
GROSS = ("eingaben", "alternativen", "gewaehlt", "annahmen")


class Packen(unittest.TestCase):

    def test_rundreise(self):
        for x in (dict(preise={ORB: dict(akt=72300, zeit=T0)}, liste=list(range(200)), text="Grüße äöü ß"), [dict(name="verkaufen", wert=5)] * 30,
                  [], {}, None, "kurz"):
            p = halte._packe(x)
            self.assertEqual(json.loads(halte._text(p)), x)
            self.assertEqual(halte._text(p), halte._j(x))          # derselbe Text wie vorher, nur verpackt

    def test_klein_bleibt_text_gross_wird_blob(self):
        self.assertIsInstance(halte._packe([]), str)               # komprimiert waere laenger
        p = halte._packe(dict(preise={"i:%d" % i: dict(akt=i * 100, zeit=T0) for i in range(50)}))
        self.assertIsInstance(p, bytes)

    def test_alter_text_und_leer(self):
        self.assertEqual(halte._text('{"a": 1}'), '{"a": 1}')
        self.assertIsNone(halte._text(None))
        self.assertEqual(halte._text(memoryview(halte._packe(list(range(100))))), halte._j(list(range(100))))


class MitDatenbank(unittest.TestCase):
    setUp = te.MitDatenbank.setUp
    tearDown = te.MitDatenbank.tearDown
    preis = te.MitDatenbank.preis

    def als_alt(self):
        """Schreibt alle Zeilen ins alte Format zurueck (JSON-Text statt BLOB), wie vor dem 1.12.2026 gespeichert."""
        with self.con:
            for z in self.con.execute("SELECT id, %s FROM entscheidung" % ", ".join(GROSS)).fetchall():
                self.con.execute("UPDATE entscheidung SET %s WHERE id=?" % ", ".join("%s=?" % k for k in GROSS),
                                 tuple(halte._text(z[k]) for k in GROSS) + (z["id"],))

    def typen(self):
        return {t for k in GROSS for (t,) in self.con.execute("SELECT DISTINCT typeof(%s) FROM entscheidung" % k)}

    def leser(self, jetzt):
        return dict(letzte=halte.letzte(self.con, ORB), alle=halte.letzte_alle(self.con), offen=halte.letzte_alle(self.con, jetzt),
                    offene=engine.offene(self.con, self.k, jetzt), urteile=engine.posten_urteile(self.con, self.k, jetzt))

    def test_neu_komprimiert_und_gleich_gelesen(self):
        d = engine.rechne(self.con, self.k, self.jetzt, ORB)
        engine.lauf(self.con, self.k, self.jetzt)
        self.assertIn("blob", self.typen())
        z = halte.letzte(self.con, ORB)
        for k in ("eingaben", "alternativen", "annahmen"):
            self.assertEqual(z[k], json.loads(halte._j(d[k])))     # verlustfrei: dasselbe wie die Rechnung (nach JSON)
        self.assertEqual((z["wirkung"], z["urteil"], z["mix"]), (d["wirkung"], d["urteil"], json.loads(halte._j(d["mix"]))))

    def test_alte_zeilen_lesen_dasselbe(self):
        engine.lauf(self.con, self.k, self.jetzt)
        with self.con:
            self.preis(T0 + 600, 72000)
        engine.lauf(self.con, self.k, self.jetzt + 1200)          # zweite Zeile (ersetzt die erste)
        neu = self.leser(self.jetzt + 1300)
        roh_neu = [dict(z) for z in self.con.execute("SELECT * FROM entscheidung ORDER BY id")]
        self.als_alt()
        self.assertEqual(self.typen(), {"text"})
        self.assertEqual(self.leser(self.jetzt + 1300), neu)
        # die Zeilen selbst: bis auf die Form der grossen Spalten gleich
        for a, b in zip(roh_neu, (dict(z) for z in self.con.execute("SELECT * FROM entscheidung ORDER BY id"))):
            for k in a:
                self.assertEqual(halte._text(a[k]) if k in GROSS else a[k], b[k], k)

    def test_gemischt_hysterese_und_ausgang(self):
        engine.lauf(self.con, self.k, self.jetzt)
        self.als_alt()                                             # die offene Zeile ist alt (Text)
        e = engine.lauf(self.con, self.k, self.jetzt + 60)        # gleiche Eingaben: die alte Zeile wird gelesen und gilt weiter
        self.assertEqual((e["neu"], e["gleich"], e["fehler"]), (0, 1, []))
        with self.con:
            self.preis(T0 + 600, 72000)
        e = engine.lauf(self.con, self.k, self.jetzt + 1200)      # neue Zeile (BLOB) mit ersetzt_id auf die alte
        self.assertEqual((e["neu"], e["fehler"]), (1, []))
        z = self.con.execute("SELECT id, ersetzt_id, typeof(eingaben) t FROM entscheidung ORDER BY id").fetchall()
        self.assertEqual([x["t"] for x in z], ["text", "blob"])
        self.assertEqual(z[1]["ersetzt_id"], z[0]["id"])
        with self.con:
            self.preis(T0 + 6 * TAG, 80000)
        self.assertEqual(halte.ausgang(self.con, self.k, T0 + 8 * TAG + 60), 2)   # Ausgang fuer beide Formen
        for a in self.con.execute("SELECT * FROM entscheidung"):
            self.assertIn('"nachher": 80000', a["ausgang_preis"])                  # Ausgangsspalten bleiben Text

    def test_kaputter_blob_wie_kaputter_text(self):
        engine.lauf(self.con, self.k, self.jetzt)
        with self.con:
            self.con.execute("UPDATE entscheidung SET annahmen=?", (b"keine zlib-Daten",))
        self.assertIsNone(halte.letzte(self.con, ORB)["annahmen"])


if __name__ == "__main__":
    unittest.main()
