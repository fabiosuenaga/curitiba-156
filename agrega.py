# Agrega a base da Central 156 de Curitiba por local (cidade, regional e bairro)
# e por período (ano, semestres e meses).
# Uso: python3 agrega.py BASE.csv SAIDA [ANTERIOR.csv]
#   BASE: "AAAA-MM-DD_156_-_Base_de_Dados.csv" do portal de dados abertos.
#   ANTERIOR (opcional): o CSV do fim do ano anterior, para comparar os dois anos.
# Saída em SAIDA, no formato {rows, meta}:
#   bairros_<periodo>.json, assuntos_<periodo>.json, canais_<periodo>.json e meses.json,
#   com <periodo> = ano, S1, S2, M01 ... M12.
import sys, json, os, calendar, collections as C
from comum import *

ENTRADA, SAIDA = sys.argv[1], sys.argv[2]
ANTERIOR = sys.argv[3] if len(sys.argv) > 3 else None
REF = data_do_arquivo(ENTRADA)
GRUPOS = {'Solicitação': 'Solicitações', 'Reclamação': 'Reclamações e denúncias', 'Denúncia': 'Reclamações e denúncias'}
TODOS = 'Todos'
ORDEM_GRUPOS = [TODOS, 'Solicitações', 'Reclamações e denúncias']
PERIODOS = ['ano', 'S1', 'S2'] + [f'M{m:02d}' for m in range(1, 13)]
MAX_ASSUNTOS = 10

def periodos(mes):
    return ['ano', 'S1' if mes <= 6 else 'S2', f'M{mes:02d}']

divididos = resolver_regionais(ENTRADA)

class G:
    def __init__(s):
        s.n = 0; s.pend = 0; s.dias = []; s.canal = C.Counter()
        s.ass = C.defaultdict(lambda: C.defaultdict(lambda: [0, 0, []]))   # grupo -> assunto -> [n, pendentes, dias]

g = C.defaultdict(G)                 # (periodo, local) -> G
mes_atual = C.defaultdict(C.Counter) # local -> mes -> pedidos
for d in ler_pedidos(ENTRADA):
    a, b = data(d['DataCriacao']), data(d['DataResposta'])
    if not a: continue
    pend = d['Situacao'].strip() not in FECHADO
    dias = (b - a).days if b and b >= a else None
    grupos = [TODOS] + ([GRUPOS[d['Tipo'].strip()]] if d['Tipo'].strip() in GRUPOS else [])
    ass, canal = d['Assunto'].strip(), d['Origem'].strip()
    for k in locais(d):
        mes_atual[k][a.month] += 1
        for p in periodos(a.month):
            x = g[(p, k)]; x.n += 1; x.pend += pend; x.canal[canal] += 1
            if dias is not None: x.dias.append(dias)
            for gr in grupos:
                s = x.ass[gr][ass]; s[0] += 1; s[1] += pend
                if dias is not None: s[2].append(dias)

# Ano anterior: totais e assuntos de cada período, só até o mesmo dia do ano, e os meses inteiros.
ant = C.Counter()                    # (periodo, local) -> pedidos
ant_ass = C.Counter()                # (periodo, local, assunto) -> pedidos
mes_antes = C.defaultdict(C.Counter)
if ANTERIOR:
    for d in ler_pedidos(ANTERIOR):
        a = data(d['DataCriacao'])
        if not a or a.year != REF.year - 1: continue
        ate = (a.month, a.day) <= (REF.month, REF.day)
        ass = d['Assunto'].strip()
        for k in locais(d):
            mes_antes[k][a.month] += 1
            if ate:
                for p in periodos(a.month):
                    ant[(p, k)] += 1; ant_ass[(p, k, ass)] += 1

todos_locais = [CIDADE] + REGIONAIS + sorted(k for k in mes_atual if tipo_local(k) == 'bairro')
meta = [{'label': 'Entrada', 'value': os.path.basename(ENTRADA)},
        {'label': 'Ano anterior', 'value': os.path.basename(ANTERIOR) if ANTERIOR else 'não informado'},
        {'label': 'Origem', 'value': ORIGEM},
        {'label': 'População', 'value': 'IBGE, Censo 2022, agregados por bairro (básico, v0001)'},
        {'label': 'Regionais', 'value': 'IPPUC, divisa de bairros; bairros divididos entre regionais: ' + (', '.join(f'{b} -> {r}' for b, r in divididos.items()) or 'nenhum')},
        {'label': 'Script', 'value': 'agrega.py'}]

def grava(arq, rows):
    with open(os.path.join(SAIDA, arq + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))

for p in PERIODOS:
    vazio = G()
    X = {k: g.get((p, k), vazio) for k in todos_locais}
    so_bairros = [k for k in todos_locais if tipo_local(k) == 'bairro']
    pos = {k: i + 1 for i, k in enumerate(sorted(so_bairros, key=lambda k: -X[k].n))}
    pos_taxa = {k: i + 1 for i, k in enumerate(sorted(so_bairros, key=lambda k: -X[k].n / populacao(k)))}
    bairros, assuntos, canais = [], [], []
    for k in todos_locais:
        x = X[k]; pop = populacao(k); tipo = tipo_local(k)
        top = sorted(x.ass[TODOS].items(), key=lambda kv: -kv[1][0])
        antes = ant.get((p, k), 0) if ANTERIOR else None
        bairros.append({'local': k, 'tipo': tipo,
            'regional': regional_do_bairro.get(k, '').replace('Regional ', '') if tipo == 'bairro' else '',
            'pedidos': x.n, 'pct_da_cidade': pct(x.n, X[CIDADE].n), 'populacao': pop, 'por_mil': por_mil(x.n, pop),
            'posicao': pos.get(k), 'posicao_por_mil': pos_taxa.get(k),
            'pendentes': x.pend, 'pct_pendentes': pct(x.pend, x.n), 'mediana_dias': med(x.dias),
            'assunto_principal': top[0][0] if top else None,
            'pct_assunto_principal': pct(top[0][1][0], x.n) if top else None,
            'pedidos_ano_anterior': antes, 'var_ano_pct': var(x.n, antes) if antes else None,
            'data_referencia': REF.isoformat()})
        for gr in ORDEM_GRUPOS:
            tot = sum(v[0] for v in x.ass[gr].values())
            for a, (n, pe, dd) in sorted(x.ass[gr].items(), key=lambda kv: -kv[1][0])[:MAX_ASSUNTOS]:
                an = ant_ass.get((p, k, a), 0) if ANTERIOR and gr == TODOS else None
                assuntos.append({'local': k, 'grupo': gr, 'assunto': a, 'pedidos': n, 'pct_do_grupo': pct(n, tot),
                    'mediana_dias': med(dd), 'pct_pendentes': pct(pe, n),
                    'pedidos_ano_anterior': an, 'var_ano_pct': var(n, an) if an else None})
        for c, n in x.canal.most_common():
            canais.append({'local': k, 'canal': c, 'pedidos': n, 'pct': pct(n, x.n)})
    grava('bairros_' + p, bairros); grava('assuntos_' + p, assuntos); grava('canais_' + p, canais)

meses = [{'local': k, 'mes': f'{REF.year}-{m:02d}', 'pedidos': mes_atual[k].get(m, 0),
          'pedidos_ano_anterior': mes_antes[k].get(m, 0) if ANTERIOR else None}
         for k in todos_locais for m in range(1, 13)]
grava('meses', meses)
print('locais', len(todos_locais), '| períodos', len(PERIODOS), '| divididos', divididos)
