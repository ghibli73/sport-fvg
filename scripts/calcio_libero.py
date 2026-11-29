"""Calcio da fonti libere, in differita (dalla 1.21.0). Manuale: pipeline/agenti/calcio.md, sezione "Fonti libere".

Legge le pagine di Wikipedia in italiano elencate in config/calcio_libero.json (testo con licenza CC BY-SA 4.0) con
l'API MediaWiki (una richiesta per pagina, User-Agent descrittivo, maxlag) e scrive i gironi in data/risultati.json
con "auto": "libero", "differita": true, fonte, licenza e data dell'ultima modifica della pagina.

Due tipi di girone:
- "calendario": la pagina ha il calendario per giornate (date, risultati, ore delle partite future): il girone è
  costruito tutto dalla pagina e la classifica è calcolata dai risultati (3-1-0, poi differenza reti e gol fatti).
- "tabellone": la pagina ha solo la tabella a doppia entrata dei risultati (casa in riga, ospite in colonna). I risultati
  vengono messi sul calendario del girone già presente nell'app con le stesse squadre (es. un girone LND sospeso), che
  viene sostituito solo se la pagina ha tutti i risultati già presenti, uguali, e nessun risultato su partite future.

Controlli (un girone che non li supera non viene scritto, mai inventare): numero di squadre, ogni squadra al più una
volta per giornata, nessun risultato con data futura, ogni coppia casa-ospite una volta sola, nessun girone con meno
risultati di quello già pubblicato; la classifica calcolata è confrontata con quella della pagina (solo nel log).

Uso: python scripts/calcio_libero.py [--prova] [--solo gid1,gid2] [--da-file DIR]
  --prova    scrive /tmp/risultati_prova.json invece di data/risultati.json
  --da-file  legge il wikitext da DIR/<titolo con _>.txt (prima riga: data dell'ultima modifica ISO), per le prove
Esce sempre con 0 (un problema di una fonte non deve fermare il workflow); stampa un rapporto per girone."""
import copy, datetime, json, os, re, sys, time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
CONFIG = "config/calcio_libero.json"
DATI = "data/risultati.json"
UA = "Zuin-SportFVG/1.21 (https://github.com/ghibli73/sport-fvg; app non ufficiale dei risultati sportivi del FVG; una lettura al giorno)"
PAUSA = 2.0
MESI = {"gen": 1, "feb": 2, "mar": 3, "apr": 4, "mag": 5, "giu": 6, "lug": 7, "ago": 8, "set": 9, "ott": 10, "nov": 11, "dic": 12}


def oggi_roma():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Europe/Rome")).date()
    except Exception:
        return (datetime.datetime.utcnow() + datetime.timedelta(hours=1)).date()


# ---------------------------------------------------------------- lettura
def leggi_pagina(titolo, da_file=None):
    """(testo, data ultima modifica 'AAAA-MM-GG', revid) oppure solleva un'eccezione."""
    if da_file:
        p = os.path.join(da_file, titolo.replace(" ", "_") + ".txt")
        rev, testo = open(p, encoding="utf-8").read().split("\n", 1)
        return testo, rev[:10], None
    import requests
    par = {"action": "query", "format": "json", "formatversion": 2, "prop": "revisions", "titles": titolo,
           "rvprop": "ids|timestamp|content", "rvslots": "main", "redirects": 1, "maxlag": 5}
    for tent in range(3):
        r = requests.get("https://it.wikipedia.org/w/api.php", params=par, timeout=40,
                         headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        r.raise_for_status()
        j = r.json()
        if j.get("error", {}).get("code") == "maxlag":
            time.sleep(int(r.headers.get("Retry-After", 5)) + 1); continue
        if "error" in j: raise RuntimeError(j["error"].get("info", "errore API"))
        p = j["query"]["pages"][0]
        if p.get("missing"): raise RuntimeError("pagina mancante: " + titolo)
        rv = p["revisions"][0]
        return rv["slots"]["main"]["content"], rv["timestamp"][:10], rv.get("revid")
    raise RuntimeError("server occupato (maxlag), riprovare più tardi")


# ---------------------------------------------------------------- pulizia del wikitext
def senza_note(s):
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>/]*/>", "", s)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    return s


def pulisci(c):
    """Testo di una cella: niente attributi, link, grassetti, template."""
    c = c.strip()
    # "attributi | contenuto" (un solo | fuori da [[ ]] e {{ }})
    prof, cut = 0, -1
    for i, ch in enumerate(c):
        if c[i:i + 2] in ("[[", "{{"): prof += 1
        elif c[i:i + 2] in ("]]", "}}"): prof -= 1
        elif ch == "|" and prof == 0: cut = i
    if cut >= 0 and re.search(r"(rowspan|colspan|bgcolor|style|align|width)\s*=", c[:cut]): c = c[cut + 1:]
    c = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", c)
    c = re.sub(r"\{\{[^{}]*\}\}", "", c)
    c = re.sub(r"<[^>]+>", "", c).replace("'''", "").replace("''", "").replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", c).strip()


def sezione(testo, titolo, da=0):
    """Testo dalla riga '== titolo ==' (qualsiasi livello) alla prossima intestazione di livello uguale o superiore."""
    m = re.compile(r"^(=+)\s*" + re.escape(titolo) + r"\s*\1\s*$", re.M).search(testo, da)
    if not m: return None
    liv = len(m.group(1))
    fine = re.compile(r"^={1,%d}[^=].*?={1,%d}\s*$" % (liv, liv), re.M).search(testo, m.end())
    return testo[m.end():fine.start() if fine else len(testo)]


def tabelle(testo):
    """Tabelle senza tabelle annidate: testo fra '{|' e '|}'."""
    out, pila = [], []
    for m in re.finditer(r"^\s*(\{\||\|\})", testo, re.M):
        if m.group(1) == "{|": pila.append(m.end())
        elif pila:
            a = pila.pop(); t = testo[a:m.start()]
            if "{|" not in t: out.append(t)
    return out


def righe(tab):
    """Celle di ogni riga di una tabella (righe separate da '|-'; intestazioni '!' escluse)."""
    out = []
    for blocco in re.split(r"^\s*\|-.*$", tab, flags=re.M):
        celle = []
        for l in blocco.split("\n"):
            l = l.strip()
            if not l.startswith("|") or l.startswith("|}") or l.startswith("|+"): continue
            celle += (l[2:] if l.startswith("||") else l[1:]).split("||")
        if celle: out.append(celle)
    return out


RX_DATA = re.compile(r"^(\d{1,2})\s*[°º]?\s*(gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)[a-z]*\.?(?:\s+(\d{4}))?$", re.I)
RX_RIS = re.compile(r"^(\d{1,2})\s*[-–]\s*(\d{1,2})(.*)$")
RX_ORA = re.compile(r"^(\d{1,2})[:.](\d\d)$")


def data_iso(t, anno0):
    m = RX_DATA.match(t)
    if not m: return None
    g, mese = int(m.group(1)), MESI[m.group(2).lower()[:3]]
    anno = int(m.group(3)) if m.group(3) else (anno0 if mese >= 7 else anno0 + 1)
    try: return datetime.date(anno, mese, g).isoformat()
    except ValueError: return None


def tipo_cella(t):
    if not t: return "vuota"
    if RX_DATA.match(t): return "data"
    if RX_ORA.match(t): return "ora"
    m = RX_RIS.match(t)
    if m and not re.search(r"[A-Za-z]{3}", m.group(3).replace("tav", "")): return "ris"
    return "testo"


def ris_di(t):
    m = RX_RIS.match(t)
    esito = "a tavolino" if re.search(r"tav", m.group(3), re.I) else None
    return f"{int(m.group(1))}-{int(m.group(2))}", esito


def dividi_squadre(stringhe):
    """'Casa-Ospite' -> (casa, ospite), anche con nomi che contengono il trattino (si usano i nomi già noti)."""
    note = set()
    for s in stringhe:
        p = re.split(r"\s*-\s*", s)
        if len(p) == 2: note.update(p)
    out = {}
    for _ in range(3):
        for s in stringhe:
            if s in out: continue
            pos = [m.start() for m in re.finditer("-", s)]
            cand = [(s[:i].strip(), s[i + 1:].strip()) for i in pos]
            ok = [c for c in cand if c[0] in note and c[1] in note]
            if len(ok) == 1: out[s] = ok[0]; continue
            mezzo = [c for c in cand if (c[0] in note) != (c[1] in note) and c[0] and c[1]]
            if len(mezzo) == 1:
                out[s] = mezzo[0]; note.update(mezzo[0])
    return out


# ---------------------------------------------------------------- calendario per giornate
def leggi_calendario(sec, anno0):
    tabs = [t for t in tabelle(sec) if re.search(r"\d+\s*ª\s*giornata", t)]
    grezze = []
    for t in tabs:
        gm = re.search(r"'''\s*(\d+)\s*ª\s*giornata\s*'''", t)
        an = re.search(r"andata\s*\((\d+)\s*ª\)", t); ri = re.search(r"ritorno\s*\((\d+)\s*ª\)", t)
        doppia = bool(an and ri)
        g_and = int(an.group(1)) if an else int(gm.group(1)) if gm else None
        g_rit = int(ri.group(1)) if ri else None
        if g_and is None: continue
        d_sx = d_dx = None
        for celle in righe(t):
            cc = [pulisci(c) for c in celle]
            if any("giornata" in c or "andata" in c or "ritorno" in c for c in cc): continue
            tipi = [tipo_cella(c) for c in cc]
            im = [i for i, (c, k) in enumerate(zip(cc, tipi)) if k == "testo" and "-" in c]
            if len(im) != 1: continue
            i = im[0]
            prima = [(c, k) for c, k in zip(cc[:i], tipi[:i])]
            dopo = [(c, k) for c, k in zip(cc[i + 1:], tipi[i + 1:])]
            for c, k in prima:
                if k == "data": d_sx = data_iso(c, anno0)
            if doppia:
                for c, k in dopo:
                    if k == "data": d_dx = data_iso(c, anno0)
                sx = next((c for c, k in prima if k in ("ris", "ora")), "")
                dx = next((c for c, k in dopo if k in ("ris", "ora")), "")
                grezze.append(dict(g=g_and, data=d_sx, cella=sx, match=cc[i], inverti=False))
                grezze.append(dict(g=g_rit, data=d_dx, cella=dx, match=cc[i], inverti=True))
            else:
                c = next((c for c, k in dopo + prima if k in ("ris", "ora")), "")
                grezze.append(dict(g=g_and, data=d_sx, cella=c, match=cc[i], inverti=False))
    div = dividi_squadre(sorted({x["match"] for x in grezze}))
    partite, scarti = [], []
    for x in grezze:
        if x["match"] not in div: scarti.append("partita non leggibile: " + x["match"]); continue
        a, b = div[x["match"]]
        if x["inverti"]: a, b = b, a
        p = {"giornata": x["g"], "data": x["data"], "casa": a, "ospite": b, "risultato": ""}
        k = tipo_cella(x["cella"])
        if k == "ris":
            p["risultato"], es = ris_di(x["cella"])
            if es: p["esito"] = es
        elif k == "ora":
            m = RX_ORA.match(x["cella"]); p["ora"] = f"{int(m.group(1)):02d}:{m.group(2)}"
        partite.append(p)
    return partite, scarti


# ---------------------------------------------------------------- tabellone a doppia entrata
def leggi_tabellone(sec):
    """{(casa, ospite): 'g-g'} e l'elenco delle squadre (nomi delle righe)."""
    for t in tabelle(sec):
        if "Sfondo" not in t and "––" not in t: continue
        nomi, M = [], {}
        rr = [r for r in righe(t) if r]
        for celle in rr:
            nome = pulisci(celle[0])
            vals = [pulisci(c) for c in celle[1:]]
            if not nome or not vals: continue
            nomi.append((nome, vals))
        n = len(nomi)
        if n < 4 or any(len(v) != n for _, v in nomi): continue
        squadre = [x for x, _ in nomi]
        for i, (casa, vals) in enumerate(nomi):
            for j, v in enumerate(vals):
                if i == j: continue
                if tipo_cella(v) == "ris": M[(casa, squadre[j])] = ris_di(v)[0]
        return squadre, M
    return None, None


# ---------------------------------------------------------------- classifica
def classifica_da(partite, nomi, ids, penalita=None):
    tab = {n: dict(squadra=n, g=0, v=0, n=0, p=0, gf=0, gs=0) for n in nomi}
    for p in partite:
        if not p.get("risultato"): continue
        a, b = map(int, p["risultato"].split("-"))
        for t, f, s in ((p["casa"], a, b), (p["ospite"], b, a)):
            r = tab[t]; r["g"] += 1; r["gf"] += f; r["gs"] += s
            r["v" if f > s else "n" if f == s else "p"] += 1
    pen = penalita or {}
    pt = lambda r: 3 * r["v"] + r["n"] - pen.get(r["squadra"], 0)
    rows = sorted(tab.values(), key=lambda r: (-pt(r), -(r["gf"] - r["gs"]), -r["gf"], r["squadra"]))
    out = []
    for i, r in enumerate(rows, 1):
        x = {"pos": i, "squadra": r["squadra"], "id": ids.get(r["squadra"]), "punti": pt(r), "g": r["g"], "v": r["v"],
             "n": r["n"], "p": r["p"], "gf": r["gf"], "gs": r["gs"]}
        if pen.get(r["squadra"]): x["penalita"] = pen[r["squadra"]]
        out.append(x)
    return out


def classifica_pagina(sec):
    """Righe (punti, g, v, n, p, gf, gs) della tabella 'Classifica' della pagina, per il confronto."""
    c = sezione(sec, "Classifica")
    if not c: return []
    c = senza_note(c)
    rx = re.compile(r"'''\s*(-?\d+)\s*'''\s*\|\|\s*(\d+)\s*\|\|\s*(\d+)\s*\|\|\s*(\d+)\s*\|\|\s*(\d+)\s*\|\|\s*(\d+)\s*\|\|\s*(\d+)")
    return [tuple(map(int, m.groups())) for m in rx.finditer(c)]


def confronta(cl, pag):
    if not pag: return "la pagina non ha una classifica leggibile"
    nostra = Counter((r["punti"], r["g"], r["v"], r["n"], r["p"], r["gf"], r["gs"]) for r in cl)
    if nostra == Counter(pag): return "uguale a quella della pagina"
    gp, gn = sum(x[1] for x in pag), sum(r["g"] for r in cl)
    if gp != gn: return f"la classifica della pagina è aggiornata a un altro turno ({gp // 2} partite contro {gn // 2}): uso quella calcolata"
    return "DIVERSA da quella della pagina a parità di partite (penalizzazioni o errori): uso quella calcolata"


# ---------------------------------------------------------------- controlli
def controlla(partite, n_sq, oggi):
    err = []
    squadre = {p["casa"] for p in partite} | {p["ospite"] for p in partite}
    if len(squadre) != n_sq: err.append(f"{len(squadre)} squadre invece di {n_sq}")
    perg = {}
    for p in partite:
        if not p.get("data"): err.append(f"partita senza data: {p['casa']}-{p['ospite']}")
        perg.setdefault(p["giornata"], []).append(p)
        if p.get("risultato") and p.get("data") and p["data"] > oggi:
            err.append(f"risultato su una partita futura: {p['casa']}-{p['ospite']} del {p['data']}")
    for g, L in sorted(perg.items()):
        c = Counter([p["casa"] for p in L] + [p["ospite"] for p in L])
        doppie = [s for s, n in c.items() if n > 1]
        if doppie: err.append(f"giornata {g}: squadre due volte ({', '.join(doppie)})")
        if len(L) > n_sq // 2: err.append(f"giornata {g}: {len(L)} partite")
    coppie = Counter((p["casa"], p["ospite"]) for p in partite)
    rip = [k for k, n in coppie.items() if n > 1]
    if rip: err.append(f"coppie ripetute: {rip[:3]}")
    return err


def attribuzione(titolo, rev, licenza):
    url = "https://it.wikipedia.org/wiki/" + titolo.replace(" ", "_")
    return {"fonte": url, "fonte_titolo": titolo, "fonte_rev": rev, "licenza": licenza,
            "fonte_autori": url.replace("/wiki/", "/w/index.php?title=") + "&action=history"}


# ---------------------------------------------------------------- costruzione dei gironi
def girone_calendario(cfg, testo, rev, lic, oggi):
    sec = sezione(testo, cfg["sezione"]) if cfg.get("sezione") else testo
    if sec is None: return None, ["sezione non trovata: " + cfg["sezione"]]
    sec = senza_note(sec)
    cal = sezione(sec, "Calendario") or sec
    anno0 = int(cfg["stagione"][:4])
    partite, scarti = leggi_calendario(cal, anno0)
    err = controlla(partite, cfg["squadre"], oggi.isoformat())
    if len(partite) != cfg["squadre"] * (cfg["squadre"] - 1):
        err.append(f"{len(partite)} partite invece di {cfg['squadre'] * (cfg['squadre'] - 1)}")
    if err: return None, scarti + err
    ids = cfg.get("alias", {})
    nomi = sorted({p["casa"] for p in partite} | {p["ospite"] for p in partite})
    manca = [a for a in ids if a not in nomi]
    if manca: return None, scarti + [f"squadre FVG non trovate nella pagina: {manca}"]
    for p in partite:
        p["id_casa"] = ids.get(p["casa"]); p["id_ospite"] = ids.get(p["ospite"])
    partite.sort(key=lambda p: (p["giornata"], p["data"] or "", p["casa"]))
    cl = classifica_da(partite, nomi, ids)
    giocate = [p["giornata"] for p in partite if p["risultato"]]
    g = {"gid": cfg["gid"], "sport": "calcio", "girone": cfg["girone"], "categoria": cfg["categoria"], "genere": cfg["genere"],
         "stagione": cfg["stagione"], "comitato": cfg["comitato"], **attribuzione(cfg["pagina"], rev, lic),
         "aggiornato": oggi.isoformat(), "giornata": max(giocate) if giocate else None, "calcolata": True,
         "nota_parziale": "classifica calcolata dai risultati della pagina (3 punti a vittoria, poi differenza reti e gol fatti): eventuali penalizzazioni non sono considerate.",
         "nota": "risultati da Wikipedia (CC BY-SA 4.0), anche con qualche giorno di ritardo",
         "classifica": cl, "partite": partite, "auto": "libero", "differita": True}
    info = scarti + [f"{len(partite)} partite, {len(giocate)} con risultato, classifica {confronta(cl, classifica_pagina(sec))}"]
    return g, info


def girone_tabellone(cfg, testo, rev, lic, oggi, attuale):
    if not attuale: return None, ["nessun girone con questo gid nell'app: il tabellone non ha le date, non lo uso da solo"]
    sec = senza_note(testo)
    ris = sezione(sec, "Risultati") or sec
    nomi, M = leggi_tabellone(ris)
    if not nomi: return None, ["tabellone non trovato"]
    al = cfg.get("alias", {})
    senza = [n for n in nomi if n not in al]
    if senza: return None, [f"squadre della pagina senza id (aggiungerle agli alias): {senza}"]
    if len(nomi) != cfg["squadre"]: return None, [f"{len(nomi)} squadre invece di {cfg['squadre']}"]
    ids_pag = {al[n] for n in nomi}
    ids_app = {r.get("id") for r in attuale.get("classifica", [])}
    if ids_pag != ids_app: return None, [f"squadre diverse da quelle del girone dell'app: {sorted(ids_pag ^ ids_app)}"]
    W = {(al[a], al[b]): v for (a, b), v in M.items()}
    o = oggi.isoformat()
    nuovo = copy.deepcopy(attuale)
    mancano, diversi, futuri, aggiunti = [], [], [], 0
    coppie = Counter((p.get("id_casa"), p.get("id_ospite")) for p in nuovo["partite"])
    if any(n > 1 for n in coppie.values()) or len(coppie) != len(nomi) * (len(nomi) - 1):
        return None, ["il calendario dell'app non ha esattamente una partita per coppia casa-ospite"]
    for p in nuovo["partite"]:
        k = (p.get("id_casa"), p.get("id_ospite")); w = W.get(k); r = p.get("risultato") or ""
        if r and not w: mancano.append(f"{p['casa']}-{p['ospite']} {r}")
        elif r and w and r != w: diversi.append(f"{p['casa']}-{p['ospite']}: app {r}, pagina {w}")
        elif w and not r:
            if (p.get("data") or "9999") > o: futuri.append(f"{p['casa']}-{p['ospite']} ({p.get('data')})")
            else:
                p["risultato"] = w; aggiunti += 1
                for x in ("rinviata", "provvisorio"): p.pop(x, None)
        if w and p.get("provvisorio"): p.pop("provvisorio", None)
    if mancano: return None, [f"la pagina è meno aggiornata dell'app: {len(mancano)} risultati mancanti (es. {mancano[:3]})"]
    if diversi: return None, [f"risultati diversi tra pagina e app, non decido io: {diversi[:5]}"]
    if futuri: return None, [f"risultati su partite che nel calendario sono future (spostate?): {futuri[:5]}"]
    err = controlla(nuovo["partite"], cfg["squadre"], o)
    if err: return None, err
    nomi_app = {r.get("id"): r["squadra"] for r in attuale["classifica"]}
    pen = {r["squadra"]: r["penalita"] for r in attuale["classifica"] if r.get("penalita")}
    cl = classifica_da(nuovo["partite"], sorted(nomi_app.values()), {v: k for k, v in nomi_app.items()}, pen)
    giocate = [p["giornata"] for p in nuovo["partite"] if p.get("risultato")]
    for k in ("sospeso", "classifica_provvisoria"): nuovo.pop(k, None)
    nuovo.update(attribuzione(cfg["pagina"], rev, lic))
    nuovo.update({"aggiornato": max(o, attuale.get("aggiornato") or o), "giornata": max(giocate) if giocate else None,
                  "calcolata": True, "classifica": cl, "auto": "libero", "differita": True,
                  "nota": "risultati da Wikipedia (CC BY-SA 4.0); giornate, date e campi dal calendario ufficiale già pubblicato, non più aggiornato (anticipi e rinvii decisi dopo il 29/11/2026 possono mancare)",
                  "nota_parziale": "classifica calcolata dai risultati (3 punti a vittoria, poi differenza reti e gol fatti): eventuali penalizzazioni decise dopo il 29/11/2026 non sono considerate."})
    return nuovo, [f"{aggiunti} risultati nuovi dalla pagina, {len(giocate)} in tutto; classifica {confronta(cl, classifica_pagina(sec))}"]


def risultati_di(g):
    return sum(1 for p in g.get("partite", []) if p.get("risultato"))


def main():
    a = sys.argv[1:]
    prova = "--prova" in a
    solo = set(a[a.index("--solo") + 1].split(",")) if "--solo" in a else None
    da_file = a[a.index("--da-file") + 1] if "--da-file" in a else None
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    dati = json.load(open(DATI, encoding="utf-8"))
    per_gid = {g["gid"]: i for i, g in enumerate(dati)}
    oggi = oggi_roma()
    testi, cambi = {}, 0
    for c in cfg["gironi"]:
        if solo and c["gid"] not in solo: continue
        print(f"== {c['gid']} <- {c['pagina']}", flush=True)
        try:
            if c["pagina"] not in testi:
                if testi and not da_file: time.sleep(PAUSA)
                testi[c["pagina"]] = leggi_pagina(c["pagina"], da_file)
            testo, rev, _ = testi[c["pagina"]]
            print(f"   pagina modificata il {rev}")
            att = dati[per_gid[c["gid"]]] if c["gid"] in per_gid else None
            if c["tipo"] == "calendario": g, info = girone_calendario(c, testo, rev, cfg["licenza"], oggi)
            else: g, info = girone_tabellone(c, testo, rev, cfg["licenza"], oggi, att)
        except Exception as e:
            print("   ERRORE", type(e).__name__, e); continue
        for x in info: print("   " + x)
        if not g: print("   -> non scritto"); continue
        if att and att.get("auto") not in ("libero", None) and not att.get("sospeso"):
            print(f"   -> non scritto: il girone attuale ha una fonte attiva ({att.get('auto')})"); continue
        if att and risultati_di(g) < risultati_di(att):
            print(f"   -> non scritto: meno risultati ({risultati_di(g)}) di quelli pubblicati ({risultati_di(att)})"); continue
        if att:
            prima = {k: v for k, v in att.items() if k != "aggiornato"}
            dopo = {k: v for k, v in g.items() if k != "aggiornato"}
            if prima == dopo: print("   -> invariato"); continue
            if att.get("aggiornato") and g["aggiornato"] < att["aggiornato"]: g["aggiornato"] = att["aggiornato"]
            dati[per_gid[c["gid"]]] = g
        else:
            dati.append(g); per_gid[c["gid"]] = len(dati) - 1
        cambi += 1
        print(f"   -> scritto ({'sostituisce il girone ' + str(att.get('auto')) if att else 'girone nuovo'})")
    try:
        from abbinamenti import applica_comuni
        applica_comuni([g for g in dati if g.get("auto") == "libero"])
    except Exception as e:
        print("abbinamenti ai comuni non applicati:", e)
    out = "/tmp/risultati_prova.json" if prova else DATI
    if cambi or prova:
        json.dump(dati, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"gironi cambiati: {cambi} -> {out if (cambi or prova) else 'nessun file scritto'}")


if __name__ == "__main__":
    try: main()
    except Exception as e: print("ERRORE generale", type(e).__name__, e)
