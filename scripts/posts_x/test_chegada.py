import contextlib
import io
import json
from unittest import mock

from scripts.posts_x import chegada, redes_falsas
from scripts.posts_x.caminho import NaoPublicou
from scripts.posts_x.rede_youtube import YouTube
from scripts.posts_x.test_redes import AGORA, TEXTO, VIDEO, ComRedes
from scripts.video.publicar import acesso, uso, youtube_falso
from scripts.video.publicar.api import Api, ErroDeEnvio

CLIENTE = {"installed": {"client_id": "novo", "client_secret": "segredo-novo"}}


class Chegada(ComRedes):
    def setUp(self):
        super().setUp()
        api = self.redes["youtube"].api
        self.so_sobe = YouTube(Api(api.credencial, api.base, lambda _: None), youtube_falso.CANAL, self.segredos)
        self.arquivo = self.raiz / "corte.mp4"
        self.arquivo.write_bytes(VIDEO)
        self.pagina = self.segredos / "pagina.json"

    def subir(self):
        return chegada.subir_nao_listado(self.so_sobe, self.arquivo, TEXTO["titulo"], TEXTO["texto"])

    def modo(self, caminho):
        return caminho.stat().st_mode & 0o777

    def test_cliente_do_google_fica_em_600_e_o_ruim_nao_troca_o_bom(self):
        chegada.guardar_cliente(json.dumps(CLIENTE), self.segredos)
        self.assertEqual(self.modo(self.segredos / "cliente.json"), 0o600)
        for ruim in ('{"web": {"client_id": "x"}}', "nada"):
            with self.assertRaises((ErroDeEnvio, ValueError)):
                chegada.guardar_cliente(ruim, self.segredos)
        self.assertEqual(acesso.cliente(self.segredos)["client_id"], "novo")
        self.assertFalse((self.segredos / "chegando").exists())

    def test_conferir_youtube_so_le_e_recusa_outro_canal(self):
        self.assertIn(youtube_falso.CANAL, chegada.conferir_youtube(self.so_sobe))
        self.so_sobe.conta = "UCoutro"
        with self.assertRaisesRegex(NaoPublicou, "outro canal"):
            chegada.conferir_youtube(self.so_sobe)
        self.assertEqual(self.tubo.videos, {})

    def test_token_da_pagina_so_e_guardado_se_abrir_a_pagina_certa(self):
        self.pagina.unlink()
        bom = json.dumps({"pagina": redes_falsas.PAGINA, "token": redes_falsas.TOKEN})
        self.assertIn("guardado", chegada.guardar_pagina(bom, self.redes["facebook"]))
        self.assertEqual(self.modo(self.pagina), 0o600)
        self.mundo.quem_entrou = "123"
        with self.assertRaisesRegex(NaoPublicou, "não é o da Página"):
            chegada.guardar_pagina(json.dumps({**json.loads(bom), "vence_em": "2027-01-01"}), self.redes["facebook"])
        self.assertEqual(json.loads(self.pagina.read_text()), json.loads(bom))
        self.assertFalse(self.pagina.with_name("chegando.json").exists())
        self.assertEqual((set(self.mundo.pedidos), self.mundo.reels), ({"reel_ler"}, {}))

    def test_primeiro_envio_fica_nao_listado_e_repetir_nao_sobe_outro(self):
        self.assertIn("não listado", self.subir())
        self.assertEqual(self.subir(), self.subir())
        self.assertEqual([v["status"]["privacyStatus"] for v in self.tubo.videos.values()], ["unlisted"])

    def test_este_caminho_nao_consegue_tornar_publico(self):
        self.subir()
        video = next(iter(self.tubo.videos))
        with self.assertRaises(AttributeError):
            self.so_sobe.publicar({"midia": video}, lambda: None)
        self.assertEqual(self.no_ar("youtube"), [])

    def test_a_fila_aproveita_o_video_do_ensaio(self):
        self.subir()
        self.ligar("youtube")
        self.por("youtube", quando=AGORA)
        self.rodar()
        self.assertEqual((len(self.tubo.videos), len(self.no_ar("youtube"))), (1, 1))

    def test_desligado_nao_envia(self):
        with mock.patch.object(uso, "ligado", return_value=False), self.assertRaisesRegex(NaoPublicou, "desligado"):
            self.subir()
        self.assertEqual(self.tubo.videos, {})

    def test_o_comando_nao_escreve_o_segredo_na_tela(self):
        saida = io.StringIO()
        pedido = io.StringIO(json.dumps({"pagina": redes_falsas.PAGINA, "token": redes_falsas.TOKEN}))
        with (
            mock.patch.object(chegada, "Facebook", return_value=self.redes["facebook"]),
            mock.patch.object(chegada.sys, "stdin", pedido), contextlib.redirect_stdout(saida),
        ):
            chegada.main(["guardar-pagina"])
        self.assertIn(redes_falsas.PAGINA, saida.getvalue())
        self.assertNotIn(redes_falsas.TOKEN, saida.getvalue())
