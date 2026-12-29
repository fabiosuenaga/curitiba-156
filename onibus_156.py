# Cruza as reclamações de ônibus registradas na Central 156 com a pontualidade medida pelo GPS.
# Uso: python3 onibus_156.py BASE.csv SAIDA   (depois de onibus.py; lê SAIDA/onibus_areas.json e onibus_resumo.json)
#   BASE: "AAAA-MM-DD_156_-_Base_de_Dados.csv" do portal de dados abertos.
# Gera onibus_reclamacoes.json, uma linha para a rede, cada regional e cada bairro:
#   area, tipo, regional, moradores, horario (atraso + adianto), atraso, adianto, parada, oferta,
#   horario_por_10_mil, programadas, pct_no_horario, pct_atrasadas, amostra_pequena, quadro e, só na rede, correlacao_bairros.
# E onibus_reclamacoes_semanas.json: registros de horário por semana (segunda a domingo) na rede, em cada regional e bairro.
import collections as C, datetime, json, os, sys
from comum import *

ENTRADA, SAIDA = sys.argv[1], sys.argv[2]
REDE = 'Toda a rede'
ORGAO = 'Urbanização de Curitiba'
# Subdivisões do 156 que falam do serviço na rua; cartão, ponto e conduta ficam de fora.
TEMAS = {'Atrasar o horário durante a operação': 'atraso',
         'Adiantar o horário durante a operação': 'adianto',
         'Não atender sinal de parada para embarque ou desembarque': 'parada',
         'Melhoria na oferta de veículos/viagens': 'oferta',
         'Alteração de horário': 'oferta'}
FORA = {'Elogio', 'Sugestão'}
MIN_PARTIDAS = 200            # partidas programadas para o bairro entrar na comparação
MIN_REGISTROS = 5             # registros de horário para o bairro contar como "reclama muito"
FOLGA = 3                     # pontos de diferença para a rede, para cima ou para baixo
MUITO, POUCO = 1.5, 1 / 1.5   # vezes a taxa da cidade


def le(nome):
    return json.load(open(os.path.join(SAIDA, nome + '.json'), encoding='utf-8'))


conta = C.defaultdict(C.Counter)
por_semana = C.Counter()                 # (segunda-feira, local) -> registros de atraso ou adianto
for d in ler_pedidos(ENTRADA):
    tema = TEMAS.get(d['Subdivisao'].strip())
    dia = data(d['DataCriacao'])
    if not tema or d['Orgao'].strip() != ORGAO or d['Tipo'].strip() in FORA or not dia:
        continue
    segunda = dia - datetime.timedelta(days=dia.weekday())
    for k in locais(d):
        conta[k][tema] += 1
        if tema in ('atraso', 'adianto'):
            por_semana[(segunda, k)] += 1

areas = le('onibus_areas')
medido = {r['area']: r for r in areas['rows']}
rede = next(r for r in le('onibus_resumo')['rows'] if r['escopo'] == REDE)
taxa = lambda k: round(10000 * (conta[k]['atraso'] + conta[k]['adianto']) / populacao(k), 1)
taxa_cidade = taxa(CIDADE)


def quadro(k, m):
    """Onde o GPS e o 156 concordam e onde não: só para áreas com partidas suficientes."""
    if not m or m['programadas'] < MIN_PARTIDAS or m['pct_no_horario'] is None:
        return ''
    registros = conta[k]['atraso'] + conta[k]['adianto']
    baixa, alta = m['pct_no_horario'] <= rede['pct_no_horario'] - FOLGA, m['pct_no_horario'] >= rede['pct_no_horario'] + FOLGA
    muito, pouco = taxa(k) >= MUITO * taxa_cidade and registros >= MIN_REGISTROS, taxa(k) <= POUCO * taxa_cidade
    if baixa and muito: return 'Pouco pontual e reclama'
    if baixa and pouco: return 'Pouco pontual e quase não reclama'
    if alta and muito: return 'Pontual e reclama'
    return ''


def postos(v):
    ordem = sorted(range(len(v)), key=lambda i: v[i])
    p = [0.0] * len(v); i = 0
    while i < len(ordem):                     # empates recebem a média dos postos
        j = i
        while j + 1 < len(ordem) and v[ordem[j + 1]] == v[ordem[i]]: j += 1
        for q in range(i, j + 1): p[ordem[q]] = (i + j) / 2
        i = j + 1
    return p


def correlacao(x, y):
    x, y = postos(x), postos(y)
    mx, my = sum(x) / len(x), sum(y) / len(y)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y)) ** 0.5


bairros = sorted(k for k in set(conta) | set(medido) if tipo_local(k) == 'bairro')
comparaveis = [k for k in bairros if k in medido and medido[k]['programadas'] >= MIN_PARTIDAS and medido[k]['pct_no_horario'] is not None]
rho = round(correlacao([taxa(k) for k in comparaveis], [medido[k]['pct_no_horario'] for k in comparaveis]), 2)

rows = []
for k in [CIDADE] + REGIONAIS + bairros:
    tipo = tipo_local(k)
    m = rede if k == CIDADE else medido.get(k)
    c = conta[k]
    rows.append({'area': REDE if k == CIDADE else k, 'tipo': 'rede' if k == CIDADE else tipo,
                 'regional': regional_do_bairro.get(k, '') if tipo == 'bairro' else (k if tipo == 'regional' else ''),
                 'moradores': populacao(k), 'horario': c['atraso'] + c['adianto'],
                 'atraso': c['atraso'], 'adianto': c['adianto'], 'parada': c['parada'], 'oferta': c['oferta'],
                 'horario_por_10_mil': taxa(k),
                 'programadas': m['programadas'] if m else None,
                 'pct_no_horario': m['pct_no_horario'] if m else None,
                 'pct_atrasadas': m['pct_atrasadas'] if m else None,
                 'amostra_pequena': bool(m.get('amostra_pequena')) if m else False,
                 'quadro': '' if k == CIDADE else quadro(k, m),
                 'correlacao_bairros': rho if k == CIDADE else None,
                 'bairros_comparados': len(comparaveis) if k == CIDADE else None})

REF = data_do_arquivo(ENTRADA)
dias = next(m['value'] for m in areas['meta'] if m['label'] == 'Dias').split(', ')
meta = [{'label': 'Entrada', 'value': os.path.basename(ENTRADA)},
        {'label': 'Período das reclamações', 'value': f'01/01/{REF.year} a {REF.strftime("%d/%m/%Y")}'},
        {'label': 'Período dos ônibus', 'value': f'{dias[0]} a {dias[-1]}'},
        {'label': 'Origem', 'value': ORIGEM + '; pontualidade de onibus.py'},
        {'label': 'O que conta', 'value': f'Registros da {ORGAO} (URBS), menos elogios e sugestões, nas subdivisões: ' + '; '.join(TEMAS)},
        {'label': 'Quadro', 'value': f'Pontualidade {FOLGA} pontos abaixo ou acima da rede; registros de horário por 10 mil moradores '
                                     f'{MUITO} vez a taxa da cidade ou mais (com pelo menos {MIN_REGISTROS} registros), ou {POUCO:.2f} vez ou menos. '
                                     f'Só áreas com {MIN_PARTIDAS} partidas programadas ou mais.'},
        {'label': 'Correlação', 'value': 'De postos (Spearman), entre registros de horário por 10 mil moradores e partidas no horário, nos bairros comparáveis.'},
        {'label': 'Script', 'value': 'onibus_156.py'}]
with open(os.path.join(SAIDA, 'onibus_reclamacoes.json'), 'w', encoding='utf-8') as f:
    json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
# Semanas inteiras dentro da base: a que começa antes de 1º de janeiro e a que ainda não acabou ficam de fora.
um = datetime.timedelta(days=1)
segundas = sorted({s for s, _ in por_semana if s.year == REF.year and s + 6 * um <= REF})
semanais = [{'semana': s.isoformat(), 'area': REDE if k == CIDADE else k, 'horario': por_semana.get((s, k), 0)}
            for s in segundas for k in [CIDADE] + REGIONAIS + bairros]
with open(os.path.join(SAIDA, 'onibus_reclamacoes_semanas.json'), 'w', encoding='utf-8') as f:
    json.dump({'rows': semanais, 'meta': [m for m in meta if m['label'] in ('Entrada', 'Origem', 'O que conta', 'Script')]
               + [{'label': 'Semanas', 'value': f'{len(segundas)} semanas inteiras, de segunda a domingo, só registros de atraso e de adianto.'}]},
              f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
print('reclamações de horário:', rows[0]['horario'], '| por 10 mil:', taxa_cidade, '| bairros comparados:', len(comparaveis),
      '| correlação:', rho, '| quadros:', dict(C.Counter(r['quadro'] for r in rows if r['quadro'])))
