import json
import unittest
from datetime import timedelta

from scripts.posts_x import saiu
from scripts.posts_x.test_publicar import AGORA, DEPOIS, Base


class RegistroUnico(Base):
    def outro(self, dias=1, rede="x", peca=None, chave="coisa"):
        linha = {"quando": (AGORA - timedelta(days=dias)).isoformat(), "rede": rede, "conta": "fromvinicius"}
        linha |= {"peca": peca, "chave": chave, "id": f"{rede}-{dias}-{chave}", "link": "", "por": "mao"}
        with open(self.pasta / "saiu.jsonl", "a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(linha) + "\n")

    def da_peca(self, texto, peca):
        numero = self.por(texto)
        self.mexer(lambda e: e["posts"][-1].update(peca=peca))
        return numero

    def test_cada_parte_confirmada_vira_uma_linha_so_uma_vez(self):
        self.da_peca("Um", "corte-2")
        self.mexer(lambda e: e["posts"][0].update(partes=["Um", "Dois"]))
        self.mexer(lambda e: e["posts"][0].update(selo=saiu.fila.selo(["Um", "Dois"], origem="aberta")))
        self.rodar()
        self.rodar(DEPOIS)
        linhas = saiu.ler(self.pasta)
        self.assertEqual([(l["chave"], l["id"], l["peca"], l["por"]) for l in linhas], [("um", "1", "corte-2", "robo-x"), ("dois", "2", "corte-2", "robo-x")])
        self.assertEqual(linhas[0]["link"], "https://x.com/i/web/status/1")

    def test_mesmo_texto_ou_mesma_peca_em_menos_de_28_dias_nao_sai(self):
        self.outro(peca="corte-2")
        self.outro(chave="texto de fora")
        por_peca, por_texto = self.da_peca("um", "corte-2"), self.por("Texto de fora")
        self.assertIn("28 dias", self.rodar()[0])
        self.assertIn("28 dias", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])
        self.assertEqual({self.post(n)["estado"] for n in (por_peca, por_texto)}, {"parado"})

    def test_outra_rede_ou_mais_de_28_dias_pode(self):
        self.outro(rede="tiktok", peca="corte-2")
        self.outro(dias=29, peca="corte-2")
        numero = self.da_peca("um", "corte-2")
        self.assertEqual(self.rodar(), [])
        self.assertEqual(self.post(numero)["estado"], "publicado")

    def test_registro_ilegivel_nao_deixa_enviar(self):
        for estrago in ('{"rede": "x"}\n', '{"rede": "x", "quan'):
            (self.pasta / "saiu.jsonl").write_text(estrago)
            numero = self.por(f"um {len(estrago)}")
            self.assertIn("não consegui ler o saiu.jsonl", self.rodar()[0])
            self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "parado"))

    def test_o_que_saiu_na_mao_ou_foi_confirmado_depois_tambem_entra(self):
        self.por("um")
        self.x.agora = AGORA - timedelta(minutes=20)
        self.x.publicar({"text": "um"})
        self.rodar()
        numero = self.por("dois")
        self.x.falhas["post"] = ["cai_depois"]
        self.rodar(DEPOIS)
        self.assertEqual(len(saiu.ler(self.pasta)), 1)
        self.retomar(numero, DEPOIS + timedelta(hours=1))
        self.assertEqual([(l["chave"], l["por"]) for l in saiu.ler(self.pasta)], [("um", "mao"), ("dois", "robo-x")])

    def test_dois_parecidos_na_mao_recebem_cada_um_o_link_mais_perto(self):
        horas = [(AGORA + timedelta(hours=h)).isoformat() for h in (0, 5, 6)]
        for quando in horas:
            linha = {"quando": quando, "rede": "x", "conta": "fromvinicius", "peca": None, "chave": "i tested", "id": None, "link": None, "por": "mao"}
            with open(self.pasta / "saiu.jsonl", "a", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(linha) + "\n")
        achados = [("outro", "30", horas[0]), ("i tested", "20", horas[1]), ("i tested", "10", (AGORA - timedelta(minutes=1)).isoformat())]
        self.assertEqual(saiu.completar(self.pasta, achados), 2)
        self.assertEqual([l["id"] for l in saiu.ler(self.pasta)], ["10", "20", None])


if __name__ == "__main__":
    unittest.main()
