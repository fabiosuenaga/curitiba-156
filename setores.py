# Setores censitários de Curitiba, reduzidos a um ponto cada, para o painel de acesso.
# Uso: python3 setores.py PR_setores_CD2022.shp SAIDA.csv
#   Entrada: malha de setores com atributos do Censo 2022 (IBGE), do Paraná, em graus (SIRGAS 2000):
#   ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/malha_com_atributos/setores/shp/UF/PR/
# Saída: uma linha por setor de Curitiba com moradores (v0001) e o centro do setor em metros
# (SIRGAS 2000 / UTM 22S, como os arquivos do IPPUC). Só precisa rodar de novo em outro Censo.
import csv, os, sys
from comum import CURITIBA, ler_dbf, ler_shp, nome, utm22s

SHP, SAIDA = sys.argv[1], sys.argv[2]
GRAFIA = {'Botiatuvinha': 'Butiatuvinha'}   # o painel usa a grafia do IPPUC e da base 156


def centro(anel):
    """Centro de área de um anel, em metros."""
    pts = [utm22s(lat, lon) for lon, lat in anel]
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        c = x1 * y2 - x2 * y1
        a += c; cx += (x1 + x2) * c; cy += (y1 + y2) * c
    return (abs(a) / 2, cx / (3 * a), cy / (3 * a)) if a else (0, pts[0][0], pts[0][1])


campos, linhas = ler_dbf(os.path.splitext(SHP)[0] + '.dbf')
formas = ler_shp(SHP)
assert len(linhas) == len(formas)
n = pop = 0
with open(SAIDA, 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f, delimiter=';')
    w.writerow(['setor', 'bairro', 'moradores', 'x', 'y'])
    for d, aneis in zip(linhas, formas):
        if d['CD_MUN'] != CURITIBA or not aneis:
            continue
        moradores = int(float(d['v0001'] or 0))
        _, x, y = max((centro(a) for a in aneis), key=lambda c: c[0])
        w.writerow([d['CD_SETOR'], GRAFIA.get(nome(d['NM_BAIRRO']), nome(d['NM_BAIRRO'])), moradores, round(x), round(y)])
        n += 1; pop += moradores
print('setores', n, '| moradores', pop)
