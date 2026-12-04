"""Wochenplan (Cockpit C5, Plan 12 "Cockpit" Punkt 5): die naechsten sieben Tage, heute zuerst, nur mit dem, was feststeht.

Hier wird nur gelesen. Ein Tag ohne Eintrag bleibt leer; es gibt keine Fuelleintraege wie "Dienstag: Einkaufstief pruefen".

  termin     Eintraege aus dem Ereigniskalender (ereignisse.toml, Tabelle ereignis), am Tag ihres Beginns und, wenn ein Ende
             eingetragen ist, an jedem Tag bis dahin. Sicherheit wie in der Datei ("bestätigt", sonst "Vermutung").
  raidabend  Kalendereintraege der Art "Raidabend". Es gibt sie nur, wenn sie im Kalender stehen.
  frist      die Frist der Versorgung ([versorgung] frist in einstellungen.toml) mit dem Stand des Mindestbestands, und die
             Fristen offener Raids aus dem Raidkorb. Beides hat Rob selbst gesetzt: "bestätigt".
  muster     nur, wenn die bestehende Musterregel eines anzeigt, und nur fuer Items, die Rob hat (handelbarer Bestand) oder
             braucht (Katalog der Versorgung):
               Wochentag  investition.wochentage: mindestens investition.MUSTER_TAGE Tage dieses Wochentags, Abweichung groesser
                          als die Streuung und als die Provision. Eintrag am naechsten solchen Wochentag.
               Tageszeit  marktdaten.zeitfenster: mindestens marktdaten.MUSTER_TAGE Tage, Abweichung groesser als die Streuung
                          und als marktdaten.MUSTER_PROZENT. Ein Tageszeitmuster gilt jeden Tag; es steht nur bei heute.
             Belastbar waere ein Wochentag nach Plan 2.7 erst nach acht Wochen. Jedes Muster heisst deshalb "Vermutung" mit der
             Zahl der Wochen, aus denen es stammt ("Vermutung, 3 Wochen Daten"), und sagt nur, was war, nicht was zu tun ist.

Jeder Eintrag hat art, titel, text, sicherheit, quelle (die Saetze der alten Seite /woche) und dazu Felder fuer Tabellen und
Kalender (UX4, "Zahlen statt Saetze"; nur hinzugefuegt):
  herkunft   kalender, versorgung, raidkorb, wochentag, tageszeit
  kurz       ein Satz fuer die Kurzinfo (Kalender: Feld kurz aus ereignisse.toml, sonst None)
  uhrzeit    Uhrzeit, wenn bekannt, sonst None. betrifft_kurz: ein oder zwei Woerter, worauf es wirkt, sonst None
  Kalender   kennung, ereignis_art, beginn, ende, zeitzone, markt, quelle_adresse, abgerufen, anmerkung, betrifft (Liste),
             betrifft_gruppen (Namen der Beobachtungsgruppen ohne Vergleichsgruppe), bekannt_seit, erstmals, fassung, laeuft_seit
  Frist      posten, gedeckt, kosten, ohne_preis (Versorgung; None, wenn unbekannt), raid (Name beim Raidkorb)
  Muster     item_id, name, prozent (mit Vorzeichen), tage_daten, wochen, dazu wochentag und streuung (Wochentag) oder
             von und bis in Stunden (Tageszeit)
kalender(con) liefert alle Eintraege aus ereignisse.toml, auch vergangene, im selben Format.
"""

import datetime
import sqlite3

WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
HOECHSTENS_MUSTER_ITEMS = 300        # so viele Items werden hoechstens auf Muster geprueft (Katalog zuerst, dann der wertvollste Bestand)


def _datum_text(d):
    return "%d.%d." % (d.day, d.month)


def _wochen(n):
    return "%d Woche%s Daten" % (n, "" if n == 1 else "n")


def _sicherheit(wert):
    return "bestätigt" if (wert or "").strip().lower() == "bestätigt" else "Vermutung"


def _eintrag(art, titel, text, sicherheit, quelle, **felder):
    x = dict(art=art, titel=titel, text=text, sicherheit=sicherheit, quelle=quelle, herkunft=None, kurz=None, uhrzeit=None, betrifft_kurz=None)
    x.update(felder)
    return x


def _offen(wert):
    """'offen' und leer heissen: unbekannt (None)."""
    w = str(wert or "").strip()
    return None if not w or w.lower() == "offen" else w


def _gruppen_namen(con):
    """{kennung des Versuchs: [Namen seiner Beobachtungsgruppen ohne die Vergleichsgruppe]} aus beobachtung.toml."""
    try:
        from .. import abfragen
        versuche = abfragen.versuche(con)
    except sqlite3.OperationalError:
        return {}
    aus = {}
    for v in versuche if isinstance(versuche, list) else ():
        if isinstance(v, dict) and v.get("kennung"):
            aus[v["kennung"]] = [str(g["name"]) for g in v.get("gruppen") or () if isinstance(g, dict) and g.get("name")
                                 and "vergleich" not in str(g["name"]).lower()]
    return aus


def _kurz_aus(z, feld="kurz"):
    """Feld kurz (oder ein anderes freiwilliges Feld wie kurz_en, titel_en) aus ereignisse.toml. handdateien legt Felder, die es
    nicht als Spalte kennt, in inhalt unter "weitere" ab; so kommt kurz ohne Aenderung der Datenbank an."""
    try:
        import json
        inhalt = json.loads(z["inhalt"] or "{}")
    except (ValueError, TypeError, IndexError, KeyError):
        return None
    weitere = inhalt.get("weitere") if isinstance(inhalt, dict) else None
    w = weitere.get(feld) if isinstance(weitere, dict) else None
    return w.strip() if isinstance(w, str) and w.strip() else None


def _termin_text(x, laeuft_seit=None):
    teile = [x["ereignis_art"]]
    if laeuft_seit:
        teile.append("läuft seit %s" % _datum_text(laeuft_seit))
    teile.append(("Uhrzeit %s" % x["uhrzeit"]) if x["uhrzeit"] else "Uhrzeit offen")
    if x["anmerkung"]:
        teile.append(x["anmerkung"])
    return ". ".join(t for t in teile if t) + "."


def kalender(con):
    """Alle Eintraege aus ereignisse.toml (neueste Fassung, nicht entfernt), auch vergangene: [(beginn, ende, eintrag)] mit
    beginn und ende als datetime.date (ende = beginn, wenn keins eingetragen ist). Der eintrag hat das Format von plan()."""
    try:
        from .. import abfragen
        termine = abfragen.termine(con)
    except sqlite3.OperationalError:
        return []
    gruppen = _gruppen_namen(con)
    aus = []
    for z in termine:
        try:
            beginn = datetime.date.fromisoformat((z["beginn"] or "")[:10])
        except ValueError:
            continue
        try:
            ende = datetime.date.fromisoformat((z["ende"] or "")[:10]) if z["ende"] else beginn
        except ValueError:
            ende = beginn
        ende = max(beginn, ende)
        art = "raidabend" if (z["art"] or "").strip().lower() == "raidabend" else "termin"
        betrifft = [b.strip() for b in (z["betrifft"] or "").split(",") if b.strip()]
        namen = [n for b in betrifft for n in gruppen.get(b, [])]
        if namen:
            betrifft_kurz = namen[0]
        elif len(betrifft) == 1 and len(betrifft[0].split()) <= 2 and betrifft[0] not in gruppen and "-" not in betrifft[0]:
            betrifft_kurz = betrifft[0]
        else:
            betrifft_kurz = None
        x = _eintrag(art, z["titel"] or z["kennung"], "", _sicherheit(z["sicherheit"]), "Kalender (ereignisse.toml), Quelle: %s" % (z["quelle"] or "–"),
                     herkunft="kalender", kurz=_kurz_aus(z), kurz_en=_kurz_aus(z, "kurz_en"), titel_en=_kurz_aus(z, "titel_en"),uhrzeit=_offen(z["uhrzeit"]), betrifft_kurz=betrifft_kurz, kennung=z["kennung"],
                     ereignis_art=z["art"] or "", beginn=beginn.isoformat(), ende=ende.isoformat() if ende != beginn else None,
                     zeitzone=_offen(z["zeitzone"]), markt=z["markt"] or "", quelle_adresse=z["quelle"] or "", abgerufen=z["abgerufen"] or "",
                     anmerkung=z["anmerkung"] or "", betrifft=betrifft, betrifft_gruppen=namen, bekannt_seit=z["bekannt_seit"],
                     erstmals=z["erstmals"], fassung=z["fassung"], laeuft_seit=None)
        x["text"] = _termin_text(x)
        aus.append((beginn, ende, x))
    return aus


def _termine(con, tage):
    """Kalendereintraege je Tag: {datum: [eintrag]}."""
    aus = {}
    for beginn, ende, x in kalender(con):
        for d in tage:
            if beginn <= d <= ende:
                y = dict(x)
                if d > beginn:
                    y.update(text=_termin_text(x, beginn), laeuft_seit=beginn.isoformat())
                aus.setdefault(d, []).append(y)
    return aus


def _fristen(con, konfig, jetzt, tage, stand=None):
    """Frist der Versorgung und offene Raids mit Frist: {datum: [eintrag]}."""
    aus = {}
    frist = (konfig["versorgung"].get("frist") or "").strip()
    try:
        fd = datetime.date.fromisoformat(frist) if frist else None
    except ValueError:
        fd = None
    if fd in tage:
        text = "Bis zu diesem Tag soll der Mindestbestand der Versorgung im Lager liegen."
        zahlen = dict(posten=None, gedeckt=None, kosten=None, ohne_preis=None)
        try:
            from . import versorgung
            s = stand if stand is not None else versorgung.stand(con, konfig, jetzt)
            posten = [x for x in s["items"] if x["zustand"] != "kein Bedarf"]
            if posten:
                gedeckt = [x for x in posten if x["bestand"] >= x["mindest"]]
                fehlt = [x for x in posten if x["bestand"] < x["mindest"]]
                kosten = sum(x["kosten_mindest"] or 0 for x in fehlt)
                unbekannt = [x for x in fehlt if x["kosten_mindest"] is None]
                zahlen = dict(posten=len(posten), gedeckt=len(gedeckt), ohne_preis=len(unbekannt),
                              kosten=0 if not fehlt else (None if len(unbekannt) == len(fehlt) else kosten))
                text = "Mindestbestand: %d von %d Posten gedeckt." % (len(gedeckt), len(posten))
                if fehlt and len(unbekannt) == len(fehlt):
                    text += " Für den Rest kennt das Programm keinen Preis."
                elif fehlt:
                    text += " Der Rest kostet heute etwa %s%s." % (_geld(kosten), (", dazu %d Posten ohne Preis" % len(unbekannt)) if unbekannt else "")
        except Exception:
            pass                             # Katalog fehlt oder ist kaputt: dann steht nur die Frist da
        kurz = "Bis zu diesem Tag soll der Mindestbestand der Versorgung im Lager liegen%s." % (
            (", gedeckt sind %d von %d Posten" % (zahlen["gedeckt"], zahlen["posten"])) if zahlen["posten"] else "")
        aus.setdefault(fd, []).append(_eintrag("frist", "Mindestbestand bis %s" % _datum_text(fd), text, "bestätigt", "einstellungen.toml, [versorgung] frist",
                                               herkunft="versorgung", kurz=kurz, betrifft_kurz="Versorgung", raid=None, **zahlen))
    from . import listen
    raids = [dict(name=n, frist=f) for n, f in listen.wagen_fristen(con)]
    for r in raids:
        try:
            d = datetime.date.fromisoformat(r["frist"][:10])
        except ValueError:
            continue
        if d in tage:
            aus.setdefault(d, []).append(_eintrag("frist", "Raid „%s“: Frist" % r["name"], "Bis zu diesem Tag soll der Einkauf für diesen Raid stehen.",
                                                  "bestätigt", "Raidkorb", herkunft="raidkorb", kurz="Bis zu diesem Tag soll der Einkauf für diesen Raid stehen.",
                                                  betrifft_kurz="Raidkorb", raid=r["name"], posten=None, gedeckt=None, kosten=None, ohne_preis=None))
    return aus


def _geld(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(kupfer)


def _items(con, konfig, stand=None, katalog_nummern=None):
    """Items, die Rob hat oder braucht: [(item_id, name)], Katalog der Versorgung zuerst, dann der Bestand nach Menge.
    katalog_nummern: eine Menge, in die die Nummern aus dem Katalog kommen (fuer betrifft_kurz der Muster)."""
    aus, gesehen = [], set()
    try:
        from . import versorgung
        if stand is not None:
            katalog = stand["items"]
        else:
            _, zeilen = versorgung._grundlage(con, konfig)
            katalog = [dict(item_id=versorgung._nummer(z["schluessel"]), name=z["e"]["name"]) for z in zeilen]
        for x in katalog:
            if x["item_id"] and x["item_id"] not in gesehen:
                gesehen.add(x["item_id"])
                aus.append((x["item_id"], x["name"]))
    except Exception:
        pass
    try:
        from . import lager
        bestand = lager.bestand_je_item(con)
    except sqlite3.OperationalError:
        bestand = {}
    namen = {z[0]: z[1] for z in con.execute("SELECT s.schluessel, i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr")} if bestand else {}
    if katalog_nummern is not None:
        katalog_nummern.update(gesehen)
    for schluessel, b in sorted(bestand.items(), key=lambda x: -x[1]["menge"]):
        basis = schluessel.split("::")[0]
        if not basis.startswith("i:"):
            continue
        try:
            nr = int(basis[2:])
        except ValueError:
            continue
        if nr not in gesehen:
            gesehen.add(nr)
            aus.append((nr, namen.get(basis) or namen.get(schluessel) or basis))
    return aus[:HOECHSTENS_MUSTER_ITEMS]


def _muster(con, konfig, heute, tage, stand=None):
    """Wochentags- und Tageszeitmuster nach der bestehenden Regel: {datum: [eintrag]}."""
    aus = {}
    try:
        from . import investition, marktdaten
        m = marktdaten.markt(con, konfig)
    except Exception:
        return aus
    if m is None:
        return aus
    katalog = set()
    for item_id, name in _items(con, konfig, stand, katalog):
        betrifft = "Versorgung" if item_id in katalog else "Lager"
        try:
            w = investition.wochentage(con, m, item_id)
            fenster = marktdaten.zeitfenster(con, m, item_id)
        except sqlite3.OperationalError:
            return aus
        for x in (w or {}).get("je", []):
            if not x["muster"]:
                continue
            d = next(t for t in tage if t.weekday() == x["tag"])
            richtung = "unter" if x["prozent"] < 0 else "über"
            aus.setdefault(d, []).append(_eintrag(
                "muster", "%s: %s meist %s dem Üblichen" % (name, WOCHENTAGE[x["tag"]].lower() + "s", richtung),
                "An %d %s lag der billigste Preis im Tagesmittel %d %% %s dem Median aller Tage (Streuung ± %d %%). Vermutung, %s. "
                "Belastbar wäre ein Wochentag erst nach acht Wochen." % (x["n"], WOCHENTAGE[x["tag"]] + "en", round(abs(x["prozent"])), richtung,
                                                                         round(x["streuung"]), _wochen(x["n"])),
                "Vermutung", "Preisverlauf Forever AH, Regel der Wochentage (Investition)",
                herkunft="wochentag", betrifft_kurz=betrifft, item_id=item_id, name=name, prozent=x["prozent"], streuung=x["streuung"], tage_daten=x["n"],
                wochen=x["n"], wochentag=x["tag"],
                kurz="An %d %s lag der billigste Preis im Mittel %d %% %s dem Üblichen; das ist eine Vermutung aus %s." % (
                    x["n"], WOCHENTAGE[x["tag"]] + "en", round(abs(x["prozent"])), richtung, _wochen(x["n"]))))
        for von, prozent, n in fenster:
            wochen = max(1, n // 7)
            aus.setdefault(heute, []).append(_eintrag(
                "muster", "%s: zwischen %d und %d Uhr meist %s dem Tagesmittel" % (name, von, von + 4,"unter" if prozent < 0 else "über"),
                "Jeden Tag gesehen: In diesem Zeitfenster lag der billigste Preis im Mittel %d %% %s dem Median des Tages, an %d Tagen. "
                "Vermutung, %s." % (round(abs(prozent)), "unter" if prozent < 0 else "über", n, _wochen(wochen)),
                "Vermutung", "Preisverlauf Forever AH, Regel der Tageszeitfenster",
                herkunft="tageszeit", betrifft_kurz=betrifft, item_id=item_id, name=name, prozent=prozent, tage_daten=n, wochen=wochen, von=von, bis=von + 4,
                uhrzeit="%d–%d Uhr" % (von, von + 4),
                kurz="Zwischen %d und %d Uhr lag der billigste Preis an %d Tagen im Mittel %d %% %s dem Tagesmittel; das ist eine Vermutung aus %s." % (
                    von, von + 4, n, round(abs(prozent)), "unter" if prozent < 0 else "über", _wochen(wochen))))
    return aus


def plan(con, konfig, jetzt, tage=7, stand=None, mit_mustern=True):
    """Die naechsten Tage, heute zuerst: [dict(tag "JJJJ-MM-TT", wochentag, eintraege=[dict(art, titel, text, sicherheit, quelle)])].
    stand: das Ergebnis von versorgung.stand, wenn der Aufrufer es schon hat. mit_mustern=False laesst die Muster weg (Ausblick).
    Nie eine Ausnahme wegen fehlender Daten."""
    heute = datetime.date.fromtimestamp(jetzt)
    liste = [heute + datetime.timedelta(days=i) for i in range(max(1, int(tage)))]
    je = {d: [] for d in liste}
    for quelle in (_fristen(con, konfig, jetzt, liste, stand), _termine(con, liste), _muster(con, konfig, heute, liste, stand) if mit_mustern else {}):
        for d, eintraege in quelle.items():
            if d in je:
                je[d].extend(eintraege)
    rang = {"frist": 0, "raidabend": 1, "termin": 2, "muster": 3}
    return [dict(tag=d.isoformat(), wochentag=WOCHENTAGE[d.weekday()], eintraege=sorted(je[d], key=lambda x: rang[x["art"]])) for d in liste]
