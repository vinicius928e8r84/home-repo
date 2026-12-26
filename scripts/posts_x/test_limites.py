import unittest
from pathlib import Path
from unittest import mock

from scripts.posts_x import fila, item, limites, redes_falsas, test_redes, texto
from scripts.video.conferir.base import ErroDeConferencia

AGORA, MINUTO = test_redes.AGORA, test_redes.MINUTO
BOM = {"segundos": 30.0, "largura": 1080, "altura": 1920, "quadros": 30.0, "tamanho": 1000}


def do_video(rede, **mais):
    return " | ".join(limites.problemas_do_video(rede, limites.Video(**(BOM | mais))))


class Texto(unittest.TestCase):
    def confere(self, rede, cabe, passa):
        self.assertEqual(limites.problemas_do_texto(rede, cabe), [], rede)
        self.assertIn("limite", " ".join(limites.problemas_do_texto(rede, passa)), rede)

    def test_no_limite_passa_e_um_acima_nao(self):
        for rede in item.REDES:
            maior = limites.MAIOR_TEXTO[rede]
            self.confere(rede, "a" * maior, "a" * (maior + 1))

    def test_emoji_vale_dois_no_tiktok_e_um_no_instagram(self):
        self.confere("tiktok", "a" * 2198 + "😀", "a" * 2199 + "😀")
        self.confere("instagram", "é" * 2199 + "😀", "é" * 2200 + "😀")

    def test_acento_vale_dois_no_youtube(self):
        self.confere("youtube", "é" * 2500, "é" * 2500 + "a")

    def test_hashtags_e_marcacoes_do_instagram(self):
        for marca, cabe in (("#", 30), ("@", 20)):
            self.assertEqual(limites.problemas_do_texto("instagram", f"{marca}um " * cabe), [])
            self.assertIn(f"aceita {cabe}", limites.problemas_do_texto("instagram", f"{marca}um " * (cabe + 1))[0])
        self.assertEqual(limites.problemas_do_texto("instagram", "eu@example.com # 1 " * 40), [])

    def test_o_x_aceita_280_e_recusa_281(self):
        self.assertFalse([a for a in texto.problemas("a" * 280) if "caracteres" in a])
        self.assertTrue([a for a in texto.problemas("a" * 281) if "caracteres" in a])
        self.assertEqual((texto.tamanho("😀" * 140), texto.tamanho("é" * 280)), (280, 280))


class Medidas(unittest.TestCase):
    def test_duracao_no_limite_e_fora_dele(self):
        for rede, menor, maior in (("youtube", 1, 180), ("facebook", 3, 90), ("instagram", 3, 900), ("linkedin", 3, 1800)):
            for segundos in (menor, maior):
                self.assertEqual(do_video(rede, segundos=float(segundos)), "", rede)
            self.assertIn("aqui cabe", do_video(rede, segundos=maior + 0.1), rede)
        self.assertIn("aqui cabe", do_video("facebook", segundos=2.9))

    def test_tamanho_do_arquivo(self):
        for rede, megas in (("instagram", 300), ("linkedin", 500)):
            self.assertEqual(do_video(rede, tamanho=megas * limites.MEGA), "")
            self.assertIn("MB", do_video(rede, tamanho=megas * limites.MEGA + 1))

    def test_proporcao_e_quadros(self):
        deitado = {"largura": 1920, "altura": 1080}
        self.assertIn("deitado", do_video("youtube", **deitado))
        self.assertEqual(do_video("youtube", largura=1080, altura=1080), "")
        self.assertEqual(do_video("facebook", **deitado), "")
        self.assertIn("estreito", do_video("facebook", largura=600, altura=1920))
        self.assertIn("540x960", do_video("facebook", largura=270, altura=480))
        self.assertEqual(do_video("facebook", quadros=24000 / 1001), "")
        self.assertIn("quadros", do_video("facebook", quadros=10.0))

    def test_le_a_sonda_e_vira_o_video_do_celular(self):
        faixa = {"codec_type": "video", "width": 1920, "height": 1080, "avg_frame_rate": "30000/1001", "side_data_list": [{"rotation": -90}]}
        sonda = {"format": {"duration": "12.5"}, "streams": [faixa]}
        with mock.patch.object(limites, "sondar", return_value=sonda):
            lido = limites.medir(Path(__file__))
        self.assertEqual((lido.segundos, lido.largura, lido.altura, round(lido.quadros, 2)), (12.5, 1080, 1920, 29.97))

    def test_video_quebrado_tem_aviso_simples(self):
        sem_imagem = {"format": {"duration": "3"}, "streams": []}
        for sonda in ({"side_effect": ErroDeConferencia("x")}, {"return_value": sem_imagem}):
            with mock.patch.object(limites, "sondar", **sonda), self.assertRaisesRegex(ValueError, "quebrado"):
                limites.medir(Path(__file__))


class NaFila(test_redes.ComRedes):
    def test_o_que_nao_cabe_nem_entra_na_fila(self):
        with redes_falsas.video_medido(segundos=120.0), self.assertRaisesRegex(ValueError, "facebook: o vídeo tem 120.0 s"):
            self.por("youtube", "facebook")
        self.assertEqual(fila.ler(self.pasta)["posts"], [])

    def test_arquivo_que_nao_existe(self):
        pedido = {"origem": "aberta", "quando": AGORA.isoformat(), "anexo": str(self.raiz / "nada.mp4"), "redes": {"tiktok": test_redes.TEXTO}}
        with self.assertRaisesRegex(ValueError, "não achei o arquivo"):
            self.mexer(lambda e: item.incluir(e, pedido, self.pasta, AGORA))

    def apagar_o_guardado(self):
        for guardado in (self.pasta / "anexos").iterdir():
            guardado.unlink()

    def test_arquivo_sumido_antes_do_sim(self):
        numero = self.por("tiktok", sim=False)
        self.apagar_o_guardado()
        self.assertIn("o arquivo sumiu", self.votar(f"{numero}: Aprovar")[0])
        self.assertEqual(self.posts()["tiktok"]["estado"], "rascunho")

    def test_arquivo_sumido_depois_do_sim_nao_publica_e_avisa(self):
        self.ligar("tiktok")
        self.por("tiktok")
        self.apagar_o_guardado()
        avisos = self.rodar()
        self.assertIn("o arquivo sumiu", " ".join(avisos))
        self.assertEqual((self.no_ar("tiktok"), self.posts()["tiktok"]["estado"]), ([], "parado"))

    def test_arquivo_grande_ou_trocado(self):
        with mock.patch.object(fila, "MAIOR_VIDEO", 10), self.assertRaisesRegex(ValueError, "512 MB"):
            self.por("tiktok")
        imagem = self.raiz / "i.png"
        imagem.write_bytes(b"\x89PNG" + b"a" * 20)
        with mock.patch.object(fila, "MAIOR_IMAGEM", 10), self.assertRaisesRegex(ValueError, "5 MB"):
            fila._guardar_anexo(imagem, self.pasta)
        with self.assertRaisesRegex(ValueError, "não bate"):
            self.por("tiktok", video=b"isto e texto")


if __name__ == "__main__":
    unittest.main()
