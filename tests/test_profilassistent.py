"""Profilassistent im Spiel (Gesamtreview B7, Addon 0.24.0): Export der Vorlagen mit Vorschaudaten, Rechnung des Addons gleich der
des Programms, Aenderungen neues_profil / profil_setze (einmal, generationsfest, Konflikte sichtbar), Auffuell-Wagen mit fuer,
fehlendes Gold zurueckgestellter Kaufzeilen (fg)."""

import math
from unittest import mock

from handel import addon_export
from handel.auswertung import listen, vorlagen
from handel.sammler import addon, lua_tabelle
from tests.test_listen import ELIXIR, T, Grundlage

ELIXIR_ID = int(ELIXIR.split(":")[1])           # Elixir of Greater Strength, Platz Staerke, Abendregel: 3 h / 60 min + 3 Tode = 6
JUJU_ID = 12451                                 # Juju Power, Platz Staerke, gebunden, Verbrauch 0: die Alternative
STEIN = "i:13455"                               # Greater Stoneshield Potion: raid 3, farmen 1 (5 Stunden je Woche)
ICH = "Tom Eiche-PvP"


def addon_ziel(vorlage, aktivitaet, abende, item):
    """Was das Addon fuer ein Item rechnet (Fenster.lua, Assi.Soll): fz oder ceil(a * N + r * zw)."""
    if "fz" in item:
        return item["fz"]
    a, r = (item.get("v") or {}).get(aktivitaet, (0, 0))
    return max(0, math.ceil(a * abende + r * vorlage["zw"] - 1e-6))


class Export(Grundlage):
    def test_vorlagen_hin_und_zurueck(self):
        d = addon_export.baue(self.con, self.k, T + 10)
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(d))["RobsHandelDaten"]
        vv = {v["k"]: v for v in addon._liste(zurueck["vorlagen"])}
        # Seit CA3 gibt es 28 Klassenvorlagen mehr; ins Spiel gehen höchstens MAX_VORLAGEN, die drei alten immer zuerst.
        self.assertLessEqual({"krieger-tank", "leer", "magier-raid"}, set(vv))
        self.assertLessEqual(len(vv), addon_export.MAX_VORLAGEN)
        krieger, magier = vv["krieger-tank"], vv["magier-raid"]
        self.assertEqual((krieger["kl"], krieger["g"], magier["kl"], magier["g"]), ("WARRIOR", 1, "MAGE", 0))
        self.assertEqual([a["k"] for a in krieger["akt"]], ["raid", "farmen"])
        self.assertFalse(vv["leer"]["items"])                                          # leere Lua-Tabelle
        items = {i["id"]: i for i in krieger["items"]}
        self.assertIn(ELIXIR_ID, items)
        self.assertEqual(items[ELIXIR_ID]["v"]["raid"], [6, 0])                     # Abendregel als Hauptaktivitaet
        self.assertNotIn("v", items[JUJU_ID])                                         # Alternative ohne Verbrauch
        self.assertEqual(items[JUJU_ID]["h"], "farmen")
        self.assertTrue(all(i["g"] == 0 for i in magier["items"]))                   # ungepruefte Vorlage: kein Item geprueft
        # Preise und Bestand fuer die Vorschau, auch ohne Liste
        preise = zurueck["vorlagePreise"]
        self.assertIn(ELIXIR_ID, preise)
        self.assertIn(preise[ELIXIR_ID]["w"], ("gemessen", "geschaetzt", "veraltet", "Haendler", "kein Angebot", "keine Daten"))
        self.assertGreater(zurueck["listenBestand"][ELIXIR_ID]["g"], 0)
        self.assertIsInstance(addon._liste(zurueck["charaktere"]), list)
        self.assertLess(len(addon_export.als_lua(d)), 400000)                          # Daten.lua bleibt klein

    def test_rechnung_des_addons_gleich_der_des_tools(self):
        vv = {v["k"]: v for v in addon_export.vorlagenliste(self.con, self.k, T)[0]}
        krieger = vv["krieger-tank"]
        for aktivitaet, abende in (("raid", 1), ("raid", 2), ("raid", 4), ("raid", 8), ("farmen", 4)):
            with self.subTest(aktivitaet=aktivitaet, abende=abende):
                n = addon.wende_listen_an(self.con, [(T + abende, abende * 10 + len(aktivitaet), "Tom Eiche",
                                                      dict(op="neues_profil", tid="A|%s|%d%s|g1" % (ICH, abende, aktivitaet), vorlage="krieger-tank",
                                                           name="Tank %d" % abende, besitzer=ICH, aktivitaet=aktivitaet, abende=abende))], T + 50, self.k)
                self.assertEqual(n, {"angenommen": 1})
                lid = self.con.execute("SELECT id FROM liste WHERE temp_id=?", ("A|%s|%d%s|g1" % (ICH, abende, aktivitaet),)).fetchone()[0]
                tool = {v["item"]: v["ziel"] for v in listen._vorratszeilen(self.con, self.k, T + 60) if v["liste_id"] == lid}
                for it in krieger["items"]:
                    self.assertEqual(addon_ziel(krieger, aktivitaet, abende, it), tool.get("i:%d" % it["id"], 0), it["n"])
        self.assertEqual(addon_ziel(krieger, "raid", 4, {"v": {"raid": [3, 5]}}), 22)  # Stoneshield: 3 je Abend x 4 + 5 Farmstunden x 2 Wochen


class Profilaenderung(Grundlage):
    def neu(self, nr, zeit, tid, **felder):
        d = dict(op="neues_profil", tid=tid, vorlage="krieger-tank", name="Tank", besitzer=ICH, aktivitaet="raid", abende=4)
        d.update(felder)
        return (zeit, nr, "Tom Eiche", d)

    def test_neues_profil_zweimal_ist_einmal(self):
        x = self.neu(5, T + 100, "A|%s|5|g1" % ICH)
        self.assertEqual(addon.wende_listen_an(self.con, [x], T + 200, self.k), {"angenommen": 1})
        self.assertEqual(addon.wende_listen_an(self.con, [x], T + 300, self.k), {"schon da": 1})            # derselbe Eintrag noch einmal
        nochmal = self.neu(6, T + 110, "A|%s|5|g1" % ICH)                                                       # andere nr, gleiche tid
        self.assertEqual(addon.wende_listen_an(self.con, [nochmal], T + 300, self.k), {"angenommen": 1})
        self.assertEqual(len(vorlagen.profile(self.con)), 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM liste WHERE art='vorrat'").fetchone()[0], 1)
        p = vorlagen.profile(self.con)[0]
        self.assertEqual((p["besitzer"], p["aktivitaet"], p["einheiten_je_woche"]), (ICH, "raid", 2))           # 4 Abende / 2 Zielwochen
        # Export: ids loest die tid auf, die Liste traegt Vorlage und Abende
        lst = addon_export.listen(self.con, self.k, T + 400)
        lid = lst["ids"]["A|%s|5|g1" % ICH]
        l = next(x for x in lst["listen"] if x["id"] == lid)
        self.assertEqual((l["vorlage"], l["aktivitaet"], l["abende"], l["besitzer"]), ("krieger-tank", "raid", 4, ICH))

    def test_alte_generation(self):
        """Gleiche nr aus einer neuen Datenablage: eigene tid, eigenes Profil. Der alte Eintrag noch einmal: nichts."""
        alt = (T + 100, 5, "Tom Eiche", dict(op="neues_profil", vorlage="krieger-tank", name="Alt", besitzer=ICH, abende=2), "alt1")
        self.assertEqual(addon.wende_listen_an(self.con, [alt], T + 200, self.k), {"angenommen": 1})
        neu = (T + 900, 5, "Tom Eiche", dict(op="neues_profil", vorlage="krieger-tank", name="Neu", besitzer=ICH, abende=2), "neu2")
        self.assertEqual(addon.wende_listen_an(self.con, [neu, alt], T + 1000, self.k), {"angenommen": 1, "schon da": 1})
        self.assertEqual(sorted(t[0] for t in self.con.execute("SELECT temp_id FROM liste")), ["A|Tom Eiche|5|alt1", "A|Tom Eiche|5|neu2"])
        # Ein spaeter wiederkehrender Eintrag der alten Ablage mit neuer Zeit, aber derselben tid, legt nichts an.
        wieder = (T + 950, 9, "Tom Eiche", dict(op="neues_profil", tid="A|Tom Eiche|5|alt1", vorlage="krieger-tank", abende=2), "neu2")
        addon.wende_listen_an(self.con, [wieder], T + 1100, self.k)
        self.assertEqual(len(vorlagen.profile(self.con)), 2)

    def test_posten_und_ohne(self):
        tid = "A|%s|7|g1" % ICH
        x = self.neu(7, T + 100, tid, posten=[dict(item=JUJU_ID, ziel=20, min=10, max=40, eigen=1), dict(item=int(STEIN.split(":")[1]), ziel=22, min=11, max=44)],
                     ohne=[ELIXIR_ID])
        self.assertEqual(addon.wende_listen_an(self.con, [x], T + 200, self.k), {"angenommen": 1})
        lid = self.con.execute("SELECT id FROM liste WHERE temp_id=?", (tid,)).fetchone()[0]
        offen = {z["item"]: z for z in listen.zeilen(self.con, lid)}
        self.assertNotIn(ELIXIR, offen)                                                     # Alternative gewaehlt: Elixier geloescht
        self.assertEqual((offen["i:%d" % JUJU_ID]["ziel"], offen["i:%d" % JUJU_ID]["min"]), (20, 10))
        self.assertIsNone(offen[STEIN]["ziel"])                                             # ohne eigen: gerechnet
        tool = {v["item"]: v["ziel"] for v in listen._vorratszeilen(self.con, self.k, T + 300) if v["liste_id"] == lid}
        self.assertEqual((tool["i:%d" % JUJU_ID], tool[STEIN]), (20, 22))
        self.assertNotIn(ELIXIR, tool)
        # profil_setze: 8 Abende, das Elixier zurueck (neue Zeile, gerechnet), Juju raus
        s = (T + 400, 8, "Tom Eiche", dict(op="profil_setze", liste=tid, abende=8, posten=[dict(item=ELIXIR_ID, ziel=48)], ohne=[JUJU_ID]))
        self.assertEqual(addon.wende_listen_an(self.con, [s], T + 500, self.k), {"angenommen": 1})
        self.assertEqual(vorlagen.profile(self.con)[0]["einheiten_je_woche"], 4)
        tool = {v["item"]: v["ziel"] for v in listen._vorratszeilen(self.con, self.k, T + 600) if v["liste_id"] == lid}
        self.assertEqual(tool[ELIXIR], 48)                                                  # 6 je Abend x 8
        self.assertNotIn("i:%d" % JUJU_ID, tool)

    def test_profil_setze_konflikt_wenn_tool_juenger(self):
        tid = "A|%s|7|g1" % ICH
        addon.wende_listen_an(self.con, [self.neu(7, T + 100, tid)], T + 200, self.k)
        pid = vorlagen.profile(self.con)[0]["id"]
        with self.con:
            self.con.execute("UPDATE profil SET einheiten_je_woche=3, geaendert=? WHERE id=?", (T + 500, pid))   # im Browser geaendert
        s = (T + 400, 8, "Tom Eiche", dict(op="profil_setze", liste=tid, abende=8))
        self.assertEqual(addon.wende_listen_an(self.con, [s], T + 600, self.k), {"konflikt": 1})
        self.assertEqual(vorlagen.profile(self.con)[0]["einheiten_je_woche"], 3)
        antwort = addon_export.listen(self.con, self.k, T + 700)["antworten"][0]
        self.assertEqual((antwort["ergebnis"], antwort["char"]), ("konflikt", "Tom Eiche"))
        self.assertIn("es gilt Programm", antwort["text"])

    def test_ohne_einstellungen_bleibt_offen(self):
        x = self.neu(7, T + 100, "A|%s|7|g1" % ICH)
        self.assertEqual(addon.wende_listen_an(self.con, [x], T + 200), {"wartet": 1})
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM liste_aenderung").fetchone()[0], 0)
        self.assertEqual(addon.wende_listen_an(self.con, [x], T + 300, self.k), {"angenommen": 1})
        self.assertEqual(addon.wende_listen_an(self.con, [self.neu(8, T + 100, "x", vorlage="gibt-es-nicht")], T + 300, self.k), {"abgelehnt": 1})

    def test_auffuellwagen_mit_fuer(self):
        tid = "A|%s|7|g1" % ICH
        wtid = "A|%s|8|g1" % ICH
        n = addon.wende_listen_an(self.con, [self.neu(7, T + 100, tid),
                                             (T + 101, 8, "Tom Eiche", dict(op="neue_liste", tid=wtid, typ="wagen", name="Auffuellen: Tank", zweck="versorgung", fuer=tid)),
                                             (T + 102, 9, "Tom Eiche", dict(op="neu", tid="A|%s|9|g1" % ICH, liste=wtid, item=ELIXIR_ID, felder=dict(menge=10)))],
                                     T + 200, self.k)
        self.assertEqual(n, {"angenommen": 3})
        lst = addon_export.listen(self.con, self.k, T + 300)
        vorrat, wagen = lst["ids"][tid], lst["ids"][wtid]
        self.assertEqual(next(l for l in lst["listen"] if l["id"] == wagen)["fuer"], vorrat)
        z = self.con.execute("SELECT fuellt FROM liste_zeile WHERE temp_id=?", ("A|%s|9|g1" % ICH,)).fetchone()[0]
        self.assertEqual(z, listen.offene_zeile(self.con, int(vorrat[1:]), ELIXIR)["id"])
        self.assertEqual([t["art"] for t in listen.bedarf(self.con, self.k, T + 300)[ELIXIR]["teile"] if t["liste_id"] == int(wagen[1:])], ["auffuellen"])
        # fuer auf etwas, das keine Vorratsliste ist: der Wagen steht fuer sich, mit Hinweis
        addon.wende_listen_an(self.con, [(T + 400, 10, "Tom Eiche", dict(op="neue_liste", tid="A|%s|10|g1" % ICH, typ="wagen", name="X", fuer=wagen))], T + 500, self.k)
        self.assertIn("keine offene Vorratsliste", self.con.execute("SELECT text FROM liste_aenderung WHERE nr=10").fetchone()[0])


class FehlendesGold(Grundlage):
    def test_zurueckgestellte_zeile_traegt_fg(self):
        roh = dict(erzeugt=T, empfehlungen=[dict(kennung="k1", aktion="kaufen", item="i:1", item_id=1, name="A", menge=2, topf="versorgung", bezahlbar=False),
                                            dict(kennung="k2", aktion="kaufen", item="i:2", item_id=2, name="B", menge=1, topf="versorgung", bezahlbar=True)],
                   budget=dict(zurueckgestellt=[dict(kennung="k1", fehlt=51234)]))
        with mock.patch("handel.auswertung.empfehlungen.liste", return_value=roh):
            aus, _ = addon_export.auftragsliste(self.con, self.k, T)
        je = {a["id"]: a for a in aus}
        self.assertEqual((je["k1"]["bezahlbar"], je["k1"]["fg"]), (0, 51234))
        self.assertEqual(je["k2"]["bezahlbar"], 1)
        self.assertNotIn("fg", je["k2"])
