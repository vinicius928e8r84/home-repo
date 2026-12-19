import sys
import time
import unittest
from collections import defaultdict


class Resultado(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tempos = defaultdict(float)
        self._inicio = 0.0

    def startTest(self, test):
        self._inicio = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        self.tempos[type(test).__module__] += time.perf_counter() - self._inicio
        super().stopTest(test)


def main(nomes):
    suite = unittest.defaultTestLoader.loadTestsFromNames(nomes)
    corredor = unittest.TextTestRunner(stream=sys.stderr, resultclass=Resultado)
    resultado = corredor.run(suite)
    for nome, segundos in resultado.tempos.items():
        print(f"TEMPO {nome} {segundos:.3f}")
    return 0 if resultado.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
