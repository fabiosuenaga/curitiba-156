# Pontos de atenção do painel dos ônibus, por regras fixas sobre os arquivos de onibus.py.
# Uso: python3 onibus_insights.py dados   (depois de onibus.py e, se houver, de onibus_156.py)
# Gera onibus_insights.json: escopo ('Toda a rede', o código da linha, o bairro ou a regional), ordem, classe, titulo, texto.
import json, os, sys

DADOS = sys.argv[1]
REDE = 'Toda a rede'
MIN_LINHA = 200      # partidas programadas para a linha entrar nas comparações
MIN_HORA = 20        # partidas observadas para uma hora da linha contar
MIN_AREA = 200       # partidas programadas para um bairro entrar nas comparações
MIN_HORA_AREA = 50   # partidas observadas para uma hora do bairro ou da regional contar
MIN_LINHA_AREA = 100 # partidas programadas da linha no bairro ou na regional para ela ser citada
MAXIMO = 6
MIN_INTERVALO = 100  # partidas em horas frequentes para a linha entrar nas regras de intervalo
MIN_SEMANAS = 4      # semanas cheias anteriores para comparar a mais recente com elas
DIAS_CHEIA = 4       # dias úteis analisados para a semana contar como cheia
MUDANCA = 8          # pontos de diferença para a média das semanas anteriores (3 na rede)
MIN_SEMANA_TENDENCIA = 300   # partidas programadas na última semana para a regra valer


def le(nome):
    return json.load(open(os.path.join(DADOS, nome + '.json'), encoding='utf-8'))['rows']


def n(v, casas=1):
    s = f'{v:,.{casas}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return s


def i(v):
    return n(v, 0)


def lista(nomes):
    return nomes[0] if len(nomes) == 1 else ', '.join(nomes[:-1]) + ' e ' + nomes[-1]


resumo, linhas, horas, dias = le('onibus_resumo'), le('onibus_linhas'), le('onibus_horas'), le('onibus_dias')
areas, linhas_area = le('onibus_areas'), le('onibus_linhas_area')
intervalos = {r['escopo']: r for r in le('onibus_intervalos') if r['hora'] == 'dia'}
rede = next(r for r in resumo if r['escopo'] == REDE)
# Histórico semanal, de onibus.py: só semanas cheias, da mais antiga para a mais nova.
try:
    semanas = {}
    for r in sorted(le('onibus_semanas') + le('onibus_semanas_linhas'), key=lambda r: r['semana']):
        if r['dias'] >= DIAS_CHEIA and r['pct_no_horario'] is not None:
            semanas.setdefault(r['escopo'], []).append(r)
except OSError:
    semanas = {}


TROCA, PARCIAL = 10, 20   # as mesmas marcas do gráfico semanal: % de mudança na tabela e % de partidas sem veículo


def aviso_tabela(s):
    """Frase de cautela se, nas semanas comparadas, a tabela de horários mudou de tamanho ou muita partida ficou sem veículo."""
    por_dia = lambda r: (r['programadas'] + r['sem_veiculo']) / r['dias']
    dm = lambda r: '/'.join(reversed(r['semana'].split('-')[1:]))
    conhecidas = [r for r in s if r.get('sem_veiculo') is not None and r['programadas'] + r['sem_veiculo'] > 0]
    trocas = [(a, b) for a, b in zip(conhecidas, conhecidas[1:]) if abs(por_dia(b) / por_dia(a) - 1) * 100 >= TROCA]
    parciais = [r for r in conhecidas if 100 * r['sem_veiculo'] / (r['programadas'] + r['sem_veiculo']) >= PARCIAL]
    if trocas:
        a, b = trocas[-1]
        return (f" Atenção: a tabela de horários mudou na semana de {dm(b)} (de {round(por_dia(a))} para {round(por_dia(b))} partidas por dia); "
                'parte da diferença pode vir da tabela, não da operação.')
    if parciais:
        r = parciais[-1]
        return (f" Atenção: na semana de {dm(r)}, {n(100 * r['sem_veiculo'] / (r['programadas'] + r['sem_veiculo']))}% das partidas estavam sem veículo "
                'na tabela e ficaram fora da conta; a comparação fica menos firme.')
    return ''


def tendencia(escopo, limite=MUDANCA):
    """A última semana cheia contra a média das anteriores; None se faltam semanas ou a diferença é pequena."""
    s = semanas.get(escopo, [])
    if len(s) < MIN_SEMANAS + 1:
        return None
    ultima, antes = s[-1], s[-1 - 8:-1]
    if ultima['programadas'] < MIN_SEMANA_TENDENCIA:
        return None
    media = sum(r['pct_no_horario'] for r in antes) / len(antes)
    dif = ultima['pct_no_horario'] - media
    if abs(dif) < limite:
        return None
    dia = '/'.join(reversed(ultima['semana'].split('-')[1:]))
    return ('Deficiência' if dif < 0 else 'Oportunidade', 'Piorou nas últimas semanas' if dif < 0 else 'Melhorou nas últimas semanas',
            f"Na semana de {dia}, {n(ultima['pct_no_horario'])}% das partidas saíram no horário; nas {len(antes)} semanas cheias anteriores, "
            f"a média foi de {n(media)}%. São {n(abs(dif))} pontos {'a menos' if dif < 0 else 'a mais'}." + aviso_tabela(antes + [ultima]))


# Reclamações de horário no 156, de onibus_156.py; sem o arquivo, as regras que usam o 156 não rodam.
try:
    queixas = {r['area']: r for r in le('onibus_reclamacoes')}
except OSError:
    queixas = {}
grandes = [l for l in linhas if l['programadas'] >= MIN_LINHA]
rotulo = lambda l: f"{l['nome']} ({l['linha']})"
sem = lambda r: round(100 - r['pct_observadas'], 1)
saida = []


def junta(escopo, itens, maximo=MAXIMO):
    for ordem, (classe, titulo, texto) in enumerate(itens[:maximo], 1):
        saida.append({'escopo': escopo, 'ordem': ordem, 'classe': classe, 'titulo': titulo, 'texto': texto})


# ---------- Rede ----------
itens = []
hr = [h for h in horas if h['escopo'] == REDE]
# Com poucos dados pode não haver hora, regional ou tipo de linha para comparar; cada regra só roda se houver.
pior = min(hr, key=lambda h: h['pct_no_horario'], default=None)
melhor = max(hr, key=lambda h: h['pct_no_horario'], default=None)
if hr:
    itens.append(('Deficiência', f"Pior hora: das {pior['hora']}h às {pior['hora'] + 1}h",
                  f"Só {n(pior['pct_no_horario'])}% das partidas saem no horário nessa faixa, contra {n(melhor['pct_no_horario'])}% "
                  f"às {melhor['hora']}h. {n(pior['pct_atrasadas'])}% saem atrasadas e {n(pior['pct_adiantadas'])}% adiantadas."))

regs = [a for a in areas if a['tipo'] == 'regional']
if len(regs) > 1:
    pr, mr = min(regs, key=lambda a: a['pct_no_horario']), max(regs, key=lambda a: a['pct_no_horario'])
    itens.append(('Deficiência', f"Regional menos pontual: {pr['area'].replace('Regional ', '')}",
                  f"{n(pr['pct_no_horario'])}% das partidas que saem de pontos da regional estão no horário, contra "
                  f"{n(mr['pct_no_horario'])}% na {mr['area']}. São {i(pr['programadas'])} partidas programadas em {i(pr['pontos'])} pontos."))

ir = intervalos.get(REDE)
if ir:
    piores = sorted([r for e, r in intervalos.items() if e != REDE and r['partidas'] >= MIN_INTERVALO and r['espera_a_mais_min'] >= 1.5],
                    key=lambda r: -r['espera_a_mais_min'])
    itens.append(('Deficiência', 'Linhas frequentes: espera maior que a prometida',
                  f"Onde a tabela promete ônibus a cada 10 minutos ou menos, quem chega ao ponto espera em média {n(ir['espera_observada_min'])} "
                  f"minutos, contra {n(ir['espera_prometida_min'])} prometidos. {n(ir['pct_buracos'])}% dos intervalos têm o dobro do prometido ou mais"
                  + (f". As piores: " + '; '.join(f"{r['nome']} ({r['escopo']}): {n(r['espera_a_mais_min'])} min a mais" for r in piores[:3]) if piores else '') + '.'))

if tendencia(REDE, 3):
    itens.append(tendencia(REDE, 3))

if REDE in queixas:
    q = queixas[REDE]
    calados = sorted([r for r in queixas.values() if r['tipo'] == 'bairro' and r['quadro'] == 'Pouco pontual e quase não reclama' and not r.get('amostra_pequena')],
                     key=lambda r: r['pct_no_horario'])
    forca = 'fraca' if abs(q['correlacao_bairros']) < 0.3 else 'moderada' if abs(q['correlacao_bairros']) < 0.6 else 'forte'
    sentido = 'onde o ônibus é menos pontual, reclama-se mais' if q['correlacao_bairros'] < 0 else 'a reclamação não acompanha a pontualidade medida'
    itens.append(('Oportunidade' if calados else 'Deficiência', 'Reclamação no 156 acompanha só em parte o que o GPS mede',
                  f"A Central 156 recebeu {i(q['horario'])} registros de ônibus atrasado ou adiantado no ano. Entre os bairros, a relação com a "
                  f"pontualidade medida é {forca}: {sentido}, mas com muitas exceções."
                  + (f" Pouco pontuais e com poucos registros: " + lista([f"{r['area']} ({n(r['pct_no_horario'])}% no horário)" for r in calados[:3]])
                     + '. Quem olha só o 156 não vê esses casos.' if calados else '')))

cronicas = sorted([l for l in grandes if l['pct_atrasadas'] >= 25], key=lambda l: -l['pct_atrasadas'])
if cronicas:
    itens.append(('Deficiência', f"{len(cronicas)} linhas com atraso frequente",
                  f"Nelas, pelo menos 1 em cada 4 partidas sai mais de 5 minutos depois do horário. As piores: "
                  + '; '.join(f"{rotulo(l)}: {n(l['pct_atrasadas'])}%" for l in cronicas[:3]) + '.'))

sumidas = sorted([l for l in grandes if sem(l) >= 20], key=lambda l: -sem(l))
if sumidas:
    itens.append(('Deficiência', f"{len(sumidas)} linhas com muitas partidas sem registro",
                  f"Pelo menos 1 em cada 5 partidas programadas não apareceu no GPS: viagem não feita, atraso acima de 30 minutos "
                  f"ou falha de sinal. As piores: " + '; '.join(f"{rotulo(l)}: {n(sem(l))}%" for l in sumidas[:3]) + '.'))

cedo = sorted([l for l in grandes if l['pct_adiantadas'] >= 20 and l['categoria'] not in ('Expresso', 'Ligeirão')],
              key=lambda l: -l['pct_adiantadas'])
if cedo:
    itens.append(('Deficiência', f"{len(cedo)} linhas saem adiantadas com frequência",
                  f"Pelo menos 1 em cada 5 partidas sai mais de 1 minuto antes do horário, sem contar Expresso e Ligeirão. "
                  f"Quem chega na hora perde o ônibus. As piores: "
                  + '; '.join(f"{rotulo(l)}: {n(l['pct_adiantadas'])}%" for l in cedo[:3]) + '.'))

cats = [r for r in resumo if r['tipo'] == 'categoria' and r['programadas'] >= 5000]
if len(cats) > 1:
    pc, mc = min(cats, key=lambda r: r['pct_no_horario']), max(cats, key=lambda r: r['pct_no_horario'])
    itens.append(('Deficiência', f"Tipo de linha menos pontual: {pc['escopo']}",
                  f"{n(pc['pct_no_horario'])}% das partidas no horário, contra {n(mc['pct_no_horario'])}% das linhas do tipo "
                  f"{mc['escopo']}. São {i(pc['programadas'])} partidas programadas nos dias analisados."))

boas = [l for l in grandes if l['pct_no_horario'] >= 95 and l['pct_observadas'] >= 95]
if boas:
    itens.append(('Oportunidade', f"{len(boas)} linhas mostram que dá para cumprir a tabela",
                  f"Têm pelo menos 95% das partidas no horário e quase nenhuma sem registro, como "
                  + lista([rotulo(l) for l in sorted(boas, key=lambda l: -l['pct_no_horario'])[:3]])
                  + '. Vale estudar o que elas têm em comum: trajeto, folga na tabela ou operação.'))
junta(REDE, itens, MAXIMO + 4)

# ---------- Cada linha ----------
for l in grandes:
    itens = []
    dif = l['pct_no_horario'] - rede['pct_no_horario']
    if dif <= -10:
        itens.append(('Deficiência', 'Menos pontual que a rede',
                      f"{n(l['pct_no_horario'])}% das partidas no horário, {n(-dif)} pontos abaixo da rede ({n(rede['pct_no_horario'])}%)."))
    if l['pct_atrasadas'] >= 20:
        itens.append(('Deficiência', 'Atraso frequente',
                      f"{n(l['pct_atrasadas'])}% das partidas saem mais de 5 minutos depois do horário; na rede, {n(rede['pct_atrasadas'])}%."))
    if l['atraso_p90_min'] >= 10:
        itens.append(('Deficiência', 'Atrasos longos',
                      f"1 em cada 10 partidas sai com {n(l['atraso_p90_min'])} minutos ou mais de atraso; na rede, {n(rede['atraso_p90_min'])}."))
    if tendencia(l['linha']):
        itens.append(tendencia(l['linha']))
    il = intervalos.get(l['linha'])
    if il and il['partidas'] < MIN_INTERVALO:
        il = None
    if il and il['espera_a_mais_min'] >= 1.5:
        itens.append(('Deficiência', 'Espera maior que a prometida',
                      f"Nas horas com ônibus a cada 10 minutos ou menos, quem chega ao ponto espera em média {n(il['espera_observada_min'])} minutos; "
                      f"pela tabela seriam {n(il['espera_prometida_min'])}."))
    if il and il['pct_buracos'] >= 10:
        itens.append(('Deficiência', 'Buracos entre um ônibus e outro',
                      f"{n(il['pct_buracos'])}% dos intervalos observados têm o dobro do prometido ou mais. O intervalo médio prometido é de "
                      f"{n(il['intervalo_prometido_min'])} minutos."))
    if il and il['pct_comboios'] >= 15:
        itens.append(('Oportunidade', 'Ônibus andando em comboio',
                      f"{n(il['pct_comboios'])}% dos intervalos observados são de menos de um quarto do prometido: dois ônibus quase juntos e um buraco "
                      f"depois. Segurar o ônibus de trás no terminal espalha a frota sem custo."))
    if l['pct_adiantadas'] >= 20:
        nota = ' Em linha de ônibus a cada poucos minutos, isso pesa menos: veja o intervalo.' if il or l['categoria'] in ('Expresso', 'Ligeirão') else ' Quem chega na hora perde o ônibus.'
        itens.append(('Deficiência', 'Sai adiantada com frequência',
                      f"{n(l['pct_adiantadas'])}% das partidas saem mais de 1 minuto antes do horário; na rede, {n(rede['pct_adiantadas'])}%." + nota))
    if sem(l) >= 15:
        itens.append(('Deficiência', 'Muitas partidas sem registro',
                      f"{n(sem(l))}% das {i(l['programadas'])} partidas programadas não apareceram no GPS: viagem não feita, "
                      f"atraso acima de 30 minutos ou falha de sinal. Na rede, {n(sem(rede))}%."))
    hl = [h for h in horas if h['escopo'] == l['linha'] and h['observadas'] >= MIN_HORA]
    if hl:
        ph = min(hl, key=lambda h: h['pct_no_horario'])
        if ph['pct_no_horario'] <= l['pct_no_horario'] - 15:
            itens.append(('Oportunidade', f"Hora crítica: das {ph['hora']}h às {ph['hora'] + 1}h",
                          f"Nessa faixa só {n(ph['pct_no_horario'])}% das partidas saem no horário, contra {n(l['pct_no_horario'])}% "
                          f"no dia inteiro. Rever a tabela ou reforçar a linha nesse horário é o ajuste de maior retorno."))
    if not itens and l['pct_no_horario'] >= 90 and l['pct_observadas'] >= 95:
        itens.append(('Oportunidade', 'Linha de referência',
                      f"{n(l['pct_no_horario'])}% das partidas no horário e {n(l['pct_observadas'])}% encontradas no GPS. "
                      f"Serve de comparação para linhas parecidas."))
    junta(l['linha'], itens)

# ---------- Cada bairro e cada regional ----------
bairros = [a for a in areas if a['tipo'] == 'bairro' and a['programadas'] >= MIN_AREA]
for a in regs + bairros:
    itens = []
    eh_regional = a['tipo'] == 'regional'
    aqui = 'da regional' if eh_regional else 'do bairro'
    dif = a['pct_no_horario'] - rede['pct_no_horario']
    if dif <= -5:
        itens.append(('Deficiência', 'Menos pontual que a rede',
                      f"{n(a['pct_no_horario'])}% das partidas que saem de pontos {aqui} estão no horário, "
                      f"{n(-dif)} pontos abaixo da rede ({n(rede['pct_no_horario'])}%)."))
    if a['pct_atrasadas'] >= rede['pct_atrasadas'] + 5:
        itens.append(('Deficiência', 'Mais atrasos que a rede',
                      f"{n(a['pct_atrasadas'])}% das partidas saem mais de 5 minutos depois do horário; na rede, {n(rede['pct_atrasadas'])}%. "
                      f"1 em cada 10 sai com {n(a['atraso_p90_min'])} minutos ou mais de atraso."))
    if a['pct_adiantadas'] >= rede['pct_adiantadas'] + 5:
        itens.append(('Deficiência', 'Mais partidas adiantadas que a rede',
                      f"{n(a['pct_adiantadas'])}% das partidas saem mais de 1 minuto antes do horário; na rede, {n(rede['pct_adiantadas'])}%. "
                      f"Em linhas com ônibus a cada poucos minutos, isso pesa menos."))
    if tendencia(a['area']):
        itens.append(tendencia(a['area']))
    q = queixas.get(a['area'])
    if q and q['quadro'] and REDE in queixas:
        cidade = queixas[REDE]
        base = (f"{i(q['horario'])} registros de ônibus atrasado ou adiantado no 156 no ano, {n(q['horario_por_10_mil'])} por 10 mil moradores; "
                f"na cidade, {n(cidade['horario_por_10_mil'])}. ")
        if q['quadro'] == 'Pouco pontual e reclama':
            itens.append(('Deficiência', 'GPS e 156 apontam o mesmo problema',
                          base + f"E só {n(a['pct_no_horario'])}% das partidas saem no horário. Duas fontes independentes dizem a mesma coisa."))
        elif q['quadro'] == 'Pouco pontual e quase não reclama':
            itens.append(('Oportunidade', 'Pouco pontual, mas quase sem reclamação no 156',
                          base + f"Mesmo assim, só {n(a['pct_no_horario'])}% das partidas saem no horário. Quem prioriza pelo volume de reclamações "
                                 f"não enxerga este caso."))
        else:
            itens.append(('Oportunidade', 'Pontual no GPS, mas com muita reclamação no 156',
                          base + f"E {n(a['pct_no_horario'])}% das partidas saem no horário. Vale ver se a queixa é de pontos do meio do trajeto, "
                                 f"que esta medida não cobre, ou de lotação e intervalo."))
    if sem(a) >= 10:
        itens.append(('Deficiência', 'Muitas partidas sem registro',
                      f"{n(sem(a))}% das {i(a['programadas'])} partidas programadas não apareceram no GPS: viagem não feita, "
                      f"atraso acima de 30 minutos ou falha de sinal. Na rede, {n(sem(rede))}%."))
    if eh_regional:
        dentro = [b for b in bairros if b['regional'] == a['area']]
        if len(dentro) > 1:
            pb = min(dentro, key=lambda b: b['pct_no_horario'])
            if pb['pct_no_horario'] <= a['pct_no_horario'] - 5:
                itens.append(('Deficiência', f"Bairro menos pontual da regional: {pb['area']}",
                              f"{n(pb['pct_no_horario'])}% das partidas no horário, contra {n(a['pct_no_horario'])}% na regional inteira. "
                              f"São {i(pb['programadas'])} partidas programadas em {i(pb['pontos'])} pontos."))
    la = [l for l in linhas_area if l['area'] == a['area'] and l['programadas'] >= MIN_LINHA_AREA]
    if la:
        pl = min(la, key=lambda l: l['pct_no_horario'])
        if pl['pct_no_horario'] <= a['pct_no_horario'] - 15:
            itens.append(('Deficiência', f"Linha menos pontual aqui: {rotulo(pl)}",
                          f"Só {n(pl['pct_no_horario'])}% das {i(pl['programadas'])} partidas dela que saem de pontos {aqui} estão no horário; "
                          f"{n(pl['pct_atrasadas'])}% saem atrasadas e {n(pl['pct_adiantadas'])}% adiantadas."))
    ha = [h for h in horas if h['escopo'] == a['area'] and h['observadas'] >= MIN_HORA_AREA]
    if ha:
        ph = min(ha, key=lambda h: h['pct_no_horario'])
        if ph['pct_no_horario'] <= a['pct_no_horario'] - 10:
            itens.append(('Oportunidade', f"Hora crítica: das {ph['hora']}h às {ph['hora'] + 1}h",
                          f"Nessa faixa só {n(ph['pct_no_horario'])}% das partidas saem no horário, contra {n(a['pct_no_horario'])}% "
                          f"no dia inteiro. É o horário em que rever a tabela ou reforçar as linhas rende mais."))
    if dif >= 5 and a['pct_observadas'] >= 95:
        itens.append(('Oportunidade', 'Mais pontual que a rede',
                      f"{n(a['pct_no_horario'])}% das partidas no horário, {n(dif)} pontos acima da rede, e {n(a['pct_observadas'])}% "
                      f"encontradas no GPS. Serve de comparação para pontos parecidos."))
    junta(a['area'], itens)

meta = [{'label': 'Como é feito', 'value': 'Regras fixas aplicadas aos arquivos de onibus.py; veja onibus_insights.py'},
        {'label': 'Script', 'value': 'onibus_insights.py'}]
json.dump({'rows': saida, 'meta': meta}, open(os.path.join(DADOS, 'onibus_insights.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, separators=(',', ':'))
print(len(saida), 'pontos de atenção em', len({r['escopo'] for r in saida}), 'escopos', file=sys.stderr)
