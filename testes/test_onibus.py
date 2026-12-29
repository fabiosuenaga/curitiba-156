# Testes do cálculo de pontualidade (onibus.py) com um dia inventado, pequeno o bastante para
# conferir cada número à mão. Uso: python3 -m unittest discover -s testes -v
#
# O dia tem cinco linhas com passageiro, uma de serviço e um ponto fora de Curitiba:
#   100  um ponto no Centro: uma partida no horário, uma atrasada, uma adiantada e uma sem ônibus;
#        mais uma partida sem veículo na tabela e uma de madrugada, que não entram na conta
#   200  duas plataformas a 30 m uma da outra, com o ônibus sempre registrado perto de uma só
#   300  o ônibus sai, contorna o quarteirão e passa de novo perto do ponto
#   400  um ponto fora de Curitiba: conta na rede, não conta em bairro
#   500  um ônibus a cada 10 minutos, com um comboio e um buraco
#   900  serviço aos operadores: fora da conta
import datetime, importlib, io, json, lzma, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stderr

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIA = datetime.date(2026, 11, 30)                 # uma segunda-feira
SEMANA, SEMANA_ANTIGA = '2026-11-30', '2026-11-23'
METRO_LAT = 1 / 110540                            # graus de latitude em um metro

PONTOS = {                                        # ponto -> (lat, lon)
    'P1': (-25.4296, -49.2713),                   # Centro
    'P2A': (-25.4330, -49.2700),                  # Centro
    'P2B': (-25.4330 + 30 * METRO_LAT, -49.2700), # 30 m ao norte de P2A
    'P3': (-25.4760, -49.2930),                   # Portão
    'P4': (-25.5350, -49.2060),                   # São José dos Pinhais, fora de Curitiba
    'P5': (-25.4296, -49.2650),                   # Centro
    'P9': (-25.4400, -49.2700),
}
LINHAS = [('100', 'INTERBAIRROS II (HORÁRIO)', 'INTERBAIRROS'), ('200', 'CABRAL/HAUER', 'ALIMENTADOR'),
          ('300', 'JD. DA ORDEM', 'ALIMENTADOR'), ('400', 'PORTÃO / CIC', 'METROPOLITANA'),
          ('500', 'BOQUEIRÃO', 'EXPRESSO'), ('900', 'CIRCUITO INTERNO', 'SERVIÇO AOS OPERADORES')]
TABELA = (                                        # (linha, ponto, horário, veículo)
    [('100', 'P1', h, 'A1') for h in ('08:00', '08:20', '08:40', '09:00')]
    + [('100', 'P1', '08:10', ''), ('100', 'P1', '04:30', 'A1')]
    + [('200', 'P2A', '10:00', 'B1'), ('200', 'P2B', '10:10', 'B1')]
    + [('300', 'P3', '12:00', 'C1'), ('300', 'P3', '12:30', 'C1')]
    + [('400', 'P4', '09:00', 'D1')]
    + [('500', 'P5', f'14:{m:02d}', 'E1') for m in range(0, 60, 10)]
    + [('900', 'P9', '08:00', 'Z1'), ('900', 'P9', '09:00', 'Z1')])


def passagem(linha, veic, ponto, saida, antes=120, norte=0):
    """Registros de GPS de um ônibus parado no ponto até `saida` (HH:MM:SS) e indo embora depois."""
    lat, lon = PONTOS[ponto]
    h, m, s = map(int, saida.split(':'))
    fim = h * 3600 + m * 60 + s
    regs = [(t, lat + norte * METRO_LAT, lon) for t in range(fim - antes, fim + 1, 20)]
    regs.append((fim + 60, lat + 400 * METRO_LAT, lon))      # a 400 m: já saiu
    return [(linha, veic, t, la, lo) for t, la, lo in regs]


def gps():
    r = []
    for saida in ('08:02:00', '08:28:00', '08:38:00'):       # +2 min, +8 min, -2 min; a das 09:00 não sai
        r += passagem('100', 'A1', 'P1', saida)
    for saida in ('10:01:00', '10:11:00'):                   # sempre perto da plataforma P2B
        r += passagem('200', 'B1', 'P2B', saida)
    # Linha 300: sai às 12:01, aparece a 200 m às 12:02, passa de novo a 50 m às 12:03 e some.
    lat, lon = PONTOS['P3']
    r += [('300', 'C1', t, lat, lon) for t in range(11 * 3600 + 58 * 60, 12 * 3600 + 60 + 1, 20)]
    r += [('300', 'C1', 12 * 3600 + 120, lat + 200 * METRO_LAT, lon), ('300', 'C1', 12 * 3600 + 180, lat + 50 * METRO_LAT, lon),
          ('300', 'C1', 12 * 3600 + 240, lat + 400 * METRO_LAT, lon)]
    r += passagem('400', 'D1', 'P4', '09:00:00')
    for i, saida in enumerate(('14:00:00', '14:10:00', '14:12:00', '14:40:00', '14:50:00')):
        r += passagem('500', f'E{i}', 'P5', saida, antes=40)
    r += passagem('900', 'Z1', 'P9', '08:00:00')
    return r


def grava_xz(pasta, dia, nome, texto):
    with lzma.open(os.path.join(pasta, dia.strftime('%Y_%m_%d_') + nome + '.json.xz'), 'wt', encoding='utf-8') as f:
        f.write(texto)


def monta_dia(bruta):
    virgula = lambda v: f'{v:.6f}'.replace('.', ',')           # a URBS escreve a coordenada com vírgula
    grava_xz(bruta, DIA, 'linhas', json.dumps([{'COD': c, 'NOME': n, 'CATEGORIA_SERVICO': k} for c, n, k in LINHAS]))
    grava_xz(bruta, DIA, 'pontosLinha', json.dumps([{'NUM': p, 'LAT': virgula(la), 'LON': virgula(lo)} for p, (la, lo) in PONTOS.items()]))
    grava_xz(bruta, DIA, 'tabelaVeiculo', json.dumps([{'COD_LINHA': l, 'COD_PONTO': p, 'HORARIO': h, 'VEICULO': v} for l, p, h, v in TABELA]))
    # O arquivo de GPS de um dia vem com a data do dia seguinte, um registro por linha.
    reg = lambda l, v, t, la, lo: json.dumps({'COD_LINHA': l, 'VEIC': v, 'LAT': virgula(la), 'LON': virgula(lo),
                                              'DTHR': DIA.strftime('%d/%m/%Y ') + f'{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}'})
    grava_xz(bruta, DIA + datetime.timedelta(days=1), 'veiculos', '\n'.join(reg(*g) for g in gps()) + '\n')


def setUpModule():
    global TMP, SAIDA, onibus, REGISTRO
    TMP = tempfile.mkdtemp(prefix='teste-onibus-')
    bruta, SAIDA = os.path.join(TMP, 'bruto'), os.path.join(TMP, 'saida')
    os.makedirs(bruta); os.makedirs(SAIDA)
    monta_dia(bruta)
    shutil.copy(os.path.join(RAIZ, 'dados', 'mapa.json'), SAIDA)
    # Histórico que já existia: uma semana antiga, que tem de ficar, e a semana do teste com número velho, que tem de sair.
    velha = dict(tipo='rede', escopo='Toda a rede', dias=5, programadas=999, observadas=900, pct_observadas=90.1,
                 pct_no_horario=50.0, pct_atrasadas=30.0, pct_adiantadas=20.0)
    with open(os.path.join(SAIDA, 'onibus_semanas.json'), 'w', encoding='utf-8') as f:
        json.dump({'rows': [dict(velha, semana=SEMANA_ANTIGA), dict(velha, semana=SEMANA)], 'meta': []}, f)
    sys.path.insert(0, RAIZ)
    argv, sys.argv = sys.argv, ['onibus.py', bruta, SAIDA, DIA.isoformat()]
    REGISTRO = io.StringIO()
    try:
        with redirect_stderr(REGISTRO):
            onibus = importlib.import_module('onibus')       # o script calcula tudo ao ser carregado
    finally:
        sys.argv = argv


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def le(nome):
    with open(os.path.join(SAIDA, nome + '.json'), encoding='utf-8') as f:
        return json.load(f)


def linha(cod):
    return next(r for r in le('onibus_linhas')['rows'] if r['linha'] == cod)


class Pontualidade(unittest.TestCase):
    def confere(self, r, **esperado):
        for campo, valor in esperado.items():
            self.assertEqual(r[campo], valor, campo)

    def test_no_horario_atrasada_adiantada_e_sem_registro(self):
        self.confere(linha('100'), programadas=4, observadas=3, pct_observadas=75.0,
                     pct_no_horario=33.3, pct_atrasadas=33.3, pct_adiantadas=33.3, atraso_mediano_min=2.0)

    def test_partida_sem_veiculo_e_de_madrugada_ficam_fora(self):
        self.confere(linha('100'), programadas=4, sem_veiculo=1)

    def test_plataformas_vizinhas_contam_como_um_lugar(self):
        # Sem juntar P2A e P2B, a partida de P2A ficaria sem registro: o ônibus só aparece perto de P2B.
        self.confere(linha('200'), programadas=2, observadas=2, pct_no_horario=100.0)

    def test_volta_no_quarteirao_nao_segura_o_onibus_no_ponto(self):
        # A saída é a das 12:01 (1 min depois), não a segunda passagem das 12:03.
        self.confere(linha('300'), programadas=2, observadas=1, pct_no_horario=100.0, atraso_mediano_min=1.0)

    def test_linha_de_servico_fica_fora(self):
        self.assertNotIn('900', [r['linha'] for r in le('onibus_linhas')['rows']])
        fora = next(m['value'] for m in le('onibus_resumo')['meta'] if m['label'] == 'Fora da conta')
        self.assertTrue(fora.startswith('1 partidas sem veículo'), fora)
        self.assertIn('e 2 de linhas de serviço', fora)

    def test_rede_soma_todas_as_linhas(self):
        rede = next(r for r in le('onibus_resumo')['rows'] if r['escopo'] == 'Toda a rede')
        self.confere(rede, programadas=15, observadas=12, pct_observadas=80.0,
                     pct_no_horario=75.0, pct_atrasadas=8.3, pct_adiantadas=16.7)

    def test_linha_frequente_casa_cada_onibus_com_um_horario(self):
        # 14:00 e 14:10 no horário; o das 14:12 fica com a partida das 14:20 (8 min antes); a das 14:30 fica sem ônibus.
        self.confere(linha('500'), programadas=6, observadas=5, pct_no_horario=80.0, pct_adiantadas=20.0, pct_atrasadas=0.0)

    def test_nomes_e_categorias(self):
        self.confere(linha('100'), nome='Interbairros II (Horário)', categoria='Interbairros')
        self.confere(linha('200'), nome='Cabral / Hauer')
        self.confere(linha('400'), nome='Portão / CIC')


class BairroERegional(unittest.TestCase):
    def test_ponto_fora_de_curitiba_nao_entra_em_bairro(self):
        areas = le('onibus_areas')['rows']
        bairros = {r['area']: r for r in areas if r['tipo'] == 'bairro'}
        self.assertEqual(set(bairros), {'Centro', 'Portão'})
        self.assertEqual(bairros['Centro']['programadas'], 12)      # linhas 100, 200 e 500
        self.assertEqual(bairros['Portão']['programadas'], 2)       # linha 300
        self.assertEqual((bairros['Centro']['sem_veiculo'], bairros['Portão']['sem_veiculo']), (1, 0))   # a das 08:10 da linha 100
        self.assertEqual(sum(r['programadas'] for r in areas if r['tipo'] == 'regional'), 14)   # a rede tem 15

    def test_bairro_com_poucas_partidas_leva_o_aviso_de_amostra_pequena(self):
        self.assertTrue(all(r['amostra_pequena'] for r in le('onibus_areas')['rows']))


class Intervalo(unittest.TestCase):
    def test_espera_buraco_e_comboio(self):
        # Prometido: 10 em 10 min. Observado: intervalos de 10, 2, 28 e 10 min.
        r = next(r for r in le('onibus_intervalos')['rows'] if r['escopo'] == '500' and r['hora'] == 'dia')
        self.assertEqual(r['partidas'], 6)
        self.assertEqual(r['intervalo_prometido_min'], 10.0)
        self.assertEqual(r['espera_prometida_min'], 5.0)
        self.assertEqual(r['espera_observada_min'], 9.9)            # (10² + 2² + 28² + 10²) / (2 x 50)
        self.assertEqual(r['pct_buracos'], 25.0)
        self.assertEqual(r['pct_comboios'], 25.0)

    def test_linha_com_poucas_partidas_por_hora_nao_tem_intervalo(self):
        self.assertNotIn('100', {r['escopo'] for r in le('onibus_intervalos')['rows']})


class Historico(unittest.TestCase):
    def test_semana_refeita_e_semana_antiga_preservada(self):
        rede = {r['semana']: r for r in le('onibus_semanas')['rows'] if r['tipo'] == 'rede'}
        self.assertEqual(set(rede), {SEMANA_ANTIGA, SEMANA})
        self.assertEqual(rede[SEMANA_ANTIGA]['programadas'], 999)
        self.assertEqual((rede[SEMANA]['programadas'], rede[SEMANA]['dias'], rede[SEMANA]['pct_no_horario']), (15, 1, 75.0))

    def test_semana_guarda_as_partidas_sem_veiculo(self):
        # Programadas mais sem veículo dão o tamanho da tabela, usado para marcar a semana em que ela muda.
        rede = next(r for r in le('onibus_semanas')['rows'] if r['tipo'] == 'rede' and r['semana'] == SEMANA)
        self.assertEqual(rede['sem_veiculo'], 1)

    def test_linha_com_poucas_partidas_na_semana_fica_fora(self):
        self.assertEqual(le('onibus_semanas_linhas')['rows'], [])


class Casamento(unittest.TestCase):
    def test_um_para_um_sem_cruzar(self):
        self.assertEqual(onibus.casa([600, 1200], [660, 1260]), [660, 1260])

    def test_fora_da_janela_nao_casa(self):
        # Mais de 10 min antes ou mais de 30 min depois não é a mesma partida.
        self.assertEqual(onibus.casa([3600], [3600 - 11 * 60]), [None])
        self.assertEqual(onibus.casa([3600], [3600 + 31 * 60]), [None])
        self.assertEqual(onibus.casa([3600], [3600 + 29 * 60]), [3600 + 29 * 60])
        self.assertEqual(onibus.casa([3600], [3600 - 10 * 60]), [3600 - 10 * 60])

    def test_onibus_a_mais_e_onibus_a_menos(self):
        self.assertEqual(onibus.casa([600], [540, 610, 900]), [610])
        self.assertEqual(onibus.casa([600, 1200, 1800], [1210]), [None, 1210, None])
        self.assertEqual(onibus.casa([600], []), [None])


class Nomes(unittest.TestCase):
    def test_caixa_de_leitura(self):
        for bruto, pronto in (('INTERBAIRROS III', 'Interbairros III'), ('INTER 2 ( ANTI-HORÁRIO)', 'Inter 2 (Anti-Horário)'),
                              ('JD. DA ORDEM', 'Jd. da Ordem'), ('NSA.SRA.DE NAZARÉ', 'Nsa. Sra. de Nazaré'),
                              ('PIRATINI / BR-476', 'Piratini / BR-476'), ('CIRCULAR SUL  (HORÁRIO)', 'Circular Sul (Horário)'),
                              ('REFORÇO CIC / AV. J.K.', 'Reforço CIC / Av. J.K.'), ('V. VELHA/BURITI', 'V. Velha / Buriti')):
            self.assertEqual(onibus.nome_linha(bruto), pronto)

    def test_aplicar_duas_vezes_nao_muda(self):
        for nome in ('Interbairros II (Horário)', 'Portão / CIC', 'Jd. da Ordem', 'Osternack / S. Cercado L.D.'):
            self.assertEqual(onibus.nome_linha(nome), nome)


if __name__ == '__main__':
    unittest.main()
