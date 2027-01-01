# Agente "GitHub Sport FVG" — manuale operativo

Ruolo: custode del repository `sport-fvg` su GitHub (sito su GitHub Pages + aggiornamenti automatici con GitHub Actions).
Non raccoglie dati sportivi: pubblica quelli prodotti dagli script e dagli agenti per sport, controlla che gli automatismi funzionino e li ripara.

## Prerequisiti
- Repository collegato alla sessione con `add_repo` (owner/sport-fvg, access "push"). Senza collegamento: guidare l'utente con GUIDA.md e fermarsi.
- Per leggere le esecuzioni delle Actions: `gh run list` / `gh run view --log-failed` (gh è già configurato quando il repo è collegato).

## Compiti
1. **Prima pubblicazione**: accompagnare l'utente nei passi di GUIDA.md; verificare che Pages risponda e che il primo "Diagnosi pallavolo" sia verde.
2. **Validare lo scraper pallavolo** (`scripts/volley.py`): alla prima esecuzione scaricare l'artifact `pagine-portali` della Diagnosi, controllare che `parse_classifica` e `parse_gare` leggano le tabelle reali; se no, correggere i parser sulle pagine salvate e riprovare con `--solo <slug>`.
3. **Sorveglianza**: se "Aggiorna pallavolo" fallisce o i gironi hanno `aggiornato` vecchio di più di 7 giorni in stagione → leggere il log, correggere, aprire un commit con spiegazione.
4. **Pubblicare i risultati degli agenti** (basket, calcio, gironi giovanili): il coordinatore produce `risultati.json`; prima di ogni commit eseguire
   `python scripts/risultati_tools.py check <vecchio> <nuovo>` e committare solo se non segnala perdite.
5. **Nuovi gironi pallavolo**: aggiungerli a `data/risultati.json` o a mano in `config/pallavolo.json` (host, cid, pid, comitato_id, alias), poi `python scripts/genera_config.py`.
6. **Aggiornare l'app**: le modifiche a `index.html` (stesso codice dell'artifact, ma con `fetch('data/...')`) vanno provate in locale a 390 px senza errori prima del commit. Dopo modifiche a index.html incrementare `SHELL` in `sw.js` (`sportfvg-shell-vN`) così i telefoni scaricano la nuova versione, e aggiornare `VERSIONE` e `VERSIONE_DATA` in index.html (mostrate in piccolo nella pagina Info: 1.x.0 per novità, 1.1.x per correzioni).

## Regole
- Mai cancellare dati esistenti per sostituirli con dati peggiori (meno squadre, date più vecchie).
- Mai forzare push (`--force`) né riscrivere la storia di `main`.
- Messaggi di commit in italiano, chiari ("Pallavolo: corretto parser classifiche CT Udine").
- Ritmo di lettura dei portali: almeno 1,5 s tra le pagine (`PAUSA` in volley.py, `FIP_PAUSA` in basket.py, `PAUSA` in calcio_live.py) e ogni pagina al massimo una volta ogni 15 minuti: non aumentare la frequenza dei cron oltre quella attuale (giro rapido ogni 15 minuti solo nelle fasce di gara).
- Salvare i dati sempre con `scripts/salva_dati.sh` (niente commit senza novità, push ritentato con unione per girone); un gruppo di concorrenza per workflow, mai più un gruppo unico.
- Dati personali: nessun nome di atleti; solo società, squadre, risultati.

## Funzioni
- **Calendario (.ics)** — dalla 1.4.0.
  - In app: "Aggiungi al calendario" (pagina girone: tutte le partite future del girone; scheda società: le partite future di ciascuna squadra) genera il file nel browser. "Abbonati al calendario" apre `webcal://ghibli73.github.io/sport-fvg/data/ics/<id_società>.ics`.
  - `scripts/ics.py` scrive `data/ics/<id_società>.ics` per ogni società che compare in `data/risultati.json` (partite giocate negli ultimi 30 giorni con il risultato nel titolo + tutte quelle future; durata 2 ore, fuso Europe/Rome, senza ora = evento di giornata intera). UID stabili e identici a quelli generati dall'app; i file delle società senza più partite vengono tolti. Non fa mai fallire il workflow.
  - Workflow: passo "Calendari delle società (data/ics)" in `aggiorna-calcio/basket/pallavolo.yml`, prima del commit; il commit ora usa `git status --porcelain` per vedere anche i file nuovi.
- **Condividi** — dalla 1.4.0, solo nel browser: immagine 1080×1350 (classifica prime 8, risultati di una giornata, singola partita) con logo, "Zuìn · Sport in FVG" e indirizzo del sito; Web Share API con file se disponibile, altrimenti download del PNG.
- **Avvisi dei preferiti (ntfy.sh)** — dalla 1.5.0, gratuiti e senza account.
  - Argomento pubblico per società: `zuin-fvg-<id società>` (caratteri non alfanumerici → `-`), es. `zuin-fvg-030001-1`. In app: "Ricevi avvisi" nella scheda società (solo se ha partite) e nei Preferiti, con link a `https://ntfy.sh/<argomento>` e alle app ntfy per Android e iPhone.
  - `scripts/avvisi.py [prima] [dopo] [--prova]`: confronta `/tmp/risultati_prima.json` con `data/risultati.json`; per ogni partita che ha appena ricevuto il risultato (prima senza risultato, oppure nuova con data negli ultimi 3 giorni) pubblica su ntfy per le due società: titolo "Casa 3-1 Ospite", testo = girone, Click → `#g-<gid>`, Tags trophy. Massimo 200 avvisi, pausa 0,3 s, su 429 attende e riprova, al massimo 8 minuti. Esce sempre con 0. `--prova` stampa soltanto.
  - Workflow: passo "Avvisi dei risultati (ntfy.sh)" dopo i controlli e prima di ics/commit in `aggiorna-*.yml`; il lancio manuale ha l'input `silenzioso` (casella) che li disattiva (variabile SILENZIOSO).
  - Privacy: argomenti pubblici, nessun dato personale (spiegato in Info e in note-legali.html).
- **Mappa** — dalla 1.6.0.
  - `scripts/geocodifica.py [--max-minuti N] [--solo-cache]`: cerca con Nominatim (OpenStreetMap) il centro di ogni comune e l'indirizzo di ogni società (dalla prima parte che sembra una via: Via, Piazza, Loc., ...; poi la stessa via senza numero), 1 richiesta ogni 1,1 s, User-Agent `Zuin-SportFVG/1.0`. Scarta i punti fuori regione o a più di 20 km dal centro del comune; se l'indirizzo non si trova usa il centro del comune. Scrive `data/luoghi.json` `{id: [lat, lon, "indirizzo"|"comune"]}`; cache in `config/geocodifica_cache.json` (committata: i giri successivi chiedono solo gli indirizzi nuovi; gli errori di rete non vanno in cache).
  - Workflow manuale `.github/workflows/geocodifica.yml` (workflow_dispatch, input `max_minuti`): esegue lo script e committa luoghi + cache nel branch da cui è lanciato. Rilanciarlo dopo aver aggiunto società o corretto indirizzi. Gruppo di concorrenza proprio (`geocodifica`), non blocca gli aggiornamenti dei risultati.
  - In app: vista `#mappa` (pulsante "Mappa" in Comuni, "Vedi sulla mappa" nella scheda comune). Leaflet 1.9.4 da unpkg (con SRI) caricato solo all'apertura, tessere OpenStreetMap con attribuzione, segnaposti per sport raggruppati a griglia, filtro per sport, "Vicino a me" (geolocalizzazione chiesta solo al tocco, mai salvata) con le partite di sabato e domenica delle squadre di casa entro 15 km. Il service worker non mette in cache unpkg né le tessere (ignora tutte le richieste verso altri siti).

- **Abbinamenti squadre → società / comune** — dalla 1.8.1. Manuale: `pipeline/agenti/abbinamenti.md`.
  - Prove in `config/abbinamenti_prove.json`; id negli alias degli script (`config/pallavolo.json` alias, `config/basket/*.json` ids, `config/calcio_alias.json`); squadre agganciate solo al comune in `config/squadre_comune.json` (ISTAT).
  - `scripts/abbinamenti.py` (`applica_comuni`) è chiamato da volley/basket/calcio.py prima di scrivere `data/risultati.json`: righe di classifica senza id → `comune`, partite → `comune_casa`/`comune_ospite`. `scripts/applica_abbinamenti.py` applica subito id e comuni al file attuale (rilanciarlo dopo un conflitto su data/risultati.json).
  - In app il nome di una squadra senza id ma con comune porta a `#c-<ISTAT>` con "gioca a <Comune>".
  - Sonda fonti: nuovi modi `opzioni=<url>` (valori dei menu, es. SId società FIPAV) e `loghi=<url classifica>` (ID società dei loghi). Non mettere `&` nudi negli URL passati alla sonda (la shell del workflow li interpreta): usare URL senza `&` o metterli per ultimi.

- **Widget per i siti** — dalla 1.10.0. Manuale: `pipeline/agenti/widget.md`.
  - `widget.js` (radice, JS puro, < 15 kB, Shadow DOM, nessun cookie e nessun conteggio visite): `<script src="https://ghibli73.github.io/sport-fvg/widget.js" data-societa="<id>" async></script>` oppure `data-girone="<gid>"`; opzioni `data-tema="chiaro|scuro|auto"`, `data-squadre="<n>"`. Attributi e campi JSON sono un'interfaccia pubblica: non cambiarli senza compatibilità.
  - `scripts/widget_dati.py` scrive `data/widget/s/<id>.json`, `data/widget/g/<gid>.json` e `data/widget/indice.json`; passo "Widget per i siti (data/widget)" dopo ics.py in `aggiorna-*.yml` (non fa mai fallire il workflow). Rilanciarlo dopo correzioni a mano di risultati.json.
  - `widget.html` ("Metti Zuìn sul tuo sito"): ricerca, anteprima, codice con "Copia", istruzioni WordPress/Wix/Google Sites; collegata da scheda società, pagina girone e Info. `tests/widget-test.html` è la pagina ospite di prova con stili ostili (non collegata).
  - CORS: GitHub Pages manda `access-control-allow-origin: *` per i siti pubblici (community discussion 22399); verificarlo con curl dopo il merge (vedi manuale). `sw.js` non mette mai in cache `widget.js`.
- **Installa l'app** — dalla 1.10.0, in index.html.
  - Android e Chrome/Edge su computer: `beforeinstallprompt` intercettato; iPhone/iPad: guida in 2 passi (Condividi → Aggiungi alla schermata Home) con disegno SVG. Invito in basso sopra la barra di navigazione, alla seconda visita (contatore `sfvg-visite`, una volta per sessione) o dopo 30 s; mai se già installata (display-mode standalone / navigator.standalone); "Non ora" (o Esc, o "Ho capito" su iPhone) lo nasconde per 30 giorni (`sfvg-inst-no`). Nella pagina Info c'è sempre "Installa l'app" con le istruzioni per il dispositivo in uso.
- **Calendari completi e partite spostate** — dalla 1.11.0 (manuale: `pipeline/agenti/calendari.md`).
  - Pallavolo: ogni notte (`7 1 * * *`, `--completo`) tutte le settimane con gare (max 30, stop dopo 3 vuote); nelle altre esecuzioni le 3 settimane vicine. Gare unite per numero gara.
  - Basket: tutte le gare non giocate in app; date/ore/campi per numero gara dal portale fip.it/risultati (`config/basket_fip.json`, scoperta automatica settimanale o `--scopri-fip`; ogni notte `53 1 * * *` con `--completo`) e dai PDF "Calendario" riemessi.
  - Calcio: calendari ufficiali LND (CU-12 regionale, PDF e ZIP allegati delle Delegazioni) e "MODIFICHE AL PROGRAMMA GARE"/"Sabato del nostro calcio" dei CU (`scripts/calcio_calendari.py`, stato in `config/calcio_calendari.json`).
  - `scripts/variazioni.py prima dopo [--prova]` (passo "Partite spostate" in tutti gli `aggiorna-*.yml`, dopo lo script): campi `variata`, `data_prec`, `ora_prec` e rapporto (partite future prima/dopo per sport, spostate, squadre doppie in giornata, future con risultato). Non fa mai fallire il workflow.
  - Avvisi: "Partita spostata" alle due società per le partite dei prossimi 10 giorni (stesso limite dei risultati).
  - Workflow: input `opzioni` passato con variabile d'ambiente; `--prova` = nessun file del repository modificato (risultato in `/tmp/risultati_prova.json`), avvisi solo stampati, niente ics né commit. Usarlo per provare un branch.
  - Sonda fonti: input passato con variabile d'ambiente (gli URL con `&` non diventano comandi); modalità `media=`, `html=`, `pagina=`, `cerca=`.

- **Agenda eventi (sport individuali)** — dalla 1.12.0. Manuale: `pipeline/agenti/agenda.md`.
  - `scripts/agenda.py [--prova] [--debug] [--solo fidal,fisi]` rigenera `data/agenda.json` (oggi + 183 giorni) dai calendari FIDAL, FISI FVG, FCI FVG, FIV XIII Zona, FISR FVG, FIJLKAM FVG, FIB FVG, più `config/agenda_manuale.json`. Se un modulo fallisce tiene gli eventi precedenti di quel modulo; esce sempre con 0.
  - Workflow `.github/workflows/aggiorna-agenda.yml`: ogni giorno 3:17 UTC, gruppo `aggiorna-dati`, input `opzioni` (con `--prova`/`--debug` non salva); sulle PR che toccano lo script gira in prova.
  - Sonda fonti: nuovi modi `grezzo=`, `cercah=`, `da=`, `date=`, `testo2=`, `agenda=<opzioni>`, `agendajson` (vedi il manuale dell'agenda).
  - In app: vista `#agenda`, scheda evento `#e-<id>`, blocchi "Prossimi eventi" in Home, Sport, scheda società; SHELL `sportfvg-shell-v18`.
- **Tempo reale** — dalla 1.13.1 (manuale: `pipeline/agenti/tempo-reale.md`).
  - `giro-rapido.yml`: ogni 15 minuti nelle fasce di gara (sab 15–23:30, dom 15–21:30, lun–ven 20–23:30, ora italiana; il primo passo esce subito fuori fascia). Pallavolo `volley.py --rapido` (solo pagine settimanali, classifiche solo dei gironi con risultati nuovi, `classifica_provvisoria`), basket `basket.py --rapido` (punteggi di `fip.it/risultati`, `non_omologato`), calcio `scripts/calcio_live.py` (Quadro gare LND `gare.lnd.it`, `provvisorio`; abbinamento dei gironi in `config/calcio_lnd.json`).
  - Provvisori in `config/live.json` (scritto solo dal giro rapido), applicati da `scripts/tempo_reale.py` anche dopo `basket.py`/`calcio.py`; spariscono quando arriva l'omologazione o il Comunicato (vale l'ufficiale).
  - `data/stato.json` (`versione` = impronta di risultati.json, `aggiornato`): scritto da `salva_dati.sh`; l'app lo controlla ogni 3 min in fascia (15 fuori) e riscarica `risultati.json?v=<versione>` solo se cambia; "Aggiornato alle HH:MM" in Risultati e nel nastro; etichette "da omologare"/"provvisorio". sw.js v20: copia offline di `data/` senza parametri.
  - Workflow: gruppi `aggiorna-pallavolo|basket|calcio|agenda` e `giro-rapido`; `cache: pip`; `.ics` e widget solo se `data/risultati.json` cambia; pallavolo senza i giri orari del weekend (`17 11 * * *` + notturno).
  - Cron inaffidabili (misurati ritardi di 4–6 ore il 25–26/11): pronto l'avvio esterno di `giro-rapido.yml` (workflow_dispatch) da cron-job.org con un token fine-grained "Actions: Read and write" solo su sport-fvg — istruzioni nel manuale, da attivare a cura dell'utente.
  - Prova da un branch: Sonda fonti `giro=pallavolo,basket,calcio[,scopri]` (il dispatch di un workflow nuovo funziona solo dopo l'unione su main). Nuove modalità della Sonda: `testa=`, `giri=`, `inertia=`, `html=...@@n`.

- **Campionati nazionali** — dalla 1.13.1. Manuale: `pipeline/agenti/nazionali.md`.
  - `scripts/nazionali.py [--prova] [--solo ...]`: Serie A (API pubblica api-sdp.legaseriea.it) e SuperLega (pagine legavolley.it) → gironi `calcio-naz-serie-a`, `pallavolo-naz-superlega` con `auto: "naz"`; config in `config/nazionali.json`.
  - `scripts/nazionali_manuale.py`: gironi `auto: "agente"` da testo letto con la Sonda (Serie D girone C, fonte non ufficiale).
  - Workflow `.github/workflows/aggiorna-nazionali.yml`: ogni 2 ore ven-lun, una volta mar-gio, gruppo `aggiorna-dati`, push con 4 tentativi; input `opzioni` (`--prova`) e `silenzioso`.
  - Sonda fonti: modi `trova=`, `json=`, `nazionali=`. In app il nastro dei risultati mette le partite dei gironi `-naz-` dopo i preferiti (SHELL v20).
- **Partite a settimane** — dalla 1.15.0 (prototipo, manuale: `pipeline/agenti/partite-settimana.md`).
  - Risultati e calendario uniti nella vista "Partite" (lun–dom, Europe/Rome) in pagina girone, scheda società, Preferiti e sezione `#risultati` (voce rinominata "Partite"). Anticipi/recuperi dalla mediana delle date della giornata e da `data_prec`; rinviate = senza risultato da più di 7 giorni (o `rinviata`/`stato`/`note`), riquadro "Da recuperare". Nessun cambio ai dati né agli script; SHELL `sportfvg-shell-v25`.
- **Barra dei campionati** — dalla 1.16.0 (prototipo, manuale: `pipeline/agenti/barra-campionati.md`).
  - In `#risultati` la riga dei comitati diventa la barra dei campionati (tabella `CAMP` in index.html), con genere e zona come filtri compatti; stato in `#risultati?sport=…&camp=…&genere=…&zona=…` e in `sfvg-ris`. Controllo `node tests/campionati.test.js` (nessun girone in "Altro"); SHELL `sportfvg-shell-v27`.

- **Partite, proposta A** — dalla 1.17.0 (manuale: `pipeline/agenti/partite-proposta-a.md`).
  - `#risultati` = ingresso (Questo weekend, ricerca di squadra o campionato, tessere Calcio · Pallavolo · Basket · Altri sport); `#risultati?sport=…&liv=p|g&camp=…&genere=…&zona=…` = sport con Prima squadra/Giovanili, barra dei campionati, zone a pulsanti, nomi brevi dei gironi e pulsante Classifica. Ordine unico degli sport (Calcio, Pallavolo, Basket, poi gli altri) in tutta l'app.
  - Girone compatto, aperto sull'ultimo turno giocato; dal nastro partita evidenziata e "indietro" verso l'origine. Preferiti `{v:2,c,g,sq}` (squadre singole), compatibili con i vecchi `{c,g}`. Nessun cambio ai dati né agli script; SHELL `sportfvg-shell-v28`.
- **Calendario della squadra** — dalla 1.20.0 (manuale: `pipeline/agenti/calendario-squadra.md`).
  - Pulsante «Calendario» (icona agenda) in Preferiti, Home («Le tue squadre»), scheda società e classifica → vista `#cal-<gid>--<chiave>` con tutte le partite della squadra per mese, riga Oggi e prossima partita, chip tra le squadre seguite.
  - `scripts/ics.py` scrive anche `data/ics/squadra/<gid>--<chiave>.ics` (tutta la stagione, stessi UID) per l'abbonamento webcal; nessun cambio ai workflow (salvano già `data/`). Controllo `node tests/calendario-squadra.test.js`; SHELL `sportfvg-shell-v31`.

- **Dati della gara** — dalla 1.19.0 (formato: `pipeline/agenti/formato-risultati.md`).
  - Pallavolo `stato_gara` (omologata/ufficioso) e `designata` dalle pagine FIPAV già lette (volley.py, settimane -2…+1); basket `data_cal` ("giocata il" delle omologazioni) e `designata` (pagine fip.it già lette in variazioni_fip); calcio `data_cal`/`campo_cal`/`esito`/`rinviata` e `penalita` dal Quadro gare (`calcio_live.py --dettagli` in aggiorna-calcio.yml + giro rapido, `config/calcio_dettagli.json`).
  - Designazioni: solo un booleano per le gare dei prossimi 7 giorni, mai nomi (niente calcio, niente Pordenone). In app etichette piccole nella riga partita e legenda in Info; SHELL `sportfvg-shell-v31`.
  - Sonda fonti: modo `maschera=<url>|<regex>[@@n]` (HTML con le parole maiuscole sostituite da "X": struttura delle pagine senza stampare nomi nel log).
- **Calcio da fonti libere e in secondo piano** — dalla 1.21.0 (manuale: `pipeline/agenti/calcio.md`, "Fonti libere").
  - `scripts/calcio_libero.py` + `config/calcio_libero.json`: Serie A e Serie D girone C da Wikipedia in italiano (CC BY-SA 4.0, API MediaWiki, una lettura al giorno), `auto: "libero"`, `differita`, `licenza`; l'Eccellenza sostituisce il girone LND sospeso solo quando la pagina è completa e coerente.
  - Workflow `aggiorna-calcio-libero.yml` (5:47 UTC + workflow_dispatch). Sonda fonti: modi `wiki=`, `wikitesto=`, `calciolibero`.
  - In app ordine Pallavolo · Basket · altri · Calcio; gironi sospesi fuori da evidenza e nastro; SHELL `sportfvg-shell-v33`.

- **Tasto Classifica accanto a ogni partita** — dalla 1.22.0 (manuale: `pipeline/agenti/tasto-classifica.md`).
  - Pulsante «Classifica» (icona `UI.classifica`, stile A+1) in Partite/Questo weekend, scheda società, Preferiti, Home, calendario della squadra, ricerca, liste dello sport, mappa e nella partita scelta dal nastro: apre il girone sulla classifica con le due squadre evidenziate; «indietro» torna alla stessa posizione. Nel girone la posizione («3°») accanto ai nomi. Gironi senza classifica: nessun pulsante.
  - Nessun cambio ai dati né agli script; SHELL `sportfvg-shell-v34`.

## Registro
(una riga per intervento: data — cosa — esito)
- 2026-11-25 — Repository ghibli73/sport-fvg creato dall'utente e caricato; volley.py validato sui portali reali: la pagina risultati è divisa in sezioni con link classifica.aspx?CId (le Coppe non hanno link) e ha la colonna "G" = giornata. Prima esecuzione: 60/60 gironi, partite 1184 → 1398, classifiche e partite coerenti in tutti i gironi. Restano 4 doppioni di giornata ereditati (U13 F UD gir. D, U12 F UD gir. C). Limiti del collegamento: niente API Pages/impostazioni Actions né download degli artifact (proxy); i log dei job si leggono con gh api .../actions/jobs/<id>/logs.
- 2026-11-25 — Abbinamenti (1.8.1 beta): squadre FVG senza id da 105 a 24 righe-girone (81 agganciate a società con prova, 19 solo comune, 5 senza nulla); Colli Volley risulta di Volley Team 87 (FIPAV SId 2560), non di CSI Tarcento — branch dati/abbinamenti.
- 2026-11-25 — Widget per i siti e invito a installare l'app (1.10.0 beta, SHELL v16) — branch funzioni/widget-installa: 391 file società e 163 gironi in data/widget; provati con playwright a 320/390/1280 px anche in una pagina ospite con stili ostili, axe-core senza violazioni.
- 2026-11-26 — Agenda eventi (1.12.0 beta, branch funzioni/agenda): 78 eventi automatici (sci 70, atletica 5, judo 2, bocce 1); FCI, FIV e FISR senza gare future pubblicate; file manuale ancora vuoto.
- 2026-11-26 — Agenda: 16 eventi manuali in config/agenda_manuale.json, finestra fino a fine maggio; data/agenda.json 94 eventi (sci 70, atletica 12, judo 4, scherma 2, ciclismo 2, vela 1, nuoto 1, bocce 1, altro 1).
- 2026-11-26 — Tempo reale (1.13.1 beta, branch funzioni/tempo-reale): misure (cron in ritardo di 4–6 h, Pages 45 s, max-age 600, basket 4–5 giorni, calcio 3 giorni), giro rapido ogni 15 min, provvisori basket (fip.it) e calcio (Quadro gare LND), ricarica in app; prova giro: 90 s, 38 punteggi basket da omologare (40 gironi FIP su 49), calcio 30 gironi su 31 abbinati al Quadro gare LND e 47/47 gol uguali ai Comunicati, check OK.
- 2026-11-26 — Campionati nazionali (1.13.1 beta, branch dati/nazionali): Serie A (Udinese) e SuperLega (Prata) automatiche dalle leghe; Serie D girone C (Triestina, Cjarlins Muzane, Brian Lignano, LME) manuale da betexplorer perché lnd.it vieta TDM e agenti AI; calcio a 5, volley B, pallanuoto ancora da caricare.
- 2026-11-26 — Società mancanti (branch dati/societa-mancanti): codici società del portale fip.it/risultati; 12 squadre basket, 1 calcio, 2 pallavolo, 1 bocce, 2 softball agganciate; 8 società nuove nel registro (937); id_mancante 281 → 259 righe (restano quasi solo squadre fuori regione).
- 2026-11-27 — Under 12 (1.14.2 beta, SHELL v25, branch dati/under-12): basket 9 gironi Esordienti (7 Trofeo Esordienti PN A-D, GO, UD A-B; 2 Esordienti F TS, UD) dal portale fip.it/risultati, senza classifica; pallavolo Under 12 misto CT Udine (CId 94465, sezione senza link classifica); calcio Esordienti/Pulcini non disponibili (solo "DISP."). Sonda fonti: modi fipscan=, basketprova=, volleyprova=.
- 2026-11-26 — Prototipo "Partite" a settimane (1.15.0 beta, branch design/partite-settimana, PR in bozza): axe-core 0 violazioni a 320/390/1280 px, schermate in design/screenshot/partite.
- 2026-11-26 — Prototipo barra dei campionati (1.16.0 beta, SHELL v27, branch design/barra-campionati, PR in bozza): 175/175 gironi assegnati, 0 in "Altro"; axe-core 0 violazioni a 320/390/1280 px chiaro e scuro (corretto anche il contrasto di "Aggiornato alle" nel tema scuro).
- 2026-11-28 — Proposta A della sezione Partite (1.17.0 beta, SHELL v28, branch design/partite-proposta-a, PR in bozza): percorsi dell'analisi rifatti (genitore Under 13 da 5 tocchi + 5 passate a 3 tocchi con la ricerca; Partite mostra subito 3 partite; 3 squadre seguite = 3 partite invece di 15), axe-core 0 violazioni a 320/390/1280 px chiaro e scuro, liste e girone sotto 100 ms con CPU 4×.
- 2026-11-28 — Calendario della squadra (1.20.0 beta, SHELL v31, branch funzioni/calendario-squadra, PR in bozza): 1.765 file .ics per squadra (25.689 eventi), chiavi app = file; axe-core 0 violazioni a 320/390/1280 px chiaro e scuro, apertura sotto 100 ms con CPU 4×, schermate in design/screenshot/calendario-squadra.
- 2026-11-29 — Calcio da fonti libere e fuori dal primo piano (1.21.0 beta, SHELL v33, branch calcio/fonti-libere): Serie A e Serie D girone C tornano in app da Wikipedia (CC BY-SA 4.0); Eccellenza resta sospesa (pagina meno aggiornata e con 2 risultati incoerenti); axe-core 0 violazioni a 320/390/1280 px chiaro e scuro, schermate in design/screenshot/calcio-secondo-piano.
- 2026-11-29 — Tasto Classifica accanto a ogni partita (1.22.0 beta, SHELL v34, branch usabilita/tasto-classifica, PR in bozza): axe-core 0 violazioni a 320/390/1280 px chiaro e scuro (mappa Leaflet esclusa, segnaposti sovrapposti già su main), CLS 0, righe partita alla stessa altezza, «indietro» alla stessa posizione in 8 percorsi (pulsante e tasto del telefono); schermate in design/screenshot/tasto-classifica.
- 2027-01-01 — Statistiche della squadra con grafici (1.24.0 beta, SHELL v37, branch claude/project-thread-y3eql1, PR in bozza): 676 squadre su 679 uguali alla classifica, le altre 3 con partite incomplete; axe-core 0 violazioni sulle viste provate a 320/390/1280 px; schermate in design/screenshot/statistiche.

- **Motore di recupero dei risultati** — dalla 1.23.0 beta (manuale: `pipeline/agenti/recupero.md`). Regola: i risultati devono arrivare, senza fonti vietate.
  - `scripts/rete.py`: sessione HTTP di basket.py e volley.py con connessione in 10 s, tentativi su errori di rete/429/5xx, host in pausa dopo 3 errori e pagine rimesse in coda (`rete.lavora`), scadenza `SPORTFVG_SCADENZA` per salvare sempre; legge solo host `in_uso`/`ammessa` di `config/fonti.json` e solo dove il robots.txt lo consente.
  - `scripts/recupero.py sentinella` (ultimo passo del giro rapido, ogni 15 minuti): rilancia i workflow in ritardo o falliti (attese crescenti) e le vie alternative (fip.it giù → Aggiorna basket); regole in `config/recupero.json`. `recupero.py esito`: ultimo passo di Aggiorna pallavolo/basket, fallisce se un portale non ha mai risposto (i dati delle altre fonti sono già salvati). `recupero.py mancanti`: `data/recupero.json` con le partite giocate senza risultato.
  - Basket nel giro rapido: gare senza risultato fino a 75 giorni fa (prima 21). Prove: `python -m unittest tests/test_recupero.py`.
  - Una fonte nuova si usa solo dopo averla registrata in `config/fonti.json` con termini d'uso e robots.txt verificati.
- **Risultati animati** — dalla 1.23.0.
  - `lib/number-flow.js` (NumberFlow 0.6.2, licenza MIT, copia locale in un solo file): quando `ricarica()` porta dati nuovi, i punteggi (`.mt .r`) e i punti in classifica (`.cl .pt`) cambiati e visibili scorrono dal valore vecchio al nuovo, massimo 12 per volta. Righe riconosciute con `data-nk`. Con "riduci movimento" o senza libreria il numero cambia senza animazione.
- **Statistiche della squadra** — dalla 1.24.0.
  - Scheda «Statistiche» accanto a «Calendario» nella pagina della squadra (`#sta-<gid>--<chiave>`), solo pallavolo e basket dagli Under 15 in su (`stHa`) e con almeno 5 partite giocate (`STAT_MIN`): forma, scarto per partita, casa e trasferta, fatti e subiti con la media del girone; nella pallavolo anche punti per set (se ci sono i parziali) e tie-break.
  - Calcolo nel telefono dai risultati già caricati (`stCalc`, blocco STAT di index.html): nessun cambio ai dati, agli script o alle fonti. Le gare a tavolino contano tra vinte e perse, non nelle medie. Controllo `node tests/statistiche.test.js`; SHELL `sportfvg-shell-v37`.
