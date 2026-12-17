import tempfile
import unittest
from unittest import mock

from scripts.video.observa import exemplo, painel, precos, sessoes
from scripts.video.observa import test_cota, test_dono, test_linhas, test_painel, test_precos, test_resumo, test_sessoes


def painel_de(linhas_da_parte_1, linhas_da_parte_2=None):
    with tempfile.TemporaryDirectory() as raiz:
        serie = exemplo.gravar_parte(raiz, 1, linhas_da_parte_1)
        if linhas_da_parte_2:
            exemplo.gravar_parte(raiz, 2, linhas_da_parte_2)
        return painel.gerar(serie, None, exemplo.CONFIG, "g")


def sem_o_campo(linha, campo):
    return {c: v for c, v in linha.items() if c != campo}


class RegistroDeExemplo(unittest.TestCase):
    def test_o_painel_do_registro_de_exemplo_sai(self):
        with tempfile.TemporaryDirectory() as raiz:
            html = painel.gerar(exemplo.raiz_de_exemplo(raiz), None, exemplo.CONFIG, "g")
        self.assertIn("Parte 2", html)


class MutantesDosDados(unittest.TestCase):
    def reprovado(self, *linhas):
        with self.assertRaises(painel.ErroDoPainel) as achado:
            painel_de(list(linhas))
        return " ".join(achado.exception.motivos)

    def test_mutante_etapa_sem_custo(self):
        self.assertIn("sem custo", self.reprovado(sem_o_campo(exemplo.sessao(1, "edicao"), "custo_usd")))

    def test_mutante_sessao_sem_parte(self):
        self.assertIn("parte", self.reprovado(sem_o_campo(exemplo.sessao(1), "parte")))

    def test_mutante_sessao_sem_etapa(self):
        self.assertIn("sessão sem etapa", self.reprovado(sem_o_campo(exemplo.sessao(1), "etapa")))

    def test_mutante_custo_em_texto(self):
        self.assertIn("custo_usd", self.reprovado(exemplo.sessao(1, custo_usd="2,00")))

    def test_mutante_sessao_na_pasta_da_outra_parte(self):
        with tempfile.TemporaryDirectory() as raiz:
            serie = exemplo.gravar_parte(raiz, 1, [exemplo.sessao(2)])
            with self.assertRaises(painel.ErroDoPainel):
                painel.gerar(serie, None, exemplo.CONFIG, "g")

    def test_mutante_sessao_sem_tokens(self):
        self.assertIn("tokens", self.reprovado(sem_o_campo(exemplo.sessao(1), "tokens")))

    def test_mutante_etapa_inventada(self):
        self.assertIn("etapa", self.reprovado(exemplo.sessao(1, "fantasia")))

    def test_preco_desconhecido_declarado_nao_reprova_e_nao_vira_zero(self):
        linha = sem_o_campo(sem_o_campo(exemplo.sessao(1, preco="desconhecido"), "custo_usd"), "custo_brl")
        self.assertIn("Parte 1", painel_de([linha]))


class MutantesDoCodigo(unittest.TestCase):
    def mata(self, alvo, mutante, *classes):
        resultado = unittest.TestResult()
        with mock.patch(alvo, mutante):
            for classe in classes:
                unittest.defaultTestLoader.loadTestsFromTestCase(classe).run(resultado)
        self.assertGreater(len(resultado.failures) + len(resultado.errors), 0, f"o mutante de {alvo} sobreviveu")

    def todas(self, modulo):
        return [getattr(modulo, n) for n in dir(modulo) if isinstance(getattr(modulo, n), type) and issubclass(getattr(modulo, n), unittest.TestCase)]

    def test_mutante_preco_do_opus_trocado_no_json(self):
        original = precos.carregar

        def com_opus_a_seis():
            tabela = original()
            return {**tabela, "modelos": {**tabela["modelos"], "claude-opus-5-5": {"entrada": 6.0, "saida": 25.0}}}
        self.mata("scripts.video.observa.precos.carregar", com_opus_a_seis, test_precos.Custo)

    def test_mutante_rotulo_da_cota_sem_est(self):
        original = painel.painel_html.pagina
        self.mata("scripts.video.observa.painel.painel_html.pagina", lambda *a: original(*a).replace("%, est.)", "%)").replace("Cota 7 dias (est.)", "Cota 7 dias"), test_painel.Pagina)

    def test_mutante_sessao_sem_o_teste_de_etapa(self):
        self.mata("scripts.video.observa.resumo.problemas_da_sessao", lambda linha: [], MutantesDosDados)

    def test_mutante_cambio_ignorado(self):
        def sem_cambio(tabela, modelo, tokens):
            return {"usd": 1.0, "brl": 1.0, "preco": "lista"}
        self.mata("scripts.video.observa.precos.custo", sem_cambio, *self.todas(test_precos), *self.todas(test_sessoes))

    def test_mutante_modelo_desconhecido_com_preco_inventado(self):
        original = precos.preco_do_modelo
        self.mata("scripts.video.observa.precos.preco_do_modelo", lambda t, m: original(t, m) or {"entrada": 1.0, "saida": 1.0}, *self.todas(test_precos))

    def test_mutante_cota_reparte_por_igual(self):
        def por_igual(sessoes_, todas, janela):
            return {id(s): round(janela["usado"] / len(sessoes_), 3) for s in sessoes_} if janela else {}
        self.mata("scripts.video.observa.cota.repartir", por_igual, *self.todas(test_cota))

    def test_mutante_cota_conta_outro_provedor(self):
        self.mata("scripts.video.observa.cota.na_janela", lambda s, j: True, *self.todas(test_cota))

    def test_mutante_dono_sem_cauda(self):
        self.mata("scripts.video.observa.dono.CAUDA_S", 0, *self.todas(test_dono))

    def test_mutante_dono_sem_corte_de_pausa(self):
        self.mata("scripts.video.observa.dono.LACUNA_S", 10 ** 9, *self.todas(test_dono))

    def test_mutante_dono_conta_o_agente(self):
        self.mata("scripts.video.observa.dono.DONO", "agente", *self.todas(test_dono), *self.todas(test_resumo))

    def test_mutante_variacao_com_sinal_trocado(self):
        self.mata("scripts.video.observa.resumo.variacao", lambda a, b: None if b in (None, 0) or a is None else round((b - a) / b * 100, 1), *self.todas(test_resumo))

    def test_mutante_comentario_da_ia_conta_como_do_dono(self):
        self.mata("scripts.video.registro.simplificar", lambda t: "dono", *self.todas(test_resumo))

    def test_mutante_sessao_repetida_conta_duas_vezes(self):
        self.mata("scripts.video.observa.sessoes.metricas_por_sessao", lambda estado: sessoes.ler_jsonl(estado + "/metricas.jsonl"), *self.todas(test_sessoes))

    def test_mutante_painel_aceita_registro_com_problema(self):
        self.mata("scripts.video.observa.resumo.problemas", lambda partes: [], *self.todas(test_painel), MutantesDosDados)

    def test_mutante_linha_sem_custo_do_preco_desconhecido(self):
        original = test_linhas.linhas.linha_de
        self.mata("scripts.video.observa.linhas.linha_de", lambda s, serie, c: {**original(s, serie, c), "custo_usd": 0.0}, *self.todas(test_linhas))


if __name__ == "__main__":
    unittest.main()
