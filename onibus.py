# Pontualidade dos ônibus de Curitiba: compara a tabela de horários com o registro de GPS.
# Uso: python3 onibus.py PASTA_BRUTA SAIDA AAAA-MM-DD [AAAA-MM-DD ...]
#
# Para cada dia D, lê em PASTA_BRUTA os arquivos da URBS (espelho C3SL/UFPR):
#   AAAA_MM_DD_tabelaVeiculo.json.xz, _pontosLinha.json.xz e _linhas.json.xz do dia D
#   AAAA_MM_DD_veiculos.json.xz do dia D+1 (o arquivo de um dia traz as posições do dia anterior)
#
# Método: cada linha da tabela é uma partida programada (linha, ponto, horário). Uma partida
# observada é o último registro de GPS de um ônibus da linha a até RAIO metros do ponto, antes
# de ele se afastar mais de AFASTA metros ou ficar PAUSA segundos sem registro por perto. (Sem
# o limite de AFASTA, um ônibus que sai, contorna o quarteirão e passa de novo perto do ponto
# contava como parado até a última passagem.) Em cada (linha, ponto), programadas e observadas são casadas uma a uma,
# sem cruzar a ordem, de modo a minimizar a soma das diferenças; só casa quem está entre CEDO
# minutos antes e TARDE minutos depois. Vale para partidas programadas a partir de INICIO horas:
# as da madrugada aparecem na tabela com horário que pode ser do dia seguinte.
#
# Pontos vizinhos: o GPS não separa plataformas do mesmo terminal. Pontos da mesma linha a até JUNTA
# metros um do outro viram um lugar só: as partidas programadas neles são casadas juntas com as
# passagens observadas ali. Entre lugares mais afastados que isso, mas ainda próximos (estação-tubo
# nos dois sentidos), cada registro de GPS só conta como presença no mais próximo. Sem as duas regras,
# a mesma passagem era contada em mais de um ponto.
#
# Linhas da categoria "serviço aos operadores" (circuitos internos, sem passageiro) ficam fora da conta.
#
# Partidas sem veículo na tabela ficam fora da conta: são viagens de operadores cujos ônibus não
# estão no registro de GPS (linhas metropolitanas, quase todas), e contavam como "sem registro".
#
# Intervalo: nas horas em que a tabela promete pelo menos FREQUENTE partidas de uma linha em um
# ponto (um ônibus a cada 10 minutos ou menos), o que pesa é o intervalo entre um ônibus e outro.
# Ali o script compara os intervalos prometidos com os observados e calcula a espera média de
# quem chega ao ponto sem olhar a tabela: soma dos intervalos ao quadrado / (2 x soma).
#
# Bairro e regional: cada partida fica no bairro onde está o ponto de onde ela sai, pela divisa
# de bairros do IPPUC (dados/ippuc). A regional de cada bairro vem de SAIDA/mapa.json (mapa.py).
# Pontos fora de Curitiba contam na rede, mas não em bairro nem regional.
#
# Histórico: onibus_semanas.json guarda um resumo por semana (segunda a sexta) da rede, de cada
# regional e bairro; onibus_semanas_linhas.json, o de cada linha. As semanas dos dias processados
# são refeitas; as que já estavam nos arquivos e não entram nesta rodada ficam como estão. São os
# únicos arquivos que não são apagados a cada rodada.
import collections, datetime, json, lzma, math, os, sys
from comum import bairros_dos_pontos

RAIO = 100          # metros do ponto para contar que o ônibus está nele
JUNTA = 60          # metros entre pontos da mesma linha para eles contarem como um lugar só
AFASTA = 150        # metros do ponto a partir dos quais o ônibus saiu dele
VISTA = 250         # metros do ponto até onde os registros são guardados, para ver o afastamento
PAUSA = 300         # segundos sem registro por perto que encerram uma passagem
FREQUENTE = 6       # partidas programadas por hora, em um ponto, para a hora contar como frequente
SOBRA = 1.25        # passagens observadas por partida programada acima das quais o ponto não serve
                    # para medir intervalo (ônibus do sentido contrário ou de volta pelo ponto)
BURACO, COMBOIO = 2, 0.25   # intervalo observado, em vezes o prometido, que conta como buraco ou comboio
CEDO, TARDE = 10, 30  # janela de casamento, em minutos
INICIO = 5          # primeira hora do dia considerada
ADIANTADO, ATRASADO = -1, 5   # no horário: de 1 min antes a 5 min depois
MIN_LINHA_AREA = 20  # partidas programadas para uma linha aparecer em um bairro ou regional
FORA_DE_SERVICO = {'Serviço aos operadores'}   # categorias que não levam passageiro
POUCO_POR_DIA = 50   # partidas programadas por dia abaixo das quais o bairro é marcado como amostra pequena
MIN_SEMANA = 50      # partidas programadas na semana para uma linha ou área entrar no histórico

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
    """Devolve a lista de partidas do dia: (linha, hora, atraso em minutos ou None, ponto)."""
    pontos = {}
    for p in json.load(abre(dia, 'pontosLinha')):
        pontos.setdefault(p['NUM'], (num(p['LAT']), num(p['LON'])))
    coordenadas.update(pontos)
    programadas = collections.defaultdict(list)          # (linha, ponto) -> [segundos]
    sem_ponto = 0
    incompletos = set()                                  # (linha, ponto) com partida sem veículo
    for t in json.load(abre(dia, 'tabelaVeiculo')):
        if int(t['HORARIO'][:2]) < INICIO:
            continue
        if categoria(t['COD_LINHA']) in FORA_DE_SERVICO:
            de_servico[t['COD_LINHA']] += 1
            continue
        if not t['VEICULO'].strip():
            sem_veiculo[t['COD_LINHA']] += 1
            sem_veiculo_dia[(dia.isoformat(), t['COD_LINHA'])] += 1
            if t['COD_PONTO'] in pontos:
                sem_veiculo_ponto[t['COD_PONTO']] += 1
            incompletos.add((t['COD_LINHA'], t['COD_PONTO']))
        elif t['COD_PONTO'] in pontos:
            programadas[(t['COD_LINHA'], t['COD_PONTO'])].append(segundos(t['HORARIO']))
        else:
            sem_ponto += 1
    kx = 111320 * math.cos(math.radians(-25.43))
    ky = 110540
    # Lugares: pontos da mesma linha a até JUNTA metros um do outro, juntos sob o menor código.
    por_linha_pontos = collections.defaultdict(list)
    for (linha, ponto) in programadas:
        por_linha_pontos[linha].append(ponto)
    lugar = {}                                           # (linha, ponto) -> ponto que representa o lugar
    alvo = collections.defaultdict(list)                 # linha -> [(lugar, [(lat, lon), ...])]
    for linha, ps in por_linha_pontos.items():
        grupos = []
        for p in sorted(ps):
            perto_de = [g for g in grupos if any(math.hypot((pontos[p][1] - pontos[q][1]) * kx, (pontos[p][0] - pontos[q][0]) * ky) <= JUNTA for q in g)]
            novo = [p] + [q for g in perto_de for q in g]
            grupos = [g for g in grupos if g not in perto_de] + [novo]
        for g in grupos:
            for p in g:
                lugar[(linha, p)] = min(g)
            alvo[linha].append((min(g), [pontos[p] for p in g]))
    agrupadas = collections.defaultdict(list)            # (linha, lugar) -> [(segundos, ponto)]
    for (linha, ponto), horarios in programadas.items():
        agrupadas[(linha, lugar[(linha, ponto)])] += [(h, ponto) for h in horarios]
    incompletos = {(linha, lugar[(linha, ponto)]) for linha, ponto in incompletos if (linha, ponto) in lugar}

    # Registros de GPS perto de cada ponto, por (linha, ponto, veículo)
    perto = collections.defaultdict(list)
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
            vistos = []
            for ponto, membros in alvo[linha]:
                d2 = min(((lon - plon) * kx) ** 2 + ((lat - plat) * ky) ** 2 for plat, plon in membros)
                if d2 <= VISTA * VISTA:
                    vistos.append((d2, ponto))
            if vistos:
                hh, mm, ss = g['DTHR'][11:19].split(':')
                t = int(hh) * 3600 + int(mm) * 60 + int(ss)
                mais_perto = min(vistos)[1]
                for d2, ponto in vistos:      # todos veem o registro, mas só o lugar mais próximo conta presença
                    perto[(linha, ponto, g['VEIC'])].append((t, d2, ponto == mais_perto))

    # Partidas observadas: último registro dentro do raio em cada passagem. A passagem acaba
    # quando o ônibus se afasta mais de AFASTA metros ou fica PAUSA segundos sem registro por perto.
    observadas = collections.defaultdict(list)           # (linha, ponto) -> [segundos]
    for (linha, ponto, veic), registros in perto.items():
        registros.sort()
        saida = anterior = None
        for t, d2, aqui in registros:
            longe = d2 > AFASTA * AFASTA
            if saida is not None and (longe or t - anterior > PAUSA):
                observadas[(linha, ponto)].append(saida)
                saida = None
            if d2 <= RAIO * RAIO and aqui:
                saida = t
            if not longe:
                anterior = t
        if saida is not None:
            observadas[(linha, ponto)].append(saida)

    partidas = []
    for chave, com_ponto in agrupadas.items():
        com_ponto.sort()
        prog = [h for h, _ in com_ponto]
        obs = sorted(observadas.get(chave, []))
        # Intervalo só onde o lugar é um ponto só: juntar sentidos ou variantes embaralha o intervalo prometido.
        if chave not in incompletos and len({p for _, p in com_ponto}) == 1:
            mede_intervalos(chave[0], prog, obs)
        pares = casa(prog, obs)
        for (t, ponto), o in zip(com_ponto, pares):
            partidas.append((chave[0], t // 3600, None if o is None else (o - t) / 60, ponto))
    print(dia, 'registros de GPS usados:', n, '| partidas programadas:', len(partidas),
          '| sem coordenada do ponto:', sem_ponto, file=sys.stderr)
    return partidas


def mede_intervalos(linha, prog, obs):
    """Junta em `intervalos` os intervalos prometidos e observados das horas frequentes de um ponto."""
    por_hora = collections.Counter(t // 3600 for t in prog)
    horas = {h for h, n in por_hora.items() if n >= FREQUENTE}
    if not horas:
        return
    if len(obs) > SOBRA * len(prog):
        contaminados[linha] += sum(por_hora[h] for h in horas)
        return
    for h in horas:
        p = [b - a for a, b in zip(prog, prog[1:]) if b // 3600 == h]
        o = [b - a for a, b in zip(obs, obs[1:]) if b // 3600 == h and b - a <= 3600]
        if not p or not o:
            continue
        media = sum(p) / len(p)
        for chave in ((linha, None), (linha, h), (REDE, None), (REDE, h)):
            v = intervalos[chave]
            v[0] += len(p); v[1] += sum(p); v[2] += sum(x * x for x in p)
            v[3] += len(o); v[4] += sum(o); v[5] += sum(x * x for x in o)
            v[6] += sum(x > BURACO * media for x in o); v[7] += sum(x < COMBOIO * media for x in o)
            v[8] += por_hora[h]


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


ROMANOS = {'ii', 'iii', 'iv', 'vi', 'vii', 'viii', 'ix'}
SIGLAS = {'cic', 'puc', 'ufpr', 'br', 'pr', 'cta', 'ld'}
MINUSCULAS = {'da', 'de', 'do', 'das', 'dos', 'e'}


def nome_linha(nome):
    """Nome do cadastro da URBS (todo em maiúsculas) em caixa de leitura:
    romanos e siglas em maiúsculas, preposições em minúsculas."""
    import re
    def palavra(m):
        p = m.group(0); b = p.lower()
        if b in ROMANOS or b in SIGLAS: return b.upper()
        if b in MINUSCULAS and m.start() > 0: return b
        return b[0].upper() + b[1:]
    s = re.sub(r"[^\W\d_]+", palavra, nome.strip())
    s = re.sub(r'\bL\.D\.', 'L.D.', re.sub(r'\bJ\.K\.', 'J.K.', s))
    s = re.sub(r'\(\s+', '(', re.sub(r'\s+\)', ')', s))
    s = re.sub(r'\s*/\s*', ' / ', s)                       # "Cabral/Hauer" e "Cabral / Hauer" iguais
    s = re.sub(r'\.(?=[^\W\d_]{2})', '. ', s)                # "S.Cercado" -> "S. Cercado"
    return re.sub(r'\s+', ' ', s)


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
categoria = lambda cod: (cadastro.get(cod, {}).get('CATEGORIA_SERVICO') or 'Sem categoria').capitalize()
de_servico = collections.Counter()                       # linha -> partidas de linhas que não levam passageiro
coordenadas = {}                                         # ponto -> (lat, lon), de todos os dias
sem_veiculo = collections.Counter()                      # linha -> partidas da tabela sem veículo
sem_veiculo_dia = collections.Counter()                  # (dia, linha) -> o mesmo, por dia, para o histórico
sem_veiculo_ponto = collections.Counter()                # ponto -> o mesmo, para somar por bairro e regional
contaminados = collections.Counter()                     # linha -> partidas frequentes em ponto que não serve para intervalo
intervalos = collections.defaultdict(lambda: [0] * 9)    # (escopo, hora ou None) -> somas, ver mede_intervalos
tudo = []                                                # (dia, linha, hora, atraso, ponto)
for d in dias:
    tudo += [(d.isoformat(),) + p for p in processa(d)]
bairro_do_ponto = bairros_dos_pontos({p: coordenadas[p] for p in {t[4] for t in tudo} | set(sem_veiculo_ponto)})
regional_de = {r['bairro']: r['regional'] for r in json.load(open(os.path.join(SAIDA, 'mapa.json'), encoding='utf-8'))['rows']}
fora = sum(t[4] not in bairro_do_ponto for t in tudo)
print('partidas sem veículo na tabela, fora da conta:', sum(sem_veiculo.values()), file=sys.stderr)
print('pontos de partida:', len({t[4] for t in tudo}), '| em bairros de Curitiba:', len(bairro_do_ponto),
      '| partidas fora de Curitiba:', fora, file=sys.stderr)


def areas(ponto):
    """Bairro e regional do ponto; nada se ele fica fora de Curitiba."""
    b = bairro_do_ponto.get(ponto)
    return [b, regional_de[b]] if b else []

meta = [
    {'label': 'Dias', 'value': ', '.join(d.strftime('%d/%m/%Y') for d in dias)},
    {'label': 'Origem', 'value': 'URBS, tabela de horários e registro de GPS dos ônibus (espelho C3SL/UFPR)'},
    {'label': 'Método', 'value': f'Partida observada: último registro de GPS a até {RAIO} m do ponto, antes de o ônibus se afastar mais de {AFASTA} m. '
                                 f'Pontos da mesma linha a até {JUNTA} m contam como um lugar só; entre lugares vizinhos, vale o mais próximo. '
                                 f'Casada uma a uma com a programada, entre {CEDO} min antes e {TARDE} min depois. '
                                 f'Partidas programadas a partir das {INICIO}h. '
                                 f'No horário: de {-ADIANTADO} min antes a {ATRASADO} min depois.'},
    {'label': 'Fora da conta', 'value': f'{sum(sem_veiculo.values())} partidas sem veículo na tabela, de operadores cujos ônibus '
                                        f'não estão no registro de GPS, e {sum(de_servico.values())} de linhas de serviço aos operadores, sem passageiro.'},
    {'label': 'Script', 'value': 'onibus.py'},
]

# Resumo: rede e categorias
grupos = collections.defaultdict(list)
for dia, linha, hora, atraso, ponto in tudo:
    grupos[REDE].append(atraso)
    grupos[categoria(linha)].append(atraso)
fora_da_conta = collections.Counter({REDE: sum(sem_veiculo.values())})
for cod, n in sem_veiculo.items():
    fora_da_conta[categoria(cod)] += n
resumo = [dict(escopo=k, tipo='rede' if k == REDE else 'categoria', sem_veiculo=fora_da_conta[k], **resume(v)) for k, v in grupos.items()]
resumo.sort(key=lambda r: (r['tipo'] != 'rede', -r['programadas']))
grava('onibus_resumo', resumo, meta)

# Linhas
por_linha = collections.defaultdict(list)
for dia, linha, hora, atraso, ponto in tudo:
    por_linha[linha].append(atraso)
linhas = []
for cod, v in por_linha.items():
    linhas.append(dict(linha=cod, nome=nome_linha(cadastro.get(cod, {}).get('NOME', cod)), categoria=categoria(cod), sem_veiculo=sem_veiculo[cod], **resume(v)))
linhas.sort(key=lambda r: -r['programadas'])
grava('onibus_linhas', linhas, meta)

# Horas: rede e cada linha
por_hora = collections.defaultdict(list)
for dia, linha, hora, atraso, ponto in tudo:
    por_hora[(REDE, hora)].append(atraso)
    por_hora[(linha, hora)].append(atraso)
    for a in areas(ponto):
        por_hora[(a, hora)].append(atraso)
assert not set(por_linha) & (set(regional_de) | set(regional_de.values())), 'código de linha igual a nome de bairro'
horas = [dict(escopo=k[0], hora=k[1], **resume(v)) for k, v in sorted(por_hora.items(), key=lambda kv: (kv[0][0] != REDE, kv[0]))]
grava('onibus_horas', horas, meta)

# Intervalo entre ônibus, nas horas frequentes: rede e cada linha, no dia inteiro e por hora
def intervalo(escopo, hora, v):
    minutos = lambda x: round(x / 60, 1)
    espera_p, espera_o = v[2] / (2 * v[1]), v[5] / (2 * v[4])
    return dict(escopo=escopo, hora='dia' if hora is None else hora, partidas=v[8],
                intervalo_prometido_min=minutos(v[1] / v[0]), intervalo_observado_min=minutos(v[4] / v[3]),
                espera_prometida_min=minutos(espera_p), espera_observada_min=minutos(espera_o),
                espera_a_mais_min=round(minutos(espera_o) - minutos(espera_p), 1),
                pct_buracos=pct(v[6], v[3]), pct_comboios=pct(v[7], v[3]))


ordem_intervalo = lambda kv: (kv[0][0] != REDE, kv[0][0], kv[0][1] is not None, kv[0][1] or 0)
lista_intervalos = [intervalo(e, h, v) for (e, h), v in sorted(intervalos.items(), key=ordem_intervalo)]
for r in lista_intervalos:
    if r['escopo'] != REDE:
        r['nome'] = nome_linha(cadastro.get(r['escopo'], {}).get('NOME', r['escopo']))
        r['categoria'] = categoria(r['escopo'])
grava('onibus_intervalos', lista_intervalos, meta + [{'label': 'Intervalo', 'value':
      f'Só horas em que a tabela promete pelo menos {FREQUENTE} partidas da linha no ponto. Espera média: soma dos intervalos '
      f'ao quadrado / (2 x soma). Buraco: intervalo acima de {BURACO} vezes o prometido. Comboio: abaixo de {COMBOIO} do prometido. '
      f'Ficam de fora pontos com mais de {SOBRA} passagem observada por partida programada '
      f'({sum(contaminados.values())} partidas) e pontos com partidas sem veículo na tabela.'}])

# Bairros e regionais: pelo ponto de onde a partida sai
por_area, pontos_area, por_area_linha = collections.defaultdict(list), collections.defaultdict(set), collections.defaultdict(list)
for dia, linha, hora, atraso, ponto in tudo:
    for a in areas(ponto):
        por_area[a].append(atraso)
        pontos_area[a].add(ponto)
        por_area_linha[(a, linha)].append(atraso)
regionais = set(regional_de.values())
linhas_area = [dict(area=a, linha=cod, nome=nome_linha(cadastro.get(cod, {}).get('NOME', cod)), categoria=categoria(cod), **resume(v))
               for (a, cod), v in por_area_linha.items() if len(v) >= MIN_LINHA_AREA]
linhas_area.sort(key=lambda r: (r['area'], -r['programadas']))
n_linhas = collections.Counter(a for a, _ in por_area_linha)
sem_veiculo_area = collections.Counter()                 # bairro ou regional -> partidas sem veículo em pontos dali
for ponto, n in sem_veiculo_ponto.items():
    for a in areas(ponto):
        sem_veiculo_area[a] += n
lista_areas = [dict(area=a, tipo='regional' if a in regionais else 'bairro', regional=a if a in regionais else regional_de[a],
                    pontos=len(pontos_area[a]), linhas=n_linhas[a], sem_veiculo=sem_veiculo_area[a],
                    amostra_pequena=len(pontos_area[a]) == 1 or len(v) < POUCO_POR_DIA * len(dias), **resume(v)) for a, v in por_area.items()]
lista_areas.sort(key=lambda r: (r['tipo'] != 'regional', r['area']))
meta_area = meta + [{'label': 'Bairro e regional', 'value': 'Do ponto de onde a partida sai, pela divisa de bairros do IPPUC. '
                     f'Partidas de pontos fora de Curitiba ({fora} de {len(tudo)}) não entram.'}]
grava('onibus_areas', lista_areas, meta_area)
grava('onibus_linhas_area', linhas_area, meta_area)

# Dias: rede
por_dia = collections.defaultdict(list)
for dia, linha, hora, atraso, ponto in tudo:
    por_dia[dia].append(atraso)
grava('onibus_dias', [dict(dia=k, **resume(v)) for k, v in sorted(por_dia.items())], meta)

# Semanas: rede, regionais, bairros e linhas, somadas ao que já estava guardado
por_semana, dias_semana = collections.defaultdict(list), collections.defaultdict(set)
segunda = {d.isoformat(): (d - datetime.timedelta(days=d.weekday())).isoformat() for d in dias}
for dia, linha, hora, atraso, ponto in tudo:
    s = segunda[dia]
    dias_semana[s].add(dia)
    por_semana[(s, REDE, 'rede')].append(atraso)
    por_semana[(s, linha, 'linha')].append(atraso)
    for a in areas(ponto):
        por_semana[(s, a, 'regional' if a in regionais else 'bairro')].append(atraso)
campos = ('programadas', 'observadas', 'pct_observadas', 'pct_no_horario', 'pct_atrasadas', 'pct_adiantadas')
# Partidas sem veículo por semana, na rede e em cada linha: com as programadas, dão o tamanho da tabela
# de horários, e é por ele que os painéis marcam a semana em que a tabela mudou.
sem_veiculo_semana = collections.Counter()
for (dia, linha), n in sem_veiculo_dia.items():
    sem_veiculo_semana[(segunda[dia], linha)] += n
    sem_veiculo_semana[(segunda[dia], REDE)] += n
semanas = []
for (s, escopo, tipo), v in por_semana.items():
    if len(v) >= MIN_SEMANA or tipo == 'rede':
        r = resume(v)
        semanas.append(dict(semana=s, escopo=escopo, tipo=tipo, dias=len(dias_semana[s]), **{c: r[c] for c in campos}))
        if tipo in ('rede', 'linha'):
            semanas[-1]['sem_veiculo'] = sem_veiculo_semana[(s, escopo)]
meta_semanas = [m for m in meta if m['label'] != 'Dias']
for arquivo, tipos in (('onibus_semanas', ('rede', 'regional', 'bairro')), ('onibus_semanas_linhas', ('linha',))):
    try:
        antigas = json.load(open(os.path.join(SAIDA, arquivo + '.json'), encoding='utf-8'))['rows']
    except (OSError, ValueError):
        antigas = []
    rows = [r for r in semanas if r['tipo'] in tipos] + [r for r in antigas if r['semana'] not in dias_semana and r['tipo'] in tipos]
    rows.sort(key=lambda r: (r['semana'], tipos.index(r['tipo']), r['escopo']))
    grava(arquivo, rows, meta_semanas + [
        {'label': 'Semanas', 'value': f"{len({r['semana'] for r in rows})}, de {rows[0]['semana']} a {rows[-1]['semana']} (data da segunda-feira)" if rows else 'nenhuma'},
        {'label': 'Histórico', 'value': f'Dias úteis de cada semana, sem feriados e dias de tabela reduzida. Linhas, bairros e regionais com pelo menos {MIN_SEMANA} '
                                        'partidas programadas na semana. Semanas antigas ficam como foram calculadas.'}])
