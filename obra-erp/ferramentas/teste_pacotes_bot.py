# -*- coding: utf-8 -*-
"""Planilha de pagamento e pasta de arquivos pelo bot: pedido, semana, todas as obras e o limite do Telegram."""
import io
import json
import os
import sys
import tempfile
import zipfile
from datetime import date, timedelta

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="obra-teste-"))
os.environ["TELEGRAM_BOT_TOKEN"] = "123:falso"

from openpyxl import load_workbook

from obra import config, create_app
from obra.services import bot_telegram, ia_provedores, pacotes_bot, telegram_api
from obra.utils import hoje_iso

falhas = []


def ok(cond, msg, extra=''):
    print(('  OK  ' if cond else ' FALHA') + ' ' + msg + ('' if cond else f'  -> {extra}'))
    if not cond:
        falhas.append(msg)


print('== O QUE É PEDIDO ==')
HOJE = '2026-12-01'
for fala, esperado in (('me manda a planilha de pagamento', (True, False)), ('manda a planilha', (True, False)),
                       ('planilha', (True, False)), ('quero o relatório de pagamento', (True, False)),
                       ('gera o relatório dos pagamentos da semana passada', (True, False)),
                       ('me manda a pasta de arquivos', (False, True)), ('manda a pasta zipada', (False, True)),
                       ('baixa o zip da semana', (False, True)), ('me envia os arquivos da semana compactados', (False, True)),
                       ('manda as notas fiscais da semana', (False, True)), ('pasta', (False, True)),
                       ('me manda a planilha e a pasta de arquivos', (True, True)),
                       ('lança essas notas da semana', (False, False)), ('cimento 50 sacos O13', (False, False)),
                       ('quanto gastei essa semana?', (False, False)), ('o pedreiro fez a planilha de corte', (False, False))):
    ok(pacotes_bot.pedido(fala) == esperado, f'"{fala}" → {esperado}', pacotes_bot.pedido(fala))
for fala, dia in (('manda a planilha', HOJE), ('planilha da semana passada', '2026-11-24'),
                  ('pasta da semana retrasada', '2026-11-17'), ('planilha do dia 12/11', '2026-11-12'),
                  ('planilha da última semana', '2026-11-24'), ('planilha de 20/12', '2025-12-20')):
    ok(pacotes_bot.data_pedida(fala, HOJE) == dia, f'"{fala}" → {dia}', pacotes_bot.data_pedida(fala, HOJE))

print('== PELO BOT ==')
enviadas, documentos, chamadas = [], [], []
telegram_api.usuario_do_bot = lambda: 'b'
telegram_api.enviar = lambda chat, texto, botoes=None: enviadas.append(texto)
telegram_api.enviar_arquivo = lambda chat, dados, nome, mime, legenda='': documentos.append((nome, dados))
telegram_api.digitando = lambda c: None
bot_telegram.EM_SEGUNDO_PLANO = False
bot_telegram.ATRASO_LOTE = 0
bot_telegram.ATRASO_FOTO = None
config.GEMINI_API_KEY = 'g'
config.ANTHROPIC_API_KEY = ''
ia_provedores.CHAMADAS['gemini'] = lambda *a: chamadas.append(a) or json.dumps({'obra_id': 0, 'resposta': 'ok', 'acoes': []})
app = create_app()
c = app.test_client()
c.post('/api/auth/login', json={'email': 'gestor@obra.local', 'senha': 'obra123'})
H = {'X-CSRF-Token': c.get('/api/sessao').get_json()['csrf']}
obras = {n: c.post('/api/obras', json={'nome': n}, headers=H).get_json()['id'] for n in ('I19', 'O13')}
for nome, obra in obras.items():
    dia = c.post(f'/api/obras/{obra}/dia-por-data', json={'data': hoje_iso()}, headers=H).get_json()['dia_id']
    c.post(f'/api/dias/{dia}/despesas', data={'descricao': f'Cimento {nome}', 'valor': '100', 'categoria': 'Material',
                                             'status_pagamento': 'Em Aberto',
                                             'anexos': (io.BytesIO(b'%PDF-1.4 nota ' + nome.encode()), f'nota_{nome}.pdf')},
           headers=H, content_type='multipart/form-data')
n = [0]


def diz(texto, chat=3):
    n[0] += 1
    antes = len(enviadas), len(documentos)
    c.post('/telegram/webhook', json={'update_id': n[0], 'message': {'chat': {'id': chat, 'type': 'private'}, 'text': texto}},
           headers={'X-Telegram-Bot-Api-Secret-Token': telegram_api.segredo_webhook()})
    return '\n'.join(enviadas[antes[0]:]), documentos[antes[1]:]


diz('/start ' + c.post('/api/telegram/codigo', headers=H).get_json()['codigo'])
ia = len(chamadas)
texto, docs = diz('me manda a planilha de pagamento')
ok(len(docs) == 1 and docs[0][0].endswith('.xlsx') and len(chamadas) == ia, 'planilha chega sem passar pela IA', (texto, docs))
abas = load_workbook(io.BytesIO(docs[0][1])).sheetnames
ok(len(abas) == 2, 'com uma aba por obra', abas)
texto, docs = diz('manda a pasta de arquivos zipada')
ok(len(docs) == 1 and docs[0][0].endswith('.zip'), 'pasta zip chega', (texto, docs))
nomes = zipfile.ZipFile(io.BytesIO(docs[0][1])).namelist()
ok(any('I19' in x for x in nomes) and any('O13' in x for x in nomes), 'com as duas obras dentro', nomes)
texto, docs = diz('/planilha')
ok(len(docs) == 1 and docs[0][0].endswith('.xlsx'), '/planilha', texto)
texto, docs = diz('/arquivos')
ok(len(docs) == 1 and docs[0][0].endswith('.zip'), '/arquivos', texto)
texto, docs = diz('me manda a planilha e a pasta')
ok(len(docs) == 2, 'as duas de uma vez', texto)
texto, docs = diz('manda a planilha da semana retrasada')
ok(not docs and 'Ainda não há semana' in texto, 'semana sem lançamento: avisa', texto)

print('== LIMITE DO TELEGRAM ==')
pacotes_bot.LIMITE_TELEGRAM = 600
texto, docs = diz('/arquivos')
ok(len(docs) == 2 and all(d[0].endswith('.zip') for d in docs), 'pasta grande sai uma por obra', (texto, [d[0] for d in docs]))
pacotes_bot.LIMITE_TELEGRAM = 10
texto, docs = diz('/arquivos')
ok(not docs and '48 MB' in texto, 'grande demais até por obra: diz para baixar pelo app', texto)
pacotes_bot.LIMITE_TELEGRAM = 48 * 1024 * 1024

print('== QUEM PODE ==')
c.post('/api/usuarios', json={'nome': 'M', 'email': 'pb@obra.local', 'senha': 'mestre123', 'papel': 'mestre',
                              'obras': [obras['I19']]}, headers=H)
cm = app.test_client()
cm.post('/api/auth/login', json={'email': 'pb@obra.local', 'senha': 'mestre123'})
Hm = {'X-CSRF-Token': cm.get('/api/sessao').get_json()['csrf']}
diz('/start ' + cm.post('/api/telegram/codigo', headers=Hm).get_json()['codigo'], chat=4)
texto, docs = diz('/planilha', chat=4)
ok(not docs and 'Somente o gestor' in texto, 'mestre não recebe a planilha', texto)
texto, docs = diz('me manda a planilha', chat=4)
ok(not any(d[0].endswith('.xlsx') for d in docs), 'nem pedindo por texto', docs)

print('\n' + ('PACOTES DO BOT OK' if not falhas else f'{len(falhas)} FALHA(S): {falhas}'))
sys.exit(1 if falhas else 0)
