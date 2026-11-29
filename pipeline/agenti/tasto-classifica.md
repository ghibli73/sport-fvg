# Tasto «Classifica» accanto a ogni partita — Zuìn 1.22.0 beta

Richiesta dell'utente: «vorrei un tasto per vedere la classifica vicino ad ogni risultato».
Tutto è calcolato nel browser da `data/risultati.json`: nessun campo nuovo nei dati, nessuno script toccato.
Codice in index.html: blocco «1.22.0 Tasto Classifica» (`clBtn`, `clApri`, `clDa`, `clIdx`, `clNota`, `clVista`), icona `UI.classifica`, CSS «1.22.0 tasto Classifica»; ritorno in `route()` (`RT`, `RITS`).

## Dove compare
- **Righe partita della vista Partite** (`wkRow`): Questo weekend, scheda società, liste fuori dal girone. Il pulsante sta nella riga del campionato già presente sopra la partita (a destra; il nome del campionato va su due righe invece di essere tagliato): **nessuna riga in più, altezza delle righe invariata**.
- **Calendario della squadra** (`calRiga`): solo icona sotto il risultato/l'orario; in testa «Classifica» con la squadra evidenziata.
- **Ricerca** di Partite (squadre e campionati), **liste dello sport** (al posto del vecchio «Classifica» solo testo), **Mappa › Partite del weekend vicino a te** (solo icona).
- **Home › Le tue squadre**: pulsante «Classifica» accanto a «Calendario» (ultima partita della prima squadra seguita). Sotto i 480 px si nasconde la stella decorativa; sotto i 360 px i due pulsanti restano solo con l'icona.
- **Preferiti e scheda società**: «Classifica» accanto a «Calendario» (pillola nelle Squadre seguite e nella squadra principale; icona sotto stella e calendario nelle altre righe). Il vecchio «Classifica e risultati del girone» si chiama ora «Partite del girone» (apre la scheda Partite).
- **Nastro della Home**: il tocco porta come prima alla partita evidenziata nel girone; quella riga ha in più il pulsante «Classifica».
- **Pagina del girone**: nessun pulsante per riga (la scheda Classifica è lì sopra); accanto ai nomi la **posizione** («3°», solo testo, dentro il nome così va a capo con lui). Lettori di schermo: «…, 3° in classifica».

## Comportamento
- Il tocco apre `#g-<gid>` sulla scheda Classifica; le righe delle due squadre (una per i pulsanti di squadra) hanno sfondo oro chiaro e filo oro, sopra la tabella la nota «Le squadre della partita: A 3° · B 7°» (anche «non in classifica»). La nota riceve il fuoco.
- Scorrimento: nessuno se le righe sono già in vista; altrimenti nota sotto la barra blu se nota e righe ci stanno, poi righe al centro, poi dalla prima.
- Abbinamento squadra → riga: nome esatto, nome normalizzato, poi id della società (solo se ha una sola squadra nel girone).
- **Indietro** (pulsante e tasto del telefono): stessa vista e stessa posizione di scorrimento (`GBACK.y`); scheda società riaperta alla stessa posizione con sotto la vista di prima (`u`, `uy`, `sy`); calendario della squadra con il suo «indietro» di prima (`cb`); la ricerca resta compilata.
- **Gironi senza classifica** (minibasket/Esordienti, coppe): nessun pulsante. Un pulsante disattivato su decine di righe aggiungerebbe rumore, non si raggiunge da tastiera e non spiega nulla in una riga; la pagina del girone dice già «Nessuna classifica nel minibasket». Gironi **sospesi** (calcio LND): pulsante presente, perché la classifica esiste e la pagina mostra l'avviso «Aggiornamenti sospesi».

## Misure (29/11/2026, orologio simulato domenica 29/11 ore 18:30, dati di main del 29/11)
- axe-core (wcag2a/aa, 2.1, 2.2 aa, best-practice): 0 violazioni su 84 viste (14 viste × 320/390/1280 px × chiaro/scuro); la mappa Leaflet (`#map`) è esclusa: i segnaposto sovrapposti danno `target-size` anche su main, indipendentemente da questa modifica. Nessun errore JS, nessuno scorrimento orizzontale, tutti i pulsanti nuovi ≥ 44×44 px.
- CLS 0 all'apertura e scorrendo Partite; altezza delle righe partita invariata (confronto prima/dopo).
- Prestazioni con CPU 4× (telefono): Partite, scheda società, girone, calendario, Preferiti e Home nello stesso intervallo di prima (differenze dentro il rumore delle misure).
- Schermate e tavola: `design/screenshot/tasto-classifica/` (`prima/`, `dopo/`, `tavola-riepilogo.png`).
