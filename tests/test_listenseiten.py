"""Bereich Listen im Fenster (doku\\Profile-Listen-Plan-2026-11-30.md P3): Seiten leer und mit Daten, Bearbeiten ueber POST,
Kosten der Vorschau (Server und dieselbe Regel wie das Skript), "+ Liste", Grabsteine unsichtbar, Charaktere von Hand, eigene
Vorlage, Sicherung ohne -shm/-wal, und die Regeln jeder Seite (ohne Skript lesbar, kein style=, keine fremden Adressen)."""

import re
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from handel import sicherung
from handel.auswertung import listen, vorlagen
from handel.fenster import handelnseiten, listenseiten as ls, seiten
from handel.sammler import charaktere
from tests.test_cockpit import text_zellen, wiederholte_wortfolgen, kacheln, textbloecke
from tests.test_listen import Grundlage
from tests.test_versorgung import ELIXIR, ERZ, T


def felder(**w):
    return {k: [str(v)] for k, v in w.items()}


class Seiten(Grundlage):
    def seite(self, reiter="", **q):
        html = ls.seite_listen(self.con, self.k, T, "tok", reiter, q)
        self.pruefe(html)
        return html

    def pruefe(self, html):
        self.assertIn("<title>Listen</title>", html)
        self.assertNotIn("Traceback", html)
        self.assertNotIn("konnte nicht", html)
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
        ohne = seiten.ohne_skript(html)
        self.assertNotIn("<script", ohne)
        self.assertNotRegex(ohne, r"\son\w+=|javascript:")
        self.assertNotIn(" style=", html)
        self.assertEqual(wiederholte_wortfolgen(text_zellen(html)), {}, "Wortfolge in mehr als drei Zellen")
        self.assertLessEqual(len([b for b in textbloecke(html) if len(b) > 200]), 1)
        self.assertLessEqual(len(kacheln(html)), 5)
        for form in re.findall(r"<form method='post'[^>]*>.*?</form>", html, flags=re.S):
            self.assertIn("name='token' value='tok'", form)

    def post(self, pfad, **w):
        art, wert = ls.verarbeite(self.con, self.k, pfad, felder(token="tok", **w), T, "tok")
        if art == "weiter":
            q = {k: v[0] for k, v in parse_qs(urlsplit(wert).query).items()}
            self.assertNotIn("Nicht gespeichert", q.get("m", ""), q.get("m"))
            return q
        self.pruefe(wert)
        return wert

    # ---- Seiten leer und mit Daten --------------------------------------------------------------------------------
    def test_alle_reiter_leer_und_mit_daten(self):
        for reiter in ("", "profile", "suche", "charaktere", "plus", "vorschau"):
            self.seite(reiter)
        w = self.wagen("Raid Freitag")
        listen.setze_zeile(self.con, w, ELIXIR, T, menge=10, kauflimit=5000)
        vorlagen.lege_profil_an(self.con, self.k, "krieger-tank", T, name="Tank", besitzer="account")
        html = self.seite()
        self.assertIn("Raid Freitag", html)
        self.assertIn("Neue Liste", html)
        html = self.seite(l=str(w))
        self.assertIn("name='i_0' value='%s'" % ELIXIR, html)
        self.assertIn("/liste_speichern", html)
        self.assertIn("Tank", self.seite("profile"))
        self.assertIn("Elixir", self.seite("suche", q="elixir"))
        self.assertIn("+ Liste", self.seite("suche", q="elixir"))
        self.assertIn("/liste_zeile", self.seite("plus", s=ELIXIR, n="3"))

    def test_alte_adressen_bleiben(self):
        from handel.fenster import server
        quelle = Path(server.__file__).read_text(encoding="utf8")
        self.assertIn('"/raidkorb?"', quelle)                                   # die Raid-Formulare melden sich weiter ueber /raidkorb ...
        self.assertEqual(seiten.ALT_ADRESSEN["/raidkorb"], "/versorgung?r=raidzettel")   # ... und die alte Adresse leitet zum Raidzettel
        self.assertIn("/versorgung", server.ANSICHTEN)
        self.assertEqual(server.ANSICHTEN["/listen"], ("listenseiten", "seite_listen"))
        self.assertEqual(server.LISTEN_WEGE, ls.WEGE_POST)
        self.assertIn("Listen", [b[1] for b in seiten.BEREICHE])

    # ---- Bearbeiten ueber POST --------------------------------------------------------------------------------------
    def test_liste_anlegen_bearbeiten_erledigen(self):
        q = self.post("/liste_neu", art="wagen", name="Onyxia 9.12.", besitzer="account", zweck="raid", frist="2026-12-09")
        lid = int(q["l"])
        self.post("/liste_zeile", s=ELIXIR, menge="4", liste=str(lid))
        self.post("/liste_speichern", l=str(lid), n="1", i_0=ELIXIR, menge_0="12", limit_0="1,5", prio_0="2")
        z = listen.offene_zeile(self.con, lid, ELIXIR)
        self.assertEqual((z["menge"], z["kauflimit"], z["prioritaet"]), (12, 15000, 2))
        html = self.seite(l=str(lid))
        self.assertIn("value='12'", html)
        # Nichts geaendert bleibt nichts geaendert
        q = self.post("/liste_speichern", l=str(lid), n="1", i_0=ELIXIR, menge_0="12", limit_0="1,5", prio_0="2")
        self.assertEqual(q["m"], "Nichts geändert.")
        # Falsche Eingabe: Meldung, keine Aenderung
        art, wert = ls.verarbeite(self.con, self.k, "/liste_speichern", felder(token="tok", l=lid, n=1, i_0=ELIXIR, menge_0="viele"), T, "tok")
        self.assertIn("Nicht gespeichert", parse_qs(urlsplit(wert).query)["m"][0])
        self.assertEqual(listen.offene_zeile(self.con, lid, ELIXIR)["menge"], 12)
        self.post("/liste_erledigt", l=str(lid))
        self.assertNotIn("Onyxia", "".join(l["name"] for l in listen.offene_listen(self.con, None, T)))

    def test_vorratsliste_min_ziel_max(self):
        lid = listen.lege_liste_an(self.con, "vorrat", "Kräuter", T)
        self.post("/liste_speichern", l=str(lid), n="1", i_0=ERZ, min_0="5", ziel_0="10", max_0="20")
        z = listen.offene_zeile(self.con, lid, ERZ)
        self.assertEqual((z["min"], z["ziel"], z["max"]), (5, 10, 20))
        art, wert = ls.verarbeite(self.con, self.k, "/liste_speichern", felder(token="tok", l=lid, n=1, i_0=ERZ, min_0="30", ziel_0="10"), T, "tok")
        self.assertIn("aufsteigen", parse_qs(urlsplit(wert).query)["m"][0])

    # ---- Grabsteine -------------------------------------------------------------------------------------------------
    def test_geloeschtes_bleibt_unsichtbar(self):
        lid = self.wagen("Weg damit")
        listen.setze_zeile(self.con, lid, ELIXIR, T, menge=3)
        listen.setze_zeile(self.con, lid, ERZ, T, menge=7)
        self.post("/liste_speichern", l=str(lid), n="2", i_0=ELIXIR, menge_0="3", x_0="1", i_1=ERZ, menge_1="7")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM liste_zeile WHERE liste_id=? AND geloescht IS NOT NULL", (lid,)).fetchone()[0], 1)
        html = self.seite(l=str(lid))
        self.assertNotIn("value='%s'" % ELIXIR, html)
        self.assertIn("value='%s'" % ERZ, html)
        self.post("/liste_loeschen", l=str(lid))
        self.assertNotIn("Weg damit", self.seite())

    # ---- Vorschau und Kosten ----------------------------------------------------------------------------------------
    def test_kosten_nach_preisstufen(self):
        p = dict(stufen=[(100, 5), (200, 5)], he=150, scan=True, mi=None)
        self.assertEqual(ls.kosten(8, p), (5 * 100 + 3 * 150, 0))               # nach der ersten Stufe ist der Haendler billiger
        self.assertEqual(ls.kosten(8, p, limit=120), (5 * 100, 3))               # Limit unter dem Haendler: drei bleiben offen
        self.assertEqual(ls.kosten(3, dict(stufen=[], scan=False, mi=300)), (900, 0))     # ohne Pruefung: Mindestpreis, geschaetzt
        self.assertEqual(ls.kosten(3, dict(stufen=[], scan=True, mi=300)), (0, 3))        # gepruefft und leer: kein Angebot
        self.assertEqual(ls.kosten(0, p), (0, 0))
        # Das Skript rechnet mit denselben Feldern
        for wort in ("kostenFuer", "data-stufen", "wagen"):
            self.assertIn(wort, seiten.SKRIPT)

    def test_vorschau_rechnet_eingaben_neu(self):
        q = dict(v="krieger-tank", w="2", c="account")
        vs = ls.vorschau(self.con, self.k, T, q)
        self.assertEqual(vs["fehler"], [])
        self.assertTrue(vs["zeilen"])
        z = next(x for x in vs["zeilen"] if x["item"] == ELIXIR)
        self.assertEqual(z["fehlt"], max(0, z["soll"] - z["frei"]))
        preise = ls.Preise(self.con, self.k, T)
        # Soll von Hand hoeher, Limit gesetzt, eine Zeile abgewaehlt
        ein = dict(zeilen=[dict(item=ELIXIR, an=True, soll=z["soll"] + 30, limit=None, weg="kaufen")]
                   + [dict(item=x["item"], an=False, soll=x["soll"], limit=None, weg=None) for x in vs["zeilen"] if x["item"] != ELIXIR],
                   neu=[])
        vs2 = ls.vorschau(self.con, self.k, T, q, ein)
        z2 = next(x for x in vs2["zeilen"] if x["item"] == ELIXIR)
        self.assertEqual(z2["soll"], z["soll"] + 30)
        erwartet = ls.kosten(z2["fehlt"], preise(ELIXIR), None)
        self.assertEqual((z2["kosten"], z2["rest"]), erwartet)
        self.assertEqual(vs2["summe"], z2["kosten"])                             # nur gewaehlte Zeilen zaehlen
        # Ueber das Formular: dieselbe Seite neu gerechnet, die Zeile mit den Stufen fuer das Skript
        f = dict(v="krieger-tank", w="2", c="account", n="1", it_0=ELIXIR, an_0="1", soll_0=str(z["soll"] + 30), lim_0="", weg_0="kaufen", ziel="rechnen")
        html = self.post("/profil_vorschau", **f)
        self.assertIn("value='%d'" % (z["soll"] + 30), html)
        self.assertIn("data-stufen", html)
        self.assertIn("data-summe", html)

    def test_vorschau_speichern_als_wagen_vorrat_und_vorlage(self):
        f = dict(v="krieger-tank", w="2", c="account", n="1", it_0=ELIXIR, an_0="1", soll_0="40", lim_0="2", weg_0="kaufen", name="Test")
        q = self.post("/profil_vorschau", ziel="wagen", **f)
        lid = int(q["l"])
        l = self.con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone()
        self.assertEqual(l["art"], "wagen")
        self.assertTrue(listen.offene_zeile(self.con, lid, ELIXIR)["menge"] > 0)
        q = self.post("/profil_vorschau", ziel="vorrat", **f)
        self.assertTrue(self.con.execute("SELECT 1 FROM liste WHERE id=? AND art='vorrat' AND profil_id IS NOT NULL", (int(q["l"]),)).fetchone())
        q = self.post("/profil_vorschau", ziel="vorlage", **f)
        eigene = [v for v in vorlagen.lade(self.k)["vorlagen"] if v["kennung"].startswith("eigen-")]
        self.assertEqual(len(eigene), 1)
        self.assertTrue((self.ordner / "vorlagen.toml").exists())

    def test_zwei_profile_zusammenfuehren(self):
        teile = [dict(item=ELIXIR, art="vorrat", menge=10), dict(item=ELIXIR, art="vorrat", menge=6), dict(item=ELIXIR, art="zusatz", menge=4)]
        aus = listen.zusammenfuehren(teile)
        self.assertEqual(aus[ELIXIR]["menge"], 14)

    # ---- "+ Liste" --------------------------------------------------------------------------------------------------
    def test_plus_liste(self):
        link = str(ls.plus_link(ELIXIR, 6))
        self.assertIn("/listen?r=plus", link.replace("&amp;", "&"))
        self.assertEqual(str(ls.plus_link("<b>")), "")
        q = self.post("/liste_zeile", s=ELIXIR, menge="6", liste="neu:wagen", name="Schnell")
        lid = int(q["l"])
        self.post("/liste_zeile", s=ELIXIR, menge="4", liste=str(lid), grenze="3")
        z = listen.offene_zeile(self.con, lid, ELIXIR)
        self.assertEqual((z["menge"], z["kauflimit"]), (10, 30000))
        # Auf Vorratslisten wird die Menge zum Mindestbestand
        v = listen.lege_liste_an(self.con, "vorrat", "Lager", T)
        self.post("/liste_zeile", s=ERZ, menge="9", liste=str(v))
        self.assertEqual(listen.offene_zeile(self.con, v, ERZ)["min"], 9)

    def test_plus_auf_anderen_seiten(self):
        self.assertIn("+ Liste", handelnseiten._plus_link("i:9206", 3))
        from handel.fenster import marktansicht
        html = marktansicht.seite_item(self.con, self.k, T, "tok", "", dict(s=ELIXIR, n="5"))
        self.assertIn("/listen?r=plus&amp;s=i%3A9206&amp;n=5", html)

    # ---- Charaktere -------------------------------------------------------------------------------------------------
    def test_charakter_von_hand(self):
        s = charaktere.merke(self.con, "Tom Eiche", "PvP", T, "syndicator", klasse="Krieger")
        self.con.commit()
        html = self.seite("charaktere")
        self.assertIn("Tom Eiche", html)
        self.post("/charakter", n="1", s_0=s, kl_0="", ra_0="Zwerg", fr_0="", lv_0="60", be_0="Bergbau 300/300")
        c = next(x for x in charaktere.sicht(self.con) if x["schluessel"] == s)
        self.assertEqual((c["rasse"], c["level"]), ("Zwerg", 60))
        self.assertTrue(c["berufe"])
        # Ein Import ueberschreibt die Korrektur nicht
        charaktere.merke(self.con, "Tom Eiche", "PvP", T + 1, "syndicator", rasse="Mensch")
        self.assertEqual(next(x for x in charaktere.sicht(self.con) if x["schluessel"] == s)["rasse"], "Zwerg")


class Sicherung(unittest.TestCase):
    def test_keine_shm_wal_reste(self):
        from tests import hilfe
        con, k, ordner = hilfe.neue_db("sicherung_reste")
        try:
            ziel = ordner / "sicherung"
            ziel.mkdir(exist_ok=True)
            for rest in ("alt.neu-shm", "alt.neu-wal"):
                (ziel / rest).write_bytes(b"x")
            sicherung._raeume_neben(ziel / "x.neu")
            self.assertEqual(sorted(p.name for p in ziel.iterdir()), [])
        finally:
            hilfe.raeume_auf(con, ordner)


if __name__ == "__main__":
    unittest.main()
