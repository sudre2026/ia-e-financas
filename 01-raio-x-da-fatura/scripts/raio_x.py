#!/usr/bin/env python3
"""Raio-X da fatura: faz todas as contas de uma ou mais faturas de cartão.

Entrada: um CSV com separador ";" e estas colunas (cabeçalho obrigatório):
    mes_fatura;data;descricao;valor;categoria
  - mes_fatura: AAAA-MM (o mês da fatura, não o da compra)
  - data: DD/MM (opcional)
  - descricao: como aparece na fatura (a parcela pode vir no texto, ex.: "LOJA X 02/06")
  - valor: 123,45 ou 123.45; estorno e crédito com sinal negativo
  - categoria: opcional; se vier vazia, o script tenta adivinhar

Uso:
    python raio_x.py lancamentos.csv [--total 2026-11=3266,23 ...] [--minimo 545]
                     [--juros 14,5] [--html painel.html] [--json resumo.json]

Saída: um resumo em texto (para a IA explicar), o JSON com tudo e, se pedido,
um painel HTML que abre em qualquer navegador. Só usa a biblioteca padrão.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field

CATEGORIAS = [
    "Mercado", "Alimentação fora", "Transporte", "Saúde", "Casa",
    "Vestuário e beleza", "Assinaturas e apps", "Educação", "Pets",
    "Lazer e presentes", "Compras internacionais", "Tarifas e encargos", "Outros",
]

PALAVRAS_CATEGORIA = [
    ("Tarifas e encargos", r"ANUIDADE|TARIFA|IOF|JUROS|MULTA|ENCARGO|MORA|SEGURO CARTAO|AVAL EMERG|SAQUE"),
    ("Assinaturas e apps", r"ASSINATURA|PREMIUM|MENSAL|STREAM|MUSIC|NUVEM|CLOUD|ICLOUD|SPOTIFY|NETFLIX|DEEZER|YOUTUBE|DISNEY|MAX|HBO|PRIME VIDEO|AMAZONPRIME|GLOBOPLAY|APPLE\.COM|GOOGLE \*|ACADEMIA|SMARTFIT|GYMPASS|WELLHUB"),
    ("Mercado", r"SUPERMERC|MERCADO(?!\s*(PAGO|LIVRE|PAG))|ATACAD|HORTIFRUT|ASSAI|CARREFOUR|EXTRA|PAO DE ACUCAR"),
    ("Alimentação fora", r"RESTAUR|LANCH|PIZZ|PADARIA|DELIVERY|IFOOD|IFD\*|BURGER|CAFE|BAR |JAPONES|SUSHI"),
    ("Transporte", r"POSTO|COMBUST|PETROBRAS|IPIRANGA|SHELL|UBER|99 |99APP|ESTACION|PEDAGIO|SEM PARAR|VELOE|METRO|ONIBUS"),
    ("Saúde", r"FARMAC|DROGA|DROGARIA|CLINICA|LABORAT|HOSPITAL|ODONTO|MEDIC|UNIMED|PLANO SAUDE"),
    ("Pets", r"PET ?SHOP|PETZ|COBASI|PETLOVE|VETERIN|RACAO"),
    ("Educação", r"CURSO|ESCOLA|FACULD|LIVRARIA|EDUCA|IDIOMA"),
    ("Vestuário e beleza", r"VESTE|ROUPA|MODA|CALCAD|SALAO|BELEZA|COSMET|PERFUM|BARBEAR"),
    ("Casa", r"MAGAZINE|CASAS BAHIA|CASA E CONSTRU|MOVEIS|ELETRO|CONSTRU|LEROY|TELHA|MATERIAIS"),
    ("Compras internacionais", r"INTL|USD|EUR|INTERNACIONAL|AMAZON US|ALIEXPRESS|SHEIN|TEMU"),
    ("Lazer e presentes", r"PRESENTE|CINEMA|INGRESSO|SHOW|TEATRO|PARQUE|BRINQUED|KIDS"),
]

PALAVRAS_GENERICAS = {
    "ASSINATURA", "MENSAL", "MENSALIDADE", "BR", "BRA", "SAO", "PAULO", "SP", "RJ",
    "COMPRA", "PAGAMENTO", "PGTO", "LTDA", "SA", "ME", "EIRELI", "TRIP",
}

RE_PARCELA = re.compile(r"(?:PARC(?:ELA)?\.?\s*)?\b(\d{1,2})\s*(?:/|DE)\s*(\d{1,2})\b")
RE_ENCARGO = re.compile(r"JUROS|MULTA|ENCARGO|MORA|ROTATIVO|ATRASO|SAQUE")
RE_ASSINATURA = re.compile(PALAVRAS_CATEGORIA[1][1])


def sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def numero(txt: str) -> float:
    t = str(txt).strip().replace("R$", "").replace(" ", "")
    if not t:
        return 0.0
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    return round(float(t), 2)


def reais(v: float) -> str:
    s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-R$ " if v < 0 else "R$ ") + s


def mes_mais(mes: str, n: int) -> str:
    a, m = map(int, mes.split("-"))
    m += n
    a += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{a:04d}-{m:02d}"


NOMES_MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def mes_curto(mes: str) -> str:
    a, m = mes.split("-")
    return f"{NOMES_MES[int(m) - 1]}/{a}"


@dataclass
class Lanc:
    mes: str
    data: str
    descricao: str
    valor: float
    categoria: str
    chave: str = ""
    parcela: tuple[int, int] | None = None
    adivinhada: bool = False


def chave_de(desc: str) -> str:
    t = sem_acento(desc.upper())
    t = RE_PARCELA.sub(" ", t)
    t = re.sub(r"[*\-_.,/#]", " ", t)
    t = re.sub(r"\d+", " ", t) if not re.search(r"\d+\s*GB", t) else t
    partes = [p for p in t.split() if p not in PALAVRAS_GENERICAS]
    return " ".join(partes) or sem_acento(desc.upper()).strip()


def adivinha_categoria(desc: str) -> str:
    t = sem_acento(desc.upper())
    for cat, padrao in PALAVRAS_CATEGORIA:
        if re.search(padrao, t):
            return cat
    return "Outros"


def ler(caminho: str) -> list[Lanc]:
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        cabecalho = f.readline()
        f.seek(0)
        sep = ";" if ";" in cabecalho else "\t" if "\t" in cabecalho else ","
        linhas = list(csv.DictReader(f, delimiter=sep))
    out: list[Lanc] = []
    for i, r in enumerate(linhas, start=2):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        if not r.get("descricao"):
            continue
        try:
            valor = numero(r.get("valor", ""))
        except ValueError:
            sys.exit(f"Linha {i}: valor ilegível: {r.get('valor')!r}")
        mes = r.get("mes_fatura", "")
        if not re.fullmatch(r"\d{4}-\d{2}", mes):
            sys.exit(f"Linha {i}: mes_fatura deve ser AAAA-MM, veio {mes!r}")
        cat = r.get("categoria", "")
        adiv = False
        if cat not in CATEGORIAS:
            cat, adiv = adivinha_categoria(r["descricao"]), True
        l = Lanc(mes, r.get("data", ""), r["descricao"], valor, cat, adivinhada=adiv)
        l.chave = chave_de(l.descricao)
        m = RE_PARCELA.search(sem_acento(l.descricao.upper()))
        if m:
            a, t = int(m.group(1)), int(m.group(2))
            if 1 <= a <= t <= 48:
                l.parcela = (a, t)
        out.append(l)
    if not out:
        sys.exit("Nenhum lançamento encontrado no arquivo.")
    return out


def analisar(lancs: list[Lanc], totais: dict[str, float], minimo: float | None, juros: float | None) -> dict:
    meses = sorted({l.mes for l in lancs})
    ultimo = meses[-1]
    gastos = [l for l in lancs if not re.search(r"PAGAMENTO (DE )?FATURA|PAGTO FATURA", sem_acento(l.descricao.upper()))]

    # 1. conferência
    conferencia = []
    for m in meses:
        soma = round(sum(l.valor for l in gastos if l.mes == m), 2)
        item = {"mes": m, "soma": soma, "lancamentos": sum(1 for l in gastos if l.mes == m)}
        if m in totais:
            item["total_fatura"] = totais[m]
            item["diferenca"] = round(totais[m] - soma, 2)
            item["confere"] = abs(item["diferenca"]) < 0.01
        conferencia.append(item)

    # 2. categorias
    cat_mes: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    cat_n: dict[str, int] = defaultdict(int)
    for l in gastos:
        cat_mes[l.categoria][l.mes] += l.valor
        if l.mes == ultimo:
            cat_n[l.categoria] += 1
    total_ultimo = sum(l.valor for l in gastos if l.mes == ultimo)
    categorias = []
    for c, por_mes in cat_mes.items():
        v = round(por_mes.get(ultimo, 0.0), 2)
        media = round(sum(por_mes.get(m, 0.0) for m in meses) / len(meses), 2)
        categorias.append({
            "categoria": c, "valor": v, "pct": round(100 * v / total_ultimo, 1) if total_ultimo else 0,
            "lancamentos": cat_n.get(c, 0), "media_mensal": media,
            "por_mes": {m: round(por_mes.get(m, 0.0), 2) for m in meses},
        })
    categorias.sort(key=lambda x: -x["valor"])

    # 3. recorrentes
    por_chave: dict[str, list[Lanc]] = defaultdict(list)
    for l in gastos:
        if l.parcela is None and l.valor > 0:
            por_chave[l.chave].append(l)
    recorrentes = []
    for k, ls in por_chave.items():
        meses_k = sorted({l.mes for l in ls})
        eh_assin = any(l.categoria == "Assinaturas e apps" or RE_ASSINATURA.search(sem_acento(l.descricao.upper())) for l in ls)
        valores_mes = {m: [l.valor for l in ls if l.mes == m] for m in meses_k}
        minimos = [min(v) for v in valores_mes.values()]
        # fora de assinatura, só conta como fixo se aparece todo mês com o mesmo valor (ex.: plano de saúde, seguro)
        estavel = len(meses_k) >= 2 and all(len(v) == 1 for v in valores_mes.values()) and \
            (max(minimos) - min(minimos)) <= 0.02 * min(minimos) and \
            ls[-1].categoria not in ("Mercado", "Alimentação fora", "Transporte", "Lazer e presentes",
                                     "Vestuário e beleza", "Compras internacionais", "Pets")
        if not (eh_assin or estavel):
            continue
        if ultimo not in valores_mes:
            continue  # já não aparece no mês mais recente
        valor_ref = min(valores_mes[ultimo])
        r = {
            "servico": ls[-1].descricao, "chave": k, "categoria": ls[-1].categoria,
            "valor_mes": valor_ref, "valor_ano": round(valor_ref * 12, 2),
            "meses": [mes_curto(m) for m in meses_k], "alertas": [],
        }
        do_ultimo = valores_mes[ultimo]
        if len(do_ultimo) >= 2 and max(do_ultimo) - min(do_ultimo) <= 0.01 * max(do_ultimo):
            datas = [l.data for l in ls if l.mes == ultimo]
            r["alertas"].append({"tipo": "cobranca_em_dobro", "valor": round(sum(do_ultimo) - valor_ref, 2),
                                 "texto": f"cobrado {len(do_ultimo)} vezes na mesma fatura ({', '.join(d for d in datas if d)}): pode ser cobrança em dobro; confira se não é só a data de cobrança que mudou"})
        if len(meses_k) >= 2:
            antes = min(valores_mes[meses_k[0]])
            if valor_ref - antes > 0.01:
                pct = round(100 * (valor_ref - antes) / antes, 1)
                r["alertas"].append({"tipo": "aumento", "valor": round(valor_ref - antes, 2),
                                     "texto": f"subiu de {reais(antes)} para {reais(valor_ref)} (+{str(pct).replace(".", ",")}%) desde {mes_curto(meses_k[0])}"})
        if len(meses) >= 2 and meses_k == [ultimo]:
            r["alertas"].append({"tipo": "nova", "valor": valor_ref,
                                 "texto": f"apareceu pela primeira vez em {mes_curto(ultimo)} (pode ser teste grátis que virou cobrança)"})
        recorrentes.append(r)
    raizes: dict[str, list[dict]] = defaultdict(list)
    for r in recorrentes:
        raizes[r["chave"].split()[0]].append(r)
    for raiz, grupo in raizes.items():
        if len(grupo) >= 2 and len(raiz) >= 4:
            for r in grupo:
                outros = ", ".join(x["servico"] for x in grupo if x is not r)
                r["alertas"].append({"tipo": "mesmo_servico", "valor": 0.0,
                                     "texto": f"mesmo serviço em mais de um plano (também: {outros}); veja se um só basta"})
    recorrentes.sort(key=lambda x: -x["valor_mes"])
    total_rec = round(sum(r["valor_mes"] for r in recorrentes), 2)

    # 4. parcelas do mês mais recente
    parcelas = []
    for l in gastos:
        if l.mes == ultimo and l.parcela:
            a, t = l.parcela
            faltam = t - a
            parcelas.append({
                "compra": RE_PARCELA.sub("", l.descricao).strip(), "parcela": f"{a:02d}/{t:02d}",
                "valor_parcela": l.valor, "faltam": faltam, "ainda_falta": round(l.valor * faltam, 2),
                "ultima": mes_curto(mes_mais(ultimo, faltam)), "_fim": mes_mais(ultimo, faltam),
            })
    parcelas.sort(key=lambda p: -p["ainda_falta"])
    total_parc_mes = round(sum(p["valor_parcela"] for p in parcelas), 2)
    total_parc_falta = round(sum(p["ainda_falta"] for p in parcelas), 2)
    fim_parcelas = mes_curto(max(p["_fim"] for p in parcelas)) if parcelas else None

    # 5. fatura fantasma: o que já está comprometido nos próximos 6 meses
    fantasma = []
    for n in range(1, 7):
        alvo = mes_mais(ultimo, n)
        v_parc = sum(p["valor_parcela"] for p in parcelas if p["faltam"] >= n)
        fantasma.append({"mes": mes_curto(alvo), "parcelas": round(v_parc, 2), "assinaturas": total_rec,
                         "total": round(v_parc + total_rec, 2)})

    # 6. tarifas, encargos e pequenos gastos
    tarifas = [{"descricao": l.descricao, "valor": l.valor, "data": l.data,
                "no_ano": round(l.valor * l.parcela[1], 2) if l.parcela and "ANUIDADE" in l.descricao.upper() else None}
               for l in gastos if l.mes == ultimo and l.categoria == "Tarifas e encargos"]
    encargos = [t for t in tarifas if RE_ENCARGO.search(sem_acento(t["descricao"].upper()))]
    iof = round(sum(t["valor"] for t in tarifas if "IOF" in t["descricao"].upper()), 2)
    pequenos = [l for l in gastos if l.mes == ultimo and 0 < l.valor < 50 and l.parcela is None
                and l.categoria not in ("Assinaturas e apps", "Tarifas e encargos")]
    mesmo_dia = []
    vistos: dict[tuple, int] = defaultdict(int)
    for l in gastos:
        if l.mes == ultimo and l.data:
            vistos[(l.data, l.chave, l.valor)] += 1
    for (d, k, v), n in vistos.items():
        if n >= 2:
            mesmo_dia.append({"data": d, "estabelecimento": k, "valor": v, "vezes": n})

    # 7. pagamento mínimo
    minimo_info = None
    if minimo is not None and total_ultimo:
        sobra = round(total_ultimo - minimo, 2)
        minimo_info = {"minimo": minimo, "sobra_para_o_rotativo": sobra}
        if juros:
            j = juros / 100
            um_mes = round(sobra * (1 + j), 2)
            minimo_info.update({
                "juros_mes_pct": juros,
                "juros_em_1_mes": round(um_mes - sobra, 2),
                "divida_em_1_mes": um_mes,
                "teto_legal": round(sobra * 2, 2),
                "nota": "Pela Lei 14.690/2023, juros e encargos do rotativo e do parcelamento da fatura não podem passar de 100% do valor original da dívida.",
            })

    # 8. índice de saúde da fatura (0 a 100), com os motivos
    pontos, motivos = 100, []
    dobro = [r for r in recorrentes if any(a["tipo"] == "cobranca_em_dobro" for a in r["alertas"])]
    if dobro or mesmo_dia:
        pontos -= 15
        motivos.append(("-15", "possível cobrança em dobro"))
    if encargos:
        pontos -= 25
        motivos.append(("-25", "juros, multa ou encargos na fatura"))
    if total_ultimo and total_parc_mes / total_ultimo > 0.30:
        pontos -= 15
        motivos.append(("-15", "mais de 30% da fatura já é parcela"))
    elif total_ultimo and total_parc_mes / total_ultimo > 0.15:
        pontos -= 8
        motivos.append(("-8", "entre 15% e 30% da fatura é parcela"))
    if total_ultimo and total_rec / total_ultimo > 0.15:
        pontos -= 10
        motivos.append(("-10", "assinaturas passam de 15% da fatura"))
    if any(a["tipo"] == "aumento" for r in recorrentes for a in r["alertas"]):
        pontos -= 5
        motivos.append(("-5", "assinatura que subiu de preço"))
    if any("ANUIDADE" in t["descricao"].upper() for t in tarifas):
        pontos -= 5
        motivos.append(("-5", "paga anuidade"))
    if iof > 0:
        pontos -= 3
        motivos.append(("-3", "IOF de compra internacional"))
    pontos = max(0, pontos)
    faixa = "ótima" if pontos >= 85 else "boa" if pontos >= 70 else "pede atenção" if pontos >= 50 else "no vermelho"

    em_revisao = round(sum(a["valor"] for r in recorrentes for a in r["alertas"] if a["tipo"] in ("cobranca_em_dobro",)), 2)

    return {
        "meses": [mes_curto(m) for m in meses], "mes_atual": mes_curto(ultimo),
        "total_mes_atual": round(total_ultimo, 2), "conferencia": conferencia,
        "categorias": categorias, "recorrentes": recorrentes, "total_recorrentes_mes": total_rec,
        "cobranca_em_dobro_mes": em_revisao,
        "parcelas": [{k: v for k, v in p.items() if not k.startswith("_")} for p in parcelas],
        "parcelas_no_mes": total_parc_mes, "parcelas_ainda_falta": total_parc_falta, "fim_das_parcelas": fim_parcelas,
        "fatura_fantasma": fantasma, "tarifas": tarifas, "encargos": encargos, "iof": iof,
        "pequenos_gastos": {"quantidade": len(pequenos), "total": round(sum(l.valor for l in pequenos), 2)},
        "mesmo_dia_mesmo_valor": mesmo_dia, "pagamento_minimo": minimo_info,
        "indice": {"pontos": pontos, "faixa": faixa, "motivos": motivos},
        "categorias_adivinhadas": sorted({l.descricao for l in lancs if l.adivinhada}),
    }


def texto(r: dict) -> str:
    L = [f"RAIO-X DA FATURA · {r['mes_atual']} (meses lidos: {', '.join(r['meses'])})", ""]
    for c in r["conferencia"]:
        s = f"- {mes_curto(c['mes'])}: soma {reais(c['soma'])} em {c['lancamentos']} lançamentos"
        if "total_fatura" in c:
            s += " · CONFERE com o total" if c["confere"] else f" · NÃO confere: diferença de {reais(c['diferenca'])}"
        L.append(s)
    L += ["", f"CATEGORIAS ({r['mes_atual']}, total {reais(r['total_mes_atual'])})"]
    for c in r["categorias"]:
        extra = f" · média {reais(c['media_mensal'])}" if len(r["meses"]) > 1 else ""
        L.append(f"- {c['categoria']}: {reais(c['valor'])} ({str(c["pct"]).replace(".", ",")}%) · {c['lancamentos']} lanç.{extra}")
    L += ["", f"RECORRENTES (a cobrança repetida conta uma vez): {reais(r['total_recorrentes_mes'])}/mês = {reais(r['total_recorrentes_mes'] * 12)}/ano"]
    for x in r["recorrentes"]:
        al = "; ".join(a["texto"] for a in x["alertas"])
        L.append(f"- {x['servico']}: {reais(x['valor_mes'])}/mês ({reais(x['valor_ano'])}/ano)" + (f"  >> {al}" if al else ""))
    L += ["", f"PARCELAS: {reais(r['parcelas_no_mes'])} neste mês · ainda falta {reais(r['parcelas_ainda_falta'])} · última em {r['fim_das_parcelas']}"]
    for p in r["parcelas"]:
        L.append(f"- {p['compra']} {p['parcela']}: {reais(p['valor_parcela'])} · faltam {p['faltam']} · {reais(p['ainda_falta'])} · última {p['ultima']}")
    L += ["", "FATURA FANTASMA (já comprometido antes de qualquer compra nova)"]
    for f in r["fatura_fantasma"]:
        L.append(f"- {f['mes']}: {reais(f['total'])} (parcelas {reais(f['parcelas'])} + assinaturas {reais(f['assinaturas'])})")
    L += ["", "TARIFAS E ENCARGOS"]
    L += [f"- {t['descricao']}: {reais(t['valor'])}" + (f" (no ano: {reais(t['no_ano'])})" if t.get("no_ano") else "") for t in r["tarifas"]] or ["- nenhuma"]
    if r["mesmo_dia_mesmo_valor"]:
        L.append("MESMO DIA E MESMO VALOR: " + "; ".join(f"{m['estabelecimento']} {reais(m['valor'])} {m['vezes']}x em {m['data']}" for m in r["mesmo_dia_mesmo_valor"]))
    pg = r["pequenos_gastos"]
    L.append(f"PEQUENOS GASTOS (< R$ 50): {pg['quantidade']} compras somam {reais(pg['total'])}")
    if r["pagamento_minimo"]:
        m = r["pagamento_minimo"]
        L.append(f"MÍNIMO: pagando {reais(m['minimo'])}, {reais(m['sobra_para_o_rotativo'])} vão para o rotativo")
        if "juros_em_1_mes" in m:
            L.append(f"  a {str(m['juros_mes_pct']).replace('.', ',')}% ao mês: {reais(m['juros_em_1_mes'])} de juros em 1 mês; a dívida vira {reais(m['divida_em_1_mes'])}; "
                     f"pela Lei 14.690/2023 ela não pode passar de {reais(m['teto_legal'])} (o dobro do que foi para o rotativo)")
    i = r["indice"]
    L += ["", f"ÍNDICE DE SAÚDE DA FATURA: {i['pontos']}/100 ({i['faixa']})"] + [f"  {a} {b}" for a, b in i["motivos"]]
    if r["categorias_adivinhadas"]:
        L.append("Categoria adivinhada pelo script (confira): " + ", ".join(r["categorias_adivinhadas"]))
    return "\n".join(L)


def painel(r: dict) -> str:
    e = html.escape
    cor = {"ótima": "#2C5240", "boa": "#2C5240", "pede atenção": "#B08D4F", "no vermelho": "#C2553F"}[r["indice"]["faixa"]]
    maxc = max((c["valor"] for c in r["categorias"]), default=1) or 1
    barras = "".join(
        f'<div class="row"><span class="lbl">{e(c["categoria"])}</span><span class="bar"><i style="width:{max(2, 100 * c["valor"] / maxc):.1f}%"></i></span>'
        f'<span class="val">{reais(c["valor"])} <small>{str(c["pct"]).replace(".", ",")}%</small></span></div>' for c in r["categorias"] if c["valor"] > 0)
    rec = "".join(
        f'<tr><td>{e(x["servico"])}</td><td class="n">{reais(x["valor_mes"])}</td><td class="n">{reais(x["valor_ano"])}</td>'
        f'<td>{"<br>".join(f"<b class=al>⚠ {e(a["texto"])}</b>" for a in x["alertas"]) or "—"}</td></tr>' for x in r["recorrentes"])
    parc = "".join(
        f'<tr><td>{e(p["compra"])}</td><td>{p["parcela"]}</td><td class="n">{reais(p["valor_parcela"])}</td>'
        f'<td class="n">{reais(p["ainda_falta"])}</td><td>{p["ultima"]}</td></tr>' for p in r["parcelas"]) or '<tr><td colspan="5">Sem parcelas.</td></tr>'
    maxf = max((f["total"] for f in r["fatura_fantasma"]), default=1) or 1
    fant = "".join(
        f'<div class="col"><div class="stk" style="height:{140 * f["total"] / maxf:.0f}px">'
        f'<i class="p" style="height:{100 * f["parcelas"] / f["total"] if f["total"] else 0:.0f}%"></i></div>'
        f'<b>{reais(f["total"]).replace("R$ ", "")}</b><span>{f["mes"]}</span></div>' for f in r["fatura_fantasma"])
    motivos = "".join(f"<li><b>{e(a)}</b> {e(b)}</li>" for a, b in r["indice"]["motivos"]) or "<li>Nenhum ponto de atenção.</li>"
    tar = "".join(f"<li>{e(t['descricao'])}: <b>{reais(t['valor'])}</b></li>" for t in r["tarifas"]) or "<li>Nenhuma tarifa.</li>"
    conf = " · ".join(
        (f"{mes_curto(c['mes'])}: soma confere ✔" if c.get("confere") else
         f"{mes_curto(c['mes'])}: diferença {reais(c['diferenca'])}" if "diferenca" in c else f"{mes_curto(c['mes'])}: {reais(c['soma'])}")
        for c in r["conferencia"])
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Raio-X da fatura · {e(r['mes_atual'])}</title><style>
:root{{--v:#1E3A2C;--v2:#2C5240;--o:#B08D4F;--c:#FAF7F1;--b:#F4EFE4;--t:#1C1B17;--a:#C2553F}}
*{{box-sizing:border-box}}body{{margin:0;font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--c);color:var(--t)}}
header{{background:var(--v);color:var(--c);padding:28px 20px}}header h1{{margin:0;font-size:26px}}header p{{margin:4px 0 0;opacity:.8}}
main{{max-width:960px;margin:auto;padding:20px;display:grid;gap:18px}}
.card{{background:#fff;border:1px solid #e6dfd0;border-radius:14px;padding:18px}}h2{{margin:0 0 12px;font-size:18px;color:var(--v)}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}}.kpi{{background:var(--b);border-radius:12px;padding:14px}}
.kpi small{{display:block;color:#6b6558}}.kpi b{{font-size:22px}}
.score{{display:flex;gap:18px;align-items:center}}.ring{{width:110px;height:110px;border-radius:50%;display:grid;place-items:center;
background:conic-gradient({cor} {r['indice']['pontos'] * 3.6}deg,#e6dfd0 0);flex:none}}.ring span{{background:#fff;width:84px;height:84px;border-radius:50%;display:grid;place-items:center;font-size:28px;font-weight:700;color:{cor}}}
.row{{display:grid;grid-template-columns:170px 1fr 150px;gap:10px;align-items:center;margin:6px 0}}.bar{{background:var(--b);border-radius:6px;height:14px;overflow:hidden}}
.bar i{{display:block;height:100%;background:var(--v2)}}.val{{text-align:right;font-variant-numeric:tabular-nums}}.val small{{color:#8a8372}}
table{{width:100%;border-collapse:collapse;font-size:15px}}td,th{{padding:8px 6px;border-bottom:1px solid #eee6d6;text-align:left;vertical-align:top}}th{{color:#6b6558;font-weight:600}}
.n{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}.al{{color:var(--a);font-weight:600}}
.fant{{display:flex;gap:10px;align-items:flex-end;height:200px}}.col{{flex:1;text-align:center;font-size:13px}}.col b{{display:block}}
.stk{{background:var(--o);border-radius:8px 8px 0 0;display:flex;flex-direction:column-reverse;overflow:hidden}}.stk .p{{background:var(--v2)}}
.leg i{{display:inline-block;width:12px;height:12px;border-radius:3px;margin:0 4px 0 10px;vertical-align:middle}}
footer{{text-align:center;color:#6b6558;font-size:14px;padding:24px}}footer a{{color:var(--v);font-weight:600}}
@media(max-width:600px){{.row{{grid-template-columns:110px 1fr 110px;font-size:14px}}}}
</style></head><body>
<header><h1>Raio-X da fatura · {e(r['mes_atual'])}</h1><p>{e(conf)}</p></header><main>
<section class="kpis"><div class="kpi"><small>Total da fatura</small><b>{reais(r['total_mes_atual'])}</b></div>
<div class="kpi"><small>Assinaturas e recorrentes</small><b>{reais(r['total_recorrentes_mes'])}</b><small>{reais(r['total_recorrentes_mes'] * 12)} por ano</small></div>
<div class="kpi"><small>Parcelas ainda a pagar</small><b>{reais(r['parcelas_ainda_falta'])}</b><small>última em {e(r['fim_das_parcelas'] or '—')}</small></div>
<div class="kpi"><small>Pequenos gastos (&lt; R$ 50)</small><b>{reais(r['pequenos_gastos']['total'])}</b><small>{r['pequenos_gastos']['quantidade']} compras</small></div></section>
<section class="card score"><div class="ring"><span>{r['indice']['pontos']}</span></div><div><h2>Índice de saúde da fatura: {e(r['indice']['faixa'])}</h2><ul>{motivos}</ul></div></section>
<section class="card"><h2>Para onde foi o dinheiro</h2>{barras}</section>
<section class="card"><h2>Assinaturas e cobranças que se repetem</h2><table><tr><th>Serviço</th><th class="n">Mês</th><th class="n">Ano</th><th>Atenção</th></tr>{rec}</table></section>
<section class="card"><h2>Parcelas</h2><table><tr><th>Compra</th><th>Parcela</th><th class="n">Valor</th><th class="n">Ainda falta</th><th>Última</th></tr>{parc}</table></section>
<section class="card"><h2>Fatura fantasma: o que já está comprometido</h2><p>Antes de qualquer compra nova, estes valores já vão aparecer nas próximas faturas.
<span class="leg"><i style="background:var(--v2)"></i>parcelas<i style="background:var(--o)"></i>assinaturas</span></p><div class="fant">{fant}</div></section>
<section class="card"><h2>Tarifas e encargos</h2><ul>{tar}</ul></section>
</main><footer>Leitura educativa, não é recomendação individual.<br>Para ver o filme, mês a mês, com metas e alertas:
<a href="https://www.sudreschool.com.br/luzeia/gratis/?utm_source=instagram&amp;utm_medium=organic_social&amp;utm_campaign=luzeia_gratis&amp;utm_content=h1_fatura">Sudré Luzeia, comece grátis</a></footer></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--total", action="append", default=[], help="AAAA-MM=valor do total impresso na fatura")
    ap.add_argument("--minimo", help="pagamento mínimo da fatura mais recente")
    ap.add_argument("--juros", help="juros do rotativo ao mês, em %, como está na fatura")
    ap.add_argument("--html", help="arquivo do painel HTML")
    ap.add_argument("--json", help="arquivo do resumo JSON")
    a = ap.parse_args()
    totais = {}
    for t in a.total:
        m, v = t.split("=", 1)
        totais[m.strip()] = numero(v)
    r = analisar(ler(a.csv), totais, numero(a.minimo) if a.minimo else None, numero(a.juros) if a.juros else None)
    sys.stdout.reconfigure(encoding="utf-8")
    print(texto(r))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=2)
    if a.html:
        with open(a.html, "w", encoding="utf-8") as f:
            f.write(painel(r))
        print(f"\nPainel salvo em {a.html}")


if __name__ == "__main__":
    main()
