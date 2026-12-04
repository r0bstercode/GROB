"""Merkliste (Cockpit C7, Plan 12 "Liste aus Abschnitt 7"): Robs eigene Ziele aus merkliste.toml. Hier wird nur gelesen und gerechnet.

Die Datei steht neben einstellungen.toml und wird von Hand gepflegt. Das Programm erfindet keine Ziele.

  [[ziel]]  kennung  kurzer, eindeutiger Name ohne Leerzeichen (Pflicht)
            titel    was du erreichen willst (Pflicht)
            art      item, gold, ruf, beruf oder text (Pflicht)
            item     englischer Itemname, nur bei art = "item"
            menge    Stueckzahl (item) oder Zielwert (ruf, beruf), ganze Zahl
            gold     Goldziel in Gold, nur bei art = "gold"
            bis      Datum JJJJ-MM-TT, optional
            notiz    freier Text, optional

Ist-Stand, soweit das Programm ihn kennt:
  item   Bestand aller Charaktere laut Bestandsaufnahme, Gebundenes eingeschlossen (versorgung.bestand_alle). kosten = was der Rest heute
         kostet, Stueck fuer Stueck aus der billigsten Quelle wie in der Versorgung (lager.einkauf: eigene Pruefung am AH, Haendler,
         sonst Mindestpreis der Preisdatei). None, wenn das Item gebunden ist oder keinen Preis hat.
  gold   Summe des letzten Goldstands aller Charaktere (besuch.gold_je_charakter).
  ruf, beruf, text   kennt das Programm nicht: ist = None.
Fehler in der Datei loesen keine Ausnahme aus; sie stehen als Saetze in fehler, und das betroffene Ziel faellt weg.
"""

import datetime
import math
import re
import tomllib

ARTEN = ("item", "gold", "ruf", "beruf", "text")
FELDER = {"kennung", "titel", "art", "item", "menge", "gold", "bis", "notiz"}
RE_KENNUNG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def pfad(konfig):
    return konfig.pfad.parent / "merkliste.toml"


def _ganz(w):
    return isinstance(w, int) and not isinstance(w, bool) and w > 0


def lade(konfig):
    """Liest und prueft merkliste.toml. Gibt dict(ziele=[...], fehler=[...], datei) zurueck; nie eine Ausnahme."""
    p = pfad(konfig)
    aus = dict(ziele=[], fehler=[], datei=str(p))
    f = aus["fehler"]
    try:
        text = p.read_text(encoding="utf8")
        if text.startswith("﻿"):
            text = text[1:]
        roh = tomllib.loads(text)
    except FileNotFoundError:
        f.append("Die Datei merkliste.toml fehlt (erwartet in %s)." % p.parent)
        return aus
    except UnicodeDecodeError:
        f.append("merkliste.toml ist nicht in UTF-8 gespeichert.")
        return aus
    except tomllib.TOMLDecodeError as e:
        f.append("merkliste.toml ist nicht lesbar: %s" % e)
        return aus
    except OSError as e:
        f.append("merkliste.toml lässt sich nicht öffnen: %s" % e)
        return aus
    ziele = roh.get("ziel", [])
    if not isinstance(ziele, list):
        f.append("Ziele müssen als [[ziel]] geschrieben sein.")
        return aus
    gesehen = set()
    for nr, z in enumerate(ziele, 1):
        if not isinstance(z, dict):
            f.append("Ziel %d ist keine Tabelle; es fällt weg." % nr)
            continue
        k = z.get("kennung")
        if not isinstance(k, str) or not RE_KENNUNG.match(k):
            f.append("Ziel %d: kennung fehlt oder enthält Leerzeichen oder Sonderzeichen; das Ziel fällt weg." % nr)
            continue
        if k in gesehen:
            f.append("Ziel %s steht doppelt; nur das erste zählt." % k)
            continue
        titel = z.get("titel")
        if not isinstance(titel, str) or not titel.strip():
            f.append("Ziel %s: titel fehlt; das Ziel fällt weg." % k)
            continue
        art = z.get("art")
        if art not in ARTEN:
            f.append("Ziel %s: art muss einer von %s sein; das Ziel fällt weg." % (k, ", ".join(ARTEN)))
            continue
        e = dict(kennung=k, titel=titel.strip(), art=art, item=None, menge=None, gold=None, bis=None, notiz="")
        for feld in sorted(set(z) - FELDER):
            f.append("Ziel %s: unbekanntes Feld %s wird nicht gelesen." % (k, feld))
        if art == "item":
            if not isinstance(z.get("item"), str) or not z["item"].strip():
                f.append("Ziel %s: Bei art = \"item\" fehlt der englische Itemname (item); das Ziel fällt weg." % k)
                continue
            e["item"] = z["item"].strip()
        elif "item" in z:
            f.append("Ziel %s: item gilt nur bei art = \"item\" und wird nicht gelesen." % k)
        if "menge" in z:
            if _ganz(z["menge"]):
                e["menge"] = z["menge"]
            else:
                f.append("Ziel %s: menge muss eine ganze Zahl größer 0 sein." % k)
        if art == "item" and e["menge"] is None:
            f.append("Ziel %s: Bei art = \"item\" fehlt die menge; das Ziel fällt weg." % k)
            continue
        if "gold" in z:
            w = z["gold"]
            if isinstance(w, (int, float)) and not isinstance(w, bool) and 0 < w <= 10 ** 7:
                e["gold"] = int(round(w * 10000))
            else:
                f.append("Ziel %s: gold muss eine Zahl größer 0 sein (in Gold)." % k)
        if art == "gold" and e["gold"] is None:
            f.append("Ziel %s: Bei art = \"gold\" fehlt der Betrag (gold); das Ziel fällt weg." % k)
            continue
        if "bis" in z:
            w = z["bis"]
            if isinstance(w, datetime.datetime):
                w = w.date()
            if isinstance(w, str):
                try:
                    w = datetime.date.fromisoformat(w.strip())
                except ValueError:
                    w = None
            if isinstance(w, datetime.date):
                e["bis"] = w
            else:
                f.append("Ziel %s: bis muss ein Datum der Form JJJJ-MM-TT sein." % k)
        if "notiz" in z:
            if isinstance(z["notiz"], str):
                e["notiz"] = z["notiz"].strip()
            else:
                f.append("Ziel %s: notiz muss ein Text sein." % k)
        gesehen.add(k)
        aus["ziele"].append(e)
    return aus


def _item(con, name):
    """Schluessel eines Items nach englischem Namen (ohne Varianten). Gibt (schluessel oder None, fehlertext oder None) zurueck."""
    treffer = [z[0] for z in con.execute("SELECT s.schluessel FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel NOT LIKE '%::%' "
                                         "AND LOWER(i.name)=?", (name.lower(),))]
    if len(treffer) == 1:
        return treffer[0], None
    if len(treffer) > 1:
        return None, "Mehrere Items heißen %s (%s)." % (name, ", ".join(sorted(treffer)))
    return None, "Das Programm kennt kein Item namens %s. Bitte den englischen Namen prüfen." % name


def _geld(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(kupfer)


def stand(con, konfig, jetzt):
    """Je Ziel dict(kennung, titel, art, soll, ist, fehlt, kosten, bis, tage, text, ...). Gibt dict(ziele, fehler, datei) zurueck."""
    from . import lager, listen, versorgung
    d = lade(konfig)
    heute = datetime.date.fromtimestamp(jetzt)
    markt = None
    gold = None
    aus = []
    # Seit P2 sind Item-Ziele Zeilen der Wunschliste "Merkliste" (listen.uebernimm_merkliste). Die Zeile gilt: ihre Menge ist das
    # Soll, und ein geloeschtes Ziel (Grabstein) erscheint nicht mehr, auch wenn es noch in merkliste.toml steht.
    uebernommen = listen.merkliste_zeilen(con)
    for z in d["ziele"]:
        zeile = uebernommen.get(z["kennung"]) if z["art"] == "item" else None
        if zeile is not None and zeile["geloescht"] is not None:
            continue
        x = dict(kennung=z["kennung"], titel=z["titel"], art=z["art"], item=z["item"], schluessel=None, name=z["item"], qualitaet=None, textur=None,
                 soll=None, ist=None, fehlt=None, kosten=None, bis=z["bis"].isoformat() if z["bis"] else None,
                 tage=(z["bis"] - heute).days if z["bis"] else None, notiz=z["notiz"], text="", liste_zeile=zeile["id"] if zeile else None)
        teile = []
        if z["art"] == "item":
            x["soll"] = zeile["menge"] if zeile is not None and zeile["menge"] is not None else z["menge"]
            s, fehler = _item(con, z["item"])
            if s is None:
                teile.append(fehler)
            else:
                if markt is None:
                    markt = lager.Markt(con, konfig)
                m = markt.zeile(s)
                x.update(schluessel=s, name=m["name"], qualitaet=m["qualitaet"], textur=m["textur"])
                x["ist"] = versorgung.bestand_alle(con, {s}).get(s, {}).get("menge", 0)
                x["fehlt"] = max(0, x["soll"] - x["ist"])
                if x["fehlt"] == 0:
                    x["kosten"] = 0
                elif not m["bop"]:
                    scan = lager.neuester_scan(con, s, jetzt)
                    k = lager.einkauf(x["fehlt"], m["HE"], scan["zeilen"] if scan else None, m["min"])
                    x["kosten"] = k["kupfer"] if k["rest"] == 0 else None
                if x["fehlt"] == 0:
                    teile.append("Erreicht: %d von %d Stück liegen bei dir." % (x["ist"], x["soll"]))
                else:
                    teile.append("%d von %d Stück liegen bei dir, %d fehlen." % (x["ist"], x["soll"], x["fehlt"]))
                    if x["kosten"] is not None:
                        teile.append("Der Rest kostet heute etwa %s." % _geld(x["kosten"]))
                    else:
                        teile.append("Für den Rest kennt das Programm keinen Preis.")
        elif z["art"] == "gold":
            x["soll"] = z["gold"]
            if gold is None:
                from . import besuch
                try:
                    gold = sum(k for k, _ in besuch.gold_je_charakter(con).values())
                except Exception:
                    gold = 0
            x["ist"] = gold
            x["fehlt"] = max(0, x["soll"] - x["ist"])
            teile.append(("Erreicht: Du hast %s." % _geld(x["ist"])) if x["fehlt"] == 0 else
                         "Du hast %s, es fehlen %s." % (_geld(x["ist"]), _geld(x["fehlt"])))
        else:
            x["soll"] = z["menge"]
            teile.append("Den Stand kennt das Programm nicht; du hakst ihn selbst ab.")
        if x["tage"] is not None:
            t = x["tage"]
            teile.append("Frist heute." if t == 0 else "Frist morgen." if t == 1 else ("Noch %d Tage bis zur Frist." % t) if t > 1 else
                         "Die Frist ist seit %d Tag%s vorbei." % (-t, "" if t == -1 else "en"))
        x["text"] = " ".join(teile)
        aus.append(x)
    aus.sort(key=lambda x: (x["tage"] if x["tage"] is not None else math.inf, x["titel"]))
    return dict(ziele=aus, fehler=d["fehler"], datei=d["datei"])
