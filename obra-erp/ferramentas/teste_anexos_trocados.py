# -*- coding: utf-8 -*-
"""Nota no lançamento certo: cada arquivo vai à IA com o número dele, e a troca é conferida pelo valor."""
import io
import json
import os
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="obra-teste-"))
os.environ["TELEGRAM_BOT_TOKEN"] = "123:falso"
from PIL import Image

from obra import config, create_app
from obra.db import todos
from obra.services import bot_telegram, ia_provedores, telegram_api
from obra.utils import bytes_anexo

falhas = []


def ok(cond, msg, extra=''):
    print(('  OK  ' if cond else ' FALHA') + ' ' + msg + ('' if cond else f'  -> {extra}'))
    if not cond:
        falhas.append(msg)


CORES = {'somar': (200, 10, 10), 'engenheiro': (10, 200, 10), 'inova': (10, 10, 200)}


def jpeg(cor):
    b = io.BytesIO()
    Image.new('RGB', (40, 30), cor).save(b, 'JPEG')
    return b.getvalue()


FOTOS = {k: jpeg(v) for k, v in CORES.items()}
enviadas, pedidos, fila, leituras = [], [], [], []
telegram_api.usuario_do_bot = lambda: 'b'
telegram_api.enviar = lambda chat, texto, botoes=None: enviadas.append(texto)
telegram_api.digitando = lambda c: None
telegram_api.baixar = lambda fid: FOTOS[fid]
bot_telegram.EM_SEGUNDO_PLANO = False
bot_telegram.ATRASO_LOTE = 0
bot_telegram.ATRASO_FOTO = None
config.GEMINI_API_KEY = 'g'
config.ANTHROPIC_API_KEY = ''
config.IA_LIMITE_HORA = 999
falhar_leitura = [False]


def gemini_falso(modelo, sistema, partes, esquema, max_tokens, tempo):
    if sistema.startswith('Para cada arquivo'):
        if falhar_leitura[0]:
            raise ia_provedores.FalhaProvedor('caiu', 500)
        leituras.append(partes)
    else:
        pedidos.append(partes)
    return json.dumps(fila.pop(0))


ia_provedores._gemini_modelo = gemini_falso

app = create_app()
c = app.test_client()
c.post('/api/auth/login', json={'email': 'gestor@obra.local', 'senha': 'obra123'})
H = {'X-CSRF-Token': c.get('/api/sessao').get_json()['csrf']}
O13 = c.post('/api/obras', json={'nome': 'O13'}, headers=H).get_json()['id']
n = [0]


def envia(msg):
    n[0] += 1
    c.post('/telegram/webhook', json={'update_id': n[0], 'message': {'chat': {'id': 5, 'type': 'private'}, **msg}},
           headers={'X-Telegram-Bot-Api-Secret-Token': telegram_api.segredo_webhook()})


envia({'text': '/start ' + c.post('/api/telegram/codigo', headers=H).get_json()['codigo']})


def D(desc, forn, valor, anexos):
    return {'tipo': 'despesa', 'dados': {'descricao': desc, 'fornecedor': forn, 'valor': valor, 'anexos': anexos}}


def manda(fotos, texto, resposta, leitura=None):
    fila[:] = [resposta] + ([leitura] if leitura else [])
    for f in fotos:
        envia({'photo': [{'file_id': f, 'file_size': 10}], 'media_group_id': 'g'})
    envia({'text': texto})


def cor(dados):
    r, g, b = Image.open(io.BytesIO(dados)).convert('RGB').getpixel((5, 5))
    return min(CORES, key=lambda k: sum(abs(x - y) for x, y in zip(CORES[k], (r, g, b))))


def anexos_de(descricao):
    with app.app_context():
        linhas = todos("""SELECT a.arquivo FROM despesa_anexos a JOIN despesas x ON x.id = a.despesa_id
                           WHERE x.descricao = ? ORDER BY a.id""", (descricao,))
        return [cor(bytes_anexo(l['arquivo'])) for l in linhas]


print('== A IA VÊ O NÚMERO DE CADA ARQUIVO ==')
leitura = {'arquivos': [{'indice': 0, 'fornecedor': 'Somar', 'total': 220},
                        {'indice': 1, 'fornecedor': 'O engenheiro', 'total': 34.5}]}
manda(['somar', 'engenheiro'], 'essas duas no O13', {'obra_id': O13, 'resposta': 'ok', 'acoes': [
    D('Blocos', 'Somar', 220, [0]), D('Broca', 'O engenheiro', 34.5, [0])]}, leitura)
textos = [p['text'] for p in pedidos[-1] if 'text' in p]
ok(textos[:2] == ['[Arquivo 0: foto.jpg]', '[Arquivo 1: foto.jpg]'], 'cada foto chega com o número antes', textos[:2])
ok(anexos_de('Blocos') == ['somar'] and anexos_de('Broca') == ['engenheiro'],
   'a mesma nota em dois lançamentos: cada um fica com a sua', (anexos_de('Blocos'), anexos_de('Broca')))
ok('não foi usado' not in enviadas[-1], 'sem aviso de arquivo sobrando', enviadas[-1])

print('== TROCA ENTRE DUAS ==')
leitura = {'arquivos': [{'indice': 0, 'fornecedor': 'Somar', 'total': 650},
                        {'indice': 1, 'fornecedor': 'Inova', 'total': 99.32}]}
manda(['somar', 'inova'], 'O13', {'obra_id': O13, 'resposta': 'ok', 'acoes': [
    D('Caçamba de gravilhão', 'Somar', 650, [1]), D('Cola', 'Inova civil', 99.32, [0])]}, leitura)
ok(anexos_de('Caçamba de gravilhão') == ['somar'] and anexos_de('Cola') == ['inova'], 'duas invertidas voltam ao lugar',
   (anexos_de('Caçamba de gravilhão'), anexos_de('Cola')))

print('== NÃO MEXE NO QUE ESTÁ CERTO ==')
leitura = {'arquivos': [{'indice': 0, 'fornecedor': 'Somar', 'total': 500},
                        {'indice': 1, 'fornecedor': 'Banco', 'total': 500}]}
manda(['somar', 'inova'], 'nota e comprovante, O13', {'obra_id': O13, 'resposta': 'ok', 'acoes': [
    D('Areia', 'Somar', 500, [0, 1]), D('Frete', 'Diego motoboy', 30, [])]}, leitura)
ok(anexos_de('Areia') == ['somar', 'inova'], 'nota + comprovante no mesmo lançamento continuam juntos', anexos_de('Areia'))
antes = len(leituras)
manda(['somar'], 'O13', {'obra_id': O13, 'resposta': 'ok', 'acoes': [D('Tijolo', 'Somar', 220, [0])]})
ok(len(leituras) == antes, 'uma nota só: nenhuma conferência extra')
leitura = {'arquivos': [{'indice': 0, 'fornecedor': 'Somar', 'total': 0}, {'indice': 1, 'fornecedor': '', 'total': 0}]}
manda(['somar', 'engenheiro'], 'O13', {'obra_id': O13, 'resposta': 'ok', 'acoes': [
    D('Cimento A', 'Somar', 111, [0]), D('Cimento B', 'Somar', 222, [1])]}, leitura)
ok(anexos_de('Cimento A') == ['somar'] and anexos_de('Cimento B') == ['engenheiro'], 'leitura sem valor: fica como a IA mandou')
falhar_leitura[0] = True
manda(['somar', 'engenheiro'], 'O13', {'obra_id': O13, 'resposta': 'ok', 'acoes': [
    D('Cal A', 'X', 10, [1]), D('Cal B', 'Y', 20, [0])]})
ok(anexos_de('Cal A') == ['engenheiro'] and anexos_de('Cal B') == ['somar'], 'conferência fora do ar: lança mesmo assim')

print('== PEDIDO NO NOME DO ARQUIVO ==')
falhar_leitura[0] = False
FOTOS['ped'] = b'%PDF-1.4 pedido'
fila[:] = [{'obra_id': O13, 'resposta': 'ok', 'acoes': [D('Cola branca', 'Inova civil', 16.5, [])]}]
envia({'document': {'file_id': 'ped', 'mime_type': 'application/pdf', 'file_name': 'PED_3335_GUTEMBERG_OBRA_DAMHA_1_T21.pdf'},
       'caption': 'O13'})
with app.app_context():
    num = todos("SELECT numero_nota FROM despesas WHERE descricao = 'Cola branca'")[0]['numero_nota']
ok(num == 'PED 3335', 'a IA esqueceu o anexo: o número do pedido vem do nome do PDF', num)

print('\n' + ('ANEXOS TROCADOS OK' if not falhas else f'{len(falhas)} FALHA(S): {falhas}'))
sys.exit(1 if falhas else 0)
