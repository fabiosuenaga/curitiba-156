# Atualiza os dados dos dois painéis com os arquivos mais recentes do espelho do C3SL/UFPR.
# Uso: python3 atualiza.py PASTA_BRUTA [SAIDA]
#   PASTA_BRUTA: onde ficam os arquivos baixados (o que já estiver lá não é baixado de novo).
#   SAIDA: pasta dos arquivos gerados; por padrão, dados/.
# Roda agrega.py, gargalos.py, mapa.py e insights.py (156) e onibus.py e onibus_insights.py (ônibus).
# Cada parte só é refeita se a entrada mudou. No fim confere os resultados e sai com erro se algo
# estiver fora do esperado, para a rotina do GitHub não publicar números quebrados.
import datetime, json, lzma, os, re, subprocess, sys, urllib.request

ESPELHO = 'http://dadosabertos.c3sl.ufpr.br/'
AQUI = os.path.dirname(os.path.abspath(__file__))
BRUTA = sys.argv[1]
SAIDA = sys.argv[2] if len(sys.argv) > 2 else os.path.join(AQUI, 'dados')
HOJE = datetime.date.today()
DIAS_MINIMOS_DO_ANO = 31      # antes disso, o painel do 156 fica com o ano anterior fechado
SEMANAS_PARA_TRAS = 4         # quantas semanas tentar até achar uma com arquivos completos
DIA_CHEIO = 0.8               # partidas do dia, sobre o maior dia da semana, para não ser feriado
MIN_DIAS = 3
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
        return
    b = baixa('curitiba/156/', base)
    a = baixa('curitiba/156/', anterior) if anterior else None
    roda('agrega.py', b, SAIDA, *([a] if a else []))
    roda('gargalos.py', b, SAIDA)
    roda('mapa.py', os.path.join(AQUI, 'dados', 'ippuc', 'DIVISA_DE_BAIRROS.shp'), b, SAIDA)
    roda('insights.py', SAIDA)


def semana_dos_onibus():
    """Os dias úteis da última semana completa com todos os arquivos, sem os de tabela reduzida."""
    nomes = listagem('curitibaurbs/')
    arquivo = lambda dia, tipo: dia.strftime('%Y_%m_%d_') + tipo + '.json.xz'
    um = datetime.timedelta(days=1)
    segunda = HOJE - um * (HOJE.weekday() + 7)
    for _ in range(SEMANAS_PARA_TRAS):
        dias = [segunda + um * i for i in range(5)]
        precisa = [arquivo(d, t) for d in dias for t in ('tabelaVeiculo', 'pontosLinha', 'linhas')] + [arquivo(d + um, 'veiculos') for d in dias]
        if all(n in nomes for n in precisa):
            for n in precisa:
                baixa('curitibaurbs/', n)
            partidas = {}
            for d in dias:
                with lzma.open(os.path.join(BRUTA, arquivo(d, 'tabelaVeiculo')), 'rt', encoding='utf-8') as f:
                    partidas[d] = len(json.load(f))
            cheios = [d for d in dias if partidas[d] >= DIA_CHEIO * max(partidas.values())]
            print('ônibus: semana de', segunda, '| partidas na tabela por dia:', list(partidas.values()), '| dias usados:', len(cheios))
            if len(cheios) >= MIN_DIAS:
                return cheios
        else:
            print('ônibus: semana de', segunda, 'incompleta no espelho')
        segunda -= um * 7
    sys.exit('ônibus: nenhuma semana completa nas últimas ' + str(SEMANAS_PARA_TRAS))


def onibus():
    dias = semana_dos_onibus()
    if meta('onibus_resumo', 'Dias') == ', '.join(d.strftime('%d/%m/%Y') for d in dias):
        print('ônibus: mesma semana da última vez')
        return
    roda('onibus.py', BRUTA, SAIDA, *[d.isoformat() for d in dias])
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
    if erros:
        sys.exit('conferência falhou: ' + '; '.join(erros))
    print('conferência ok |', cidade['pedidos'], 'pedidos até', cidade['data_referencia'], '|', rede['programadas'],
          'partidas em', len(dias), 'dias,', rede['pct_no_horario'], '% no horário')


os.makedirs(BRUTA, exist_ok=True)
central_156()
onibus()
confere()
