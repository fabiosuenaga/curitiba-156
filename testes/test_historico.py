# Testes das contas do historico.py: a comparação entre o histórico guardado e o refeito, e a junção dos dois.
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import historico


def linha(semana, escopo, pct, **mais):
    return dict(semana=semana, tipo='linha', escopo=escopo, dias=5, programadas=100, pct_no_horario=pct, **mais)


class Comparacao(unittest.TestCase):
    velhas = [linha('2026-11-23', '020', 50.3), linha('2026-11-30', '020', 79.8), linha('2026-11-30', '203', 77.3), linha('2026-11-30', '999', 60.0)]

    def test_conta_iguais_mudadas_novas_e_sumidas(self):
        novas = [linha('2026-11-30', '020', 79.8), linha('2026-11-30', '203', 70.0), linha('2026-11-30', '500', 90.0)]
        c = historico.compara(self.velhas, novas)
        self.assertEqual((c['iguais'], c['mudadas'], c['novas'], c['sumidas']), (1, 1, 1, 1))
        self.assertEqual(c['maior'], (('2026-11-30', 'linha', '203'), 77.3, 70.0))

    def test_semana_que_nao_foi_refeita_nao_entra_na_conta(self):
        c = historico.compara(self.velhas, [linha('2026-11-30', '020', 79.8)])
        self.assertEqual((c['iguais'], c['sumidas']), (1, 2))       # a semana de 23/11 não aparece

    def test_campo_novo_nao_conta_como_mudanca(self):
        c = historico.compara(self.velhas, [linha(r['semana'], r['escopo'], r['pct_no_horario'], sem_veiculo=7) for r in self.velhas])
        self.assertEqual((c['iguais'], c['mudadas'], c['maior']), (4, 0, None))

    def test_juntar_troca_as_refeitas_e_guarda_as_outras(self):
        novas = [linha('2026-11-30', '020', 81.0)]
        rows = historico.junta(self.velhas, novas)
        self.assertEqual([(r['semana'], r['escopo'], r['pct_no_horario']) for r in rows], [('2026-11-23', '020', 50.3), ('2026-11-30', '020', 81.0)])


if __name__ == '__main__':
    unittest.main()
