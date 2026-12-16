import json
import os
import tempfile
import unittest

from scripts.video import registro

TOMADA = {
    "quando": "2026-12-12T20:31:07-03:00", "serie": "software-factory", "parte": 2, "cena": 2,
    "etapa": "gravacao", "tipo": "tomada", "quem": "dono",
    "arquivo": "sf-v3 2026-12-12 20-30-11.mp4", "inicio_s": 4.2, "fim_s": 51.8,
    "tomada": 2, "intencao": "conversacional", "variante": "cena-inteira",
    "medidas": {"ppm": 152, "recomecos": 1, "clareza_pct": 4.1, "pausas_05": 3,
                "tom_hz": 128, "tom_faixa_st": 6.4, "enfase_pct": 60,
                "termos": {"callers": "colors"}},
    "prosodia": {"verde": 4, "amarela": 1, "vermelha": 1},
    "checagem": {"ancora": True, "camera": True, "tela": True, "som_do_treino": False},
    "ferramenta": "video 0.1.0",
}


def com(**mudancas):
    return {**TOMADA, **mudancas}


class ValidarLinha(unittest.TestCase):
    def test_o_exemplo_de_registro_md_passa(self):
        self.assertEqual(registro.validar(TOMADA), [])

    def test_cada_campo_comum_ausente_reprova(self):
        for campo in registro.COMUNS:
            linha = {c: v for c, v in TOMADA.items() if c != campo}
            self.assertIn(f"campo obrigatório de toda linha: {campo}", registro.validar(linha), campo)

    def test_quando_sem_fuso_ou_fora_do_formato_reprova(self):
        self.assertTrue(any("sem fuso" in e for e in registro.validar(com(quando="2026-12-12T20:31:07"))))
        self.assertTrue(any("ISO 8601" in e for e in registro.validar(com(quando="ontem"))))
        self.assertTrue(registro.validar(com(quando=20261212)))

    def test_etapa_e_tipo_precisam_combinar(self):
        self.assertTrue(any("etapa" in e for e in registro.validar(com(etapa="gravar"))))
        self.assertTrue(any("tipo" in e for e in registro.validar(com(etapa="takes"))))

    def test_sessao_e_pedido_valem_em_qualquer_etapa(self):
        sessao = {c: TOMADA[c] for c in registro.COMUNS}
        sessao.update(tipo="sessao", worker="t12", modelo="sonnet", horas=1.5, tokens=1000, etapa="edicao")
        self.assertEqual(registro.validar(sessao), [])

    def test_campo_do_tipo_ausente_reprova(self):
        linha = {c: v for c, v in TOMADA.items() if c != "intencao"}
        self.assertIn("intencao: obrigatório na linha do tipo tomada", registro.validar(linha))

    def test_valor_fora_da_lista_reprova(self):
        self.assertTrue(any("intencao" in e for e in registro.validar(com(intencao="animada"))))

    def test_acento_e_caixa_nao_mudam_o_valor(self):
        comentario = {c: TOMADA[c] for c in registro.COMUNS}
        comentario.update(etapa="revisao", tipo="comentario", texto="mais pausa", nivel="Automática")
        self.assertEqual(registro.validar(comentario), [])
        comentario["nivel"] = "IA"
        self.assertEqual(registro.validar(comentario), [])

    def test_tomada_so_vai_de_1_a_3(self):
        self.assertTrue(any("tomada" in e for e in registro.validar(com(tomada=4))))
        self.assertTrue(any("tomada" in e for e in registro.validar(com(tomada=True))))

    def test_trecho_precisa_andar_para_frente(self):
        self.assertTrue(any("fim_s" in e for e in registro.validar(com(inicio_s=9, fim_s=9))))
        self.assertTrue(any("inicio_s" in e for e in registro.validar(com(inicio_s="4"))))

    def test_medida_null_pede_o_motivo(self):
        medidas = {"ppm": None, "erro": {}}
        self.assertTrue(any("medidas.ppm" in e for e in registro.validar(com(medidas=medidas))))
        medidas["erro"] = {"ppm": "sem fala no trecho"}
        self.assertEqual(registro.validar(com(medidas=medidas)), [])

    def test_prosodia_so_tem_as_tres_cores(self):
        self.assertTrue(registro.validar(com(prosodia={"azul": 1})))
        self.assertTrue(registro.validar(com(prosodia={"verde": -1})))

    def test_linha_que_nao_e_objeto_reprova(self):
        self.assertEqual(registro.validar([1]), ["a linha precisa ser um objeto JSON"])


class SerieEParte(unittest.TestCase):
    def test_vem_do_caminho_video_dados_serie_parte_n(self):
        self.assertEqual(registro.serie_e_parte("/x/video-dados/software-factory/parte-2/"), ("software-factory", 2))

    def test_pasta_fora_do_padrao_nao_adivinha(self):
        self.assertEqual(registro.serie_e_parte("/x/qualquer"), (None, None))


class AnexarLinha(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parte = os.path.join(self.tmp.name, "software-factory", "parte-2")

    def linhas(self):
        with open(os.path.join(self.parte, registro.ARQUIVO), encoding="utf-8") as arquivo:
            return [json.loads(linha) for linha in arquivo]

    def test_so_cresce_uma_linha_por_chamada(self):
        for tomada in (1, 2):
            self.assertEqual(registro.anexar(self.parte, com(tomada=tomada)), [])
        self.assertEqual([linha["tomada"] for linha in self.linhas()], [1, 2])

    def test_linha_invalida_nao_escreve_nada(self):
        self.assertTrue(registro.anexar(self.parte, com(tomada=9)))
        self.assertFalse(os.path.exists(os.path.join(self.parte, registro.ARQUIVO)))

    def test_arquivo_sem_quebra_final_nao_recebe_linha_colada(self):
        os.makedirs(self.parte)
        with open(os.path.join(self.parte, registro.ARQUIVO), "w", encoding="utf-8") as arquivo:
            arquivo.write('{"cortada": ')
        erros = registro.anexar(self.parte, com())
        self.assertIn("não termina em quebra de linha", erros[0])

    def test_montar_completa_quando_serie_parte_e_ferramenta(self):
        linha = registro.montar(self.parte, {"etapa": "gravacao", "tipo": "ambiente", "quem": "agente"}, {"obs": "ok"})
        self.assertEqual((linha["serie"], linha["parte"]), ("software-factory", 2))
        self.assertEqual(linha["ferramenta"], registro.FERRAMENTA)
        self.assertEqual(registro.validar(linha), [])


if __name__ == "__main__":
    unittest.main()
