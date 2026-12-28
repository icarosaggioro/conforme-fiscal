"""Prova de viabilidade: a calculadora 1.7.2 serve de gabarito reproduzivel?

Roda os mesmos casos em dois processos Java distintos, duas vezes em cada um,
compara as respostas e confere identidades aritmeticas de forma independente.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("CALC_SRC", RAIZ / "oraculo-src"))
JAVA = os.environ.get("CALC_JAVA", "java")
PORTA = 18080
URL = f"http://127.0.0.1:{PORTA}/api/calculadora"
SAIDA = Path(__file__).resolve().parent / "resultado"
COMMIT = "f1eebd7ce3157423b1a6aaca7dc1d6c3395452c4"


def post(caminho, corpo):
    req = urllib.request.Request(URL + caminho, json.dumps(corpo).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        texto = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(texto)
        except ValueError:
            return e.code, {"texto": texto}


def operacao(data, itens):
    return {"id": "prova", "versao": "1.0.0", "dhFatoGerador": data,
            "municipio": 4314902, "uf": "RS", "itens": itens}


def item(base, nominais=True, n=1, **extra):
    it = {"numero": n, "ncm": "84713012", "cst": "000", "cClassTrib": "000001",
          "baseCalculo": base, "quantidade": 1, "unidade": "UN"}
    if nominais:
        it["aliquotasNominais"] = {"cbs": 8.8, "ibsEstadual": 0.05, "ibsMunicipal": 0.05}
    it.update(extra)
    return it


D26, D27 = "2026-06-10T10:00:00-03:00", "2027-03-10T10:00:00-03:00"
D26F, D27I = "2026-12-31T23:59:59-03:00", "2027-01-01T00:00:00-03:00"


def casos():
    doc = (SRC / "docs/exemplos.md").read_text(encoding="utf-8")
    blocos = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", doc, re.S)
              if '"itens"' in b and '"dhFatoGerador"' in b]
    c = {"doc_exemplo_oficial": blocos[0]}
    for v in ("0.01", "1.00", "5.00", "12.00", "14.00", "100.00", "999999.99"):
        c[f"2026_base_{v}"] = operacao(D26, [item(float(v), False)])
    c["2026_dois_itens_14"] = operacao(D26, [item(14.0, False), item(14.0, False, 2)])
    c["2026_total_changelog"] = operacao(D26, [item(2315.79, False), item(690.52, False, 2)])
    for v in ("0.01", "12.00", "100.00", "1234.56"):
        c[f"2027_base_{v}"] = operacao(D27, [item(float(v))])
    c["fronteira_2026_fim"] = operacao(D26F, [item(100.0, False)])
    c["fronteira_2027_inicio"] = operacao(D27I, [item(100.0)])
    c["erro_2026_com_nominais"] = operacao(D26, [item(100.0)])
    c["erro_2027_sem_nominais"] = operacao(D27, [item(100.0, False)])
    c["erro_ncm_inexistente"] = operacao(D26, [item(100.0, False, ncm="99999999")])
    c["erro_cst_invalido"] = operacao(D26, [item(100.0, False, cst="999")])
    c["erro_base_negativa"] = operacao(D26, [item(-1.0, False)])
    c["red60_2027"] = operacao(D27, [item(1200.0, ncm=None, nbs="122011200",
                                          cst="200", cClassTrib="200028")])
    return c


class Servidor:
    def __enter__(self):
        SAIDA.mkdir(parents=True, exist_ok=True)
        self.log = open(SAIDA / "servidor.log", "ab")
        t = time.time()
        self.p = subprocess.Popen(
            [JAVA, "-Dspring.profiles.active=offline", "-jar", "target/api-regime-geral.jar",
             f"--server.port={PORTA}", "--server.address=127.0.0.1",
             "--management.server.port=19101", "--management.server.address=127.0.0.1"],
            cwd=SRC, stdout=self.log, stderr=subprocess.STDOUT)
        while time.time() - t < 120:
            if self.p.poll() is not None:
                raise SystemExit(f"servidor caiu: {self.p.returncode}; veja servidor.log")
            try:
                urllib.request.urlopen(URL + "/dados-abertos/versao", timeout=3)
                break
            except urllib.error.HTTPError:
                break
            except OSError:
                time.sleep(0.5)
        else:
            self.p.terminate()
            raise SystemExit("servidor nao subiu em 120 s")
        self.subida = time.time() - t
        return self

    def __exit__(self, *_):
        self.p.terminate()
        self.p.wait(30)
        self.log.close()


def rodada(cs):
    return {k: post("/observabilidade/regime-geral", v) for k, v in cs.items()}


def canon(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


def confere(nome, entrada, resposta):
    """Recalcula sem usar a calculadora; devolve (verificacoes, falhas)."""
    n, falhas = 0, []
    cent = Decimal("0.01")
    soma = Decimal(0)
    for obj in resposta.get("objetos", []):
        g = ((obj.get("tribCalc") or {}).get("IBSCBS") or {}).get("gIBSCBS")
        if not g:
            continue
        base = Decimal(g["vBC"])
        partes = [("gCBS", "pCBS", "vCBS"), ("gIBSUF", "pIBSUF", "vIBSUF"),
                  ("gIBSMun", "pIBSMun", "vIBSMun")]
        for grupo, p, v in partes:
            b = g[grupo]
            aliq = Decimal((b.get("gRed") or {}).get("pAliqEfet", b[p]))
            esperado = (base * aliq / 100).quantize(cent, ROUND_HALF_EVEN)
            n += 1
            if esperado != Decimal(b[v]):
                falhas.append(f"{nome}: {v} {b[v]} != {esperado}")
        n += 1
        if Decimal(g["vIBS"]) != Decimal(g["gIBSUF"]["vIBSUF"]) + Decimal(g["gIBSMun"]["vIBSMun"]):
            falhas.append(f"{nome}: vIBS nao fecha")
        soma += Decimal(g["gCBS"]["vCBS"])
    tot = (((resposta.get("total") or {}).get("tribCalc") or {}).get("IBSCBSTot") or {})
    if tot:
        n += 1
        if Decimal(tot["gCBS"]["vCBS"]) != soma:
            falhas.append(f"{nome}: total CBS {tot['gCBS']['vCBS']} != {soma}")
    return n, falhas


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verificar_pasta(pasta):
    """Confere um corpus gravado; devolve (casos, verificacoes, falhas)."""
    man = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))
    corpus = json.loads((pasta / "corpus.json").read_text(encoding="utf-8"))
    falhas = [] if sha(pasta / "corpus.json") == man["sha256_corpus"] else ["hash do corpus"]
    if len(corpus) != man["casos"]:
        falhas.append("quantidade de casos")
    anterior = man.get("complementa")
    if anterior and sha(RAIZ / anterior["corpus"]) != anterior["sha256"]:
        falhas.append(f"corpus complementado: {anterior['corpus']}")
    total = 0
    for k, c in corpus.items():
        n, f = confere(k, c["entrada"], c["saida"])
        total += n
        falhas += f
    return len(corpus), total, falhas


def verificar():
    """Confere o corpus original e os lotes gravados, sem Java e sem rede."""
    pastas = [SAIDA] + sorted(m.parent for m in SAIDA.glob("lote-*/manifesto.json"))
    ok, casos_total, total = True, 0, 0
    for pasta in pastas:
        n, t, falhas = verificar_pasta(pasta)
        nome = "original" if pasta == SAIDA else pasta.name
        print(f"{nome}: casos {n}; verificacoes {t}; falhas {falhas}")
        ok, casos_total, total = ok and not falhas, casos_total + n, total + t
    print(f"total: casos {casos_total}; verificacoes {total}; {'ok' if ok else 'COM FALHAS'}")
    return 0 if ok else 1


def main():
    cs = casos()
    with Servidor() as s1:
        a, b = rodada(cs), rodada(cs)
        t1 = s1.subida
        versao = None
        try:
            versao = json.loads(urllib.request.urlopen(URL + "/dados-abertos/versao", timeout=10).read())
        except Exception as e:  # informativo
            versao = repr(e)
    with Servidor() as s2:
        c, d = rodada(cs), rodada(cs)
        t2 = s2.subida
    instaveis = [k for k in cs if len({canon(x[k]) for x in (a, b, c, d)}) > 1]
    total, falhas = 0, []
    for k in cs:
        n, f = confere(k, cs[k], a[k][1])
        total += n
        falhas += f
    (SAIDA / "corpus.json").write_text(
        json.dumps({k: {"entrada": cs[k], "http": a[k][0], "saida": a[k][1]} for k in cs},
                   ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    manifesto = {
        "origem": "https://github.com/ReceitaFederal/calculadora-rtc-regime-regular",
        "commit": COMMIT, "versao": versao, "casos": len(cs),
        "sha256_corpus": sha(SAIDA / "corpus.json"),
        "sha256_banco_local": sha(SRC / "calculadora/db/calculadora-pro.db"),
        "sha256_jar_local": sha(SRC / "target/api-regime-geral.jar")}
    (SAIDA / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("versao", versao)
    print(f"subida {t1:.1f}s / {t2:.1f}s; casos {len(cs)}; instaveis {instaveis}")
    print(f"verificacoes independentes {total}; falhas {falhas}")
    for k, (st, r) in a.items():
        est = [(o.get("estadoItem"), [e.get("code") for e in o.get("erros", [])])
               for o in r.get("objetos", [])]
        tot = (((r.get("total") or {}).get("tribCalc") or {}).get("IBSCBSTot") or {})
        print(k, st, est, "CBS", (tot.get("gCBS") or {}).get("vCBS"), "IBS",
              (tot.get("gIBS") or {}).get("vIBS"), "" if r.get("objetos") else str(r)[:200])


if __name__ == "__main__":
    if "--verificar" in sys.argv:
        raise SystemExit(verificar())
    main()
