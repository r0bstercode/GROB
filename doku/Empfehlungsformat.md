# Empfehlungsformat (Cockpit, Schritt C0)

Stand 1.12.2026 (P7: Listen als Quelle, Abschnitt 6). Grundlage: Plan.md, Abschnitt 12, „Cockpit und gemeinsame Empfehlungen“, und der Quelltext. Gebaut in
`handel\auswertung\empfehlungen.py` (C1); die Seite `handel\fenster\empfehlungseiten.py` zeigt die Liste nur an.

## 1. Was die Quellen heute liefern

Zeichen: **da** = liefert die Quelle schon, **abl.** = lässt sich aus ihrem Ergebnis ohne neue Rechnung ableiten, **fehlt** = gibt es nicht.

| Feld | Besuch `besuch.bewerte` | Lager `lager.lagerliste`, `herstellen` | Einkaufszettel `vorratskauf.zettel` | Versorgung `versorgung.stand` | Investition `investition.durchlauf` | Schmiede `marktdaten.fall_schmied` | Prüfliste `marktdaten.chancen`, `fall_raidkorb` |
|---|---|---|---|---|---|---|---|
| Kennung | abl. (Historie: `E\|item\|tag\|wer`) | abl. (`H\|`, `X\|`, `R\|zauber\|`) | abl. (Tabelle `vorrat_empfehlung`: Tag und Item) | – | abl. | abl. | abl. (Addon: `P\|i:id\|tag`) |
| Aktion | da (einstellen) | da (`aktion`: haendler, halten, ah_pruefen …) | abl. (kaufen) | abl. (behalten, farmen) | abl. (herstellen, Zutat nachsehen) | abl. | abl. (nachsehen) |
| Item, Name, Qualität | da | da | da | da | da (Item, Name), Qualität fehlt | da (Item, Name), Qualität fehlt | da (Item, Name), Qualität fehlt |
| Charakter | da | abl. (`orte`; Rezept: `kann`) | fehlt | fehlt | da (`kann`) | fehlt | fehlt |
| Menge | da | da | da | abl. | da | da | da |
| Zielbestand | fehlt | fehlt | abl. (Bestand + Menge; Mindest, Ziel, Höchst sind da) | da (Mindest, Ziel) | fehlt | fehlt | Raidkorb: da (`soll`); Chancen: fehlt |
| Bestand | abl. (`gesamt` des Postens) | da | da | da | fehlt (leeres Inventar) | da (`habe`) | Raidkorb: da |
| Preisgrenze | abl. (`pruefregel.untergrenze`, Mindestpreis) | fehlt | da (`grenze`) | fehlt | da (`grenzpreis` je Zutat) | da (`grenzpreis` oder `p10`) | da (`kaufgrenze`) |
| Höchster Einsatz | – (Verkauf) | – | da (`kosten`, sonst Menge × Grenze) | fehlt | da (`gesamt`) | abl. (Menge × Grenze) | da (`gesamt`) |
| Zweck, Topf | abl. | abl. | abl. | abl. | abl. | abl. | abl. |
| Rang | da (Wert, nur je Charakter) | da (`vorteil`) | da (Regel, Kosten) | – | da (Rendite) | da (Vorteil) | da (erwartetes Gold) |
| Grund | abl. | da (`text`) | da (`grund`) | abl. | da (`satz`) | abl. | da (`grund`, `verwerfen`) |
| Warum (Rechnung) | da (Netto, Chance, Gebühr, Händler) | da | da (Preislage, Mitte, Tage) | da | da | da (`offen`) | da (`beleg`) |
| Preisstand | da (`preisstand`) | da (`markt.zeit`) | da (`geprueft`, Zeit des Orderbuchs) | – | da (`zeit`) | da (`zeit`) | da (`quellzeit`) |
| Gültig bis | fehlt | fehlt | fehlt (gilt für den Tag) | fehlt | fehlt | fehlt | Chancen: `gueltig_bis` nur bei Kandidaten des Probekontos |
| Beleg, Fälle | abl. (geprüft oder nicht; eigene Verkäufe) | da (`evidenz`, `verkaeufe`) | abl. (Orderbuch oder Schätzung; Tage Verlauf) | da (Katalog: gemessen, nachgelesen, vermutet) | da (Bilanz früherer Rechnungen) | abl. (eigene Verkäufe) | fehlt |
| Frist | – | – | da (`frist`) | – | – | – | – |
| Alternative | da (Händler) | da (Händler, Rohverkauf) | fehlt | fehlt | fehlt | da (Rohverkauf) | fehlt |
| Ausgang | Historie (`historie.liste`) | Historie | `vorratskauf.verlauf` (nur Käufe, kein Urteil) | – | `invest_historie` | fehlt | `chancen_ausgang` (Marktsimulation) |

Heute ins Addon (`addon_export.baue`): `empfehlungen` mit `einstellen` (Besuch), `probe` (Kandidaten des Probekontos) und
`pruefen` (Prüfliste: Investition, Raidkorb, Schmiede, Chancen), `einkauf` (Einkaufszettel) und `tooltip` (Urteile je Item,
darunter `schmieden`). Die Kandidaten des Probekontos (`probe`) nimmt die Engine nicht auf: Sie sind ausdrücklich kein Kauf.

## 2. Das Format, wie gebaut

Ein Datensatz ist ein `dict` mit genau diesen 30 Schlüsseln (`empfehlungen.FELDER`; bis 30.11.2026 waren es 26, seit P7
am 1.12.2026 kommen `herkunft`, `fortschritt` und `prioritaet` dazu, seit dem Gesamtreview (B8) `bezahlbar`):

| Feld | Inhalt |
|---|---|
| `kennung` | `aktion\|item\|JJJJ-MM-TT`, z. B. `kaufen\|i:13510\|2026-11-30`; gleich bei jedem Aufruf am selben Tag |
| `aktion` | kaufen, einstellen, herstellen, behalten, haendler, farmen, pruefen |
| `item`, `item_id`, `name`, `qualitaet` | Schlüssel `i:123`, Nummer, Name, Qualität (fehlt bei Investition, Schmiede, Chancen) |
| `charakter` | wer es tun soll oder bei wem es liegt; sonst None |
| `menge` | Stück |
| `zielbestand` | bei Käufen und Farmen: der Bestand, der erreicht sein soll; das Addon rechnet „noch X“ selbst |
| `bestand` | Bestand aller Charaktere, wie das Tool ihn zuletzt sah |
| `grenze` | Kupfer je Stück. Kaufen und Nachsehen: höchstens. Einstellen: mindestens (Untergrenze nach Plan 7.7) |
| `einsatz` | Kupfer insgesamt, höchstens; nur bei Zeilen, die Gold ausgeben |
| `zweck` | versorgung, handel, lager |
| `topf` | versorgung oder handel bei Zeilen, die Gold ausgeben; sonst None |
| `rang` | 1, 2, 3 … in der fertigen Liste |
| `grund` | ein Satz |
| `warum` | Liste kurzer Zeilen: die Rechnung, und was zusammengelegt oder gekürzt wurde |
| `preisstand` | Zeit des Marktstands, auf dem die Zahlen stehen; None ohne Marktbezug |
| `gueltig_bis` | Marktzeilen: Preisstand + 150 Minuten (`marktdaten.ALT_AB`). Versorgung, Behalten, Farmen: Ende des Tages |
| `beleg`, `faelle` | gemessen (am AH geprüft, Orderbuch gesehen, eigene Verkäufe), geschätzt, Vermutung; Fälle: eigene Verkäufe, Tage Preisverlauf oder entschiedene frühere Rechnungen |
| `frist` | `JJJJ-MM-TT` bei Mindestbestand-Käufen und Farmen der Versorgung |
| `datenstand` | `voll` / `eingeschraenkt` / `noch_nicht`: wie gut die Marktwerte des Items belegt sind (`datenstand.zustand_aus_werten`; seit 01.12.2026). Mit TSM-Preisdatei in aller Regel `voll`. Innerhalb einer Rangstufe rückt eine eingeschränkte Zeile nicht über eine gleichwertige volle |
| `datenstand_grund` | Ein Satz zum Zustand, z. B. „Verkaufszahl geschätzt aus Angeboten (TSM fehlt)“, sonst None |
| `alternative` | ein kurzer Text oder None |
| `ausgang` | offen, erledigt, teilweise, verfallen, abgelehnt |
| `quelle` | besuch, lager, pruefliste, versorgung, investition, schmiede |
| `kurz` | Stichworte für eine kurze Tabellenzeile, höchstens 60 Zeichen, kein Satz (seit UX2, 30.11.2026; das 26. Feld) |
| `herkunft` | Liste der Listenzeilen, aus denen die Zeile stammt: je `dict(liste_id, zeile_id, liste, art, zweck, bedarf, menge)`; `art` wunsch/vorrat/wagen, `bedarf` vorrat, exklusiv, auffuellen, zusatz oder wunsch, `menge` ihr Beitrag (Mindest bzw. offen). Leer, wo keine Liste dahintersteht |
| `fortschritt` | Listenzeilen: `dict(bestand, unterwegs, min, ziel, max, soll, gekauft, in_post, offen, zustand)` – Bestand und Ziele des Vorrats, beim Wagen Soll, belegt gekauft, davon noch nicht im Bestand (Post, unterwegs), offen und der schwächste Kaufzustand. Sonst None |
| `prioritaet` | die höchste Priorität der beteiligten Listenzeilen (größer = wichtiger); sonst None |
| `bezahlbar` | nur Kaufzeilen mit Topf, gesetzt von `liste()` (`listen.budget`): True = bezahlbar mit deinem Gold jetzt (nach der freien Reserve, Rangfolge Versorgung, Berufe, Handel), False = zurückgestellt (das Warum nennt, wie viel fehlt), None = Gold unbekannt oder keine Kaufzeile. Gestrichen wird nichts |
| `quelle` (Nachtrag) | dazu `listen` (seit P7) |
| `zweck`, `topf` (Nachtrag) | dazu `berufe` (Wagen mit Zweck beruf) |

Verdrängte Datensätze tragen zusätzlich `verdraengt_durch` (ein Satz).

### 2.1 Das Feld `kurz` (UX2)

`grund` (ein Satz) und `warum` (Rechenzeilen) bleiben unverändert; die Seiten zeigen sie in der Kurzinfo und in der
Aufklappzeile. `kurz` ist das, was in der Zeile selbst steht (Spalte „Zweck“ auf der Startseite). Regeln:

- Höchstens 60 Zeichen (`empfehlungen.KURZ_MAX`), Teile mit Komma getrennt, jeder Teil ein Wort oder ein Wort mit Zahl.
- Keine Beträge und keine Stückzahl: Die stehen in `grenze`, `einsatz`, `menge` und ändern sich beim Kürzen (Regel 1, 1b).
- Keine Frist: Sie steht in `frist` und ist für alle Zeilen der Versorgung dieselbe; die Seite nennt sie einmal im Kopf.
  Darum heißt es „Mindestbestand“ und nicht „Mindestbestand, Frist 7.12.“ (dann stünde dieselbe Wortfolge in jeder Zeile).

| Quelle, Aktion | `kurz` |
|---|---|
| versorgung kaufen | aus dem Einkaufszettel (`vorratskauf.kurz_zeile`): Regel als Wort (Mindestbestand, Zielbestand, Vorrat), dazu die Preislage, wenn sie etwas sagt: „Mindestbestand, teuer +14 %“, „Zielbestand, günstig −8 %“ |
| versorgung farmen, behalten | „Mindestbestand“ |
| besuch einstellen | „Überschuss“, wartend „Überschuss, wartet“ |
| lager haendler, behalten, pruefen, herstellen | „Überschuss“, „Überschuss, halten“, „Überschuss, ungeprüft“, „Überschuss, verarbeiten“ |
| investition herstellen, pruefen | „Handel, Investition“, „Handel, Zutat“ |
| schmiede herstellen, pruefen | „Handel, Schmieden“, „Handel, Zutat“ |
| pruefliste pruefen, kaufen | „Handel, Marktchance“, „Raidzettel“ |
| ohne eigenes `kurz` (z. B. von Hand gebaut) | der Zweck als Wort: Versorgung, Handel, Überschuss (`_sauber`) |

Die Zeilen des Einkaufszettels (`vorratskauf.zettel`, `posten` und `warten`) tragen dasselbe Feld `kurz`; wartende Zeilen
heißen zum Beispiel „wartet, teuer +27 %“, „wartet, kein Preis“, „wird gefarmt“, „Questitem“, „gebunden“.
Der Addon-Export (`addon_export.py`) übernimmt nur benannte Felder und übergeht `kurz`; das Addon ist nicht betroffen.

## 3. Woher jede Zeile kommt

| Quelle | Aktion | Zweck, Topf |
|---|---|---|
| besuch | einstellen (gezählte Einstellungen; „wartet“, wenn die Gebühr nicht ins Gold passt) | lager, – |
| lager | haendler (Händlerwert > 0), behalten (Regel „halten“), pruefen (`ah_pruefen`), herstellen (lohnende Rezepte aus dem Lager) | lager, – |
| versorgung | kaufen (jeder Posten des Einkaufszettels), farmen (gefarmtes Item unter Mindestbestand), behalten (Mindestbestand im Lager) | versorgung, versorgung (nur kaufen) |
| investition | pruefen (Zutaten der Prüfzeilen), herstellen (Produkt) | handel, handel (nur Zutaten) |
| schmiede | herstellen (bester Fall mit Vorteil), pruefen (fehlende Zutaten) | handel, handel (nur Zutaten) |
| pruefliste | pruefen (die drei besten marktweiten Chancen), kaufen (Raidkorb, nur bei angelegtem Raid) | handel, handel; versorgung, versorgung |
| listen | kaufen (Vorrat, Wagen, Wunsch unter Zielpreis), herstellen/farmen (Beschaffungsweg der Zeile), pruefen (ungeprüfte Vorlage, Wiederverkauf, fertig billiger) | siehe Abschnitt 6 |

Kaufen heißt nur der Eigenbedarf. Käufe zum Wiederverkauf bleiben „pruefen“ (Plan 15; Raidvorbereitung 7.1), tragen aber
Grenze und Einsatz und zählen im Topf Handel. Der Beispielkorb aus `einstellungen.toml` zählt nicht mehr; der Katalog der
Versorgung ersetzt ihn.

## 4. Konflikte und Rang (`ordne`)

Reihenfolge der Regeln:

0. Eine Zeile „kaufen“ oder eine Zeile mit Topf ohne Preisgrenze oder ohne Einsatz wird „pruefen“ ohne Topf (Plan 15).
1. Mindestbestand der Versorgung vor Verkauf und Verarbeitung: Einstellen und Händler desselben Items höchstens Bestand
   minus Mindestbestand, sonst weg; ein Rezept, dessen Zutat dann fehlt, fällt weg. Wird eine Zeile hier oder in Regel 1b
   gekürzt, gelten danach alle ihre Zahlen (Grund, Erlös, Gebühr, Potenzial, `warum`, Zahlen der Arbeitsansicht) für die
   gekürzte Menge.
2. Je Item eine Zeile, die Gold ausgibt. Die mit dem besseren Rang behält Zweck, Topf und Grenze; der Zielbestand wird der
   größere (ohne Ziel zählt Bestand plus Menge), die Menge reicht bis dorthin, der Einsatz höchstens Menge × Grenze.
   `herkunft` beider Zeilen wird vereinigt, `prioritaet` ist die höhere, `fortschritt` bleibt (fehlt er, kommt der der anderen).
3. Töpfe: Handel der Reihe nach bis `[investition] budget_kupfer`; was nicht passt, fällt weg (unter „Verdrängt“, dazu ein
   Satz „Topf Handel erschöpft“ in `fehler`). Eine Zutat der Investition zählt mit ihrem wirklichen Einkauf über die
   Preisstufen, nicht mit Menge × Grenze. Fällt eine Zeile eines Investitionsrezepts weg, fallen alle seine Zeilen weg, auch
   „herstellen“. Versorgung und Berufe (`[budget] versorgung_kupfer`, `berufe_kupfer`; 0 = ohne Obergrenze, Standard bei der
   Versorgung) streichen nichts: Eine Zeile über dem Topf bleibt, ihr Warum sagt „Topf … erschöpft“, der Topf bekommt
   `erschoepft = True`, und `listen.budget` schreibt den Satz in `fehler`. Danach prüft `listen.budget` alle offenen Käufe
   zusammen gegen das Gold minus freie Reserve; Zeilen darüber bekommen einen Satz im Warum (gestrichen wird nichts).
4. Eine Kennung nur einmal; die spätere fällt weg.

Rangstufen, in dieser Reihenfolge; innerhalb einer Stufe nach Wert (erwartetes Mehr, Vorteil, Händlererlös), beim
Einkaufszettel in seiner eigenen Reihenfolge:

| Stufe | Was |
|---|---|
| 100 | Kaufen für den Mindestbestand bei naher Frist (`[versorgung] frist_nah_tage`), Farmen bis zum Mindestbestand bei naher Frist |
| 200 | Einstellen (gezählt), zum Händler; 250 Einstellen, das auf Gold wartet |
| 300 | Übrige Käufe der Versorgung (Mindest ohne nahe Frist, billig, günstig, horten), Raidkorb |
| 400 | Herstellen (Lager, Investition, Schmiede) |
| 500 | Handelskäufe: Investition, 530 Schmiede, 560 Chancen, 570 Wiederverkauf aus einem Wagen, 580 „fertig billiger“ |
| 600 | Der Rest: nachsehen (Lager), 620 ungeprüfte Vorlage, 640 Mindestbestand behalten, 650 Halten aus dem Lager, Farmen ohne nahe Frist |

Listen (Abschnitt 6): 100 bei naher Frist eines Wagens, sonst 300 (Mindestbestand, offener Auffüll-Wagen), 320 nur
Auffüllen bis zum Ziel, 330 nur Zusatzbedarf (Produktion, Beruf), 340 Wunsch. Innerhalb der Stufe nach `prioritaet`.

## 5. Ausgang (`ausgang`)

Aus Fakten der Datenbank, gezählt ab Beginn des Tages der Kennung: Käufe laut Buchhaltung und Bestand gegen Zielbestand
(kaufen), beobachtete Einstellungen oder Verkäufe am AH (einstellen), Verkäufe außerhalb des AH (haendler), angelegte
Chargen des Produkts (herstellen), Bestand (farmen, behalten). Ganz = erledigt, etwas = teilweise, nichts und `gueltig_bis`
vorbei = verfallen. „abgelehnt“ setzt nur Rob.

## 6. Persönliche Listen als Quelle (P7, 1.12.2026)

Gebaut in `empfehlungen._aus_listen`, Quelle `listen`. Gelesen wird nur; gerechnet wird mit `listen._vorratszeilen`,
`listen.zuteilung` (Käufe auf Wagenzeilen), `kaufbelege.unterwegs`/`gekauft` und der Preislage des Einkaufszettels
(`vorratskauf.preislage`; ohne öffentlichen Marktstand der Mindestpreis der TSM-Preisdatei, ein billigerer Händler vor dem AH).

**Je Item eine Zeile für den Eigenbedarf.** Alle Listen eines Items werden zusammengerechnet wie in `listen.bedarf`:

| Bedarf | Menge | Fortschritt |
|---|---|---|
| Vorrat (gemeinsam) | bis zum Mindestbestand: größtes Mindest minus Bestand | Bestand + unterwegs |
| Vorrat (exklusiv) | Mindest/Ziel/Höchst werden addiert, je Alternativgruppe einmal | wie oben |
| Wagen, der einen Vorrat auffüllt (Zweck raid/versorgung oder `fuellt`) | offen, aber höchstens bis Soll minus Bestand; zählt mit dem Vorrat als das größere | belegte Käufe |
| Wagen für Produktion, Beruf, frei, exklusiv | offen (Menge minus belegte Käufe), wird addiert | belegte Käufe |
| Auffüllen bis zum Ziel | nur bei gutem Preis wie im Einkaufszettel: *billig* (alles zusammen höchstens `billig_grenze_kupfer`, nicht teuer) oder *günstig* (Grenze: höchster Preis, der noch günstig ist); nie über das Höchst | – |

- **Bestand** ist Lager plus gekaufte Ware in der Post oder unterwegs, abzüglich dessen, was schon für Produktion oder
  Verkauf gekauft wurde. Ware in der Post wird nicht erneut empfohlen: Sie zählt beim Wagen als gekauft, beim Vorrat als Bestand.
- **Preisgrenze:** das kleinste Kauflimit der beteiligten Zeilen, sonst höchster Preis, der noch nicht teuer ist (ohne
  Verlauf: der Preis heute). Liegt der Preis heute darüber, sagt es das Warum. **Einsatz** = Menge × Grenze (Auffüllen mit seiner eigenen Grenze).
- **Beschaffungsweg:** der der Zeile mit der höchsten Priorität; herstellen und farmen geben eine Zeile ohne Topf, beobachten
  gibt nichts. Gefarmte Katalogitems werden gefarmt; Quest- und gebundene Items werden nicht gekauft.
- **Topf:** Versorgung, sobald Vorrat oder ein Auffüll-Wagen beteiligt ist; reiner Zusatzbedarf nach dem Zweck des Wagens:
  produktion → Handel, beruf → Berufe, raid/versorgung/frei → Versorgung.
- **Doppelt verplant wird nichts:** Was nur der Einkaufszettel rechnet (die Vorratsliste des Standardprofils, ohne Profil der
  Katalog), bleibt beim Einkaufszettel. Kommt eine andere Liste dazu, rechnet `listen` die ganze Menge, und Regel 2 legt beide
  Zeilen zu einer zusammen (größeres Ziel, nicht die Summe). Die Zeilen der Quelle `versorgung` tragen die Herkunft ihrer Vorratsliste.

**Wunsch:** Liegt der Preis heute höchstens beim Zielpreis, eine Kaufzeile (Grenze Zielpreis bzw. kleineres Kauflimit, Topf
Versorgung, Menge minus belegte Käufe seit dem Anlegen). Sonst bleibt es beim Beobachten: keine Zeile;
`empfehlungen.beobachten()` liefert diese Wünsche mit Grund (über dem Zielpreis, ohne Zielpreis, kein Preis).

**Ungeprüft:** Ist die Vorlage eines Profils nicht geprüft (`geprueft = false` in `vorlagen.toml`) oder steht bei einem Item
ausdrücklich `geprueft = false`, gilt dessen Bedarf nie als gesicherte Empfehlung: Den Teil, den nur ungeprüfte Zeilen
verlangen, gibt es als `pruefen` ohne Topf (verplant kein Gold), Kennung `pruefen|item|tag|ungeprueft`, kurz „…, ungeprüft“.
Ein Wagen, der eine ungeprüfte Vorratszeile auffüllt, ist ebenso ungeprüft. Eigene Listen ohne Profil gelten als geprüft.

**Wiederverkauf:** Ein Wagen mit Zweck verkauf gibt `pruefen` mit Topf Handel (Grenze, Einsatz), Rang 570. Er bleibt
„prüfen“, bis das Papierkonto einen Gewinn belegt (heute gibt es diesen Beleg je Item noch nicht).

**Fertig billiger als Herstellen:** Für einen Wagen mit Zweck produktion sucht die Engine das Rezept (aus `liste.herkunft`
`rezept:<zauber>[:<anzahl>]` oder `zauber:<zauber>`, sonst das eine Rezept, dessen Zutaten alle Wagenzeilen enthalten).
Kostet das Produkt heute weniger als seine Zutaten je Stück (alle Zutaten zum heutigen Preis, geteilt durch die Ausbeute),
kommt eine Zeile `pruefen` ohne Topf für das Produkt, kurz „Wagen …, Fertig billiger“. Der Wagen bleibt unverändert.
Ist eine Zutat für die Produktion günstig, sagt es das Warum der Kaufzeile.

`kurz` der Listenzeilen: Art und Name der Listen („Vorrat Alchemie + Wagen Raid“), dazu Mindestbestand, offen, Zielbestand,
Produktion/Beruf, unter Zielpreis, ungeprüft oder Wiederverkauf, und die Preislage, wenn sie etwas sagt.
`gueltig_bis` ist das Tagesende (wie Versorgung), `preisstand` die Zeit des Preises.
