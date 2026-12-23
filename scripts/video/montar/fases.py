import os
import threading
import time

from scripts.video.montar import compor, dono, mapa_pronto, motion_video

_aqui = threading.local()
_total, _trava, _instalado = {}, threading.Lock(), []
ORDEM = ["ler fonte", "cursor", "mascara", "resize", "pintor", "mapa pronto", "fundo", "compor", "codificar", "resto"]


def _soma(nome, segundos):
    f = getattr(_aqui, "f", None)
    if f is not None:
        f[nome] = f.get(nome, 0.0) + segundos


def _de_fora(nome, segundos):
    _soma(nome, segundos)
    _soma("_fora", segundos)


def cpu_do_processo(proc):
    try:
        campos = open(f"/proc/{proc.pid}/stat").read().rsplit(")", 1)[1].split()
        return (int(campos[11]) + int(campos[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError, AttributeError, TypeError):
        return 0.0


def _filho(nome, proc):
    _de_fora(nome, cpu_do_processo(proc))


def _medindo(nome, funcao):
    def medida(*a, **k):
        t = time.thread_time()
        try:
            return funcao(*a, **k)
        finally:
            _soma(nome, time.thread_time() - t)
    return medida


def _camada(funcao):
    def medida(self, quadro):
        f = getattr(_aqui, "f", None)
        if f is None:
            return funcao(self, quadro)
        dentro = f.get("cursor", 0.0) + f.get("mascara", 0.0)
        t = time.thread_time()
        try:
            return funcao(self, quadro)
        finally:
            _soma("resize", time.thread_time() - t - (f.get("cursor", 0.0) + f.get("mascara", 0.0) - dentro))
    return medida


def _base_quadro(funcao):
    def medida(self, t, s):
        return _medindo("mapa pronto" if self.pronto else "fundo", funcao)(self, t, s)
    return medida


def _fechando(nome, funcao, onde):
    def medida(self, *a, **k):
        _filho(nome, onde(self))
        return funcao(self, *a, **k)
    return medida


def _fechando_rgb(orig):
    def medida(proc):
        _filho("ler fonte", proc)
        return orig(proc)
    return medida


def _codificador(funcao):
    def medida(*a, **k):
        proc = funcao(*a, **k)
        esperar = proc.wait

        def wait(*b, **c):
            if getattr(_aqui, "f", None) is None:
                return esperar(*b, **c)
            _, status, uso = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
            _de_fora("codificar", uso.ru_utime + uso.ru_stime)
            return proc.returncode
        proc.wait = wait
        return proc
    return medida


def _gravar(funcao):
    def medida(P, p, destino):
        _aqui.f, _aqui.inicio = {}, time.thread_time()
        try:
            return funcao(P, p, destino)
        finally:
            f = _aqui.f
            fora = f.pop("_fora", 0.0)
            f["resto"] = max(0.0, time.thread_time() - _aqui.inicio - (sum(f.values()) - fora))
            _aqui.f = None
            with _trava:
                for k, v in f.items():
                    _total[k] = _total.get(k, 0.0) + v
                _total["quadros"] = _total.get("quadros", 0) + p["n"]
    return medida


def instalar(destino):
    if not _instalado:
        _instalar()
    destino["gravar_mapa"] = compor.gravar_mapa


def _instalar():
    _instalado.append(1)
    compor.ler_rgb = _medindo("ler fonte", compor.ler_rgb)
    compor.compor = _medindo("compor", compor.compor)
    compor.fechar_rgb = _fechando_rgb(compor.fechar_rgb)
    compor._codificador = _codificador(compor._codificador)
    compor.Base.quadro = _base_quadro(compor.Base.quadro)
    dono.tirar_cursor = _medindo("cursor", dono.tirar_cursor)
    dono.mascara = _medindo("mascara", dono.mascara)
    dono.silhueta = _medindo("mascara", dono.silhueta)
    dono._mascara_cheia = _medindo("mascara", dono._mascara_cheia)
    dono.Dono.camada = _camada(dono.Dono.camada)
    motion_video.Pintor.camadas = _medindo("pintor", motion_video.Pintor.camadas)
    motion_video.Leitor.fechar = _fechando("pintor", motion_video.Leitor.fechar, lambda s: s.proc)
    mapa_pronto.MapaPronto.fechar = _fechando("mapa pronto", mapa_pronto.MapaPronto.fechar, lambda s: s.proc)
    compor.gravar_mapa = _gravar(compor.gravar_mapa)


def tabela():
    n = _total.get("quadros", 0)
    if not n:
        return ""
    soma = sum(_total.get(k, 0.0) for k in ORDEM)
    linhas = [f"CPU por fase do clipe de mapa ({n} quadros, {soma:.1f} CPU-s, {soma / n:.3f} CPU-s por quadro):"]
    linhas += [f"  {k:12s} {_total.get(k, 0.0):8.1f} s  {_total.get(k, 0.0) / n:.4f} s/quadro  {_total.get(k, 0.0) / soma * 100:4.1f}%" for k in ORDEM]
    return "\n".join(linhas)


def colher():
    with _trava:
        parte = dict(_total)
        _total.clear()
    return parte


def somar(parte):
    with _trava:
        for k, v in parte.items():
            _total[k] = _total.get(k, 0) + v


def zerar():
    with _trava:
        _total.clear()
