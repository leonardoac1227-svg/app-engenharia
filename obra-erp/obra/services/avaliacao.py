# -*- coding: utf-8 -*-
"""Bateria de frases reais para medir a IA de verdade, sem gravar nada.

Cada caso passa por `assistente.interpretar` (o mesmo caminho do bot, com a IA
de produção) e é conferido pelo resultado: tipos de ação e campos que importam.
Serve para treinar o prompt com números: roda, vê o que errou, ajusta, roda de novo.
"""

from __future__ import annotations

import time
from datetime import date, timedelta

from .acoes import sem_acento

# (fala, tipos esperados, conferências) — conferência: (tipo, campo, valor esperado)
# Valor "*" = só precisa existir; obra pelo nome em "obra".
CASOS = [
    ("3 caixas de entulho no O13", ["despesa"] * 3,
     [("despesa", "valor", 250), ("despesa", "fornecedor", "SOS Entulho"), ("despesa", "obra", "O13")]),
    ("frete da areia no I19", ["despesa"], [("despesa", "fornecedor", "Diego motoboy"), ("despesa", "valor", 30)]),
    ("50 sacos de cimento pro T21", ["despesa"], [("despesa", "valor", 2200), ("despesa", "obra", "T21")]),
    ("mandei 6 sacos de cimento do O13 pro T21", ["despesa"], [("despesa", "valor", 1), ("despesa", "obra", "T21")]),
    ("disco de corte 25 conto no engenheiro, I19", ["despesa"],
     [("despesa", "valor", 25), ("despesa", "fornecedor", "O engenheiro"), ("despesa", "status_pagamento", "Reembolso")]),
    ("mil e duzentos de areia da Somar pro O13, em aberto", ["despesa"],
     [("despesa", "valor", 1200), ("despesa", "fornecedor", "Somar"), ("despesa", "status_pagamento", "Em Aberto")]),
    ("digitalização de projetos 69 reais I19 reembolso pro Luiz", ["despesa"],
     [("despesa", "valor", 69), ("despesa", "reembolsar_para", "Luiz")]),
    ("gasolina do gerador 50 reais no san remi, reembolso léo", ["despesa"],
     [("despesa", "obra", "Saint Remy"), ("despesa", "reembolsar_para", "Léo"), ("despesa", "valor", 50)]),
    ("a equipe inteira veio hoje no I19", ["ponto"], [("ponto", "obra", "I19")]),
    ("segunda e terça todo mundo trabalhou no O13", ["ponto", "ponto"], [("ponto", "obra", "O13")]),
    ("choveu hoje no T21, ninguém trabalhou", ["ponto"], [("ponto", "obra", "T21")]),
    ("hoje no I19 foi feita a concretagem da laje do segundo pavimento", ["diario"], [("diario", "obra", "I19")]),
    ("quanto gastei essa semana no O13?", [], []),
    ("me manda o relatório da semana do I19", ["relatorio"], [("relatorio", "formato", "pdf")]),
    ("me manda a planilha de pagamento", ["relatorio"], [("relatorio", "formato", "planilha")]),
    ("quero criar uma obra", ["criar_obra"], []),
    ("isso é só um orçamento, não precisa lançar nada", [], []),
    ("boleto da locmaq 391 reais vence dia 20, O13", ["despesa"],
     [("despesa", "valor", 391), ("despesa", "fornecedor", "LOCMAQ"), ("despesa", "vencimento", "*")]),
    ("comprei 2 sacos de argamassa por 60 reais e o pessoal todo veio hoje, I19", ["despesa", "ponto"],
     [("despesa", "valor", 60)]),
    ("a obra I19 está parada", ["editar_obra"], []),
    ("conta de luz de novembro 230 reais no I19, em aberto", ["despesa"],
     [("despesa", "valor", 230), ("despesa", "status_pagamento", "Em Aberto")]),
    ("nota da inova parcelada em 3 vezes, 300 reais, O13", ["despesa"],
     [("despesa", "valor", 300), ("despesa", "parcelas", 3)]),
    ("uniforme da equipe 180 no uniformizar, O13", ["despesa"],
     [("despesa", "fornecedor", "Uniformizar"), ("despesa", "status_pagamento", "Reembolso")]),
    ("quem trabalhou ontem no I19?", [], []),
    ("almoço da equipe 120 reais no T21, reembolso", ["despesa"],
     [("despesa", "valor", 120), ("despesa", "status_pagamento", "Reembolso")]),
    ("começou hoje no O13 o Marcos, pedreiro, avulso, diária de 140", ["funcionario"],
     [("funcionario", "vinculo", "avulso"), ("funcionario", "diaria", 140)]),
    ("ó, é... comprei aqui umas lixas, tipo, 35 reais, pro... pro I19, não, pro O13", ["despesa"],
     [("despesa", "obra", "O13"), ("despesa", "valor", 35)]),
    ("dois e cinquenta de prego no posto sossego I19", ["despesa"], [("despesa", "valor", 2.5)]),
    ("o aluguel da betoneira é 300 por mês no O13, vou ficar 3 meses", ["despesa"],
     [("despesa", "valor", 300)]),
    ("paguei a folha da semana", ["pagar_folha"], []),
    # ---- segunda bateria: fala mais solta e pedidos menos comuns
    ("cimento acabou, mandei vir 10 saco da casa do construtor pro I19, deu 420", ["despesa"],
     [("despesa", "valor", 420), ("despesa", "fornecedor", "Casa do Construtor")]),
    ("botei 80 conto de gasolina no carro pra ir buscar material do T21, eu paguei", ["despesa"],
     [("despesa", "valor", 80), ("despesa", "status_pagamento", "Reembolso"), ("despesa", "obra", "T21")]),
    ("no O13 hoje o Djalma faltou, o resto veio", ["ponto"], [("ponto", "obra", "O13")]),
    ("lança aí 4 caçamba de entulho no I19 e 2 no O13", ["despesa"] * 6, [("despesa", "valor", 250)]),
    ("comprei um carrinho de mão de 290 reais na central pro T21, faturado", ["despesa"],
     [("despesa", "valor", 290), ("despesa", "status_pagamento", "Em Aberto"),
      ("despesa", "fornecedor", "Central da construção")]),
    ("pix de 150 pro eletricista do I19, mão de obra, já paguei", ["despesa"],
     [("despesa", "valor", 150), ("despesa", "status_pagamento", "Pago")]),
    ("me manda o pdf da semana passada do O13", ["relatorio"], [("relatorio", "formato", "pdf")]),
    ("quanto falta pagar pra inova?", [], []),
    ("o Wendel foi mandado embora hoje", ["editar_funcionario"], [("editar_funcionario", "alteracoes", "*")]),
    ("hoje no saint remy o pessoal fez a forma das vigas e choveu de tarde", ["diario"],
     [("diario", "obra", "Saint Remy")]),
    ("frete de 2 viagens de areia pro I19", ["despesa", "despesa"], [("despesa", "fornecedor", "Diego motoboy")]),
    ("cento e cinquenta e três e quarenta de material elétrico na alta tensão, O13", ["despesa"],
     [("despesa", "valor", 153.4), ("despesa", "fornecedor", "Alta tensão")]),
    ("a previsão de término do T21 passou pra março de 2027", ["editar_obra"], []),
    ("água mineral pra equipe 25 reais I19 reembolso do caio", ["despesa"],
     [("despesa", "reembolsar_para", "Caio"), ("despesa", "valor", 25)]),
    ("almoço 90 reais, reembolso", ["despesa"], [("despesa", "valor", 90)]),
    # ---- terceira bateria: mexer no que já existe
    ("passa a última nota do O13 pra reembolso", ["editar_despesa"], [("editar_despesa", "alteracoes", "*")]),
    ("o último lançamento do I19 na verdade é do T21", ["editar_despesa"], [("editar_despesa", "mover_para_obra", "*")]),
    ("apaga o último lançamento do I19", ["excluir_despesa"], []),
    ("o Djalma foi transferido pro I19 de vez", ["transferir_funcionario"], []),
    ("repete o ponto de ontem no O13", ["repetir_ponto"], []),
    ("quanto gastei com entulho esse mês no I19?", [], []),
    ("a nota da somar do O13 de 650 tá paga", ["pagar_despesa"], []),
]


def _obra_de(acao: dict, obras: dict[int, str]) -> str:
    return obras.get(acao.get("obra_id"), "")


def _confere(acoes: list[dict], obras: dict[int, str], tipo: str, campo: str, esperado) -> bool:
    for acao in acoes:
        if acao["tipo"] != tipo:
            continue
        dados = acao["dados"]
        if campo == "obra":
            atual = _obra_de(acao, obras)
        elif campo == "parcelas":
            atual = dados.get("parcelas") or len(dados.get("parcelas_lista") or [])
        else:
            atual = dados.get(campo)
        if esperado == "*":
            if atual:
                return True
        elif isinstance(esperado, (int, float)):
            try:
                if abs(float(atual or 0) - esperado) < 0.01:
                    return True
            except (TypeError, ValueError):
                pass
        elif sem_acento(str(atual or "")) == sem_acento(str(esperado)):
            return True
    return False


def rodar(indices: list[int], obras: list[dict], reembolso: str) -> list[dict]:
    from . import assistente
    nomes = {o["id"]: o["nome"] for o in obras}
    resultados = []
    for i in indices:
        if not 0 <= i < len(CASOS):
            continue
        fala, tipos, conferencias = CASOS[i]
        inicio = time.monotonic()
        try:
            r = assistente.interpretar(obras, fala, date.today().isoformat(), [], [], True, True,
                                       obra_padrao=0, prazo=25, reembolso=reembolso)
        except Exception as erro:  # noqa: BLE001
            resultados.append({"i": i, "fala": fala, "ok": False, "erro": str(erro)[:200]})
            continue
        acoes = r["acoes"] + [{"tipo": a.get("tipo"), "dados": a.get("dados") or {}, "obra_id": 0}
                              for a in r.get("acoes_sem_obra") or []]
        obtidos = sorted(a["tipo"] for a in acoes)
        falhas = []
        if "diario" not in tipos:   # registrar o dia no diário junto nunca é erro
            obtidos = [t for t in obtidos if t != "diario"] if [t for t in obtidos if t != "diario"] else obtidos
        if obtidos != sorted(tipos):
            falhas.append(f"tipos {obtidos} ≠ {sorted(tipos)}")
        for tipo, campo, esperado in conferencias:
            if not _confere(acoes, nomes, tipo, campo, esperado):
                falhas.append(f"{tipo}.{campo} ≠ {esperado}")
        resultados.append({
            "i": i, "fala": fala, "ok": not falhas, "falhas": falhas, "segundos": round(time.monotonic() - inicio, 1),
            "fonte": r.get("fonte"), "resposta": r.get("resposta", "")[:200],
            "acoes": [f"{a['tipo']} {_obra_de(a, nomes)} " + str({k: v for k, v in a['dados'].items()
                                                                  if k not in ('anexos',)})[:300] for a in acoes]})
    return resultados
