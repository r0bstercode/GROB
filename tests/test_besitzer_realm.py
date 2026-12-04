"""Forever liefert im Spiel mitunter keinen Realm: "Tom Eiche-" wird zum vollen Schluessel aus der Charaktertabelle."""

import unittest

from handel.sammler import addon, charaktere
from tests import hilfe


class BesitzerOhneRealm(unittest.TestCase):
    def test_name_ohne_realm_wird_aufgeloest_und_repariert(self):
        con, k, ordner = hilfe.neue_db("besitzer_realm")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        with con:
            charaktere.merke(con, "Tom Eiche", "PvP", 1, "test")
            con.execute("INSERT INTO liste (art, name, besitzer, angelegt, rev, geaendert) VALUES ('vorrat', 'x', 'Tom Eiche-', 1, 1, 1)")
        self.assertEqual(addon._besitzer(con, "Tom Eiche-"), "Tom Eiche-PvP")
        self.assertEqual(addon._besitzer(con, "Tom Eiche-PvP"), "Tom Eiche-PvP")
        self.assertEqual(addon._besitzer(con, ""), "account")
        self.assertEqual(addon._besitzer(con, "Unbekannt-"), "Unbekannt-")
        with con:
            addon.besitzer_reparieren(con)
        self.assertEqual(con.execute("SELECT besitzer FROM liste").fetchone()[0], "Tom Eiche-PvP")


if __name__ == "__main__":
    unittest.main()
