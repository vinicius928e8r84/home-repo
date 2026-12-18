from scripts.video import transcricao

COMPUTE_TYPE = "int8"


def carregar(threads):
    try:
        from faster_whisper import WhisperModel
    except ImportError as erro:
        raise transcricao.ErroDeTranscricao("faltam as bibliotecas locais: pip install -r scripts/video/requirements.txt") from erro
    try:
        return WhisperModel(
            transcricao.MODELO, device="cpu", compute_type=COMPUTE_TYPE, cpu_threads=threads,
            revision=transcricao.REVISAO, local_files_only=True,
        )
    except (OSError, RuntimeError, ValueError) as erro:
        raise transcricao.ErroDeTranscricao(f"o modelo {transcricao.MODELO} não está no cache local ({erro}); {transcricao.BAIXAR}") from erro
