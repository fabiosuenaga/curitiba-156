# Atualiza os dados dos dois painéis com os arquivos mais recentes do espelho do C3SL/UFPR.
# Uso: python3 atualiza.py PASTA_BRUTA [SAIDA]
#   PASTA_BRUTA: onde ficam os arquivos baixados (o que já estiver lá não é baixado de novo).
#   SAIDA: pasta dos arquivos gerados; por padrão, dados/.
# Roda agrega.py, gargalos.py, mapa.py e insights.py (156), onibus.py (ônibus), acesso.py (acesso a
# serviços, com os pontos de ônibus do dia mais recente) e, quando o 156 ou os ônibus mudam,
# onibus_156.py (reclamações x pontualidade) e onibus_insights.py.
# Cada parte só é refeita se a entrada mudou. No fim confere os resultados e sai com erro se algo
# estiver fora do esperado, para a rotina do GitHub não publicar números quebrados.
import datetime, json, lzma, os, re, subprocess, sys, urllib.request

ESPELHO = 'http://dadosabertos.c3sl.ufpr.br/'
AQUI = os.path.dirname(os.path.abspath(__file__))
BRUTA = sys.argv[1]
SAIDA = sys.argv[2] if len(sys.argv) > 2 else os.path.join(AQUI, 'dados')
HOJE = datetime.date.today()
DIAS_MINIMOS_DO_ANO = 31      # antes disso, o painel do 156 fica com o ano anterior fechado
SEMANAS = 4                   # semanas completas, de segunda a sexta, na janela dos ônibus
DIA_CHEIO = 0.8               # partidas do dia, sobre o maior dia da semana, para não ser feriado
MIN_DIAS = 10
MIN_PEDIDOS, MIN_PARTIDAS_DIA, MIN_OBSERVADAS = 10000, 20000, 85


def listagem(pasta):
    with urllib.request.urlopen(ESPELHO + pasta, timeout=120) as r:
        return set(re.findall(r'href="([^"/?]+)"', r.read().decode('utf-8', 'replace')))


def baixa(pasta, nome):
    destino = os.path.join(BRUTA, nome)
    if not os.path.exists(destino):
        print('baixando', nome, flush=True)
        urllib.request.urlretrieve(ESPELHO + pasta + nome, destino + '.parte')
        os.replace(destino + '.parte', destino)
    return destino


def roda(*args):
    print('>', *args, flush=True)
    subprocess.run([sys.executable, *args], cwd=AQUI, check=True)


def meta(arquivo, rotulo):
    try:
        dados = json.load(open(os.path.join(SAIDA, arquivo + '.json'), encoding='utf-8'))
        return next((m['value'] for m in dados['meta'] if m['label'] == rotulo), None)
    except (OSError, ValueError, KeyError):
        return None


def linhas(arquivo):
    return json.load(open(os.path.join(SAIDA, arquivo + '.json'), encoding='utf-8'))['rows']


def central_156():
    nomes = sorted(n for n in listagem('curitiba/156/') if re.fullmatch(r'\d{4}-\d{2}-\d{2}_156_-_Base_de_Dados\.csv', n))
    data = lambda n: datetime.date.fromisoformat(n[:10])
    base = nomes[-1]
    if (data(base) - datetime.date(data(base).year, 1, 1)).days < DIAS_MINIMOS_DO_ANO:
        base = [n for n in nomes if data(n).year == data(base).year - 1][-1]
    anteriores = [n for n in nomes if data(n).year == data(base).year - 1]
    anterior = anteriores[-1] if anteriores else None
    if meta('bairros_ano', 'Entrada') == base and meta('bairros_ano', 'Ano anterior') == anterior:
        print('156: sem arquivo novo,', base)
        return base, False
    b = baixa('curitiba/156/', base)
    a = baixa('curitiba/156/', anterior) if anterior else None
    roda('agrega.py', b, SAIDA, *([a] if a else []))
    roda('gargalos.py', b, SAIDA)
    roda('mapa.py', os.path.join(AQUI, 'dados', 'ippuc', 'DIVISA_DE_BAIRROS.shp'), b, SAIDA)
    roda('insights.py', SAIDA)
    return base, True


def dias_dos_onibus():
    """Os dias úteis das últimas SEMANAS semanas completas, sem os de tabela reduzida ou sem arquivo."""
    nomes = listagem('curitibaurbs/')
    arquivo = lambda dia, tipo: dia.strftime('%Y_%m_%d_') + tipo + '.json.xz'
    um = datetime.timedelta(days=1)
    segunda = HOJE - um * (HOJE.weekday() + 7 * SEMANAS)
    partidas = {}
    for d in (segunda + um * (7 * s + i) for s in range(SEMANAS) for i in range(5)):
        precisa = [arquivo(d, t) for t in ('tabelaVeiculo', 'pontosLinha', 'linhas')] + [arquivo(d + um, 'veiculos')]
        if not all(n in nomes for n in precisa):
            print('ônibus:', d, 'sem todos os arquivos no espelho')
            continue
        for n in precisa:
            baixa('curitibaurbs/', n)
        with lzma.open(os.path.join(BRUTA, arquivo(d, 'tabelaVeiculo')), 'rt', encoding='utf-8') as f:
            partidas[d] = len(json.load(f))
    cheios = [d for d in partidas if partidas[d] >= DIA_CHEIO * max(partidas.values())]
    print('ônibus:', len(cheios), 'dias de', segunda, 'a', segunda + um * (7 * SEMANAS - 3),
          '| de fora por tabela reduzida:', [d.isoformat() for d in partidas if d not in cheios])
    if len(cheios) < MIN_DIAS:
        sys.exit(f'ônibus: só {len(cheios)} dias com arquivos completos')
    return cheios


def onibus():
    dias = dias_dos_onibus()
    if meta('onibus_resumo', 'Dias') == ', '.join(d.strftime('%d/%m/%Y') for d in dias):
        print('ônibus: mesmos dias da última vez')
        return False
    roda('onibus.py', BRUTA, SAIDA, *[d.isoformat() for d in dias])
    roda('acesso.py', SAIDA, os.path.join(BRUTA, dias[-1].strftime('%Y_%m_%d_') + 'pontosLinha.json.xz'))
    return True


def reclamacoes(base):
    """Reclamações de ônibus no 156 x pontualidade: depende das duas fontes."""
    roda('onibus_156.py', baixa('curitiba/156/', base), SAIDA)
    roda('onibus_insights.py', SAIDA)


def confere():
    erros = []
    cidade = next(r for r in linhas('bairros_ano') if r['local'] == 'Toda a cidade')
    if cidade['pedidos'] < MIN_PEDIDOS:
        erros.append(f"156: só {cidade['pedidos']} pedidos na cidade")
    if len([r for r in linhas('bairros_ano') if r['tipo'] == 'bairro']) < 70:
        erros.append('156: menos de 70 bairros')
    if len(linhas('mapa')) != 75:
        erros.append('mapa: não são 75 bairros')
    rede = next(r for r in linhas('onibus_resumo') if r['escopo'] == 'Toda a rede')
    dias = linhas('onibus_dias')
    if len(dias) < MIN_DIAS or rede['programadas'] < MIN_PARTIDAS_DIA * len(dias):
        erros.append(f"ônibus: {rede['programadas']} partidas em {len(dias)} dias")
    if rede['pct_observadas'] < MIN_OBSERVADAS or not 50 <= rede['pct_no_horario'] <= 99:
        erros.append(f"ônibus: {rede['pct_observadas']}% encontradas no GPS, {rede['pct_no_horario']}% no horário")
    if len([r for r in linhas('onibus_areas') if r['tipo'] == 'regional']) != 10:
        erros.append('ônibus: não são 10 regionais')
    saude = next(r for r in linhas('acesso') if r['local'] == 'Toda a cidade' and r['servico'] == 'saude')
    if saude['unidades'] < 50 or not 1500000 <= saude['moradores'] <= 2500000 or len({r['servico'] for r in linhas('acesso')}) != 6:
        erros.append(f"acesso: {saude['unidades']} unidades de saúde, {saude['moradores']} moradores")
    historico = [r for r in linhas('onibus_semanas') if r['escopo'] == 'Toda a rede']
    if len(historico) < 4 or len({r['semana'] for r in historico}) != len(historico):
        erros.append(f'ônibus: histórico com {len(historico)} semanas da rede')
    cruzado = next(r for r in linhas('onibus_reclamacoes') if r['area'] == 'Toda a rede')
    if cruzado['horario'] < 100 or cruzado['bairros_comparados'] < 30 or meta('onibus_reclamacoes', 'Entrada') != meta('bairros_ano', 'Entrada'):
        erros.append(f"reclamações x pontualidade: {cruzado['horario']} registros, {cruzado['bairros_comparados']} bairros")
    if erros:
        sys.exit('conferência falhou: ' + '; '.join(erros))
    print('conferência ok |', cidade['pedidos'], 'pedidos até', cidade['data_referencia'], '|', rede['programadas'],
          'partidas em', len(dias), 'dias,', rede['pct_no_horario'], '% no horário')


os.makedirs(BRUTA, exist_ok=True)
base, mudou_156 = central_156()
mudou_onibus = onibus()
if mudou_156 or mudou_onibus or meta('onibus_reclamacoes', 'Entrada') != base:
    reclamacoes(base)
confere()
