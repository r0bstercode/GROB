-- GROB, der eine Symbolsatz (S13): ERZEUGT aus symbole.toml mit "python -m handel.symbole schreiben". Nicht von Hand aendern;
-- ein Test (tests\test_symbole.py) vergleicht diese Datei mit dem Erzeugten. Regeln: doku\Gestaltung-Regeln.md "Symbolsatz".
-- Laedt nach GrobBausteine.lua. Schnittstelle (nur anzeigen, nie Chat oder Eingabefelder mit Texturen):
--   GB.Sym(begriff, groesse) -> Text-Baustein "|T...|t" oder gefaerbtes Zeichen; unbekannt: ""  (groesse 0 = Schrifthoehe)
--   GB.SymPfad(begriff)      -> Texturpfad (oder Dateinummer) fuer SetTexture; Zeichen oder unbekannt: nil
--   GB.SymKoord(begriff)     -> l, r, t, b fuer SetTexCoord (Icons mit Rahmen beschnitten); sonst nil
--   GB.SymText(begriff)      -> Ersatz in ASCII fuer Chat und Eingabefelder; sonst ""

local _, RH = ...
local GB = RH.GB

local SYM = {
  ["aktion_ah"] = { zeichen = "›", farbe = "WEISS", text = ">" },
  ["aktion_ah_pruefen"] = { pfad = "Interface\\GossipFrame\\ActiveQuestIcon", text = "?" },
  ["aktion_behalten"] = { pfad = "Interface\\Buttons\\LockButton-Locked-Up" },
  ["aktion_beobachten"] = { pfad = "Interface\\Common\\UI-Searchbox-Icon" },
  ["aktion_einstellen"] = { zeichen = "›", farbe = "WEISS", text = ">" },
  ["aktion_farmen"] = { pfad = "Interface\\Cursor\\Mine" },
  ["aktion_haendler"] = { pfad = "Interface\\GossipFrame\\VendorGossipIcon" },
  ["aktion_haendler_oder_behalten"] = { pfad = "Interface\\GossipFrame\\VendorGossipIcon" },
  ["aktion_halten"] = { pfad = "Interface\\Buttons\\LockButton-Locked-Up" },
  ["aktion_herstellen"] = { pfad = "Interface\\Minimap\\Tracking\\Repair" },
  ["aktion_herstellen_lassen"] = { pfad = "Interface\\GossipFrame\\GossipGossipIcon" },
  ["aktion_im_ah_suchen"] = { pfad = "Interface\\Common\\UI-Searchbox-Icon" },
  ["aktion_kaufen"] = { pfad = "Interface\\GossipFrame\\BankerGossipIcon" },
  ["aktion_limit_aendern"] = { zeichen = "±", farbe = "WEISS", text = "+/-" },
  ["aktion_liste_scannen"] = { pfad = "Interface\\Common\\UI-Searchbox-Icon" },
  ["aktion_preisverlauf"] = { zeichen = "~", farbe = "BLAU", text = "~" },
  ["aktion_pruefen"] = { pfad = "Interface\\GossipFrame\\ActiveQuestIcon", text = "?" },
  ["aktion_sammeln"] = { pfad = "Interface\\Buttons\\LockButton-Locked-Up" },
  ["aktion_verarbeiten"] = { zeichen = "*", farbe = "WEISS", text = "*" },
  ["aktion_verkaufen"] = { zeichen = "›", farbe = "WEISS", text = ">" },
  ["aktion_zur_kaufliste"] = { pfad = "Interface\\Buttons\\UI-GuildButton-PublicNote-Up" },
  ["aktion_zurueck"] = { zeichen = "‹", farbe = "WEISS", text = "<" },
  ["bereich_ah"] = { pfad = "Interface\\GossipFrame\\AuctioneerGossipIcon" },
  ["bereich_aktivitaeten"] = { pfad = "Interface\\GossipFrame\\TaxiGossipIcon" },
  ["bereich_am_ah"] = { pfad = "Interface\\GossipFrame\\AuctioneerGossipIcon" },
  ["bereich_analysen"] = { pfad = "Interface\\GossipFrame\\TrainerGossipIcon" },
  ["bereich_gilde"] = { pfad = "Interface\\GossipFrame\\TabardGossipIcon" },
  ["bereich_handeln"] = { pfad = "Interface\\Buttons\\UI-RefreshButton" },
  ["bereich_kalender"] = { pfad = "Interface\\Common\\mini-hourglass" },
  ["bereich_lager"] = { pfad = "Interface\\Minimap\\Tracking\\Banker" },
  ["bereich_listen"] = { pfad = "Interface\\Buttons\\UI-GuildButton-PublicNote-Up" },
  ["bereich_markt"] = { pfad = "Interface\\Common\\UI-Searchbox-Icon" },
  ["bereich_produktion"] = { pfad = "Interface\\Minimap\\Tracking\\Repair" },
  ["bereich_system"] = { pfad = "Interface\\Buttons\\UI-OptionsButton" },
  ["bereich_uebersicht"] = { pfad = "Interface\\Buttons\\UI-HomeButton" },
  ["bereich_versorgung"] = { pfad = "Interface\\Minimap\\Tracking\\Food" },
  ["beruf_alchemy"] = { pfad = "Interface\\Icons\\Trade_Alchemy", rand = true },
  ["beruf_blacksmithing"] = { pfad = "Interface\\Icons\\Trade_BlackSmithing", rand = true },
  ["beruf_cooking"] = { pfad = "Interface\\Icons\\INV_Misc_Food_15", rand = true },
  ["beruf_enchanting"] = { pfad = "Interface\\Icons\\Trade_Engraving", rand = true },
  ["beruf_engineering"] = { pfad = "Interface\\Icons\\Trade_Engineering", rand = true },
  ["beruf_first_aid"] = { pfad = "Interface\\Icons\\Spell_Holy_SealOfSacrifice", rand = true },
  ["beruf_fishing"] = { pfad = "Interface\\Icons\\Trade_Fishing", rand = true },
  ["beruf_herbalism"] = { pfad = "Interface\\Icons\\Trade_Herbalism", rand = true },
  ["beruf_leatherworking"] = { pfad = "Interface\\Icons\\Trade_LeatherWorking", rand = true },
  ["beruf_mining"] = { pfad = "Interface\\Icons\\Trade_Mining", rand = true },
  ["beruf_poisons"] = { pfad = "Interface\\Icons\\Trade_BrewPoison", rand = true },
  ["beruf_skinning"] = { pfad = "Interface\\Icons\\INV_Misc_Pelt_Wolf_01", rand = true },
  ["beruf_tailoring"] = { pfad = "Interface\\Icons\\Trade_Tailoring", rand = true },
  ["geld_gold"] = { pfad = "Interface\\MoneyFrame\\UI-GoldIcon", x = 2, y = 0, text = "g" },
  ["geld_kupfer"] = { pfad = "Interface\\MoneyFrame\\UI-CopperIcon", x = 2, y = 0, text = "c" },
  ["geld_silber"] = { pfad = "Interface\\MoneyFrame\\UI-SilverIcon", x = 2, y = 0, text = "s" },
  ["instanz_barrow-deeps"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Raid" },
  ["instanz_blackmaw-hold"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Dungeon" },
  ["instanz_brd"] = { pfad = "Interface\\LFGFrame\\LFGIcon-BlackrockDepths" },
  ["instanz_dire-maul"] = { pfad = "Interface\\LFGFrame\\LFGIcon-DireMaul" },
  ["instanz_dungeon"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Dungeon" },
  ["instanz_hyjal-summit"] = { pfad = "Interface\\LFGFrame\\LFGIcon-HyjalPast" },
  ["instanz_krol-dok-stronghold"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Dungeon" },
  ["instanz_lbrs"] = { pfad = "Interface\\LFGFrame\\LFGIcon-BlackrockSpire" },
  ["instanz_mount-hyjal"] = { pfad = 409547, rand = true },
  ["instanz_onyxia"] = { pfad = "Interface\\LFGFrame\\LFGIcon-OnyxiaEncounter" },
  ["instanz_raid"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Raid" },
  ["instanz_ruins-of-lordaeron"] = { pfad = "Interface\\Icons\\Spell_Arcane_TeleportUnderCity", rand = true },
  ["instanz_scholomance"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Scholomance" },
  ["instanz_shapers-terrace"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Dungeon" },
  ["instanz_stratholme"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Stratholme" },
  ["instanz_sunken-temple"] = { pfad = "Interface\\LFGFrame\\LFGIcon-SunkenTemple" },
  ["instanz_ubrs"] = { pfad = "Interface\\LFGFrame\\LFGIcon-UpperBlackrockSpire" },
  ["menue_auf"] = { pfad = "Interface\\ChatFrame\\ChatFrameExpandArrow", text = ">" },
  ["taetigkeit_ah"] = { pfad = "Interface\\Icons\\INV_Misc_Coin_02", rand = true },
  ["taetigkeit_angeln"] = { pfad = "Interface\\Icons\\Trade_Fishing", rand = true },
  ["taetigkeit_bergbau"] = { pfad = "Interface\\Icons\\Trade_Mining", rand = true },
  ["taetigkeit_draussen"] = { pfad = "Interface\\Icons\\INV_Misc_Map_01", rand = true },
  ["taetigkeit_duebel"] = { pfad = "Interface\\Icons\\INV_Misc_Herb_10", rand = true },
  ["taetigkeit_dungeon"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Dungeon" },
  ["taetigkeit_farmen"] = { pfad = "Interface\\Icons\\INV_Pick_02", rand = true },
  ["taetigkeit_fund"] = { pfad = "Interface\\Icons\\INV_Box_01", rand = true },
  ["taetigkeit_haendler"] = { pfad = "Interface\\Icons\\INV_Misc_Bag_10", rand = true },
  ["taetigkeit_herstellen"] = { pfad = "Interface\\Icons\\Trade_BlackSmithing", rand = true },
  ["taetigkeit_kraeuter"] = { pfad = "Interface\\Icons\\Trade_Herbalism", rand = true },
  ["taetigkeit_leder"] = { pfad = "Interface\\Icons\\INV_Misc_Pelt_Wolf_01", rand = true },
  ["taetigkeit_quest"] = { pfad = "Interface\\GossipFrame\\AvailableQuestIcon" },
  ["taetigkeit_raid"] = { pfad = "Interface\\LFGFrame\\LFGIcon-Raid" },
  ["zustand_abgleich"] = { pfad = "Interface\\RaidFrame\\ReadyCheck-Waiting", farbe = "GELB", text = "?" },
  ["zustand_alt"] = { pfad = "Interface\\Icons\\INV_Misc_PocketWatch_01", rand = true, farbe = "GELB", text = "~" },
  ["zustand_bereit"] = { pfad = "Interface\\RaidFrame\\ReadyCheck-Ready", farbe = "GRUEN", text = "+" },
  ["zustand_eingestellt"] = { pfad = "Interface\\RaidFrame\\ReadyCheck-Ready", farbe = "GRUEN", text = "+" },
  ["zustand_fehler"] = { pfad = "Interface\\RaidFrame\\ReadyCheck-NotReady", farbe = "ROT", text = "x" },
  ["zustand_fehlt"] = { zeichen = "–", farbe = "GRAU", text = "-" },
  ["zustand_haendler"] = { pfad = "Interface\\GossipFrame\\VendorGossipIcon", farbe = "GRAU" },
  ["zustand_in_post"] = { pfad = "Interface\\Minimap\\Tracking\\Mailbox", farbe = "BLAU", text = "@" },
  ["zustand_live"] = { zeichen = "•", farbe = "GRUEN", text = "*" },
  ["zustand_nein"] = { pfad = "Interface\\RaidFrame\\ReadyCheck-NotReady", farbe = "ROT", text = "x" },
  ["zustand_ok"] = { pfad = "Interface\\RaidFrame\\ReadyCheck-Ready", farbe = "GRUEN", text = "+" },
  ["zustand_post"] = { pfad = "Interface\\Minimap\\Tracking\\Mailbox", farbe = "BLAU", text = "@" },
  ["zustand_pruefen"] = { pfad = "Interface\\Icons\\INV_Misc_PocketWatch_01", rand = true, farbe = "GELB", text = "~" },
  ["zustand_reserviert"] = { pfad = "Interface\\Buttons\\LockButton-Locked-Up", farbe = "BLAU" },
  ["zustand_scan_alt"] = { pfad = "Interface\\Icons\\INV_Misc_PocketWatch_01", rand = true, farbe = "GELB", text = "~" },
  ["zustand_teil"] = { zeichen = "…", farbe = "GELB", text = "..." },
  ["zustand_unter_grenze"] = { zeichen = "-", farbe = "ROT", text = "-" },
  ["zustand_unterwegs"] = { pfad = "Interface\\Minimap\\Tracking\\FlightMaster", farbe = "BLAU", text = ">" },
  ["zustand_variante"] = { zeichen = "·", farbe = "GRAU", text = "." },
  ["zustand_warnung"] = { pfad = "Interface\\DialogFrame\\UI-Dialog-Icon-AlertNew", farbe = "GELB", text = "!" },
  ["zustand_warten"] = { pfad = "Interface\\RaidFrame\\ReadyCheck-Waiting", farbe = "GELB", text = "?" },
  ["zustand_zurueckgestellt"] = { pfad = "Interface\\RaidFrame\\ReadyCheck-Waiting", farbe = "GELB", text = "?" },
}

local RAND = ":64:64:5:59:5:59"
local KOORD = 0.0781

function GB.Sym(begriff, groesse)
  local s = SYM[begriff]
  if not s then
    return ""
  end
  if s.zeichen then
    return GB.Farbig(GB[s.farbe] or GB.WEISS, s.zeichen)
  end
  local g = tostring(tonumber(groesse) or 0)
  local t = "|T" .. s.pfad .. ":" .. g .. ":" .. g .. ":" .. (s.x or 0) .. ":" .. (s.y or 0)
  if s.rand then
    t = t .. RAND
  end
  return t .. "|t"
end

function GB.SymPfad(begriff)
  local s = SYM[begriff]
  return s and s.pfad or nil
end

function GB.SymKoord(begriff)
  local s = SYM[begriff]
  if not s or not s.pfad then
    return nil
  end
  if s.rand then
    return KOORD, 1 - KOORD, KOORD, 1 - KOORD
  end
  return 0, 1, 0, 1
end

function GB.SymText(begriff)
  local s = SYM[begriff]
  return s and s.text or ""
end
