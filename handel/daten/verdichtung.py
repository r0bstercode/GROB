"""Verdichtung alter Stundenwerte (Speicherplatz, 01.12.2026).

Die Datenbank wuchs in den ersten drei Tagen um 35-40 MB am Tag; der groesste stetige Posten sind die Stundenpunkte des
Marktanbieters (oeff_preis, Aufloesung h, rund 100.000 Zeilen und 6 MB am Tag samt Index). Einmal am Tag, nach der Sicherung des
Tages, gilt fuer alles, was aelter als das Fenster ist (ganze UTC-Tage, wie die Tageswerte des Anbieters):

  oeff_preis h    je Markt, Item und Tag ein Tageswert (Aufloesung d, herkunft 'verdichtet'): min_unit = billigstes Angebot des
                  Tages, die uebrigen Spalten = gerundetes Mittel der Stundenpunkte, bekannt_seit = der spaeteste Punkt. So rechnet
                  auch der Anbieter seine Tageswerte (am 01.12.2026 nachgeprueft). Ein Tageswert des Anbieters hat Vorrang (er
                  bleibt unveraendert). Danach gehen die Stundenpunkte weg.
  oeff_kennzahl   je Markt, Item und Tag bleibt die letzte Zeile (die juengste Zeile eines Items bleibt damit immer).

Ausgenommen und dauerhaft: Orderbuecher (eigener Markt und Vergleichsmaerkte), Entscheidungen und festgehaltene Ausgaenge, die TSM-Tabellen
(preis_stunde, markt_stunde, preis_tag: Leser fragen sie je Stand ab und wuerden fehlende Zeilen als "nicht im AH" lesen; der
Rohtext in roh bleibt ohnehin), die Preise der Vergleichsmaerkte, und die Stundenpunkte der Items des Vergleichskorbs
(sammler/vergleich.korb_abfrage):
vergleich.py rechnet den Bezug aus den ersten Tagen jedes Items.

Fenster ([verdichtung] tage, Standard 90, mindestens 75): marktquelle laedt 60 Tage Stundenverlauf vor der Rechenzeit, ein
Rueckblick (engine.backtest, Standard 14 Tage) rechnet so weit in der Vergangenheit; invest_historie liest 49 Tage, preise 14 Tage
fuer die Streuung. Ist [versorgung] vergleich_tage groesser, gilt der (plus zwei Tage). Leser ohne Grenze (investition.wochentage,
beschaffung._damals fuer sehr alte Runden) sehen jenseits des Fensters nur noch die Tageswerte.

Kein VACUUM: Geloeschte Seiten kommen auf die Freiliste der Datei und werden von neuen Zeilen wiederverwendet. Die Datei schrumpft
dadurch nicht, waechst aber nicht mehr, sobald je Tag so viel verdichtet wie neu geschrieben wird.
"""

import time

from .. import protokoll
from . import db as dbm

TAG = 86400
META = "verdichtung_tag"          # Ortsdatum des letzten Laufs
SICHERUNG_ZUERST = True           # erst verdichten, wenn die Sicherung des Tages geschrieben ist



def fenster_tage(konfig):
    """So viele Tage bleiben Stundenpunkte vollstaendig (Modulkopf)."""
    tage = int(konfig["verdichtung"]["tage"])
    try:
        tage = max(tage, int(konfig["versorgung"]["vergleich_tage"]) + 2)
    except (KeyError, TypeError, ValueError):
        pass
    return tage


def grenze(konfig, jetzt):
    """Unixzeit: was davor liegt, wird verdichtet. Immer der Beginn eines UTC-Tags, damit nur ganze Tage zusammengefasst werden."""
    g = int(jetzt) - fenster_tage(konfig) * TAG
    return g - g % TAG


def _tabelle_da(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def verdichte(con, konfig, jetzt=None):
    """Verdichtet in einer Transaktion (Modulkopf). Gibt dict(grenze, tageswerte, stundenpunkte, kennzahlen) zurueck:
    neu geschriebene Tageswerte, geloeschte Stundenpunkte, geloeschte Kennzahlzeilen."""
    jetzt = jetzt or dbm.jetzt()
    g = grenze(konfig, jetzt)
    aus = dict(grenze=g, tageswerte=0, stundenpunkte=0, kennzahlen=0)
    if not _tabelle_da(con, "oeff_preis"):
        return aus
    from ..sammler import vergleich                # Items des Vergleichskorbs werden nie verdichtet (Modulkopf)
    korb = vergleich.korb_abfrage(con)
    with con:
        maerkte = [z[0] for z in con.execute("SELECT DISTINCT markt_id FROM oeff_preis WHERE aufloesung='h' AND zeit<?", (g,))]
        for mid in maerkte:
            aus["tageswerte"] += con.execute(
                "INSERT OR IGNORE INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, median_unit, mean_unit, menge, "
                "auktionen, herkunft, bekannt_seit) "
                "SELECT markt_id, item_id, 'd', zeit - zeit %% 86400, MIN(min_unit), CAST(ROUND(AVG(p10_unit)) AS INTEGER), "
                "CAST(ROUND(AVG(median_unit)) AS INTEGER), CAST(ROUND(AVG(mean_unit)) AS INTEGER), CAST(ROUND(AVG(menge)) AS INTEGER), "
                "CAST(ROUND(AVG(auktionen)) AS INTEGER), 'verdichtet', MAX(bekannt_seit) "
                "FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND zeit<? AND item_id NOT IN (%s) "
                "GROUP BY item_id, zeit - zeit %% 86400" % korb, (mid, g)).rowcount
            aus["stundenpunkte"] += con.execute(
                "DELETE FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND zeit<? AND item_id NOT IN (%s)" % korb, (mid, g)).rowcount
        if _tabelle_da(con, "oeff_kennzahl"):
            aus["kennzahlen"] = con.execute(
                "DELETE FROM oeff_kennzahl WHERE zeit<? AND zeit < (SELECT MAX(k.zeit) FROM oeff_kennzahl k WHERE k.markt_id=oeff_kennzahl.markt_id "
                "AND k.item_id=oeff_kennzahl.item_id AND k.zeit>=oeff_kennzahl.zeit - oeff_kennzahl.zeit % 86400 "
                "AND k.zeit<oeff_kennzahl.zeit - oeff_kennzahl.zeit % 86400 + 86400)", (g,)).rowcount
    return aus


def _heute(jetzt):
    return time.strftime("%Y-%m-%d", time.localtime(jetzt))


def faellig(con, jetzt=None):
    """True, wenn heute (Ortszeit) noch nicht verdichtet wurde."""
    return dbm.meta_lies(con, META) != _heute(jetzt or dbm.jetzt())


def lauf_wenn_faellig(con, konfig, jetzt=None):
    """Hoechstens einmal am Tag: verdichtet und schreibt ins Protokoll. Gibt das Ergebnis von verdichte zurueck, sonst None
    (abgeschaltet, heute schon gelaufen oder die Sicherung des Tages fehlt noch)."""
    jetzt = jetzt or dbm.jetzt()
    if not konfig["verdichtung"]["an"] or not faellig(con, jetzt):
        return None
    if SICHERUNG_ZUERST:
        from .. import sicherung
        if sicherung.faellig(konfig, jetzt):
            return None
    t0 = time.monotonic()
    e = verdichte(con, konfig, jetzt)
    with con:
        dbm.meta_setze(con, META, _heute(jetzt))
    if e["tageswerte"] or e["stundenpunkte"] or e["kennzahlen"]:
        protokoll.log("Verdichtung vor %s: %d Stundenpunkte zu %d Tageswerten, %d Kennzahlzeilen entfernt (%.1f s)"
                      % (time.strftime("%Y-%m-%d", time.gmtime(e["grenze"])), e["stundenpunkte"], e["tageswerte"], e["kennzahlen"],
                         time.monotonic() - t0))
    else:
        protokoll.log("Verdichtung: nichts aelter als %s (%d Tage)" % (time.strftime("%Y-%m-%d", time.gmtime(e["grenze"])), fenster_tage(konfig)))
    return e


def im_takt(con, konfig, gestartet, frueh_nach):
    """Aufruf aus dem Sammlertakt (dienst.py): wie lauf_wenn_faellig, frueh_nach Sekunden nach dem Start, nie mit Ausnahme."""
    try:
        if dbm.jetzt() - gestartet < frueh_nach:
            return None
        return lauf_wenn_faellig(con, konfig)
    except Exception:
        protokoll.fehler("Verdichtung fehlgeschlagen; sie wird morgen wiederholt")
        try:
            with con:
                dbm.meta_setze(con, META, _heute(dbm.jetzt()))
        except Exception:
            pass
        return None
