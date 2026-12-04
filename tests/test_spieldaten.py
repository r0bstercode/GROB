"""Itemdaten und Rezepte aus den Spieldaten (VT7d): DB2-Leser an selbst gebauten Bytes, Hotfixes, Rezeptbildung und die
Uebernahme-Regeln (fuellt Luecken, aendert nichts Fremdes). Kein Zugriff auf den Spielordner."""

import struct
import unittest

from handel.sammler import rezeptdatei, spieldaten as sd
from tests import hilfe

T = 1796000000


# ---------------------------------------------------------------------------------------------------------------------------------
# Bausteine fuer DB2-Dateien
# ---------------------------------------------------------------------------------------------------------------------------------

def kopf(anzahl, feldzahl, satzlaenge, textlaenge, flags, id_index, info, gemein, palette, abschnitte):
    return (b"WDC5" + struct.pack("<I", 5) + b"Test".ljust(128, b"\0")
            + struct.pack("<9IHH7I", anzahl, feldzahl, satzlaenge, textlaenge, 1, 2, 0, 0, 0, flags, id_index, feldzahl, 0, 0, info,
                          gemein, palette, abschnitte))


def abschnitt(schluessel, start, anzahl, textlaenge, ende_saetze, id_groesse, bez_groesse, offset_ids, kopien):
    return struct.pack("<Q8I", schluessel, start, anzahl, textlaenge, ende_saetze, id_groesse, bez_groesse, offset_ids, kopien)


FELDER_A = sd.felder("Text t, Zahl s4, Gemein i4, Pal i4, Arr i4x2, Kf f4")


def baue_normal():
    """Zwei Abschnitte: der erste mit zwei Datensaetzen (IDs 5 und 9), Kopie 11 <- 5, Beziehung; der zweite verschluesselt (Nullen)."""
    satzlaenge, n_alle = 10, 3
    texte = b"Hallo\0Welt\0"
    speicher = [(0, 32, 0, 0, 0, 0, 0),          # Text: Lage im Texteblock
                (32, 8, 0, 5, 0, 0, 0),          # Zahl: mit Vorzeichen gepackt
                (0, 0, 8, 2, 7, 0, 0),           # Gemein: Standard 7, ID 9 -> 99
                (40, 2, 12, 3, 0, 0, 0),         # Pal: Index in [10, 20, 30]
                (42, 1, 16, 4, 0, 0, 2),         # Arr: Index in Paare [1, 2], [3, 4]
                (48, 32, 0, 0, 0, 0, 0)]         # Kf: Kommazahl
    struktur = b"".join(struct.pack("<hH", 32 - b, 0) for b in (32, 0, 0, 0, 0, 32))
    info = b"".join(struct.pack("<HHIIIII", *s) for s in speicher)
    palette = struct.pack("<3I", 10, 20, 30) + struct.pack("<4I", 1, 2, 3, 4)
    gemein = struct.pack("<2I", 9, 99)

    def satz(nr, text_lage, zahl, pal, arr, kf):
        wert_text = text_lage + n_alle * satzlaenge - nr * satzlaenge
        v = wert_text | ((zahl & 0xFF) << 32) | (pal << 40) | (arr << 42) | (struct.unpack("<I", struct.pack("<f", kf))[0] << 48)
        return v.to_bytes(satzlaenge, "little")

    start = len(kopf(0, 0, 0, 0, 0, 0, 0, 0, 0, 0)) + 2 * 40 + len(struktur) + len(info) + len(palette) + len(gemein)
    saetze = satz(0, 0, -3, 2, 1, 1.5) + satz(1, 6, 4, 0, 0, 0.0)
    ids = struct.pack("<2I", 5, 9)
    kopien = struct.pack("<II", 11, 5)
    bez = struct.pack("<III", 2, 0, 0) + struct.pack("<IIII", 500, 0, 900, 1)
    teil1 = saetze + texte + ids + kopien + bez
    start2 = start + len(teil1)
    teil2 = bytes(satzlaenge) + struct.pack("<I", 0)
    k = kopf(n_alle, 6, satzlaenge, len(texte), 0, 0, len(info), len(gemein), len(palette), 2)
    k += abschnitt(0, start, 2, len(texte), 0, len(ids), len(bez), 0, 1)
    k += abschnitt(0x1234, start2, 1, 0, 0, 4, 0, 0, 0)
    return k + struktur + info + palette + gemein + teil1 + teil2


FELDER_D = sd.felder("Name t, Wert s2")


def baue_duenn():
    """Duenne Tabelle (Flag 1): Datensaetze hintereinander, Texte im Datensatz, auf 4 Bytes aufgefuellt."""
    struktur = struct.pack("<hH", 0, 0) + struct.pack("<hH", 16, 0)
    info = struct.pack("<HHIIIII", 0, 32, 0, 0, 0, 0, 0) + struct.pack("<HHIIIII", 32, 16, 0, 0, 0, 0, 0)
    s1 = b"Abc\0" + struct.pack("<h", -2) + b"\0\0"
    s2 = b"Defgh\0" + struct.pack("<h", 300)
    start = len(kopf(0, 0, 0, 0, 0, 0, 0, 0, 0, 0)) + 40 + len(struktur) + len(info)
    ende = start + len(s1) + len(s2)
    ids = struct.pack("<2I", 3, 4)
    offsets = struct.pack("<IH", start, len(s1)) + struct.pack("<IH", start + len(s1), len(s2))
    k = kopf(2, 2, 10, 0, 1 | 4, 0, len(info), 0, 0, 1) + abschnitt(0, start, 2, 0, ende, len(ids), 0, 2, 0)
    return k + struktur + info + s1 + s2 + ids + offsets


class Db2Leser(unittest.TestCase):
    def test_normale_tabelle_alle_speicherarten(self):
        d = sd.Db2(baue_normal(), FELDER_A, "A")
        z = d.zeilen()
        self.assertEqual(sorted(z), [5, 9, 11])
        self.assertEqual(z[5]["Text"], "Hallo")
        self.assertEqual(z[9]["Text"], "Welt")
        self.assertEqual(z[5]["Zahl"], -3)
        self.assertEqual(z[9]["Zahl"], 4)
        self.assertEqual((z[5]["Gemein"], z[9]["Gemein"]), (7, 99))
        self.assertEqual((z[5]["Pal"], z[9]["Pal"]), (30, 10))
        self.assertEqual((z[5]["Arr"], z[9]["Arr"]), ([3, 4], [1, 2]))
        self.assertAlmostEqual(z[5]["Kf"], 1.5)
        self.assertEqual((z[5]["_beziehung"], z[9]["_beziehung"]), (500, 900))
        self.assertEqual(z[11]["Text"], "Hallo")                     # Kopie
        self.assertEqual(d.verschluesselt, 1)                         # Abschnitt mit Nullen uebersprungen

    def test_duenne_tabelle(self):
        z = sd.Db2(baue_duenn(), FELDER_D, "D").zeilen()
        self.assertEqual(z, {3: {"Name": "Abc", "Wert": -2}, 4: {"Name": "Defgh", "Wert": 300}})

    def test_falscher_feldaufbau_wird_gemeldet(self):
        with self.assertRaises(sd.Db2Fehler):
            sd.Db2(baue_normal(), FELDER_A[:-1], "A")
        with self.assertRaises(sd.Db2Fehler):
            sd.Db2(baue_duenn(), sd.felder("Name t, Wert s4"), "D").zeilen()
        with self.assertRaises(sd.Db2Fehler):
            sd.Db2(b"WDBC" + bytes(300), FELDER_A, "X")

    def test_felder_text(self):
        self.assertEqual(sd.felder("A s4x2, B t, C f4"), [("A", "s", 4, 2), ("B", "t", 0, 1), ("C", "f", 4, 1)])

    def test_blte_verschluesselt_wird_null(self):
        def block(art, inhalt):
            return art + inhalt
        b1, b2 = block(b"N", b"abc"), block(b"E", b"xxxxxxxx")
        kopf_ = b"BLTE" + struct.pack(">I", 12 + 2 * 24) + struct.pack(">I", 0x0F000002)
        kopf_ += struct.pack(">II", len(b1), 3) + bytes(16) + struct.pack(">II", len(b2), 5) + bytes(16)
        self.assertEqual(sd.blte_tolerant(kopf_ + b1 + b2), b"abc" + bytes(5))


def hotfix_datei(eintraege, build=71139):
    b = b"XFTH" + struct.pack("<II", 9, build) + bytes(32)
    for push, tabelle, rid, zustand, daten in eintraege:
        b += b"XFTH" + struct.pack("<iIIIIIB3x", push, 0, 0, tabelle, rid, len(daten), zustand) + daten
    return b


class Hotfixes(unittest.TestCase):
    def test_lesen_und_anwenden(self):
        felder_ = sd.felder("Name t, Wert s2")
        b = hotfix_datei([(5, 77, 1, 1, b"Neu\0" + struct.pack("<h", 8)),
                          (3, 77, 1, 1, b"Alt\0" + struct.pack("<h", 1)),       # aeltere Push-Nummer verliert
                          (6, 77, 2, 2, b""),                                  # Datensatz entfernt
                          (7, 77, 4, 3, b""),                                  # ohne Daten: nichts
                          (8, 77, 5, 1, b"kaputt")])                           # passt nicht zum Aufbau
        build, hf = sd.hotfixes(b)
        self.assertEqual(build, 71139)
        zeilen = {1: {"Name": "Original", "Wert": 0}, 2: {"Name": "Weg", "Wert": 0}}
        n, weg, kaputt = sd.wende_hotfixes_an(zeilen, hf[77], felder_)
        self.assertEqual((n, weg, kaputt), (1, 1, 1))
        self.assertEqual(zeilen, {1: {"Name": "Neu", "Wert": 8}})

    def test_beziehung_am_ende(self):
        b = hotfix_datei([(1, 9, 10, 1, struct.pack("<hi", 3, 777))])
        zeilen = {}
        sd.wende_hotfixes_an(zeilen, sd.hotfixes(b)[1][9], sd.felder("Wert s2"), "SpellID")
        self.assertEqual(zeilen, {10: {"Wert": 3, "_beziehung": 777}})

    def test_falsche_fassung(self):
        with self.assertRaises(sd.Db2Fehler):
            sd.hotfixes(b"XFTH" + struct.pack("<II", 8, 1) + bytes(32))


def tabellen():
    """Kleine Spieldaten: ein Alchemie-Rezept mit Rezept-Gegenstand, ein Lehrer-Rezept, ein Verzauber-Rezept ohne Produkt,
    ein Zauber ohne Zutaten und Produkt (kein Rezept) und eine Faehigkeit ausserhalb der Berufe."""
    sparse = {
        118: dict(Display="Minor Healing Potion", ItemLevel=5, RequiredLevel=1, Stackable=5, SellPrice=5, InventoryType=0, OverallQualityID=1,
                  Bonding=0, Flags=[0, 0, 0, 0, 0], ExpansionID=0, RequiredSkillRank=0),
        2589: dict(Display="Linen Cloth", ItemLevel=5, RequiredLevel=0, Stackable=20, SellPrice=13, InventoryType=0, OverallQualityID=1,
                   Bonding=0, Flags=[0, -2147459068, 0, 0, 0], ExpansionID=0, RequiredSkillRank=0),
        5000: dict(Display="Recipe: Test", ItemLevel=10, RequiredLevel=0, Stackable=1, SellPrice=10, InventoryType=0, OverallQualityID=1,
                   Bonding=1, Flags=[0, 0, 0, 0, 0], ExpansionID=0, RequiredSkillRank=55),
        6000: dict(Display="Robe", ItemLevel=10, RequiredLevel=5, Stackable=1, SellPrice=100, InventoryType=20, OverallQualityID=2,
                   Bonding=2, Flags=[0, 0, 0, 0, 0], ExpansionID=0, RequiredSkillRank=0),
    }
    item = {118: dict(ClassID=0, SubclassID=1, IconFileDataID=134830), 2589: dict(ClassID=7, SubclassID=5, IconFileDataID=132889),
            5000: dict(ClassID=9, SubclassID=6, IconFileDataID=134939), 6000: dict(ClassID=4, SubclassID=1, IconFileDataID=0)}
    effekt = lambda spell, art, item_, menge, idx=0: dict(_beziehung=spell, DifficultyID=0, Effect=art, EffectItemType=item_, EffectBasePointsF=menge,
                                                         EffectIndex=idx)
    return dict(
        Item=item, ItemSparse=sparse,
        SpellName={2330: dict(Name="Minor Healing Potion"), 3170: dict(Name="Lehrertrank"), 7418: dict(Name="Enchant Bracer"),
                   2580: dict(Name="Find Minerals"), 100: dict(Name="Charge")},
        SpellEffect={1: effekt(2330, 24, 118, 1.0), 2: effekt(3170, 24, 118, 3.0), 3: effekt(7418, 53, 0, 0), 4: effekt(100, 24, 118, 1.0)},
        SpellReagents={1: dict(SpellID=2330, Reagent=[2589, 2589, 0], ReagentCount=[1, 2, 0]), 2: dict(SpellID=7418, Reagent=[2589], ReagentCount=[4])},
        SkillLineAbility={1: dict(ID=1, SkillLine=171, Spell=2330, MinSkillLineRank=1, TrivialSkillLineRankLow=55, TrivialSkillLineRankHigh=75,
                                  AcquireMethod=0),
                          2: dict(ID=2, SkillLine=171, Spell=3170, MinSkillLineRank=1, TrivialSkillLineRankLow=40, TrivialSkillLineRankHigh=55,
                                  AcquireMethod=1),
                          3: dict(ID=3, SkillLine=333, Spell=7418, MinSkillLineRank=1, TrivialSkillLineRankLow=10, TrivialSkillLineRankHigh=50,
                                  AcquireMethod=0),
                          4: dict(ID=4, SkillLine=186, Spell=2580, MinSkillLineRank=1, TrivialSkillLineRankLow=0, TrivialSkillLineRankHigh=0,
                                  AcquireMethod=1),
                          5: dict(ID=5, SkillLine=26, Spell=100, MinSkillLineRank=1, TrivialSkillLineRankLow=0, TrivialSkillLineRankHigh=0,
                                  AcquireMethod=0)},
        ItemEffect={50: dict(TriggerType=6, SpellID=2330), 51: dict(TriggerType=0, SpellID=483)},
        ItemXItemEffect={1: dict(ItemEffectID=50, _beziehung=5000), 2: dict(ItemEffectID=51, _beziehung=5000)},
    )


class Auswertung(unittest.TestCase):
    def test_items(self):
        i = sd.items(tabellen())
        self.assertEqual(i[2589]["name"], "Linen Cloth")
        self.assertEqual(i[2589]["is_crafting_reagent"], 1)
        self.assertEqual(i[2589]["inv_slot"], 31)                     # nicht anlegbar, wie TSM
        self.assertEqual(i[6000]["inv_slot"], 5)                      # Robe -> Brust, wie TSM
        self.assertIsNone(i[6000]["texture"])                         # 0 heisst: kein Bild in Item
        self.assertEqual((i[5000]["is_bop"], i[6000]["is_bop"]), (1, 0))
        self.assertEqual(i[118]["texture"], 134830)

    def test_rezepte(self):
        r = {x["zauber"]: x for x in sd.rezepte(tabellen())}
        self.assertEqual(sorted(r), [2330, 3170, 7418])               # Find Minerals: kein Rezept; Charge: kein Beruf
        a = r[2330]
        self.assertEqual((a["beruf"], a["produkt"], a["ausbeute"], a["zutaten"]), ("alchemy", "i:118", 1, {"i:2589": 3}))
        self.assertEqual((a["fertigkeit"], a["gelb"], a["gruen"], a["grau"]), (55, 55, 65, 75))
        self.assertEqual(a["rezept_item"], "i:5000")
        b = r[3170]
        self.assertEqual((b["ausbeute"], b["fertigkeit"], b["rezept_item"], b["erwerb"]), (3, None, None, 1))   # Lehrer: orange unbekannt
        self.assertEqual(b["gruen"], 48)                              # (40 + 55) / 2 aufgerundet
        c = r[7418]
        self.assertEqual((c["beruf"], c["produkt"], c["zutaten"]), ("enchanting", None, {"i:2589": 4}))
        self.assertIsNone(c["herkunft"])


def daten():
    t = tabellen()
    return dict(items=sd.items(t), rezepte=sd.rezepte(t), bericht=dict(build="1.60.1.71139", sekunden=0.1))


class Uebernahme(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("spieldaten")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def _item(self, schluessel):
        return self.con.execute("SELECT i.* FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", (schluessel,)).fetchone()

    def _fremde_daten(self):
        from handel.sammler.preisdatei import item_nummern
        with self.con:
            karte = item_nummern(self.con, ["i:118", "i:2589", "i:7777", "i:6000"])
            # TSM: Heiltrank mit anderem Haendlerpreis (bleibt), Stoff ohne Bild (wird gefuellt), ein Item nur von TSM
            self.con.execute("INSERT INTO item (item_nr, name, vendor_sell, texture, max_stack, is_bop, cache_version, erste_sichtung, letzte_sichtung) "
                             "VALUES (?,?,?,?,?,?,?,?,?)", (karte["i:118"], "Minor Healing Potion", 6, 134830, 5, 0, "20,enUS", T, T))
            self.con.execute("INSERT INTO item (item_nr, name, vendor_sell, texture, cache_version, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?,?,?,?)",
                             (karte["i:2589"], "Linen Cloth", 13, None, "20,enUS", T, T))
            self.con.execute("INSERT INTO item (item_nr, name, cache_version, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?,?)",
                             (karte["i:7777"], "Robe", "20,enUS", T, T))                          # gleicher Name wie 6000
            # Fojji: Rezept 2330 mit anderen Stufen und ohne Rezept-Gegenstand, mit eigenen Zutaten; Rezept 3170 ohne Zutaten
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, stufe_gelb, stufe_gruen, stufe_grau, herkunft, "
                             "daten_build, bekannt_seit) VALUES (2330,'alchemy','Minor Healing Potion','i:118',1,1,60,70,80,'beute','1.60.1.70532',?)", (T,))
            self.con.execute("INSERT INTO rezept_alle_zutat (zauber, item, menge) VALUES (2330,'i:2589',1)")
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, herkunft, daten_build, bekannt_seit) "
                             "VALUES (3170,'alchemy','Lehrertrank','i:118',3,40,'lehrer','1.60.1.70532',?)", (T,))

    def test_fuellt_luecken_und_aendert_nichts_fremdes(self):
        self._fremde_daten()
        text = sd.uebernimm(self.con, self.konfig, T, daten=daten())
        self.assertIn("4 Items", text)
        trank = self._item("i:118")
        self.assertEqual((trank["vendor_sell"], trank["cache_version"]), (6, "20,enUS"))      # TSM-Wert bleibt
        self.assertEqual(trank["item_level"], 5)                                              # Luecke gefuellt
        stoff = self._item("i:2589")
        self.assertEqual(stoff["texture"], 132889)
        self.assertEqual(stoff["cache_version"], "20,enUS")
        self.assertEqual(self._item("i:7777")["name"], "Robe")                                # nur TSM: bleibt
        self.assertIsNone(self._item("i:6000"))                                               # gleicher Name, in keinem Rezept: nicht neu
        rezept_item = self._item("i:5000")
        self.assertEqual(rezept_item["cache_version"], "spieldaten:1.60.1.71139")             # neu aus den Spieldaten
        r = self.con.execute("SELECT * FROM rezept_alle WHERE zauber=2330").fetchone()
        self.assertEqual((r["fertigkeit"], r["stufe_gelb"], r["stufe_gruen"], r["stufe_grau"], r["herkunft"]), (1, 60, 70, 80, "beute"))
        self.assertEqual(r["rezept_item"], "i:5000")                                          # Luecke gefuellt
        self.assertEqual([tuple(z) for z in self.con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=2330")], [("i:2589", 1)])
        r = self.con.execute("SELECT * FROM rezept_alle WHERE zauber=3170").fetchone()
        self.assertEqual((r["fertigkeit"], r["stufe_gelb"], r["daten_build"]), (40, 40, "1.60.1.70532"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM rezept_alle_zutat WHERE zauber=3170").fetchone()[0], 0)
        neu = self.con.execute("SELECT * FROM rezept_alle WHERE zauber=7418").fetchone()
        self.assertEqual((neu["daten_build"], neu["herkunft"], neu["beruf"]), ("spieldaten:1.60.1.71139", "unbekannt", "enchanting"))
        self.assertEqual([tuple(z) for z in self.con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=7418")], [("i:2589", 4)])
        self.assertFalse(rezeptdatei.nachlesen_noetig(self.con))                              # Fojji-Datei wird nicht neu gelesen

    def test_ohne_fremde_quellen_traegt_es_allein(self):
        sd.uebernimm(self.con, self.konfig, T, daten=daten())
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM item").fetchone()[0], 4)
        self.assertEqual(self._item("i:6000")["name"], "Robe")
        rezepte = {z[0]: tuple(z) for z in self.con.execute("SELECT zauber, herkunft, fertigkeit, stufe_gelb FROM rezept_alle")}
        self.assertEqual(sorted(rezepte), [2330, 3170, 7418])
        self.assertEqual(rezepte[3170][1], "automatisch")
        self.assertEqual(rezepte[2330][2:], (55, 55))

    def test_zweiter_lauf_ohne_neue_daten_liest_nicht_und_fuellt_nach(self):
        sd.uebernimm(self.con, self.konfig, T, daten=daten())
        # Fojji ersetzt rezept_alle (wie rezeptdatei.verarbeite): danach fuellt ein Lauf ohne Spieldaten-Zugriff die Luecken wieder
        with self.con:
            self.con.execute("DELETE FROM rezept_alle_zutat")
            self.con.execute("DELETE FROM rezept_alle")
        self.assertIn("3 Rezepte", sd.uebernimm(self.con, self.konfig, T + 60))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM rezept_alle").fetchone()[0], 3)
        self.assertIsNone(sd.uebernimm(self.con, self.konfig, T + 120))                     # nichts mehr zu tun

    def test_spieldaten_unlesbar_aendert_nichts(self):
        with self.assertRaises(Exception):
            sd.uebernimm(self.con, self.konfig, T)                                             # kein Spielordner im Test
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM item").fetchone()[0], 0)

    def test_abgleich(self):
        self._fremde_daten()
        sd.uebernimm(self.con, self.konfig, T, daten=daten())
        a = sd.abgleich(self.con)
        self.assertEqual(a["items"]["vendor_sell"]["abweichend"], 1)
        self.assertEqual(a["items"]["vendor_sell"]["beispiele"], [(118, 5, 6)])
        self.assertEqual(a["items"]["nur_fremd"], 1)                                          # 7777
        self.assertEqual(a["rezepte"]["nur_spiel"], 1)                                        # 7418 zaehlt nicht als fremd
        self.assertEqual(a["rezepte"]["stufe_gelb"]["abweichend"], 1)
        self.assertEqual(a["rezepte"]["zutaten"]["abweichend"], 1)


if __name__ == "__main__":
    unittest.main()
