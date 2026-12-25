import json
import subprocess
from pathlib import Path

APARELHOS = ("iOS", "macOS", "windows", "android")


def quem_abriu(cliente, porta):
    alvo = [f"0100007F:{cliente[1]:04X}", f"0100007F:{porta:04X}"]
    for linha in Path("/proc/net/tcp").read_text(encoding="ascii").splitlines():
        campos = linha.split()
        if campos[1:3] == alvo and campos[3] == "01" and campos[9] != "0":
            return int(campos[7])
    return None


def ler_rede():
    comando = ["tailscale", "status", "--json"]
    rede = json.loads(subprocess.run(comando, capture_output=True, timeout=10, check=True).stdout)
    eu = rede["Self"]["UserID"]
    meus = [no for no in (rede.get("Peer") or {}).values() if no["UserID"] == eu and not no.get("Tags")]
    aparelhos = {ip: no["OS"] for no in meus for ip in no.get("TailscaleIPs") or []}
    return rede["User"][str(eu)]["LoginName"], aparelhos


def e_o_dono(pedido):
    logins = pedido.headers.get_all("Tailscale-User-Login") or []
    ips = pedido.headers.get_all("X-Forwarded-For") or []
    if len(logins) != 1 or len(ips) != 1 or quem_abriu(pedido.client_address, pedido.server.server_port) != 0:
        return False
    try:
        login, aparelhos = ler_rede()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return False
    return logins[0] == login and aparelhos.get(ips[0].strip()) in APARELHOS
