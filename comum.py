# Funções usadas por agrega.py, gargalos.py, mapa.py, insights.py e onibus.py:
# nomes de bairros, população do Censo, regional de cada bairro e leitura do .dbf e do .shp.
import csv, os, re, struct, unicodedata, datetime as D

AQUI = os.path.dirname(os.path.abspath(__file__))
CENSO = os.path.join(AQUI, 'dados', 'ibge_censo2022_bairros_basico_BR.csv')
DIVISA = os.path.join(AQUI, 'dados', 'ippuc', 'DIVISA_DE_BAIRROS.dbf')
CIDADE = 'Toda a cidade'
CURITIBA = '4106902'
FECHADO = {'Concluído', 'Respondido'}
MINUSC = {'Da', 'De', 'Do', 'Das', 'Dos'}
# Grafias da base 156 que diferem das do IBGE.
APELIDOS = {'BUTIATUVINHA': 'BOTIATUVINHA', 'CIDADE INDUSTRIAL': 'CIDADE INDUSTRIAL DE CURITIBA'}
MANTER_NOME_156 = {'BUTIATUVINHA'}
ORIGEM = 'Portal de Dados Abertos de Curitiba, base 156 (espelho C3SL/UFPR)'

def chave(s):
    s = unicodedata.normalize('NFD', s.upper().strip())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')

# Nome com acento e população de cada bairro de Curitiba, pela chave sem acento.
censo = {}
with open(CENSO, encoding='latin1', newline='') as f:
    for d in csv.DictReader(f, delimiter=';'):
        if d['CD_MUN'] == CURITIBA: censo[chave(d['NM_BAIRRO'])] = (d['NM_BAIRRO'], int(d['v0001']))

_nomes = {}
def nome(b):
    """Nome de exibição de um bairro, a partir da grafia de qualquer uma das fontes."""
    if b in _nomes: return _nomes[b]
    k = chave(b)
    if k not in MANTER_NOME_156 and APELIDOS.get(k, k) in censo: n = censo[APELIDOS.get(k, k)][0]
    else:
        p = [w.capitalize() for w in b.strip().split()]
        n = ' '.join(w.lower() if w in MINUSC and i else w for i, w in enumerate(p))
    _nomes[b] = n
    return n

def populacao_bairro(nome_exibido):
    c = chave(nome_exibido)
    return censo[APELIDOS.get(c, c)][1]

def ler_dbf(caminho):
    b = open(caminho, 'rb').read()
    n, cab, reg = struct.unpack('<IHH', b[4:12])
    campos, p = [], 32
    while b[p] != 0x0D:
        campos.append((b[p:p + 11].split(b'\0')[0].decode('ascii'), b[p + 16])); p += 32
    linhas = []
    for i in range(n):
        r = b[cab + i * reg: cab + (i + 1) * reg]; q = 1; d = {}
        for nm, tam in campos:
            bruto = r[q:q + tam]; q += tam
            try: d[nm] = bruto.decode('utf-8').strip()
            except UnicodeDecodeError: d[nm] = bruto.decode('latin1').strip()
        linhas.append(d)
    return [c for c, _ in campos], linhas

def ler_shp(caminho):
    b = open(caminho, 'rb').read(); p = 100; formas = []
    while p < len(b):
        tam = struct.unpack('>i', b[p + 4:p + 8])[0] * 2; r = b[p + 8:p + 8 + tam]; p += 8 + tam
        tipo = struct.unpack('<i', r[:4])[0]
        if tipo not in (5, 15, 25): formas.append([]); continue
        nparts, npts = struct.unpack('<ii', r[36:44])
        partes = list(struct.unpack(f'<{nparts}i', r[44:44 + 4 * nparts])) + [npts]
        o = 44 + 4 * nparts
        pts = [struct.unpack('<dd', r[o + 16 * i:o + 16 * i + 16]) for i in range(npts)]
        formas.append([pts[partes[i]:partes[i + 1]] for i in range(nparts)])
    return formas

def nome_regional(s):
    """'REGIONAL PORTÃO' ou 'Unidade Regional Portao' -> 'Regional Portão' (pela lista do IPPUC)."""
    k = chave(s).replace('UNIDADE REGIONAL', '').replace('REGIONAL', '').strip()
    return _regionais.get(k)

# Regional de cada bairro, pela divisa do IPPUC. Um bairro que o IPPUC divide entre
# duas regionais fica fora daqui e é resolvido pela regional mais comum nos pedidos.
_regionais, regional_do_bairro = {}, {}
for d in ler_dbf(DIVISA)[1]:
    if '/' in d['NM_REGIONA']: continue
    curto = d['NM_REGIONA'].replace('REGIONAL', '').strip()
    exib = 'Regional ' + (curto if curto == 'CIC' else ' '.join(w.capitalize() for w in curto.split()))
    _regionais[chave(curto)] = exib
    regional_do_bairro[nome(d['NOME'])] = exib
REGIONAIS = sorted(set(_regionais.values()))

def data(s):
    try: return D.datetime.strptime(s.strip()[:10], '%d/%m/%Y').date()
    except ValueError: return None

def data_do_arquivo(caminho):
    return D.datetime.strptime(re.match(r'\d{4}-\d{2}-\d{2}', os.path.basename(caminho)).group(0), '%Y-%m-%d').date()

def ler_pedidos(caminho):
    with open(caminho, encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f, delimiter=';')

def resolver_regionais(caminho):
    """Completa regional_do_bairro para os bairros divididos, pela regional mais comum na base."""
    import collections
    votos = collections.defaultdict(collections.Counter)
    for d in ler_pedidos(caminho):
        if d['Bairro'].strip():
            b = nome(d['Bairro'])
            if b not in regional_do_bairro:
                r = nome_regional(d['Regional'])
                if r: votos[b][r] += 1
    for b, v in votos.items(): regional_do_bairro[b] = v.most_common(1)[0][0]
    return {b: v.most_common(1)[0][0] for b, v in votos.items()}

def locais(d):
    """Os locais em que um pedido conta: a cidade, a regional do bairro e o bairro."""
    if not d['Bairro'].strip(): return [CIDADE]
    b = nome(d['Bairro'])
    r = regional_do_bairro.get(b)
    return [CIDADE, r, b] if r else [CIDADE, b]

def tipo_local(k):
    return 'cidade' if k == CIDADE else 'regional' if k in REGIONAIS else 'bairro'

def populacao(k):
    if k == CIDADE: return sum(p for _, p in censo.values())
    if k in REGIONAIS: return sum(populacao_bairro(b) for b, r in regional_do_bairro.items() if r == k)
    return populacao_bairro(k)

def med(v):
    import statistics
    return int(statistics.median(v)) if v else None
def pct(a, b): return round(100 * a / b, 1) if b else None
def var(a, b): return round(100 * (a - b) / b, 1) if b else None
def por_mil(n, pop): return round(1000 * n / pop, 1) if pop else None
