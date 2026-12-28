# Insights do painel: pontos deficientes e oportunidades de melhoria de cada local
# (cidade, regional ou bairro), tirados por regras dos arquivos já agregados.
# Uso: python3 insights.py DADOS   (rode depois de agrega.py e gargalos.py)
# Saída: insights.json ({rows, meta}). Sempre no ano inteiro.
import sys, json, os, collections as C

DADOS = sys.argv[1]
CIDADE = 'Toda a cidade'
MAX_POR_LOCAL = 6
VOLUME_MINIMO = {'cidade': 500, 'regional': 100, 'bairro': 30}   # pedidos para um assunto ou serviço contar
MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
DEF, OPO = 'Deficiência', 'Oportunidade'

def ler(nome): return json.load(open(os.path.join(DADOS, nome + '.json'), encoding='utf-8'))['rows']
def por_local(rows):
    d = C.defaultdict(list)
    for r in rows: d[r['local']].append(r)
    return d
def i(n): return f'{n:,}'.replace(',', '.')
def p(x): return f'{x:.1f}'.replace('.', ',') + '%'
def dias(n): return f'{n} dia' if n == 1 else f'{n} dias'

locais = ler('bairros_ano')
ano = int(locais[0]['data_referencia'][:4])
assuntos, canais, meses = por_local(ler('assuntos_ano')), por_local(ler('canais_ano')), por_local(ler('meses'))
servicos, orgaos = por_local(ler('gargalos_servicos')), por_local(ler('gargalos_orgaos'))
resumo = {r['local']: r for r in ler('gargalos_resumo')}
cidade = locais[0]
coleta_cidade = next((r for r in assuntos[CIDADE] if r['grupo'] == 'Todos' and r['assunto'] == 'Coleta'), None)

rows = []
for L in locais:
    k, tipo = L['local'], L['tipo']
    minimo = VOLUME_MINIMO[tipo]
    aqui = 'na cidade' if tipo == 'cidade' else 'nesta regional' if tipo == 'regional' else 'neste bairro'
    achados = []
    def achado(classe, titulo, texto): achados.append((classe, titulo, texto))

    # 1. O serviço com mais pedidos parados.
    ss = servicos.get(k, [])
    if ss and ss[0]['parados_90'] >= 5:
        s = ss[0]
        achado(DEF, 'Maior fila: ' + s['servico'],
               f"{i(s['parados_90'])} pedidos esperam há mais de 90 dias. {p(s['pct_sem_conclusao'])} dos {i(s['pedidos'])} pedidos deste serviço em {ano} seguem sem conclusão.")
    # 2. O órgão que concentra os parados.
    oo, r = orgaos.get(k, []), resumo.get(k)
    if oo and r and r['parados_90'] >= 20 and oo[0]['pct_dos_parados'] >= 40:
        o = oo[0]
        achado(DEF, 'Pedidos parados concentrados em um órgão',
               f"{o['orgao']} responde por {p(o['pct_dos_parados'])} dos pedidos parados há mais de 90 dias {aqui} ({i(o['parados_90'])} de {i(r['parados_90'])}).")
    # 3. Um serviço que quase não fecha pedidos (fora o do item 1).
    cand = [s for s in ss[1:] if s['pedidos'] >= minimo and s['pct_sem_conclusao'] >= 50]
    if cand:
        s = max(cand, key=lambda s: (s['pct_sem_conclusao'], s['pedidos']))
        achado(DEF, 'Serviço que quase não fecha pedidos: ' + s['servico'],
               f"{p(s['pct_sem_conclusao'])} dos {i(s['pedidos'])} pedidos de {ano} seguem sem conclusão, {i(s['parados_90'])} deles há mais de 90 dias.")
    # 4 e 5. Pior que a cidade em tempo de resposta ou em pedidos sem conclusão.
    if tipo != 'cidade':
        m, mc = L['mediana_dias'], cidade['mediana_dias']
        if m is not None and m >= 1.5 * mc and m - mc >= 3:
            achado(DEF, 'Resposta mais lenta que a da cidade',
                   f"Metade dos pedidos respondidos levou até {dias(m)} {aqui}; na cidade, até {dias(mc)}.")
        if L['pct_pendentes'] is not None and L['pct_pendentes'] >= cidade['pct_pendentes'] + 3:
            achado(DEF, 'Mais pedidos sem conclusão que a cidade',
                   f"{p(L['pct_pendentes'])} dos pedidos de {ano} seguem sem conclusão {aqui}, contra {p(cidade['pct_pendentes'])} na cidade.")
        # 6. Coleta mais demorada que na cidade.
        c = next((a for a in assuntos.get(k, []) if a['grupo'] == 'Todos' and a['assunto'] == 'Coleta'), None)
        if c and coleta_cidade and c['pedidos'] >= minimo and c['mediana_dias'] is not None \
           and c['mediana_dias'] >= 1.3 * coleta_cidade['mediana_dias'] and c['mediana_dias'] - coleta_cidade['mediana_dias'] >= 5:
            achado(DEF, 'Coleta demora mais aqui',
                   f"Metade dos {i(c['pedidos'])} pedidos de coleta respondidos levou até {dias(c['mediana_dias'])}; na cidade, até {dias(coleta_cidade['mediana_dias'])}.")
    # 7. O principal alvo de reclamações e denúncias.
    rec = [a for a in assuntos.get(k, []) if a['grupo'] == 'Reclamações e denúncias']
    if rec and rec[0]['pedidos'] >= max(20, minimo // 2):
        a = rec[0]
        achado(DEF, 'Principal alvo de reclamações: ' + a['assunto'],
               f"{i(a['pedidos'])} reclamações e denúncias em {ano}, {p(a['pct_do_grupo'])} de todas as registradas {aqui}.")
    # 8. Um assunto cuja demanda cresceu muito em um ano.
    alta = [a for a in assuntos.get(k, []) if a['grupo'] == 'Todos' and a['pedidos'] >= minimo
            and a.get('var_ano_pct') is not None and a['var_ano_pct'] >= 30]
    if alta:
        a = max(alta, key=lambda a: a['pedidos'] - a['pedidos_ano_anterior'])
        achado(OPO, 'Demanda em alta: ' + a['assunto'],
               f"{i(a['pedidos'])} pedidos em {ano}, {p(a['var_ano_pct'])} a mais que no mesmo período de {ano - 1} ({i(a['pedidos_ano_anterior'])}). Vale dimensionar o atendimento para o novo volume.")
    # 9. Um mês de pico, entre os meses completos.
    mm = [r for r in meses.get(k, [])][:11]
    if mm and sum(r['pedidos'] for r in mm) >= 12 * minimo:
        media = sum(r['pedidos'] for r in mm) / len(mm)
        pico = max(mm, key=lambda r: r['pedidos'])
        if pico['pedidos'] >= 1.2 * media:
            achado(OPO, 'Pico de pedidos em ' + MESES[int(pico['mes'][5:7]) - 1],
                   f"{i(pico['pedidos'])} pedidos no mês, {p(100 * (pico['pedidos'] - media) / media)} acima da média mensal de janeiro a novembro. Reforçar as equipes antes do pico reduz a espera.")
    # 10. Telefone ainda domina os canais.
    cc = {c['canal']: c for c in canais.get(k, [])}
    if 'Telefone' in cc and cc['Telefone']['pct'] >= 55 and L['pedidos'] >= 12 * minimo:
        app = cc.get('App 156', {'pct': 0})['pct']
        achado(OPO, 'Telefone ainda é o canal principal',
               f"{p(cc['Telefone']['pct'])} dos pedidos chegam por telefone e {p(app)} pelo App 156. Levar pedidos simples para o aplicativo alivia a central.")

    for n, (classe, titulo, texto) in enumerate(sorted(achados, key=lambda a: a[0] != DEF)[:MAX_POR_LOCAL]):
        rows.append({'local': k, 'ordem': n + 1, 'classe': classe, 'titulo': titulo, 'texto': texto})

meta = [{'label': 'Como é feito', 'value': 'Regras fixas aplicadas aos dados agregados do ano; veja insights.py'},
        {'label': 'Script', 'value': 'insights.py'}]
with open(os.path.join(DADOS, 'insights.json'), 'w', encoding='utf-8') as f:
    json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
porl = C.Counter(r['local'] for r in rows)
print('insights', len(rows), '| locais com insight', len(porl), 'de', len(locais), '| mínimo por local', min(porl.values()))
