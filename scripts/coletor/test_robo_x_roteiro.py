import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from scripts.coletor import robo_x

PWSH = os.environ.get("ROBO_PWSH") or shutil.which("pwsh")
FALSO = r"""
Add-Type @'
using System; using System.Collections.Generic; using System.IO;
public class E {
  public static uint quieto = 3600000, marca = 1;
  public static uint Ultimo(){ return marca; }
  public static uint Parado(){ return quieto; }
  public static bool IsIconic(IntPtr h){ return false; }
  public static bool ShowWindow(IntPtr h, int c){ return true; }
}
namespace System.Windows.Automation {
  public enum TreeScope { Children, Descendants }
  public class Condition { public static Condition TrueCondition = new Condition(); }
  public class PropertyCondition : Condition { public object Valor; public PropertyCondition(object p, object v){ Valor = v; } }
  public class ControlType { public string ProgrammaticName; public ControlType(string n){ ProgrammaticName = "ControlType." + n; } public static ControlType Document = new ControlType("Document"); }
  public class Info { public string Name = "", LocalizedControlType = ""; public ControlType ControlType; public bool IsOffscreen; public int NativeWindowHandle; }
  public class Padrao {
    public AutomationElement De;
    public Padrao(AutomationElement de){ De = de; }
    public Padrao Current { get { return this; } }
    public string Value { get { return De.Valor; } }
    public void Invoke(){ De.Tocar("invoke"); }
    public void Select(){ De.Tocar("select"); }
    public void ScrollIntoView(){ De.Ir(De.Rola); }
  }
  public class InvokePattern { public static string Pattern = "invoke"; }
  public class SelectionItemPattern { public static string Pattern = "select"; }
  public class ScrollItemPattern { public static string Pattern = "rolar"; }
  public class ValuePattern { public static string Pattern = "valor"; }
  public class AutomationElement {
    public static AutomationElement RootElement;
    public static object ControlTypeProperty = "tipo";
    public static Dictionary<string, AutomationElement> Telas = new Dictionary<string, AutomationElement>();
    public static string Atual, Registro;
    static int proximo = 0;
    public Info Current = new Info();
    public string Valor = "", Vai = "", Rola = "";
    public bool Dono;
    public List<AutomationElement> Filhos = new List<AutomationElement>();
    int numero = ++proximo;
    bool documento { get { return Current.ControlType.ProgrammaticName == "ControlType.Document"; } }
    List<AutomationElement> Dentro { get { return documento ? Telas[Atual].Filhos : Filhos; } }
    public List<AutomationElement> FindAll(TreeScope escopo, Condition c){
      var achados = new List<AutomationElement>();
      foreach(var f in Dentro){
        var p = c as PropertyCondition;
        if(p == null || f.Current.ControlType.ProgrammaticName == ((ControlType)p.Valor).ProgrammaticName) achados.Add(f);
        if(escopo == TreeScope.Descendants) achados.AddRange(f.FindAll(escopo, c));
      }
      return achados;
    }
    public int[] GetRuntimeId(){ return new int[]{ numero }; }
    public bool TryGetCurrentPattern(string nome, out object o){
      o = new Padrao(this);
      if(nome == "valor"){ if(documento) Valor = Telas[Atual].Valor; return Valor != ""; }
      if(nome == "invoke") return Current.ControlType.ProgrammaticName != "ControlType.TabItem";
      return true;
    }
    public void Tocar(string como){ File.AppendAllText(Registro, Current.Name + "\n"); if(Dono) E.marca++; Ir(Vai); }
    public void Ir(string tela){ if(tela != "") Atual = tela; }
  }
}
'@
function Start-Sleep {}
function Get-ScheduledTask { if($env:FALSO_POST){ 1 } }
function no($d){
  $x=New-Object System.Windows.Automation.AutomationElement
  $x.Current.ControlType=New-Object System.Windows.Automation.ControlType($d.t)
  $x.Current.Name=[string]$d.n; $x.Current.LocalizedControlType=[string]$d.loc
  $x.Valor=[string]$d.v; $x.Vai=[string]$d.vai; $x.Rola=[string]$d.rola; $x.Dono=[bool]$d.dono
  foreach($f in $d.f){ $x.Filhos.Add((no $f)) }
  $x
}
$pagina=Get-Content -Raw -Encoding utf8 $env:FALSO_PAGINA | ConvertFrom-Json
[E]::quieto=[uint32]$pagina.parado
[System.Windows.Automation.AutomationElement]::Registro=$env:FALSO_REGISTRO
foreach($t in $pagina.telas.PSObject.Properties){
  $tela=no @{t='Group'; v=$t.Value.url; f=$t.Value.f}
  [System.Windows.Automation.AutomationElement]::Telas[$t.Name]=$tela
}
[System.Windows.Automation.AutomationElement]::Atual='inicio'
$janela=no @{t='Window'; n=$pagina.titulo; f=@(@{t='Text'; n='Private'}, @{t='Document'})}
[System.Windows.Automation.AutomationElement]::RootElement=no @{t='Pane'; f=@()}
[System.Windows.Automation.AutomationElement]::RootElement.Filhos.Add($janela)
"""
AGORA = datetime(2026, 12, 27, 9, 30, tzinfo=UTC)


def el(tipo, nome="", **resto):
    return {"t": tipo, "n": nome, **resto}


def artigo(numero, autor="outra", texto="um post", **resto):
    filhos = [
        el("Hyperlink", "1h", v=f"https://x.com/{autor}/status/{numero}"),
        el("Text", texto),
        el("Button", "Reply", dono=False),
        el("Button", "Like"),
        el("Button", "Repost"),
        el("Button", "Follow"),
    ]
    return el("Group", loc="article", f=filhos, **resto)


def nav(perfil="fromvinicius", dono=False):
    return [
        el("Hyperlink", "Profile", v=f"https://x.com/{perfil}"),
        el("Hyperlink", "Home", vai="inicio"),
        el("Hyperlink", "Bookmarks", vai="salvos", dono=dono),
        el("Hyperlink", "Notifications (3 unread)", vai="avisos"),
        el("Hyperlink", "Messages (2 unread)", vai="inicio"),
        el("Button", "Post"),
        el("Button", "Follow"),
    ]


def pagina(salvos=3, seguindo=50, parado=3600000, **troca):
    menu = nav(troca.get("perfil", "fromvinicius"), troca.get("dono", False))
    extra = troca.get("extra", [])
    aba = el("TabItem", "Following", vai="seguindo")
    telas = {
        "inicio": ("home", [*menu, aba, *extra]),
        "salvos": (troca.get("url_salvos", "i/bookmarks"), [*menu, *[artigo(900000 - n) for n in range(salvos)]]),
        "seguindo": ("home", [*menu, aba, el("MenuItem", "Recent"), *[artigo(800000 - n) for n in range(seguindo)]]),
        "avisos": ("notifications", [*menu, el("Group", "Someone liked your post"), el("ListItem", "New post notifications for A and 2 others", vai="marcados")]),
        "marcados": ("i/timeline", [*menu, artigo(700000, "marcada")]),
    }
    return {
        "titulo": "Home / X - Opera",
        "parado": parado,
        "telas": {nome: {"url": f"https://x.com/{url}", "f": filhos} for nome, (url, filhos) in telas.items()},
    }


@unittest.skipUnless(PWSH, "sem pwsh")
class Roteiro(unittest.TestCase):
    def rodar(self, falsa, conhecidos=(), post=False):
        with tempfile.TemporaryDirectory() as raiz:
            raiz = Path(raiz)
            (raiz / "Downloads/robo").mkdir(parents=True)
            (raiz / "pagina.json").write_text(json.dumps(falsa), encoding="utf-8")
            (raiz / "rodar.ps1").write_text(FALSO + robo_x.roteiro(list(conhecidos)), encoding="utf-8-sig")
            ambiente = os.environ | {"USERPROFILE": str(raiz), "FALSO_PAGINA": str(raiz / "pagina.json"), "FALSO_REGISTRO": str(raiz / "toques")}
            ambiente.pop("FALSO_POST", None)
            if post:
                ambiente["FALSO_POST"] = "1"
            feito = subprocess.run([PWSH, "-NoProfile", "-File", str(raiz / "rodar.ps1")], env=ambiente, check=False, capture_output=True, text=True, timeout=120)
            saida = raiz / "Downloads/robo/coleta-saida.txt"
            self.assertTrue(saida.exists(), feito.stderr + feito.stdout)
            toques = (raiz / "toques").read_text(encoding="utf-8").splitlines() if (raiz / "toques").exists() else []
            return robo_x.ler_saida(saida.read_text(encoding="utf-8-sig")), toques

    def test_so_toca_o_que_e_de_ler_e_respeita_os_tetos(self):
        (resultado, motivo, linhas), toques = self.rodar(pagina(salvos=30))
        self.assertEqual((resultado, motivo), ("ok", ""), linhas[:3])
        self.assertEqual(toques, ["Bookmarks", "Home", "Following", "Following", "Recent", "Notifications (3 unread)", "New post notifications for A and 2 others", "Home"])
        lidos = robo_x.itens(linhas, AGORA)
        self.assertEqual({s: sum(i["secao"] == s for i in lidos) for s in robo_x.TETOS}, {"bookmarks": 20, "seguindo": 40, "marcados": 1})

    def test_para_no_primeiro_bookmark_conhecido(self):
        (resultado, _, linhas), _ = self.rodar(pagina(salvos=10), conhecidos=["899998"])
        self.assertEqual(resultado, "ok")
        self.assertEqual([i["id"] for i in robo_x.itens(linhas, AGORA) if i["secao"] == "bookmarks"], ["x-robo:bookmarks:900000", "x-robo:bookmarks:899999"])

    def test_aviso_captcha_limite_e_login_param_sem_tocar_em_nada(self):
        for extra, codigo in ((el("Text", "Complete the captcha"), "alerta"), (el("Text", "Rate limit exceeded"), "alerta"), (el("Button", "Log in"), "login")):
            (resultado, motivo, _), toques = self.rodar(pagina(extra=[extra]))
            self.assertEqual((resultado, motivo, toques), ("parou", robo_x.PAREI[codigo], []))

    def test_palavra_de_alerta_dentro_de_post_alheio_e_so_texto(self):
        falsa = pagina()
        falsa["telas"]["salvos"]["f"].append(artigo(950000, texto="captcha, rate limit, Log in"))
        self.assertEqual(self.rodar(falsa)[0][0], "ok")

    def test_tela_desconhecida_para(self):
        (resultado, motivo, _), toques = self.rodar(pagina(url_salvos="i/flow/signup"))
        self.assertEqual((resultado, motivo, toques), ("parou", robo_x.PAREI["tela"], ["Bookmarks"]))

    def test_outra_conta_para_sem_tocar(self):
        (resultado, motivo, _), toques = self.rodar(pagina(perfil="outraconta"))
        self.assertEqual((resultado, motivo, toques), ("parou", robo_x.PAREI["conta"], []))

    def test_pc_em_uso_ou_post_rodando_nao_toca(self):
        for falsa, post, codigo in ((pagina(parado=1000), False, "uso"), (pagina(), True, "post")):
            (resultado, motivo, _), toques = self.rodar(falsa, post=post)
            self.assertEqual((resultado, motivo, toques), ("pulado", robo_x.ESPERA[codigo], []))

    def test_ele_voltou_no_meio_larga(self):
        (resultado, motivo, _), toques = self.rodar(pagina(dono=True))
        self.assertEqual((resultado, motivo, toques), ("pulado", robo_x.ESPERA["voltou"], ["Bookmarks"]))


class SemEntrada(unittest.TestCase):
    def test_o_roteiro_nao_tem_como_escrever_nem_usar_mouse_ou_teclado(self):
        texto = robo_x.roteiro([])
        for proibido in ("SendKeys", "SetValue", "mouse_event", "keybd_event", "SendInput", "SetCursorPos", "SetForegroundWindow", "SetFocus", "TogglePattern"):
            self.assertNotIn(proibido, texto)

    def test_so_numeros_entram_no_roteiro(self):
        self.assertIn("$conhecidos=@('123')\n", robo_x.roteiro(["123", "1'); Remove-Item x #"]))


if __name__ == "__main__":
    unittest.main()
