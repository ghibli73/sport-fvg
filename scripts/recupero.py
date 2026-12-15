"""Motore di recupero dei risultati (dalla 1.23.0 beta). Manuale: pipeline/agenti/recupero.md

I risultati devono arrivare: quando una fonte non risponde non si rinuncia, si riprova più tardi e si passa alle vie
alternative consentite (config/fonti.json). Tre comandi:

  python scripts/recupero.py mancanti [--prova]
      Elenca le partite già giocate (data passata) ancora senza risultato, i provvisori da verificare (data del
      provvisorio diversa da quella della partita) e i gironi fermi (aggiornato da più di GIORNI_FERMO giorni con partite
      ancora da registrare), con le fonti da cui recuperarli. Scrive data/recupero.json (lo legge anche la routine
      serale degli agenti per i gironi "agente": rugby, pallamano, bocce...). Con --prova stampa soltanto.

  python scripts/recupero.py sentinella [--prova]
      Controlla le ultime esecuzioni dei workflow di aggiornamento (API di GitHub, GH_TOKEN) e rilancia quelli in
      ritardo (i cron di GitHub saltano o ritardano di ore) o falliti, con attese crescenti tra un tentativo e l'altro
      (riprova_min, poi il doppio a ogni fallimento di fila, al massimo 8 ore). Se nel giro rapido una fonte veloce
      non ha risposto (/tmp/rete_stato.json di scripts/rete.py) avvia la via alternativa della config. Mai due lanci
      dello stesso workflow se uno è già in coda o in corso. Regole in config/recupero.json. Esce sempre con 0.

  python scripts/recupero.py esito
      Ultimo passo dei workflow: se qualche fonte non ha mai risposto (gironi rimandati) esce con 1, così l'esecuzione
      risulta fallita e la sentinella la rilancia più tardi. I dati letti dalle altre fonti sono già salvati."""
import datetime as dt, json, os, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RIS = os.path.join(ROOT, "data", "risultati.json")
OUT = os.path.join(ROOT, "data", "recupero.json")
CONF = os.path.join(ROOT, "config", "recupero.json")
FONTI = os.path.join(ROOT, "config", "fonti.json")
LIVE = os.path.join(ROOT, "config", "live.json")
STATO_RETE = os.environ.get("SPORTFVG_RETE_STATO", "/tmp/rete_stato.json")
GIORNI_FERMO = 8
REPO = os.environ.get("GITHUB_REPOSITORY", "ghibli73/sport-fvg")


def adesso():
    return dt.datetime.now(dt.timezone.utc)


def oggi_roma():
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Europe/Rome")).date()
    except Exception:
        return (adesso() + dt.timedelta(hours=1)).date()


def carica(p, vuoto=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return {} if vuoto is None else vuoto


# ---------------------------------------------------------------- mancanti
def fonti_sport(fonti, sport):
    return [f["nome"] for f in fonti.get("fonti", []) if sport in f.get("sport", []) and f.get("stato") in ("in_uso", "ammessa")]


def mancanti(data, oggi, fonti, live):
    """-> dict per data/recupero.json (senza ore, così il file cambia al massimo una volta al giorno)."""
    o = oggi.isoformat()
    gironi, per_sport = [], {}
    for g in data:
        sport = g.get("sport", "")
        if (g.get("auto") == "lnd") and sport in ("calcio", "calcio5"):
            stato_lnd = "sospeso (calcio LND)"
        else:
            stato_lnd = ""
        senza, dubbi = [], []
        prov = (live.get("gironi") or {}).get(g.get("gid"), {})
        for p in g.get("partite") or []:
            d = p.get("data") or ""
            if not d or d >= o or p.get("stato_gara") == "rinviata":
                continue
            if not p.get("risultato"):
                senza.append(p)
            elif p.get("provvisorio") or p.get("non_omologato"):
                # provvisorio letto per una partita con un'altra data (gara spostata?): da verificare con la fonte
                for v in prov.values():
                    if v.get("r") == p.get("risultato") and v.get("data") and v["data"] != d and abs(
                            (dt.date.fromisoformat(v["data"]) - dt.date.fromisoformat(d)).days) > 2:
                        dubbi.append({"data": d, "casa": p.get("casa"), "ospite": p.get("ospite"),
                                      "risultato": p.get("risultato"), "data_provvisorio": v["data"]})
                        break
        agg = (g.get("aggiornato") or "")[:10]
        try:
            fermo = (oggi - dt.date.fromisoformat(agg)).days if agg else None
        except ValueError:
            fermo = None
        if not senza and not dubbi:
            continue
        piu_vecchia = min((p["data"] for p in senza), default="")
        voce = {"gid": g.get("gid"), "sport": sport, "girone": g.get("girone"), "auto": g.get("auto") or "script",
                "senza_risultato": len(senza), "dal": piu_vecchia,
                "partite": [{"data": p.get("data"), "casa": p.get("casa"), "ospite": p.get("ospite"),
                             **({"gara": p["gara"]} if p.get("gara") else {})} for p in sorted(senza, key=lambda p: p["data"])][:30],
                "fonte": g.get("fonte", ""), "alternative": fonti_sport(fonti, sport)}
        if dubbi:
            voce["da_verificare"] = dubbi
        if fermo is not None and fermo > GIORNI_FERMO:
            voce["fermo_da_giorni"] = fermo
        if stato_lnd:
            voce["nota"] = stato_lnd + ": si aspettano fonti consentite (vedi config/fonti.json)"
        gironi.append(voce)
        s = per_sport.setdefault(sport, {"gironi": 0, "partite": 0})
        s["gironi"] += 1; s["partite"] += len(senza)
    gironi.sort(key=lambda v: (v["sport"], v["dal"] or "9999", v["gid"] or ""))
    return {"_nota": "Scritto da scripts/recupero.py mancanti: partite già giocate senza risultato e provvisori da "
                     "verificare, con le fonti consentite da cui recuperarle (config/fonti.json).",
            "aggiornato": o, "totale": sum(s["partite"] for s in per_sport.values()), "per_sport": per_sport,
            "gironi": gironi}


def cmd_mancanti(prova):
    data = carica(RIS, [])
    r = mancanti(data, oggi_roma(), carica(FONTI), carica(LIVE))
    print(f"partite giocate senza risultato: {r['totale']}")
    for s, v in sorted(r["per_sport"].items()):
        print(f"  {s}: {v['partite']} partite in {v['gironi']} gironi")
    for v in r["gironi"]:
        extra = (f", fermo da {v['fermo_da_giorni']} giorni" if v.get("fermo_da_giorni") else "") + \
                (f", {len(v['da_verificare'])} provvisori da verificare" if v.get("da_verificare") else "")
        print(f"  - {v['gid']}: {v['senza_risultato']} dal {v['dal'] or '-'}{extra}")
    if prova:
        return
    vecchio = carica(OUT)
    if {k: v for k, v in vecchio.items() if k != "aggiornato"} == {k: v for k, v in r.items() if k != "aggiornato"}:
        print("data/recupero.json invariato"); return
    json.dump(r, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("scritto", os.path.relpath(OUT, ROOT))


# ---------------------------------------------------------------- sentinella
def gh(path, metodo="GET", corpo=None):
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}", method=metodo,
                                 data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                                          **({"Authorization": f"Bearer {tok}"} if tok else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        t = r.read()
        return json.loads(t) if t else {}


def ore_attese(regola, ora):
    """Ore massime tra due esecuzioni per l'ora data (UTC): 'gara' (giorni e ore indicati) o 'ogni_ore'."""
    g = regola.get("gara")
    if g and ora.weekday() in g.get("giorni", []) and g.get("da_ora", 0) <= ora.hour <= g.get("a_ora", 23):
        return g["ogni_ore"]
    return regola["ogni_ore"]


def decidi(regola, runs, ora):
    """runs: esecuzioni del workflow su main (le più recenti prima, senza pull_request).
    -> (rilanciare?, motivo)."""
    if any(r["status"] != "completed" for r in runs):
        return False, "già in coda o in corso"
    if not runs:
        return True, "nessuna esecuzione"
    ultima = runs[0]
    quando = dt.datetime.fromisoformat(ultima["created_at"].replace("Z", "+00:00"))
    ore = (ora - quando).total_seconds() / 3600
    if ultima.get("conclusion") in ("failure", "timed_out", "cancelled", "startup_failure"):
        fila = 0
        for r in runs:
            if r.get("conclusion") in ("failure", "timed_out", "cancelled", "startup_failure"):
                fila += 1
            else:
                break
        attesa = min(8 * 60, regola.get("riprova_min", 60) * 2 ** (fila - 1)) / 60
        if ore >= attesa:
            return True, f"ultima esecuzione fallita ({fila} di fila), riprovo dopo {attesa:.1f} h"
        return False, f"fallita {fila} volte di fila: prossimo tentativo tra {attesa - ore:.1f} h"
    massimo = ore_attese(regola, ora)
    if ore >= massimo:
        return True, f"ultima esecuzione {ore:.1f} h fa (attese al massimo {massimo} h)"
    return False, f"ultima esecuzione {ore:.1f} h fa: in regola"


def esecuzioni(wf):
    j = gh(f"actions/workflows/{wf}/runs?branch=main&per_page=15")
    return [r for r in j.get("workflow_runs", []) if r.get("event") != "pull_request"]


def avvia(wf, prova, motivo):
    print(f"  -> avvio {wf}: {motivo}")
    if prova:
        print("     (prova: non avviato)"); return
    try:
        gh(f"actions/workflows/{wf}/dispatches", "POST", {"ref": "main"})
    except Exception as e:
        print(f"     avvio non riuscito: {e}")


def cmd_sentinella(prova):
    conf = carica(CONF)
    ora = adesso()
    avviati = set()
    for wf, regola in (conf.get("workflow") or {}).items():
        if regola.get("sospeso"):
            continue
        try:
            runs = esecuzioni(wf)
        except Exception as e:
            print(f"{wf}: esecuzioni non lette ({e})"); continue
        si, motivo = decidi(regola, runs, ora)
        print(f"{wf}: {motivo}")
        if si:
            avvia(wf, prova, motivo); avviati.add(wf)
    # vie alternative: fonte veloce giù nel giro rapido -> aggiornamento dalla fonte alternativa
    rete = carica(STATO_RETE)
    for alt in conf.get("alternative") or []:
        giu = [h for h in alt.get("se_giu", []) if (rete.get(h) or {}).get("giu")]
        if not giu or alt["avvia"] in avviati:
            continue
        try:
            runs = esecuzioni(alt["avvia"])
        except Exception as e:
            print(f"{alt['avvia']}: esecuzioni non lette ({e})"); continue
        if any(r["status"] != "completed" for r in runs):
            print(f"{', '.join(giu)} non risponde: {alt['avvia']} già in coda o in corso"); continue
        if runs:
            q = dt.datetime.fromisoformat(runs[0]["created_at"].replace("Z", "+00:00"))
            if (ora - q).total_seconds() < alt.get("non_prima_di_ore", 3) * 3600:
                print(f"{', '.join(giu)} non risponde: {alt['avvia']} avviato da poco, si aspetta"); continue
        avvia(alt["avvia"], prova, f"{', '.join(giu)} non risponde: {alt.get('perche', 'via alternativa')}")
        avviati.add(alt["avvia"])
    if not avviati:
        print("sentinella: nessun rilancio necessario")


def cmd_esito():
    rete = carica(STATO_RETE)
    giu = {h: v for h, v in rete.items() if v.get("giu")}
    if not giu:
        print("tutte le fonti hanno risposto"); return 0
    for h, v in giu.items():
        print(f"::warning::{h} non ha risposto ({v.get('ultimo_errore', '')}): gironi rimandati, la sentinella rilancerà")
    return 1


def main():
    a = sys.argv[1:]
    prova = "--prova" in a
    cmd = a[0] if a else ""
    if cmd == "mancanti":
        cmd_mancanti(prova)
    elif cmd == "sentinella":
        try:
            cmd_sentinella(prova)
        except Exception as e:
            print("sentinella non riuscita:", e)
    elif cmd == "esito":
        sys.exit(cmd_esito())
    else:
        print(__doc__); sys.exit(2)


if __name__ == "__main__":
    main()
