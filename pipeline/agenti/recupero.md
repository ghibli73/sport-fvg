# Motore di recupero dei risultati (dalla 1.23.0 beta)

Regola della persona (15/12/2026): **i risultati devono arrivare**. Quando una fonte non risponde non si rinuncia:
si riprova più tardi, si riprende da dove ci si era fermati e si passa alle vie alternative, **evitando le fonti che
lo vietano** (termini d'uso, robots.txt, accessi con permesso).

## Cosa è successo prima
- 14/12/2026 21:00: `fip.it` non rispondeva; ogni pagina aspettava 60 s di connessione, il giro rapido è stato fermato
  da GitHub dopo 14 minuti e **non ha salvato nulla**, nemmeno la pallavolo già letta.
- 14/12/2026: nessuno dei 7 cron di "Aggiorna nazionali" è partito; altri con ritardi fino a 17 ore.
- 15/12/2026 9:38: "Aggiorna pallavolo" fallita: portali FIPAV di Udine, Trieste e Pordenone in errore 503 su tutti i
  gironi, e nessuno l'ha rilanciata.

## I pezzi
| Pezzo | Cosa fa |
|---|---|
| `scripts/rete.py` | Sessione HTTP per gli script (basket e pallavolo): connessione in 10 s, 3 tentativi con attese crescenti su errori di rete, 429 e 5xx (rispetta `Retry-After`); dopo 3 errori di fila l'host va **in pausa** (1, 2, 4, 8, max 10 minuti) e le sue pagine tornano in coda (`rete.lavora`) mentre si leggono le altre fonti. Si ferma prima di `SPORTFVG_SCADENZA` così il workflow salva sempre quello che ha letto. |
| `config/fonti.json` | Registro delle fonti. `rete.Sessione` legge **solo** host `in_uso` o `ammessa` e solo dove il robots.txt lo consente; quelle `vietata`, `sospesa` o `da_verificare` sono rifiutate prima di qualunque richiesta. |
| `scripts/recupero.py sentinella` | Ogni 15 minuti (ultimo passo del giro rapido, anche fuori fascia): rilancia i workflow in ritardo o saltati e quelli falliti (dopo 1 ora, poi 2, 4, al massimo 8 ore di fila). Se nel giro una fonte veloce non ha risposto avvia la via alternativa (oggi: `fip.it` giù → "Aggiorna basket" con le omologazioni PDF del Comitato FVG, al massimo ogni 3 ore). Regole in `config/recupero.json`. |
| `scripts/recupero.py esito` | Ultimo passo di "Aggiorna pallavolo" e "Aggiorna basket": se un portale non ha mai risposto l'esecuzione risulta fallita (dopo aver salvato i dati delle altre fonti), così la sentinella la rilancia. |
| `scripts/recupero.py mancanti` | Nel giro rapido: scrive `data/recupero.json` con le partite già giocate senza risultato, i gironi fermi da più di 8 giorni e i provvisori da verificare (letti per una data diversa da quella della partita), con le fonti consentite da cui recuperarli. |
| Basket, finestra più lunga | Il giro rapido rilegge sul portale FIP le gare senza risultato fino a **75 giorni** fa (prima 21): le giornate vecchie al massimo ogni 6 ore e non più di 40 pagine per giro. I provvisori non confermati restano 75 giorni. |

## Gironi "agente" (rugby, pallamano, bocce, hockey, baseball)
Non hanno uno script: li aggiorna la routine serale degli agenti. La routine deve leggere `data/recupero.json` e partire
dai gironi con partite senza risultato o fermi, usando le fonti `in_uso`/`ammessa` di `config/fonti.json` e, se mancano,
cercando alternative consentite (siti delle società, comunicati dei comitati), da registrare in `config/fonti.json` dopo
aver letto termini d'uso e robots.txt.

## Aggiungere una fonte alternativa
1. Leggere i termini d'uso e il robots.txt. Se vietano riuso, estrazione automatica o richiedono un permesso: `vietata`
   (regola "se vietato togli"; app gratuita, niente fonti a permesso).
2. Scrivere la voce in `config/fonti.json` con `stato: "ammessa"`, `host`, `sport` e `verifica` (data ed esito).
3. Solo allora uno script può leggerla con `rete.Sessione`.
Candidata già trovata: `backend.fip.it` (server dati di fip.it, PDF della giornata), `da_verificare`.

## Prove
`python -m unittest tests/test_recupero.py` (senza rete). `python scripts/recupero.py sentinella --prova` e
`python scripts/recupero.py mancanti --prova` stampano soltanto.
