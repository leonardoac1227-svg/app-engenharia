# -*- coding: utf-8 -*-
"""Planilha de pagamento e pasta de arquivos da semana, mandadas pelo bot.

As duas juntam todas as obras do período, como no app: não importa qual obra
está na conversa. "Me manda a planilha", "manda a pasta zipada da semana
passada", "/planilha", "/arquivos" — sem ir à IA, sem perguntar a obra.
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta

from ..db import todos
from ..utils import data_br, segunda_da_semana
from . import telegram_api
from .acoes import data_ou, sem_acento
from .executor_acoes import ErroAcao, Executor

log = logging.getLogger(__name__)

# O Telegram recusa documento acima de 50 MB pelo bot.
LIMITE_TELEGRAM = 48 * 1024 * 1024

_PEDIDO = (r"\b(mand\w*|envi\w*|baix\w*|ger[ae]\w*|quero|queria|preciso|precisava|me (da|de|passa)|pass[ae]\w*|"
           r"cade|solt[ae]\w*|export\w*|tir[ae]\w*|faz|fazer|faca)\b")
_PLANILHA = (r"\bplanilha\w*\b|\brelatorio\w* d[eoa]s? pagamento\w*|\brel\w* (de )?pagamento\w*"
             r"|\bpagamentos da semana\b|\bfolha de pagamento\b")
_PASTA = (r"\bpasta\w*\b|\bzip\w*\b|\bcompact\w*\b|\b(arquivos|anexos|notas fiscais|notas|comprovantes)\b"
          r".{0,30}\b(semana|todas?|todos|obras?)\b")


def pedido(texto: str) -> tuple[bool, bool]:
    """(planilha, pasta) pedidas na mensagem. Sem verbo de pedido, não é pedido."""
    fala = sem_acento(texto or "")
    if not re.search(_PEDIDO, fala) and not re.fullmatch(r"\s*(a |as |o )?(planilha|pasta|zip)\b.{0,40}", fala):
        return False, False
    # "Lança essas notas" é lançamento; "mande as notas da semana" é a pasta.
    if re.search(r"\b(lanc\w*|cadastr\w*|registr\w*)\b", fala):
        return False, False
    return bool(re.search(_PLANILHA, fala)), bool(re.search(_PASTA, fala))


def data_pedida(texto: str, hoje: str) -> str:
    """Dia dentro da semana pedida: "passada", "retrasada", "dia 12/11"; sem nada, esta."""
    fala = sem_acento(texto or "")
    base = date.fromisoformat(hoje)
    achado = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", fala)
    if achado:
        dia, mes, ano = int(achado.group(1)), int(achado.group(2)), achado.group(3)
        ano = int(ano) + (2000 if ano and len(ano) == 2 else 0) if ano else base.year
        dita = data_ou(f"{ano:04d}-{mes:02d}-{dia:02d}", "")
        if dita:
            return dita if dita <= hoje or ano != base.year else f"{ano - 1:04d}-{mes:02d}-{dia:02d}"
    if re.search(r"\bretrasad\w*\b", fala):
        return (base - timedelta(days=14)).isoformat()
    if re.search(r"\b(semana )?passad\w*\b|\bultima semana\b|\banterior\b", fala):
        return (base - timedelta(days=7)).isoformat()
    return hoje


def semana_de(obras: list[dict], obra_preferida: int, data: str) -> tuple[int, int] | None:
    """(obra, semana) de uma obra que tem a semana dessa data: a da conversa primeiro."""
    segunda = segunda_da_semana(date.fromisoformat(data))
    ids = [o["id"] for o in obras]
    if not ids:
        return None
    linhas = todos(f"""SELECT id, obra_id FROM semanas
                        WHERE data_inicio = ? AND obra_id IN ({', '.join('?' for _ in ids)})""",
                   [segunda, *ids])
    linhas = sorted(linhas, key=lambda l: (l["obra_id"] != obra_preferida, ids.index(l["obra_id"])))
    return (linhas[0]["obra_id"], linhas[0]["id"]) if linhas else None


def enviar(app, chat_id: str, usuario_id: int, obras: list[dict], obra_preferida: int,
           planilha: bool, pasta: bool, data: str) -> str:
    """Gera e manda os arquivos. Devolve o resumo para o histórico da conversa."""
    alvo = semana_de(obras, obra_preferida, data)
    segunda = segunda_da_semana(date.fromisoformat(data))
    if not alvo:
        texto = f"Ainda não há semana de {data_br(segunda)} em nenhuma obra."
        telegram_api.enviar(chat_id, texto)
        return texto
    obra_id, semana_id = alvo
    executor = Executor(app, usuario_id, obra_id)
    feitos = []
    telegram_api.enviar(chat_id, "⏳ Gerando " + " e ".join(
        n for n, q in (("a planilha de pagamento", planilha), ("a pasta de arquivos", pasta)) if q)
        + f" da semana de {data_br(segunda)}...")
    if planilha:
        feitos.append(_mandar(chat_id, executor, f"/api/semanas/{semana_id}/pagamentos.xlsx",
                              "Planilha de pagamento"))
    if pasta:
        feitos.append(_mandar_pasta(app, chat_id, usuario_id, executor, semana_id, obras))
    return " · ".join(feitos)


def _mandar(chat_id: str, executor: Executor, caminho: str, titulo: str) -> str:
    try:
        dados, nome, mime = executor.baixar(caminho)
    except ErroAcao as erro:
        telegram_api.enviar(chat_id, f"⚠️ {titulo}: {erro.mensagem}")
        return f"{titulo}: {erro.mensagem}"
    if len(dados) > LIMITE_TELEGRAM:
        return ""   # quem chama decide o que fazer com o arquivo grande demais
    telegram_api.enviar_arquivo(chat_id, dados, nome, mime, titulo)
    return f"{titulo} enviada ({nome})"


def _mandar_pasta(app, chat_id: str, usuario_id: int, executor: Executor, semana_id: int, obras: list[dict]) -> str:
    """O pacote de todas as obras; grande demais para o Telegram, vai uma obra por arquivo."""
    feito = _mandar(chat_id, executor, f"/api/semanas/{semana_id}/arquivos.zip", "Pasta de arquivos")
    if feito:
        return feito
    data_inicio = todos("SELECT data_inicio FROM semanas WHERE id = ?", (semana_id,))[0]["data_inicio"]
    ids = {o["id"] for o in obras}
    partes = []
    for linha in todos("SELECT id, obra_id FROM semanas WHERE data_inicio = ?", (data_inicio,)):
        if linha["obra_id"] not in ids:
            continue
        separado = Executor(app, usuario_id, linha["obra_id"])
        feito = _mandar(chat_id, separado, f"/api/semanas/{linha['id']}/arquivos.zip?obra=1", "Pasta de arquivos")
        partes.append(feito or "uma obra passou de 48 MB")
        if not feito:
            telegram_api.enviar(chat_id, "⚠️ A pasta de uma obra passou de 48 MB, o limite do Telegram. "
                                         "Baixe essa pelo app, em Fechamento → Arquivos.")
    return "; ".join(partes)
