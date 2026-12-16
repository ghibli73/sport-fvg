"""Rete del motore di recupero (dalla 1.23.0 beta). Manuale: pipeline/agenti/recupero.md

Una fonte che non risponde non deve far perdere i risultati: si riprova, si rimanda, si riprende, ma senza mai
insistere oltre il dovuto sui portali e senza mai toccare fonti che lo vietano.

- Sessione(): come requests.Session, ma ogni richiesta
  * passa solo verso host registrati in config/fonti.json con stato "in_uso" o "ammessa" (le fonti vietate o mai
    verificate sono rifiutate con Vietata) e solo se il robots.txt dell'host la consente;
  * ha un tempo di connessione breve (CONNESSIONE s): un host spento non blocca più il giro per 60 s a pagina;
  * è ritentata (TENTATIVI volte, attese crescenti) su errori di rete, 429 e 5xx, rispettando Retry-After;
  * se un host fallisce di fila SOGLIA volte va "in pausa" (60 s, poi 2, 4, 8 minuti, al massimo 10): durante la pausa
    le richieste a quell'host sollevano subito HostGiu (con l'ora a cui riprovare) invece di aspettare.
- lavora(elementi, fai): esegue fai(x) per ogni elemento; quelli che trovano l'host in pausa tornano in coda e si
  riprovano dopo gli altri, finché c'è tempo (variabile SPORTFVG_SCADENZA, ora Unix). Restituisce gli elementi rimasti,
  che il giro successivo riprende (gli script rileggono sempre le gare ancora senza risultato).
- Alla fine (atexit) lo stato degli host è scritto in /tmp/rete_stato.json: la sentinella (scripts/recupero.py) lo usa
  per attivare le vie alternative (es. fip.it spento -> "Aggiorna basket" con i PDF del Comitato).
HostGiu e Vietata sono sottoclassi di requests.ConnectionError: il codice esistente che intercetta gli errori di rete
continua a funzionare (salta l'elemento, che resta da leggere)."""
import atexit, heapq, itertools, json, os, random, time
import urllib.robotparser
from urllib.parse import urlsplit

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTI = os.path.join(ROOT, "config", "fonti.json")
STATO = os.environ.get("SPORTFVG_RETE_STATO", "/tmp/rete_stato.json")
CONNESSIONE = 10      # secondi per aprire la connessione (prima 60)
LETTURA = 60          # secondi per ricevere la risposta
TENTATIVI = 3         # tentativi per richiesta
SOGLIA = 3            # fallimenti di fila che mettono l'host in pausa
PAUSA_MAX = 600       # secondi
MARGINE = 20          # secondi lasciati prima della scadenza per salvare


class HostGiu(requests.ConnectionError):
    def __init__(self, host, riprova, motivo=""):
        super().__init__(f"{host} non risponde ({motivo}); si riprova dopo {time.strftime('%H:%M:%S', time.gmtime(riprova))} UTC")
        self.host, self.riprova = host, riprova


class Vietata(requests.ConnectionError):
    pass


class Scaduto(requests.ConnectionError):
    pass


def scadenza():
    try:
        return float(os.environ.get("SPORTFVG_SCADENZA") or 0)
    except ValueError:
        return 0.0


def rimasto():
    """Secondi prima della scadenza (meno il margine per salvare); infinito se non c'è scadenza."""
    s = scadenza()
    return float("inf") if not s else s - MARGINE - time.time()


def _host(url):
    return (urlsplit(url).hostname or "").lower()


def _carica_fonti():
    try:
        return json.load(open(FONTI, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


_fonti = None


def regola(host):
    """Voce di config/fonti.json per l'host (anche come sottodominio di una voce), oppure None."""
    global _fonti
    if _fonti is None:
        _fonti = {}
        for f in _carica_fonti().get("fonti", []):
            for h in f.get("host", []):
                _fonti[h.lower()] = f
    h = host
    while h:
        if h in _fonti:
            return _fonti[h]
        h = h.partition(".")[2]
    return None


def consentita(url):
    """(True, "") se l'host è registrato come fonte in uso o ammessa, altrimenti (False, motivo)."""
    f = regola(_host(url))
    if f is None:
        return False, "fonte non registrata in config/fonti.json (va verificata prima dell'uso)"
    if f.get("stato") not in ("in_uso", "ammessa"):
        return False, f"fonte con stato '{f.get('stato')}': {f.get('nota', '')}".strip()
    return True, ""


class _Host:
    def __init__(self):
        self.fila = 0          # fallimenti di fila
        self.pause = 0         # pause già fatte
        self.fino = 0.0        # in pausa fino a
        self.ok = self.ko = 0
        self.ultimo = ""
        self.robots = None     # RobotFileParser, False = non letto (host giù), None = da leggere


_hosts = {}


def _h(host):
    return _hosts.setdefault(host, _Host())


def _fallito(host, motivo):
    s = _h(host)
    s.fila += 1; s.ko += 1; s.ultimo = motivo
    if s.fila >= SOGLIA:
        s.fino = time.time() + min(PAUSA_MAX, 60 * 2 ** s.pause)
        s.pause += 1; s.fila = 0
        print(f"  [rete] {host} in pausa {int(s.fino - time.time())} s: {motivo}")
        raise HostGiu(host, s.fino, motivo)


class Sessione(requests.Session):
    def __init__(self, ua=None):
        super().__init__()
        self.headers["User-Agent"] = ua or os.environ.get("SPORTFVG_UA", "SportFVG/1.0 (app non ufficiale di consultazione)")
        self.controlla_robots = True

    def _robots_ok(self, url):
        host = _host(url); s = _h(host)
        if s.robots is None:
            rp = urllib.robotparser.RobotFileParser()
            parti = urlsplit(url)
            try:
                r = self._invia("GET", f"{parti.scheme}://{parti.netloc}/robots.txt", {})
            except HostGiu:
                raise
            except requests.RequestException:
                return True   # errore non di rete: si decide alla prossima lettura
            if r.status_code >= 500:
                return True   # robots.txt irraggiungibile per errore del server: l'host è trattato come giù da _invia
            if r.status_code >= 400:
                rp.allow_all = True   # nessun robots.txt: tutto consentito (RFC 9309)
            else:
                rp.parse(r.text.splitlines())
            s.robots = rp
        return s.robots.can_fetch(self.headers["User-Agent"], url)

    def _invia(self, method, url, kw):
        host = _host(url); s = _h(host)
        kw.setdefault("timeout", (CONNESSIONE, LETTURA))
        if isinstance(kw["timeout"], (int, float)):
            kw["timeout"] = (min(CONNESSIONE, kw["timeout"]), kw["timeout"])
        motivo = ""
        for t in range(TENTATIVI):
            if s.fino > time.time():
                raise HostGiu(host, s.fino, s.ultimo or "in pausa")
            if rimasto() <= 0:
                raise Scaduto(f"tempo del giro finito prima di leggere {url}")
            try:
                r = super().request(method, url, **kw)
            except (requests.ConnectionError, requests.Timeout) as e:
                motivo = type(e).__name__
                _fallito(host, motivo)
            else:
                if r.status_code == 429 or r.status_code >= 500:
                    motivo = f"HTTP {r.status_code}"
                    try:
                        dopo = min(120, int(r.headers.get("Retry-After", "")))
                    except ValueError:
                        dopo = 0
                    _fallito(host, motivo)
                    if dopo and dopo < rimasto():
                        time.sleep(dopo); continue
                else:
                    s.fila = 0; s.pause = 0; s.ok += 1
                    return r
            attesa = min(2 ** t * 2 + random.random(), max(0.0, rimasto()))
            time.sleep(attesa)
        # dopo TENTATIVI senza successo: l'host va in pausa subito
        s.fino = time.time() + min(PAUSA_MAX, 60 * 2 ** s.pause); s.pause += 1; s.fila = 0; s.ultimo = motivo
        raise HostGiu(host, s.fino, motivo)

    def request(self, method, url, **kw):
        ok, motivo = consentita(url)
        if not ok:
            raise Vietata(f"{_host(url)}: {motivo}")
        if self.controlla_robots and not self._robots_ok(url):
            raise Vietata(f"{url}: vietato dal robots.txt dell'host")
        return self._invia(method, url, kw)


def lavora(elementi, fai, nome="elementi"):
    """Esegue fai(x) per ogni elemento. Se l'host è giù (HostGiu) l'elemento torna in coda per l'ora indicata e si
    passa agli altri; si aspetta solo quando restano soltanto elementi in attesa e c'è ancora tempo. Gli altri errori
    sono stampati e l'elemento è saltato (resta da leggere al giro successivo). -> elementi rimasti."""
    n = itertools.count()
    coda = [(0.0, next(n), x) for x in elementi]
    heapq.heapify(coda)
    rimasti, fatti = [], 0
    while coda:
        quando, _, x = heapq.heappop(coda)
        attesa = quando - time.time()
        if attesa > 0:
            if attesa > rimasto():
                rimasti.append(x); rimasti += [y for _, _, y in coda]; break
            time.sleep(attesa)
        try:
            fai(x); fatti += 1
        except HostGiu as e:
            heapq.heappush(coda, (e.riprova, next(n), x))
        except Scaduto:
            rimasti.append(x); rimasti += [y for _, _, y in coda]; break
        except Vietata as e:
            print(f"  [rete] saltato: {e}")
        except Exception as e:  # errore di questo elemento (pagina cambiata, 404...): gli altri vanno avanti
            print(f"  ! {e}")
    if rimasti:
        print(f"  [rete] da riprendere al prossimo giro: {len(rimasti)} {nome} (fonte non raggiungibile o tempo finito)")
    return rimasti


def stato():
    return {h: {"ok": s.ok, "ko": s.ko, "giu": s.ok == 0 and s.ko > 0, "in_pausa": s.fino > time.time(),
                "ultimo_errore": s.ultimo} for h, s in _hosts.items()}


@atexit.register
def _scrivi_stato():
    if not _hosts:
        return
    try:
        vecchio = json.load(open(STATO)) if os.path.exists(STATO) else {}
    except ValueError:
        vecchio = {}
    for h, v in stato().items():
        p = vecchio.get(h)
        if p:  # più script nello stesso giro: si sommano
            v = {"ok": p["ok"] + v["ok"], "ko": p["ko"] + v["ko"], "in_pausa": v["in_pausa"],
                 "ultimo_errore": v["ultimo_errore"] or p.get("ultimo_errore", "")}
            v["giu"] = v["ok"] == 0 and v["ko"] > 0
        vecchio[h] = v
    try:
        json.dump(vecchio, open(STATO, "w"), indent=1)
    except OSError:
        pass
