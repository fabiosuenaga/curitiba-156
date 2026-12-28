# Gargalos da Central 156 de Curitiba: pedidos sem conclusão e parados há mais
# de 90 dias, por serviço (assunto + subdivisão) e por órgão, para a cidade,
# cada regional e cada bairro. Sempre no ano inteiro.
# Uso: python3 gargalos.py BASE.csv SAIDA
# Saída: gargalos_resumo.json, gargalos_servicos.json, gargalos_orgaos.json ({rows, meta}).
import sys, json, os, collections as C
from comum import *

ENTRADA, SAIDA = sys.argv[1], sys.argv[2]
DIAS_PARADO = 90
MAX_SERVICOS, MAX_ORGAOS = 15, 10
REF = data_do_arquivo(ENTRADA)
resolver_regionais(ENTRADA)

class G:
    def __init__(s): s.n = 0; s.pend = 0; s.parados = 0; s.p180 = 0; s.dias = []; s.nomes = C.Counter()
    def soma(s, pend, parado, p180, dias, orgao):
        s.n += 1; s.pend += pend; s.parados += parado; s.p180 += p180; s.nomes[orgao] += 1
        if dias is not None: s.dias.append(dias)

serv = C.defaultdict(lambda: C.defaultdict(G))   # local -> (assunto, subdivisão) -> G
org = C.defaultdict(lambda: C.defaultdict(G))    # local -> órgão em maiúsculas -> G
tudo = C.defaultdict(G)                          # local -> G
for d in ler_pedidos(ENTRADA):
    a, b = data(d['DataCriacao']), data(d['DataResposta'])
    if not a: continue
    pend = d['Situacao'].strip() not in FECHADO
    idade = (REF - a).days
    parado = pend and idade > DIAS_PARADO
    p180 = pend and idade > 180
    dias = (b - a).days if b and b >= a else None
    o = d['Orgao'].strip()
    s = (d['Assunto'].strip(), d['Subdivisao'].strip())
    for k in locais(d):
        serv[k][s].soma(pend, parado, p180, dias, o)
        org[k][o.upper()].soma(pend, parado, p180, dias, o)   # a base mistura maiúsculas e minúsculas
        tudo[k].soma(pend, parado, p180, dias, o)

def linha(x, t):
    return {'pedidos': x.n, 'sem_conclusao': x.pend, 'pct_sem_conclusao': pct(x.pend, x.n),
            'parados_90': x.parados, 'pct_dos_parados': pct(x.parados, t.parados), 'mediana_dias': med(x.dias)}

resumo, servicos, orgaos = [], [], []
for k in [CIDADE] + REGIONAIS + sorted(b for b in tudo if tipo_local(b) == 'bairro'):
    t = tudo[k]
    # Só entram serviços e órgãos com ao menos um pedido parado.
    ss = [(s, x) for s, x in sorted(serv[k].items(), key=lambda kv: (-kv[1].parados, -kv[1].pend)) if x.parados][:MAX_SERVICOS]
    oo = [x for x in sorted(org[k].values(), key=lambda x: (-x.parados, -x.pend)) if x.parados]
    for (a, s), x in ss:
        servicos.append({'local': k, 'servico': f'{a}: {s}' if s else a, 'orgao': x.nomes.most_common(1)[0][0], **linha(x, t)})
    for x in oo[:MAX_ORGAOS]:
        orgaos.append({'local': k, 'orgao': x.nomes.most_common(1)[0][0], **linha(x, t)})
    resumo.append({'local': k, 'pedidos': t.n, 'sem_conclusao': t.pend, 'pct_sem_conclusao': pct(t.pend, t.n),
        'parados_90': t.parados, 'pct_parados_90': pct(t.parados, t.pend), 'parados_180': t.p180,
        'orgao_1': oo[0].nomes.most_common(1)[0][0] if oo else None,
        'orgao_2': oo[1].nomes.most_common(1)[0][0] if len(oo) > 1 else None,
        'pct_parados_2_orgaos': pct(oo[0].parados + oo[1].parados, t.parados) if len(oo) > 1 else None,
        'data_referencia': REF.isoformat()})

meta = [{'label': 'Entrada', 'value': os.path.basename(ENTRADA)}, {'label': 'Origem', 'value': ORIGEM},
        {'label': 'Script', 'value': 'gargalos.py'}]
for arq, rows in (('gargalos_resumo', resumo), ('gargalos_servicos', servicos), ('gargalos_orgaos', orgaos)):
    with open(os.path.join(SAIDA, arq + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    print(arq, len(rows))
