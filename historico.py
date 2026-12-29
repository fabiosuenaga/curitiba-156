# Refaz semanas antigas do histórico dos ônibus (dados/onibus_semanas.json e onibus_semanas_linhas.json).
# É o que se roda quando o método do onibus.py muda: sem isso, as semanas antigas ficam calculadas de um
# jeito e as novas de outro.
#
# Uso: python3 historico.py PASTA_BRUTA [SEGUNDA_MAIS_ANTIGA SEGUNDA_MAIS_NOVA] [--gravar]
#   PASTA_BRUTA  onde ficam (ou para onde vão) os arquivos da URBS; o que o script baixar, ele apaga ao fim da semana
#   as datas     AAAA-MM-DD de duas segundas-feiras; sem elas, todas as semanas que já estão no histórico
#   --gravar     troca as semanas refeitas em dados/ e refaz os pontos de atenção; sem isso, só compara e conta
#
# Para cada semana, de segunda a sexta: baixa do espelho C3SL/UFPR os arquivos que faltam, deixa de fora os
# dias com tabela reduzida (menos de 80% do maior dia da semana, como feriados) e roda o onibus.py em uma
# pasta temporária. No fim compara com o que está em dados/ e mostra o que mudou. Cada semana leva uns
# 2 minutos e baixa perto de 100 MB.
import datetime, json, lzma, os, re, shutil, subprocess, sys, tempfile, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(AQUI, 'dados')
ESPELHO = 'http://dadosabertos.c3sl.ufpr.br/curitibaurbs/'
ARQUIVOS = ('onibus_semanas', 'onibus_semanas_linhas')
DIA_CHEIO = 0.8          # parte do maior dia da semana que a tabela de um dia precisa ter para entrar
UM = datetime.timedelta(days=1)
chave = lambda r: (r['semana'], r['tipo'], r['escopo'])


def le(pasta, nome):
    try:
        with open(os.path.join(pasta, nome + '.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {'rows': [], 'meta': []}


def compara(velhas, novas):
    """Conta, entre as semanas refeitas, as linhas iguais, mudadas, novas e sumidas, e acha a maior diferença
    de pontualidade. Só olha os campos que as duas versões têm: campo novo não conta como mudança."""
    refeitas = {r['semana'] for r in novas}
    v = {chave(r): r for r in velhas if r['semana'] in refeitas}
    n = {chave(r): r for r in novas}
    mudadas = [k for k in v if k in n and any(v[k][c] != n[k][c] for c in v[k] if c in n[k])]
    dif = lambda k: abs((n[k].get('pct_no_horario') or 0) - (v[k].get('pct_no_horario') or 0))
    maior = max(mudadas, key=dif, default=None)
    return {'iguais': len([k for k in v if k in n]) - len(mudadas), 'mudadas': len(mudadas),
            'novas': len(set(n) - set(v)), 'sumidas': len(set(v) - set(n)),
            'maior': None if maior is None else (maior, v[maior].get('pct_no_horario'), n[maior].get('pct_no_horario'))}


def junta(velhas, novas):
    """As semanas refeitas trocam as antigas; as outras ficam como estavam."""
    refeitas = {r['semana'] for r in novas}
    tipos = ('rede', 'regional', 'bairro', 'linha')       # a mesma ordem em que o onibus.py grava
    return sorted(novas + [r for r in velhas if r['semana'] not in refeitas], key=lambda r: (r['semana'], tipos.index(r['tipo']), r['escopo']))


def refaz_semana(segunda, bruta, saida, nomes):
    """Roda o onibus.py para os dias cheios da semana; devolve os dias usados."""
    arq = lambda d, t: d.strftime('%Y_%m_%d_') + t + '.json.xz'
    tamanho, baixados = {}, []
    try:
        for d in (segunda + UM * i for i in range(5)):
            precisa = [arq(d, t) for t in ('tabelaVeiculo', 'pontosLinha', 'linhas')] + [arq(d + UM, 'veiculos')]
            if not all(n in nomes or os.path.exists(os.path.join(bruta, n)) for n in precisa):
                continue
            for n in precisa:
                dest = os.path.join(bruta, n)
                if not os.path.exists(dest):
                    urllib.request.urlretrieve(ESPELHO + n, dest + '.parte')
                    os.replace(dest + '.parte', dest)
                    baixados.append(dest)
            with lzma.open(os.path.join(bruta, arq(d, 'tabelaVeiculo')), 'rt', encoding='utf-8') as f:
                tamanho[d] = len(json.load(f))
        cheios = [d for d in tamanho if tamanho[d] >= DIA_CHEIO * max(tamanho.values())]
        if cheios:
            subprocess.run([sys.executable, os.path.join(AQUI, 'onibus.py'), bruta, saida] + [d.isoformat() for d in cheios],
                           cwd=AQUI, check=True, stderr=subprocess.DEVNULL)
        return cheios
    finally:
        for b in baixados:
            os.remove(b)


def main():
    args = [a for a in sys.argv[1:] if a != '--gravar']
    gravar = '--gravar' in sys.argv[1:]
    if len(args) not in (1, 3):
        sys.exit(__doc__ or 'Uso: python3 historico.py PASTA_BRUTA [SEGUNDA_MAIS_ANTIGA SEGUNDA_MAIS_NOVA] [--gravar]')
    bruta = args[0]
    os.makedirs(bruta, exist_ok=True)
    guardadas = sorted({r['semana'] for r in le(DADOS, ARQUIVOS[0])['rows']})
    if len(args) == 3:
        ini, fim = (datetime.date.fromisoformat(a) for a in args[1:])
    elif guardadas:
        ini, fim = datetime.date.fromisoformat(guardadas[0]), datetime.date.fromisoformat(guardadas[-1])
    else:
        sys.exit('O histórico está vazio: diga a primeira e a última segunda-feira.')
    if ini.weekday() or fim.weekday() or ini > fim:
        sys.exit('As duas datas têm de ser segundas-feiras, a mais antiga primeiro.')
    try:
        indice = urllib.request.urlopen(ESPELHO, timeout=120).read().decode('utf-8', 'replace')
        nomes = set(re.findall(r'href="([^"/?]+)"', indice))
    except OSError as e:
        print('Sem acesso ao espelho da URBS; uso só o que já está em', bruta, f'({e})', flush=True)
        nomes = set()
    saida = tempfile.mkdtemp(prefix='historico-')
    try:
        shutil.copy(os.path.join(DADOS, 'mapa.json'), saida)
        s, vazias = fim, []
        while s >= ini:
            dias = refaz_semana(s, bruta, saida, nomes)
            print('semana de', s.strftime('%d/%m/%Y') + ':', f'{len(dias)} dias' if dias else 'sem arquivos, fica como está', flush=True)
            if not dias:
                vazias.append(s.isoformat())
            s -= 7 * UM
        mudou = False
        for nome in ARQUIVOS:
            velho, novo = le(DADOS, nome), le(saida, nome)
            c = compara(velho['rows'], novo['rows'])
            ordem = lambda rows: sorted(json.dumps(r, sort_keys=True) for r in rows)
            mudou = mudou or ordem(velho['rows']) != ordem(junta(velho['rows'], novo['rows']))
            print(f"{nome}: {c['iguais']} linhas iguais, {c['mudadas']} mudadas, {c['novas']} novas, {c['sumidas']} sumidas", flush=True)
            if c['maior']:
                (sem, tipo, escopo), antes, depois = c['maior']
                print(f'  maior diferença de pontualidade: {escopo}, semana de {sem}: de {antes}% para {depois}%', flush=True)
            if gravar and novo['rows']:
                rows = junta(velho['rows'], novo['rows'])
                meta = [m for m in novo['meta'] if m['label'] != 'Semanas'] + [{'label': 'Semanas', 'value':
                        f"{len({r['semana'] for r in rows})}, de {rows[0]['semana']} a {rows[-1]['semana']} (data da segunda-feira)"}]
                with open(os.path.join(DADOS, nome + '.json'), 'w', encoding='utf-8') as f:
                    json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, separators=(',', ':'))
        if vazias:
            print('Semanas sem arquivos no espelho, mantidas como estavam:', ', '.join(vazias), flush=True)
        if not gravar:
            print('Nada foi gravado.' + (' Para trocar o histórico em dados/, rode de novo com --gravar.' if mudou else ' O histórico em dados/ já está igual.'), flush=True)
        else:
            subprocess.run([sys.executable, os.path.join(AQUI, 'onibus_insights.py'), DADOS], cwd=AQUI, check=True, stderr=subprocess.DEVNULL)
            print('Histórico gravado em dados/ e pontos de atenção refeitos. Confira com git diff antes do commit.', flush=True)
    finally:
        shutil.rmtree(saida, ignore_errors=True)


if __name__ == '__main__':
    main()
