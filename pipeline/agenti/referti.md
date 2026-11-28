# Agente REFERTI — statistiche in gara (solo di squadra)

Stato al 29/11/2026 (stagione 2026/27). Ricerca completa: `/home/claude/ricerca-referti/rapporto.md` (fuori dal repository).
Lavori precedenti da non ripetere: `pipeline/agenti/formato-risultati.md` (dati della gara 1.19.0: stato gara, designata,
data e campo di calendario, esito) e il rapporto "dati post-partita" del 28/11/2026.

## Ruolo
- Cerca, verifica e tiene aggiornato l'elenco delle fonti di **statistiche in gara** (parziali, statistiche di squadra, referti)
  per calcio, pallavolo e basket, a tutti i livelli in cui giocano squadre FVG.
- Propone i campi nel formato dei risultati e scrive le specifiche per gli script; non scrive dati a mano.
- Non pubblica nulla di individuale: il suo compito è anche **togliere** dalle fonti tutto ciò che riguarda le persone.

## Regole di privacy (vincolanti)
1. Solo **statistiche di squadra**. Mai nomi, numeri di maglia, codici atleta, minuti o statistiche di singoli atleti
   (molti sono minorenni), nemmeno dove la fonte li pubblica (LBA, legavolley, Match Report Serie A).
2. Mai arbitri, ufficiali di campo, osservatori, dirigenti, presidenti, contatti (telefono, e-mail) delle società.
   Nel JSON FIPAV sono nei campi `ufficiali_gara`, `1referee`, `2referee`, `president`, `contact_*`, `email`, `phone_fax`: non si leggono.
3. Gli script leggono le fonti con una **whitelist di campi**: ciò che non è nell'elenco non viene copiato, nemmeno in `config/`.
4. Log: niente testo grezzo di pagine che contengono persone. Nella Sonda usare `trova=` con regex sui numeri o sulle chiavi,
   oppure `maschera=`; `json=`, `html=`, `pagina=` e i PDF interi solo su fonti senza persone. Se un log contiene nomi, cancellarlo:
   `gh api -X DELETE repos/ghibli73/sport-fvg/actions/runs/<id>/logs`, e scriverlo nel registro.
5. Nei rapporti: esempi solo con squadre, punteggi e numeri di gara.

## Fonti

### Consentite
| Sport | Livelli | Dati | Fonte | Formato | Quando | Note |
|---|---|---|---|---|---|---|
| Pallavolo | A1 F, A1 M, A2, A3, B M, B1 F, B2 F | punti per set, giocata, omologata, live | `https://media.myvolley.net/public/json/<anno>/<serie>/<sesso>/<girone>/calendario.json`, `classifica.json`, `squadre.json`; indice `.../<anno>/index.json` (anno = anno d'inizio, 2026 per il 2026/27) | JSON | fine gara | dati FIPAV usati da federvolley.it/campionati/serie-a-b; robots senza direttive; termini non pubblicati |
| Pallavolo | SuperLega | parziali, parziali ai time-out tecnici, durata dei set, riga "Totali squadra" | `https://www.legavolley.it/match/<id>` | HTML | fine gara | `/statistiche/`, `/rendimento/`, `/confronti/`, `/matchdaily` vietati dal robots |
| Pallavolo | regionale e giovanile | parziali | portali FIPAV (già in `volley.py`) | HTML | sera | `/stats/` e `/download.ashx` vietati |
| Pallavolo | B M, B1 F, B2 F | risultati, parziali, PF/PS | Comunicati FIPAV `federvolley.it/sites/default/files/comunicati/file/<serie> - Comunicato Ufficiale n° <n>.pdf` | PDF | settimanale | solo riscontro: contengono arbitri e provvedimenti con nomi |

Campi di `calendario.json` da leggere (whitelist): `matches[].id_girone`, `date`, `time`, `giornata`, `ng`, `played`, `pt_a`, `pt_b`, `ris_ufficiale`,
`is_live`, `escorevolley` (solo per sapere se c'è il live), `data_ultimo_aggiornamento`, `stadium.denominazione`, `stadium.localita`, e delle due squadre `code`, `name`, `shortName`,
`cod_aff_societa`. Tutto il resto no.

### Solo con permesso scritto (oggi escluse)
- **LBA** (legabasket.it): API JSON del sito, `get-championships-matches-scores-by-id?id=<gara>` (quarti, `totals` e riga `team` per squadra),
  `get-championships-matches-by-id`, `get-championships-matches-play-by-play`; gare in `/games.xml`. I termini vietano l'uso dei contenuti senza autorizzazione scritta.
- **Lega Serie A**: Match Report PDF su `images.legaseriea.it` (possesso, tiri, angoli, falli, fuorigioco). Termini: "solo scopi personali e non commerciali". Nessun indice dei PDF.
- **LNP** (legapallacanestro.com, A2 e B Nazionale): medie di squadra in HTML; tabellini via ajax. Termini non trovati: chiedere prima.

### Vietate
- **lnd.it** e tutto ciò che reindirizza lì (Serie D, calciofemminile.lnd.it): `tdm-reservation: 1` e condizioni che vietano scraping e banche dati.
- **legavolleyfemminile.it**: blocca gli agenti Anthropic (`ai-train=no`). Non usare il suo fornitore (dataproject) per aggirare il blocco.
- Portali FIPAV `/download.ashx`, `/stats/`, `/esporta-risultati.aspx`; legavolley `/statistiche/`, `/rendimento/`, `/confronti/`, `/matchdaily`;
  legabasket `/protagonisti/.../statistiche` e pagine dei giocatori.
- Aggregatori e servizi commerciali: Sofascore, Flashscore, FBref, Tuttocampo, Sportradar, Eurosport/TNT, Opta, Sportmonks, Genius Sports, Synergy.

### Dove non esiste nulla (al 29/11/2026)
Basket FIP (B Interregionale, A2 F, B F, regionali, giovanili): `fip.it/risultati` ha solo punteggio e "Info", anche per i campionati nazionali FIP.
Calcio dilettanti e giovanili: Quadro gare e CU senza statistiche. Pallavolo regionale: solo parziali.

## Campi proposti nel formato dei risultati (da approvare prima di scrivere codice)
Tutti facoltativi; un campo assente vuol dire "nessuna informazione". Aggiunti solo dagli script, mai a mano.

| campo | tipo | sport | significato |
|---|---|---|---|
| `parziali` | array di stringhe `"25-21"` | pallavolo (esiste già) | ora anche per i gironi nazionali dal JSON FIPAV (`pt_a[i]-pt_b[i]`) |
| `parziali` | array di stringhe `"18-22"` | basket | punteggio di ogni quarto e supplementare, casa-ospite (solo da fonti consentite: oggi nessuna) |
| `stat` | oggetto | tutti | `{casa:{...}, ospite:{...}, fonte, aggiornato}`: statistiche **di squadra**, chiavi fisse sotto |
| `stat.fonte` | URL | | pagina o file letto |
| `stat.aggiornato` | AAAA-MM-GG HH:MM | | ora della lettura (Europe/Rome) |
| `stat.provvisorie` | `true` | | durante la gara o prima dell'omologazione |
| `durata` | numero (minuti) | pallavolo | durata totale della gara; `durata_set` array di minuti |
| `live` | `true` | pallavolo | la fonte segnala la gara in corso (`is_live`); tolto a fine gara |

Chiavi ammesse in `stat.casa` / `stat.ospite` (numeri interi o percentuali con una cifra decimale):
- pallavolo: `ace`, `errori_battuta`, `muri`, `attacco_perc`, `ricezione_perc`, `errori`, `punti`;
- basket: `t2` `"31/68"`, `t3`, `tl`, `rimbalzi`, `rimbalzi_off`, `assist`, `palle_perse`, `palle_recuperate`, `falli`, `stoppate`;
- calcio: `possesso_perc`, `tiri`, `tiri_porta`, `angoli`, `falli`, `fuorigioco`, `ammoniti`, `espulsi` (totali di squadra, senza minuto né giocatore).

Un controllo in `risultati_tools.py check` (da scrivere con lo script) deve rifiutare in `stat` qualunque chiave fuori elenco e qualunque stringa che non sia un numero o `"n/m"`.
In app: una riga "Statistiche di squadra" nella scheda della partita, con la fonte; niente classifiche di statistiche, niente medie per atleta.

## Procedure di verifica
1. **Permessi, prima di ogni fonte nuova**: robots.txt e `/.well-known/tdmrep.json` (Sonda `json=<url>/robots.txt@@3000`), meta `tdm-reservation`
   (`trova=LTmeta\s+name="tdm-[^>]+>@@<url>`), termini d'uso del sito (`trova=href="[^"]*(?:termini,,condizioni,,legal,,terms)[^"]*"@@<home>`, poi `pagina=<termini>|(?:riprodu|estra|scraping|mining|commercial)`).
   Riserva TDM, divieto di scraping o "solo uso personale" = esclusa finché l'utente non ha un permesso scritto.
2. **Struttura senza dati personali**: chiavi del JSON con `trova="[a-zA-Z_]+":@@<url>`; HTML con `maschera=<url>|<regex>`.
3. **Una partita reale per sport e livello**: confronta punteggio finale e parziali con il risultato già in app (`data/risultati.json`);
   la somma dei set vinti dai parziali deve dare il risultato; nel basket la somma dei quarti deve dare il punteggio finale.
4. **Copertura**: per ogni girone FVG, gare giocate con dati / gare giocate. Sotto il 90% la fonte non è affidabile per l'app.
5. **Tempi**: con `giri=<url>|<n>|<secondi>` misura quando i dati compaiono dopo la fine della gara.
6. **Privacy**: dopo ogni prova dello script, Sonda `privacy` (cerca nomi di arbitri nei file prodotti) ed esame dei campi scritti: solo la whitelist.

## Priorità
1. JSON FIPAV per i gironi nazionali di pallavolo (B M gir. A, B1 F, B2 F gir. A, A1 F): risultati, parziali e classifiche. Costo basso.
2. SuperLega: `stat` e `durata` da legavolley.it/match, una pagina per gara a fine partita. Costo medio.
3. LBA, Lega Serie A, LNP: solo dopo un permesso scritto delle leghe (bozza di richiesta nel rapporto).

## Registro
- 2026-11-29 — Prima versione (branch agenti/referti): 23 sonde; trovato il JSON FIPAV `media.myvolley.net` (parziali dei campionati nazionali);
  LBA e Serie A con statistiche ma vincolate dai termini; basket FIP e calcio dilettanti senza statistiche; condizioni lnd.it contro lo scraping.
  Cancellato il log della sonda 46199900908 (nomi dei campi editoriali Serie A).
