"""Item-Cache von TSM (TSMItemInfoDB): Base64 -> Deflate ohne Kopf -> CBOR-Liste mit 15 Feldern je Item. Plan 6.3."""

import base64
import struct
import zlib

FELDER = ["itemString", "name", "itemLevel", "minLevel", "maxStack", "vendorSell", "invSlotId", "texture",
          "classId", "subClassId", "quality", "isBOP", "isCraftingReagent", "expansionId", "craftedQuality"]


class CacheFehler(ValueError):
    pass


def cbor(b):
    """Liest einen CBOR-Wert vom Anfang der Bytes. Gibt (Wert, verbrauchte Bytes) zurueck."""
    pos = 0

    def kopf():
        nonlocal pos
        ib = b[pos]
        pos += 1
        mt, ai = ib >> 5, ib & 31
        if ai < 24:
            return mt, ai, ai
        if ai == 24:
            v = b[pos]
            pos += 1
        elif ai == 25:
            v = struct.unpack_from(">H", b, pos)[0]
            pos += 2
        elif ai == 26:
            v = struct.unpack_from(">I", b, pos)[0]
            pos += 4
        elif ai == 27:
            v = struct.unpack_from(">Q", b, pos)[0]
            pos += 8
        elif ai == 31:
            v = None
        else:
            raise CacheFehler("CBOR: unbekannte Laengenangabe %d" % ai)
        return mt, ai, v

    def wert():
        nonlocal pos
        start = pos
        mt, ai, v = kopf()
        if mt == 0:
            return v
        if mt == 1:
            return -1 - v
        if mt in (2, 3):
            if v is None:
                teile = []
                while b[pos] != 0xFF:
                    teile.append(wert())
                pos += 1
                return "".join(teile) if mt == 3 else b"".join(teile)
            stueck = b[pos:pos + v]
            if len(stueck) != v:
                raise CacheFehler("CBOR: Daten zu kurz")
            pos += v
            return stueck.decode("utf8", "replace") if mt == 3 else stueck
        if mt == 4:
            aus = []
            if v is None:
                while b[pos] != 0xFF:
                    aus.append(wert())
                pos += 1
            else:
                for _ in range(v):
                    aus.append(wert())
            return aus
        if mt == 5:
            aus = {}
            if v is None:
                while b[pos] != 0xFF:
                    k = wert()
                    aus[k] = wert()
                pos += 1
            else:
                for _ in range(v):
                    k = wert()
                    aus[k] = wert()
            return aus
        if mt == 6:
            return wert()
        # mt == 7: einfache Werte und Gleitkommazahlen
        if ai == 20:
            return False
        if ai == 21:
            return True
        if ai in (22, 23):
            return None
        pos = start + 1
        if ai == 25:
            x = struct.unpack_from(">e", b, pos)[0]
            pos += 2
            return x
        if ai == 26:
            x = struct.unpack_from(">f", b, pos)[0]
            pos += 4
            return x
        if ai == 27:
            x = struct.unpack_from(">d", b, pos)[0]
            pos += 8
            return x
        raise CacheFehler("CBOR: unbekannter einfacher Wert %d" % ai)

    try:
        v = wert()
    except (IndexError, struct.error) as e:
        raise CacheFehler("CBOR: Daten zu kurz oder beschaedigt (%s)" % e) from None
    return v, pos


def entpacke(data_text):
    """Macht aus dem Feld data der Tabelle TSMItemInfoDB eine Liste von dicts mit den 15 Feldern."""
    try:
        roh = base64.b64decode(data_text, validate=False)
        klar = zlib.decompress(roh, -15)
    except (ValueError, zlib.error) as e:
        raise CacheFehler("Item-Cache laesst sich nicht entpacken: %s" % e) from None
    liste, verbraucht = cbor(klar)
    if not isinstance(liste, list) or len(liste) % len(FELDER) != 0:
        raise CacheFehler("Item-Cache hat einen unerwarteten Aufbau (%s Eintraege)" % (len(liste) if isinstance(liste, list) else "?"))
    liste = [x.decode("utf8", "replace") if isinstance(x, bytes) else x for x in liste]
    n = len(FELDER)
    zeilen = []
    for i in range(0, len(liste), n):
        z = dict(zip(FELDER, liste[i:i + n]))
        if not isinstance(z["itemString"], str) or not z["itemString"]:
            raise CacheFehler("Item-Cache: Eintrag %d hat keinen Item-Schluessel" % (i // n))
        zeilen.append(z)
    return zeilen
