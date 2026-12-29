# Funções usadas por agrega.py, gargalos.py, mapa.py, insights.py e onibus.py:
# nomes de bairros, população do Censo, regional de cada bairro e leitura do .dbf e do .shp.
import csv, math, os, re, struct, unicodedata, datetime as D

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

def utm22s(lat, lon):
    """Latitude e longitude (graus) para SIRGAS 2000 / UTM 22S (metros), como no shapefile do IPPUC."""
    a, f, k0 = 6378137.0, 1 / 298.257222101, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    fi, dl = math.radians(lat), math.radians(lon + 51)
    sen, cos, tan = math.sin(fi), math.cos(fi), math.tan(fi)
    N = a / math.sqrt(1 - e2 * sen * sen)
    T, C, A = tan * tan, ep2 * cos * cos, dl * cos
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * fi
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * fi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * fi)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * fi))
    x = k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120) + 500000
    y = k0 * (M + N * tan * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24
                             + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720)) + 10000000
    return x, y


def bairros_dos_pontos(pontos):
    """{ponto: bairro} para os pontos que caem dentro de um bairro de Curitiba."""
    campos, linhas = ler_dbf(DIVISA)
    campo = next(c for c in campos if c.upper() in ('NOME', 'NM_BAIRRO', 'BAIRRO'))
    formas = []
    for d, aneis in zip(linhas, ler_shp(os.path.splitext(DIVISA)[0] + '.shp')):
        xs = [x for anel in aneis for x, _ in anel]
        ys = [y for anel in aneis for _, y in anel]
        formas.append((nome(d[campo]), min(xs), max(xs), min(ys), max(ys), aneis))
    achados = {}
    for ponto, (lat, lon) in pontos.items():
        x, y = utm22s(lat, lon)
        for bairro, x0, x1, y0, y1, aneis in formas:
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            dentro = False                       # par ou ímpar, somando todos os anéis
            for anel in aneis:
                for (xa, ya), (xb, yb) in zip(anel, anel[1:]):
                    if (ya > y) != (yb > y) and x < xa + (y - ya) * (xb - xa) / (yb - ya):
                        dentro = not dentro
            if dentro:
                achados[ponto] = bairro
                break
    return achados


def ler_shp_pontos(caminho):
    """Coordenadas (x, y) de um shapefile de pontos, na ordem dos registros; None onde não há ponto."""
    b = open(caminho, 'rb').read(); p = 100; pontos = []
    while p < len(b):
        tam = struct.unpack('>i', b[p + 4:p + 8])[0] * 2; r = b[p + 8:p + 8 + tam]; p += 8 + tam
        pontos.append(struct.unpack('<dd', r[4:20]) if struct.unpack('<i', r[:4])[0] in (1, 11, 21) else None)
    return pontos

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
