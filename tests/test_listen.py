"""Profile und Listen (doku\\Profile-Listen-Plan-2026-11-30.md P0-P2, P6 mit den Korrekturen aus Abschnitt 6): Bedarfsarten,
Alternativen, Kaufbelege aus drei Quellen, Ware in der Post, Abgleich mit dem Addon (Rev, Grabsteine, einmal anwenden),
Magier-Vorlage ohne Klassencode, Budget, Uebernahme zweimal = einmal."""

import json
import re
import unittest
from pathlib import Path

from handel import addon_export, konfig as konfigm
from handel.auswertung import empfehlungen, kaufbelege, listen, raidkorb, versorgung, vorlagen, vorratskauf
from handel.sammler import addon, charaktere, fojji, lua_tabelle, preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_versorgung import ELIXIR, ERZ, KATALOG, T

TAG = 86400
TESTTRANK = 900500


class Grundlage(unittest.TestCase):
    """Datenbank mit Preisen, TSM und Syndicator wie test_versorgung; eigener Einstellungsordner mit versorgung.toml."""

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("listen")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        hilfe.einlesen(self.con, self.k, T)
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (TESTTRANK, "i:%d" % TESTTRANK))
            self.con.execute("INSERT INTO item (item_nr, name, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?)", (TESTTRANK, "Testtrank", T, T))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def wagen(self, name="Raid", zweck="raid", besitzer="account", jetzt=T):
        return listen.lege_liste_an(self.con, "wagen", name, jetzt, besitzer=besitzer, zweck=zweck)

    def addon_eintrag(self, nr, art, zeit, inhalt, charakter="Tom Eiche"):
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                             (nr, art, zeit, charakter, json.dumps(inhalt, sort_keys=True), zeit))


# ---------------------------------------------------------------------------------------------------------------------
# Bedarfsarten
# ---------------------------------------------------------------------------------------------------------------------

class Bedarf(Grundlage):
    def test_auffuell_wagen_verdoppelt_den_bedarf_nicht(self):
        # Ohne Profil ist der Katalog der Vorrat des Accounts: Elixier Mindest 12, im Lager 16 -> 12 zurueckgelegt.
        self.assertEqual(listen.bedarf(self.con, self.k, T)[ELIXIR]["reserviert"], 12)
        w = self.wagen()
        listen.setze_zeile(self.con, w, ELIXIR, T, menge=10)
        b = listen.bedarf(self.con, self.k, T)[ELIXIR]
        self.assertEqual((b["vorrat_reserve"], b["auffuellen"], b["reserviert"]), (12, 10, 12))          # max, nicht 22
        listen.setze_zeile(self.con, w, ELIXIR, T, menge=14)
        self.assertEqual(listen.bedarf(self.con, self.k, T)[ELIXIR]["reserviert"], 14)
        self.assertEqual(lager_reserve(self.con, self.k)[ELIXIR], 14)
        # Jede Zahl traegt ihre Herkunft
        teile = listen.bedarf(self.con, self.k, T)[ELIXIR]["teile"]
        self.assertEqual(sorted(t["art"] for t in teile), ["auffuellen", "vorrat"])
        self.assertTrue(all(t["zaehlt"] and t["liste"] for t in teile))
        # Ein Wagen fuer Produktion ist Zusatzbedarf und wird addiert
        p = self.wagen("Charge", zweck="produktion")
        listen.setze_zeile(self.con, p, ELIXIR, T, menge=5)
        self.assertEqual(listen.bedarf(self.con, self.k, T)[ELIXIR]["reserviert"], 14 + 5)

    def test_zwei_exklusive_bedarfe_werden_addiert(self):
        for besitzer, n in (("Tom Eiche-PvP", 5), ("Lager Dienst-PvP", 3)):
            w = self.wagen("Fuer " + besitzer, zweck="frei", besitzer=besitzer)
            listen.setze_zeile(self.con, w, ERZ, T, menge=n, exklusiv=True)
        b = listen.bedarf(self.con, self.k, T)[ERZ]
        self.assertEqual((b["vorrat_reserve"], b["exklusiv"], b["reserviert"]), (20, 8, 28))
        self.assertIn("exklusiv für Tom Eiche-PvP: addiert", [t["zaehlt"] for t in b["teile"]])

    def test_ein_item_in_mehreren_alternativen_profilen_zaehlt_einmal(self):
        ids = [vorlagen.lege_profil_an(self.con, self.k, "krieger-tank", T, name=n, besitzer="Tom Eiche-PvP", gruppe="tank") for n in ("Tank A", "Tank B")]
        b = listen.bedarf(self.con, self.k, T)[ELIXIR]
        self.assertEqual((b["vorrat_reserve"], b["reserviert"]), (12, 12))                                  # das groesste, nicht 24
        self.assertEqual(len([t for t in b["teile"] if t["art"] == "vorrat"]), 2)
        # Auch exklusiv zurueckgelegt zaehlen Alternativen desselben Besitzers nur einmal ...
        for pid in ids:
            l = self.con.execute("SELECT id FROM liste WHERE profil_id=?", (pid,)).fetchone()[0]
            listen.setze_zeile(self.con, l, ELIXIR, T, exklusiv=True)
        self.assertEqual(listen.bedarf(self.con, self.k, T)[ELIXIR]["exklusiv"], 12)
        # ... ein Profil eines anderen Besitzers dagegen wird addiert.
        anderes = vorlagen.lege_profil_an(self.con, self.k, "krieger-tank", T, name="Twink", besitzer="Lager Dienst-PvP")
        l = self.con.execute("SELECT id FROM liste WHERE profil_id=?", (anderes,)).fetchone()[0]
        listen.setze_zeile(self.con, l, ELIXIR, T, exklusiv=True)
        self.assertEqual(listen.bedarf(self.con, self.k, T)[ELIXIR]["exklusiv"], 24)

    def test_bestand_zaehlt_nur_wenn_erreichbar(self):
        # Ein Charakter erreicht Gebundenes anderer Charaktere nicht
        alle = versorgung.bestand_erreichbar(self.con, {ELIXIR}, "account")[ELIXIR]["menge"]
        fremd = versorgung.bestand_erreichbar(self.con, {ELIXIR}, "Niemand-PvP").get(ELIXIR, {}).get("menge", 0)
        self.assertLessEqual(fremd, alle)


def lager_reserve(con, k):
    from handel.auswertung import lager
    return lager.raid_bedarf(con, k)


# ---------------------------------------------------------------------------------------------------------------------
# Kaufbelege
# ---------------------------------------------------------------------------------------------------------------------

class Kaeufe(Grundlage):
    def test_ein_kauf_aus_drei_quellen_zaehlt_einmal(self):
        realm = self.k["markt"]["tsm_realm"]
        with self.con:
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                             "VALUES (?,'kauf',?,5,100,'Jemand','Tom Eiche',?,'Auction',5,?)", (realm, "i:%d" % TESTTRANK, T + 100, T + 100))
        self.addon_eintrag(1, "rechnung", T + 400, dict(rolle="buyer", name="Testtrank", gebot=500, betreff="Auction won: Testtrank (5)", ablauf=T + 130 + 30 * TAG))
        self.addon_eintrag(1, "rechnung", T + 900, dict(rolle="buyer", name="Testtrank", gebot=500, betreff="Auction won: Testtrank (5)", ablauf=T + 130 + 30 * TAG))  # Post zweimal geoeffnet
        self.addon_eintrag(2, "kauf_ok", T + 95, dict(item=TESTTRANK, menge=5, kupfer=500))
        self.addon_eintrag(3, "kauf", T + 90, dict(item=TESTTRANK, menge=5))            # nur der Aufruf: kein Beleg
        w = self.wagen(jetzt=T)
        listen.setze_zeile(self.con, w, "i:%d" % TESTTRANK, T, menge=5)
        n = kaufbelege.abgleichen(self.con, self.k, T + 1000)                                              # dazu die Kaeufe aus TSM_1
        self.assertEqual(kaufbelege.abgleichen(self.con, self.k, T + 1000), n)                            # zweimal ohne Folgen
        b = [dict(z) for z in self.con.execute("SELECT * FROM kauf_beleg WHERE item=?", ("i:%d" % TESTTRANK,))]
        self.assertEqual([(x["menge"], x["kupfer"], x["zustand"]) for x in b], [(5, 500, "in_post")])
        self.assertEqual(sorted(json.loads(b[0]["quellen"])), ["addon", "rechnung", "tsm"])
        self.assertEqual(kaufbelege.gekauft(self.con, "i:%d" % TESTTRANK, T), 5)
        zeile = listen.offene_zeile(self.con, w, "i:%d" % TESTTRANK)
        self.assertEqual(listen.zuteilung(self.con, T + 1000)[zeile["id"]]["gekauft"], 5)                 # nicht 15
        self.assertEqual(listen.zuteilung(self.con, T + 1000)[zeile["id"]]["zustand"], "in_post")
        self.assertEqual(addon.kaeufe(self.con, self.k)[0]["quelle"], "addon")

    def test_bestand_allein_bestaetigt_keinen_kauf(self):
        # Frueher war eine Kaufzeile erledigt, sobald der Bestand den Zielbestand erreichte (hier 0 >= 0), auch ohne Kauf.
        item = "i:%d" % TESTTRANK
        r = dict(kennung="kaufen|%s|2026-11-29" % item, aktion="kaufen", item=item, menge=4, zielbestand=0, bestand=0)
        kaufbelege.abgleichen(self.con, self.k, T)
        self.assertEqual(kaufbelege.gekauft(self.con, item, T - TAG), 0)
        self.assertNotEqual(empfehlungen.ausgang(self.con, self.k, T + 60, r), "erledigt")

    def test_ware_in_der_post_wird_nicht_erneut_empfohlen(self):
        jetzt = T + 600
        # B3: Ankunft nur mit Nachweis. Rob war nach den alten Kaeufen aus TSM_1 am Briefkasten, die Aufnahme danach kennt die Post.
        self.addon_eintrag(90, "besuch", T - TAG, dict(ort="post", sekunden=30), charakter="Tom Eiche")
        kaufbelege.abgleichen(self.con, self.k, jetzt)
        schon = kaufbelege.unterwegs(self.con).get(ELIXIR, 0)                                             # aus TSM_1, falls dort gekauft
        z = vorratskauf.zettel(self.con, self.k, jetzt)
        offen = sum(p["menge"] for p in z["posten"] if p["schluessel"] == ELIXIR) + sum(p["wartet"] for p in z["warten"] if p["schluessel"] == ELIXIR)
        self.assertGreater(offen, 0)                                                                        # Ziel 24, im Lager 16
        self.addon_eintrag(7, "kauf_ok", T + 300, dict(item=9206, menge=8, kupfer=8000))
        kaufbelege.abgleichen(self.con, self.k, jetzt)
        self.assertEqual(kaufbelege.unterwegs(self.con)[ELIXIR], schon + 8)
        s = versorgung.stand(self.con, self.k, jetzt)
        self.assertEqual({x["schluessel"]: x["unterwegs"] for x in s["items"]}[ELIXIR], schon + 8)
        z = vorratskauf.zettel(self.con, self.k, jetzt, s)
        self.assertEqual([p for p in z["posten"] if p["schluessel"] == ELIXIR], [])
        self.assertEqual([p["wartet"] for p in z["warten"] if p["schluessel"] == ELIXIR and p["wartet"]], [])


# ---------------------------------------------------------------------------------------------------------------------
# Abgleich mit dem Addon
# ---------------------------------------------------------------------------------------------------------------------

class Abgleich(Grundlage):
    def setUp(self):
        super().setUp()
        self.w = self.wagen(jetzt=T)
        self.z = listen.setze_zeile(self.con, self.w, ERZ, T + 100, menge=10)                             # rev 1

    def zeile(self):
        return dict(self.con.execute("SELECT * FROM liste_zeile WHERE id=?", (self.z,)).fetchone())

    def test_alter_export_ueberschreibt_keine_neuere_aenderung(self):
        listen.setze_zeile(self.con, self.w, ERZ, T + 300, menge=12)                                       # im Programm: rev 2 um T+300
        n = addon.wende_listen_an(self.con, [(T + 200, 1, "Tom Eiche", dict(op="setze", zeile="Z%d" % self.z, basis=1, felder=dict(menge=7)))], T + 400)
        self.assertEqual((n, self.zeile()["menge"]), ({"konflikt": 1}, 12))
        k = self.con.execute("SELECT ergebnis, text FROM liste_aenderung").fetchone()
        self.assertIn("es gilt Programm", k["text"])
        # Ein Feld, das das Programm seit der Grundlage nicht geaendert hat, nimmt der Abgleich ohne Konflikt
        n = addon.wende_listen_an(self.con, [(T + 500, 2, "Tom Eiche", dict(op="setze", zeile="Z%d" % self.z, basis=1, felder=dict(notiz="Bank")))], T + 600)
        self.assertEqual((n, self.zeile()["notiz"], self.zeile()["menge"]), ({"angenommen": 1}, "Bank", 12))
        # Die juengere Aenderung gewinnt auch im Konflikt
        n = addon.wende_listen_an(self.con, [(T + 700, 3, "Tom Eiche", dict(op="setze", zeile="Z%d" % self.z, basis=1, felder=dict(menge=9)))], T + 800)
        self.assertEqual((n, self.zeile()["menge"]), ({"konflikt": 1}, 9))

    def test_grabstein_wird_nicht_wiederbelebt(self):
        raidkorb.setze_zeile(self.con, self.w, ERZ, 0, jetzt=T + 200)                                       # soll 0 = Grabstein
        self.assertIsNotNone(self.zeile()["geloescht"])
        n = addon.wende_listen_an(self.con, [(T + 300, 1, "Tom Eiche", dict(op="setze", zeile="Z%d" % self.z, basis=1, felder=dict(menge=4)))], T + 400)
        self.assertEqual((n, self.zeile()["geloescht"] is not None, self.zeile()["menge"]), ({"abgelehnt": 1}, True, 10))
        d = addon_export.listen(self.con, self.k, T + 500)
        self.assertIn("Z%d" % self.z, d["weg"])
        self.assertNotIn("Z%d" % self.z, [z["id"] for z in d["zeilen"]])
        self.assertEqual(d["antworten"][0]["ergebnis"], "abgelehnt")

    def test_aenderung_wirkt_einmal_und_neu_legt_nie_doppelt_an(self):
        neu = (T + 300, 5, "Tom Eiche", dict(op="neu", liste="L%d" % self.w, item=TESTTRANK, tid="A|Tom Eiche-PvP|5", felder=dict(menge=3)))
        addon.wende_listen_an(self.con, [neu], T + 400)
        self.assertEqual(addon.wende_listen_an(self.con, [neu], T + 500), {"schon da": 1})                 # dieselbe Aenderung noch einmal
        nochmal = (T + 310, 6, "Tom Eiche", dict(op="neu", liste="L%d" % self.w, item=TESTTRANK, tid="A|Tom Eiche-PvP|5", felder=dict(menge=3)))
        addon.wende_listen_an(self.con, [nochmal], T + 500)                                                  # neue Nummer, gleiche vorlaeufige Id
        zz = self.con.execute("SELECT id, menge FROM liste_zeile WHERE item=?", ("i:%d" % TESTTRANK,)).fetchall()
        self.assertEqual([z["menge"] for z in zz], [3])
        d = addon_export.listen(self.con, self.k, T + 600)
        self.assertEqual(d["ids"]["A|Tom Eiche-PvP|5"], "Z%d" % zz[0]["id"])
        # Die vorlaeufige Id taugt danach als Ziel einer Aenderung; Loeschen geht vor, danach bleibt die Zeile weg
        addon.wende_listen_an(self.con, [(T + 700, 7, "Tom Eiche", dict(op="loesche", zeile="A|Tom Eiche-PvP|5", basis=0))], T + 800)
        addon.wende_listen_an(self.con, [(T + 710, 8, "Tom Eiche", dict(op="setze", zeile="A|Tom Eiche-PvP|5", basis=5, felder=dict(menge=1)))], T + 800)
        self.assertIsNotNone(self.con.execute("SELECT geloescht FROM liste_zeile WHERE id=?", (zz[0]["id"],)).fetchone()[0])

    def test_ueber_die_datei_des_addons_und_export_als_lua(self):
        lua = ('RobsHandelDB = { version = "x", eintraege = { [1] = { nr = 41, art = "liste", zeit = %d, char = "Tom Eiche", op = "neue_liste", '
               'typ = "wunsch", name = "Ingame", tid = "A|Tom Eiche-PvP|41" }, [2] = { nr = 42, art = "liste", zeit = %d, char = "Tom Eiche", op = "neu", '
               'liste = "A|Tom Eiche-PvP|41", item = %d, tid = "A|Tom Eiche-PvP|42", felder = { zielpreis = 250, notiz = "für Alchemie" } } } }'
               % (T + 100, T + 101, TESTTRANK))
        addon.verarbeite(self.con, self.k, hilfe.gelesen(lua.encode("utf8"), T + 200), jetzt=T + 200, pfad="rh")
        addon.verarbeite(self.con, self.k, hilfe.gelesen((lua + " ").encode("utf8"), T + 300), jetzt=T + 300, pfad="rh")   # dieselben Eintraege noch einmal
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM liste_aenderung").fetchone()[0], 2)
        z = self.con.execute("SELECT z.*, l.name AS liste_name FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE z.item=?", ("i:%d" % TESTTRANK,)).fetchall()
        self.assertEqual([(x["liste_name"], x["zielpreis"], x["notiz"]) for x in z], [("Ingame", 250, "für Alchemie")])
        d = addon_export.listen(self.con, self.k, T + 400)
        text = "X = " + addon_export._lua(d) + "\n"
        zurueck = lua_tabelle.lies_datei_bytes(text.encode("utf8"))["X"]                                  # Schluessel mit | und Leerzeichen sind gueltiges Lua
        self.assertEqual(zurueck["ids"]["A|Tom Eiche-PvP|42"], "Z%d" % z[0]["id"])
        erz = next(x for x in d["zeilen"] if x["id"] == "Z%d" % self.z)
        self.assertEqual({k: erz.get(k) for k in ("liste", "item", "rev", "menge", "gekauft", "zustand")},
                         dict(liste="L%d" % self.w, item=10620, rev=1, menge=10, gekauft=0, zustand="offen"))
        self.assertEqual(zurueck["listen"][1]["id"], "L%d" % self.w)                                     # Lua-Listen beginnen bei 1


# ---------------------------------------------------------------------------------------------------------------------
# Vorlagen, Budget, Uebernahme, Charaktere
# ---------------------------------------------------------------------------------------------------------------------

class Vorlagen(Grundlage):
    def test_magier_profil_ohne_klassencode(self):
        # Der Code kennt keine Klasse: weder MAGE noch WARRIOR steht in einem Modul.
        for datei in Path(__file__).resolve().parents[1].joinpath("handel").rglob("*.py"):
            self.assertIsNone(re.search(r"\b(MAGE|WARRIOR)\b", datei.read_text(encoding="utf8")), datei)
        v = vorlagen.finde(self.k, "magier-raid")
        self.assertEqual((v["klasse"], v["geprueft"]), ("MAGE", False))
        kat = vorlagen.katalog(self.k, v)
        self.assertEqual([f for f in kat["fehler"]], [])
        self.assertTrue(kat["items"] and all(not e["geprueft"] for e in kat["items"]))
        pid = vorlagen.lege_profil_an(self.con, self.k, "magier-raid", T, besitzer="Tom Eichenlaub-PvP")
        s = versorgung.stand(self.con, self.k, T + 60, profil=pid)
        self.assertEqual(s["plaetze"], v["plaetze"])
        self.assertEqual(s["haupt"], "raid")
        self.assertTrue(all(x["platz"] in v["plaetze"] for x in s["items"]))
        self.assertEqual(vorlagen.raidcharakter(self.con, self.k), "Tom Eichenlaub")
        # Die Plaetze kommen aus der Vorlage: ein Platz der Kriegervorlage ist hier ein Fehler
        roh = dict(v["roh"], item=[dict(name="Elixir of Greater Strength", platz="Stärke")])
        self.assertTrue(any("platz muss" in f for f in versorgung.pruefe(dict(item=roh["item"]), v["plaetze"])["fehler"]))

    def test_leere_vorlage_und_krieger_unveraendert(self):
        self.assertEqual(vorlagen.katalog(self.k, vorlagen.finde(self.k, "leer"))["items"], [])
        ohne = versorgung.stand(self.con, self.k, T + 60, profil=None)
        pid = vorlagen.lege_profil_an(self.con, self.k, "krieger-tank", T)
        mit = versorgung.stand(self.con, self.k, T + 60, profil=pid)
        felder = ("schluessel", "mindest", "ziel", "hoechst", "bestand", "je_abend")
        self.assertEqual([tuple(x[f] for f in felder) for x in ohne["items"]], [tuple(x[f] for f in felder) for x in mit["items"]])
        # Ein geaenderter Katalog: das festgehaltene Profil meldet "Vorlage geändert" und rechnet mit dem alten Stand
        (self.ordner / "versorgung.toml").write_text(KATALOG.replace("einheiten_je_woche = 2", "einheiten_je_woche = 3"), encoding="utf8")
        s = versorgung.stand(self.con, self.k, T + 60, profil=pid)
        self.assertTrue(any(vorlagen.HINWEIS_GEAENDERT in f for f in s["fehler"]))
        self.assertEqual([x["mindest"] for x in s["items"]], [x["mindest"] for x in mit["items"]])
        self.assertTrue(vorlagen.uebernimm(self.con, self.k, pid, T + 100))
        self.assertFalse(any(vorlagen.HINWEIS_GEAENDERT in f for f in versorgung.stand(self.con, self.k, T + 60, profil=pid)["fehler"]))

    def test_budget_wird_nicht_unbemerkt_ueberschritten(self):
        empf = [dict(kennung="a", aktion="kaufen", topf="versorgung", einsatz=60000), dict(kennung="b", aktion="pruefen", topf="handel", einsatz=50000),
                dict(kennung="c", aktion="einstellen", topf=None, einsatz=None)]
        b = listen.budget(self.k, empf, 100000)
        self.assertEqual((b["verplant"], b["verfuegbar"], b["fehlt"], b["zeilen_ueber"]), (110000, 100000, 10000, ["b"]))
        self.assertIsNone(b["toepfe"]["versorgung"]["grenze"])                                               # Versorgung unbegrenzt
        self.assertTrue(empfehlungen._budget_saetze(b))
        self.k.werte["budget"] = dict(versorgung_kupfer=50000, berufe_kupfer=0, freie_reserve_kupfer=20000)
        b = listen.budget(self.k, empf, 100000)
        self.assertEqual((b["toepfe"]["versorgung"]["ueber"], b["verfuegbar"], b["zeilen_ueber"]), (True, 80000, ["b"]))
        self.assertTrue(any("Topf versorgung" in x for x in empfehlungen._budget_saetze(b)))
        self.assertEqual(listen.budget(self.k, empf[:1], 100000)["fehlt"], 0)
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm._ganze_zahl(dict(budget=dict(versorgung_kupfer=-1)), "budget", "versorgung_kupfer", 0, 10)
        d = empfehlungen.liste(self.con, self.k, T + 60)
        self.assertIn("budget", d)

    def test_uebernahme_zweimal_wie_einmal(self):
        # Die Uebernahme legt ein Profil auf der Vorlage aus den Einstellungen an (listen.migriere fragt vorlagen.standard ohne Datenbank).
        self.k = self.k.mit("versorgung", "vorlage", "krieger-tank")
        with self.con:
            self.con.execute("CREATE TABLE raid (id INTEGER PRIMARY KEY, name TEXT NOT NULL, frist TEXT, angelegt INTEGER NOT NULL, erledigt INTEGER)")
            self.con.execute("CREATE TABLE raid_zeile (raid_id INTEGER NOT NULL, item TEXT NOT NULL, soll INTEGER NOT NULL, verbrauch INTEGER NOT NULL DEFAULT 0, "
                             "PRIMARY KEY (raid_id, item))")
            self.con.execute("INSERT INTO raid VALUES (3, 'MC', '2026-12-09', ?, NULL)", (T,))
            self.con.execute("INSERT INTO raid VALUES (4, 'Alt', NULL, ?, ?)", (T, T + 10))
            self.con.execute("INSERT INTO raid_zeile VALUES (3, ?, 14, 2)", (ELIXIR,))
            self.con.execute("INSERT INTO raid_zeile VALUES (4, ?, 5, 0)", (ERZ,))
        (self.ordner / "merkliste.toml").write_text('[[ziel]]\nkennung = "trank"\ntitel = "Tränke"\nart = "item"\nitem = "Testtrank"\nmenge = 20\n', encoding="utf8")
        vorher = listen.bedarf(self.con, self.k, T)                                                          # ohne Profil, ohne Wagen
        e1 = listen.migriere(self.con, self.k, T + 100)
        self.assertTrue(e1["getan"] and e1["sicherung"] and Path(e1["sicherung"]).exists())
        self.assertEqual((e1["raids"], e1["merkliste"]), (2, 1))

        def zaehle():
            return tuple(self.con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in ("liste", "liste_zeile", "profil"))
        nach_eins = zaehle()
        e2 = listen.migriere(self.con, self.k, T + 200)
        self.assertEqual((e2["getan"], e2["raids"], e2["merkliste"], e2["profil"]), (False, 0, 0, None))
        self.assertEqual(zaehle(), nach_eins)
        # Der Raid behaelt seine Nummer, zeigt auf die Vorratszeile und reserviert wie vorher (max mit dem Mindestbestand)
        l = self.con.execute("SELECT * FROM liste WHERE id=3").fetchone()
        self.assertEqual((l["art"], l["zweck"], l["name"], l["frist"]), ("wagen", "raid", "MC", "2026-12-09"))
        z = listen.offene_zeile(self.con, 3, ELIXIR)
        self.assertEqual((z["menge"], z["verbraucht"]), (14, 2))
        self.assertIsNotNone(z["fuellt"])
        nachher = listen.bedarf(self.con, self.k, T)
        self.assertEqual(nachher[ELIXIR]["reserviert"], max(vorher[ELIXIR]["reserviert"], 14))
        self.assertEqual(nachher[ERZ]["reserviert"], vorher[ERZ]["reserviert"])                              # Raid 4 war erledigt
        self.assertEqual([r["name"] for r in raidkorb.stand(self.con, self.k, _Markt(), T + 300, 5)], ["MC", "Alt"])
        # /versorgung rechnet mit dem uebernommenen Profil dieselben Zahlen
        self.assertEqual([x["mindest"] for x in versorgung.stand(self.con, self.k, T + 60)["items"]],
                         [x["mindest"] for x in versorgung.stand(self.con, self.k, T + 60, profil=None)["items"]])
        self.assertTrue(self.con.execute("SELECT 1 FROM sqlite_master WHERE name='raid_alt'").fetchone())
        self.assertEqual([x["soll"] for x in merkliste_stand(self.con, self.k)], [20])

    def test_charaktere_aus_syndicator_und_fojji(self):
        c = {x["schluessel"]: x for x in charaktere.sicht(self.con)}
        self.assertTrue(c and all(x["realm"] for x in c.values()))
        rob = next(x for x in c.values() if x["name"] == "Tom Eiche")
        self.assertEqual(rob["klasse"], "WARRIOR")
        with self.con:
            self.con.execute("UPDATE charakter SET hand_klasse='PALADIN' WHERE schluessel=?", (rob["schluessel"],))
        globale = {"FojjiCoreDB": {"profSpecs": {"Tom--00B1C2D3": {"class": "WARRIOR", "who": "Tom Eiche"}},
                                   "professions": {"Tom--00B1C2D3": {"Cooking": {"rank": 300, "max": 300}, "Mining": {"rank": 292, "max": 300}}}}}
        with self.con:
            self.assertEqual(fojji.merke_charaktere(self.con, globale, T + 100), 1)
        syndicator.verarbeite(self.con, self.k, hilfe.gelesen(hilfe.SYND_2.read_bytes(), T + 200), jetzt=T + 200, pfad="s")
        rob = {x["schluessel"]: x for x in charaktere.sicht(self.con)}[rob["schluessel"]]
        self.assertEqual((rob["klasse"], rob["berufe"]), ("PALADIN", {"Cooking": (300, 300), "Mining": (292, 300)}))
        self.assertEqual(self.con.execute("SELECT klasse FROM charakter WHERE schluessel=?", (rob["schluessel"],)).fetchone()[0], "WARRIOR")


class _Markt:
    def zeile(self, item):
        return dict(name=item, qualitaet=1, HE=None, min=None, N=None)


def merkliste_stand(con, k):
    from handel.auswertung import merkliste
    return merkliste.stand(con, k, T + 60)["ziele"]


if __name__ == "__main__":
    unittest.main()
