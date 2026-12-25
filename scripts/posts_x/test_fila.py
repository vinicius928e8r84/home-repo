import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from scripts.posts_x import fila, texto

AGORA = datetime(2026, 1, 10, 21, 0, tzinfo=timezone.utc)


class Votos(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "posts"
        self.estado = fila.ler(self.pasta)

    def novo(self, *partes):
        return fila.incluir(self.estado, {"partes": list(partes), "origem": "aberta"}, self.pasta, AGORA)

    def votar(self, votos):
        return fila.aplicar_votos(self.estado, votos, self.pasta, AGORA)

    def test_mudar_aprova_o_texto_dele_e_recusa_o_que_nao_cabe(self):
        um, dois, tres = self.novo("original"), self.novo("outro"), self.novo("mais um")
        avisos = self.votar(f'{um["id"]}: Mudar: "p1\\n---\\np2"\n{dois["id"]}: Mudar: "{"a" * 281}"\n{tres["id"]}: Não')
        self.assertEqual((um["estado"], um["partes"], um["selo"]), ("aprovado", ["p1", "p2"], fila.selo(["p1", "p2"], None, "aberta")))
        self.assertEqual((dois["estado"], tres["estado"], len(avisos)), ("rascunho", "recusado", 1))

    def test_hora_sem_fuso_segue_o_fuso_txt_da_pasta_privada(self):
        (self.pasta.parent / "fuso.txt").write_text("Etc/GMT+5\n", encoding="utf-8")
        post = fila.incluir(self.estado, {"partes": ["um"], "quando": "2026-01-10T09:00", "origem": "aberta"}, self.pasta, AGORA)
        self.assertEqual(post["quando"], "2026-01-10T09:00:00-05:00")

    def test_parte_que_ja_saiu_nao_muda(self):
        post = self.novo("um", "dois")
        post.update(estado="parado", enviados=["1"])
        self.assertIn("já saiu", self.votar(f'{post["id"]}: Mudar: "outro\\n---\\ndois"')[0])
        self.votar(f'{post["id"]}: Mudar: "um\\n---\\nnovo"')
        self.assertEqual((post["estado"], post["partes"]), ("aprovado", ["um", "novo"]))

    def test_o_selo_separa_as_partes_e_a_imagem(self):
        selos = {fila.selo(["a\nb"]), fila.selo(["a", "b"]), fila.selo(["a", "b"], b"x"), fila.selo(["a", "b"], b"y")}
        self.assertEqual(len(selos), 4)


class Celular(unittest.TestCase):
    def test_paragrafo_de_mais_de_duas_linhas_no_celular_e_recusado(self):
        curto = "Testei onze modelos e só um ouviu.\n\nOs outros dez recusaram o áudio."
        self.assertEqual(texto.problemas(curto), [])
        for ruim in ("palavra " * 12, "Uma linha.\nOutra sem linha em branco."):
            self.assertIn("bloco com mais de 2 linhas no celular", texto.problemas(ruim), ruim)


if __name__ == "__main__":
    unittest.main()
