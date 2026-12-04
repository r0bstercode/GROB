"""Versorgung, Stufe V0 und V1: Buff-Beweise aus aufgezeichneten Ereignissen, gesehene Benutzungen, Verbrauchsgueter in der Marktbeobachtung.

Die Ereignisfolge ist so geschrieben, wie Journal.lua sie schreibt. Die Zaubernummern und Werte sind Beispiele und stehen nur im Test.
"""

import unittest

from handel.auswertung import buffbeweis, journal
from handel.fenster import versorgungseiten
from tests import hilfe

ROB = "Tom Eiche"
T0 = 1796100000
PHALANX, DEFENSE, STAERKE, JUJU, FLASK, MAL, LUNGE = 1001, 1002, 1003, 1004, 1005, 9001, 1006
I_PHALANX, I_DEFENSE, I_STAERKE, I_JUJU, I_FLASK, I_LUNGE = 250329, 13445, 9206, 12451, 13510, 8411
BASIS = "5000,4000,800,300,150,350"


def ablauf():
    def werte(hp=0, ru=0, st=0):
        return "%d,%d,800,%d,150,350" % (5000 + hp, 4000 + ru, 300 + st)
    e = [
        (0, "ein", dict(login=1, reload=0, inst=0, zone="Orgrimmar")),
        (1, "buffs", dict(mit="%d" % MAL, api="C_UnitAuras", iz=1)),
        # Phalanx: genau ein Buff kommt, Werte steigen um 400 HP und 500 Ruestung
        (10, "nutz", dict(l=I_PHALANX, s=PHALANX, t=3)),
        (11, "buff", dict(s=PHALANX, n="Phalanx", d=1800, b=1, k=1, g=0, mit="%d" % MAL, v=werte(), w=werte(400, 500))),
        # Greater Defense verdraengt Phalanx: Phalanx geht mit Restdauer, Defense kommt im selben Stapel
        (60, "nutz", dict(l=I_DEFENSE, s=DEFENSE, t=9)),
        (61, "buffweg", dict(s=PHALANX, n="Phalanx", r=1750, b=2)),
        (61, "buff", dict(s=DEFENSE, n="Greater Armor", d=3600, b=2, k=1, g=1, mit="%d" % MAL, v=werte(400, 500), w=werte(0, 450))),
        # Staerke-Elixier und Juju stapeln: beide gleichzeitig aktiv
        (100, "nutz", dict(l=I_STAERKE, s=STAERKE, t=14)),
        (101, "buff", dict(s=STAERKE, n="Greater Strength", d=3600, b=3, k=1, g=0, mit="%d,%d" % (DEFENSE, MAL), v=werte(0, 450), w=werte(0, 450, 25))),
        (130, "nutz", dict(l=I_JUJU, s=JUJU, t=5)),
        (131, "buff", dict(s=JUJU, n="Juju Power", d=1800, b=4, k=1, g=0, mit="%d,%d,%d" % (DEFENSE, STAERKE, MAL), v=werte(0, 450, 25), w=werte(0, 450, 55))),
        (200, "nutz", dict(l=I_FLASK, s=FLASK, t=1)),
        (201, "buff", dict(s=FLASK, n="Flask of the Titans", d=7200, b=5, k=1, g=0, mit="%d,%d,%d,%d" % (DEFENSE, STAERKE, JUJU, MAL), v=werte(0, 450, 55), w=werte(1200, 450, 55))),
        (250, "nutz", dict(l=I_LUNGE, s=LUNGE, t=0)),
        (251, "buff", dict(s=LUNGE, n="Spirit of Boar", d=3600, b=6, k=1, g=0, mit="%d,%d,%d,%d,%d" % (DEFENSE, STAERKE, JUJU, FLASK, MAL), v=werte(1200, 450, 55), w=werte(1450, 450, 55))),
        # Ein Buff laeuft von selbst aus, waehrend nichts kommt: kein Verdraengen
        (300, "buffweg", dict(s=MAL, n="Mark of the Wild", r=0, b=7)),
        # Raid betreten: Lung Juice faellt ab, der Rest haelt
        (400, "ein", dict(login=0, reload=0, inst=1, typ="raid", name="Onyxia's Lair", iid=249, zone="Onyxia's Lair")),
        (401, "buffweg", dict(s=LUNGE, n="Spirit of Boar", r=3400, b=8)),
        (401, "buffs", dict(mit="%d,%d,%d,%d" % (DEFENSE, STAERKE, JUJU, FLASK), api="C_UnitAuras", iz=1, b=8)),
        (500, "nutz", dict(l=I_PHALANX, s=PHALANX, t=2)),
        (501, "buffweg", dict(s=DEFENSE, n="Greater Armor", r=3100, b=9)),
        (501, "buff", dict(s=PHALANX, n="Phalanx", d=1800, b=9, k=1, g=1, mit="%d,%d,%d" % (STAERKE, JUJU, FLASK), v=werte(1200, 450, 55), w=werte(1600, 500, 55))),
        # Tod: die Flask bleibt, die Elixiere gehen
        (900, "buffweg", dict(s=PHALANX, n="Phalanx", r=1400, b=10, tot=1)),
        (900, "buffweg", dict(s=STAERKE, n="Greater Strength", r=2800, b=10, tot=1)),
        (900, "buffweg", dict(s=JUJU, n="Juju Power", r=1000, b=10, tot=1)),
        (900, "tod", dict(mit="%d" % FLASK, b=10)),
    ]
    return {ROB: [dict(felder, e=art, zeit=T0 + t, nr=i + 1) for i, (t, art, felder) in enumerate(e)]}


class Beweise(unittest.TestCase):
    def setUp(self):
        self.a = buffbeweis.auswertung(ablauf())

    def test_buff_gehoert_zum_benutzten_item(self):
        self.assertEqual(self.a["item"], {PHALANX: I_PHALANX, DEFENSE: I_DEFENSE, STAERKE: I_STAERKE, JUJU: I_JUJU, FLASK: I_FLASK, LUNGE: I_LUNGE})
        self.assertEqual(self.a["nutzung"][I_PHALANX]["n"], 2)
        self.assertEqual(self.a["nutzung"][I_PHALANX]["raid"], 1)
        self.assertEqual(self.a["nutzung"][I_PHALANX]["rest"], 2)

    def test_stapelt_und_verdraengt(self):
        self.assertIn((STAERKE, JUJU), self.a["stapelt"])                       # ein einziger gemeinsamer Moment genuegt
        self.assertNotIn((PHALANX, DEFENSE), self.a["stapelt"])                 # waren nie gleichzeitig aktiv
        self.assertEqual(self.a["verdraengt"][(PHALANX, DEFENSE)]["n"], 1)      # Defense kam, Phalanx ging mit Restdauer
        self.assertEqual(self.a["verdraengt"][(DEFENSE, PHALANX)]["n"], 1)      # und umgekehrt
        self.assertFalse([k for k in self.a["verdraengt"] if MAL in k])         # von selbst ausgelaufen ist kein Verdraengen
        self.assertFalse([k for k in self.a["verdraengt"] if LUNGE in k])       # am Ladebildschirm verloren ist kein Verdraengen

    def test_raid_und_tod(self):
        self.assertEqual((self.a["raid"][LUNGE]["faellt"], self.a["raid"][LUNGE]["haelt"]), (1, 0))
        self.assertGreater(self.a["raid"][FLASK]["haelt"], 0)
        self.assertEqual(self.a["raid"][FLASK]["faellt"], 0)
        self.assertEqual((self.a["tod"][FLASK]["bleibt"], self.a["tod"][FLASK]["verloren"]), (1, 0))
        self.assertEqual((self.a["tod"][JUJU]["bleibt"], self.a["tod"][JUJU]["verloren"]), (0, 1))
        self.assertFalse([k for k in self.a["verdraengt"] if k[0] in (STAERKE, JUJU)])       # beim Tod verloren ist kein Verdraengen

    def test_wirkung_nur_aus_sauberen_messungen(self):
        self.assertEqual(buffbeweis.wirkung_text(self.a["wirkung"][FLASK]["haeufig"]), "+1200 HP")
        self.assertEqual(buffbeweis.wirkung_text(self.a["wirkung"][JUJU]["haeufig"]), "+30 Stärke")
        self.assertEqual(self.a["wirkung"][PHALANX]["n"], 1)                    # die zweite Phalanx kam zusammen mit einem Verlust: nicht gewertet
        self.assertEqual(buffbeweis.wirkung_text(self.a["wirkung"][PHALANX]["haeufig"]), "+400 HP, +500 Rüstung")
        self.assertNotIn(DEFENSE, self.a["wirkung"])                            # kam nur zusammen mit einem Verlust

    def test_reihenfolge_wie_im_spiel(self):
        """Am 30.11.2026 im Spiel gesehen: Der Buff steht vor der Benutzung im Journal, und Well Fed kommt zehn Sekunden nach dem Essen."""
        e = [(0, "buffs", dict(mit="2580", api="C_UnitAuras", iz=1)),
             (10, "buff", dict(s=3223, n="Troll's Blood Elixir", d=3600, b=1, k=1, g=1, mit="2580", v=BASIS, w=BASIS)),
             (11, "nutz", dict(l=3826, s=3223, t=13)),
             (14, "nutz", dict(l=250068, s=1248398, t=29)),
             (24, "buff", dict(s=1248406, n="Well Fed", d=900, b=2, k=1, g=0, mit="2580,3223", v=BASIS, w="5200,4000,800,300,150,370"))]
        a = buffbeweis.auswertung({ROB: [dict(f, e=art, zeit=T0 + s, nr=i + 1) for i, (s, art, f) in enumerate(e)]})
        self.assertEqual(a["item"], {3223: 3826})                               # Well Fed nach einem einzigen Essen: noch kein Beleg
        self.assertEqual(a["urteil"][250068]["urteil"], "unklar")
        e += [(924, "buffweg", dict(s=1248406, n="Well Fed", r=0, b=3)),
              (1000, "nutz", dict(l=250068, s=1248398, t=28)),
              (1010, "buff", dict(s=1248406, n="Well Fed", d=900, b=4, k=1, g=0, mit="2580,3223", v=BASIS, w="5200,4000,800,300,150,370"))]
        a = buffbeweis.auswertung({ROB: [dict(f, e=art, zeit=T0 + s, nr=i + 1) for i, (s, art, f) in enumerate(e)]})
        self.assertEqual(a["item"], {3223: 3826, 1248406: 250068})
        self.assertEqual(a["zuordnung"][250068], [dict(zauber=1248406, beleg="Folge", treffer=2, n=2, sonst=0)])
        self.assertEqual(a["zuordnung"][3826][0]["beleg"], "Zauber")
        self.assertEqual(buffbeweis.wirkung_text(a["wirkung"][1248406]["haeufig"]), "+200 HP, +20 Ausdauer")
        self.assertIn((3223, 1248406), a["stapelt"])

    def test_rundenbildung_stoert_sich_nicht_an_den_neuen_zeilen(self):
        runden, _ = journal.bilde(ablauf(), T0 + 5000)
        self.assertEqual([r["art"] for r in runden], ["dungeon"])               # der Raidbesuch, sonst nichts


class Zuordnung(unittest.TestCase):
    """Nachgestellt aus echten Daten (Dezember 2026): Segen, Auren und Reittiere anderer kamen zufaellig kurz nach einer Benutzung
    und wurden dem Item zugeschrieben (Heavy Runecloth Bandage -> Blessing of Might, Dense Sharpening Stone -> Retribution Aura)."""
    VERBAND, STEIN, EINTOPF, PILZ = 14530, 12404, 250068, 8948
    Z_VERBAND, Z_STEIN, Z_EINTOPF, Z_FOOD = 18610, 16138, 1248398, 1131
    MIGHT, AURA, WOLF, SATT, KINGS = 19838, 10301, 578, 1248406, 20217

    def rechne(self, e, erwartet=None):
        return buffbeweis.auswertung({ROB: [dict(f, e=art, zeit=T0 + s, nr=i + 1) for i, (s, art, f) in enumerate(e)]}, erwartet)

    def buff(self, t, s, n, d, k=1, b=0):
        return (t, "buff", dict(s=s, n=n, d=d, b=b or t, k=k, g=0, mit="", v=BASIS, w=BASIS))

    def test_fremder_segen_nach_verband_ist_kein_beleg(self):
        e = [(0, "buffs", dict(mit="", api="C_UnitAuras", iz=1))]
        for i in range(6):
            e.append((1000 * i + 10, "nutz", dict(l=self.VERBAND, s=self.Z_VERBAND, t=20 - i)))
        e.append(self.buff(20, self.MIGHT, "Blessing of Might", 3600))             # ein Paladin segnet waehrend des Verbands
        e.append(self.buff(2015, self.AURA, "Retribution Aura", 0))                # eine Aura ohne Dauer kommt in Reichweite
        a = self.rechne(e)
        self.assertEqual(a["item"], {})
        self.assertEqual(a["urteil"][self.VERBAND]["urteil"], "kein Buff")
        self.assertEqual(a["urteil"][self.VERBAND]["kandidat"], dict(zauber=self.MIGHT, treffer=1, n=6, sonst=0))

    def test_wenige_benutzungen_bleiben_unklar(self):
        e = [(10, "nutz", dict(l=self.VERBAND, s=self.Z_VERBAND, t=20)), self.buff(20, self.MIGHT, "Blessing of Might", 3600)]
        a = self.rechne(e)
        self.assertEqual(a["item"], {})
        self.assertEqual(a["urteil"][self.VERBAND]["urteil"], "unklar")

    def test_auren_reittiere_und_sammelwechsel_zaehlen_nicht(self):
        e = []
        for i in range(4):
            t = 1000 * i
            e.append((t, "nutz", dict(l=self.STEIN, s=self.Z_STEIN, t=10 - i)))
            e.append(self.buff(t + 4, self.WOLF, "Black Wolf", 0))                 # aufgesessen: keine Dauer
            e.append(self.buff(t + 6, self.AURA, "Retribution Aura", 0))           # Aura: keine Dauer
            e.append(self.buff(t + 8, self.KINGS, "Blessing of Kings", 3600, k=9, b=t + 8))   # alle Buffs kurz weg und wieder da
        a = self.rechne(e)
        self.assertEqual(a["item"], {})
        self.assertEqual(a["urteil"][self.STEIN]["urteil"], "kein Buff")
        a = self.rechne(e, {self.STEIN: dict(platz="Waffenstein", dauer_min=30)})
        self.assertEqual(a["urteil"][self.STEIN]["urteil"], "Waffe")

    def test_gleicher_zauber_nach_benutzung_genuegt_einmal(self):
        e = [(10, "nutz", dict(l=I_STAERKE, s=STAERKE, t=3)), self.buff(10, STAERKE, "Greater Strength", 3600, k=1)]
        a = self.rechne(e, {I_STAERKE: dict(platz="Stärke", dauer_min=60)})
        self.assertEqual(a["item"], {STAERKE: I_STAERKE})
        self.assertEqual(a["urteil"][I_STAERKE]["urteil"], "Buff")

    def test_gleichzeitige_benutzung_bekommt_der_staerkere_beleg(self):
        """Essen loest auch den allgemeinen Zauber "Food" aus, den ein anderes Essen in den Taschen traegt: beide stehen als Benutzung im Journal."""
        e = []
        for i in range(4):
            t = 2000 * i
            e.append((t, "nutz", dict(l=self.EINTOPF, s=self.Z_EINTOPF, t=10 - i)))
            e.append((t, "nutz", dict(l=self.PILZ, s=self.Z_FOOD, t=5)))
            if i < 3:
                e.append(self.buff(t + 10, self.SATT, "Well Fed", 900))
                e.append((t + 910, "buffweg", dict(s=self.SATT, n="Well Fed", r=0, b=t + 910)))
        a = self.rechne(e)
        self.assertEqual(a["item"], {self.SATT: self.EINTOPF})
        self.assertEqual(a["zuordnung"][self.EINTOPF][0]["treffer"], 3)
        self.assertNotIn(self.PILZ, a["zuordnung"])
        self.assertEqual(a["urteil"][self.PILZ]["urteil"], "kein Buff")

    def test_buff_der_auch_sonst_oft_kommt_ist_kein_beleg(self):
        e = []
        for i in range(3):
            e.append((1000 * i, "nutz", dict(l=self.EINTOPF, s=self.Z_EINTOPF, t=10 - i)))
            e.append(self.buff(1000 * i + 9, self.KINGS, "Blessing of Kings", 3600))
        for i in range(5):                                                        # derselbe Segen kommt auch ohne Essen
            e.append(self.buff(10000 + 1000 * i, self.KINGS, "Blessing of Kings", 3600))
        a = self.rechne(e)
        self.assertEqual(a["item"], {})
        self.assertEqual(a["urteil"][self.EINTOPF]["urteil"], "unklar")

    def test_fremder_buff_ist_nie_folge(self):
        """Addon mit Feld eigen: ein Segen von anderen (eigen = 0) zaehlt nicht als Folge, auch wenn er nach jedem Essen kam."""
        def lauf(eigen):
            e = []
            for i in range(3):
                e.append((1000 * i, "nutz", dict(l=self.EINTOPF, s=self.Z_EINTOPF, t=10 - i)))
                b = self.buff(1000 * i + 9, self.KINGS, "Blessing of Kings", 3600)
                if eigen is not None:
                    b[2]["eigen"] = eigen
                e.append(b)
            return self.rechne(e)
        self.assertEqual(lauf(None)["item"], {self.KINGS: self.EINTOPF})               # ohne Feld wie bisher
        self.assertEqual(lauf(1)["item"], {self.KINGS: self.EINTOPF})
        a = lauf(0)
        self.assertEqual(a["item"], {})
        self.assertEqual(a["urteil"][self.EINTOPF]["urteil"], "unklar")
        self.assertIsNone(a["urteil"][self.EINTOPF]["kandidat"])

    def test_katalogdauer_als_gegenprobe(self):
        e = []
        for i in range(3):
            e.append((1000 * i, "nutz", dict(l=self.EINTOPF, s=self.Z_EINTOPF, t=10 - i)))
            e.append(self.buff(1000 * i + 9, self.KINGS, "Blessing of Kings", 3600))
        self.assertEqual(self.rechne(e)["item"], {self.KINGS: self.EINTOPF})                        # ohne Katalog: Folge genuegt
        a = self.rechne(e, {self.EINTOPF: dict(platz="Speise", dauer_min=15)})                    # Katalog: 15 Minuten, nicht 60
        self.assertEqual(a["item"], {})
        self.assertEqual(a["urteil"][self.EINTOPF]["urteil"], "unklar")
        a = self.rechne(e, {self.EINTOPF: dict(platz="Heilung")})
        self.assertEqual(a["urteil"][self.EINTOPF]["urteil"], "kein Buff")

    def test_dauer_null_im_katalog_heisst_unbekannt(self):
        """Der Katalog setzt dauer_min = 0, wenn nichts eingetragen ist (Roasted Quail, Distilled Firewater): das ist keine Aussage."""
        e = []
        for i in range(4):
            e.append((1000 * i, "nutz", dict(l=self.EINTOPF, s=self.Z_EINTOPF, t=10 - i)))
            e.append(self.buff(1000 * i + 10, self.SATT, "Well Fed", 900))
            e.append((1000 * i + 910, "buffweg", dict(s=self.SATT, n="Well Fed", r=0, b=1000 * i + 910)))
        for vorgabe in (dict(platz="Speise", dauer_min=0), dict(platz="Speise"), dict(platz="", dauer_min=0)):
            a = self.rechne(e, {self.EINTOPF: vorgabe})
            self.assertEqual(a["item"], {self.SATT: self.EINTOPF}, vorgabe)
        ohne = [(1000 * i, "nutz", dict(l=self.EINTOPF, s=self.Z_EINTOPF, t=10 - i)) for i in range(2)]
        self.assertEqual(self.rechne(ohne, {self.EINTOPF: dict(platz="Speise", dauer_min=0)})["urteil"][self.EINTOPF]["urteil"], "unklar")
        for platz in ("Heilung", "Mana", "Manatrank", "Rune"):
            self.assertEqual(self.rechne(ohne, {self.EINTOPF: dict(platz=platz, dauer_min=0)})["urteil"][self.EINTOPF]["urteil"], "kein Buff", platz)
        self.assertEqual(self.rechne(ohne, {self.EINTOPF: dict(platz="Speise", buff=False)})["urteil"][self.EINTOPF]["urteil"], "kein Buff")
        self.assertEqual(self.rechne(ohne, {self.EINTOPF: dict(platz="Waffenöl")})["urteil"][self.EINTOPF]["urteil"], "Waffe")

    def test_zwei_essen_mit_demselben_buff(self):
        """Steaming Stag Steak und Savory Stag Sliders geben dasselbe Well Fed: das seltenere Essen bekommt es trotzdem."""
        STEAK, SLIDERS, Z_STEAK, Z_SLIDERS = 250071, 250065, 1248401, 1248397
        e = []
        for i in range(6):
            t = 1000 * i
            e += [(t, "nutz", dict(l=STEAK, s=Z_STEAK, t=10 - i)), self.buff(t + 10, self.SATT, "Well Fed", 900),
                  (t + 910, "buffweg", dict(s=self.SATT, n="Well Fed", r=0, b=t + 910))]
        for i in range(3):
            t = 10000 + 1000 * i
            e += [(t, "nutz", dict(l=SLIDERS, s=Z_SLIDERS, t=5 - i)), self.buff(t + 10, self.SATT, "Well Fed", 900),
                  (t + 910, "buffweg", dict(s=self.SATT, n="Well Fed", r=0, b=t + 910))]
        a = self.rechne(e)
        self.assertEqual(a["zuordnung"][STEAK], [dict(zauber=self.SATT, beleg="Folge", treffer=6, n=6, sonst=3)])
        self.assertEqual(a["zuordnung"][SLIDERS], [dict(zauber=self.SATT, beleg="Folge", treffer=3, n=3, sonst=0)])
        self.assertEqual(a["item"], {self.SATT: STEAK})                          # fuer die Paare: das Item mit dem staerksten Beleg

    def test_versorgung_paare_fuer_alle_items_eines_buffs(self):
        from unittest import mock
        from handel.auswertung import versorgung
        b = dict(buffs=[dict(zauber=self.SATT, item=250071, wirkung=None, dauer=900, raid=None, tod=None),
                        dict(zauber=self.SATT, item=250065, wirkung=None, dauer=900, raid=None, tod=None),
                        dict(zauber=JUJU, item=I_JUJU, wirkung=None, dauer=1800, raid=None, tod=None)],
                 paare=[dict(a=JUJU, b=self.SATT, urteil="stapelt")])
        with mock.patch.object(versorgung, "buffstand", return_value=b):
            je_item, paare = versorgung._beweise(None)
        self.assertEqual(set(je_item), {250071, 250065, I_JUJU})
        self.assertEqual(paare, {(min(I_JUJU, 250071), max(I_JUJU, 250071)): "stapelt", (min(I_JUJU, 250065), max(I_JUJU, 250065)): "stapelt"})


class Seite(unittest.TestCase):
    def test_leer_und_mit_daten(self):
        import json
        con, k, ordner = hilfe.neue_db("buffbeweis")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        self.assertIn("Noch keine Aufzeichnung", versorgungseiten.seite_versorgung(con, k, T0, None, "buffs", {}))   # seit D-1 Versorgung › Buffs
        with con:
            for e in ablauf()[ROB]:
                con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                            (e["nr"], "j", e["zeit"], ROB, json.dumps({x: y for x, y in e.items() if x not in ("nr", "zeit")}), T0))
        html = versorgungseiten.seite_versorgung(con, k, T0 + 5000, None, "buffs", {})
        self.assertIn("überschreibt", html)
        self.assertIn("+1200 HP", html)
        self.assertIn("fällt ab", html)
        self.assertIn("Juju Power", html)
        d = buffbeweis.stand(con)
        self.assertEqual({x["item"]: x["urteil"] for x in d["nutzung"]}, {l: "Buff" for l in (I_PHALANX, I_DEFENSE, I_STAERKE, I_JUJU, I_FLASK, I_LUNGE)})
        phalanx = [x for x in d["buffs"] if x["item"] == I_PHALANX][0]
        self.assertEqual((phalanx["beleg"], phalanx["treffer"], phalanx["nutzungen"]), ("Zauber", 2, 2))


class LuaAufbau(unittest.TestCase):
    def test_journal_schreibt_die_zeilen_die_die_auswertung_liest(self):
        lua = (hilfe.HIER.parent / "addon" / "RobsHandel" / "Journal.lua").read_text(encoding="utf8")
        for art in ("buffs", "buff", "buffweg", "tod", "nutz"):
            self.assertIn('Schreib("%s", {' % art, lua)
        self.assertIn("local KURZ = 60", lua)
        self.assertIn('RH.Bei("UNIT_AURA"', lua)
        self.assertNotIn("C_Timer", lua.split("Versorgung, Stufe V0: Buff-Beweise")[-1])     # eigener Zeitgeber, wie im uebrigen Addon


if __name__ == "__main__":
    unittest.main()
