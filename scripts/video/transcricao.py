import wave

MODELO = "large-v3-turbo"
REPOSITORIO = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
REVISAO = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
BAIXAR = (
    "baixe o modelo uma vez, com rede: python -c \"from faster_whisper.utils import download_model; "
    f"download_model('{MODELO}', revision='{REVISAO}')\""
)
THREADS = 2
COMPUTE_TYPE = "float32"
LINGUA = "en"
VOCABULARIO = (
    "Software Factory, PerpetualMiner, HITL, AFK, slop cannon, agents, triggers, brakes, "
    "deep module, shallow module, interface, implementation, deletion test, caller, GitHub Actions. "
    "Um, uh, so, okay."
)
VAD = {"min_silence_duration_ms": 300, "speech_pad_ms": 200}


class ErroDeTranscricao(Exception):
    pass


def carregar_modelo(threads, compute_type=COMPUTE_TYPE):
    from scripts.video import transcricao_pc

    return transcricao_pc.escolher(REPOSITORIO, REVISAO, lambda: carregar_local(threads, compute_type))


def carregar_local(threads, compute_type):
    try:
        from faster_whisper import WhisperModel
    except ImportError as erro:
        raise ErroDeTranscricao(
            "faltam as bibliotecas locais: pip install -r scripts/video/requirements.txt (faster-whisper e praat-parselmouth)"
        ) from erro
    try:
        return WhisperModel(
            MODELO, device="cpu", compute_type=compute_type, cpu_threads=threads, revision=REVISAO, local_files_only=True,
        )
    except (OSError, RuntimeError, ValueError) as erro:
        raise ErroDeTranscricao(
            f"o modelo {MODELO} na revisão {REVISAO} não está no cache local ({erro}); {BAIXAR}"
        ) from erro


def ler_wav(caminho):
    import numpy

    with wave.open(caminho) as arquivo:
        bruto = arquivo.readframes(arquivo.getnframes())
    return numpy.frombuffer(bruto, dtype=numpy.int16).astype(numpy.float32) / 32768


def palavra_do_modelo(palavra, deslocamento):
    return {
        "inicio": round(palavra.start + deslocamento, 3),
        "fim": round(palavra.end + deslocamento, 3),
        "palavra": palavra.word.strip(),
        "certeza": round(palavra.probability, 3),
    }


def transcrever(motor, caminho_wav, deslocamento=0.0):
    try:
        segmentos, _ = motor.transcribe(
            ler_wav(caminho_wav), language=LINGUA, word_timestamps=True, condition_on_previous_text=False,
            vad_filter=True, vad_parameters=VAD, beam_size=1, temperature=0.0,
            compression_ratio_threshold=None, initial_prompt=VOCABULARIO,
        )
        return [palavra_do_modelo(p, deslocamento) for s in segmentos for p in (s.words or [])]
    except (OSError, RuntimeError, ValueError) as erro:
        raise ErroDeTranscricao(f"o faster-whisper falhou em {caminho_wav}: {erro}") from erro
