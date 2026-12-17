import os
import re
import unittest

from scripts.video import limiares, medir

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(RAIZ, "docs", "video")
ESPERADO = {
    "tela sem mudança": "6 s",
    "mapa sem peça nova": "12 s",
    "última peça": "1,5 s ou mais",
    "motion em tela cheia": "até 40% da cena",
}
NUMEROS = r"(?<![\d,.])(?:6|8|12) s\b|(?<![\d,.])1,5 s\b|(?<![\d,.])40 ?%"
LEITORES = ("estilo.md", "travas.md", "aprovado.md", "retro.md", "regras-antes-da-edicao.json")
SECOES = {"alinhamento", "forte", "pausas", "contorno", "faixa_de_tom", "pausas_na_cor", "ritmo", "cor"}


class Limiares(unittest.TestCase):
    def test_todo_limiar_da_prosodia_vive_no_arquivo_de_dados(self):
        dados = limiares.carregar()
        self.assertTrue(SECOES <= set(dados))
        self.assertIn("provisorio", dados["estado"])

    def test_os_modulos_leem_o_mesmo_dado(self):
        from scripts.video import enfase, prosodia, prosodia_alinhar, prosodia_medidas
        self.assertIs(enfase.F, limiares.LIMIARES["forte"])
        self.assertIs(prosodia.FAIXA, limiares.LIMIARES["faixa_de_tom"])
        self.assertIs(prosodia_medidas.PAUSAS, limiares.LIMIARES["pausas"])
        self.assertEqual(prosodia_alinhar.ACHADO_MINIMO, limiares.LIMIARES["alinhamento"]["achado_minimo"])

    def test_o_resultado_grava_os_limiares_usados(self):
        self.assertEqual(medir.resultado([], medir.Opcoes())["limiares"], limiares.LIMIARES)

    def test_travas_cita_o_arquivo_como_provisorio(self):
        texto = ler(os.path.join("travas", "prosodia.md"))
        self.assertIn("prosodia-limiares.json", texto)
        self.assertIn("provisórios", texto)


def ler(nome):
    with open(os.path.join(DOCS, nome), encoding="utf-8") as arquivo:
        return arquivo.read()


def leitores_das_pastas():
    return tuple(
        os.path.join(pasta, nome)
        for pasta in ("travas", "regras")
        for nome in sorted(os.listdir(os.path.join(DOCS, pasta)))
    )


def limiares_do_dono():
    achados = {}
    for linha in ler("limiares.md").splitlines():
        colunas = [c.strip() for c in linha.strip("|").split("|")]
        for chave in ESPERADO:
            if linha.startswith("|") and colunas[0].lower().startswith(chave):
                achados[chave] = colunas[1]
    return achados


def numeros_repetidos(texto):
    return re.findall(NUMEROS, texto)


class LimiaresDoDono(unittest.TestCase):
    def test_o_lugar_canonico_traz_os_quatro_limiares_confirmados(self):
        self.assertEqual(limiares_do_dono(), ESPERADO)

    def test_nenhum_outro_documento_repete_o_numero(self):
        for nome in LEITORES + leitores_das_pastas():
            with self.subTest(nome):
                self.assertEqual(numeros_repetidos(ler(nome)), [])

    def test_mutante_numero_repetido_em_outro_documento_reprova(self):
        texto = ler("estilo.md") + "\nA imagem muda a cada 8 s.\n"
        self.assertEqual(numeros_repetidos(texto), ["8 s"])
        self.assertEqual(numeros_repetidos("tela parada: 6 s, mapa 12 s, peça 1,5 s, motion 40%"), ["6 s", "12 s", "1,5 s", "40%"])

    def test_medidas_de_exemplo_nao_contam_como_limiar(self):
        self.assertEqual(numeros_repetidos("13,7 s em 00:43,0 e 0,6 s e 4,3 s e 126 de 150"), [])


if __name__ == "__main__":
    unittest.main()
