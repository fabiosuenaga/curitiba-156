# Mapa dos bairros de Curitiba para o painel da Central 156.
# Entrada: shapefile "DIVISA_DE_BAIRROS" do IPPUC (SIRGAS 2000 / UTM 22S, em metros).
# Censo: agregados por bairro do Censo 2022 do IBGE (so para a grafia dos nomes).
# Saida: mapa.json ({rows, meta}), um contorno simplificado por bairro, ja como
# caminho SVG numa area de LARGURA unidades de largura (norte para cima).
import csv, sys, json, os, struct, unicodedata

SHP, CENSO, SAIDA = sys.argv[1], sys.argv[2], sys.argv[3]
CURITIBA = '4106902'
LARGURA = 1000
TOLERANCIA_M = 20          # simplificacao dos contornos, em metros
MINUSC = {'Da', 'De', 'Do', 'Das', 'Dos'}
# Grafias que diferem das do IBGE (as mesmas regras do agrega.py).
APELIDOS = {'BUTIATUVINHA': 'BOTIATUVINHA', 'CIDADE INDUSTRIAL': 'CIDADE INDUSTRIAL DE CURITIBA'}
MANTER_NOME_156 = {'BUTIATUVINHA'}

def chave(s):
    s = unicodedata.normalize('NFD', s.upper().strip())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')

censo = {}
with open(CENSO, encoding='latin1', newline='') as f:
    for d in csv.DictReader(f, delimiter=';'):
        if d['CD_MUN'] == CURITIBA: censo[chave(d['NM_BAIRRO'])] = d['NM_BAIRRO']

def nome(b):
    k = chave(b)
    if k not in MANTER_NOME_156 and APELIDOS.get(k, k) in censo: return censo[APELIDOS.get(k, k)]
    p = [w.capitalize() for w in b.strip().split()]
    return ' '.join(w.lower() if w in MINUSC and i else w for i, w in enumerate(p))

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

def simplifica(pts, tol):   # Douglas-Peucker, sem recursao
    if len(pts) < 4: return pts
    manter = [False] * len(pts); manter[0] = manter[-1] = True
    pilha = [(0, len(pts) - 1)]
    while pilha:
        a, z = pilha.pop()
        (x1, y1), (x2, y2) = pts[a], pts[z]; dx, dy = x2 - x1, y2 - y1; n2 = dx * dx + dy * dy
        maior, im = 0, None
        for i in range(a + 1, z):
            x, y = pts[i]
            if n2 == 0: dist = ((x - x1) ** 2 + (y - y1) ** 2) ** .5
            else: dist = abs(dy * (x - x1) - dx * (y - y1)) / n2 ** .5
            if dist > maior: maior, im = dist, i
        if im is not None and maior > tol:
            manter[im] = True; pilha += [(a, im), (im, z)]
    return [p for p, m in zip(pts, manter) if m]

def area_centro(anel):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(anel, anel[1:]):
        c = x1 * y2 - x2 * y1; a += c; cx += (x1 + x2) * c; cy += (y1 + y2) * c
    return (a / 2, cx / (3 * a), cy / (3 * a)) if a else (0, anel[0][0], anel[0][1])

campos, linhas = ler_dbf(os.path.splitext(SHP)[0] + '.dbf')
formas = ler_shp(SHP)
assert len(linhas) == len(formas), (len(linhas), len(formas))
campo_nome = next(c for c in campos if c.upper() in ('NOME', 'NM_BAIRRO', 'BAIRRO'))
xs = [x for f in formas for anel in f for x, _ in anel]; ys = [y for f in formas for anel in f for _, y in anel]
x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
esc = LARGURA / (x1 - x0); ALTURA = round((y1 - y0) * esc)
px = lambda x, y: (round((x - x0) * esc, 1), round((y1 - y) * esc, 1))

rows = []
for d, f in zip(linhas, formas):
    partes, maior = [], (0, 0, 0)
    for anel in f:
        s = simplifica(anel, TOLERANCIA_M)
        if len(s) < 4: continue
        ac = area_centro(anel)
        if abs(ac[0]) > abs(maior[0]): maior = ac
        partes.append('M' + 'L'.join(f'{a:g},{b:g}' for a, b in map(lambda p: px(*p), s[:-1])) + 'Z')
    cx, cy = px(maior[1], maior[2])
    rows.append({'bairro': nome(d[campo_nome]), 'caminho': ''.join(partes), 'centro_x': cx, 'centro_y': cy,
                 'area_km2': round(sum(abs(area_centro(a)[0]) for a in f) / 1e6, 2)})
rows.sort(key=lambda r: r['bairro'])

codigo = open(os.path.abspath(__file__), encoding='utf-8').read()
meta = [{'label': 'mapa.py', 'value': codigo, 'type': 'code', 'lang': 'python'},
        {'label': 'Entrada', 'value': os.path.basename(SHP)},
        {'label': 'Origem', 'value': 'IPPUC, Divisa de Bairros (geodownloads, SIRGAS 2000 / UTM 22S)'},
        {'label': 'Área do desenho', 'value': f'{LARGURA} x {ALTURA}'}]
with open(os.path.join(SAIDA, 'mapa.json'), 'w', encoding='utf-8') as f:
    json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, allow_nan=False)
print('campos', campos, '| bairros', len(rows), '| area', LARGURA, ALTURA)
