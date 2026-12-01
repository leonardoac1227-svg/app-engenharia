# -*- coding: utf-8 -*-
"""PDF comprimido pela reserva em Python puro (pypdf) sem erro: antes falhava em toda nota."""
import io
import logging
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
sys.modules["pikepdf"] = None   # força o caminho do pypdf, o que falhava em produção

from pypdf import PdfReader, PdfWriter

from obra.services import compressao

falhas = []
avisos = []


class Pega(logging.Handler):
    def emit(self, registro):
        avisos.append(registro.getMessage())


logging.getLogger().addHandler(Pega())


def ok(cond, msg, extra=''):
    print(('  OK  ' if cond else ' FALHA') + ' ' + msg + ('' if cond else f'  -> {extra}'))
    if not cond:
        falhas.append(msg)


escritor = PdfWriter()
for _ in range(3):
    escritor.add_blank_page(600, 800)
saida = io.BytesIO()
escritor.write(saida)
dados, info = compressao.comprimir_pdf(saida.getvalue())
ok(not any("Falha ao comprimir" in a for a in avisos), 'pypdf não falha mais', avisos)
ok(len(PdfReader(io.BytesIO(dados or saida.getvalue())).pages) == 3, 'o PDF continua com as 3 páginas', info)

print('\n' + ('COMPRESSÃO PDF OK' if not falhas else f'{len(falhas)} FALHA(S): {falhas}'))
sys.exit(1 if falhas else 0)
