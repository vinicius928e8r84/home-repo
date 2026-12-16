import json
from pathlib import Path

import numpy as np


class Fonte:
    def __init__(self, video, raiz):
        self.video = Path(video)
        self.nome = self.video.stem.replace(" ", "_")
        self.pasta = Path(raiz) / "trabalho" / "fontes" / self.nome
        self.mic = self.pasta / "mic48k.wav"
        self._db = None
        self._pal = None
        self._limiar = None

    def _carregar(self):
        if self._db is None:
            self._db = np.load(self.pasta / "db10ms.npy")
            self._limiar = max(float(np.percentile(self._db, 97)) - 34.0, -60.0)

    @property
    def db(self):
        self._carregar()
        return self._db

    @property
    def limiar(self):
        self._carregar()
        return self._limiar

    @property
    def palavras(self):
        if self._pal is None:
            self._pal = json.loads((self.pasta / "palavras.json").read_text(encoding="utf-8"))
        return self._pal
