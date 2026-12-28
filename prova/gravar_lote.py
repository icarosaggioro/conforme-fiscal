"""Grava o lote 2026-12 contra a calculadora, no mesmo formato do corpus original.

Cada caso responde a uma questao (QA-xx ou PAR-xx) e muda uma unica coisa em relacao
a um caso ja gravado, sempre que possivel. Mesma disciplina do prova.py: dois
processos Java, duas rodadas em cada, e as respostas precisam ser identicas, fora o
instante (timestamp) e a ordem dos erros.

    python prova/gravar_lote.py

Saida em prova/resultado/lote-2026-12/: corpus.json (mesmo formato do original),
manifesto.json e questoes.json (caso -> questao e o que cada leitura preveria).
"""
import json
import sys
from datetime import date

import prova
from prova import D26, D27, Servidor, canon, confere, item, operacao, rodada, sha

LOTE = "lote-2026-12"
NBS_SERVICO = dict(ncm=None, nbs="122011200", cst="200", cClassTrib="200028")
NOMINAIS = {"cbs": 8.8, "ibsEstadual": 0.05, "ibsMunicipal": 0.05}


# Campos que mudam a cada chamada. Hoje so o instante gerado nas respostas HTTP 422.
# Ficam gravados (a resposta e mantida como veio), mas nao entram na comparacao.
VOLATEIS = ("timestamp",)


def sem_volateis(resposta):
    status, corpo = resposta
    if isinstance(corpo, dict):
        corpo = {k: v for k, v in corpo.items() if k not in VOLATEIS}
    return status, corpo


def erros_em_ordem(resposta):
    """A calculadora devolve os erros de um item em ordem variavel, ate no mesmo processo
    (visto em erro_2026_base_-10.005: VAL-013 e VAL-010). O conjunto e estavel, a ordem
    nao. Para a checagem de estabilidade, ordena os erros de cada item pelo codigo."""
    status, corpo = sem_volateis(resposta)
    if isinstance(corpo, dict) and corpo.get("objetos"):
        corpo = dict(corpo, objetos=[
            dict(o, erros=sorted(o["erros"], key=lambda e: e.get("code", "")))
            if o.get("erros") else o for o in corpo["objetos"]])
    return status, corpo


def em(op, **campos):
    op.update(campos)
    return op


def sem(it, *chaves):
    for c in chaves:
        it.pop(c, None)
    return it


def casos():
    """nome -> (questao, entrada, o que distingue as leituras)."""
    c = {}

    def caso(nome, questao, entrada, leitura):
        c[nome] = (questao, entrada, leitura)

    caso("2026_base_15.00", "QA-01", operacao(D26, [item(15.0, False)]),
         "meio-para-o-par: CBS 0.14, IBS-UF 0.02; meio-para-baixo: CBS 0.13, IBS-UF 0.01")

    caso("red60_2027_cbs_8.87", "QA-03",
         operacao(D27, [item(1200.0, aliquotasNominais={**NOMINAIS, "cbs": 8.87}, **NBS_SERVICO)]),
         "aliquota efetiva sem arredondar: CBS 42.58; arredondada a 2 casas: 42.60")

    caso("fuso_2026_fim_-04", "QA-02",
         operacao("2026-12-31T23:30:00-04:00", [item(100.0, False)]),
         "data como escrita (2026): CALCULADO; horario de Brasilia (2027 00:30): REG-037")
    caso("fuso_2027_inicio_-02", "QA-02",
         operacao("2027-01-01T00:30:00-02:00", [item(100.0)]),
         "data como escrita (2027): CALCULO_SIMULADO; horario de Brasilia (2026 23:30): REG-036")

    caso("2026_arroz_200003", "QA-06",
         operacao(D26, [item(100.0, False, ncm="10063021", cst="200", cClassTrib="200003",
                             quantidade=20, unidade="KG")]),
         "item 1 do exemplo oficial, levado a 2026: a reducao de 100% vale em 2026?")
    caso("2026_red60", "QA-06", operacao(D26, [item(1200.0, False, **NBS_SERVICO)]),
         "red60_2027 levado a 2026: NBS e a reducao de 60% valem em 2026?")
    caso("2026_ncm_nao_vinculada", "QA-06",
         operacao(D26, [item(80.0, False, ncm="02013000", cst="200", cClassTrib="200035")]),
         "item 4 do exemplo oficial, levado a 2026: REG-011 tambem em 2026?")
    caso("erro_2027_base_negativa", "QA-06", operacao(D27, [item(-1.0)]),
         "erro_base_negativa levado a 2027: VAL-013 tambem em 2027?")
    caso("erro_2027_ncm_inexistente", "QA-06", operacao(D27, [item(100.0, ncm="99999999")]),
         "erro_ncm_inexistente levado a 2027: REG-002 tambem em 2027?")
    caso("erro_2027_cst_invalido", "QA-06", operacao(D27, [item(100.0, cst="999")]),
         "erro_cst_invalido levado a 2027: REG-004 tambem em 2027?")

    caso("2025_fim", "QA-10", operacao("2025-12-31T12:00:00-03:00", [item(100.0, False)]),
         "antes de 2026: o que volta?")
    caso("2026_inicio", "QA-10", operacao("2026-01-01T00:00:00-03:00", [item(100.0, False)]),
         "primeiro instante de 2026: CALCULADO como no resto de 2026?")
    caso("2028_com_nominais", "QA-10", operacao("2028-03-10T10:00:00-03:00", [item(100.0)]),
         "depois de 2027, com aliquotas informadas")
    caso("2028_sem_nominais", "QA-10", operacao("2028-03-10T10:00:00-03:00", [item(100.0, False)]),
         "depois de 2027, sem aliquotas informadas")

    caso("2026_itens_5_e_14", "QA-14", operacao(D26, [item(5.0, False), item(14.0, False, 2)]),
         "2026_base_5.00 e 2026_base_14.00 juntos: cada item igual ao gravado sozinho?")
    caso("2027_red60_e_12", "QA-14",
         operacao(D27, [item(1200.0, **NBS_SERVICO), item(12.0, n=2)]),
         "red60_2027 e 2027_base_12.00 juntos: cada item igual ao gravado sozinho?")

    caso("erro_2026_dois_erros", "QA-04", operacao(D26, [item(-1.0, False, ncm="99999999")]),
         "base negativa e NCM inexistente no mesmo item: um erro, os dois, qual ordem?")

    caso("2026_base_100.00_SP", "QA-05",
         em(operacao(D26, [item(100.0, False)]), municipio=3550308, uf="SP"),
         "2026_base_100.00 em Sao Paulo: igual a Porto Alegre?")
    caso("2026_base_100.00_BA", "QA-05",
         em(operacao(D26, [item(100.0, False)]), municipio=2927408, uf="BA"),
         "2026_base_100.00 em Salvador: igual a Porto Alegre?")

    caso("2026_itens_2_e_1", "QA-13", operacao(D26, [item(5.0, False, 2), item(14.0, False, 1)]),
         "itens fora de ordem: a resposta segue o numero ou a posicao?")
    caso("2026_itens_1_e_3", "QA-13", operacao(D26, [item(5.0, False, 1), item(14.0, False, 3)]),
         "numeracao com lacuna: aceita? nObj repete o numero?")

    caso("2026_base_100.00_7KG", "QA-16",
         operacao(D26, [item(100.0, False, quantidade=7, unidade="KG")]),
         "2026_base_100.00 com outra quantidade e unidade: muda CBS ou IBS?")

    caso("2026_base_10.005", "QA-11", operacao(D26, [item(10.005, False)]),
         "base com 3 casas: recusa, arredonda ou usa como esta?")
    caso("2027_cbs_8.8765", "QA-11",
         operacao(D27, [item(100.0, aliquotasNominais={**NOMINAIS, "cbs": 8.8765})]),
         "aliquota com 4 casas: recusa, arredonda ou usa como esta? Com base 100 as leituras "
         "coincidem (8.88); veja 2027_cbs_8.8765_base_1000")
    caso("2027_cbs_8.8765_base_1000", "QA-11",
         operacao(D27, [item(1000.0, aliquotasNominais={**NOMINAIS, "cbs": 8.8765})]),
         "aliquota usada como esta: 88.765, meio-para-o-par 88.76, meio-para-cima 88.77; "
         "arredondada a 2 casas (8.88): 88.80")

    caso("erro_2027_so_cbs", "QA-12", operacao(D27, [item(100.0, aliquotasNominais={"cbs": 8.8})]),
         "aliquotas informadas incompletas: qual erro?")
    caso("erro_2026_sem_base", "QA-12", operacao(D26, [sem(item(100.0, False), "baseCalculo")]),
         "item sem baseCalculo: qual erro?")

    caso("2026_municipio_9999999", "QA-15",
         em(operacao(D26, [item(100.0, False)]), municipio=9999999),
         "municipio inexistente: aceita ou recusa?")
    caso("2026_municipio_RS_uf_SP", "QA-15",
         em(operacao(D26, [item(100.0, False)]), uf="SP"),
         "municipio de Porto Alegre com UF SP: aceita ou recusa?")

    # Pares de erros parecidos, limites (QA-19) e erros simultaneos (QA-17).
    caso("2026_fim_manha", "PAR-DATA",
         operacao("2026-12-31T10:00:00-03:00", [item(100.0, False)]),
         "separa 'data lida em UTC' (continua 2026: CALCULADO) de '2027 comeca um dia antes' "
         "(ja seria 2027: REG-037)")
    caso("erro_ncm_inexistente_2", "PAR-NCM", operacao(D26, [item(100.0, False, ncm="12345678")]),
         "segundo NCM recusado (12345678 nao existe no banco): separa 'pular a checagem de NCM' "
         "de 'aceitar 99999999'")
    caso("erro_ncm_nao_vinculada_2", "PAR-VINCULO",
         operacao(D26, [item(100.0, False, cst="200", cClassTrib="200003")]),
         "segundo vinculo recusado (NCM 84713012 fora da lista do 200003): separa 'pular a "
         "checagem de vinculo' de 'aceitar 02013000 com 200035'")

    caso("erro_2026_ncm_inexistente_com_nominais", "QA-17",
         operacao(D26, [item(100.0, ncm="99999999")]),
         "REG-002 e REG-036 juntos: os dois, ou qual vence?")
    caso("erro_2026_base_-10.005", "QA-17", operacao(D26, [item(-10.005, False)]),
         "VAL-013 e VAL-010 juntos: os dois, ou qual vence?")
    caso("erro_2026_uf_SP_base_negativa", "QA-17",
         em(operacao(D26, [item(-1.0, False)]), uf="SP"),
         "REG-018 (nota inteira) e VAL-013 (item) juntos: qual volta, e com que status HTTP?")

    caso("2026_base_13_digitos", "QA-19", operacao(D26, [item(1234567890123.0, False)]),
         "13 digitos antes do ponto: o limite da mensagem do VAL-010, deve ser aceito")
    caso("2026_base_14_digitos", "QA-19", operacao(D26, [item(12345678901234.0, False)]),
         "14 digitos antes do ponto: deve ser recusado (VAL-010)?")
    caso("2027_cbs_8.87651", "QA-19",
         operacao(D27, [item(100000.0, aliquotasNominais={**NOMINAIS, "cbs": 8.87651})]),
         "aliquota com 5 casas, base 100000: usada como veio da 8876.51; cortada em 4 casas, "
         "8876.50; ou recusada")
    caso("red60_2027_cbs_8.8763_base_9999999", "QA-19",
         operacao(D27, [item(9999999.0, aliquotasNominais={**NOMINAIS, "cbs": 8.8763},
                             **NBS_SERVICO)]),
         "aliquota reduzida 3.55052 (5 casas): sem arredondar da 355051.96; a 4 casas (3.5505) "
         "da 355049.96; a 3 casas (3.551) da 355099.96; a 2 casas (3.55) da 354999.96")
    caso("red60_2027_cbs_8.8764_base_9999999", "QA-19",
         operacao(D27, [item(9999999.0, aliquotasNominais={**NOMINAIS, "cbs": 8.8764},
                             **NBS_SERVICO)]),
         "aliquota reduzida 3.55056: arredondada a 4 casas (3.5506) da 355059.96; cortada a "
         "4 casas (3.5505) da 355049.96")
    return c


def main():
    SAIDA = prova.SAIDA / LOTE
    definicoes = casos()
    cs = {k: v[1] for k, v in definicoes.items()}
    SAIDA.mkdir(parents=True, exist_ok=True)
    with Servidor() as s1:
        a, b = rodada(cs), rodada(cs)
        versao = json.loads(prova.urllib.request.urlopen(
            prova.URL + "/dados-abertos/versao", timeout=10).read())
    with Servidor() as s2:
        c, d = rodada(cs), rodada(cs)
    rodadas = (a, b, c, d)
    instaveis = [k for k in cs if len({canon(erros_em_ordem(x[k])) for x in rodadas}) > 1]
    ordem_variou = [k for k in cs if k not in instaveis
                    and len({canon(sem_volateis(x[k])) for x in rodadas}) > 1]

    original = "prova/resultado/corpus.json"
    corpus = SAIDA / "corpus.json"
    corpus.write_text(
        json.dumps({k: {"entrada": cs[k], "http": a[k][0], "saida": a[k][1]} for k in cs},
                   ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    manifesto = {
        "origem": "https://github.com/ReceitaFederal/calculadora-rtc-regime-regular",
        "commit": prova.COMMIT, "versao": versao, "casos": len(cs),
        "lote": LOTE, "gravado_em": date.today().isoformat(),
        "complementa": {"corpus": original, "sha256": sha(prova.RAIZ / original)},
        "estabilidade": {"processos": 2, "rodadas_por_processo": 2, "instaveis": instaveis,
                         "campos_volateis_ignorados": list(VOLATEIS),
                         "ordem_dos_erros_ignorada": True,
                         "ordem_dos_erros_variou_em": ordem_variou},
        "sha256_corpus": sha(corpus),
        "sha256_banco_local": sha(prova.SRC / "calculadora/db/calculadora-pro.db"),
        "sha256_jar_local": sha(prova.SRC / "target/api-regime-geral.jar")}
    (SAIDA / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    (SAIDA / "questoes.json").write_text(
        json.dumps({k: {"questao": q, "leitura": l} for k, (q, _, l) in definicoes.items()},
                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

    total, falhas = 0, []
    for k in cs:
        n, f = confere(k, cs[k], a[k][1])
        total += n
        falhas += f
    print("versao", versao)
    print(f"casos {len(cs)}; instaveis {instaveis}; ordem dos erros variou em {ordem_variou}")
    print(f"verificacoes independentes {total}; falhas {falhas}")
    for k, (st, r) in a.items():
        est = [(o.get("nObj"), o.get("estadoItem"), [e.get("code") for e in o.get("erros", [])])
               for o in r.get("objetos", [])]
        tot = (((r.get("total") or {}).get("tribCalc") or {}).get("IBSCBSTot") or {})
        print(k, st, est, "CBS", (tot.get("gCBS") or {}).get("vCBS"), "IBS",
              (tot.get("gIBS") or {}).get("vIBS"), "" if r.get("objetos") else str(r)[:300])
    return 1 if instaveis else 0


if __name__ == "__main__":
    sys.exit(main())
