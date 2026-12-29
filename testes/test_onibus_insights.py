# Testes das regras do onibus_insights.py: cada teste monta arquivos pequenos numa pasta temporária,
# roda o script nela e confere quais pontos de atenção saíram. Os limites vêm do alto do script.
import json, os, subprocess, sys, tempfile, unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REDE = 'Toda a rede'


def medida(**mais):
    """Uma linha de medição folgada em tudo: não dispara nenhuma regra de deficiência."""
    base = dict(programadas=1000, observadas=980, pct_observadas=98.0, pct_no_horario=80.0, pct_atrasadas=10.0,
                pct_adiantadas=8.0, atraso_mediano_min=1.0, atraso_p90_min=6.0, sem_veiculo=0)
    base.update(mais)
    return base


def linha(codigo, **mais):
    return medida(**dict(dict(linha=codigo, nome='Linha ' + codigo, categoria='Convencional'), **mais))


def area(nome, tipo='bairro', regional='Regional Matriz', **mais):
    return medida(area=nome, tipo=tipo, regional=nome if tipo == 'regional' else regional, pontos=12, linhas=5, **mais)


def hora(escopo, h, pct, observadas=100):
    return dict(escopo=escopo, hora=h, observadas=observadas, pct_no_horario=pct, pct_atrasadas=100 - pct - 5, pct_adiantadas=5.0)


def intervalo(escopo, **mais):
    base = dict(escopo=escopo, hora='dia', nome='Linha ' + escopo, partidas=500, intervalo_prometido_min=8.0, intervalo_observado_min=8.2,
                espera_prometida_min=4.0, espera_observada_min=4.5, espera_a_mais_min=0.5, pct_buracos=2.0, pct_comboios=3.0)
    base.update(mais)
    return base


def semanas(escopo, pcts, tipo='linha', **mais):
    """Uma semana cheia por valor de pcts, a partir de 26/10/2026 (segunda)."""
    inicio = ['2026-10-26', '2026-11-02', '2026-11-09', '2026-11-16', '2026-11-23', '2026-11-30', '2026-12-07']
    return [dict(semana=inicio[k], escopo=escopo, tipo=tipo, dias=5, programadas=1000, pct_no_horario=p, sem_veiculo=0, **mais)
            for k, p in enumerate(pcts)]


def queixa(nome, quadro, tipo='bairro', **mais):
    base = dict(area=nome, tipo=tipo, quadro=quadro, horario=40, horario_por_10_mil=12.5, pct_no_horario=70.0,
                amostra_pequena=False, correlacao_bairros=-0.2)
    base.update(mais)
    return base


def roda(**arquivos):
    """Grava os arquivos (sem o prefixo onibus_), roda o script e devolve {escopo: [pontos de atenção na ordem]}."""
    cheio = dict(resumo=[medida(escopo=REDE, tipo='rede')], linhas=[], horas=[], dias=[], areas=[], linhas_area=[], intervalos=[])
    cheio.update(arquivos)
    with tempfile.TemporaryDirectory() as pasta:
        for nome, rows in cheio.items():
            if rows is not None:
                with open(os.path.join(pasta, f'onibus_{nome}.json'), 'w', encoding='utf-8') as f:
                    json.dump({'rows': rows}, f)
        r = subprocess.run([sys.executable, os.path.join(RAIZ, 'onibus_insights.py'), pasta], capture_output=True, text=True)
        if r.returncode:
            raise AssertionError('onibus_insights.py falhou:\n' + r.stderr)
        with open(os.path.join(pasta, 'onibus_insights.json'), encoding='utf-8') as f:
            rows = json.load(f)['rows']
    saida = {}
    for x in rows:
        saida.setdefault(x['escopo'], []).append(x)
    return saida


def titulos(saida, escopo):
    return [x['titulo'] for x in saida.get(escopo, [])]


def texto(saida, escopo, titulo):
    return next(x['texto'] for x in saida[escopo] if x['titulo'] == titulo)


class PoucosDados(unittest.TestCase):
    def test_so_o_resumo_da_rede_nao_quebra(self):
        self.assertEqual(roda(), {})

    def test_sem_historico_e_sem_156_nao_quebra(self):
        s = roda(linhas=[linha('100', pct_no_horario=60.0)], semanas=None, semanas_linhas=None, reclamacoes=None)
        self.assertEqual(titulos(s, '100'), ['Menos pontual que a rede'])

    def test_uma_regional_ou_um_tipo_so_nao_vira_comparacao(self):
        s = roda(resumo=[medida(escopo=REDE, tipo='rede'), medida(escopo='Expresso', tipo='categoria', programadas=9000)],
                 areas=[area('Regional Matriz', 'regional')])
        self.assertEqual(titulos(s, REDE), [])

    def test_reclamacoes_sem_a_linha_da_cidade_nao_quebra(self):
        s = roda(areas=[area('Batel')], reclamacoes=[queixa('Batel', 'Pouco pontual e reclama')])
        self.assertEqual(titulos(s, 'Batel'), [])


class Rede(unittest.TestCase):
    def test_pior_hora_regional_e_tipo_de_linha(self):
        s = roda(resumo=[medida(escopo=REDE, tipo='rede'), medida(escopo='Expresso', tipo='categoria', programadas=9000, pct_no_horario=70.0),
                         medida(escopo='Alimentador', tipo='categoria', programadas=9000, pct_no_horario=85.0),
                         medida(escopo='Turismo', tipo='categoria', programadas=4999, pct_no_horario=10.0)],     # pequena demais: fica de fora
                 horas=[hora(REDE, 6, 90.0), hora(REDE, 18, 61.5), hora('100', 7, 5.0)],
                 areas=[area('Regional Matriz', 'regional', pct_no_horario=83.0), area('Regional Boa Vista', 'regional', pct_no_horario=74.0)])
        self.assertEqual(titulos(s, REDE), ['Pior hora: das 18h às 19h', 'Regional menos pontual: Boa Vista', 'Tipo de linha menos pontual: Expresso'])
        self.assertIn('Só 61,5% das partidas', texto(s, REDE, 'Pior hora: das 18h às 19h'))
        self.assertIn('contra 90,0% às 6h', texto(s, REDE, 'Pior hora: das 18h às 19h'))
        self.assertIn('85,0% das linhas do tipo Alimentador', texto(s, REDE, 'Tipo de linha menos pontual: Expresso'))

    def test_listas_de_linhas_contam_so_as_que_passam_do_limite(self):
        s = roda(linhas=[linha('101', pct_atrasadas=25.0), linha('102', pct_atrasadas=24.9), linha('103', pct_atrasadas=40.0, programadas=199),
                         linha('201', pct_observadas=80.0), linha('202', pct_observadas=80.1),
                         linha('301', pct_adiantadas=20.0), linha('302', pct_adiantadas=30.0, categoria='Expresso'),
                         linha('401', pct_no_horario=95.0, pct_observadas=95.0), linha('402', pct_no_horario=95.0, pct_observadas=94.9)])
        self.assertEqual(titulos(s, REDE), ['1 linhas com atraso frequente', '1 linhas com muitas partidas sem registro',
                                            '1 linhas saem adiantadas com frequência', '1 linhas mostram que dá para cumprir a tabela'])
        self.assertIn('Linha 101 (101): 25,0%', texto(s, REDE, '1 linhas com atraso frequente'))
        self.assertIn('Linha 201 (201): 20,0%', texto(s, REDE, '1 linhas com muitas partidas sem registro'))

    def test_linhas_frequentes_citam_as_piores_com_pelo_menos_100_partidas(self):
        s = roda(intervalos=[intervalo(REDE, espera_observada_min=5.3, espera_prometida_min=3.9, pct_buracos=7.5),
                             intervalo('203', espera_a_mais_min=2.4), intervalo('303', espera_a_mais_min=1.4),
                             intervalo('503', espera_a_mais_min=9.0, partidas=99),
                             dict(intervalo('203'), hora=7, espera_a_mais_min=30.0)])       # hora avulsa não é o resumo do dia
        t = texto(s, REDE, 'Linhas frequentes: espera maior que a prometida')
        self.assertIn('espera em média 5,3 minutos, contra 3,9 prometidos', t)
        self.assertTrue(t.endswith('As piores: Linha 203 (203): 2,4 min a mais.'), t)

    def test_156_na_rede_cita_os_bairros_calados(self):
        s = roda(reclamacoes=[queixa(REDE, '', tipo='cidade', horario=1234, correlacao_bairros=-0.45),
                              queixa('Caximba', 'Pouco pontual e quase não reclama', pct_no_horario=61.0),
                              queixa('Ganchinho', 'Pouco pontual e quase não reclama', pct_no_horario=50.0, amostra_pequena=True),
                              queixa('Batel', 'Pouco pontual e reclama')])
        x = s[REDE][0]
        self.assertEqual(x['classe'], 'Oportunidade')
        self.assertIn('1.234 registros', x['texto'])
        self.assertIn('é moderada: onde o ônibus é menos pontual, reclama-se mais', x['texto'])
        self.assertIn('Pouco pontuais e com poucos registros: Caximba (61,0% no horário).', x['texto'])
        self.assertNotIn('Ganchinho', x['texto'])


class Linha(unittest.TestCase):
    def test_linha_pequena_nao_ganha_pontos(self):
        s = roda(linhas=[linha('100', programadas=199, pct_no_horario=20.0)])
        self.assertEqual(s, {})

    def test_limites_de_cada_regra(self):
        casos = [(dict(pct_no_horario=70.0), ['Menos pontual que a rede']), (dict(pct_no_horario=70.1), []),
                 (dict(pct_atrasadas=20.0), ['Atraso frequente']), (dict(pct_atrasadas=19.9), []),
                 (dict(atraso_p90_min=10.0), ['Atrasos longos']), (dict(atraso_p90_min=9.9), []),
                 (dict(pct_adiantadas=20.0), ['Sai adiantada com frequência']), (dict(pct_adiantadas=19.9), []),
                 (dict(pct_observadas=85.0), ['Muitas partidas sem registro']), (dict(pct_observadas=85.1), [])]
        for mais, esperado in casos:
            with self.subTest(mais):
                self.assertEqual(titulos(roda(linhas=[linha('100', **mais)]), '100'), esperado)

    def test_texto_compara_com_a_rede(self):
        s = roda(linhas=[linha('100', pct_no_horario=65.5, pct_observadas=70.0, programadas=2345)])
        self.assertEqual(texto(s, '100', 'Menos pontual que a rede'), '65,5% das partidas no horário, 14,5 pontos abaixo da rede (80,0%).')
        self.assertIn('30,0% das 2.345 partidas programadas', texto(s, '100', 'Muitas partidas sem registro'))
        self.assertTrue(texto(s, '100', 'Muitas partidas sem registro').endswith('Na rede, 2,0%.'))

    def test_hora_critica_pede_15_pontos_e_20_partidas(self):
        t = 'Hora crítica: das 17h às 18h'
        self.assertEqual(titulos(roda(linhas=[linha('100')], horas=[hora('100', 17, 65.0, 20), hora('100', 9, 90.0)]), '100'), [t])
        self.assertEqual(titulos(roda(linhas=[linha('100')], horas=[hora('100', 17, 65.1, 20)]), '100'), [])
        self.assertEqual(titulos(roda(linhas=[linha('100')], horas=[hora('100', 17, 10.0, 19)]), '100'), [])

    def test_linha_de_referencia_so_sem_nenhum_outro_ponto(self):
        boa = dict(pct_no_horario=90.0, pct_observadas=95.0)
        self.assertEqual(titulos(roda(linhas=[linha('100', **boa)]), '100'), ['Linha de referência'])
        self.assertEqual(titulos(roda(linhas=[linha('100', pct_no_horario=89.9, pct_observadas=95.0)]), '100'), [])
        self.assertEqual(titulos(roda(linhas=[linha('100', atraso_p90_min=12.0, **boa)]), '100'), ['Atrasos longos'])

    def test_intervalo_espera_buracos_e_comboios(self):
        ruim = intervalo('100', espera_a_mais_min=1.5, pct_buracos=10.0, pct_comboios=15.0, espera_observada_min=5.5)
        s = roda(linhas=[linha('100')], intervalos=[ruim])
        self.assertEqual(titulos(s, '100'), ['Espera maior que a prometida', 'Buracos entre um ônibus e outro', 'Ônibus andando em comboio'])
        self.assertIn('espera em média 5,5 minutos; pela tabela seriam 4,0', texto(s, '100', 'Espera maior que a prometida'))
        quase = intervalo('100', espera_a_mais_min=1.4, pct_buracos=9.9, pct_comboios=14.9)
        self.assertEqual(titulos(roda(linhas=[linha('100')], intervalos=[quase]), '100'), [])
        self.assertEqual(titulos(roda(linhas=[linha('100')], intervalos=[dict(ruim, partidas=99)]), '100'), [])

    def test_nota_da_partida_adiantada_muda_na_linha_frequente(self):
        t = 'Sai adiantada com frequência'
        comum = texto(roda(linhas=[linha('100', pct_adiantadas=30.0)]), '100', t)
        self.assertTrue(comum.endswith('Quem chega na hora perde o ônibus.'), comum)
        for s in (roda(linhas=[linha('100', pct_adiantadas=30.0)], intervalos=[intervalo('100')]),
                  roda(linhas=[linha('100', pct_adiantadas=30.0, categoria='Ligeirão')])):
            self.assertTrue(texto(s, '100', t).endswith('veja o intervalo.'))

    def test_no_maximo_seis_pontos_numerados_em_ordem(self):
        tudo = linha('100', pct_no_horario=40.0, pct_atrasadas=35.0, pct_adiantadas=25.0, atraso_p90_min=20.0, pct_observadas=60.0)
        s = roda(linhas=[tudo], horas=[hora('100', 17, 10.0)],
                 intervalos=[intervalo('100', espera_a_mais_min=3.0, pct_buracos=20.0, pct_comboios=30.0)])
        self.assertEqual([x['ordem'] for x in s['100']], [1, 2, 3, 4, 5, 6])
        self.assertEqual(titulos(s, '100')[:3], ['Menos pontual que a rede', 'Atraso frequente', 'Atrasos longos'])
        self.assertTrue(all(x['classe'] in ('Deficiência', 'Oportunidade') for x in s['100']))


class Tendencia(unittest.TestCase):
    PIOROU, MELHOROU = 'Piorou nas últimas semanas', 'Melhorou nas últimas semanas'

    def da_linha(self, sem):
        return roda(linhas=[linha('100')], semanas_linhas=sem, semanas=[])

    def test_compara_a_ultima_semana_com_a_media_das_anteriores(self):
        s = self.da_linha(semanas('100', [80, 82, 78, 80, 72]))
        self.assertEqual(titulos(s, '100'), [self.PIOROU])
        t = texto(s, '100', self.PIOROU)
        self.assertEqual(t, 'Na semana de 23/11, 72,0% das partidas saíram no horário; nas 4 semanas cheias anteriores, '
                            'a média foi de 80,0%. São 8,0 pontos a menos.')
        s = self.da_linha(semanas('100', [80, 80, 80, 80, 88]))
        self.assertEqual((titulos(s, '100'), s['100'][0]['classe']), ([self.MELHOROU], 'Oportunidade'))

    def test_diferenca_pequena_ou_poucas_semanas_nao_contam(self):
        self.assertEqual(titulos(self.da_linha(semanas('100', [80, 80, 80, 80, 72.1])), '100'), [])
        self.assertEqual(titulos(self.da_linha(semanas('100', [80, 80, 80, 60])), '100'), [])

    def test_semana_incompleta_fica_de_fora(self):
        sem = semanas('100', [80, 80, 80, 80, 80, 60])
        sem[-1]['dias'] = 3                       # a mais recente não é cheia: vale a anterior, que não mudou
        self.assertEqual(titulos(self.da_linha(sem), '100'), [])
        sem = semanas('100', [80, 80, 80, 80, 60])
        sem[0]['dias'] = 3                        # sobram só 3 anteriores
        self.assertEqual(titulos(self.da_linha(sem), '100'), [])

    def test_ultima_semana_com_poucas_partidas_nao_conta(self):
        sem = semanas('100', [80, 80, 80, 80, 60])
        sem[-1]['programadas'] = 299
        self.assertEqual(titulos(self.da_linha(sem), '100'), [])

    def test_na_rede_bastam_3_pontos(self):
        s = roda(semanas=semanas(REDE, [80, 80, 80, 80, 77], tipo='rede'), semanas_linhas=[])
        self.assertEqual(titulos(s, REDE), [self.PIOROU])
        s = roda(semanas=semanas(REDE, [80, 80, 80, 80, 77.1], tipo='rede'), semanas_linhas=[])
        self.assertEqual(titulos(s, REDE), [])

    def test_aviso_de_troca_de_tabela(self):
        sem = semanas('100', [80, 80, 80, 80, 60])
        sem[-1]['programadas'] = 880              # de 200 para 176 partidas por dia: 12% a menos
        t = texto(self.da_linha(sem), '100', self.PIOROU)
        self.assertTrue(t.endswith(' Atenção: a tabela de horários mudou na semana de 23/11 (de 200 para 176 partidas por dia); '
                                   'parte da diferença pode vir da tabela, não da operação.'), t)
        sem[-1]['programadas'] = 905              # 9,5%: não é troca
        self.assertNotIn('Atenção', texto(self.da_linha(sem), '100', self.PIOROU))

    def test_partida_sem_veiculo_nao_vira_troca_e_gera_aviso_proprio(self):
        sem = semanas('100', [80, 80, 80, 80, 60])
        sem[2].update(programadas=800, sem_veiculo=200)      # mesma tabela, 20% sem veículo
        t = texto(self.da_linha(sem), '100', self.PIOROU)
        self.assertNotIn('a tabela de horários mudou', t)
        self.assertIn('Atenção: na semana de 09/11, 20,0% das partidas estavam sem veículo', t)
        sem[2].update(programadas=801, sem_veiculo=199)
        self.assertNotIn('Atenção', texto(self.da_linha(sem), '100', self.PIOROU))

    def test_historico_antigo_sem_o_campo_sem_veiculo_nao_gera_aviso(self):
        sem = semanas('100', [80, 80, 80, 80, 60])
        for r in sem:
            del r['sem_veiculo']
        sem[-1]['programadas'] = 500
        self.assertNotIn('Atenção', texto(self.da_linha(sem), '100', self.PIOROU))


class Area(unittest.TestCase):
    def test_bairro_pequeno_nao_ganha_pontos_e_regional_sempre_entra(self):
        s = roda(areas=[area('Batel', programadas=199, pct_no_horario=20.0), area('Regional Matriz', 'regional', programadas=150, pct_no_horario=20.0)])
        self.assertEqual(list(s), ['Regional Matriz'])

    def test_limites_de_cada_regra(self):
        casos = [(dict(pct_no_horario=75.0), ['Menos pontual que a rede']), (dict(pct_no_horario=75.1), []),
                 (dict(pct_atrasadas=15.0), ['Mais atrasos que a rede']), (dict(pct_atrasadas=14.9), []),
                 (dict(pct_adiantadas=13.0), ['Mais partidas adiantadas que a rede']), (dict(pct_adiantadas=12.9), []),
                 (dict(pct_observadas=90.0), ['Muitas partidas sem registro']), (dict(pct_observadas=90.1), []),
                 (dict(pct_no_horario=85.0, pct_observadas=95.0), ['Mais pontual que a rede']),
                 (dict(pct_no_horario=85.0, pct_observadas=94.9), []), (dict(pct_no_horario=84.9), [])]
        for mais, esperado in casos:
            with self.subTest(mais):
                self.assertEqual(titulos(roda(areas=[area('Batel', **mais)]), 'Batel'), esperado)

    def test_texto_fala_do_bairro_ou_da_regional(self):
        s = roda(areas=[area('Batel', pct_no_horario=70.0), area('Regional Matriz', 'regional', pct_no_horario=70.0)])
        self.assertIn('pontos do bairro estão no horário, 10,0 pontos abaixo', texto(s, 'Batel', 'Menos pontual que a rede'))
        self.assertIn('pontos da regional estão no horário', texto(s, 'Regional Matriz', 'Menos pontual que a rede'))

    def test_os_tres_quadros_do_156(self):
        cidade = queixa(REDE, '', tipo='cidade', horario_por_10_mil=9.9)
        casos = [('Pouco pontual e reclama', 'Deficiência', 'GPS e 156 apontam o mesmo problema'),
                 ('Pouco pontual e quase não reclama', 'Oportunidade', 'Pouco pontual, mas quase sem reclamação no 156'),
                 ('Pontual e reclama', 'Oportunidade', 'Pontual no GPS, mas com muita reclamação no 156')]
        for quadro, classe, titulo in casos:
            with self.subTest(quadro):
                s = roda(areas=[area('Batel')], reclamacoes=[cidade, queixa('Batel', quadro)])
                self.assertEqual([(x['classe'], x['titulo']) for x in s['Batel']], [(classe, titulo)])
                self.assertIn('40 registros de ônibus atrasado ou adiantado no 156 no ano, 12,5 por 10 mil moradores; na cidade, 9,9.', s['Batel'][0]['texto'])
        s = roda(areas=[area('Batel')], reclamacoes=[cidade, queixa('Batel', '')])
        self.assertEqual(titulos(s, 'Batel'), [])

    def test_bairro_menos_pontual_da_regional(self):
        regional = area('Regional Matriz', 'regional')
        s = roda(areas=[regional, area('Batel', pct_no_horario=75.0), area('Centro', pct_no_horario=82.0),
                        area('Portão', regional='Regional Portão', pct_no_horario=10.0),
                        area('Rebouças', programadas=199, pct_no_horario=5.0)])
        self.assertEqual(titulos(s, 'Regional Matriz'), ['Bairro menos pontual da regional: Batel'])
        s = roda(areas=[regional, area('Batel', pct_no_horario=75.1), area('Centro', pct_no_horario=82.0)])
        self.assertEqual(titulos(s, 'Regional Matriz'), [])
        s = roda(areas=[regional, area('Batel', pct_no_horario=60.0, pct_atrasadas=10.0)])        # um bairro só não é comparação
        self.assertEqual(titulos(s, 'Regional Matriz'), [])

    def test_linha_menos_pontual_do_bairro(self):
        la = lambda codigo, **mais: dict(linha(codigo, **mais), area='Batel')
        s = roda(areas=[area('Batel')], linhas_area=[la('100', pct_no_horario=65.0, programadas=100), la('200', pct_no_horario=20.0, programadas=99),
                                                     dict(la('300', pct_no_horario=1.0), area='Centro')])
        self.assertEqual(titulos(s, 'Batel'), ['Linha menos pontual aqui: Linha 100 (100)'])
        self.assertIn('Só 65,0% das 100 partidas dela que saem de pontos do bairro', s['Batel'][0]['texto'])
        s = roda(areas=[area('Batel')], linhas_area=[la('100', pct_no_horario=65.1)])
        self.assertEqual(titulos(s, 'Batel'), [])

    def test_hora_critica_pede_10_pontos_e_50_partidas(self):
        t = 'Hora crítica: das 7h às 8h'
        self.assertEqual(titulos(roda(areas=[area('Batel')], horas=[hora('Batel', 7, 70.0, 50)]), 'Batel'), [t])
        self.assertEqual(titulos(roda(areas=[area('Batel')], horas=[hora('Batel', 7, 70.1, 50)]), 'Batel'), [])
        self.assertEqual(titulos(roda(areas=[area('Batel')], horas=[hora('Batel', 7, 10.0, 49)]), 'Batel'), [])

    def test_tendencia_do_bairro(self):
        s = roda(areas=[area('Batel')], semanas=semanas('Batel', [80, 80, 80, 80, 70], tipo='bairro'), semanas_linhas=[])
        self.assertEqual(titulos(s, 'Batel'), ['Piorou nas últimas semanas'])


class DadosPublicados(unittest.TestCase):
    def test_rodar_de_novo_nos_dados_do_site_da_o_mesmo_arquivo(self):
        import shutil
        origem = os.path.join(RAIZ, 'dados')
        with tempfile.TemporaryDirectory() as pasta:
            for f in os.listdir(origem):
                if f.startswith('onibus_') and f.endswith('.json'):
                    shutil.copy(os.path.join(origem, f), pasta)
            r = subprocess.run([sys.executable, os.path.join(RAIZ, 'onibus_insights.py'), pasta], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(pasta, 'onibus_insights.json'), encoding='utf-8') as f:
                novo = f.read()
        with open(os.path.join(origem, 'onibus_insights.json'), encoding='utf-8') as f:
            self.assertEqual(novo, f.read())


if __name__ == '__main__':
    unittest.main()
