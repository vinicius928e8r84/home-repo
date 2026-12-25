import types
import unittest

from scripts.test_crew_decisoes import DecisoesCase

UMA, DUAS = "a" * 32, "b" * 32


class Recusa(Exception):
    pass


def validas(ids):
    if UMA not in ids and DUAS not in ids:
        raise Recusa("uma imagem não chegou. Anexe de novo")
    return ids


CONVERSA = types.SimpleNamespace(anexo=types.SimpleNamespace(Recusa=Recusa, validas=validas, caminho=lambda i: "/fotos/%s.jpg" % i))


class Imagens(DecisoesCase):
    def pedido(self, ident, **campos):
        pedido = dict(id=ident, versao=self.crew.decisions()[ident]["at"], evento="c" * 32, **campos)
        return dict(pedido, imagens=self.crew.module("crew_imagens").do_pedido(CONVERSA, pedido))

    def responder(self, ident, **campos):
        return self.crew.module("crew_decisoes").responder(self.pedido(ident, **campos))

    def anotar(self, ident, **campos):
        return self.crew.module("crew_notas").anotar(self.pedido(ident, **campos))["nota"]

    def entregue(self, ident):
        self.crew.module("crew_decisoes").entregar_resposta(self.crew.decisions()[ident])
        return self.levados[-1][1]

    def test_resposta_so_com_imagem_chega_com_o_arquivo(self):
        ident = self.perguntar()
        feita = self.responder(ident, texto="", imagens=[UMA])["respondida"]
        self.assertEqual((feita["resposta"], feita["imagens"]), ("", [UMA]))
        self.assertIn("/fotos/%s.jpg" % UMA, self.entregue(ident))

    def test_imagem_com_texto_em_gasto_nao_aprova(self):
        ident = self.perguntar(tipo="gasto", efeito="pagar US$ 5", opcoes=[dict(nome="Pagar", aprova=True, texto="a"), dict(nome="Não pagar", nada=True, texto="b")], recomendada="Pagar")
        self.responder(ident, texto="veja", imagens=[UMA])
        self.assertTrue(self.entregue(ident).startswith("O dono comentou, sem aprovar: veja || 1 imagem do dono"))

    def test_mesmo_texto_com_outra_imagem_nao_e_repeticao(self):
        ident = self.perguntar()
        antes = self.responder(ident, texto="esta", imagens=[UMA])["respondida"]
        trocada = self.crew.module("crew_decisoes").responder(dict(self.pedido(ident, texto="esta", imagens=[DUAS]), versao=antes["versao"], trocar=True))
        self.assertEqual(trocada["respondida"]["imagens"], [DUAS])

    def test_resposta_nova_sem_imagem_larga_a_antiga(self):
        ident = self.perguntar()
        antes = self.responder(ident, texto="esta", imagens=[UMA])["respondida"]
        self.crew.module("crew_decisoes").desfazer(dict(id=ident, versao=antes["versao"]))
        self.assertFalse(self.crew.decisions()[ident]["imagens"])

    def test_nota_so_com_imagem_e_troca_de_imagem(self):
        ident = self.perguntar()
        self.assertEqual(self.anotar(ident, texto="", imagens=[UMA])["imagens"], [UMA])
        self.assertEqual(self.anotar(ident, texto="", imagens=[DUAS])["imagens"], [DUAS])
        [nota] = self.crew.module("crew_notas").ler().values()
        self.assertIn("(só imagem) || 1 imagem do dono, na VPS, abra com read: /fotos/%s.jpg" % DUAS, self.crew.module("crew_notas").frase(nota))

    def test_vazia_sem_imagem_continua_recusada(self):
        ident = self.perguntar()
        for fazer in (self.responder, self.anotar):
            with self.assertRaises(self.crew.Fail):
                fazer(ident, texto=" ")

    def test_imagem_que_nao_chegou_ou_pagina_sem_a_peca_recusa(self):
        imagens = self.crew.module("crew_imagens")
        for conversa, ids in ((CONVERSA, ["f" * 32]), (None, [UMA])):
            with self.assertRaises(self.crew.Fail):
                imagens.do_pedido(conversa, dict(imagens=ids))


if __name__ == "__main__":
    unittest.main()
