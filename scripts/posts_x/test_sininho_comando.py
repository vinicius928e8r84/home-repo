import contextlib
import io
from unittest import mock

from scripts.posts_x import __main__ as linha_de_comando
from scripts.posts_x import agenda, fila, sininho, sininho_pagina
from scripts.posts_x.site import TelaDiferente
from scripts.posts_x.test_sininho import AGORA, Base


class Comando(Base):
    def setUp(self):
        super().setUp()
        self.mandados, self.chega = [], True
        for alvo, nome, valor in (
            (fila, "PASTA", self.pasta),
            (sininho, "PRIVADO", self.privado),
            (sininho, "agora_mesmo", lambda: AGORA),
            (sininho_pagina, "ler", self.ler),
            (linha_de_comando, "avisar", self.avisar),
        ):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def avisar(self, mensagem):
        self.mandados.append(mensagem)
        return self.chega

    def chamar(self, *argumentos):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            linha_de_comando.main(list(argumentos))
        return saida.getvalue()

    def test_o_comando_le_e_manda_o_aviso_uma_vez(self):
        self.chamar("sininho")
        self.chamar("sininho")
        self.assertEqual((self.leituras, len(self.mandados)), (1, 1))
        self.assertIn("vale responder: @amiga", self.mandados[0])

    def test_aviso_que_nao_chegou_vai_de_novo_ate_chegar(self):
        self.chega = False
        self.chamar("sininho")
        self.chega = True
        self.chamar("sininho")
        self.chamar("sininho")
        self.assertEqual((self.leituras, len(self.mandados), len(set(self.mandados))), (1, 2, 1))

    def test_a_parada_e_avisada_ate_chegar_e_so_uma_vez(self):
        self.erro, self.chega = TelaDiferente("captcha"), False
        self.chamar("sininho")
        self.chega = True
        self.chamar("sininho")
        self.chamar("sininho")
        self.assertEqual((self.leituras, len(self.mandados), len(set(self.mandados))), (1, 2, 1))
        self.assertFalse(self.ligado())

    def test_o_estado_mostra_se_esta_ligado_e_o_que_nao_deu_para_ler(self):
        self.ler = lambda: {"posts": [], "sem_link": 2}
        with mock.patch.object(sininho_pagina, "ler", self.ler):
            self.chamar("sininho")
        estado = self.chamar("sininho-estado")
        self.assertIn("ligado; 1 de 4 leituras nas últimas 24 h", estado)
        self.assertIn("0 posts de conta com sino e 2 avisos sem link", estado)
        self.assertEqual((self.mandados, self.leituras), ([], 0))
        (self.pasta / sininho.LIGADO).unlink()
        self.assertIn("desligado", self.chamar("sininho-estado"))

    def test_agendar_o_sininho_nao_liga_nada_nem_mexe_no_envio(self):
        (self.pasta / sininho.LIGADO).unlink()
        chamadas, unidades = [], self.pasta / "unidades"
        aviso = agenda.instalar_sininho(unidades, lambda comando, **_: chamadas.append(comando))
        self.assertEqual({arquivo.name for arquivo in unidades.iterdir()}, {"posts-x-sininho.service", "posts-x-sininho.timer"})
        self.assertNotIn("publicar", str(chamadas))
        self.assertIn("LIGADO-sininho", aviso)
        self.assertFalse(self.ligado())


del Base
