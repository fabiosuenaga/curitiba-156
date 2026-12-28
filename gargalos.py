# Gargalos da Central 156 de Curitiba: pedidos sem conclusao e parados ha mais
# de 90 dias, por servico (assunto + subdivisao) e por orgao, para a cidade
# toda e para cada bairro.
# Entrada: CSV "AAAA-MM-DD_156_-_Base_de_Dados.csv" do portal de dados abertos.
# Censo: agregados por bairro do Censo 2022 do IBGE (so para a grafia dos nomes).
# Saida: gargalos_resumo.json, gargalos_servicos.json, gargalos_orgaos.json ({rows, meta}).
import csv, sys, json, os, re, statistics, unicodedata, collections as C, datetime as D

ENTRADA, CENSO, SAIDA = sys.argv[1], sys.argv[2], sys.argv[3]
CIDADE = 'Toda a cidade'
CURITIBA = '4106902'
FECHADO = {'Concluído', 'Respondido'}
DIAS_PARADO = 90
MAX_SERVICOS, MAX_ORGAOS = 15, 10
MINUSC = {'Da', 'De', 'Do', 'Das', 'Dos'}
# Grafias da base 156 que diferem das do IBGE (as mesmas regras do agrega.py).
APELIDOS = {'BUTIATUVINHA': 'BOTIATUVINHA', 'CIDADE INDUSTRIAL': 'CIDADE INDUSTRIAL DE CURITIBA'}
MANTER_NOME_156 = {'BUTIATUVINHA'}
# Data de referencia: a do nome do arquivo.
REF = D.datetime.strptime(re.match(r'\d{4}-\d{2}-\d{2}', os.path.basename(ENTRADA)).group(0), '%Y-%m-%d').date()

def chave(s):
    s = unicodedata.normalize('NFD', s.upper().strip())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')

censo = {}
with open(CENSO, encoding='latin1', newline='') as f:
    for d in csv.DictReader(f, delimiter=';'):
        if d['CD_MUN'] == CURITIBA: censo[chave(d['NM_BAIRRO'])] = d['NM_BAIRRO']

def nome(b):
    k = chave(b)
    if k not in MANTER_NOME_156 and APELIDOS.get(k, k) in censo: return censo[APELIDOS.get(k, k)]
    p = [w.capitalize() for w in b.strip().split()]
    return ' '.join(w.lower() if w in MINUSC and i else w for i, w in enumerate(p))

def data(s):
    try: return D.datetime.strptime(s.strip()[:10], '%d/%m/%Y').date()
    except ValueError: return None

class G:
    def __init__(s): s.n = 0; s.pend = 0; s.parados = 0; s.p180 = 0; s.dias = []; s.nomes = C.Counter()
    def soma(s, pend, parado, p180, dias, orgao):
        s.n += 1; s.pend += pend; s.parados += parado; s.p180 += p180; s.nomes[orgao] += 1
        if dias is not None: s.dias.append(dias)

serv = C.defaultdict(lambda: C.defaultdict(G))   # bairro -> (assunto, subdivisao) -> G
org = C.defaultdict(lambda: C.defaultdict(G))    # bairro -> orgao em maiusculas -> G
tudo = C.defaultdict(G)                          # bairro -> G
with open(ENTRADA, encoding='utf-8-sig', newline='') as f:
    for d in csv.DictReader(f, delimiter=';'):
        a, b = data(d['DataCriacao']), data(d['DataResposta'])
        if not a: continue
        pend = d['Situacao'].strip() not in FECHADO
        idade = (REF - a).days
        parado = pend and idade > DIAS_PARADO
        p180 = pend and idade > 180
        dias = (b - a).days if b and b >= a else None
        o = d['Orgao'].strip()
        s = (d['Assunto'].strip(), d['Subdivisao'].strip())
        for k in [CIDADE] + ([nome(d['Bairro'])] if d['Bairro'].strip() else []):
            serv[k][s].soma(pend, parado, p180, dias, o)
            org[k][o.upper()].soma(pend, parado, p180, dias, o)   # a base mistura maiusculas e minusculas
            tudo[k].soma(pend, parado, p180, dias, o)

def med(v): return int(statistics.median(v)) if v else None
def pct(a, b): return round(100 * a / b, 1) if b else None
def linha(x, t):
    return {'pedidos': x.n, 'sem_conclusao': x.pend, 'pct_sem_conclusao': pct(x.pend, x.n),
            'parados_90': x.parados, 'pct_dos_parados': pct(x.parados, t.parados), 'mediana_dias': med(x.dias)}

resumo, servicos, orgaos = [], [], []
for k in [CIDADE] + sorted(b for b in tudo if b != CIDADE):
    t = tudo[k]
    # So entram servicos e orgaos com ao menos um pedido parado.
    ss = [(s, x) for s, x in sorted(serv[k].items(), key=lambda kv: (-kv[1].parados, -kv[1].pend)) if x.parados][:MAX_SERVICOS]
    oo = [x for x in sorted(org[k].values(), key=lambda x: (-x.parados, -x.pend)) if x.parados]
    for (a, s), x in ss:
        servicos.append({'bairro': k, 'servico': f'{a}: {s}' if s else a, 'orgao': x.nomes.most_common(1)[0][0], **linha(x, t)})
    for x in oo[:MAX_ORGAOS]:
        orgaos.append({'bairro': k, 'orgao': x.nomes.most_common(1)[0][0], **linha(x, t)})
    resumo.append({'bairro': k, 'pedidos': t.n, 'sem_conclusao': t.pend, 'pct_sem_conclusao': pct(t.pend, t.n),
        'parados_90': t.parados, 'pct_parados_90': pct(t.parados, t.pend), 'parados_180': t.p180,
        'orgao_1': oo[0].nomes.most_common(1)[0][0] if oo else None,
        'orgao_2': oo[1].nomes.most_common(1)[0][0] if len(oo) > 1 else None,
        'pct_parados_2_orgaos': pct(oo[0].parados + oo[1].parados, t.parados) if len(oo) > 1 else None,
        'data_referencia': REF.isoformat()})

codigo = open(os.path.abspath(__file__), encoding='utf-8').read()
meta = [{'label': 'gargalos.py', 'value': codigo, 'type': 'code', 'lang': 'python'},
        {'label': 'Entrada', 'value': os.path.basename(ENTRADA)},
        {'label': 'Origem', 'value': 'Portal de Dados Abertos de Curitiba, base 156 (espelho C3SL/UFPR)'}]
for arq, rows in (('gargalos_resumo', resumo), ('gargalos_servicos', servicos), ('gargalos_orgaos', orgaos)):
    with open(os.path.join(SAIDA, arq + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, allow_nan=False)
    print(arq, len(rows))
