# Acesso a serviços públicos em Curitiba: quem mora longe da unidade mais próxima de cada tipo.
# Uso: python3 acesso.py SAIDA [AAAA_MM_DD_pontosLinha.json.xz]
#   Lê os equipamentos do IPPUC (dados/ippuc/equipamentos), os setores do Censo 2022 reduzidos a um
#   ponto (dados/ibge_censo2022_setores_curitiba.csv, de setores.py) e SAIDA/mapa.json (de mapa.py).
#   Com o arquivo de pontos da URBS, os pontos de ônibus entram como mais um serviço.
#
# Método: cada setor censitário (cerca de 550 moradores) vale pelo seu centro. A distância é em
# linha reta, do centro do setor até a unidade mais próxima do tipo, esteja ela em que bairro
# estiver. "Longe" é estar além do limite do tipo, abaixo; os limites são escolha deste projeto.
# A distância de um bairro ou regional é a mediana dos moradores: metade mora mais perto que ela.
# Distância não é necessidade: bairros de renda alta têm poucas unidades municipais e pouca procura
# por elas. O Censo 2022 ainda não tem renda por setor nos agregados usados aqui, então o painel
# mostra a distância e deixa esse aviso; os pontos de atenção levam a classe "Atenção".
import collections, csv, json, lzma, os, sys
from comum import AQUI, CIDADE, bairros_dos_pontos, ler_dbf, ler_shp, ler_shp_pontos, nome, utm22s

SAIDA = sys.argv[1]
PONTOS = sys.argv[2] if len(sys.argv) > 2 else None
EQUIPAMENTOS = os.path.join(AQUI, 'dados', 'ippuc', 'equipamentos')
SETORES = os.path.join(AQUI, 'dados', 'ibge_censo2022_setores_curitiba.csv')
DIVISA_SHP = os.path.join(AQUI, 'dados', 'ippuc', 'DIVISA_DE_BAIRROS.shp')
LARGURA = 1000            # a mesma área de desenho de mapa.py
# id, nome no plural, nome no singular com artigo, arquivo do IPPUC, limite em metros
SERVICOS = [
    ('saude', 'Unidades de saúde', 'uma unidade de saúde', 'UNIDADE_DE_SAUDE', 1000),
    ('cmei', 'CMEIs (creches)', 'um CMEI', 'CMEI', 1000),
    ('escola', 'Escolas municipais', 'uma escola municipal', 'ESCOLA_MUNICIPAL', 1000),
    ('cras', 'CRAS (assistência social)', 'um CRAS', 'CRAS', 2000),
    ('upa', 'UPAs (pronto atendimento)', 'uma UPA', 'UNIDADE_DE_PRONTO_ATENDIMENTO', 5000),
]
ONIBUS = ('onibus', 'Pontos de ônibus', 'um ponto de ônibus', None, 400)
MIN_BAIRRO = 2000         # moradores para o bairro entrar nas listas dos pontos de atenção
MAXIMO = 6


def n(v, casas=0):
    return f'{v:,.{casas}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def metros(v):
    return f'{n(v / 1000, 1)} km' if v >= 1000 else f'{n(round(v, -1))} m'


regional_de = {r['bairro']: r['regional'] for r in json.load(open(os.path.join(SAIDA, 'mapa.json'), encoding='utf-8'))['rows']}
setores = []                                              # (bairro, moradores, x, y)
for d in csv.DictReader(open(SETORES, encoding='utf-8'), delimiter=';'):
    assert d['bairro'] in regional_de, d['bairro']
    if int(d['moradores']):
        setores.append((d['bairro'], int(d['moradores']), float(d['x']), float(d['y'])))

# Unidades de cada serviço: (nome, bairro, x, y), em metros
unidades, atualizado = {}, {}
for sid, _, _, arquivo, _ in SERVICOS:
    _, linhas = ler_dbf(os.path.join(EQUIPAMENTOS, arquivo + '.dbf'))
    pontos = ler_shp_pontos(os.path.join(EQUIPAMENTOS, arquivo + '.shp'))
    assert len(linhas) == len(pontos)
    unidades[sid] = [(d['NOME_MAPA'] or d['NOME_COMPL'], nome(d['BAIRRO']) if nome(d['BAIRRO']) in regional_de else None, p[0], p[1])
                     for d, p in zip(linhas, pontos) if p and d['INATIVO_EQ'] != '1']
    atualizado[sid] = max(d['DT_ATUALIZ'] for d in linhas)
servicos = list(SERVICOS)
if PONTOS:
    coord = {}
    with lzma.open(PONTOS, 'rt', encoding='utf-8') as f:
        for p in json.load(f):
            coord.setdefault(p['NUM'], (float(p['LAT'].replace(',', '.')), float(p['LON'].replace(',', '.'))))
    bairro_do_ponto = bairros_dos_pontos(coord)
    unidades['onibus'] = [(num, bairro_do_ponto.get(num)) + utm22s(lat, lon) for num, (lat, lon) in coord.items()]
    servicos.append(ONIBUS)

# Distância de cada setor à unidade mais próxima, por serviço
distancia = {}
for sid, *_ in servicos:
    us = [(x, y) for _, _, x, y in unidades[sid]]
    distancia[sid] = [min((x - sx) ** 2 + (y - sy) ** 2 for x, y in us) ** 0.5 for _, _, sx, sy in setores]


def mediana(pares):
    """Mediana ponderada de (valor, peso)."""
    pares = sorted(pares)
    meio, soma = sum(p for _, p in pares) / 2, 0
    for v, p in pares:
        soma += p
        if soma >= meio:
            return v


locais = collections.defaultdict(list)                     # local -> índices dos setores
for i, (bairro, *_r) in enumerate(setores):
    for local in (CIDADE, regional_de[bairro], bairro):
        locais[local].append(i)
tipo_de = lambda local: 'cidade' if local == CIDADE else 'regional' if local in set(regional_de.values()) else 'bairro'
rows = []
for local, idx in locais.items():
    pop = sum(setores[i][1] for i in idx)
    for sid, plural, singular, _, limite in servicos:
        if tipo_de(local) == 'cidade':
            qtd = len(unidades[sid])
        elif tipo_de(local) == 'regional':
            qtd = sum(1 for u in unidades[sid] if u[1] and regional_de[u[1]] == local)
        else:
            qtd = sum(1 for u in unidades[sid] if u[1] == local)
        longe = sum(setores[i][1] for i in idx if distancia[sid][i] > limite)
        rows.append({'local': local, 'tipo': tipo_de(local), 'regional': None if tipo_de(local) != 'bairro' else regional_de[local],
                     'servico': sid, 'servico_nome': plural, 'servico_um': singular, 'limite_m': limite, 'moradores': pop, 'unidades': qtd,
                     'por_10_mil': round(10000 * qtd / pop, 2), 'distancia_mediana_m': round(mediana([(distancia[sid][i], setores[i][1]) for i in idx])),
                     'moradores_longe': longe, 'pct_longe': round(100 * longe / pop, 1)})
ordem = {s[0]: i for i, s in enumerate(servicos)}
rows.sort(key=lambda r: (('cidade', 'regional', 'bairro').index(r['tipo']), r['local'], ordem[r['servico']]))

# Unidades no desenho do mapa (as mesmas contas de mapa.py); os pontos de ônibus ficam de fora
formas = ler_shp(DIVISA_SHP)
xs = [x for f in formas for anel in f for x, _ in anel]
ys = [y for f in formas for anel in f for _, y in anel]
esc = LARGURA / (max(xs) - min(xs))
lista = [{'servico': sid, 'nome': u[0], 'bairro': u[1], 'regional': regional_de.get(u[1]),
          'x': round((u[2] - min(xs)) * esc, 1), 'y': round((max(ys) - u[3]) * esc, 1)}
         for sid, *_ in SERVICOS for u in unidades[sid]]

# Pontos de atenção, por regras fixas
por = {(r['local'], r['servico']): r for r in rows}
bairros = [l for l in locais if tipo_de(l) == 'bairro']
insights = []


def junta(escopo, itens):
    for i, (classe, titulo, texto) in enumerate(itens[:MAXIMO], 1):
        insights.append({'escopo': escopo, 'ordem': i, 'classe': classe, 'titulo': titulo, 'texto': texto})


itens = []
for sid, plural, singular, _, limite in servicos:
    c = por[(CIDADE, sid)]
    piores = sorted([por[(b, sid)] for b in bairros], key=lambda r: -r['moradores_longe'])[:3]
    if c['pct_longe'] >= 5:
        itens.append(('Atenção', f"{n(c['moradores_longe'])} moradores longe de {singular}",
                      f"São {n(c['pct_longe'], 1)}% da cidade a mais de {metros(limite)} da unidade mais próxima, em linha reta. Onde mora mais gente "
                      f"nessa situação: " + '; '.join(f"{r['local']} ({n(r['moradores_longe'])})" for r in piores if r['moradores_longe']) + '.'))
    else:
        itens.append(('Oportunidade', f"{plural}: quase toda a cidade está perto",
                      f"Só {n(c['pct_longe'], 1)}% dos moradores ficam a mais de {metros(limite)} de {singular}; metade mora a até "
                      f"{metros(c['distancia_mediana_m'])}. Aqui o que falta medir é a qualidade e a fila, não a distância."))
junta(CIDADE, sorted(itens, key=lambda i: i[0] != 'Atenção'))

for local in locais:
    if local == CIDADE:
        continue
    itens = []
    eh_bairro = tipo_de(local) == 'bairro'
    onde = 'no bairro' if eh_bairro else 'na regional'
    for sid, plural, singular, _, limite in servicos:
        r, c = por[(local, sid)], por[(CIDADE, sid)]
        if r['moradores'] < (MIN_BAIRRO if eh_bairro else 0):
            continue
        if r['pct_longe'] >= 25 and r['pct_longe'] >= c['pct_longe'] + 10:
            itens.append((-r['moradores_longe'], 'Atenção', f"Longe de {singular}",
                          f"{n(r['moradores_longe'])} moradores ({n(r['pct_longe'], 1)}%) ficam a mais de {metros(limite)} da unidade mais próxima; "
                          f"na cidade, {n(c['pct_longe'], 1)}%. Metade mora a mais de {metros(r['distancia_mediana_m'])}."))
        elif sid != 'onibus' and r['unidades'] == 0 and r['moradores'] >= 5000 and r['pct_longe'] >= 10:
            itens.append((-r['moradores_longe'], 'Atenção', f"Sem {plural.split(' (')[0].lower()} {onde}",
                          f"Não há nenhuma dentro dos limites {'do bairro' if eh_bairro else 'da regional'}, que tem {n(r['moradores'])} moradores; "
                          f"{n(r['pct_longe'], 1)}% deles ficam a mais de {metros(limite)} da mais próxima, em outro bairro."))
        elif sid not in ('onibus', 'upa') and r['moradores'] >= 10000 and r['por_10_mil'] <= c['por_10_mil'] / 2:
            itens.append((0, 'Oportunidade', f"Menos {plural.split(' (')[0].lower()} por morador",
                          f"{n(r['por_10_mil'], 1)} para cada 10 mil moradores, contra {n(c['por_10_mil'], 1)} na cidade. A distância é curta, "
                          f"mas cada unidade atende mais gente: vale olhar a fila e a lotação."))
    itens = [i[1:] for i in sorted(itens, key=lambda i: i[0])]
    if not itens and por[(local, 'saude')]['moradores'] >= MIN_BAIRRO and all(por[(local, s[0])]['pct_longe'] < 5 for s in servicos):
        itens.append(('Oportunidade', 'Tudo por perto',
                      'Menos de 5% dos moradores ficam longe da unidade mais próxima em todos os serviços medidos. Serve de referência de cobertura.'))
    junta(local, itens)

data = lambda s: f'{s[6:8]}/{s[4:6]}/{s[:4]}'
meta = [
    {'label': 'Equipamentos', 'value': 'IPPUC, geodownloads. Última atualização de cada cadastro: '
     + '; '.join(f'{plural}: {data(atualizado[sid])}' for sid, plural, *_ in SERVICOS)},
    {'label': 'Moradores', 'value': f'IBGE, Censo 2022, malha de setores com atributos: {len(setores)} setores com moradores'},
    {'label': 'Pontos de ônibus', 'value': os.path.basename(PONTOS) + ' (URBS, espelho C3SL/UFPR)' if PONTOS else 'não usados'},
    {'label': 'Método', 'value': 'Distância em linha reta do centro do setor censitário até a unidade mais próxima. Limites: '
     + '; '.join(f'{plural}: {metros(limite)}' for _, plural, _, _, limite in servicos)},
    {'label': 'Script', 'value': 'acesso.py'},
]
for nome_arq, linhas in (('acesso', rows), ('acesso_unidades', lista), ('acesso_insights', insights)):
    with open(os.path.join(SAIDA, nome_arq + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'rows': linhas, 'meta': meta}, f, ensure_ascii=False, separators=(',', ':'))
    print(nome_arq, len(linhas), file=sys.stderr)
