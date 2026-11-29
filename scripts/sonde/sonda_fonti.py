"""Sonda: verifica da GitHub Actions quali fonti ufficiali sono leggibili senza AI e stampa un estratto nel log.
Non modifica nessun dato."""
import io, re, sys, json, time
import html as html_mod
import requests
S = requests.Session(); S.headers["User-Agent"] = "SportFVG/1.0 (app non ufficiale; sonda fonti)"

def titolo(t): print("\n" + "=" * 8, t, "=" * 8, flush=True)

def pdf_testo(url, righe=80, cerca=None):
    import pdfplumber
    r = S.get(url, timeout=60); r.raise_for_status()
    with pdfplumber.open(io.BytesIO(r.content)) as pdf:
        print("pagine:", len(pdf.pages))
        testo = "\n".join((p.extract_text() or "") for p in pdf.pages[:12])
    lines = testo.splitlines()
    if cerca:
        idx = [i for i, l in enumerate(lines) if re.search(cerca, l, re.I)]
        print("righe con", cerca, ":", len(idx))
        for i in idx[:3]:
            print("\n".join("   | " + l for l in lines[max(0, i - 2):i + 25]))
            print("   ...")
    else:
        print("\n".join("   | " + l for l in lines[:righe]))

def media(base, q, n=5):
    u = f"{base}/wp-json/wp/v2/media?search={q}&per_page={n}&_fields=date,source_url"
    r = S.get(u, timeout=30); r.raise_for_status()
    return r.json()

def pagina(url, n=1500, cerca=None):
    r = S.get(url, timeout=30)
    print("HTTP", r.status_code, "byte", len(r.content), "tipo", r.headers.get("content-type"))
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", r.text, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t); t = re.sub(r"\s+", " ", t)
    if cerca:
        m = re.search(cerca, t, re.I); print("trovato" if m else "NON trovato", cerca)
        if m: print("   ", t[max(0, m.start() - 200):m.start() + n])
    else:
        print("   ", t[:n])

prove = sys.argv[1:] or ["basket", "calcio", "minori"]
# "media=<sito>|<parole>[|<dopo AAAA-MM-GG>]": elenco completo dei file dell'archivio WordPress che contengono le parole
# (es. media=https://friuliveneziagiulia.fip.it|Spostamenti|2026-09-01)
for x in [x[6:] for x in prove if x.startswith("media=")]:
    base, q, *dopo = x.split("|")
    titolo(f"MEDIA {base} '{q}'")
    try:
        pagina_n, tot = 1, 0
        while pagina_n < 6:
            par = {"search": q.replace("+", " "), "per_page": 100, "page": pagina_n, "_fields": "date,source_url,title"}
            if not q: par.pop("search")
            if dopo and dopo[0]: par["after"] = dopo[0] + "T00:00:00"
            if len(dopo) > 1: par["mime_type"] = dopo[1]
            r = S.get(f"{base}/wp-json/wp/v2/media", params=par, timeout=30)
            if r.status_code == 400: break
            r.raise_for_status(); js = r.json()
            for m in js: print(m["date"], m["source_url"])
            tot += len(js)
            if len(js) < 100: break
            pagina_n += 1; time.sleep(1)
        print("totale:", tot)
    except Exception as e: print("ERRORE", e)
    time.sleep(1)
# "righe=<url PDF LND>": stampa le righe come le legge scripts/calcio.py (colonne separate) dalla sezione RISULTATI
# e, per ogni gara riconosciuta, categoria/girone/giornata assegnati dal parser: serve a controllare il parser sul CU reale
for u in [x[6:] for x in prove if x.startswith("righe=")]:
    titolo("RIGHE calcio.py " + u)
    try:
        sys.path.insert(0, "scripts"); import calcio
        righe = calcio.pdf_righe(u)
        dentro = False
        for l in righe:
            if l.upper().startswith("RISULTATI GARE"): dentro = True
            if dentro: print("   |", l)
        com, gare = calcio.leggi_cu(u)
        print("comitato:", com)
        for g in gare: print("   >", calcio.classifica_cat(g[0]), "| gir", g[1], g[2], g[3], "|", g[4], "|", g[5], "-", g[6], g[7], g[8])
    except Exception as e: print("ERRORE", e)
# "tutte=<url PDF>[@@<regex>[@@<n>]]": righe come le legge scripts/calcio.py (colonne separate), tutte o <n> (predefinito
# 400) a partire dalla prima riga che corrisponde alla regex (",," = "|"): per vedere il formato di un CU nuovo
for x in [x[6:] for x in prove if x.startswith("tutte=")]:
    u, rx, n = (x.split("@@") + ["", ""])[:3]; titolo("TUTTE " + u + " " + rx)
    try:
        sys.path.insert(0, "scripts"); import calcio
        righe = calcio.pdf_righe(u); print("righe:", len(righe))
        i0 = next((i for i, l in enumerate(righe) if re.search(rx.replace(",,", "|"), l, re.I)), 0) if rx else 0
        for l in righe[i0:i0 + int(n or 400)]: print("   |", l)
    except Exception as e: print("ERRORE", e)
# "pagpdf=<url PDF>@@<n>": pagina n (da 1) del PDF: testo di extract_text e parole con la posizione x (per le colonne)
for x in [x[7:] for x in prove if x.startswith("pagpdf=")]:
    u, n = x.split("@@"); titolo("PAGPDF " + u + " pagina " + n)
    try:
        import pdfplumber
        r = S.get(u, timeout=60); r.raise_for_status()
        with pdfplumber.open(io.BytesIO(r.content)) as pdf:
            pg = pdf.pages[int(n) - 1]; print("larghezza", pg.width)
            print(pg.extract_text())
            for w in pg.extract_words(): print("   w", round(w["top"]), round(w["x0"]), round(w["x1"]), w["text"])
    except Exception as e: print("ERRORE", e)
# "html=<url>|<regex>": i pezzi dell'HTML grezzo che corrispondono (es. i valori delle <option> di un filtro)
for x in [x[5:] for x in prove if x.startswith("html=")]:
    u, rx = x.split("|", 1)
    rx, _, lung = rx.partition("@@")  # "html=<url>|<regex>@@<caratteri>": estratti più lunghi (default 400)
    lung = int(lung or 400)
    titolo("HTML " + u + " /" + rx + "/")
    try:
        t = S.get(u, timeout=60).text
        ms = list(re.finditer(rx, t, re.I | re.S))
        print("byte:", len(t), "corrispondenze:", len(ms))
        for m in ms[:40 if lung <= 400 else 3]: print("   |", t[m.start():m.start() + lung].replace("\n", " ")[:lung])
    except Exception as e: print("ERRORE", e)
    time.sleep(1.5)
# "cerca=<url PDF o ZIP>|<regex>": nel PDF (o nei PDF dello ZIP il cui nome contiene la regex del file, dopo "@")
# stampa le righe attorno a ogni corrispondenza, es. cerca=https://.../CU-50.pdf|VARIAZIONI GARE
for x in [x[6:] for x in prove if x.startswith("cerca=")]:
    u, rx = x.split("|", 1)
    rx, _, rxf = rx.partition("@")
    titolo("CERCA " + u + " /" + rx + "/" + (" file /" + rxf + "/" if rxf else ""))
    try:
        import pdfplumber, zipfile
        dati = S.get(u, timeout=90).content
        files = [(u, dati)]
        if u.lower().endswith(".zip"):
            z = zipfile.ZipFile(io.BytesIO(dati))
            for n in z.namelist(): print("  file:", n, z.getinfo(n).file_size)
            files = [(n, z.read(n)) for n in z.namelist() if n.lower().endswith(".pdf") and (not rxf or re.search(rxf, n, re.I))]
        for n, b in files[:6]:
            with pdfplumber.open(io.BytesIO(b)) as pdf:
                lines = [l for pg in pdf.pages for l in (pg.extract_text() or "").splitlines()]
            idx = [i for i, l in enumerate(lines) if re.search(rx, l, re.I)]
            print("---", n, "righe", len(lines), "corrispondenze", len(idx))
            fatto = -1
            for i in idx[:8]:
                if i <= fatto: continue
                print("\n".join("   | " + l for l in lines[max(0, i - 2):i + 50])); print("   ..."); fatto = i + 50
    except Exception as e: print("ERRORE", e)
    time.sleep(1)
# "pagina=<url>|<regex>": testo della pagina (senza tag) a partire dalla prima corrispondenza, 5000 caratteri
for x in [x[7:] for x in prove if x.startswith("pagina=")]:
    u, rx = x.split("|", 1)
    titolo("PAGINA " + u)
    try: pagina(u, 5000, rx)
    except Exception as e: print("ERRORE", e)
    time.sleep(1.5)
# "testo=<url PDF>": testo completo (tutte le pagine, al massimo 600 righe), per confrontare a mano dati e fonte
for u in [x[6:] for x in prove if x.startswith("testo=")]:
    titolo("TESTO " + u)
    try:
        import pdfplumber
        r = S.get(u, timeout=60); r.raise_for_status()
        with pdfplumber.open(io.BytesIO(r.content)) as pdf:
            lines = [l for p in pdf.pages for l in (p.extract_text() or "").splitlines()]
        print("\n".join("   | " + l for l in lines[:600]))
    except Exception as e: print("ERRORE", e)
# "opzioni=<url>": valori e testi dei menu <select> (es. filtro Società FIPAV: SId -> nome società)
# "loghi=<url>": righe di classifica FIPAV con l'ID società del logo (mngArea/Societa/img/<ID>/...)
for u in [x[8:] for x in prove if x.startswith("opzioni=")]:
    titolo("OPZIONI " + u)
    try:
        h = S.get(u, timeout=30).text
        for nome, corpo in re.findall(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', h, re.S | re.I):
            print("  menu", nome)
            for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', corpo, re.S | re.I):
                print("   |", v, "|", re.sub(r"\s+", " ", t).strip())
    except Exception as e: print("ERRORE", e)
for u in [x[6:] for x in prove if x.startswith("loghi=")]:
    titolo("LOGHI " + u)
    try:
        h = S.get(u, timeout=30).text
        for riga in re.findall(r"<tr.*?</tr>", h, re.S | re.I):
            m = re.search(r"Societa/img/(\d+)/", riga)
            t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", riga)).strip()
            if m or "no-image" in riga: print("   |", m.group(1) if m else "-", "|", t[:90])
    except Exception as e: print("ERRORE", e)
# "grezzo=<url>": HTML grezzo (prime 6000 battute dopo <body>, poi i link), "~" nell'URL sta per "&" (la shell del workflow non lo vuole nudo)
# "cercah=<regex>@@<url>": righe HTML grezze che contengono la regex (al massimo 60), sempre con "~" per "&"; nella regex ",," sta per "|" e "LT" per "<"
for u in [x[7:] for x in prove if x.startswith("grezzo=")]:
    u = u.replace("~", "&"); titolo("GREZZO " + u)
    try:
        r = S.get(u, timeout=40); print("HTTP", r.status_code, "byte", len(r.content), "tipo", r.headers.get("content-type"), "url finale", r.url)
        h = r.text; i = max(0, h.lower().find("<body"))
        print(h[i:i + 6000])
        links = re.findall(r'href="([^"#]+)"', h)
        print("LINK (", len(links), "):"); print("\n".join("   " + l for l in links[:150]))
    except Exception as e: print("ERRORE", e)
for x in [x[7:] for x in prove if x.startswith("cercah=")]:
    rx, u = x.split("@@", 1); u = u.replace("~", "&"); rx = rx.replace(",,", "|").replace("LT", "<"); titolo("CERCA " + rx + " IN " + u)
    try:
        h = S.get(u, timeout=40).text
        L = [l.strip() for l in re.split(r"\n|(?=<tr)|(?=<li)|(?=<div class)", h) if re.search(rx, l, re.I)]
        print("righe:", len(L)); print("\n".join("   | " + l[:400] for l in L[:60]))
    except Exception as e: print("ERRORE", e)
# "da=<regex>@@<url>": 5000 battute di HTML grezzo a partire dal primo punto che corrisponde alla regex (stessi segnaposto di cerca=)
for x in [x[3:] for x in prove if x.startswith("da=")]:
    rx, u = x.split("@@", 1); u = u.replace("~", "&"); rx = rx.replace(",,", "|").replace("LT", "<"); titolo("DA " + rx + " IN " + u)
    try:
        h = S.get(u, timeout=40).text; m = re.search(rx, h, re.I)
        print("NON trovato" if not m else h[m.start():m.start() + 5000])
    except Exception as e: print("ERRORE", e)
# "agenda=<opzioni>": esegue scripts/agenda.py in prova (le opzioni separate da virgola, es. agenda=--debug,--solo,fisi)
for x in [x[7:] for x in prove if x.startswith("agenda=")]:
    import subprocess
    titolo("AGENDA " + x)
    ops = [o for o in x.split(",") if o] or ["--prova"]
    if "--debug" not in ops and "--prova" not in ops: ops.append("--prova")
    subprocess.run([sys.executable, "scripts/agenda.py", *ops])
# "agendajson": rigenera data/agenda.json nel runner (non salva nel repository) e lo stampa tra due marcatori
if "agendajson" in prove:
    import subprocess
    titolo("AGENDA JSON")
    subprocess.run([sys.executable, "scripts/agenda.py"])
    print("@@INIZIO_AGENDA@@"); print(open("data/agenda.json", encoding="utf-8").read()); print("@@FINE_AGENDA@@")
# "date=<url>": testo della pagina attorno alle date (2026/2027 o mesi) e link a pagine evento; "~" per "&"
MESI_RX = r"(\d{1,2}(?:\s*[-–]\s*\d{1,2})?\s+(?:gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)[a-z]*\.?\s+20(?:26|27)|\d{1,2}[./]\d{1,2}[./]20(?:26|27)|20(?:26|27)-\d\d-\d\d)"
for u in [x[5:] for x in prove if x.startswith("date=")]:
    u = u.replace("~", "&"); titolo("DATE " + u)
    try:
        h = S.get(u, timeout=40).text
        t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S | re.I)
        t = html_mod.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", t)))
        t = re.sub(r"(\s*\|\s*)+", " | ", t)
        ms = list(re.finditer(MESI_RX, t, re.I))
        print("date trovate:", len(ms))
        last = -1
        for m in ms[:40]:
            if m.start() < last: continue
            print("   >", t[max(0, m.start() - 220):m.end() + 260]); last = m.end() + 260
        ev = sorted(set(re.findall(r'href="([^"]*/even[a-z]*/[^"#?]+)"', h)))
        print("link evento:", len(ev)); print("\n".join("   " + l for l in ev[:80]))
    except Exception as e: print("ERRORE", e)
# "testo2=<regex>@@<url>": 7000 battute di testo (senza tag) a partire dalla regex (",," = "|"), "~" per "&"
for x in [x[7:] for x in prove if x.startswith("testo2=")]:
    rx, u = x.split("@@", 1); u = u.replace("~", "&"); rx = rx.replace(",,", "|"); titolo("TESTO2 " + rx + " IN " + u)
    try:
        h = S.get(u, timeout=40).text
        t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S | re.I)
        t = html_mod.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", t))); t = re.sub(r"(\s*\|\s*)+", " | ", t)
        m = re.search(rx, t, re.I); print(t[m.start():m.start() + 7000] if m else "NON trovato")
        ev = sorted(set(re.findall(r'href="([^"]*/even[a-z]*/[^"#?]+)"', h))); print("link evento:", " ".join(ev[:120]))
    except Exception as e: print("ERRORE", e)
# "testa=<url>": intestazioni HTTP (cache-control, age, last-modified, etag...) e due richieste a distanza, per
# misurare la cache di GitHub Pages o capire se una pagina dichiara quando è cambiata
for u in [x[6:] for x in prove if x.startswith("testa=")]:
    titolo("TESTA " + u)
    try:
        for i in range(2):
            r = S.get(u, timeout=30, headers={"Cache-Control": "no-cache"} if i else {})
            print(f"  richiesta {i + 1}: HTTP", r.status_code, "byte", len(r.content))
            for k, v in r.headers.items():
                if k.lower() in ("cache-control", "age", "last-modified", "etag", "expires", "date", "x-cache", "x-cache-hits",
                                 "x-served-by", "via", "access-control-allow-origin", "content-type", "vary", "x-github-request-id",
                                 "x-fastly-request-id", "server"):
                    print("   ", k, ":", v)
            time.sleep(2)
    except Exception as e: print("ERRORE", e)
# "giri=<url>|<n>|<secondi>": legge la stessa pagina n volte a distanza di <secondi> (minimo 60) e stampa per ogni
# lettura l'ora, l'etag/last-modified e un'impronta del contenuto: dice dopo quanto un cambiamento si vede
for x in [x[5:] for x in prove if x.startswith("giri=")]:
    u, n, sec = (x.split("|") + ["3", "60"])[:3]
    titolo("GIRI " + u)
    import hashlib
    for i in range(min(int(n), 15)):
        try:
            r = S.get(u, timeout=30)
            print(time.strftime("%H:%M:%S"), r.status_code, r.headers.get("age"), r.headers.get("etag"),
                  r.headers.get("last-modified"), hashlib.md5(r.content).hexdigest()[:10], flush=True)
        except Exception as e: print("ERRORE", e)
        if i + 1 < int(n): time.sleep(max(60, int(sec)))
# "inertia=<url>[|<regex>]": pagine Inertia (es. gare.lnd.it, Quadro gare LND): stampa componente, chiavi delle props
# e il JSON compatto (o solo i pezzi attorno alla regex), più gli header X-Inertia-Version per le richieste successive
for x in [x[8:] for x in prove if x.startswith("inertia=")]:
    u, _, rx = x.partition("|")
    titolo("INERTIA " + u)
    try:
        r = S.get(u, timeout=30)
        h = r.text
        m = re.search(r'data-page="app" type="application/json">(.*?)</script>', h, re.S) or re.search(r'data-page="([^"]+)"', h)
        if not m: print("HTTP", r.status_code, "nessun data-page"); continue
        import html as _h
        js = json.loads(_h.unescape(m.group(1)))
        print("HTTP", r.status_code, "componente", js.get("component"), "url", js.get("url"), "versione", js.get("version"))
        props = js.get("props", {})
        print("props:", list(props))
        dump = json.dumps(props, ensure_ascii=False)
        if rx:
            for mm in list(re.finditer(rx, dump, re.I))[:12]:
                print("   |", dump[max(0, mm.start() - 300):mm.start() + 900])
        else:
            print(dump[:9000])
    except Exception as e: print("ERRORE", e)
    time.sleep(1.5)
# "maschera=<url>|<regex>[@@caratteri]": come html=, ma ogni parola che inizia con una maiuscola (nomi di persone, squadre,
# comuni) diventa "X" tranne poche parole tecniche: serve a vedere la struttura delle pagine con le designazioni senza
# stampare nel log nessun nome. Stampa al massimo 6 estratti.
PAROLE_OK = {"designazioni", "designazione", "arbitro", "arbitri", "gara", "omologata", "ufficioso", "ufficiosa", "designata",
             "disputata", "rinviata", "sospesa", "info", "data", "ora", "squadra", "campo", "gioco", "osservatore", "in", "attesa",
             "di", "conferma", "risultato", "dettagli", "impianto", "stato", "da", "disputare", "omologazione", "referto",
             "cronometrista", "segnapunti", "addetto", "secondi", "elettronico", "casa", "ospite", "giocata", "palestra"}
for x in [x[9:] for x in prove if x.startswith("maschera=")]:
    u, rx = x.split("|", 1)
    rx, _, lung = rx.partition("@@")
    lung = int(lung or 600)
    titolo("MASCHERA " + u + " /" + rx + "/")
    try:
        t = S.get(u, timeout=60).text
        ms = list(re.finditer(rx, t, re.I | re.S))
        print("byte:", len(t), "corrispondenze:", len(ms))
        for m in ms[:6]:
            pezzo = t[max(0, m.start() - lung // 2):m.start() + lung].replace("\n", " ")
            pezzo = re.sub(r"[A-ZÀ-Ý][\wÀ-ÿ'’`]*", lambda w: w.group(0) if w.group(0).lower() in PAROLE_OK else "X", pezzo)
            print("   |", pezzo)
    except Exception as e: print("ERRORE", e)
    time.sleep(1.5)
# "privacy": controllo dei dati della gara. Raccoglie IN MEMORIA i nomi delle designazioni (tooltip FIPAV della settimana
# dei portali regionale, Udine e Trieste; schede "Info" di alcune giornate fip.it), esegue volley.py e basket.py in prova
# e cerca quei nomi nei file prodotti (/tmp/risultati_prova.json, config/, data/). Stampa SOLO i conteggi, mai i nomi.
if "privacy" in prove:
    import subprocess, glob, datetime as _dt
    titolo("PRIVACY (solo conteggi)")
    nomi = set()
    lun = _dt.date.today() - _dt.timedelta(days=_dt.date.today().weekday())
    d = lun.strftime("%d%%2f%m%%2f%Y")
    for u in (f"https://friulivg.portalefipav.net/risultati-classifiche.aspx?ComitatoId=28&DataDa={d}&StatoGara=&CId=&SId=&PId=7274&btFiltro=CERCA",
              f"https://udine.federvolley.it/risultati-classifiche.aspx?DataDa={d}&StatoGara=&CId=&SId=&PId=15544&btFiltro=CERCA",
              f"https://trieste.portalefipav.net/risultati-classifiche.aspx?DataDa={d}&StatoGara=&CId=&SId=&PId=7285&btFiltro=CERCA"):
        try:
            t = html_mod.unescape(S.get(u, timeout=60).text)
            for m in re.finditer(r"arbitro:\s*([^<\n]{3,60}?)\s*(?:<|\")", t, re.I):
                n = m.group(1).strip()
                if len(n) > 4: nomi.add(n.upper())
        except Exception as e: print("ERRORE pagina FIPAV", type(e).__name__)
        time.sleep(1.5)
    try:
        cfg = json.load(open("config/basket_fip.json"))["gironi"]
        for slug, p in list(cfg.items())[:8]:
            q = {k: v for k, v in p.items() if k not in ("andata", "ritorno", "nome", "uguali")}
            for gio in (p.get("andata", 1),):
                t = S.get("https://fip.it/risultati/", params={**q, "codice_ar": 1, "giornata": gio}, timeout=60).text
                t = re.sub(r"<[^>]+>", " ", t); t = re.sub(r"\s+", " ", html_mod.unescape(t))
                for m in re.finditer(r"(?:\d\W{0,2} Arbitro|Osservatore|Cronometrista|24 secondi|Addetto referto elettronico) ([A-ZÀ-Ý' ]{4,40}?) di ", t):
                    nomi.add(m.group(1).strip().upper())
                time.sleep(1.5)
    except Exception as e: print("ERRORE pagine FIP", type(e).__name__)
    nomi = {n for n in nomi if len(n) > 5}
    print("nomi raccolti (solo in memoria):", len(nomi))
    def cerca(etichetta, files):
        trovati = 0
        for f in files:
            try: testo = open(f, encoding="utf-8", errors="ignore").read().upper()
            except OSError: continue
            trovati += sum(1 for n in nomi if n in testo)
        print(f"{etichetta}: file {len(files)}, nomi trovati {trovati}")
    for cmd in (["scripts/volley.py", "--prova"], ["scripts/basket.py", "--prova"]):
        subprocess.run([sys.executable, *cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cerca("risultato di " + cmd[0], ["/tmp/risultati_prova.json"])
    cerca("config e data", [f for f in glob.glob("config/**/*.json", recursive=True) + glob.glob("data/*.json")])
# "giro=<sport,...>": esegue nel runner gli stessi passi del Giro rapido (.github/workflows/giro-rapido.yml) sulla copia
# del repository, senza commit: serve a provarlo da un branch (workflow_dispatch funziona solo per i workflow già su main)
for x in [x[5:] for x in prove if x.startswith("giro=")]:
    import subprocess, shutil
    titolo("GIRO RAPIDO (prova) " + x)
    shutil.copy("data/risultati.json", "/tmp/risultati_prima.json")
    sport = [s for s in x.split(",") if s] or ["pallavolo", "basket", "calcio"]
    t0 = time.time()
    for s, cmd in (("pallavolo", ["scripts/volley.py", "--rapido"]), ("basket", ["scripts/basket.py", "--rapido"]),
                   ("calcio", ["scripts/calcio_live.py"] + (["--scopri"] if "scopri" in sport else []) + (["--verifica"] if "verifica" in sport else []))):
        if s in sport:
            t = time.time(); titolo("giro: " + s)
            subprocess.run([sys.executable, *cmd]); print(f"durata {s}: {time.time() - t:.0f} s", flush=True)
    titolo("giro: controlli")
    subprocess.run([sys.executable, "scripts/variazioni.py", "/tmp/risultati_prima.json", "data/risultati.json"])
    r = subprocess.run([sys.executable, "scripts/risultati_tools.py", "check", "/tmp/risultati_prima.json", "data/risultati.json"])
    print("check:", "OK" if r.returncode == 0 else f"ERRORE {r.returncode}")
    subprocess.run([sys.executable, "scripts/avvisi.py", "/tmp/risultati_prima.json", "data/risultati.json", "--prova"])
    subprocess.run([sys.executable, "scripts/tempo_reale.py", "stato", *sport])
    print(open("data/stato.json").read())
    for f in ("config/live.json", "config/calcio_lnd.json"):
        try: print("@@" + f + "@@" + open(f).read().replace("\n", " ") + "@@")
        except OSError: print(f, "assente")
    print(f"durata totale del giro: {time.time() - t0:.0f} s")
# "trova=<regex>@@<url>": tutte le corrispondenze distinte della regex nel testo grezzo (al massimo 120), "~" per "&", ",," per "|"
for x in [x[6:] for x in prove if x.startswith("trova=")]:
    rx, u = x.split("@@", 1); u = u.replace("~", "&"); rx = rx.replace(",,", "|").replace("LT", "<"); titolo("TROVA " + rx + " IN " + u)
    try:
        r = S.get(u, timeout=40); print("HTTP", r.status_code, "byte", len(r.content))
        vis = []
        for m in re.finditer(rx, r.text, re.I | re.S):
            v = m.group(0)[:400]
            if v not in vis: vis.append(v)
        print("trovate:", len(vis)); print("\n".join("   | " + v for v in vis[:120]))
    except Exception as e: print("ERRORE", e)
# "json=<url>[@@<n>]": risposta JSON (o testo) grezza, prime n battute (predefinito 8000), "~" per "&"
for x in [x[5:] for x in prove if x.startswith("json=")]:
    u, _, n = x.partition("@@"); u = u.replace("~", "&"); titolo("JSON " + u)
    try:
        r = S.get(u, timeout=40, headers={"Accept": "application/json, text/plain, */*"})
        print("HTTP", r.status_code, "byte", len(r.content), "tipo", r.headers.get("content-type"))
        print(r.text[:int(n or 8000)])
    except Exception as e: print("ERRORE", e)
# "nazionali=<opzioni>": esegue scripts/nazionali.py in prova (opzioni separate da virgola) e i controlli dei workflow
for x in [x[10:] for x in prove if x.startswith("nazionali=")]:
    import subprocess, shutil
    titolo("NAZIONALI " + x)
    ops = [o for o in x.split(",") if o]
    if "--prova" not in ops: ops.append("--prova")
    shutil.copy("data/risultati.json", "/tmp/risultati_prima.json")
    subprocess.run([sys.executable, "scripts/nazionali.py", *ops])
    subprocess.run([sys.executable, "scripts/variazioni.py", "/tmp/risultati_prima.json", "/tmp/risultati_prova.json", "--prova"])
    subprocess.run([sys.executable, "scripts/risultati_tools.py", "check", "/tmp/risultati_prima.json", "/tmp/risultati_prova.json"])
    if "--json" in x or True:
        G = [g for g in json.load(open("/tmp/risultati_prova.json")) if g.get("auto") == "naz"]
        print("@@INIZIO_NAZ@@"); print(json.dumps(G, ensure_ascii=False)); print("@@FINE_NAZ@@")
# "fipscan=<campionato>,<sesso>,<da codice girone>,<a codice girone>[,<fasi separate da :>]": portale fip.it/risultati,
# 1ª giornata di andata di ogni codice girone del FVG nell'intervallo; stampa le gare trovate (minibasket: ES, TFE, ...)
for x in [x[8:] for x in prove if x.startswith("fipscan=")]:
    sys.path.insert(0, "scripts")
    import basket as BK
    camp, sesso, da, a, *fasi = x.split(",")
    fasi = (fasi[0].split(":") if fasi else ["1", "2"])
    titolo(f"FIPSCAN {camp} {sesso} {da}-{a} fasi {fasi}")
    base = {"group": "campionati-regionali", "regione_codice": "RFR", "comitato_codice": "RFR", "sesso": sesso, "codice_campionato": camp}
    for gir in range(int(da), int(a) + 1):
        for f in fasi:
            try:
                h = BK.fip_get({**base, "codice_fase": f, "codice_girone": str(gir), "codice_ar": 1, "giornata": 1})
            except Exception as e:
                print(gir, f, "ERRORE", e); continue
            gare = BK.fip_gare(h); link = BK.fip_link(h)
            if gare or link:
                print(gir, "fase", f, "gare", len(gare), "giornate", sorted(link.get((f, str(gir)), set())), "|",
                      "; ".join(f"{g[0]} {g[1]} - {g[2]} {g[3]} [{g[5]}]" for g in gare)[:900], flush=True)
# "fipdiag=<slug,...|tutti>[@<giorni>]": per i gironi abbinati in config/basket_fip.json legge sul portale fip.it/risultati
# le giornate con gare passate (ultimi <giorni>, predefinito 21) senza risultato e confronta config e portale per numero
# gara: data, squadre, punteggio letto da fip_punteggi e testo grezzo prima della gara (per capire perché manca)
for x in [x[8:] for x in prove if x.startswith("fipdiag=")]:
    sys.path.insert(0, "scripts")
    import basket as BK, glob as _gl, datetime as _dt
    sl, _, gg = x.partition("@")
    fip = json.load(open("config/basket_fip.json"))["gironi"]
    oggi = _dt.date.today().isoformat(); da = (_dt.date.today() - _dt.timedelta(days=int(gg or 21))).isoformat()
    titolo(f"FIPDIAG {sl} da {da}")
    for f in sorted(_gl.glob("config/basket/*.json")):
        s = json.load(open(f))
        if s.get("minibasket") or (sl != "tutti" and s["slug"] not in sl.split(",")):
            continue
        p = fip.get(s["slug"])
        att = [g for g in s["gare"] if (not g[7] or BK.pari(g[7])) and da <= (g[2] or "") < oggi]
        if not p:
            print(f"\n## {s['slug']}: NON abbinato al portale ({len(att)} gare passate senza risultato)"); continue
        print(f"\n## {s['slug']}: {p.get('codice_campionato')} girone {p.get('codice_girone')} andata {p.get('andata')}, "
              f"{len(att)} gare passate senza risultato", flush=True)
        q = {k: v for k, v in p.items() if k not in ("andata", "nome", "uguali")}
        for gio in sorted({g[1] for g in att}):
            ar, n = (1, gio) if gio <= p["andata"] else (0, gio - p["andata"])
            try:
                h = BK.fip_get({**q, "codice_ar": ar, "giornata": n})
            except Exception as e:
                print("  giornata", gio, "ERRORE", e); continue
            t = BK.fip_testo(h); gare = {g[0]: g for g in BK.fip_gare(h)}; punti = BK.fip_punteggi(h)
            print(f"  giornata {gio} (ar {ar} n {n}): portale {len(gare)} gare, {len(punti)} punteggi; numeri {sorted(gare)}")
            for g in [g for g in att if g[1] == gio]:
                pg = gare.get(g[0])
                print(f"   gara {g[0]} cfg {g[2]} {g[3]} {g[4]} - {g[5]} | portale: "
                      + (f"{pg[3]} {pg[4]} {pg[1]} - {pg[2]} punti {punti.get(g[0])}" if pg else "ASSENTE"))
                m = re.search(r"\b0*%d\b" % g[0], t)
                if m:
                    print("     |", t[max(0, m.start() - 260):m.start() + 120])
# "basketprova=<opzioni separate da virgola>": esegue scripts/basket.py --prova --mostra-minibasket con le opzioni
# (es. basketprova=--scopri-minibasket,--completo) e i controlli; stampa i gironi minibasket tra @@MINI@@
for x in [x[12:] for x in prove if x.startswith("basketprova=")]:
    import subprocess, shutil
    titolo("BASKET (prova) " + x)
    shutil.copy("data/risultati.json", "/tmp/risultati_prima.json")
    subprocess.run([sys.executable, "scripts/basket.py", "--prova", "--mostra-minibasket", *[o for o in x.split(",") if o]])
    subprocess.run([sys.executable, "scripts/variazioni.py", "/tmp/risultati_prima.json", "/tmp/risultati_prova.json", "--prova"])
    r = subprocess.run([sys.executable, "scripts/risultati_tools.py", "check", "/tmp/risultati_prima.json", "/tmp/risultati_prova.json"])
    print("check:", "OK" if r.returncode == 0 else f"ERRORE {r.returncode}")
# "volleyprova=<slug>[,--completo]": esegue scripts/volley.py --prova --solo <slug> e stampa il girone tra @@VOLLEY@@
for x in [x[12:] for x in prove if x.startswith("volleyprova=")]:
    import subprocess
    slug, *ops = x.split(",")
    titolo("PALLAVOLO (prova) " + x)
    subprocess.run([sys.executable, "scripts/volley.py", "--prova", "--solo", slug, *ops])
    G = [g for g in json.load(open("/tmp/risultati_prova.json")) if g.get("gid") == "pallavolo-" + slug]
    print("@@VOLLEY@@" + json.dumps(G, ensure_ascii=False) + "@@VOLLEY@@")
for u in [x for x in prove if x.startswith("http")]:
    titolo(u)
    try:
        if u.lower().endswith(".zip"):
            import zipfile
            z = zipfile.ZipFile(io.BytesIO(S.get(u, timeout=60).content))
            for n in z.namelist(): print("  file:", n, z.getinfo(n).file_size)
            for n in [n for n in z.namelist() if n.lower().endswith(".pdf") and re.search(r"calendar", n, re.I)][:2]:
                import pdfplumber
                with pdfplumber.open(io.BytesIO(z.read(n))) as pdf:
                    t = "\n".join((pg.extract_text() or "") for pg in pdf.pages[:2])
                print("---", n); print("\n".join("   | " + l for l in t.splitlines()[:60]))
        elif u.lower().endswith(".pdf"):
            pdf_testo(u, 90)
        else:
            pagina(u, 3000)
    except Exception as e: print("ERRORE", e)
if "basket" in prove:
    titolo("FIP FVG - ultime omologazioni")
    try:
        L = media("https://friuliveneziagiulia.fip.it", "Omologazione", 6)
        for x in L: print(x["date"], x["source_url"])
        for x in L[:2]:
            titolo("PDF " + x["source_url"].rsplit("/", 1)[-1]); pdf_testo(x["source_url"], 70)
    except Exception as e: print("ERRORE", e)
if "calcio" in prove:
    titolo("LND FVG - ultimi comunicati")
    try:
        L = media("https://friuliveneziagiulia.lnd.it", "CU", 8)
        for x in L: print(x["date"], x["source_url"])
        pdfs = [x["source_url"] for x in L if x["source_url"].lower().endswith(".pdf")]
        for u in pdfs[:2]:
            titolo("PDF " + u.rsplit("/", 1)[-1]); pdf_testo(u, cerca=r"CLASSIFICA|RISULTATI")
    except Exception as e: print("ERRORE", e)
if "minori" in prove:
    for nome, url, cerca in [
        ("FITeT portale", "https://portale.fitet.org/risultati/campionati/", r"Friuli|Serie"),
        ("Federnuoto pallanuoto", "https://www.federnuoto.it/home/pallanuoto/campionati.html", r"Serie A1|Classifica"),
        ("FIR rugby", "https://www.federugby.it/", r"Serie|Classifica"),
        ("FIGH pallamano", "https://www.figh.it/", r"Serie|Classifica"),
        ("FISR hockey", "https://www.fisr.it/hockey-pista.html", r"Serie|Classifica"),
        ("Lega Volley", "https://www.legavolley.it/classifica/", r"Classifica|Prata"),
        ("Lega Volley Femminile", "https://www.legavolleyfemminile.it/classifica/", r"Talmassons|Classifica"),
        ("Lega Basket A", "https://www.legabasket.it/lba/standings", r"Trieste|Classifica"),
        ("LNP basket", "https://www.legapallacanestro.com/serie-a2/classifica", r"Classifica|Cividale"),
        ("FIBS baseball", "https://www.fibs.it/", r"Serie|Classifica"),
        ("FIB bocce", "https://www.federbocce.it/", r"Serie|Campionat"),
        ("FIPAV nazionale serie B", "https://www.federvolley.it/campionati-serie-b", r"Girone|Classifica"),
    ]:
        titolo(nome + " " + url)
        try: pagina(url, 600, cerca)
        except Exception as e: print("ERRORE", e)
        time.sleep(1)
# 1.21.0 — fonti libere del calcio (Wikipedia CC BY-SA 4.0, Wikidata CC0), API MediaWiki con User-Agent descrittivo.
# "wiki=<parole>": ricerca in it.wikipedia ("_" al posto degli spazi), titoli e data dell'ultima modifica.
# "wikitesto=<titolo>[@@<n>][@@<regex>]": wikitext della pagina (ultima revisione, data, licenza del sito); con regex
# stampa i 3 punti in cui compare (n battute ciascuno), altrimenti le prime n battute.
WUA = {"User-Agent": "Zuin-SportFVG/1.21 (https://github.com/ghibli73/sport-fvg; sonda fonti, poche richieste)"}
WAPI = "https://it.wikipedia.org/w/api.php"
for x in [x[5:] for x in prove if x.startswith("wiki=")]:
    q = x.replace("_", " "); titolo("WIKI cerca " + q)
    try:
        r = S.get(WAPI, params={"action": "query", "format": "json", "list": "search", "srsearch": q,
                                "srlimit": 15, "srprop": "timestamp|size"}, headers=WUA, timeout=30)
        print("HTTP", r.status_code)
        for v in r.json()["query"]["search"]: print("  ", v["timestamp"], v["size"], v["title"])
    except Exception as e: print("ERRORE", e)
    time.sleep(1)
for x in [x[10:] for x in prove if x.startswith("wikitesto=")]:
    t, _, resto = x.partition("@@"); n, _, rx = resto.partition("@@"); n = int(n or 6000)
    t = t.replace("_", " "); titolo("WIKI testo " + t)
    try:
        r = S.get(WAPI, params={"action": "query", "format": "json", "prop": "revisions|info", "titles": t,
                                "rvprop": "timestamp|content", "rvslots": "main", "formatversion": 2,
                                "meta": "siteinfo", "siprop": "rightsinfo", "redirects": 1}, headers=WUA, timeout=30)
        j = r.json(); print("HTTP", r.status_code, "licenza", j.get("query", {}).get("rightsinfo"))
        for p in j["query"]["pages"]:
            if p.get("missing"): print("  PAGINA MANCANTE", p.get("title")); continue
            rv = p["revisions"][0]; c = rv["slots"]["main"]["content"]
            print("  titolo", p["title"], "ultima modifica", rv["timestamp"], "battute", len(c))
            if rx:
                for m in list(re.finditer(rx, c, re.I))[:3]: print(c[max(0, m.start() - 100):m.start() + n]); print("   ...")
            else: print(c[:n])
    except Exception as e: print("ERRORE", e)
    time.sleep(1)
# "calciolibero[=<opzioni>]": esegue scripts/calcio_libero.py --prova (fonti libere, in differita) e i controlli
for x in [x for x in prove if x == "calciolibero" or x.startswith("calciolibero=")]:
    import subprocess, shutil
    titolo("CALCIO LIBERO " + x)
    ops = [o for o in x.partition("=")[2].split(",") if o] + ["--prova"]
    shutil.copy("data/risultati.json", "/tmp/risultati_prima.json")
    subprocess.run([sys.executable, "scripts/calcio_libero.py", *ops])
    subprocess.run([sys.executable, "scripts/risultati_tools.py", "check", "/tmp/risultati_prima.json", "/tmp/risultati_prova.json"])
