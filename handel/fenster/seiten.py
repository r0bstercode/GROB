"""Die Seiten des Fensters als HTML. Keine fremden Ressourcen, keine Bilder aus dem Netz.

Seit UX1 (doku\\UX-Redesign-Plan-2026-11-30.md, Robs Entscheidung vom 30.11.2026) traegt jede Seite ein kleines, selbst
geschriebenes Skript (SKRIPT, von rahmen eingebettet): Sortieren per Klick, Filtern, Kurzinfos schliessen mit Escape. Sonst
nichts. Jede Seite ist ohne das Skript vollstaendig lesbar; die Inhaltsrichtlinie des Servers erlaubt nur genau dieses Skript
(SKRIPT_QUELLE, ein Hash). Die gemeinsamen Bausteine (tabelle, item, info, detail, balken, reiter, filterleiste, leer, beleg)
stehen in bausteine.py und sind auch hier abrufbar (seiten.tabelle usw.).
"""

import base64
import json
import hashlib
import time
from html import escape

from .. import VERSION
from .. import geld as _geld

# Gestaltung (UX1): die bisherigen Farben, dazu ein zurueckhaltendes Gold; fuenf Schriftgroessen (--s1 bis --s5); Tabellenzeilen
# um 32 Pixel; keine Zierrahmen. Wer eine Seite baut, nimmt nur diese Variablen und Klassen, keine eigenen Groessen.
STIL = """
:root{--bg:#14161a;--karte:#1c1f25;--tief:#101216;--rand:#2c313a;--text:#e6e8eb;--leise:#9aa3ad;--gruen:#5cc46b;--gelb:#e3b341;--rot:#ee6a5f;--blau:#7ab2ff;
--gold:#c9a65a;--s1:12px;--s2:13px;--s3:14px;--s4:16px;--s5:22px;--zeile:32px;--rund:6px}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--text);font:var(--s3)/1.45 "Segoe UI",system-ui,sans-serif}
main{max-width:1560px;margin:0 auto;padding:10px 22px 36px}
h1{font-size:var(--s5);font-weight:600;margin:6px 0 4px}
h2{font-size:var(--s4);font-weight:600;margin:26px 0 8px;padding-bottom:5px;border-bottom:1px solid var(--rand)}
h3{font-size:var(--s3);font-weight:600;margin:16px 0 6px}
p{margin:6px 0}
a{color:var(--blau);text-decoration:none}
a:hover{text-decoration:underline}
a:focus-visible,summary:focus-visible,button:focus-visible,input:focus-visible,[tabindex]:focus-visible{outline:2px solid var(--blau);outline-offset:1px}
.leise{color:var(--leise)}
.klein{font-size:var(--s2)}
.kacheln{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:12px 0 16px}
.kachel{background:var(--karte);border:1px solid var(--rand);border-radius:var(--rund);padding:9px 14px 10px;min-width:0}
.kachel b{display:block;font-size:var(--s2);color:var(--leise);font-weight:400;margin-bottom:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kachel span{display:block;font-size:var(--s5);font-weight:600;line-height:1.3;font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kachel small{display:block;color:var(--leise);font-size:var(--s2);margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kachel.gruen small{color:var(--gruen)}.kachel.gelb small{color:var(--gelb)}.kachel.rot small{color:var(--rot)}
.karte.gruen{border-left-color:var(--gruen)}.karte.gelb{border-left-color:var(--gelb)}.karte.rot{border-left-color:var(--rot)}
.t-gruen{color:var(--gruen)}.t-gelb{color:var(--gelb)}.t-rot{color:var(--rot)}
table{border-collapse:collapse;width:100%;background:var(--karte);border:1px solid var(--rand);border-radius:var(--rund)}
th,td{padding:5px 10px;text-align:left;border-bottom:1px solid var(--rand);vertical-align:middle}
th{font-size:var(--s2);color:var(--leise);font-weight:600;white-space:nowrap}
tr:last-child td{border-bottom:0}
td.z,th.z{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.n{white-space:nowrap}
.rauf{color:var(--gruen)}.runter{color:var(--rot)}
.spark{display:block}
.q0{color:#9d9d9d}.q1{color:#f2f2f2}.q2{color:#1eff00}.q3{color:#0070dd}.q4{color:#a335ee}.q5{color:#ff8000}
.hinweis{background:var(--karte);border:1px solid var(--rand);border-radius:var(--rund);padding:10px 14px;margin:10px 0}
nav{margin:0}
.karte{background:var(--karte);border:1px solid var(--rand);border-left:3px solid var(--leise);border-radius:var(--rund);padding:12px 16px;margin:12px 0}
.karte .kopf{font-size:var(--s2);color:var(--leise);font-weight:600}
.karte .gross{font-size:var(--s5);margin:4px 0 8px;line-height:1.25}
.karte p{font-size:var(--s3)}
.karte p.leise{font-size:var(--s2)}
details{margin-top:6px}
summary{cursor:pointer;color:var(--blau)}
details table{margin-top:8px;font-size:var(--s2)}
button{background:var(--karte);color:var(--text);border:1px solid var(--rand);border-radius:var(--rund);padding:5px 12px;font:inherit;cursor:pointer}
button:hover{border-color:var(--blau)}
textarea{background:var(--tief);color:var(--text);border:1px solid var(--rand);border-radius:var(--rund);padding:8px;font:var(--s3) Consolas,monospace}
footer{margin-top:28px;padding-top:8px;border-top:1px solid var(--rand);color:var(--leise);font-size:var(--s2)}
.bereiche{display:flex;gap:2px;align-items:center;margin:0 0 2px;flex-wrap:wrap;border-bottom:1px solid var(--rand)}
.bereiche a{padding:8px 12px 7px;color:var(--leise);font-size:var(--s3);border-bottom:2px solid transparent;margin-bottom:-1px}
.bereiche a:hover{color:var(--text);text-decoration:none}
.bereiche a.an{color:var(--text);border-bottom-color:var(--gold);font-weight:600}
.bereiche .stand{margin-left:auto;font-size:var(--s2);padding:8px 8px 7px}
.bereiche .system{font-size:var(--s2);padding:8px 4px 7px 10px}
.unterleiste{display:flex;gap:4px;margin:8px 0 14px;flex-wrap:wrap}
.unterleiste a{padding:3px 10px;border-radius:var(--rund);color:var(--leise);font-size:var(--s2)}
.unterleiste a.an{color:var(--text);background:var(--karte);border:1px solid var(--rand)}
.icon{display:inline-block;width:34px;height:34px;border:2px solid var(--leise);border-radius:5px;vertical-align:middle;margin-right:10px;background:var(--tief);object-fit:cover}
.icon.klein{width:22px;height:22px;border-width:1px;margin-right:7px;border-radius:4px}
div.icon{text-align:center;font-size:var(--s2);line-height:30px;font-weight:600;color:var(--leise);overflow:hidden}
div.icon.klein{font-size:var(--s1);line-height:20px;font-weight:400}
.r0{border-color:#9d9d9d}.r1{border-color:#8c8c8c}.r2{border-color:#1eff00}.r3{border-color:#0070dd}.r4{border-color:#a335ee}.r5{border-color:#ff8000}
.zustand{display:inline-block;padding:0 8px;border-radius:10px;font-size:var(--s2);border:1px solid var(--rand);white-space:nowrap}
.zustand.gruen{color:var(--gruen);border-color:var(--gruen)}.zustand.gelb{color:var(--gelb);border-color:var(--gelb)}
.zustand.rot{color:var(--rot);border-color:var(--rot)}.zustand.blau{color:var(--blau);border-color:var(--blau)}.zustand.grau{color:var(--leise)}
.karte .titel{display:flex;align-items:center;font-size:var(--s4);margin:4px 0 2px}
.karte .zahl{font-size:var(--s5);line-height:1.2;font-weight:600;margin:6px 0 2px}
.karte .zahl small{font-size:var(--s2);font-weight:400;color:var(--leise);margin-left:8px}
.felder{display:flex;gap:10px;margin:10px 0 6px;flex-wrap:wrap}
.feld{flex:1;min-width:210px;border:1px solid var(--rand);border-radius:var(--rund);padding:8px 12px;background:var(--tief)}
.feld b{display:block;font-size:var(--s2);color:var(--leise);font-weight:600}
.feld span{font-size:var(--s4)}
.feld small{display:block;color:var(--leise);font-size:var(--s2)}
.feld.wahl{border-color:var(--gruen)}
.aufwand{color:var(--leise);font-size:var(--s2);margin:4px 0}
.geschaetzt{color:var(--leise);font-size:var(--s1);font-weight:400;margin-left:5px}
code{background:var(--tief);padding:1px 5px;border-radius:4px}
.lage{font-size:var(--s5);line-height:1.2;font-weight:600;margin:12px 0 4px}
.lage.ja{color:var(--gruen)}.lage.ruhig{color:var(--text)}
.unter{font-size:var(--s4);margin:0 0 14px}
.fuss{display:flex;flex-wrap:wrap;gap:6px 24px;margin:22px 0 0;padding:8px 12px;border:1px solid var(--rand);border-radius:var(--rund);background:var(--karte);font-size:var(--s2)}
.punkt{display:inline-block;width:8px;height:8px;border-radius:4px;margin-left:6px;background:var(--leise);vertical-align:1px}
.punkt.gruen{background:var(--gruen)}.punkt.gelb{background:var(--gelb)}.punkt.rot{background:var(--rot)}
input[type=text],input[type=search]{background:var(--tief);color:var(--text);border:1px solid var(--rand);border-radius:var(--rund);padding:5px 10px;font:inherit;min-width:320px}
.dagegen{border-left:3px solid var(--gelb);padding-left:12px}
.diagramm{display:block;background:var(--karte);border:1px solid var(--rand);border-radius:var(--rund);max-width:100%;height:auto}
.raster{display:grid;grid-template-columns:repeat(auto-fit,minmax(440px,1fr));gap:16px;align-items:start;margin:14px 0}
.raster .karte{margin:0;min-width:0}
.schritt{border-top:1px solid var(--rand);padding:8px 0 4px;font-size:var(--s3)}
.schritt .rechts{float:right;text-align:right;margin-left:12px}
.karte details{overflow-x:auto}
.zweispaltig>div{min-width:0;overflow-x:auto}
.zweispaltig{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:26px;align-items:start}
.zweispaltig>div>h2:first-child{margin-top:0}
.zweispaltig svg{max-width:100%;height:auto}
.zweispaltig textarea{max-width:100%}
@media(max-width:1100px){.zweispaltig{grid-template-columns:minmax(0,1fr)}}
/* ---- Bausteine (bausteine.py) ---- */
.tab{border-collapse:separate;border-spacing:0;width:100%;background:var(--karte);border:1px solid var(--rand);border-radius:var(--rund)}
.tab caption{caption-side:top;text-align:left;padding:0 2px 5px;color:var(--leise);font-size:var(--s2);white-space:nowrap}
.tab caption .stand{margin-left:10px}
.tab caption .titel{color:var(--text);font-weight:600}
.tab th,.tab td{height:var(--zeile);padding:4px 10px;border-bottom:1px solid var(--rand)}
.tab thead th{position:sticky;top:0;z-index:2;background:var(--karte);font-weight:600}
.tab thead th[data-sort]{cursor:pointer}
.tab thead th[aria-sort=ascending]::after{content:" ▴"}.tab thead th[aria-sort=descending]::after{content:" ▾"}
.tab tbody:last-child>tr:last-child>td,.tab tbody>tr.letzte>td{border-bottom:0}
.tab td.a{font-weight:600;white-space:nowrap}
.tab td.i{white-space:nowrap;max-width:320px;overflow:hidden;text-overflow:ellipsis}
.tab td.s{white-space:nowrap}
.tab tbody tr:hover>td{background:rgba(255,255,255,.025)}
.tab .leise td,.tab .leise td a,.tab .leise .q0,.tab .leise .q1,.tab .leise .q2,.tab .leise .q3,.tab .leise .q4,.tab .leise .q5{color:var(--leise)}
.tab .leise .icon{opacity:.55}
.tab td.auf,.tab th.auf{width:30px;padding:0 6px;text-align:center}
.tab td.auf details{margin:0}
.tab td.auf summary{list-style:none;color:var(--leise);font-size:var(--s2);padding:4px 6px;border-radius:4px}
.tab td.auf summary::-webkit-details-marker{display:none}
.tab td.auf summary::before{content:"▸"}
.tab td.auf details[open] summary::before{content:"▾"}
.tab td.auf summary:hover{color:var(--text);background:var(--tief)}
.tab tr.detail{display:none}
.tab tbody:has(td.auf details[open])>tr.detail{display:table-row}
@supports not selector(:has(*)){.tab tr.detail{display:table-row}}
.tab tr.detail>td{background:var(--tief);color:var(--leise);font-size:var(--s2);padding:8px 14px 10px;height:auto;white-space:normal}
.tab tr.detail ul{margin:0;padding-left:18px}
.tab tr.detail dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:2px 14px;margin:6px 0 0}
.tab tr.detail dt{color:var(--leise)}.tab tr.detail dd{margin:0;color:var(--text)}
.unsichtbar{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.tabelle-leer{margin:0}
.tabelle-leer .kopf{color:var(--leise);font-size:var(--s2);margin:0 2px 5px}
.leer{margin:4px 0;padding:10px 14px;background:var(--karte);border:1px solid var(--rand);border-radius:var(--rund);color:var(--leise)}
input.filter{min-width:240px;margin:0 0 8px}
/* Wuensche aus UX3 bis UX6: Zahlenfelder wie die uebrigen Felder, Faktenlisten auch ausserhalb der Aufklappzeile, Formulare in einer Zeile */
input[type=number]{background:var(--tief);color:var(--text);border:1px solid var(--rand);border-radius:var(--rund);padding:5px 8px;font:inherit;width:84px}
main dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:2px 14px;margin:6px 0 0}
main dt{color:var(--leise)}main dd{margin:0;color:var(--text)}
tr.detail form{display:inline-block;margin:4px 10px 0 0}
/* Radar der Uebersicht (S17): Knopf "⋯" erscheint beim Hover ueber der Zeile (und bleibt, solange das Menue offen ist oder den Fokus hat) */
details.raid-knopf{display:inline;margin:0 0 0 6px}.raid-knopf button{font-size:var(--s2);padding:2px 8px}
.radar-wahl{display:inline-block;position:relative;margin:0 0 0 6px;visibility:hidden;vertical-align:middle}
.tab tbody tr:hover details.radar-wahl,details.radar-wahl[open],details.radar-wahl:focus-within{visibility:visible}
details.radar-wahl>summary{list-style:none;color:var(--leise);padding:0 6px;border-radius:4px;line-height:18px}
details.radar-wahl>summary::-webkit-details-marker{display:none}
details.radar-wahl>summary:hover{color:var(--text);background:var(--tief)}
.radar-menue{position:absolute;right:0;top:calc(100% + 4px);z-index:30;padding:6px;background:var(--tief);border:1px solid var(--rand);border-radius:var(--rund);
box-shadow:0 8px 22px rgba(0,0,0,.5)}
.radar-menue form{display:flex;flex-direction:column;gap:4px;margin:0}
.radar-menue button,.radar-aus button{white-space:nowrap;font-size:var(--s2);padding:3px 10px;text-align:left}
.radar-aus ul{list-style:none;margin:6px 0 0;padding:0}
.radar-aus li{display:flex;align-items:center;gap:10px;padding:3px 0;font-size:var(--s2)}
.radar-aus li form{margin:0 0 0 auto}
form.suche{display:flex;gap:8px;align-items:center;margin:0 0 10px}
/* Muenzen: Das Skript setzt hinter Betraege statt g, s, c ein Muenzbild (Buchstabe bleibt als Text erhalten, z. B. beim Kopieren).
   Ohne Skript stehen die Buchstaben da. Fehlt das Bild, bleibt die Farbe. Die Bilder kommen aus dem Symbolsatz (STIL_SYMBOLE unten). */
span.mz,.kachel span.mz,.kachel small span.mz{display:inline-block!important;font-size:inherit!important;line-height:1!important;margin:0 0 0 1px;width:.74em;height:.74em;border-radius:50%;overflow:hidden;color:transparent;vertical-align:-.04em;background-size:cover;background-position:center}
/* Symbolsatz (S13, handel\\symbole.py marke): immer vor dem Wort, gleiche Groesse je Zeilenart (16 Text und Tabellen, 18 Menue, 22 Itemzeile).
   Ein Zeichen steht per CSS (data-z), damit es nicht in Text, Sortierung und Filter geraet. */
.sym{display:inline-block;vertical-align:middle;margin:-2px 5px 0 0;flex:none}
img.sym{object-fit:contain}
.sym.g16{width:16px;height:16px}.sym.g18{width:18px;height:18px}.sym.g22{width:22px;height:22px}
img.sym.rand{clip-path:inset(7.8%);transform:scale(1.19)}
span.sym.z{text-align:center;font-weight:600;line-height:1;font-style:normal}
span.sym.z::before{content:attr(data-z)}
span.sym.z.g16,span.sym.z.g18{font-size:var(--s4)}span.sym.z.g22{font-size:var(--s5)}
.kachel.ms{position:relative}.kachel.ms>b{padding-left:21px}.kachel.ms>.sym{position:absolute;left:14px;top:11px;margin:0}.kachel span.sym{display:inline-block}
.zustand .sym{margin-right:4px}
.t-blau{color:var(--blau)}.t-text{color:var(--text)}
.beruf{white-space:nowrap}.beruf .icon{vertical-align:middle;margin-right:5px}
.item{white-space:nowrap}
.tab .preis-spark{vertical-align:middle;margin-left:8px}
.beleg{color:var(--leise);font-size:var(--s2);white-space:nowrap}
.beleg.warn{color:var(--gelb)}
.info{position:relative;display:inline-block;width:16px;height:16px;margin-left:5px;border:1px solid var(--leise);border-radius:50%;color:var(--leise);
font:italic 600 var(--s1)/14px Georgia,"Times New Roman",serif;text-align:center;cursor:help;vertical-align:1px;white-space:normal}
.info:hover,.info:focus{color:var(--text);border-color:var(--text);outline:none}
.info:focus-visible{box-shadow:0 0 0 2px var(--blau)}
.info .info-text{display:none;position:absolute;top:calc(100% + 6px);left:50%;transform:translateX(-50%);z-index:30;width:max-content;max-width:340px;
padding:8px 11px;background:var(--tief);border:1px solid var(--rand);border-radius:var(--rund);box-shadow:0 8px 22px rgba(0,0,0,.5);
color:var(--text);font:normal 400 var(--s2)/1.45 "Segoe UI",system-ui,sans-serif;text-align:left;cursor:auto}
.info:hover .info-text,.info:focus .info-text,.info:focus-within .info-text{display:block}
.info.zu .info-text{display:none!important}
.info-wort{color:var(--leise);font-size:var(--s2)}
details.detail{margin:6px 0}
details.detail>summary{font-size:var(--s2)}
details.detail>.detail-inhalt{margin:6px 0 0;padding:8px 12px;background:var(--tief);border-radius:var(--rund);font-size:var(--s2)}
.balken{display:inline-flex;align-items:center;gap:8px;white-space:nowrap}
.balken svg{display:block;width:120px;height:8px}
.balken .b-grund{fill:var(--rand)}.balken .b-rot{fill:var(--rot)}.balken .b-gelb{fill:var(--gelb)}.balken .b-gruen{fill:var(--gruen)}
.balken .b-marke{fill:var(--text);opacity:.7}
.balken-text{color:var(--leise);font-size:var(--s2)}
.reiter{display:flex;gap:2px;margin:6px 0 12px;border-bottom:1px solid var(--rand);flex-wrap:wrap}
.reiter a{padding:6px 12px 5px;color:var(--leise);border-bottom:2px solid transparent;margin-bottom:-1px}
.reiter a.an{color:var(--text);border-bottom-color:var(--gold)}
.filterleiste{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;margin:0 0 10px;font-size:var(--s2);color:var(--leise)}
.filterleiste a{padding:2px 9px;border:1px solid var(--rand);border-radius:12px;color:var(--leise)}
.filterleiste a.an{color:var(--text);border-color:var(--gold)}
.weiter{font-size:var(--s2)}
.gold{color:var(--gold)}
/* ---- Startseite (karten.seite_jetzt) ---- */
.banner{margin:10px 0 0;padding:7px 12px;border:1px solid var(--rand);border-left:3px solid var(--gelb);border-radius:var(--rund);background:var(--karte)}
.banner.rot{border-left-color:var(--rot)}
.dash{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);gap:18px 24px;align-items:start}
.dash>div{min-width:0}
.block+.block{margin-top:20px}
.block>h2{display:flex;align-items:baseline;gap:6px;margin:0 0 8px}
.block>h2 .weiter{margin-left:auto;font-weight:400}
.unter-tabelle{display:flex;flex-wrap:wrap;gap:4px 16px;justify-content:space-between;margin:6px 2px 0;font-size:var(--s2);color:var(--leise)}
.profile{list-style:none;margin:0 0 10px;padding:0}
.profile li{display:grid;grid-template-columns:minmax(70px,auto) 120px minmax(0,1fr);gap:10px;align-items:center;height:28px}
.profile .balken svg{width:120px}
.woche{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:6px;list-style:none;margin:0;padding:0}
.woche>li{background:var(--karte);border:1px solid var(--rand);border-radius:var(--rund);padding:6px 8px 8px;min-height:86px;min-width:0;font-size:var(--s2)}
.woche>li.heute{border-color:var(--gold)}
.woche .tag{color:var(--leise);white-space:nowrap}
.woche .tag b{color:var(--text);margin-right:4px}
.woche ul{list-style:none;margin:4px 0 0;padding:0}
.woche ul li{line-height:1.35;margin-top:4px;overflow-wrap:anywhere}
.woche .nichts{color:var(--rand)}
.goldbild svg{display:block;width:100%;height:auto}
.goldbild .achse{display:flex;justify-content:space-between;color:var(--leise);font-size:var(--s2);margin-top:2px}
.goldbild .legende{display:flex;flex-wrap:wrap;gap:2px 18px;margin:0 0 4px;font-size:var(--s2);color:var(--leise)}
.goldbild .legende b{color:var(--text);font-weight:600}
.goldbild .linie{display:inline-block;width:14px;height:2px;margin-right:6px;vertical-align:middle;background:var(--gold)}
.goldbild .linie.lager{background:var(--blau)}
.goldbild .tage{display:grid;list-style:none;margin:2px 0 0;padding:0;font-size:var(--s1);color:var(--leise);text-align:center;line-height:1.25}
.goldbild .tage.n7{grid-template-columns:repeat(7,minmax(0,1fr))}.goldbild .tage.n14{grid-template-columns:repeat(14,minmax(0,1fr))}
.goldbild .tage.n30{grid-template-columns:repeat(30,minmax(0,1fr))}
.goldbild .tage li{white-space:nowrap;overflow:visible}.goldbild .tage li.heute{color:var(--text);font-weight:600}
.zeitraum{margin-left:auto;display:inline-flex;gap:4px;font-size:var(--s2);font-weight:400}
.zeitraum a{padding:0 8px;border:1px solid var(--rand);border-radius:12px;color:var(--leise)}
.zeitraum a.an{color:var(--text);border-color:var(--gold)}
.block>h2 .zeitraum+.weiter{margin-left:8px}
/* ---- Kopf der Uebersicht (S1, S6): Sammler-Status und Versionen in einer Zeile ---- */
.banner.gruen{border-left-color:var(--gruen)}
.kopfzeile{display:flex;flex-wrap:wrap;gap:4px 18px;align-items:baseline}
.kopfzeile p{margin:0}
.kopfzeile .punkt{margin:0 8px 0 0}
.kopfzeile .rechts{margin-left:auto;font-size:var(--s2);color:var(--leise)}
.aenderung{margin:0 0 14px}.aenderung h2{margin-top:18px}.aenderung ul{margin:4px 0 0;padding-left:20px}.aenderung li{margin:2px 0}
.leiste{display:flex;flex-wrap:wrap;gap:4px 22px;list-style:none;margin:24px 0 0;padding:8px 2px 0;border-top:1px solid var(--rand);font-size:var(--s2);color:var(--leise)}
.leiste b{color:var(--text);font-weight:600}
/* ---- Listen (listenseiten.py): Formulare in Tabellen, abgewaehlte Zeilen des Wagens ---- */
select{background:var(--tief);color:var(--text);border:1px solid var(--rand);border-radius:var(--rund);padding:4px 8px;font:inherit}
.tab td input[type=number]{width:76px;padding:3px 6px}
.tab td input[type=text]{min-width:0;width:190px;padding:3px 8px}
input.geld,.tab td input.geld{min-width:0;width:112px;padding:3px 6px;font-variant-numeric:tabular-nums}
.tab tr.aus>td,.tab tr.aus>td a{color:var(--leise)}
.formzeile{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin:8px 0}
.formzeile label{color:var(--leise);font-size:var(--s2);display:inline-flex;gap:6px;align-items:center}
.knoepfe{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}
.summe{font-weight:600}
@media(max-width:1100px){.dash{grid-template-columns:minmax(0,1fr)}}
@media(max-width:760px){.woche{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""

# Das einzige Skript (Robs Entscheidung 30.11.2026): selbst geschrieben, in der Seite, laedt nichts. Es kann drei Dinge und sonst
# nichts: Tabellen der Klasse "sortierbar" per Klick auf den Kopf sortieren (Zahlen nach data-s, nicht nach dem angezeigten
# Text; graue Zeilen bleiben unten), Tabellen mit Filterfeld filtern, Kurzinfos per Klick/Enter umschalten und mit Escape
# schliessen. Ohne Skript zeigen Kurzinfos sich bei Maus, Fokus und Klick per CSS; Filterfelder bleiben verborgen.
# Dazu (Listen, P3): In Tabellen der Klasse "wagen" rechnet es nach jeder Eingabe fehlt und Kosten je Zeile und die Summe neu,
# nach derselben Regel wie listenseiten.kosten (Preisstufen des Orderbuchs, Haendler, sonst Mindestpreis; nur bis zum Limit).
# Gerechnet wird nur im Browser; beim Absenden rechnet der Server alles selbst noch einmal.
SKRIPT = """(function(){"use strict";var d=document;
function einheiten(t){return t.tBodies.length>1?[].slice.call(t.tBodies):(t.tBodies[0]?[].slice.call(t.tBodies[0].rows):[]);}
function haupt(u){return u.tagName==="TBODY"?u.rows[0]:u;}
function wert(u,i){var z=haupt(u),c=z&&z.cells[i];if(!c){return null;}var s=c.getAttribute("data-s");
if(s!==null){return s===""?null:(isNaN(s)?s.toLowerCase():parseFloat(s));}var t=(c.textContent||"").trim().toLowerCase();return t===""||t==="\\u2013"?null:t;}
function grau(u){return u.classList.contains("leise")?1:0;}
function sortiere(t,th){var i=th.cellIndex,auf=th.getAttribute("aria-sort")!=="ascending";
[].forEach.call(t.tHead.rows[0].cells,function(c){if(c!==th&&c.hasAttribute("data-sort")){c.removeAttribute("aria-sort");}});
th.setAttribute("aria-sort",auf?"ascending":"descending");var l=einheiten(t);if(!l.length){return;}var p=l[0].parentNode;
l.sort(function(a,b){var g=grau(a)-grau(b);if(g){return g;}var x=wert(a,i),y=wert(b,i);if(x===null||y===null){return x===y?0:(x===null?1:-1);}
var r=(typeof x==="number"&&typeof y==="number")?x-y:String(x).localeCompare(String(y),"de");return auf?r:-r;});
l.forEach(function(u){p.appendChild(u);});}
[].forEach.call(d.querySelectorAll("table.sortierbar th[data-sort]"),function(th){var t=th.closest("table");th.tabIndex=0;
th.addEventListener("click",function(ev){if(ev.target.closest(".info")){return;}sortiere(t,th);});
th.addEventListener("keydown",function(ev){if(ev.target===th&&(ev.key==="Enter"||ev.key===" ")){ev.preventDefault();sortiere(t,th);}});});
[].forEach.call(d.querySelectorAll("input.filter[data-tabelle]"),function(f){var t=d.getElementById(f.getAttribute("data-tabelle"));if(!t){return;}f.hidden=false;
f.addEventListener("input",function(){var q=f.value.trim().toLowerCase();einheiten(t).forEach(function(u){u.hidden=q!==""&&(u.textContent||"").toLowerCase().indexOf(q)<0;});});});
var vorher=null;function info(x){return x&&x.closest?x.closest(".info"):null;}
d.addEventListener("mousedown",function(ev){var i=info(ev.target);vorher=(i&&d.activeElement===i)?i:null;},true);
d.addEventListener("click",function(ev){var i=info(ev.target);if(i&&i===vorher&&!ev.target.closest(".info-text")){i.classList.add("zu");i.blur();}});
d.addEventListener("mouseout",function(ev){var i=info(ev.target);if(i&&!i.contains(ev.relatedTarget)){i.classList.remove("zu");}});
d.addEventListener("focusin",function(ev){var i=info(ev.target);if(i){i.classList.remove("zu");}});
d.addEventListener("keydown",function(ev){var i=info(ev.target);if(ev.key==="Escape"){[].forEach.call(d.querySelectorAll(".info"),function(x){x.classList.add("zu");});
if(i){i.blur();}}else if(i&&ev.target===i&&(ev.key==="Enter"||ev.key===" ")){ev.preventDefault();i.classList.toggle("zu");}});
var NAME={g:"Gold",s:"Silber",c:"Kupfer"},RE=/(\\d)( ?)(g|s|c)(?![0-9A-Za-z\u00c0-\u024f])/g;
function inGeld(x){if(x.closest(".kachel b")){return true;}var c=x.closest("td"),t=c&&c.closest("table"),k=t&&t.tHead&&t.tHead.rows[0]&&t.tHead.rows[0].cells[c.cellIndex];
return !!(k&&c.parentNode.cells.length===t.tHead.rows[0].cells.length&&k.getAttribute("data-art")==="geld");}
function muenzen(wurzel){var w=d.createTreeWalker(wurzel,NodeFilter.SHOW_TEXT,null),n,l=[];
while((n=w.nextNode())){if(/\\d ?(g|s|c)/.test(n.nodeValue)&&n.parentNode&&!n.parentNode.closest("script,style,textarea,svg,.mz")){l.push(n);}}
l.forEach(function(n){var t=n.nodeValue,geld=inGeld(n.parentNode),f=d.createDocumentFragment(),ab=0,m,gut;RE.lastIndex=0;
while((m=RE.exec(t))){var k=m[3],l=m[2].length,vor=t.slice(0,m.index+1),nach=t.slice(m.index+2+l);
gut=!l||k==="c"||(k==="g"&&(geld||/,\\d\\d$/.test(vor)))||(k==="s"&&(geld||/^ \\d\\d c/.test(nach)));if(!gut){continue;}
f.appendChild(d.createTextNode(t.slice(ab,m.index+1+l)));var s=d.createElement("span");s.className="mz "+k;s.title=NAME[k];s.textContent=k;f.appendChild(s);ab=m.index+2+l;}
if(ab){f.appendChild(d.createTextNode(t.slice(ab)));n.parentNode.replaceChild(f,n);}});}
var hauptteil=d.querySelector("main");if(hauptteil){muenzen(hauptteil);}
function zahlAus(x){var s=String(x===null||x===undefined?"":x).trim().replace(",",".");if(s===""){return null;}var n=parseFloat(s);return isNaN(n)?null:n;}
/* Geldregel wie handel/geld.py (text, lies) und Kern.lua RH.Geld: geldText(kupfer, "regel"|"genau"|"kurz"); geldAus(eingabe) gibt Kupfer, null (leer) oder NaN (Unsinn) */
function tsd(n){return String(n).replace(/\\B(?=(\\d{3})+(?!\\d))/g,".");}function zw(n){return (n<10?"0":"")+n;}
function geldText(k,art){var x=Number(k),a,v,g,s,c;if(k===null||k===undefined||!isFinite(x)){return "\\u2013";}a=Math.floor(Math.abs(x)+0.5);v=x<0&&a>0?"-":"";
if(art!=="genau"&&a>=10000){s=Math.floor((a+50)/100);if(art==="kurz"&&s>=10000){return v+tsd(Math.floor((a+5000)/10000))+"g";}g=Math.floor(s/100);return v+tsd(g)+"g "+zw(s-g*100)+"s";}
g=Math.floor(a/10000);s=Math.floor(a/100)%100;c=a%100;if(g){return v+tsd(g)+"g "+zw(s)+"s"+(c?" "+zw(c)+"c":"");}if(s){return v+s+"s"+(c?" "+zw(c)+"c":"");}return v+c+"c";}
function geldAus(x){var t=String(x===null||x===undefined?"":x).trim().toLowerCase(),k=0,schon={},m,z;if(t===""){return null;}
if(/^[0-9]+([,.][0-9]+)?$/.test(t)){k=Math.floor(parseFloat(t.replace(",","."))*10000+0.5);}
else{while(t.length){m=/^\\s*([0-9.]+)\\s*([gsc])\\s*/.exec(t);if(!m||schon[m[2]]){return NaN;}z=m[1];
if(z.indexOf(".")>=0){if(!/^[0-9]{1,3}(\\.[0-9]{3})+$/.test(z)){return NaN;}z=z.replace(/\\./g,"");}
schon[m[2]]=1;k+=parseInt(z,10)*({g:10000,s:100,c:1})[m[2]];t=t.slice(m[0].length);}}return k>1e10?NaN:k;}
function kostenFuer(n,s,lim){var st=(s.getAttribute("data-stufen")||"").split(";").filter(Boolean).map(function(x){var p=x.split(":");return [parseInt(p[0],10),parseInt(p[1],10)];}),
he=parseInt(s.getAttribute("data-he")||"0",10),mi=parseInt(s.getAttribute("data-min")||"0",10),scan=s.getAttribute("data-scan")==="1",rest=n,k=0,i,t;
for(i=0;i<st.length&&rest>0;i++){if(lim!==null&&st[i][0]>lim){break;}if(he&&he<=st[i][0]){break;}t=Math.min(rest,st[i][1]);k+=t*st[i][0];rest-=t;}
if(rest>0&&he&&(lim===null||he<=lim)){k+=rest*he;rest=0;}if(rest>0&&!scan&&mi&&(lim===null||mi<=lim)){k+=rest*mi;rest=0;}return [k,rest];}
function wagenZeile(s){var z=s.closest("tr"),an=z.querySelector("input.an"),l=z.querySelector("input.limit"),soll=zahlAus(s.value);
if(soll===null){soll=zahlAus(s.getAttribute("placeholder"))||0;}var fehlt=Math.max(0,Math.round(soll)-parseInt(s.getAttribute("data-frei")||"0",10)),
lim=l?geldAus(l.value):null;lim=(lim===null||isNaN(lim))?null:lim;var r=kostenFuer(fehlt,s,lim),f=z.querySelector(".fehlt"),k=z.querySelector(".kosten"),aus=!!(an&&!an.checked),
ws=z.querySelector("select[name^='weg_']"),weg=ws?ws.value:(s.getAttribute("data-weg")||"kaufen"),gold=r[0],ohne=r[1]>0,wert=0,text;
if(weg==="farmen"||weg==="beobachten"){wert=r[0];gold=0;ohne=false;text=wert?"kein Gold · Wert "+geldText(wert):"kein Gold";}
else if(weg==="herstellen"){if(s.getAttribute("data-hn")==="1"){gold=Math.round(parseFloat(s.getAttribute("data-hk")||"0")*fehlt);ohne=fehlt>0&&s.getAttribute("data-ho")==="1";
text="Zutaten "+geldText(gold)+(ohne?" + Zutaten ohne Preis":"");}else{gold=0;ohne=fehlt>0;text=fehlt>0?"Herstellkosten nach „Neu rechnen“":geldText(0);}}
else{text=r[1]>0?(r[0]?geldText(r[0],"genau")+" + ":"")+r[1]+" ohne Angebot":geldText(r[0],"genau");}
if(f){f.textContent=String(fehlt);}if(k){k.textContent=text;k.classList.toggle("t-rot",ohne);muenzen(k);}
z.classList.toggle("aus",aus);return aus?[0,0,0]:[gold,ohne?1:0,wert];}
function wagen(t){var summe=0,ohne=0,wert=0;[].forEach.call(t.querySelectorAll("input.soll"),function(s){var r=wagenZeile(s);summe+=r[0];ohne+=r[1];wert+=r[2];});
var o=d.querySelector("[data-summe='"+t.id+"']");if(o){o.textContent=(ohne?"mindestens ":"")+geldText(summe)+(ohne?" · "+ohne+" Posten ohne Preis":"")+(wert?" · Beschaffungswert "+geldText(wert):"");muenzen(o);}}
[].forEach.call(d.querySelectorAll("table.wagen"),function(t){t.addEventListener("input",function(){wagen(t);});t.addEventListener("change",function(){wagen(t);});});
var SY=__SYMBOLE__;
[].forEach.call(d.querySelectorAll("main td, main .filterleiste a"),function(z){if(z.querySelector("img,.icon,.sym,.beruf,table,input,select,button")){return;}
var w=SY[(z.textContent||"").trim()],s;if(!w){return;}
if(w[0]==="z"){s=d.createElement("span");s.className="sym z g16 "+w[1];s.setAttribute("data-z",w[2]);}
else{s=d.createElement("img");s.className="sym g16"+(w[2]?" rand":"");s.src="/icon/"+w[1]+".png";s.alt="";}
s.setAttribute("aria-hidden","true");z.insertBefore(s,z.firstChild);});
}());"""


def _wort_symbole():
    """Woerter, vor die das Skript dasselbe Symbol wie symbole.marke setzt, wenn sie allein in einer Tabellenzelle oder einem Filter
    stehen und die Seite noch keins gesetzt hat (Seiten, die ihre Woerter nicht selbst ueber bausteine.wort zeigen). Aus dem einen
    Symbolsatz (symbole.toml): Aktionen, Zustaende, Taetigkeiten, Berufe, Instanzen; nur Bilder, die in daten\\icons liegen."""
    from .. import symbole
    return symbole.wort_bilder()


SKRIPT = SKRIPT.replace("__SYMBOLE__", json.dumps(_wort_symbole(), ensure_ascii=True, sort_keys=True))
SKRIPT_QUELLE = "'sha256-%s'" % base64.b64encode(hashlib.sha256(SKRIPT.encode("utf-8")).digest()).decode("ascii")
SKRIPT_TAG = '<script id="rahmen-skript">%s</script>' % SKRIPT


# ---------------------------------------------------------------------------
# Formatieren
# ---------------------------------------------------------------------------

def e(x):
    return escape("" if x is None else str(x), quote=True)


GELDARTEN = _geld.ARTEN


def geld(kupfer, art="regel"):
    """Der eine Geldformatierer der Seite (Geldregel D-G3, handel\\geld.py; im Spiel GB.Geld / GB.GeldGenau / GB.Kurz):
    art "regel" ("893g 48s", "17s 61c"), "genau" mit Kupfer fuer alles, wonach Rob am AH handelt (Limit, Preisstufe,
    Einstellpreis, Gebuehr, Kosten eines Kaufs), "kurz" ab 100 g ganzes Gold (Achsen, Legenden, enge Unterzeilen).
    Ohne Betrag "–". Das Skript setzt fuer g, s, c Muenzbilder; ohne Skript bleiben die Buchstaben."""
    return _geld.text(kupfer, art)


def zahl(n):
    if n is None:
        return "–"
    return "{:,}".format(int(n)).replace(",", ".")


def uhr(t, mit_sekunden=False):
    if not t:
        return "–"
    return time.strftime("%d.%m. %H:%M:%S" if mit_sekunden else "%d.%m. %H:%M", time.localtime(t))


def dauer(sekunden):
    if sekunden is None:
        return "–"
    s = int(max(0, sekunden))
    if s < 90:
        return "%d s" % s
    if s < 2 * 3600:
        return "%d min" % (s // 60)
    if s < 48 * 3600:
        return "%d h %02d min" % (s // 3600, s % 3600 // 60)
    return "%d Tage %d h" % (s // 86400, s % 86400 // 3600)


def vor(t, jetzt):
    return "–" if not t else "vor " + dauer(jetzt - t)


def aenderung(neu, alt):
    """Veraenderung gegen den vorigen Wert als Text mit Farbe."""
    if neu is None or alt is None or alt == 0:
        return '<span class="leise">–</span>'
    p = (neu - alt) / alt * 100
    if abs(p) < 0.05:
        return '<span class="leise">±0 %</span>'
    return '<span class="%s">%s%s %%</span>' % ("rauf" if p > 0 else "runter", "+" if p > 0 else "−", ("%.1f" % abs(p)).replace(".", ","))


def spark(reihe, feld="min", breite=170, hoehe=30):
    """Kleine Verlaufslinie. Die x-Achse ist die Zeit; fehlt das Item in einem Stand, bricht die Linie ab und unten steht ein roter Strich."""
    punkte = [(r["zeit"], r[feld] if r["da"] else None, r["ausgewertet"]) for r in reihe]
    werte = [w for _, w, _ in punkte if w is not None]
    if not werte:
        return '<span class="leise klein">keine Werte</span>'
    t0, t1 = punkte[0][0], punkte[-1][0]
    lo, hi = min(werte), max(werte)
    rand = 3

    def x(t):
        return rand + (breite - 2 * rand) * ((t - t0) / (t1 - t0) if t1 > t0 else 0.5)

    def y(w):
        return hoehe / 2 if hi == lo else rand + (hoehe - 2 * rand) * (1 - (w - lo) / (hi - lo))

    teile, lauf = [], []
    for t, w, gewertet in punkte:
        if w is None:
            if len(lauf) > 1:
                teile.append('<polyline fill="none" stroke="#7ab2ff" stroke-width="1.5" points="%s"/>' % " ".join(lauf))
            elif lauf:
                teile.append('<circle cx="%s" cy="%s" r="1.6" fill="#7ab2ff"/>' % tuple(lauf[0].split(",")))
            lauf = []
            if gewertet:
                teile.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="#ee6a5f" stroke-width="1.5"/>' % (x(t), x(t), hoehe - 5, hoehe - 1))
        else:
            lauf.append("%.1f,%.1f" % (x(t), y(w)))
    if len(lauf) > 1:
        teile.append('<polyline fill="none" stroke="#7ab2ff" stroke-width="1.5" points="%s"/>' % " ".join(lauf))
    elif lauf:
        teile.append('<circle cx="%s" cy="%s" r="1.6" fill="#7ab2ff"/>' % tuple(lauf[0].split(",")))
    return '<svg class="spark" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="Verlauf">%s</svg>' % (breite, hoehe, breite, hoehe, "".join(teile))


def diagramm(reihe, normal=None, marken=(), ereignisse=(), breite=1100, hoehe=320):
    """Preisverlauf eines Items als SVG (G4a): Mindestpreis (blau), aktueller Wert laut TSM (grau), Normalbereich als Band,
    eigene Geschaefte als Punkte, Ereignisse als senkrechte Linien.

    marken: (zeit, preis, 'kauf'|'verkauf'[, link]). Die Zeitachse reicht bis zum aeltesten eigenen Geschaeft zurueck; die Zeit
    davor ohne Stundenstaende ist als Luecke gekennzeichnet. Ein Punkt mit link fuehrt zur Charge, der die Buchung zugeordnet ist.
    """
    punkte = [r for r in reihe if r["da"]]
    marken = [tuple(m) + (None,) * (4 - len(m)) for m in marken if m[1]]
    if not punkte and not marken:
        return '<p class="leise">Noch kein Stundenstand mit einem Angebot und kein eigenes Geschäft.</p>'
    s0 = reihe[0]["zeit"] if reihe else min(m[0] for m in marken)
    t1 = max([reihe[-1]["zeit"]] if reihe else [] + [m[0] for m in marken])
    t0 = min([s0] + [m[0] for m in marken])
    werte = [r[f] for r in punkte for f in ("min", "akt") if r[f]] + [m[1] for m in marken]
    band = (normal * 0.85, normal * 1.15) if normal else None
    if band:
        werte += list(band)
    lo, hi = min(werte), max(werte)
    if hi == lo:
        lo, hi = lo * 0.9, hi * 1.1 + 1
    spanne = hi - lo
    lo, hi = max(0, lo - spanne * 0.08), hi + spanne * 0.08
    links, rechts, oben, unten = 96, 16, 14, 30

    def x(t):
        return links + (breite - links - rechts) * ((t - t0) / (t1 - t0) if t1 > t0 else 0.5)

    def y(w):
        return oben + (hoehe - oben - unten) * (1 - (w - lo) / (hi - lo))

    s = []
    if band:
        s.append('<rect x="%d" y="%.1f" width="%d" height="%.1f" fill="#5cc46b" opacity="0.10"/>' % (links, y(band[1]), breite - links - rechts, y(band[0]) - y(band[1])))
        s.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#5cc46b" stroke-width="1" stroke-dasharray="4 4" opacity="0.7"/>' % (links, breite - rechts, y(normal), y(normal)))
    if s0 > t0 and x(s0) - links > 8:
        # Vor dem ersten Stundenstand gibt es keine Preise: als Luecke kennzeichnen.
        s.append('<rect class="luecke" x="%d" y="%d" width="%.1f" height="%d" fill="#2c313a" opacity="0.45"/>' % (links, oben, x(s0) - links, hoehe - oben - unten))
        s.append('<text x="%.1f" y="%d" fill="#9aa3ad" font-size="12" text-anchor="middle">keine Stundenstände vor %s</text>' % ((links + x(s0)) / 2, hoehe - unten - 8, e(uhr(s0))))
    for i in range(5):
        w = lo + (hi - lo) * i / 4
        s.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#2c313a" stroke-width="1"/>' % (links, breite - rechts, y(w), y(w)))
        s.append('<text x="%d" y="%.1f" fill="#9aa3ad" font-size="13" text-anchor="end">%s</text>' % (links - 8, y(w) + 4, e(geld(int(w), "kurz"))))
    for zeit, titel in ereignisse:
        if t0 <= zeit <= t1:
            s.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="#e3b341" stroke-width="1.5"/><text x="%.1f" y="%d" fill="#e3b341" font-size="12">%s</text>' % (
                x(zeit), x(zeit), oben, hoehe - unten, x(zeit) + 4, oben + 12, e(titel[:40])))
    for feld, farbe, dicke in (("akt", "#9aa3ad", 1.3), ("min", "#7ab2ff", 2)):
        lauf = []
        for r in list(reihe) + [None]:
            if r is not None and r["da"] and r[feld]:
                lauf.append("%.1f,%.1f" % (x(r["zeit"]), y(r[feld])))
                continue
            if len(lauf) > 1:
                s.append('<polyline fill="none" stroke="%s" stroke-width="%s" points="%s"/>' % (farbe, dicke, " ".join(lauf)))
            elif lauf:
                s.append('<circle cx="%s" cy="%s" r="2.5" fill="%s"/>' % (lauf[0].split(",")[0], lauf[0].split(",")[1], farbe))
            lauf = []
    for zeit, preis, art, link in marken:
        cx, cy = x(zeit), y(preis)
        if art == "kauf":
            form = '<path class="kauf" d="M%.1f %.1f l-6 -10 l12 0 z" fill="#ee6a5f"><title>gekauft zu %s je Stück am %s</title></path>' % (cx, cy, e(geld(preis, "genau")), e(uhr(zeit)))
        else:
            form = '<circle class="verkauf" cx="%.1f" cy="%.1f" r="5" fill="#5cc46b" stroke="#14161a" stroke-width="1.5"><title>verkauft zu %s netto je Stück am %s%s</title></circle>' % (
                cx, cy, e(geld(preis)), e(uhr(zeit)), " · zur Charge" if link else "")
        s.append(('<a href="%s">%s</a>' % (e(link), form)) if link else form)
    s.append('<text x="%d" y="%d" fill="#9aa3ad" font-size="13">%s</text><text x="%d" y="%d" fill="#9aa3ad" font-size="13" text-anchor="end">%s</text>' % (
        links, hoehe - 9, e(uhr(t0)), breite - rechts, hoehe - 9, e(uhr(t1))))
    return '<svg class="diagramm" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="Preisverlauf">%s</svg>' % (breite, hoehe, breite, hoehe, "".join(s))


def angebot_balken(zeilen, bedarf=None, abgeschnitten=False, anzahl=None, breite=760):
    """Angebotsmenge je Preisstufe als waagerechte Balken (G4b). zeilen: (preis, menge, eigene), aufsteigend nach Preis.

    bedarf: Stueck, die gebraucht werden; die Marke zeigt, bis zu welcher Stufe sie reichen, und der Text nennt den Gesamtpreis.
    """
    zeilen = [z for z in zeilen if z[1] > 0][:50]
    if not zeilen:
        return '<p class="leise">Das Orderbuch ist leer.</p>'
    hoch = 20
    groesste = max(z[1] for z in zeilen)
    links, platz = 120, breite - 120 - 150
    s, rest, summe, gedeckt = [], bedarf or 0, 0, 0
    for i, (preis, menge, eigene) in enumerate(zeilen):
        oben = 6 + i * hoch
        farbe = "#9aa3ad" if eigene == 1 else ("#e3b341" if eigene == 2 else "#7ab2ff")
        b = max(2.0, platz * menge / groesste)
        s.append('<text x="%d" y="%d" fill="#e6e8eb" font-size="13" text-anchor="end">%s</text>' % (links - 8, oben + 14, e(geld(preis, "genau"))))
        s.append('<rect x="%d" y="%d" width="%.1f" height="%d" fill="%s" opacity="0.85"><title>%s Stück zu %s%s</title></rect>' % (
            links, oben + 2, b, hoch - 5, farbe, zahl(menge), e(geld(preis, "genau")), " (eigene)" if eigene == 1 else (" (teils eigene, Anteil unklar)" if eigene == 2 else "")))
        nimm = min(rest, menge) if eigene == 0 else 0
        if nimm:
            s.append('<rect class="bedarf" x="%d" y="%d" width="%.1f" height="%d" fill="none" stroke="#5cc46b" stroke-width="2"/>' % (links, oben + 2, max(2.0, platz * nimm / groesste), hoch - 5))
            rest -= nimm
            summe += nimm * preis
            gedeckt += nimm
        s.append('<text x="%.1f" y="%d" fill="#9aa3ad" font-size="12">%s%s</text>' % (links + b + 6, oben + 14, zahl(menge), " eigene" if eigene == 1 else (" unklar" if eigene == 2 else "")))
    hoehe = 12 + len(zeilen) * hoch
    text = ""
    if bedarf:
        text = "<p>Für <b>%s Stück</b>: %s zu haben für zusammen <b>%s</b>%s. Grün umrandet ist, was du dafür nehmen müsstest.</p>" % (
            zahl(bedarf), zahl(gedeckt), geld(summe, "genau"), (", <span class='t-rot'>%s Stück fehlen im Orderbuch</span>" % zahl(rest)) if rest else "")
    if abgeschnitten:
        text += "<p class='leise klein'>Abgeschnitten: Gespeichert sind die %d billigsten von %s Preisstufen.</p>" % (len(zeilen), zahl(anzahl) if anzahl else "mehr")
    return '%s<svg class="diagramm" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="Angebot je Preisstufe">%s</svg>' % (text, breite, hoehe, breite, hoehe, "".join(s))


def charge_balken(c, breite=760):
    """Abrechnung einer Charge als Balkenfolge (G4c): Erloes, Einstand, verlorene Gebuehren, Ueberschuss. c: Eintrag aus chargen.liste."""
    anteil = (c["verkauft"] / c["stueck"]) if c["stueck"] else 0
    einstand = int(c["einstand_bekannt"] * anteil)
    stufen = [("Erlös netto, verkauft", c["erloes"], "#5cc46b"), ("− Einstand der verkauften Stück", -einstand, "#ee6a5f"),
              ("− verlorene Gebühren, geschätzt", -c["verlorene"], "#ee6a5f"), ("= Geldüberschuss", c["ueberschuss"], "#7ab2ff")]
    groesste = max(1, max(abs(w) for _, w, _ in stufen))
    links, platz, hoch = 250, breite - 250 - 130, 26
    s, stand = [], 0
    for i, (name, wert, farbe) in enumerate(stufen):
        oben = 6 + i * hoch
        if name.startswith("="):
            von, bis = 0, wert
        else:
            von, bis = stand, stand + wert
            stand = bis
        x0, x1 = sorted((links + platz * max(0, von) / groesste, links + platz * max(0, bis) / groesste))
        s.append('<text x="%d" y="%d" fill="#e6e8eb" font-size="13" text-anchor="end">%s</text>' % (links - 8, oben + 16, e(name)))
        s.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" fill="%s" opacity="0.85"/>' % (x0, oben + 3, max(2.0, x1 - x0), hoch - 8, farbe))
        s.append('<text x="%.1f" y="%d" fill="#9aa3ad" font-size="13">%s</text>' % (x1 + 8, oben + 16, e(geld(wert))))
    hinweise = ["Erlöse stehen netto in der Buchhaltung; die Provision von 5 % ist darin schon abgezogen."]
    if c["einstand_offen"]:
        hinweise.append("Einstand offen für einen Teil der Zutaten: Der Überschuss ist zu hoch ausgewiesen.")
    if c["mehrdeutig"]:
        hinweise.append("Mehrdeutig: Beim Anlegen lag schon Ware desselben Produkts da.")
    return '<svg class="diagramm" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="Abrechnung der Charge">%s</svg><p class="leise klein">%s</p>' % (
        breite, 12 + len(stufen) * hoch, breite, 12 + len(stufen) * hoch, "".join(s), e(" ".join(hinweise)))


# Bereiche nach doku\UX-Redesign-Plan-2026-11-30.md, Abschnitt 3.1 (UX1). Die bisherigen Seiten stehen vorerst unveraendert als
# Unterseiten darunter; zu Arbeitsansichten mit Reitern werden sie in UX3 bis UX6. Jede alte Adresse antwortet wie bisher.
# Die erste Unterseite ist das Ziel des Bereichs in der Hauptleiste. System steht klein rechts; /muster ist nur von dort verlinkt.
BEREICHE = (
    ("uebersicht", "Übersicht", (("jetzt", "/", "Übersicht"),)),
    ("handeln", "Handeln", (("handeln", "/handeln", "Handeln"),)),
    ("lager", "Lager", (("lager", "/lager", "Lager"),)),
    ("versorgung", "Versorgung", (("versorgung", "/versorgung", "Versorgung"),)),
    ("listen", "Listen", (("listen", "/listen", "Listen"),)),
    ("produktion", "Produktion", (("produktion", "/produktion", "Produktion"),)),
    ("markt", "Markt", (("markt", "/markt", "Markt"),)),
    ("kalender", "Kalender", (("kalender", "/kalender", "Kalender"),)),
    ("aktivitaeten", "Aktivitäten", (("aktivitaeten", "/aktivitaeten", "Aktivitäten"),)),
    ("analysen", "Analysen", (("analysen", "/analysen", "Analysen"), ("zeitstrahl", "/zeitstrahl", "Zeitstrahl"))),
    ("system", "System", (("system", "/system", "System"), ("datenstand", "/datenstand", "Datenstand"), ("einrichtung", "/einrichtung", "Einrichtung"),
                          ("muster", "/muster", "Muster"))),
)
# Die Seiten von vor dem Umbau (UX3 bis UX6, 30.11.2026) sind in den Arbeitsansichten aufgegangen. Ihre Adressen leiten weiter
# (ALT_ADRESSEN, server.py); ihre alten Kennungen zeigen auf den Bereich, in dem sie jetzt als Reiter stehen.
ALT_NAV = {"empfehlungen": "handeln", "zeit": "handeln", "besuch": "handeln", "chancen": "handeln",
           "zeug": "lager", "lagerhueter": "lager", "positionen": "lager",
           "verbrauch": "versorgung", "buffs": "versorgung", "raidkorb": "versorgung",
           "herstellen": "produktion", "chargen": "produktion", "beschaffung": "produktion",
           "marktweit": "markt", "woche": "kalender", "termine": "kalender", "merkliste": "kalender",
           "bilanz": "analysen", "abschluss": "analysen", "historie": "analysen", "probe": "analysen",
           "status": "system", "import": "system"}
ALT_ADRESSEN = {"/empfehlungen": "/handeln", "/zeit": "/handeln?t=15", "/besuch": "/handeln?r=verkaufen&v=besuch", "/chancen": "/handeln?r=chancen",
                "/zeug": "/lager", "/lagerhueter": "/lager?r=lange", "/positionen": "/lager?r=kapital",
                "/verbrauch": "/versorgung?r=verbrauch", "/buffs": "/versorgung?r=buffs", "/raidkorb": "/versorgung?r=raidzettel",
                "/herstellen": "/produktion", "/chargen": "/produktion?r=chargen", "/beschaffung": "/produktion?r=wege",
                "/marktweit": "/markt?r=ah", "/woche": "/kalender", "/termine": "/kalender?r=termine", "/merkliste": "/kalender?r=ziele",
                "/bilanz": "/analysen?r=bilanz", "/abschluss": "/analysen?r=tag", "/historie": "/analysen?r=historie", "/probe": "/analysen?r=probe",
                "/status": "/system?r=status", "/import": "/system?r=import"}


def _stil_symbole():
    """CSS aus dem einen Symbolsatz (S13, symbole.toml): die Muenzbilder (.mz.g/.s/.c) und je Bereich der Hauptleiste das Symbol vor
    dem Namen (S11 "gleich in Programm und Spiel": dieselben Bilder wie das Menue in Grob.lua, GB.SymPfad("bereich_<kennung>")),
    18 px. Das Menue-Symbol steht per ::before am Link, so bleibt der Link selbst nur der Name. Ein neuer Bereich in BEREICHE bekommt
    sein Symbol von selbst, sobald symbole.toml "bereich_<kennung>" fuehrt. Fehlt ein Bild in daten\\icons, entfaellt nur das Symbol."""
    from .. import icons, symbole
    t = []
    for k, begriff, farbe in (("g", "geld_gold", "#c9a227"), ("s", "geld_silber", "#aeb4bd"), ("c", "geld_kupfer", "#b06b3b")):
        e_ = symbole.eintrag(begriff) or {}
        t.append(".mz.%s{background-color:%s;background-image:url(/icon/%d.png)}" % (k, farbe, e_.get("datei") or icons.MUENZEN[k]))
    ziele, eigen = [], []
    for kennung, _, unter in BEREICHE:
        e_ = symbole.eintrag("bereich_" + kennung)
        if not e_:
            continue
        sel = '.bereiche a[href="%s"]::before' % unter[0][1]
        if "zeichen" in e_:
            eigen.append('%s{content:"%s";color:var(%s);font-size:var(--s4);font-weight:600;text-align:center;line-height:18px}' % (
                sel, e_["zeichen"].replace("\\", "\\\\").replace('"', '\\"'), symbole.FARBEN[e_["farbe"]][0]))
        elif symbole._bild_da(e_["datei"], None):
            eigen.append("%s{background-image:url(/icon/%d.png)%s}" % (sel, e_["datei"], ";background-size:119%" if e_.get("rand") else ""))
        else:
            continue
        ziele.append(sel)
    if ziele:
        t.append('%s{content:"";display:inline-block;width:18px;height:18px;margin:0 6px 0 0;vertical-align:-4px;background:center/contain no-repeat}' % ",".join(ziele))
        t += eigen
    return "\n".join(t) + "\n"


STIL = STIL + _stil_symbole()

# Zustaende mit Wort, Farbe und Zeichen (G1). Seite und Addon verwenden dieselben Woerter; Fenster.lua traegt sie ebenfalls.
ZUSTAND = {
    "bereit": ("Bereit", "gruen", "✓"),
    "eingestellt": ("Eingestellt", "gruen", "✓"),
    "pruefen": ("Preis prüfen", "gelb", "◷"),
    "scan_alt": ("Scan %d min alt", "gelb", "◷"),
    "unter_grenze": ("Unter Preisgrenze", "rot", "−"),
    "reserviert": ("Reserviert", "blau", "⛨"),
    "variante": ("Variante: selbst einstellen", "grau", ""),
    "haendler": ("Zum Händler", "grau", ""),
}

import threading
kopf = threading.local()      # der Server legt hier je Anfrage ab: kopf.status = (farbe, kurz, titel), kopf.lage = sammlerstatus.lage(...)


def zustand(schluessel, wert=None, zusatz=""):
    """Ein Zustand als Marke: Symbol, Wort, Farbe. Das Symbol kommt aus dem Symbolsatz (zustand_<schluessel>, wie GB.Status im
    Spiel); fehlt dessen Bild, steht das Zeichen aus ZUSTAND. zusatz: zum Beispiel die Stueckzahl bei 'Reserviert'."""
    from .. import symbole
    wort, farbe, zeichen = ZUSTAND[schluessel]
    if "%d" in wort:
        wort = wort % (wert or 0)
    vorn = symbole.marke("zustand_" + schluessel, 16, titel=False) or ((zeichen + " ") if zeichen else "")
    return "<span class='zustand %s'>%s%s%s</span>" % (farbe, vorn, e(wort), (" · " + e(zusatz)) if zusatz else "")


def posten_zustand(p, jetzt=None):
    """Der Zustand eines Lagerpostens in der gemeinsamen Sprache."""
    if p.get("markierung") in ("behalten", "reserviert") or (p.get("reserviert") and p.get("raid")):
        if p.get("raid"):
            return zustand("reserviert", zusatz="%d für Raid · %d frei" % (p["raid"], max(0, p.get("gesamt", p["menge"]) - p.get("reserviert", 0))))
        return zustand("reserviert")
    if p.get("reserviert"):
        return zustand("reserviert", zusatz="%d reserviert · %d frei" % (p["reserviert"], p["menge"]))
    a = p.get("aktion")
    if a == "ah":
        return zustand("bereit") if p.get("scan") else zustand("pruefen")
    if a == "ah_pruefen":
        return zustand("pruefen")
    if a == "halten":
        return zustand("unter_grenze")
    if a == "haendler":
        return zustand("haendler")
    return ""


def kacheln(liste):
    """Eine Reihe Kennzahlen. Je Eintrag (Titel, Wert als HTML, Hinweis), (Titel, Wert, Hinweis, Farbe) oder
    (Titel, Wert, Hinweis, Farbe, Symbol): Symbol ist ein Begriff des Symbolsatzes ('bereich_versorgung'), es steht vor dem Titel
    wie im Spiel (GB.BaueKachelReihe, Feld symbol). Im HTML steht es am Ende der Kachel (Klasse ms) und wird per CSS links vor den
    Titel gesetzt: so bleibt <b>Titel</b><span>Wert</span> unveraendert (Tests und Auswertungen lesen genau diese Folge)."""
    from .. import symbole
    t = []
    for k in liste:
        farbe = k[3] if len(k) > 3 and k[3] else ""
        sym = symbole.marke(k[4], 16, titel=False) if len(k) > 4 and k[4] else ""
        klasse = (farbe + " ms").strip() if sym else farbe
        t.append("<div class='kachel %s'><b>%s</b><span>%s</span><small>%s</small>%s</div>" % (klasse, e(k[0]), k[1], e(k[2]), sym))
    return "<div class='kacheln'>%s</div>" % "".join(t)


def icon(konfig, textur, qualitaet, name, klein=False):
    """Das Bild eines Items aus daten/icons, sonst ein Platzhalter mit Anfangsbuchstaben. Der Rand traegt die Qualitaetsfarbe."""
    klasse = "icon r%d%s" % (qualitaet if isinstance(qualitaet, int) and 0 <= qualitaet <= 5 else 1, " klein" if klein else "")
    if textur and konfig is not None and (konfig.daten / "icons" / ("%d.png" % textur)).exists():
        return "<img class='%s' src='/icon/%d.png' alt=''>" % (klasse, textur)
    kurz = "".join(w[0] for w in str(name or "?").replace(":", " ").split()[:2]).upper() or "?"
    return "<div class='%s' title='kein Bild'>%s</div>" % (klasse, e(kurz))


def rahmen(titel, inhalt, neu_laden=60, nav=None, gross=False):
    """Seitengeruest: Hauptleiste mit den Bereichen (BEREICHE), darunter die Unterseiten des aktiven Bereichs, rechts der Stand
    der Preise mit Ampelpunkt und "System". Am Ende das eine Skript (SKRIPT). gross bleibt nur fuer alte Aufrufer und wirkt nicht
    mehr (Dichte "normal", Robs Entscheidung 30.11.2026)."""
    from . import bausteine
    meta = '<meta http-equiv="refresh" content="%d">' % neu_laden if neu_laden else ""
    nav = ALT_NAV.get(nav, nav)
    aktiv = next((b for b in BEREICHE if any(k == nav for k, _, _ in b[2])), None) if nav else None
    status = getattr(kopf, "status", None)
    # Punkt im Kopf (S1): Farbe und Satz wie der Sammler-Block der Uebersicht (sammlerstatus.lage), sichtbar das Alter der Preise
    punkt = ('<a class="stand" href="/status" title="%s">%s<i class="punkt %s"></i></a>' % (
        e(status[2] if len(status) > 2 else "Zustand des Sammlers"), e(status[1]), status[0])) if status else ""
    system = next(b for b in BEREICHE if b[0] == "system")
    haupt = [b for b in BEREICHE if b is not system]
    leiste = '<div class="bereiche">%s%s<a class="system%s" href="%s">%s</a></div>' % (
        "".join('<a class="%s" href="%s">%s</a>' % ("an" if b is aktiv else "", b[2][0][1], e(b[1])) for b in haupt), punkt,
        " an" if aktiv is system else "", system[2][0][1], e(system[1]))
    unter = ""
    if aktiv and len(aktiv[2]) > 1:
        unter = '<div class="unterleiste">%s</div>' % "".join('<a class="%s" href="%s">%s</a>' % ("an" if k == nav else "", h, e(n)) for k, h, n in aktiv[2])
    netz = getattr(kopf, "netz", False)
    fuss = "Handelsassistent %s · zeigt nur an, kauft nichts · %s%s" % (
        e(VERSION), "liest öffentliche Marktdaten" if netz else "keine Verbindung ins Internet",
        bausteine.info("Verkaufen und Verarbeiten aus dem Lager. Kaufzeilen nur für den eigenen Vorrat; das Programm kauft nichts, %s, nichts wird ans Spiel gesendet." % (
            "Schalter 2 ist an: lesende Abrufe öffentlicher Marktdaten bei Forever AH, nichts Eigenes geht hinaus" if netz else "keine Verbindung ins Internet")))
    return ("<!doctype html><html lang=\"de\"><head><meta charset=\"utf-8\">%s<title>%s</title>"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><style>%s</style></head><body><main><nav>%s%s</nav>%s"
            "<footer>%s</footer></main>%s</body></html>") % (meta, e(titel), STIL, leiste, unter, inhalt, fuss, SKRIPT_TAG)


AUSGEBLENDET_TEXT = "Ausgeblendet, weil du GROB nur für Ordnung nutzt"


def ausgeblendet_hinweis():
    """Der kurze Hinweis oben auf einem Teil, den die Wahl "nur Ordnung" ausblendet, aber dessen Adresse direkt aufgerufen wurde
    (begruessung.zeigt). Die Seite zeigt den Teil trotzdem; der Link fuehrt zur Wahl auf der Seite Einrichtung."""
    return "<p class='hinweis ausgeblendet'>%s – <a href='/einrichtung#zweck'>ändern unter Einrichtung</a></p>" % e(AUSGEBLENDET_TEXT)


def ohne_skript(html):
    """Die Seite ohne das Skript des Rahmens (fuer Tests: Jede Seite muss ohne Skript vollstaendig lesbar sein)."""
    return html.replace(SKRIPT_TAG, "")


# Bausteine aus bausteine.py auch unter seiten.<name> (PEP 562; so gibt es keinen Kreisimport beim Laden).
_BAUSTEINE = ("Html", "html", "ARTEN", "spalte", "zeile", "tabelle", "item", "info", "detail", "balken", "reiter", "filterleiste", "leer", "beleg", "beruf",
              "BELEGE", "kuerze", "datenstand", "verweis", "seite_muster", "symbol", "wort")


def __getattr__(name):
    if name in _BAUSTEINE:
        from . import bausteine
        return getattr(bausteine, name)
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


TAG_NAME = {
    "AUCTIONDB_NON_COMMODITY_DATA": "Mindestpreis, Auktionszahl, aktueller Wert",
    "AUCTIONDB_NON_COMMODITY_SCAN_STAT": "Marktwert (14 Tage)",
    "AUCTIONDB_NON_COMMODITY_HISTORICAL": "Historischer Wert (60 Tage)",
    "AUCTIONDB_REGION_STAT": "Regionaler Marktwert",
    "AUCTIONDB_REGION_HISTORICAL": "Regionaler historischer Wert",
    "AUCTIONDB_REGION_SALE": "Regionale Verkäufe und Verkaufsquote",
    "AUCTIONDB_COMMODITY_HISTORICAL": "Historischer Wert für Stapelware (bisher immer leer)",
}
LAGE_TEXT = {
    "angeboten": '<span class="t-gruen">angeboten</span>',
    "verschwunden": '<span class="t-gelb">verschwunden</span>',
    "nie gesehen": '<span class="leise">nie gesehen</span>',
    "kein Stand": '<span class="leise">kein Stand</span>',
}
ART_NAME = {("verkauf", "Auction"): "Verkäufe am Auktionshaus (netto, nach Provision)", ("verkauf", "Vendor"): "Verkäufe an Händler",
            ("kauf", "Auction"): "Käufe am Auktionshaus", ("kauf", "Vendor"): "Käufe bei Händlern",
            ("verkauf", "COD"): "Verkäufe per Nachnahme", ("kauf", "COD"): "Käufe per Nachnahme",
            ("verkauf", "Trade"): "Verkäufe im Handelsfenster", ("kauf", "Trade"): "Käufe im Handelsfenster",
            ("abgelaufen", "Auction"): "Abgelaufene Auktionen", ("abgebrochen", "Auction"): "Abgebrochene Auktionen"}


def _qualitaeten(con, schluessel):
    if not schluessel:
        return {}
    aus = {}
    for z in con.execute("SELECT s.schluessel, i.quality FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel IN (%s)"
                         % ",".join("?" * len(schluessel)), list(schluessel)):
        aus[z[0]] = z[1]
    return aus


# ---------------------------------------------------------------------------
# Was ist neu (S6): Klick auf die Version oben auf der Uebersicht
# ---------------------------------------------------------------------------

def seite_aenderungen(con, konfig, jetzt):
    """Die letzten Fassungen in einfacher Sprache (handel\aenderungen.py), dazu Programm- und Addon-Version und ob das Addon im
    Spielordner zum Projekt passt."""
    from .. import aenderungen, kopfdaten
    v = kopfdaten.versionen(konfig)
    t = ["<h1>Was ist neu</h1>"]
    teile = ["Programm <b>%s</b>" % e(v["programm"]), "Addon <b>%s</b>" % e(v["addon"] or "–")]
    if v["installiert"]:
        teile.append("im Spielordner <b>%s</b>" % e(v["installiert"]))
    t.append("<p class='leise'>%s</p>" % " · ".join(teile))
    if not v["passt"]:
        t.append("<p class='banner'>%s</p>" % e(_addon_hinweis(v)))
    for x in aenderungen.letzte():
        titel = ("Addon %s" % x["fassung"]) if x["fassung"] else "Neu, noch ohne Nummer"
        t.append("<section class='aenderung'><h2>%s <span class='leise klein'>%s</span></h2><ul>%s</ul></section>" % (
            e(titel), e(x["datum"]), "".join("<li>%s</li>" % e(p) for p in x["punkte"])))
    t.append("<p><a href='/'>← zurück zur Übersicht</a></p>")
    return rahmen("Was ist neu", "".join(t), neu_laden=0, nav="jetzt")


def _addon_hinweis(v):
    """Satz, wenn das Addon im Spielordner nicht die Fassung des Projekts ist (S6)."""
    return "Addon im Spielordner ist %s, neu ist %s – installieren" % (v["installiert"], v["addon"])
