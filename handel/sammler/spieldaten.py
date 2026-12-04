"""Itemdaten und alle Rezepte aus den lokalen Spieldaten (Schritt VT7d). Nur lesend, nur Standardbibliothek, kein Netz.

Weg: CASC (wie handel.icons) -> DB2-Dateien im Format WDC5 -> Tabellen Item, ItemSparse, SpellName, SpellEffect, SpellReagents,
SkillLineAbility, SkillLine. Dazu die Nachtraege des Servers (Hotfixes) aus _forever_\\Cache\\ADB\\<Sprache>\\DBCache.bin: dort
stehen u. a. die Forever-eigenen Itemnamen.

Die Spieldaten sind eine weitere Quelle neben TSM (Itemcache) und FojjiCore_Professions (Recipes.lua). Sie fuellen nur Luecken:
Was TSM oder Fojji schon geliefert haben, bleibt stehen (uebernimm). abgleich() zeigt, wie weit beide uebereinstimmen.

Feldaufbau der Tabellen: aus WoWDBDefs (Layout-Kennung je Tabelle unten). Passt die Kennung einer Datei nicht (neuer Client-Build
mit anderem Aufbau), wird die Tabelle nicht gelesen und der Lauf meldet das; dann bleibt alles, wie es war.
Verschluesselte Teile der DB2-Dateien (einzelne Datensaetze, deren Schluessel der Client nicht hat) werden uebersprungen.

Spezialisierungen (Welle 7, 04.12.2026): Ein Rezept als Gegenstand nennt in ItemSparse.RequiredAbility den Zauber, den der
Charakter dafuer kennen muss (z. B. "Plans: ..." verlangt Armorsmith). Das steht je Rezept in spiel_rezept.verlangt_zauber;
die Zauber, die so verlangt werden und selbst eine Faehigkeit desselben Berufs sind (SkillLineAbility), stehen als
Spezialisierungen in spiel_spezialisierung. Am 04.12.2026 (Build 71139) waren das 10: Schmiedekunst 5, Lederverarbeitung 3,
Ingenieurskunst 2; Schneiderei hat in diesem Client keine. Rezepte, die nur ein Lehrer lehrt, haben keinen Gegenstand: Ob sie eine
Spezialisierung verlangen, steht nicht in den Spieldaten (das weiss nur der Server), dann bleibt verlangt_zauber leer (NULL).
"""

import os
import struct
import time
import zlib

from .. import icons
from ..daten import db as dbm

QUELLE = "spieldaten"

# Tabellen: Dateinummer im CASC, Tabellenkennung, Layout-Kennung. Am 01.12.2026 aus der Tabellenliste von Wow.exe (Build 71139) gelesen;
# die Layout-Kennungen passen zu WoWDBDefs.
TABELLEN = {
    "Item": (841626, 1344507586, 0x9A2A4834),
    "ItemSparse": (1572924, 2442913102, 0x6FCC3191),
    "SpellName": (1990283, 1187407512, 0x782EE721),
    "SpellEffect": (1140088, 4030871717, 0x5362E3D4),
    "SpellReagents": (841946, 2875640223, 0xFF40D202),
    "SkillLineAbility": (1266278, 4282664694, 0x224F7EA0),
    "SkillLine": (1240935, 3040725462, 0x6763217C),
    "ItemEffect": (969941, 1073915313, 0x4CA77678),
    "ItemXItemEffect": (3177687, 13330255, 0x96F083AD),
}

# Felder je Tabelle in Dateireihenfolge (ohne Felder, die nicht im Datensatz stehen). Art: i = ganze Zahl ohne Vorzeichen,
# s = ganze Zahl mit Vorzeichen, f = Kommazahl, t = Text.
FELDER = {
    "Item": "ClassID s4, SubclassID i1, Material i1, InventoryType s1, SheatheType i1, ItemPetFoodID s4, Sound_override_subclassID s1, "
            "IconFileDataID s4, ItemGroupSoundsID i4, ContentTuningID s4, ModifiedCraftingReagentItemID s4, AmmunitionType i1, CraftingQualityID s4, "
            "ItemSquishEraID s4, RecraftReagentCountPercentage f4, OrderSource i1",
    "ItemSparse": "Description t, Display3 t, Display2 t, Display1 t, Display t, ExpansionID s4, DmgVariance f4, LimitCategory s4, "
                  "DurationInInventory i4, QualityModifier f4, BagFamily i4, StartQuestID s4, LanguageID s4, ItemRange f4, StatPercentageOfSocket f4x10, "
                  "StatPercentEditor s4x10, StatModifier_bonusStat s4x10, Stackable s4, MaxCount s4, MinReputation s4, RequiredAbility i4, "
                  "AllowableRace s4x2, SellPrice i4, BuyPrice i4, VendorStackCount i4, PriceVariance f4, PriceRandomValue f4, Flags s4x5, "
                  "OppositeFactionItemID s4, ModifiedCraftingReagentItemID s4, ContentTuningID s4, PlayerLevelToItemLevelCurveID s4, "
                  "ItemLevelOffsetCurveID s4, ItemLevelOffsetItemLevel s4, ItemSquishEraID s4, ItemNameDescriptionID i2, RequiredTransmogHoliday i2, "
                  "RequiredHoliday i2, Gem_properties i2, Socket_match_enchantment_ID i2, TotemCategoryID i2, InstanceBound i2, ZoneBound i2x2, "
                  "ItemSet i2, LockID i2, PageID i2, ItemDelay i2, MinFactionID i2, RequiredSkillRank i2, RequiredSkill i2, ItemLevel i2, "
                  "AllowableClass s2, ArtifactID i1, SpellWeight i1, SpellWeightCategory i1, SocketType i1x3, SheatheType i1, Material i1, "
                  "PageMaterialID i1, Bonding i1, DamageType i1, ContainerSlots i1, RequiredPVPMedal i1, RequiredPVPRank s1, RequiredLevel s1, "
                  "InventoryType s1, OverallQualityID s1, AmmunitionType i1",
    "SpellName": "Name t",
    "SpellEffect": "EffectAura s2, DifficultyID s2, EffectIndex s4, Effect i4, EffectAmplitude f4, EffectAttributes s4, EffectAuraPeriod s4, "
                   "EffectBonusCoefficient f4, EffectChainAmplitude f4, EffectChainTargets s4, EffectItemType s4, EffectMechanic s4, "
                   "EffectPointsPerResource f4, EffectPos_facing f4, EffectRealPointsPerLevel f4, EffectTriggerSpell s4, BonusCoefficientFromAP f4, "
                   "PvpMultiplier f4, Coefficient f4, Variance f4, ResourceCoefficient f4, GroupSizeBasePointsCoefficient f4, EffectBasePointsF f4, "
                   "ScalingClass s4, Node_Feld s4, EffectMiscValue s4x2, EffectRadiusIndex i4x2, EffectSpellClassMask s4x4, ImplicitTarget s2x2",
    "SpellReagents": "SpellID s4, Reagent s4x8, ReagentCount s2x8, ReagentReCraftCount s2x8, ReagentSource i1x8",
    "SkillLineAbility": "AbilityVerb t, AbilityAllVerb t, ID s4, SkillLine s2, Spell s4, MinSkillLineRank s2, ClassMask s4, SupercedesSpell s4, "
                        "AcquireMethod s4, TrivialSkillLineRankHigh s2, TrivialSkillLineRankLow s2, Flags s4, NumSkillUps s1, UniqueBit s2, "
                        "TradeSkillCategoryID s2, SkillupSkillLineID s2, Feld_5_5_4 s4x2, RaceMasks s4x2",
    "SkillLine": "DisplayName t, AlternateVerb t, Description t, HordeDisplayName t, NeutralDisplayName t, ID s4, CategoryID s1, SpellIconFileID s4, "
                 "CanLink s1, ParentSkillLineID i4, ParentTierIndex s4, Flags s4, SpellBookSpellID s4, ExpansionNameSharedStringID s4, "
                 "HordeExpansionNameSharedStringID s4",
    "ItemEffect": "LegacySlotIndex i1, TriggerType i1, Charges s2, CoolDownMSec s4, CategoryCoolDownMSec s4, SpellCategoryID i2, SpellID s4, "
                  "ChrSpecializationID i2, PlayerConditionID s4",
    "ItemXItemEffect": "ItemEffectID s4",
}
# Felder, die nicht in der DB2-Datei, aber in einem Hotfix-Datensatz am Ende stehen (Beziehung zur Elterntabelle)
BEZIEHUNG = {"SpellEffect": "SpellID", "ItemXItemEffect": "ItemID"}


def felder(text):
    """'Name s4x2, Text t' -> [(Name, Art, Breite in Bytes, Anzahl)]. Art: i ohne Vorzeichen, s mit Vorzeichen, f Kommazahl, t Text."""
    aus = []
    for teil in text.split(","):
        name, typ = teil.split()
        anzahl = int(typ.split("x")[1]) if "x" in typ else 1
        typ = typ.split("x")[0]
        aus.append((name, typ[0], int(typ[1:] or 0), anzahl))
    return aus


# Sprache -> Kennzeichen im CASC (Locale-Flags)
SPRACHEN = {"enUS": 0x2, "koKR": 0x4, "frFR": 0x10, "deDE": 0x20, "zhCN": 0x40, "esES": 0x80, "zhTW": 0x100, "enGB": 0x200,
            "esMX": 0x1000, "ruRU": 0x2000, "ptBR": 0x4000, "itIT": 0x8000}

# Berufe: Fertigkeitslinie des Spiels -> Name wie in rezept_alle (FojjiCore_Professions)
BERUFE = {171: "alchemy", 164: "blacksmithing", 185: "cooking", 333: "enchanting", 202: "engineering", 129: "first-aid", 356: "fishing",
          182: "herbalism", 165: "leatherworking", 186: "mining", 393: "skinning", 197: "tailoring"}
EFFEKT_ITEM = 24          # Zaubereffekt "Gegenstand herstellen"


class Db2Fehler(ValueError):
    pass


def _cstring(b, pos):
    ende = b.index(b"\0", pos)
    return b[pos:ende].decode("utf8", "replace"), ende + 1


def _vorzeichen(v, bits):
    return v - (1 << bits) if bits and v >> (bits - 1) & 1 else v


def _wert(v, art, bits):
    if art == "f":
        return struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0]
    if art == "s":
        return _vorzeichen(v, bits)
    return v


def flach(b, pos, felder):
    """Liest einen Datensatz ohne Bitpacking (duenne DB2-Tabellen, Hotfixes): Felder hintereinander in voller Breite, Texte mit
    Null-Ende. Gibt (dict, neue Lage) zurueck."""
    z = {}
    for name, art, breite, anzahl in felder:
        werte = []
        for _ in range(anzahl):
            if art == "t":
                v, pos = _cstring(b, pos)
            else:
                if pos + breite > len(b):
                    raise Db2Fehler("Datensatz zu kurz bei %s" % name)
                v = _wert(int.from_bytes(b[pos:pos + breite], "little"), art, 8 * breite)
                pos += breite
            werte.append(v)
        z[name] = werte if anzahl > 1 else werte[0]
    return z, pos


class Db2:
    """Eine DB2-Datei im Format WDC3/WDC4/WDC5. zeilen() liefert {id: {Feld: Wert}}; Arrays als Liste.
    Ein Feld, das ueber die Beziehungstabelle kommt (z. B. SpellID in SpellEffect), steht unter '_beziehung'."""

    def __init__(self, b, felder, name="?"):
        self.b, self.name, self.felder = b, name, felder
        magie = b[:4]
        if magie not in (b"WDC3", b"WDC4", b"WDC5"):
            raise Db2Fehler("%s: unbekanntes Format %r" % (name, magie))
        pos = 136 if magie == b"WDC5" else 4          # WDC5: Fassung (4 Bytes) und Schema-Text (128 Bytes)
        (self.anzahl, self.feldzahl, self.satzlaenge, self.textlaenge, self.tabelle, self.layout, self.min_id, self.max_id, self.sprache,
         self.flags, self.id_index, _gesamt, _bitpack, _nachschlag, info_groesse, gemein_groesse, palette_groesse,
         abschnitte) = struct.unpack_from("<9IHH7I", b, pos)
        pos += 68
        self.abschnitte = []
        for _ in range(abschnitte):
            k = struct.unpack_from("<Q8I", b, pos)
            self.abschnitte.append(dict(schluessel=k[0], start=k[1], anzahl=k[2], textlaenge=k[3], ende_saetze=k[4], id_groesse=k[5],
                                        bez_groesse=k[6], offset_ids=k[7], kopien=k[8]))
            pos += 40
        self.struktur = []
        for _ in range(self.feldzahl):
            groesse, lage = struct.unpack_from("<hH", b, pos)
            self.struktur.append((32 - groesse, lage))
            pos += 4
        self.speicher = [struct.unpack_from("<HHIIIII", b, pos + 24 * i) for i in range(info_groesse // 24)]  # bit_lage, bits, zusatz, art, d0, d1, d2
        pos += info_groesse
        self.palette, self.gemein = {}, {}
        p = pos
        for i, s in enumerate(self.speicher):
            if s[3] in (3, 4) and s[2]:
                self.palette[i] = struct.unpack_from("<%dI" % (s[2] // 4), b, p)
                p += s[2]
        pos += palette_groesse
        p = pos
        for i, s in enumerate(self.speicher):
            if s[3] == 2 and s[2]:
                werte = struct.unpack_from("<%dI" % (s[2] // 4), b, p)
                self.gemein[i] = dict(zip(werte[0::2], werte[1::2]))
                p += s[2]
        if len(felder) != self.feldzahl:
            raise Db2Fehler("%s: %d Felder in der Datei, %d erwartet" % (name, self.feldzahl, len(felder)))
        self.verschluesselt = 0
        self.kopien = []

    @property
    def duenn(self):
        return bool(self.flags & 1)

    def _saetze(self):
        """Je Datensatz (id oder None, Start, Laenge, globaler Index, Beziehungswert oder None); die Kopien sammelt self.kopien."""
        b = self.b
        gesamt = 0
        self.kopien = []
        self.verschluesselt = 0
        for a in self.abschnitte:
            if a["schluessel"]:
                probe = b[a["start"]:a["start"] + max(1, min(64, a["anzahl"] * self.satzlaenge))]
                if not any(probe):
                    gesamt += a["anzahl"]             # verschluesselt; der Client hat den Schluessel nicht, die Bytes sind Nullen
                    self.verschluesselt += a["anzahl"]
                    continue
            pos = a["ende_saetze"] if self.duenn else a["start"] + a["anzahl"] * self.satzlaenge + a["textlaenge"]
            ids = struct.unpack_from("<%dI" % (a["id_groesse"] // 4), b, pos) if a["id_groesse"] else None
            pos += a["id_groesse"]
            self.kopien.extend(struct.unpack_from("<II", b, pos + 8 * k) for k in range(a["kopien"]))
            pos += 8 * a["kopien"]
            offsets = [struct.unpack_from("<IH", b, pos + 6 * k) for k in range(a["offset_ids"])]
            pos += 6 * a["offset_ids"]
            bez = {}
            if a["bez_groesse"]:
                n = struct.unpack_from("<I", b, pos)[0]
                for k in range(n):
                    fremd, idx = struct.unpack_from("<II", b, pos + 12 + 8 * k)
                    bez[idx] = fremd
            for i in range(a["anzahl"]):
                if self.duenn:
                    start, laenge = offsets[i]
                else:
                    start, laenge = a["start"] + i * self.satzlaenge, self.satzlaenge
                yield (ids[i] if ids else None), start, laenge, gesamt + i, bez.get(i)
            gesamt += a["anzahl"]

    def zeilen(self):
        b, felder = self.b, self.felder
        aus = {}
        alle = sum(a["anzahl"] for a in self.abschnitte)
        for sid, start, laenge, nr, bez in self._saetze():
            if self.duenn:
                z, ende = flach(b, start, felder)
                if not 0 <= laenge - (ende - start) <= 3:      # Datensaetze sind auf 4 Bytes aufgefuellt
                    raise Db2Fehler("%s: Datensatz %s hat %d statt %d Bytes; der Feldaufbau passt nicht" % (self.name, sid, ende - start, laenge))
            else:
                z = {}
                satz = int.from_bytes(b[start:start + laenge], "little")
                for i, (name, art, _breite, _anzahl) in enumerate(felder):
                    bitlage, bits, _zusatz, sart, d0, _d1, d2 = self.speicher[i]
                    if sart == 0:
                        ebits = self.struktur[i][0] or 32
                        n = max(1, bits // ebits)
                        werte = [(satz >> (bitlage + k * ebits)) & ((1 << ebits) - 1) for k in range(n)]
                        if art == "t":
                            werte = [self._text(nr * self.satzlaenge + bitlage // 8 + 4 * k + v - alle * self.satzlaenge) if v else ""
                                     for k, v in enumerate(werte)]
                        else:
                            werte = [_wert(v, art, ebits) for v in werte]
                        z[name] = werte if n > 1 else werte[0]
                    elif sart in (1, 5):
                        v = (satz >> bitlage) & ((1 << bits) - 1)
                        z[name] = _wert(_vorzeichen(v, bits) & 0xFFFFFFFF if sart == 5 else v, art, 32)
                    elif sart == 2:
                        z[name] = _wert(d0, art, 32)       # Standardwert; abweichende Werte je ID unten
                    elif sart == 3:
                        z[name] = _wert(self.palette[i][(satz >> bitlage) & ((1 << bits) - 1)], art, 32)
                    elif sart == 4:
                        v = (satz >> bitlage) & ((1 << bits) - 1)
                        z[name] = [_wert(x, art, 32) for x in self.palette[i][v * d2:(v + 1) * d2]]
                    else:
                        raise Db2Fehler("%s: unbekannte Speicherart %d" % (self.name, sart))
            if sid is None:
                sid = z[felder[self.id_index][0]]
            for i, gemein in self.gemein.items():
                if sid in gemein:
                    z[felder[i][0]] = _wert(gemein[sid], felder[i][1], 32)
            if bez is not None:
                z["_beziehung"] = bez
            aus[sid] = z
        for neu, alt in self.kopien:
            if alt in aus and neu not in aus:
                aus[neu] = dict(aus[alt])
        return aus

    def _text(self, lage):
        if not hasattr(self, "_texte"):
            teile = []
            for a in self.abschnitte:
                s = a["start"] + a["anzahl"] * self.satzlaenge
                teile.append(self.b[s:s + a["textlaenge"]])
            self._texte = b"".join(teile)
        try:
            return _cstring(self._texte, lage)[0]
        except ValueError:
            return ""


# ---------------------------------------------------------------------------------------------------------------------------------
# Hotfixes: _forever_\Cache\ADB\<Sprache>\DBCache.bin (Fassung 9). Kopf: 'XFTH', Fassung, Build, 32 Bytes Pruefsumme. Je Eintrag
# 32 Bytes Kopf ('XFTH', Push-Nummer, eindeutige Nummer, unbekannt, Tabellenkennung, Datensatz-ID, Laenge, Zustand) und die Daten.
# Zustand 1: gueltiger Datensatz (flach, ohne ID, mit Beziehungsfeld am Ende), 2: Datensatz entfernt, 3/4: ohne Daten.
# ---------------------------------------------------------------------------------------------------------------------------------

def hotfixes(b):
    """Gibt (build, {tabellenkennung: {id: (zustand, daten)}}) zurueck; spaetere Push-Nummern gewinnen."""
    if b[:4] != b"XFTH":
        raise Db2Fehler("DBCache.bin hat einen unbekannten Kopf")
    fassung, build = struct.unpack_from("<II", b, 4)
    if fassung != 9:
        raise Db2Fehler("DBCache.bin hat Fassung %d (gelesen wird Fassung 9)" % fassung)
    eintraege = []
    pos = 44
    while pos + 32 <= len(b):
        magie, push, _eindeutig, _x, tabelle, rid, laenge, zustand = struct.unpack_from("<4siIIIIIB", b, pos)
        if magie != b"XFTH":
            break
        eintraege.append((push, len(eintraege), tabelle, rid, zustand, b[pos + 32:pos + 32 + laenge]))
        pos += 32 + laenge
    aus = {}
    for _push, _nr, tabelle, rid, zustand, daten in sorted(eintraege, key=lambda e: (e[0], e[1])):
        if zustand in (1, 2):
            aus.setdefault(tabelle, {})[rid] = (zustand, daten)
    return build, aus


def wende_hotfixes_an(zeilen, eintraege, felder_, beziehung=None):
    """Traegt Hotfix-Datensaetze in die Zeilen einer Tabelle ein. Gibt (neu oder geaendert, entfernt, unlesbar) zurueck."""
    gesamt = felder_ + ([(beziehung, "s", 4, 1)] if beziehung else [])
    n = weg = kaputt = 0
    for rid, (zustand, daten) in eintraege.items():
        if zustand == 2:
            weg += zeilen.pop(rid, None) is not None
            continue
        try:
            z, ende = flach(daten, 0, gesamt)
        except (Db2Fehler, ValueError):
            kaputt += 1
            continue
        if ende != len(daten):
            kaputt += 1
            continue
        if beziehung:
            z["_beziehung"] = z.pop(beziehung)
        zeilen[rid] = z
        n += 1
    return n, weg, kaputt


# ---------------------------------------------------------------------------------------------------------------------------------
# Zugriff auf die Spieldaten (CASC ueber handel.icons)
# ---------------------------------------------------------------------------------------------------------------------------------

def blte_tolerant(b):
    """Wie icons.blte, aber verschluesselte Bloecke werden zu Nullen (die DB2-Datei kennzeichnet diese Abschnitte selbst)."""
    if b[:4] != b"BLTE":
        raise Db2Fehler("kein BLTE-Block")
    kopf = struct.unpack_from(">I", b, 4)[0]
    if kopf == 0:
        return icons.blte(b)
    n = struct.unpack_from(">I", b, 8)[0] & 0xFFFFFF
    pos, aus = kopf, []
    for i in range(n):
        c, u = struct.unpack_from(">II", b, 12 + i * 24)
        art = b[pos:pos + 1]
        if art == b"N":
            aus.append(b[pos + 1:pos + c])
        elif art == b"Z":
            aus.append(zlib.decompress(b[pos + 1:pos + c]))
        elif art == b"E":
            aus.append(bytes(u))
        else:
            raise Db2Fehler("unbekannter BLTE-Block %r" % art)
        pos += c
    return b"".join(aus)


def sprache(wow):
    """Textsprache des Clients aus WTF\\Config.wtf (SET textLocale), sonst enUS. wow: der Ordner _forever_."""
    try:
        with open(os.path.join(str(wow), "WTF", "Config.wtf"), encoding="utf8", errors="replace") as f:
            for z in f:
                if z.startswith("SET textLocale"):
                    return z.split('"')[1]
    except (OSError, IndexError):
        pass
    return "enUS"


class Archiv:
    """Die DB2-Dateien des installierten Clients. wurzel: Ordner ueber _forever_."""

    def __init__(self, wurzel, sprache_="enUS"):
        icons.WOW = str(wurzel)
        icons.DATA = os.path.join(str(wurzel), "Data")
        self.data = icons.DATA
        aktiv = [z for z in icons.build_info() if z.get("Active", "1") == "1"]
        eigene = [z for z in aktiv if z.get("Product") == "wowf"] or aktiv
        bi = eigene[0]
        self.build = bi.get("Version") or bi.get("Build Key")
        bc = icons.config(bi["Build Key"])
        self.idx = icons.Index()
        self.enc = icons.encoding_tabelle(self.idx.lies(bytes.fromhex(bc["encoding"][1])))
        self.funde = icons.root_tabelle(self.idx.lies(self.enc[bytes.fromhex(bc["root"][0])]), {t[0] for t in TABELLEN.values()})
        self.sprache = sprache_
        self.flag = SPRACHEN.get(sprache_, 0x2)

    def datei(self, name):
        fid = TABELLEN[name][0]
        eintraege = self.funde.get(fid) or []
        passend = [e for e in eintraege if e[0] & self.flag] + [e for e in eintraege if not e[0] & self.flag]
        for _locale, _flags, ck in passend:
            ek = self.enc.get(ck)
            if ek is None or ek[:9] not in self.idx.e:
                continue
            archiv, offset, groesse = self.idx.e[ek[:9]]
            with open(os.path.join(self.data, "data", "data.%03d" % archiv), "rb") as f:
                f.seek(offset)
                roh = f.read(groesse)
            return blte_tolerant(roh[30:])
        raise Db2Fehler("%s (Datei %d) ist lokal nicht vorhanden" % (name, fid))

    def tabelle(self, name):
        _fid, kennung, layout = TABELLEN[name]
        d = Db2(self.datei(name), felder(FELDER[name]), name)
        if d.tabelle != kennung:
            raise Db2Fehler("%s: Tabellenkennung %d statt %d" % (name, d.tabelle, kennung))
        if d.layout != layout:
            raise Db2Fehler("%s: Aufbau %08X statt %08X (neuer Client-Build mit geaendertem Aufbau)" % (name, d.layout, layout))
        return d


# ---------------------------------------------------------------------------------------------------------------------------------
# Lesen: Items und Rezepte
# ---------------------------------------------------------------------------------------------------------------------------------

def lade_tabellen(archiv, hotfix_bytes=None):
    """Liest alle Tabellen und wendet die Hotfixes an. Gibt (tabellen {name: zeilen}, bericht) zurueck."""
    tabellen, bericht = {}, dict(build=archiv.build, sprache=archiv.sprache, verschluesselt={}, hotfix={})
    hf = {}
    if hotfix_bytes:
        try:
            hbuild, hf = hotfixes(hotfix_bytes)
            bericht["hotfix_build"] = hbuild
            if archiv.build and not str(archiv.build).endswith("." + str(hbuild)):
                hf = {}                                  # Cache von einem anderen Build: nicht anwenden
                bericht["hotfix_hinweis"] = "Hotfix-Cache ist von Build %s, der Client ist %s; nicht angewandt" % (hbuild, archiv.build)
        except Db2Fehler as e:
            bericht["hotfix_hinweis"] = str(e)
    for name in TABELLEN:
        d = archiv.tabelle(name)
        zeilen = d.zeilen()
        bericht["verschluesselt"][name] = d.verschluesselt
        eintraege = hf.get(TABELLEN[name][1])
        if eintraege:
            bericht["hotfix"][name] = wende_hotfixes_an(zeilen, eintraege, felder(FELDER[name]), BEZIEHUNG.get(name))
        tabellen[name] = zeilen
    return tabellen, bericht


# Ausruestungsplatz wie im TSM-Itemcache: TSM fasst einige Arten zusammen (Robe -> Brust, Schild -> Nebenhand, Distanz rechts ->
# Distanz) und schreibt 31 fuer "nicht anlegbar". Am 01.12.2026 an 12.258 Items abgelesen; alle anderen Werte sind gleich.
PLATZ_WIE_TSM = {0: 31, 14: 22, 20: 5, 26: 15}


def items(tabellen):
    """{Item-ID: dict mit den Spalten der Tabelle item}. Nur Items mit Namen (ItemSparse)."""
    grund = tabellen["Item"]
    aus = {}
    for iid, s in tabellen["ItemSparse"].items():
        g = grund.get(iid) or {}
        flags = s["Flags"] if isinstance(s["Flags"], list) else [s["Flags"]]
        aus[iid] = dict(name=s["Display"] or None, item_level=s["ItemLevel"], min_level=s["RequiredLevel"], max_stack=s["Stackable"],
                        vendor_sell=s["SellPrice"], inv_slot=PLATZ_WIE_TSM.get(s["InventoryType"], s["InventoryType"]), texture=g.get("IconFileDataID") or None, class_id=g.get("ClassID"),
                        sub_class_id=g.get("SubclassID"), quality=s["OverallQualityID"], is_bop=int(s["Bonding"] == 1),
                        is_crafting_reagent=int(bool(len(flags) > 1 and flags[1] & 0x80000000)), expansion_id=s["ExpansionID"])
    return aus


def rezepte(tabellen):
    """Alle Rezepte der Berufe: Liste dicts wie rezeptdatei.lies (zauber, beruf, name, produkt, ausbeute, fertigkeit, gelb, gruen,
    grau, zutaten{item: menge}). Die Herkunft (Lehrer, Haendler, Beute) steht nicht in den Spieldaten: herkunft None."""
    namen = tabellen["SpellName"]
    effekte = {}
    for e in tabellen["SpellEffect"].values():
        if e.get("_beziehung") and e["DifficultyID"] == 0:
            effekte.setdefault(e["_beziehung"], []).append(e)
    zutaten = {}
    for r in tabellen["SpellReagents"].values():
        z = {}
        for item, menge in zip(r["Reagent"], r["ReagentCount"]):
            if item > 0 and menge > 0:
                z["i:%d" % item] = z.get("i:%d" % item, 0) + menge
        if z:
            zutaten[r["SpellID"]] = z
    # Rezepte als Gegenstand: Item der Klasse 9 (Rezept) mit einem Item-Effekt "Zauber lernen" (Ausloeser 6)
    lehrt = {}
    effekt_item = {x["ItemEffectID"]: x.get("_beziehung") for x in tabellen.get("ItemXItemEffect", {}).values()}
    grund, sparse = tabellen["Item"], tabellen["ItemSparse"]
    for eid, ie in tabellen.get("ItemEffect", {}).items():
        item = effekt_item.get(eid)
        if ie["TriggerType"] == 6 and item and (grund.get(item) or {}).get("ClassID") == 9 and item in sparse:
            lehrt.setdefault(ie["SpellID"], []).append(item)
    aus = {}
    for a in sorted(tabellen["SkillLineAbility"].values(), key=lambda a: a["ID"]):
        beruf = BERUFE.get(a["SkillLine"])
        zauber = a["Spell"]
        if not beruf or zauber in aus:
            continue
        herstellen = [e for e in effekte.get(zauber, []) if e["Effect"] == EFFEKT_ITEM and e["EffectItemType"] > 0]
        if not herstellen and zauber not in zutaten:
            continue                                     # kein Rezept (z. B. Kraeutersuche, Rangzauber)
        e = min(herstellen, key=lambda e: e["EffectIndex"]) if herstellen else None
        gelb, grau = a["TrivialSkillLineRankLow"], a["TrivialSkillLineRankHigh"]
        rezept_item = min(lehrt[zauber]) if zauber in lehrt else None
        # Ab wann orange (lernbar): beim Rezept als Gegenstand dessen noetige Fertigkeit; sonst steht es nur beim Lehrer und nicht in den
        # Spieldaten (MinSkillLineRank ist meist 1 und traf am 01.12.2026 nur 3 von 14 Fojji-Werten, deshalb nicht benutzt).
        orange = sparse[rezept_item]["RequiredSkillRank"] if rezept_item else None
        # Was das Rezept als Gegenstand verlangt (ItemSparse.RequiredAbility, z. B. eine Spezialisierung): 0 = nichts,
        # None = kein Gegenstand, die Spieldaten sagen dann nichts
        verlangt = (sparse[rezept_item].get("RequiredAbility") or 0) if rezept_item else None
        aus[zauber] = dict(zauber=zauber, beruf=beruf, name=(namen.get(zauber) or {}).get("Name"), produkt=("i:%d" % e["EffectItemType"]) if e else None,
                           ausbeute=max(1, int(round(e["EffectBasePointsF"]))) if e else 1, fertigkeit=orange or None, gelb=gelb or None,
                           gruen=(gelb + grau + 1) // 2 if gelb and grau else None, grau=grau or None, zutaten=zutaten.get(zauber, {}),
                           rezept_item=("i:%d" % rezept_item) if rezept_item else None, erwerb=a["AcquireMethod"], herkunft=None,
                           verlangt_zauber=verlangt)
    return list(aus.values())


def spezialisierungen(tabellen, rezepte_):
    """Die Spezialisierungen der Berufe, belegt aus den Spieldaten: Zauber, die ein Rezept als Gegenstand verlangt
    (verlangt_zauber) und die selbst eine Faehigkeit desselben Berufs sind (SkillLineAbility). Liste dict(zauber, beruf, name),
    nach Beruf und Zauber sortiert. Andere verlangte Zauber (z. B. Reiten bei Gegenstaenden) zaehlen nicht: Sie gehoeren zu
    keinem Beruf."""
    namen = tabellen["SpellName"]
    linie = {}
    for a in tabellen["SkillLineAbility"].values():
        beruf = BERUFE.get(a["SkillLine"])
        if beruf:
            linie.setdefault(a["Spell"], set()).add(beruf)
    aus = {}
    for r in rezepte_:
        z = r.get("verlangt_zauber")
        if z and r["beruf"] in linie.get(z, ()):
            aus[z] = dict(zauber=z, beruf=r["beruf"], name=(namen.get(z) or {}).get("Name"))
    return sorted(aus.values(), key=lambda x: (x["beruf"], x["zauber"]))


def lies(konfig, archiv=None):
    """Liest Items und Rezepte aus dem installierten Client. Gibt dict(items, rezepte, bericht) zurueck. Loest Db2Fehler oder
    OSError aus, wenn die Spieldaten nicht lesbar sind."""
    t = time.time()
    wow = konfig.wow
    sp = sprache(wow)
    archiv = archiv or Archiv(str(wow.parent), sp)
    try:
        with open(os.path.join(str(wow), "Cache", "ADB", sp, "DBCache.bin"), "rb") as f:
            hf = f.read()
    except OSError:
        hf = None
    tabellen, bericht = lade_tabellen(archiv, hf)
    rz = rezepte(tabellen)
    aus = dict(items=items(tabellen), rezepte=rz, spezialisierungen=spezialisierungen(tabellen, rz), bericht=bericht)
    bericht["sekunden"] = round(time.time() - t, 1)
    return aus


# ---------------------------------------------------------------------------------------------------------------------------------
# Datenbank: eigener Stand in spiel_*; daraus werden Luecken in item und rezept_alle gefuellt
# ---------------------------------------------------------------------------------------------------------------------------------

DDL = """
CREATE TABLE IF NOT EXISTS spiel_item (
  item_id INTEGER PRIMARY KEY,
  name TEXT,
  item_level INTEGER,
  min_level INTEGER,
  max_stack INTEGER,
  vendor_sell INTEGER,
  inv_slot INTEGER,
  texture INTEGER,
  class_id INTEGER,
  sub_class_id INTEGER,
  quality INTEGER,
  is_bop INTEGER,
  is_crafting_reagent INTEGER,
  expansion_id INTEGER,
  build TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS spiel_rezept (
  zauber INTEGER PRIMARY KEY,
  beruf TEXT NOT NULL,
  name TEXT,
  produkt TEXT,
  ausbeute INTEGER NOT NULL DEFAULT 1,
  fertigkeit INTEGER,
  stufe_gelb INTEGER,
  stufe_gruen INTEGER,
  stufe_grau INTEGER,
  rezept_item TEXT,                   -- das Rezept als Gegenstand ("i:<Nummer>"), wenn es eins gibt
  erwerb INTEGER,                     -- AcquireMethod der Spieldaten (1, 2: bekommt man mit dem Beruf; 0: Lehrer oder Rezept)
  build TEXT NOT NULL,
  verlangt_zauber INTEGER             -- Zauber, den das Rezept als Gegenstand verlangt (ItemSparse.RequiredAbility, z. B. eine
                                      -- Spezialisierung); 0: verlangt nichts; NULL: kein Gegenstand, die Spieldaten sagen nichts
);
CREATE TABLE IF NOT EXISTS spiel_rezept_zutat (
  zauber INTEGER NOT NULL,
  item TEXT NOT NULL,
  menge INTEGER NOT NULL,
  PRIMARY KEY (zauber, item)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS spiel_spezialisierung (
  zauber INTEGER PRIMARY KEY,         -- der Zauber der Spezialisierung (z. B. Armorsmith)
  beruf TEXT NOT NULL,                -- wie spiel_rezept.beruf
  name TEXT,                          -- Name in der Sprache des Clients
  build TEXT NOT NULL
);
"""

ITEM_SPALTEN = ["name", "item_level", "min_level", "max_stack", "vendor_sell", "inv_slot", "texture", "class_id", "sub_class_id", "quality",
                "is_bop", "is_crafting_reagent", "expansion_id"]
REZEPT_SPALTEN = [("name", "name"), ("produkt", "produkt"), ("fertigkeit", "fertigkeit"), ("stufe_gelb", "gelb"), ("stufe_gruen", "gruen"),
                  ("stufe_grau", "grau"), ("rezept_item", "rezept_item")]
MERKER = "spieldaten_stand"
# Fassung dessen, was aus den Spieldaten gelesen wird. Steigt sie, gilt der gemerkte Stand (meta.spieldaten_stand) als alt und der
# naechste Lauf liest neu, auch ohne neuen Client-Build. 2: verlangt_zauber und spiel_spezialisierung (Welle 7).
FASSUNG = 2


def migriere(con):
    """Bringt aeltere spiel_*-Tabellen auf den Stand von DDL (Spalten nachtragen). Gibt die nachgetragenen Spalten zurueck."""
    neu = []
    spalten = {z[1] for z in con.execute("PRAGMA table_info(spiel_rezept)")}
    if spalten and "verlangt_zauber" not in spalten:
        con.execute("ALTER TABLE spiel_rezept ADD COLUMN verlangt_zauber INTEGER")
        neu.append("spiel_rezept.verlangt_zauber")
    return neu


def richte_ein(con):
    con.executescript(DDL)
    migriere(con)


def marke(konfig):
    """Kennung des Datenstands: Client-Build und Groesse/Zeit des Hotfix-Caches. Aendert sie sich, wird neu gelesen."""
    build = icons.client_version(konfig) or "?"
    sp = sprache(konfig.wow)
    try:
        st = os.stat(os.path.join(str(konfig.wow), "Cache", "ADB", sp, "DBCache.bin"))
        cache = "%d/%d" % (st.st_size, int(st.st_mtime))
    except OSError:
        cache = "-"
    return "%s|%s|%s|f%d" % (build, sp, cache, FASSUNG)


def speichere(con, daten):
    """Ersetzt spiel_item, spiel_rezept, spiel_rezept_zutat, spiel_spezialisierung durch den gelesenen Stand (ohne Transaktion; der Aufrufer)."""
    build = daten["bericht"]["build"]
    con.execute("DELETE FROM spiel_item")
    con.executemany("INSERT INTO spiel_item (item_id, %s, build) VALUES (?,%s,?)" % (", ".join(ITEM_SPALTEN), ",".join("?" * len(ITEM_SPALTEN))),
                    [(iid,) + tuple(d[s] for s in ITEM_SPALTEN) + (build,) for iid, d in daten["items"].items()])
    con.execute("DELETE FROM spiel_rezept_zutat")
    con.execute("DELETE FROM spiel_rezept")
    con.executemany("INSERT INTO spiel_rezept (zauber, beruf, name, produkt, ausbeute, fertigkeit, stufe_gelb, stufe_gruen, stufe_grau, rezept_item, "
                    "erwerb, build, verlangt_zauber) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(r["zauber"], r["beruf"], r["name"], r["produkt"], r["ausbeute"], r["fertigkeit"], r["gelb"], r["gruen"], r["grau"],
                      r["rezept_item"], r["erwerb"], build, r.get("verlangt_zauber"))
                     for r in daten["rezepte"]])
    con.execute("DELETE FROM spiel_spezialisierung")
    con.executemany("INSERT INTO spiel_spezialisierung (zauber, beruf, name, build) VALUES (?,?,?,?)",
                    [(x["zauber"], x["beruf"], x["name"], build) for x in daten.get("spezialisierungen") or ()])
    con.executemany("INSERT INTO spiel_rezept_zutat (zauber, item, menge) VALUES (?,?,?)",
                    [(r["zauber"], i, m) for r in daten["rezepte"] for i, m in r["zutaten"].items()])


def fuelle_luecken(con, jetzt):
    """Fuellt item und rezept_alle aus spiel_*, ohne Werte fremder Quellen (TSM, Fojji) zu aendern:
    - Items, die es in item nicht gibt, kommen neu dazu (cache_version 'spieldaten:<Build>'). Ausnahme: Ein anderes Item mit demselben
      Namen steht schon in item und das neue kommt in keinem Rezept vor. Sonst wuerde die Suche nach dem Namen mehrdeutig (am
      01.12.2026: 246 Faelle, fast nur Ausruestung mit gleichem Namen).
    - In vorhandenen Items werden nur leere Spalten gefuellt.
    - Rezepte, die es in rezept_alle nicht gibt, kommen mit Zutaten dazu (daten_build 'spieldaten:<Build>'; herkunft 'automatisch',
      wenn man das Rezept mit dem Beruf bekommt, sonst 'unbekannt').
    - In vorhandenen Rezepten werden nur leere Spalten gefuellt; Zutaten nur, wenn das Rezept noch gar keine hat.
    Ohne Transaktion (der Aufrufer). Gibt dict mit Zahlen zurueck. Billig: nur SQL, liest keine Spieldaten."""
    from .preisdatei import item_nummern
    aus = dict(items_neu=0, items_gefuellt=0, items_namensgleich=0, rezepte_neu=0, rezepte_gefuellt=0, zutaten_neu=0)
    spiel = con.execute("SELECT * FROM spiel_item").fetchall()
    if spiel:
        bekannt = {z[0]: z[1] for z in con.execute("SELECT schluessel, nr FROM item_schluessel")}
        vorhanden = {z["item_nr"]: z for z in con.execute("SELECT item_nr, %s FROM item" % ", ".join(ITEM_SPALTEN))}
        namen = {z[0] for z in con.execute("SELECT DISTINCT name FROM item WHERE name IS NOT NULL")}
        im_rezept = {z[0] for z in con.execute("SELECT produkt FROM spiel_rezept UNION SELECT item FROM spiel_rezept_zutat "
                                               "UNION SELECT rezept_item FROM spiel_rezept")}
        auswahl = []
        for z in spiel:
            k = "i:%d" % z["item_id"]
            if bekannt.get(k) not in vorhanden and z["name"] in namen and k not in im_rezept:
                aus["items_namensgleich"] += 1
                continue
            auswahl.append(z)
        karte = item_nummern(con, ["i:%d" % z["item_id"] for z in auswahl])
        neu, fuellen = [], []
        for z in auswahl:
            nr = karte["i:%d" % z["item_id"]]
            alt = vorhanden.get(nr)
            if alt is None:
                neu.append((nr,) + tuple(z[s] for s in ITEM_SPALTEN) + ("spieldaten:%s" % z["build"], jetzt, jetzt))
                continue
            leer = [s for s in ITEM_SPALTEN if alt[s] is None and z[s] is not None]
            if leer:
                fuellen.append((leer, [z[s] for s in leer], nr))
        con.executemany("INSERT INTO item (item_nr, %s, cache_version, erste_sichtung, letzte_sichtung) VALUES (?,%s,?,?,?)"
                        % (", ".join(ITEM_SPALTEN), ",".join("?" * len(ITEM_SPALTEN))), neu)
        for leer, werte, nr in fuellen:
            con.execute("UPDATE item SET %s, geaendert=? WHERE item_nr=?" % ", ".join("%s=COALESCE(%s,?)" % (s, s) for s in leer), werte + [jetzt, nr])
        aus["items_neu"], aus["items_gefuellt"] = len(neu), len(fuellen)
    vorhanden = {z["zauber"]: z for z in con.execute("SELECT * FROM rezept_alle")}
    mit_zutaten = {z[0] for z in con.execute("SELECT DISTINCT zauber FROM rezept_alle_zutat")}
    zutaten = {}
    for z in con.execute("SELECT zauber, item, menge FROM spiel_rezept_zutat"):
        zutaten.setdefault(z[0], []).append((z[1], z[2]))
    for r in con.execute("SELECT * FROM spiel_rezept").fetchall():
        alt = vorhanden.get(r["zauber"])
        if alt is None:
            con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, stufe_gelb, stufe_gruen, stufe_grau, rezept_item, "
                        "herkunft, daten_build, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (r["zauber"], r["beruf"], r["name"], r["produkt"], r["ausbeute"], r["fertigkeit"], r["stufe_gelb"], r["stufe_gruen"],
                         r["stufe_grau"], r["rezept_item"], "automatisch" if r["erwerb"] == 1 else "unbekannt", "spieldaten:%s" % r["build"], jetzt))
            aus["rezepte_neu"] += 1
        else:
            leer = [s for s, _ in REZEPT_SPALTEN if alt[s] is None and r[s] is not None]
            if leer:
                con.execute("UPDATE rezept_alle SET %s WHERE zauber=?" % ", ".join("%s=COALESCE(%s,?)" % (s, s) for s in leer),
                            [r[s] for s in leer] + [r["zauber"]])
                aus["rezepte_gefuellt"] += 1
            if r["zauber"] in mit_zutaten:
                continue
        teile = zutaten.get(r["zauber"], [])
        con.executemany("INSERT OR IGNORE INTO rezept_alle_zutat (zauber, item, menge) VALUES (?,?,?)", [(r["zauber"], i, m) for i, m in teile])
        aus["zutaten_neu"] += len(teile)
    return aus


def uebernimm(con, konfig, jetzt=None, erzwingen=False, daten=None):
    """Liest die Spieldaten, wenn sich Client-Build oder Hotfix-Cache geaendert haben, legt sie in spiel_* ab und fuellt die Luecken
    in item und rezept_alle (fuelle_luecken). Ist der Stand bekannt, werden nur die Luecken gefuellt (falls Fojji rezept_alle
    inzwischen ersetzt hat). Schreibt in eigenen Transaktionen (with con). Gibt einen kurzen Hinweistext zurueck.
    Loest Db2Fehler oder OSError aus, wenn die Spieldaten nicht lesbar sind; dann bleibt die Datenbank unveraendert."""
    jetzt = jetzt or dbm.jetzt()
    with con:
        richte_ein(con)
    m = marke(konfig)
    neu_gelesen = daten is not None or erzwingen or dbm.meta_lies(con, MERKER) != m or not con.execute("SELECT 1 FROM spiel_item LIMIT 1").fetchone()
    if neu_gelesen and daten is None:
        daten = lies(konfig)                             # dauert einige Sekunden; ausserhalb der Transaktion
    with con:
        if neu_gelesen:
            speichere(con, daten)
            dbm.meta_setze(con, MERKER, m)
        zahlen = fuelle_luecken(con, jetzt)
        if neu_gelesen:
            b = daten["bericht"]
            text = ("Spieldaten %s gelesen (%.1f s): %d Items, %d Rezepte. Neu in der Itemliste: %d, Lücken gefüllt: %d. Neue Rezepte: %d, "
                    "Rezepte ergänzt: %d." % (b["build"], b.get("sekunden", 0), len(daten["items"]), len(daten["rezepte"]), zahlen["items_neu"],
                                              zahlen["items_gefuellt"], zahlen["rezepte_neu"], zahlen["rezepte_gefuellt"]))
            dbm.melde(con, QUELLE, "ok", text, jetzt)
            return text
    if any(v for k, v in zahlen.items() if k != "items_namensgleich"):
        return "Spieldaten: %d Items und %d Rezepte ergänzt." % (zahlen["items_neu"] + zahlen["items_gefuellt"], zahlen["rezepte_neu"] + zahlen["rezepte_gefuellt"])
    return None


def abgleich(con, beispiele=5):
    """Vergleicht die Spieldaten (spiel_*) mit den Werten fremder Quellen in item (TSM) und rezept_alle/rezept_alle_zutat (Fojji).
    Zeilen, die aus den Spieldaten selbst stammen (cache_version bzw. daten_build 'spieldaten:...'), zaehlen nicht als fremd."""
    aus = dict(items={}, rezepte={})
    spiel = {z["item_id"]: z for z in con.execute("SELECT * FROM spiel_item")}
    fremd = {}
    for z in con.execute("SELECT s.schluessel, i.* FROM item i JOIN item_schluessel s ON s.nr=i.item_nr "
                         "WHERE s.schluessel LIKE 'i:%' AND COALESCE(i.cache_version,'') NOT LIKE 'spieldaten:%'"):
        k = z["schluessel"][2:]
        if k.isdigit() and z["name"] is not None:           # nur einfache Items (ohne Zusaetze wie i:123::...)
            fremd[int(k)] = z
    gemeinsam = sorted(set(spiel) & set(fremd))
    it = dict(nur_spiel=len(set(spiel) - set(fremd)), nur_fremd=len(set(fremd) - set(spiel)), beide=len(gemeinsam),
              nur_fremd_beispiele=sorted(set(fremd) - set(spiel))[:beispiele])
    for s in ITEM_SPALTEN:
        gleich, ab, fehlt = 0, [], 0
        for i in gemeinsam:
            a, b = spiel[i][s], fremd[i][s]
            if b is None:
                continue
            if a is None:
                fehlt += 1
                continue
            if a == b:
                gleich += 1
            else:
                ab.append((i, a, b))
        it[s] = dict(gleich=gleich, abweichend=len(ab), fehlt_in_spieldaten=fehlt, beispiele=ab[:beispiele])
    aus["items"] = it
    spr = {z["zauber"]: z for z in con.execute("SELECT * FROM spiel_rezept")}
    fr = {z["zauber"]: z for z in con.execute("SELECT * FROM rezept_alle WHERE COALESCE(daten_build,'') NOT LIKE 'spieldaten:%'")}
    gem = sorted(set(spr) & set(fr))
    re_ = dict(nur_spiel=len(set(spr) - set(fr)), nur_fremd=len(set(fr) - set(spr)), beide=len(gem),
               nur_spiel_beispiele=[(z, spr[z]["beruf"], spr[z]["name"]) for z in sorted(set(spr) - set(fr))[:beispiele]],
               nur_fremd_beispiele=[(z, fr[z]["beruf"], fr[z]["name"]) for z in sorted(set(fr) - set(spr))[:beispiele]])
    for s, _ in REZEPT_SPALTEN + [("beruf", "beruf"), ("ausbeute", "ausbeute")]:
        gleich, ab, fehlt = 0, [], 0
        for z in gem:
            a, b = spr[z][s], fr[z][s]
            if b is None:
                continue
            if a is None:
                fehlt += 1
                continue
            if a == b:
                gleich += 1
            else:
                ab.append((z, a, b))
        re_[s] = dict(gleich=gleich, abweichend=len(ab), fehlt_in_spieldaten=fehlt, beispiele=ab[:beispiele])
    zs, zf = {}, {}
    for z in con.execute("SELECT zauber, item, menge FROM spiel_rezept_zutat"):
        zs.setdefault(z[0], {})[z[1]] = z[2]
    for z in con.execute("SELECT zauber, item, menge FROM rezept_alle_zutat"):
        zf.setdefault(z[0], {})[z[1]] = z[2]
    ab = [z for z in gem if zs.get(z, {}) != zf.get(z, {})]
    re_["zutaten"] = dict(gleich=len(gem) - len(ab), abweichend=len(ab), beispiele=[(z, zs.get(z), zf.get(z)) for z in ab[:beispiele]])
    herkunft = {}
    for z in gem:
        k = "%s/%s" % (fr[z]["herkunft"], spr[z]["erwerb"])
        herkunft[k] = herkunft.get(k, 0) + 1
    re_["herkunft_fremd_zu_erwerb"] = herkunft
    aus["rezepte"] = re_
    return aus


