#!/usr/bin/env node
// Controllo delle statistiche della squadra (1.24.0, blocco STAT di index.html) sui dati reali: per ogni squadra di
// pallavolo e basket dagli Under 15 in su, vinte, perse, fatti e subiti devono coincidere con la classifica quando le
// partite sono complete. Esce con 1 se una squadra non torna. Uso: node tests/statistiche.test.js
const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const taglia = (da, a) => { const i = html.indexOf(da), j = html.indexOf(a, i); if (i < 0 || j < 0) { console.error('Blocco non trovato: ' + da); process.exit(2); } return html.slice(i, j); };
const { stCalc, stHa, campEta } = new Function(taglia('/* STAT-INIZIO', '/* STAT-FINE */') + taglia('function campEta', '/* voce (con') + '\nreturn {stCalc, stHa, campEta};')();
let errori = 0;
const uguale = (v, atteso, cosa) => { if (JSON.stringify(v) !== JSON.stringify(atteso)) { errori++; console.error('  errore', cosa, 'ottenuto', JSON.stringify(v), 'atteso', JSON.stringify(atteso)); } };
const di = n => ({ me: x => x.casa === n || x.ospite === n, casa: x => x.casa === n });

// casi costruiti
const V = { sport: 'pallavolo', partite: [
  { giornata: 2, data: '2026-10-10', casa: 'B', ospite: 'A', risultato: '2-3', parziali: '25-20, 20-25, 25-20, 20-25, 10-15' },
  { giornata: 1, data: '2026-10-03', casa: 'A', ospite: 'B', risultato: '3-0', parziali: '25-0, 25-0, 25-0' },
  { giornata: 3, data: '2026-10-17', casa: 'A', ospite: 'B', risultato: '' }] };
let s = stCalc(V, di('A'));
uguale([s.P.map(p => p.d), s.v, s.st, s.casa, s.fuori, s.tb], [[3, 1], 2, 2, { g: 1, v: 1 }, { g: 1, v: 1 }, { g: 1, v: 1 }], 'pallavolo');
uguale([s.me.n, s.me.f, s.me.s, s.me.pf, s.me.ps], [1, 3, 2, 105, 100], 'pallavolo: a tavolino fuori dalle medie');
s = stCalc({ sport: 'basket', partite: [{ casa: 'A', ospite: 'B', risultato: '20-0' }, { casa: 'A', ospite: 'B', risultato: '60-70' }] }, di('A'));
uguale([s.v, s.P.length, s.me.n, s.me.f, s.P.filter(p => p.tav).length], [1, 2, 1, 60, 1], 'basket: a tavolino');
uguale([stHa({ sport: 'basket' }, 14), stHa({ sport: 'basket' }, 15), stHa({ sport: 'pallavolo' }, 0), stHa({ sport: 'calcio' }, 0)], [false, true, true, false], 'sport ed età');

// dati reali
let n = 0, ok = 0, parziali = 0;
for (const g of JSON.parse(fs.readFileSync(path.join(root, 'data/risultati.json'), 'utf8'))) {
  if (!stHa(g, campEta(g))) continue;
  for (const r of g.classifica) {
    const S = stCalc(g, di(r.squadra)); n++;
    if (S.P.length !== r.g) { parziali++; continue; }
    const f = S.P.reduce((a, p) => a + p.a, 0), b = S.P.reduce((a, p) => a + p.b, 0), e0 = errori;
    uguale([S.v, S.P.length - S.v, f, b, S.casa.g + S.fuori.g], [r.v, r.p, r.set_v ?? r.f, r.set_p ?? r.s, r.g], g.gid + ' / ' + r.squadra);
    if (errori === e0) ok++;
  }
}
console.log(`Squadre in classifica: ${n} · uguali: ${ok} · partite incomplete: ${parziali} · errori: ${errori}`);
process.exit(errori ? 1 : 0);
