"""Prove del motore di recupero (scripts/rete.py, scripts/recupero.py), senza rete: python -m unittest tests/test_recupero.py"""
import datetime as dt, os, sys, time, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import requests
import rete, recupero
rete.STATO = os.devnull  # le prove non scrivono lo stato della rete


class Risposta:
    def __init__(self, codice, testo="", intestazioni=None):
        self.status_code, self.text, self.headers = codice, testo, intestazioni or {}


def finta_rete(stati):
    """stati: host -> lista di esiti (codice HTTP o 'giu'), l'ultimo si ripete."""
    chiamate = []

    def request(self, method, url, **kw):
        host = rete._host(url)
        chiamate.append(url)
        if url.endswith("/robots.txt"):
            return Risposta(200, "User-agent: *\nDisallow: /privato/\n")
        lista = stati[host]
        e = lista.pop(0) if len(lista) > 1 else lista[0]
        if e == "giu":
            raise requests.ConnectTimeout("timeout")
        return Risposta(e)
    return request, chiamate


class TestRete(unittest.TestCase):
    def setUp(self):
        rete._hosts.clear()
        rete._fonti = {"ok.test": {"stato": "in_uso"}, "giu.test": {"stato": "in_uso"},
                       "vietato.test": {"stato": "vietata", "nota": "termini"}, "lento.test": {"stato": "in_uso"}}
        self.p = [mock.patch.object(time, "sleep", lambda s: None), mock.patch.dict(os.environ, {"SPORTFVG_SCADENZA": ""})]
        for x in self.p: x.start()

    def tearDown(self):
        for x in self.p: x.stop()
        rete._fonti = None; rete._hosts.clear()

    def test_fonti_vietate_e_non_registrate(self):
        S = rete.Sessione()
        with self.assertRaises(rete.Vietata):
            S.get("https://vietato.test/x")
        with self.assertRaises(rete.Vietata):
            S.get("https://altro.test/x")

    def test_robots(self):
        req, _ = finta_rete({"ok.test": [200]})
        with mock.patch.object(requests.Session, "request", req):
            S = rete.Sessione()
            self.assertEqual(S.get("https://ok.test/pubblico").status_code, 200)
            with self.assertRaises(rete.Vietata):
                S.get("https://ok.test/privato/pagina")

    def test_host_giu_non_blocca_gli_altri(self):
        req, chiamate = finta_rete({"ok.test": [200], "giu.test": ["giu"]})
        fatti = []
        with mock.patch.object(requests.Session, "request", req):
            S = rete.Sessione()
            S.controlla_robots = False
            os.environ["SPORTFVG_SCADENZA"] = str(time.time() + rete.MARGINE + 1)  # niente tempo per attendere la pausa
            rimasti = rete.lavora(["giu.test/1", "ok.test/1", "giu.test/2", "ok.test/2"],
                                  lambda x: (S.get("https://" + x), fatti.append(x)))
        self.assertEqual(fatti, ["ok.test/1", "ok.test/2"])
        self.assertEqual(sorted(rimasti), ["giu.test/1", "giu.test/2"])
        # dopo la pausa la seconda pagina dell'host giù non viene nemmeno chiesta
        self.assertEqual(sum(1 for c in chiamate if "giu.test/2" in c), 0)
        self.assertTrue(rete.stato()["giu.test"]["giu"])

    def test_riprende_quando_l_host_torna(self):
        # giù per 3 tentativi, poi risponde: con tempo a disposizione la pagina viene letta dopo la pausa
        req, _ = finta_rete({"lento.test": ["giu", "giu", "giu", 200]})
        fatti = []
        with mock.patch.object(requests.Session, "request", req):
            S = rete.Sessione(); S.controlla_robots = False
            orologio = [1000.0]
            with mock.patch.object(time, "time", lambda: orologio[0]), \
                 mock.patch.object(time, "sleep", lambda s: orologio.__setitem__(0, orologio[0] + s)):
                os.environ["SPORTFVG_SCADENZA"] = str(orologio[0] + 600)
                rimasti = rete.lavora(["lento.test/a"], lambda x: (S.get("https://" + x), fatti.append(x)))
        self.assertEqual(rimasti, [])
        self.assertEqual(fatti, ["lento.test/a"])

    def test_503_ritentato(self):
        req, _ = finta_rete({"ok.test": [503, 200]})
        with mock.patch.object(requests.Session, "request", req):
            S = rete.Sessione(); S.controlla_robots = False
            self.assertEqual(S.get("https://ok.test/x").status_code, 200)


class TestSentinella(unittest.TestCase):
    ora = dt.datetime(2026, 12, 15, 9, 0, tzinfo=dt.timezone.utc)  # martedì

    def run_(self, ore_fa, concl="success", status="completed"):
        return {"created_at": (self.ora - dt.timedelta(hours=ore_fa)).isoformat().replace("+00:00", "Z"),
                "conclusion": concl, "status": status}

    def test_in_ritardo(self):
        self.assertTrue(recupero.decidi({"ogni_ore": 15}, [self.run_(16)], self.ora)[0])
        self.assertFalse(recupero.decidi({"ogni_ore": 15}, [self.run_(3)], self.ora)[0])

    def test_gia_in_corso(self):
        self.assertFalse(recupero.decidi({"ogni_ore": 1}, [self.run_(0, None, "queued"), self.run_(30)], self.ora)[0])

    def test_fallita_attese_crescenti(self):
        r = {"ogni_ore": 15, "riprova_min": 60}
        self.assertTrue(recupero.decidi(r, [self.run_(1.1, "failure")], self.ora)[0])
        # 3 fallimenti di fila: attesa 4 ore
        tre = [self.run_(2, "failure"), self.run_(3, "failure"), self.run_(5, "failure"), self.run_(20)]
        self.assertFalse(recupero.decidi(r, tre, self.ora)[0])
        tre[0] = self.run_(4.5, "failure")
        self.assertTrue(recupero.decidi(r, tre, self.ora)[0])

    def test_giorni_di_gara(self):
        r = {"ogni_ore": 26, "gara": {"giorni": [4, 5, 6, 0], "da_ora": 12, "a_ora": 23, "ogni_ore": 3}}
        lunedi = dt.datetime(2026, 12, 14, 15, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(recupero.ore_attese(r, lunedi), 3)
        self.assertEqual(recupero.ore_attese(r, self.ora), 26)


class TestMancanti(unittest.TestCase):
    def test_elenco(self):
        data = [{"gid": "basket-x", "sport": "basket", "aggiornato": "2026-11-20", "partite": [
            {"data": "2026-12-01", "casa": "A", "ospite": "B", "risultato": ""},
            {"data": "2026-12-02", "casa": "C", "ospite": "D", "risultato": "70-60"},
            {"data": "2026-12-03", "casa": "E", "ospite": "F", "risultato": "", "stato_gara": "rinviata"},
            {"data": "2026-12-20", "casa": "G", "ospite": "H", "risultato": ""}]},
            {"gid": "calcio-y", "sport": "calcio", "auto": "lnd", "partite": [
                {"data": "2026-12-08", "casa": "P", "ospite": "Q", "risultato": "0-0", "provvisorio": True}]}]
        live = {"gironi": {"calcio-y": {"p|q|13": {"r": "0-0", "data": "2026-11-25"}}}}
        fonti = {"fonti": [{"nome": "FIP", "sport": ["basket"], "stato": "in_uso"}, {"nome": "X", "sport": ["basket"], "stato": "vietata"}]}
        r = recupero.mancanti(data, dt.date(2026, 12, 15), fonti, live)
        self.assertEqual(r["totale"], 1)
        b = [g for g in r["gironi"] if g["gid"] == "basket-x"][0]
        self.assertEqual(b["senza_risultato"], 1)
        self.assertEqual(b["alternative"], ["FIP"])
        self.assertEqual(b["fermo_da_giorni"], 25)
        c = [g for g in r["gironi"] if g["gid"] == "calcio-y"][0]
        self.assertEqual(c["da_verificare"][0]["data_provvisorio"], "2026-11-25")


if __name__ == "__main__":
    unittest.main()
