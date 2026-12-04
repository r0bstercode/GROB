"""Schneller Testlauf fuer den Alltag: dieselben Tests wie "python -m unittest discover -s tests -t .", aber auf mehrere Prozesse
verteilt, und ohne die Faelle aus LANGSAM.

    python tests\\schnell.py            schnelle Auswahl (ohne LANGSAM), parallel
    python tests\\schnell.py --alle     die ganze Suite, parallel
    python tests\\schnell.py -j 4       hoechstens 4 Prozesse (Vorgabe: Zahl der Kerne)
    python tests\\schnell.py --zeiten   zusaetzlich die 15 langsamsten Klassen zeigen

Die Verteilung geht nach Testklassen: Jede Klasse laeuft ganz in einem Prozess, setUpClass bleibt also wie im normalen Lauf.
Die gemessenen Zeiten merkt sich der Lauf in tests\\tmp\\laufzeiten.json und startet beim naechsten Mal die laengsten Klassen zuerst.
Massgeblich bleibt der normale discover-Lauf; dieser Lauf ersetzt ihn nicht vor einem Commit.
"""

import argparse
import json
import os
import sys
import time
import unittest
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[1]
if str(PROJEKT) not in sys.path:
    sys.path.insert(0, str(PROJEKT))

ZEITEN = PROJEKT / "tests" / "tmp" / "laufzeiten.json"

# Faelle, die der schnelle Lauf auslaesst: Test-Kennung oder ihr Anfang (Modul, Klasse oder einzelner Test). Gemessen am 01.12.2026,
# jeder Eintrag braucht im Einzellauf ueber eine Sekunde. Sie pruefen ganze Seitenlaeufe, Server-Rundgaenge oder Schnitt-Reihen;
# die schnellen Nachbarn derselben Module laufen weiter mit.
LANGSAM = [
    "tests.test_cockpit.Seite.test_jeder_teil_faellt_einzeln_aus",                 # baut die Startseite 20-mal
    "tests.test_preisdatei.PreisdateiTest.test_jeder_schnitt_ist_entweder_abgewiesen_oder_sauber",   # ein paar hundert Schnitte
    "tests.test_gestaltung.GestaltungTest.test_bereiche_und_alle_alten_adressen",  # Server: jede Adresse einmal
    "tests.test_ux_analysen.Bilanz.test_alte_bilanz_vollstaendig",
    "tests.test_auswertung.MitEchtenDatenTest.test_seiten_und_eingaben",
    "tests.test_ux_handeln.Liste.test_jeder_reiter_rendert_mit_echter_engine",
    "tests.test_ux_handeln.AlteSeiten",
    "tests.test_ux_markt.Markt",
    "tests.test_ux_markt.Item",
    "tests.test_kandidaten.MitEchtenDatenTest",
    "tests.test_addon.EinlesenUndExportTest.test_daten_lua",
    "tests.test_auftraege_addon.ExportTest",
    "tests.test_einkauf_addon.ExportTest",
    "tests.test_chargen.ChargenTest.test_seite_und_eingaben",
    "tests.test_raidkorb.RaidkorbTest.test_seite_und_eingaben",
    "tests.test_ziele.ZielSeite",
    "tests.test_besuch.MitEchtenDatenTest.test_server_neue_wege",
    "tests.test_review.ZeitenTest",
    "tests.test_listenseiten.Seiten.test_alle_reiter_leer_und_mit_daten",
    "tests.test_cockpit.Historie",
    "tests.test_addon_listen.ExportDerListen.test_hin_und_zurueck",
    "tests.test_beschaffung.Beschaffung.test_radar_marktdeckel_und_eigenbedarf",
]


def _alle_ids(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _alle_ids(t)
        else:
            yield t


def _klasse(test_id):
    return test_id.rsplit(".", 1)[0]


def _lauf(klasse, ids):
    """Im Arbeitsprozess: die Tests einer Klasse laufen lassen. Gibt nur Text und Zahlen zurueck (alles muss sich pickeln lassen)."""
    os.chdir(PROJEKT)
    import io
    puffer = io.StringIO()
    beginn = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromNames(ids)
    r = unittest.TextTestRunner(stream=puffer, verbosity=0).run(suite)
    return dict(klasse=klasse, dauer=time.perf_counter() - beginn, ran=r.testsRun, skipped=len(r.skipped),
                fehler=[(str(t), s) for t, s in r.failures], ausnahmen=[(str(t), s) for t, s in r.errors],
                unerwartet=[str(t) for t in r.unexpectedSuccesses], erwartet=len(r.expectedFailures))


def main(argv=None):
    a = argparse.ArgumentParser(description="Schneller, paralleler Testlauf.")
    a.add_argument("--alle", action="store_true", help="die ganze Suite (auch LANGSAM)")
    a.add_argument("-j", type=int, default=os.cpu_count() or 4, help="Zahl der Prozesse")
    a.add_argument("--zeiten", action="store_true", help="die langsamsten Klassen zeigen")
    o = a.parse_args(argv)
    os.chdir(PROJEKT)
    beginn = time.perf_counter()

    tests = list(_alle_ids(unittest.defaultTestLoader.discover("tests", top_level_dir=".")))
    gruppen, kaputt = OrderedDict(), []
    for t in tests:
        if type(t).__module__ == "unittest.loader":          # Modul liess sich nicht laden: im Hauptprozess melden
            kaputt.append(t)
            continue
        tid = t.id()
        if not o.alle and any(tid == l or tid.startswith(l + ".") for l in LANGSAM):
            continue
        gruppen.setdefault(_klasse(tid), []).append(tid)
    if not o.alle:
        alle_ids = [t.id() for t in tests]
        for l in LANGSAM:
            if not any(i == l or i.startswith(l + ".") for i in alle_ids):
                print("Hinweis: LANGSAM-Eintrag passt auf keinen Test mehr: %s" % l)

    try:
        bekannt = json.loads(ZEITEN.read_text(encoding="utf8"))
    except (OSError, ValueError):
        bekannt = {}
    reihe = sorted(gruppen, key=lambda k: -bekannt.get(k, 0.5 * len(gruppen[k])))

    ergebnisse = []
    with ProcessPoolExecutor(max_workers=max(1, o.j)) as pool:
        auftraege = [pool.submit(_lauf, k, gruppen[k]) for k in reihe]
        for f in as_completed(auftraege):
            e = f.result()
            ergebnisse.append(e)
            print("F" if e["fehler"] else "E" if e["ausnahmen"] else ".", end="", flush=True)
    print()

    if kaputt:
        r = unittest.TextTestRunner(verbosity=0).run(unittest.TestSuite(kaputt))
        ergebnisse.append(dict(klasse="(laden)", dauer=0, ran=r.testsRun, skipped=0, fehler=[(str(t), s) for t, s in r.failures],
                               ausnahmen=[(str(t), s) for t, s in r.errors], unerwartet=[], erwartet=0))

    for e in ergebnisse:
        for art, liste in (("FAIL", e["fehler"]), ("ERROR", e["ausnahmen"])):
            for name, text in liste:
                print("=" * 70 + "\n%s: %s\n" % (art, name) + "-" * 70 + "\n" + text)
        for name in e["unerwartet"]:
            print("UNEXPECTED SUCCESS: %s" % name)

    bekannt.update({e["klasse"]: round(e["dauer"], 2) for e in ergebnisse if e["klasse"] != "(laden)"})
    try:
        ZEITEN.parent.mkdir(parents=True, exist_ok=True)
        ZEITEN.write_text(json.dumps(bekannt, indent=0, sort_keys=True), encoding="utf8")
    except OSError:
        pass
    if o.zeiten:
        print("Langsamste Klassen:")
        for e in sorted(ergebnisse, key=lambda e: -e["dauer"])[:15]:
            print("%7.1f s  %s" % (e["dauer"], e["klasse"]))

    ran = sum(e["ran"] for e in ergebnisse)
    nf = sum(len(e["fehler"]) for e in ergebnisse)
    ne = sum(len(e["ausnahmen"]) for e in ergebnisse)
    nu = sum(len(e["unerwartet"]) for e in ergebnisse)
    print("-" * 70)
    print("Ran %d tests in %.1fs (%s, %d Prozesse)" % (ran, time.perf_counter() - beginn, "ganze Suite" if o.alle else "schnelle Auswahl", o.j))
    teile = ["failures=%d" % nf] * bool(nf) + ["errors=%d" % ne] * bool(ne) + ["unexpected successes=%d" % nu] * bool(nu)
    skipped = sum(e["skipped"] for e in ergebnisse)
    erwartet = sum(e["erwartet"] for e in ergebnisse)
    zusatz = ["skipped=%d" % skipped] * bool(skipped) + ["expected failures=%d" % erwartet] * bool(erwartet)
    print(("FAILED (%s)" % ", ".join(teile + zusatz)) if teile else ("OK" + (" (%s)" % ", ".join(zusatz) if zusatz else "")))
    return 1 if teile else 0


if __name__ == "__main__":
    sys.exit(main())
