# Pontualidade dos ônibus de Curitiba: compara a tabela de horários com o registro de GPS.
# Uso: python3 onibus.py PASTA_BRUTA SAIDA AAAA-MM-DD [AAAA-MM-DD ...]
#
# Para cada dia D, lê em PASTA_BRUTA os arquivos da URBS (espelho C3SL/UFPR):
#   AAAA_MM_DD_tabelaVeiculo.json.xz, _pontosLinha.json.xz e _linhas.json.xz do dia D
#   AAAA_MM_DD_veiculos.json.xz do dia D+1 (o arquivo de um dia traz as posições do dia anterior)
#
# Método: cada linha da tabela é uma partida programada (linha, ponto, horário). Uma partida
# observada é o último registro de GPS de um ônibus da linha a até RAIO metros do ponto, antes
# de ele se afastar. Em cada (linha, ponto), programadas e observadas são casadas uma a uma,
# sem cruzar a ordem, de modo a minimizar a soma das diferenças; só casa quem está entre CEDO
# minutos antes e TARDE minutos depois. Vale para partidas programadas a partir de INICIO horas:
# as da madrugada aparecem na tabela com horário que pode ser do dia seguinte.
import collections, datetime, json, lzma, math, os, sys

RAIO = 100          # metros do ponto para contar que o ônibus está nele
PAUSA = 300         # segundos fora do raio (ou sem sinal) que encerram uma passagem
CEDO, TARDE = 10, 30  # janela de casamento, em minutos
INICIO = 5          # primeira hora do dia considerada
ADIANTADO, ATRASADO = -1, 5   # no horário: de 1 min antes a 5 min depois

BRUTA, SAIDA, DIAS = sys.argv[1], sys.argv[2], sys.argv[3:]
REDE = 'Toda a rede'


def abre(dia, nome):
    return lzma.open(os.path.join(BRUTA, dia.strftime('%Y_%m_%d_') + nome + '.json.xz'), 'rt', encoding='utf-8')


def num(s):
    return float(s.replace(',', '.'))


def segundos(hhmm):
    h, m = hhmm.split(':')[:2]
    return int(h) * 3600 + int(m) * 60


def processa(dia):
    """Devolve a lista de partidas do dia: (linha, hora, atraso em minutos ou None)."""
    pontos = {}
    for p in json.load(abre(dia, 'pontosLinha')):
        pontos.setdefault(p['NUM'], (num(p['LAT']), num(p['LON'])))
    programadas = collections.defaultdict(list)          # (linha, ponto) -> [segundos]
    sem_ponto = 0
    for t in json.load(abre(dia, 'tabelaVeiculo')):
        if int(t['HORARIO'][:2]) < INICIO:
            continue
        if t['COD_PONTO'] in pontos:
            programadas[(t['COD_LINHA'], t['COD_PONTO'])].append(segundos(t['HORARIO']))
        else:
            sem_ponto += 1
    alvo = collections.defaultdict(list)                 # linha -> [(ponto, lat, lon)]
    for (linha, ponto) in programadas:
        alvo[linha].append((ponto,) + pontos[ponto])

    # Registros de GPS perto de cada ponto, por (linha, ponto, veículo)
    perto = collections.defaultdict(list)
    kx = 111320 * math.cos(math.radians(-25.43))
    ky = 110540
    prefixo = dia.strftime('%d/%m/%Y')
    n = 0
    with abre(dia + datetime.timedelta(days=1), 'veiculos') as f:
        for l in f:
            if len(l) < 10:
                continue
            g = json.loads(l)
            linha = g['COD_LINHA']
            if linha not in alvo or not g['DTHR'].startswith(prefixo):
                continue
            n += 1
            lat, lon = num(g['LAT']), num(g['LON'])
            for ponto, plat, plon in alvo[linha]:
                dx, dy = (lon - plon) * kx, (lat - plat) * ky
                if dx * dx + dy * dy <= RAIO * RAIO:
                    hh, mm, ss = g['DTHR'][11:19].split(':')
                    perto[(linha, ponto, g['VEIC'])].append(int(hh) * 3600 + int(mm) * 60 + int(ss))

    # Partidas observadas: fim de cada passagem
    observadas = collections.defaultdict(list)           # (linha, ponto) -> [segundos]
    for (linha, ponto, veic), ts in perto.items():
        ts.sort()
        for i, t in enumerate(ts):
            if i + 1 == len(ts) or ts[i + 1] - t > PAUSA:
                observadas[(linha, ponto)].append(t)

    partidas = []
    for chave, prog in programadas.items():
        prog.sort()
        pares = casa(prog, sorted(observadas.get(chave, [])))
        for t, o in zip(prog, pares):
            partidas.append((chave[0], t // 3600, None if o is None else (o - t) / 60))
    print(dia, 'registros de GPS usados:', n, '| partidas programadas:', len(partidas),
          '| sem coordenada do ponto:', sem_ponto, file=sys.stderr)
    return partidas


def casa(prog, obs):
    """Para cada horário programado, a partida observada casada com ele, ou None."""
    n, m = len(prog), len(obs)
    falta = TARDE * 60                 # custo de deixar uma programada sem par
    custo = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        custo[i][0] = i * falta
    passo = [[0] * (m + 1) for _ in range(n + 1)]   # 1 pula observada, 2 pula programada, 3 casa
    for i in range(1, n + 1):
        t = prog[i - 1]
        ci, ca, pi = custo[i], custo[i - 1], passo[i]
        for j in range(1, m + 1):
            melhor, como = ca[j] + falta, 2
            if ci[j - 1] <= melhor:
                melhor, como = ci[j - 1], 1
            d = obs[j - 1] - t
            if -CEDO * 60 <= d <= TARDE * 60 and ca[j - 1] + abs(d) < melhor:
                melhor, como = ca[j - 1] + abs(d), 3
            ci[j], pi[j] = melhor, como
    par = [None] * n
    i, j = n, m
    while i > 0:
        if j == 0:
            i -= 1
        elif passo[i][j] == 3:
            par[i - 1] = obs[j - 1]
            i, j = i - 1, j - 1
        elif passo[i][j] == 1:
            j -= 1
        else:
            i -= 1
    return par


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def quantil(v, q):
    if not v:
        return None
    v = sorted(v)
    return round(v[min(len(v) - 1, int(q * len(v)))], 1)


def resume(partidas):
    atrasos = [a for a in partidas if a is not None]
    return {
        'programadas': len(partidas),
        'observadas': len(atrasos),
        'pct_observadas': pct(len(atrasos), len(partidas)),
        'pct_no_horario': pct(sum(ADIANTADO <= a <= ATRASADO for a in atrasos), len(atrasos)),
        'pct_atrasadas': pct(sum(a > ATRASADO for a in atrasos), len(atrasos)),
        'pct_adiantadas': pct(sum(a < ADIANTADO for a in atrasos), len(atrasos)),
        'atraso_mediano_min': quantil(atrasos, 0.5),
        'atraso_p90_min': quantil(atrasos, 0.9),
    }


def grava(nome, linhas, meta):
    with open(os.path.join(SAIDA, nome + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'rows': linhas, 'meta': meta}, f, ensure_ascii=False, separators=(',', ':'))
    print(nome, len(linhas), file=sys.stderr)


dias = [datetime.date.fromisoformat(d) for d in DIAS]
cadastro = {l['COD']: l for l in json.load(abre(dias[-1], 'linhas'))}
tudo = []                                                # (dia, linha, hora, atraso)
for d in dias:
    tudo += [(d.isoformat(),) + p for p in processa(d)]

categoria = lambda cod: (cadastro.get(cod, {}).get('CATEGORIA_SERVICO') or 'Sem categoria').capitalize()
meta = [
    {'label': 'Dias', 'value': ', '.join(d.strftime('%d/%m/%Y') for d in dias)},
    {'label': 'Origem', 'value': 'URBS, tabela de horários e registro de GPS dos ônibus (espelho C3SL/UFPR)'},
    {'label': 'Método', 'value': f'Partida observada: último registro de GPS a até {RAIO} m do ponto. '
                                 f'Casada uma a uma com a programada, entre {CEDO} min antes e {TARDE} min depois. '
                                 f'Partidas programadas a partir das {INICIO}h. '
                                 f'No horário: de {-ADIANTADO} min antes a {ATRASADO} min depois.'},
    {'label': 'Script', 'value': 'onibus.py'},
]

# Resumo: rede e categorias
grupos = collections.defaultdict(list)
for dia, linha, hora, atraso in tudo:
    grupos[REDE].append(atraso)
    grupos[categoria(linha)].append(atraso)
resumo = [dict(escopo=k, tipo='rede' if k == REDE else 'categoria', **resume(v)) for k, v in grupos.items()]
resumo.sort(key=lambda r: (r['tipo'] != 'rede', -r['programadas']))
grava('onibus_resumo', resumo, meta)

# Linhas
por_linha = collections.defaultdict(list)
for dia, linha, hora, atraso in tudo:
    por_linha[linha].append(atraso)
linhas = []
for cod, v in por_linha.items():
    linhas.append(dict(linha=cod, nome=cadastro.get(cod, {}).get('NOME', cod).title(), categoria=categoria(cod), **resume(v)))
linhas.sort(key=lambda r: -r['programadas'])
grava('onibus_linhas', linhas, meta)

# Horas: rede e cada linha
por_hora = collections.defaultdict(list)
for dia, linha, hora, atraso in tudo:
    por_hora[(REDE, hora)].append(atraso)
    por_hora[(linha, hora)].append(atraso)
horas = [dict(escopo=k[0], hora=k[1], **resume(v)) for k, v in sorted(por_hora.items(), key=lambda kv: (kv[0][0] != REDE, kv[0]))]
grava('onibus_horas', horas, meta)

# Dias: rede
por_dia = collections.defaultdict(list)
for dia, linha, hora, atraso in tudo:
    por_dia[dia].append(atraso)
grava('onibus_dias', [dict(dia=k, **resume(v)) for k, v in sorted(por_dia.items())], meta)
