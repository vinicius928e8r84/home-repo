import os
import shutil
from pathlib import Path


def memoria_livre_mb():
    for linha in Path("/proc/meminfo").read_text().splitlines():
        if linha.startswith("MemAvailable:"):
            return int(linha.split()[1]) // 1024
    return 0


def quantos_clipes(fios, mem_clipe_mb, nucleos=None, livre_mb=None):
    nucleos = nucleos or os.cpu_count() or 1
    livre_mb = memoria_livre_mb() if livre_mb is None else livre_mb
    return max(1, min(nucleos // fios, livre_mb // mem_clipe_mb))


def sob_teto_de_memoria(cmd, mem_clipe_mb):
    if not shutil.which("systemd-run"):
        return cmd
    return ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={mem_clipe_mb}M", "-p", "OOMPolicy=continue"] + cmd
