import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.montar import comando, dentro_da_raiz
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.parte import Parte


class ComRaiz(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz, self.fora = Path(tmp.name).resolve() / "raiz", Path(tmp.name).resolve() / "fora"
        self.fora.mkdir()
        (self.raiz / "partes").mkdir(parents=True)

    def parte(self, saida="finais/p1.mp4", **mais):
        arq = self.raiz / "partes" / "p1.json"
        trecho = {"arquivo": "/gravacoes/g.mp4", "inicio": 0, "fim": 1, "cena": 1}
        arq.write_text(json.dumps({"saida": saida, "cenas": {"1": {}}, "trechos": [trecho], **mais}), encoding="utf-8")
        return Parte(arq, self.raiz)

    def ligar(self, nome, alvo):
        link = self.raiz / nome
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(alvo)

    def recusa(self, nome, comando="tudo", **parte):
        with self.assertRaises(ErroDeMontagem) as erro:
            dentro_da_raiz.conferir(self.parte(**parte), comando)
        self.assertIn(nome, str(erro.exception))


class LinkParaFora(ComRaiz):
    def test_recusa_a_pasta_das_folhas(self):
        self.ligar("folhas", self.fora)
        self.recusa("folhas/p1")

    def test_recusa_a_pasta_da_parte(self):
        self.ligar("trabalho/p1", self.fora)
        self.recusa("trabalho/p1")

    def test_recusa_uma_pasta_de_dentro_da_parte(self):
        self.ligar("trabalho/p1/clipes", self.fora)
        self.recusa("trabalho/p1/clipes")

    def test_recusa_um_arquivo_que_ainda_nao_existe_do_outro_lado(self):
        self.ligar("trabalho/p1/som.wav", self.fora / "som.wav")
        self.recusa("trabalho/p1/som.wav")

    def test_recusa_um_link_mais_fundo_que_o_primeiro_nivel(self):
        for nome in ("trabalho/p1/depois/neon", "trabalho/p1/final-blocos-rascunho/junta.txt"):
            with self.subTest(nome):
                self.ligar(nome, self.fora / "original")
                self.recusa(nome)
                (self.raiz / nome).unlink()

    def test_recusa_a_pasta_da_saida(self):
        self.ligar("finais", self.fora)
        self.recusa("finais/p1.mp4")

    def test_recusa_a_saida_que_sobe_depois_de_passar_pelo_link(self):
        (self.fora / "sub").mkdir()
        self.ligar("finais/atalho", self.fora / "sub")
        self.recusa(str(self.fora / "p1.mp4"), saida="finais/atalho/../p1.mp4")

    def test_recusa_a_saida_por_extenso_que_chega_a_raiz_por_outro_nome(self):
        apelido = self.raiz.parent / "apelido"
        apelido.symlink_to(self.raiz)
        self.ligar("finais", self.fora)
        self.recusa("apelido/finais/p1.mp4", saida=str(apelido / "finais" / "p1.mp4"))

    def test_recusa_o_que_o_montar_grava_ao_lado_da_saida(self):
        for nome in ("finais/p1-lista-de-cortes.md", "finais/p1.tmp.mp4", "finais/p1-amostra.tmp.mp4"):
            with self.subTest(nome):
                self.ligar(nome, self.fora / "original")
                self.recusa(nome)
                (self.raiz / nome).unlink()

    def test_recusa_a_pasta_da_conferencia_do_rascunho(self):
        self.ligar("trabalho/p1-rascunho", self.fora)
        self.recusa("trabalho/p1-rascunho", saida="finais/p1-rascunho.mp4")

    def test_a_pasta_da_gravacao_so_importa_para_o_preparar_que_grava_nela(self):
        P = self.parte()
        self.ligar(str(P.fontes["g"].pasta.relative_to(self.raiz)), self.fora)
        dentro_da_raiz.conferir(P, "tudo")
        self.recusa("trabalho/fontes/g", "preparar")

    def test_a_gravacao_que_so_esta_no_campo_gravacoes_tambem_importa_para_o_preparar(self):
        (self.fora / "h.mp4").touch()
        self.ligar("trabalho/fontes/h", self.fora)
        gravacoes = [str(self.fora / "*.mp4")]
        dentro_da_raiz.conferir(self.parte(gravacoes=gravacoes), "tudo")
        self.recusa("trabalho/fontes/h", "preparar", gravacoes=gravacoes)

    def test_o_comando_para_antes_de_gravar_qualquer_coisa(self):
        self.ligar("folhas", self.fora)
        self.parte()
        antes = sorted(self.raiz.rglob("*"))
        with mock.patch.object(comando, "exigir_material"), self.assertRaisesRegex(ErroDeMontagem, "folhas/p1"):
            comando.montar(self.raiz / "partes" / "p1.json", "tudo", opcoes={"raiz": str(self.raiz), "rascunho": True})
        self.assertEqual((sorted(self.raiz.rglob("*")), list(self.fora.iterdir())), (antes, []))


class LinkQueVale(ComRaiz):
    def test_link_para_outra_versao_na_mesma_raiz(self):
        (self.raiz / "trabalho" / "p0" / "clipes").mkdir(parents=True)
        self.ligar("trabalho/p1/clipes", "../p0/clipes")
        dentro_da_raiz.conferir(self.parte(), "tudo")

    def test_a_sobra_de_um_render_da_camada_que_falhou(self):
        self.ligar("trabalho/p1/camadas/cena-01-abc.tmp/render.py", self.fora / "render.py")
        dentro_da_raiz.conferir(self.parte(), "tudo")

    def test_caminho_que_sai_por_um_link_e_volta_para_a_raiz_por_outro(self):
        self.ligar("finais", self.fora)
        (self.fora / "volta").symlink_to(self.raiz)
        dentro_da_raiz.conferir(self.parte(saida="finais/volta/p1.mp4"), "tudo")

    def test_link_em_laco_no_fundo_da_pasta_nao_derruba_a_conferencia(self):
        self.ligar("trabalho/p1/depois/laco", "laco")
        dentro_da_raiz.conferir(self.parte(), "tudo")

    def test_a_raiz_dada_por_um_link(self):
        P = self.parte()
        self.fora.joinpath("atalho").symlink_to(self.raiz)
        dentro_da_raiz.conferir(Parte(P.arq, self.fora / "atalho"), "tudo")

    def test_saida_escrita_por_extenso_fora_da_raiz_e_escolha_de_quem_montou(self):
        for saida in (str(self.fora / "p1.mp4"), "../fora/p1.mp4"):
            with self.subTest(saida):
                dentro_da_raiz.conferir(self.parte(saida=saida), "tudo")


if __name__ == "__main__":
    unittest.main()
