"""Gera arquivos de teste com números FICTÍCIOS (nunca usar a lista real do laboratório)."""
from __future__ import annotations

import io


def pdf_com_paginas(paginas: list[list[str]]) -> bytes:
    """PDF mínimo, uma linha de texto por item, como o 'Imunos a abrir' impresso pelo Word."""
    objs: list[bytes] = []
    kids = []
    n_pag = len(paginas)
    # 1 catálogo, 2 páginas, 3 fonte, depois (página, conteúdo) por página
    for i, linhas in enumerate(paginas):
        pag_id, cont_id = 4 + 2 * i, 5 + 2 * i
        kids.append(f"{pag_id} 0 R")
        corpo = "BT /F1 10 Tf 40 800 Td 14 TL " + " ".join(f"({l}) Tj T*" for l in linhas) + " ET"
        objs.append((pag_id, f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {cont_id} 0 R >>".encode()))
        objs.append((cont_id, f"<< /Length {len(corpo)} >>\nstream\n{corpo}\nendstream".encode()))
    base = [(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (2, f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {n_pag} >>".encode()),
            (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")]
    todos = sorted(base + objs)
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offs = {}
    for num, corpo in todos:
        offs[num] = out.tell()
        out.write(f"{num} 0 obj\n".encode() + corpo + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(todos) + 1}\n0000000000 65535 f \n".encode())
    for num, _ in todos:
        out.write(f"{offs[num]:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(todos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def excel(linhas: list[list[object]], aba: str = "Plan1") -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = aba
    for l in linhas:
        ws.append(l)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
