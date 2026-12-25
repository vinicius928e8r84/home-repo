import os
import tempfile
from pathlib import Path
from unittest import mock

from scripts.video.revisar import feedback, padrao

REAIS = (os.path.expanduser("~/video-dados"), os.path.expanduser("~/home-repo/state"))


class Isolamento:
    def __init__(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.pasta.name).resolve()
        (self.raiz / "dados" / "retro-respostas").mkdir(parents=True)
        (self.raiz / "estado").mkdir()
        self.usados = []
        self.parar_tudo = []

    def espiar(self, modulo, nome):
        original = getattr(modulo, nome)

        def vigiado(*args, **kwargs):
            achado = original(*args, **kwargs)
            self.usados.append(Path(achado))
            return achado

        patcher = mock.patch.object(modulo, nome, vigiado)
        patcher.start()
        self.parar_tudo.append(patcher)

    def iniciar(self):
        ambiente = mock.patch.dict(os.environ, {"VIDEO_DADOS": str(self.raiz / "dados"), "LAVISH_AXI_STATE_DIR": str(self.raiz / "estado")})
        ambiente.start()
        self.parar_tudo.append(ambiente)
        self.espiar(padrao, "pasta_dos_dados")
        self.espiar(feedback, "arquivo_de_estado")
        return self

    def tocou_no_real(self):
        return [p for p in self.usados if not p.resolve().is_relative_to(self.raiz) or str(p).startswith(REAIS)]

    def encerrar(self):
        for parar in reversed(self.parar_tudo):
            parar.stop()
        self.pasta.cleanup()
        return self.tocou_no_real()
