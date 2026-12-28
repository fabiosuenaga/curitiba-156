# Pontos de atenção do painel dos ônibus, por regras fixas sobre os arquivos de onibus.py.
# Uso: python3 onibus_insights.py dados   (depois de onibus.py)
# Gera onibus_insights.json: escopo ('Toda a rede' ou o código da linha), ordem, classe, titulo, texto.
import json, os, sys

DADOS = sys.argv[1]
REDE = 'Toda a rede'
MIN_LINHA = 200      # partidas programadas para a linha entrar nas comparações
MIN_HORA = 20        # partidas observadas para uma hora da linha contar
MAXIMO = 6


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
rede = next(r for r in resumo if r['escopo'] == REDE)
grandes = [l for l in linhas if l['programadas'] >= MIN_LINHA]
rotulo = lambda l: f"{l['nome']} ({l['linha']})"
sem = lambda r: round(100 - r['pct_observadas'], 1)
saida = []


def junta(escopo, itens):
    for ordem, (classe, titulo, texto) in enumerate(itens[:MAXIMO], 1):
        saida.append({'escopo': escopo, 'ordem': ordem, 'classe': classe, 'titulo': titulo, 'texto': texto})


# ---------- Rede ----------
itens = []
hr = [h for h in horas if h['escopo'] == REDE]
pior = min(hr, key=lambda h: h['pct_no_horario'])
melhor = max(hr, key=lambda h: h['pct_no_horario'])
itens.append(('Deficiência', f"Pior hora: das {pior['hora']}h às {pior['hora'] + 1}h",
              f"Só {n(pior['pct_no_horario'])}% das partidas saem no horário nessa faixa, contra {n(melhor['pct_no_horario'])}% "
              f"às {melhor['hora']}h. {n(pior['pct_atrasadas'])}% saem atrasadas e {n(pior['pct_adiantadas'])}% adiantadas."))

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
junta(REDE, itens)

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
    if l['pct_adiantadas'] >= 20:
        nota = ' Em linha de ônibus a cada poucos minutos, isso pesa menos.' if l['categoria'] in ('Expresso', 'Ligeirão') else ' Quem chega na hora perde o ônibus.'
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

meta = [{'label': 'Como é feito', 'value': 'Regras fixas aplicadas aos arquivos de onibus.py; veja onibus_insights.py'},
        {'label': 'Script', 'value': 'onibus_insights.py'}]
json.dump({'rows': saida, 'meta': meta}, open(os.path.join(DADOS, 'onibus_insights.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, separators=(',', ':'))
print(len(saida), 'pontos de atenção em', len({r['escopo'] for r in saida}), 'escopos', file=sys.stderr)
