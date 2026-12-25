import ipaddress
import re
import subprocess
import urllib.request
from collections.abc import Callable
from pathlib import Path

MOLDES = Path(__file__).parent / "nginx"
ESCUTA = re.compile(r"listen\s+(\S+:(80|443))\s*(?:ssl)?\s*;")
LISTAS_DA_CLOUDFLARE = ("https://www.cloudflare.com/ips-v4", "https://www.cloudflare.com/ips-v6")
REDE_MAIS_LARGA = {4: 8, 6: 24}
SEM_TROCA = "o nginx recusou a configuração; tudo voltou ao que era"


class NginxRecusouError(Exception):
    pass


def comando(*partes: str, entrada: str | None = None) -> bool:
    return subprocess.run(["sudo", "-n", *partes], input=entrada, text=True, check=False,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def ler_redes(texto: str) -> list[str]:
    redes = [ipaddress.ip_network(linha) for linha in texto.split()]
    if not redes or any(rede.prefixlen < REDE_MAIS_LARGA[rede.version] for rede in redes):
        raise ValueError("lista de redes estranha")
    return [str(rede) for rede in redes]


def redes_da_cloudflare() -> list[str]:
    redes = []
    try:
        for url in LISTAS_DA_CLOUDFLARE:
            pedido = urllib.request.Request(url, headers={"User-Agent": "pagina-skills"})
            with urllib.request.urlopen(pedido, timeout=15) as resposta:
                redes += ler_redes(resposta.read(20_000).decode("ascii"))
    except (OSError, ValueError):
        raise NginxRecusouError("a lista de redes da Cloudflare não veio; tente de novo") from None
    return redes


def montar_rota(porta: int, redes: list[str]) -> str:
    faixas = "\n".join(f"  set_real_ip_from {rede};" for rede in redes)
    molde = (MOLDES / "rota.conf").read_text(encoding="utf-8")
    return molde.replace("@CLOUDFLARE@", faixas).replace("@PORTA@", str(porta))


class PortaWeb:
    buscar_redes = staticmethod(redes_da_cloudflare)

    def __init__(self, dominio: str, porta: int, etc: Path = Path("/etc"), rodar: Callable = comando):
        self.dominio, self.porta, self.rodar = dominio, porta, rodar
        self.nginx = etc / "nginx"
        self.certificado = etc / "letsencrypt" / "live" / dominio
        self.trecho = self.nginx / "snippets" / "pagina-skills.conf"
        self.linha = f"  include {self.trecho};\n"
        self.raiz = Path("/var/www") / dominio
        emprestado = self.nginx / "sites-available" / dominio
        self.emprestado = emprestado if emprestado.exists() else None
        self.proprio = self.nginx / "sites-enabled" / f"zz-pagina-skills-{dominio}"

    @property
    def ligada(self) -> bool:
        if self.emprestado:
            return self.linha in self.emprestado.read_text(encoding="utf-8")
        return self.proprio.exists() and self.linha in self.proprio.read_text(encoding="utf-8")

    def tem_certificado(self) -> bool:
        return self.rodar("openssl", "x509", "-checkend", "86400", "-noout", "-in", str(self.certificado / "fullchain.pem"))

    def ligar(self) -> None:
        rota = montar_rota(self.porta, self.buscar_redes())
        if self.emprestado:
            self._ligar_no_emprestado(self.emprestado, rota)
            return
        if not self.tem_certificado():
            self._trocar({self.proprio: self.montar_site(tls=False)})
            self._pedir_certificado()
        try:
            self._trocar({self.trecho: rota, self.proprio: self.montar_site(tls=True)})
        except NginxRecusouError:
            self._tirar_site_pela_metade()
            raise

    def desligar(self) -> None:
        if self.emprestado:
            texto = self.emprestado.read_text(encoding="utf-8")
            self._trocar({self.emprestado: texto.replace(self.linha, ""), self.trecho: None})
        else:
            self._trocar({self.proprio: None, self.trecho: None})

    def _ligar_no_emprestado(self, site: Path, rota: str) -> None:
        texto = site.read_text(encoding="utf-8").replace(self.linha, "")
        com_linha = re.sub(r"(?m)^([ \t]*server_name [^\n]*\n)", lambda achado: achado[1] + self.linha, texto)
        if com_linha == texto:
            raise NginxRecusouError(f"{site.name} não tem uma linha server_name")
        self._trocar({self.trecho: rota, site: com_linha})

    def escutas(self, porta: str) -> list[str]:
        textos = [site.read_text(encoding="utf-8") for site in sorted((self.nginx / "sites-enabled").iterdir())
                  if site != self.proprio]
        return sorted({achado[0] for texto in textos for achado in ESCUTA.findall(texto) if achado[1] == porta})

    def montar_site(self, *, tls: bool) -> str:
        escutas = [f"  listen {onde};" for onde in self.escutas("80")]
        cadeado = ""
        if tls:
            escutas += [f"  listen {onde} ssl;" for onde in self.escutas("443")]
            cadeado = (f"  ssl_certificate {self.certificado}/fullchain.pem;\n"
                       f"  ssl_certificate_key {self.certificado}/privkey.pem;")
        trocas = {"@ESCUTAS@": "\n".join(escutas), "@TLS@": cadeado, "@DOMINIO@": self.dominio,
                  "@RAIZ@": str(self.raiz), "@ROTA@": self.linha if tls else ""}
        molde = (MOLDES / "site.conf").read_text(encoding="utf-8")
        for marca, valor in trocas.items():
            molde = molde.replace(marca, valor)
        return molde

    def _tirar_site_pela_metade(self) -> None:
        if not self.ligada:
            self._gravar(self.proprio, None)
            self.rodar("systemctl", "reload", "nginx")

    def _pedir_certificado(self) -> None:
        self.rodar("mkdir", "-p", str(self.raiz))
        pedido = ("certbot", "certonly", "--non-interactive", "--webroot", "-w", str(self.raiz),
                  "-d", self.dominio, "--deploy-hook", "systemctl reload nginx")
        if not self.rodar(*pedido):
            self._trocar({self.proprio: None})
            raise NginxRecusouError("o certificado não saiu; confira se o domínio já aponta para este servidor")

    def _trocar(self, arquivos: dict[Path, str | None]) -> None:
        antes = {onde: onde.read_text(encoding="utf-8") if onde.exists() else None for onde in arquivos}
        gravou = all(self._gravar(onde, texto) for onde, texto in arquivos.items())
        if gravou and self.rodar("nginx", "-t") and self.rodar("systemctl", "reload", "nginx"):
            return
        for onde, texto in antes.items():
            self._gravar(onde, texto)
        raise NginxRecusouError(SEM_TROCA)

    def _gravar(self, onde: Path, texto: str | None) -> bool:
        if texto is None:
            return self.rodar("rm", "-f", str(onde))
        return self.rodar("tee", str(onde), entrada=texto)
