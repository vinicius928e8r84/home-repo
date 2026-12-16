import importlib.util
import os
import unittest

TEM_NUMPY = importlib.util.find_spec("numpy") is not None
NO_CI = bool(os.environ.get("CI"))


def exige_numpy(classe):
    if NO_CI:
        return classe
    return unittest.skipUnless(TEM_NUMPY, "precisa de numpy (pip install -r scripts/video/requirements-montar.txt)")(classe)
