# Agrega a base da Central 156 de Curitiba por bairro.
# Entrada: CSV "AAAA-MM-DD_156_-_Base_de_Dados.csv" do portal de dados abertos.
# Populacao: agregados por bairro do Censo 2022 do IBGE (basico, coluna v0001).
# Saida: bairros.json, assuntos.json, meses.json no formato {rows, meta}.
import csv, sys, json, os, statistics, unicodedata, collections as C, datetime as D

ENTRADA, CENSO, SAIDA = sys.argv[1], sys.argv[2], sys.argv[3]
CURITIBA = '4106902'
# Grafias da base 156 que diferem das do IBGE.
APELIDOS = {'BUTIATUVINHA': 'BOTIATUVINHA', 'CIDADE INDUSTRIAL': 'CIDADE INDUSTRIAL DE CURITIBA'}
MANTER_NOME_156 = {'BUTIATUVINHA'}
CIDADE = 'Toda a cidade'
FECHADO = {'Concluído', 'Respondido'}
MINUSC = {'Da', 'De', 'Do', 'Das', 'Dos'}

def chave(s):
    s = unicodedata.normalize('NFD', s.upper().strip())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')

# Populacao e nome com acento de cada bairro de Curitiba, pela chave sem acento.
censo = {}
with open(CENSO, encoding='latin1', newline='') as f:
    for d in csv.DictReader(f, delimiter=';'):
        if d['CD_MUN'] == CURITIBA:
            censo[chave(d['NM_BAIRRO'])] = (d['NM_BAIRRO'], int(d['v0001']))
POP_CIDADE = sum(p for _, p in censo.values())

def nome(b):
    k = chave(b)
    if k not in MANTER_NOME_156 and APELIDOS.get(k, k) in censo:
        return censo[APELIDOS.get(k, k)][0]
    p = [w.capitalize() for w in b.strip().split()]
    return ' '.join(w.lower() if w in MINUSC and i else w for i, w in enumerate(p))

def populacao(k):
    if k == CIDADE: return POP_CIDADE
    c = chave(k)
    return censo[APELIDOS.get(c, c)][1]

def por_mil(n, pop): return round(1000 * n / pop, 1) if pop else None

def data(s):
    try: return D.datetime.strptime(s.strip()[:10], '%d/%m/%Y').date()
    except ValueError: return None

class G:
    def __init__(s):
        s.n = 0; s.pend = 0; s.dias = []; s.reg = C.Counter()
        s.ass = C.defaultdict(lambda: [0, 0, []]); s.mes = C.Counter()

g = C.defaultdict(G)
with open(ENTRADA, encoding='utf-8-sig', newline='') as f:
    for d in csv.DictReader(f, delimiter=';'):
        a, b = data(d['DataCriacao']), data(d['DataResposta'])
        if not a: continue
        pend = d['Situacao'].strip() not in FECHADO
        dias = (b - a).days if b and b >= a else None
        chaves = [CIDADE] + ([nome(d['Bairro'])] if d['Bairro'].strip() else [])
        for k in chaves:
            x = g[k]; x.n += 1; x.pend += pend; x.mes[a.strftime('%Y-%m')] += 1
            x.reg[d['Regional'].replace('Unidade Regional ', '').strip()] += 1
            s = x.ass[d['Assunto'].strip()]; s[0] += 1; s[1] += pend
            if dias is not None: x.dias.append(dias); s[2].append(dias)

def med(v): return int(statistics.median(v)) if v else None
def pct(a, b): return round(100 * a / b, 1) if b else None

ordem = sorted((k for k in g if k != CIDADE), key=lambda k: -g[k].n)
taxa = sorted(ordem, key=lambda k: -g[k].n / populacao(k))
pos_taxa = {k: i + 1 for i, k in enumerate(taxa)}
bairros, assuntos, meses = [], [], []
for pos, k in enumerate([CIDADE] + ordem):
    x = g[k]; pop = populacao(k)
    top = sorted(x.ass.items(), key=lambda kv: -kv[1][0])
    bairros.append({'bairro': k, 'posicao': pos or None,
        'regional': '' if k == CIDADE else x.reg.most_common(1)[0][0],
        'pedidos': x.n, 'populacao': pop, 'por_mil': por_mil(x.n, pop),
        'posicao_por_mil': pos_taxa.get(k), 'pendentes': x.pend, 'pct_pendentes': pct(x.pend, x.n),
        'mediana_dias': med(x.dias), 'assunto_principal': top[0][0],
        'pct_assunto_principal': pct(top[0][1][0], x.n)})
    for a, (n, p, dd) in top[:10]:
        assuntos.append({'bairro': k, 'assunto': a, 'pedidos': n,
            'por_mil': por_mil(n, pop), 'pct_do_bairro': pct(n, x.n), 'mediana_dias': med(dd), 'pct_pendentes': pct(p, n)})
    for m in sorted(g[CIDADE].mes):
        meses.append({'bairro': k, 'mes': m, 'pedidos': x.mes.get(m, 0)})

codigo = open(os.path.abspath(__file__), encoding='utf-8').read()
meta = [{'label': 'agrega.py', 'value': codigo, 'type': 'code', 'lang': 'python'},
        {'label': 'Entrada', 'value': os.path.basename(ENTRADA)},
        {'label': 'Origem', 'value': 'Portal de Dados Abertos de Curitiba, base 156 (espelho C3SL/UFPR)'},
        {'label': 'População', 'value': 'IBGE, Censo 2022, agregados por bairro (básico, v0001): ' + os.path.basename(CENSO)}]
for nome_arq, rows in (('bairros', bairros), ('assuntos', assuntos), ('meses', meses)):
    with open(os.path.join(SAIDA, nome_arq + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, allow_nan=False)
    print(nome_arq, len(rows))
