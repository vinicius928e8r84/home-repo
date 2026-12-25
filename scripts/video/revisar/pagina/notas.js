var R = globalThis.R || (globalThis.R = {});

var lista = [];
var apagada = null;
var contador = 0;
var mexida = false;

function novoId() {
  contador += 1;
  return 'm' + Date.now().toString(36) + contador;
}

function chaveDeOrdem(nota) {
  return nota.t == null ? Number.MAX_VALUE : nota.t;
}

function ordenar() {
  lista.sort((a, b) => chaveDeOrdem(a) - chaveDeOrdem(b));
}

function avisarMudanca() {
  R.guarda.guardar(lista);
  R.avisar('notas', lista);
}

function carregar(estado) {
  lista = estado ? R.copia(estado.notas) : R.copia(R.dados.notas);
  ordenar();
  R.avisar('notas', lista);
}

function trocarTodas(novas) {
  lista = R.copia(novas);
  mexida = true;
  ordenar();
  avisarMudanca();
}

function achar(id) {
  return lista.find((nota) => nota.id === id) || null;
}

function por(nota) {
  const pronta = { ...nota, id: nota.id || novoId() };
  const posicao = lista.findIndex((n) => n.id === pronta.id);
  if (posicao >= 0) lista[posicao] = pronta;
  else lista.push(pronta);
  mexida = true;
  ordenar();
  avisarMudanca();
  return pronta;
}

function tirar(id) {
  apagada = achar(id);
  lista = lista.filter((nota) => nota.id !== id);
  mexida = true;
  avisarMudanca();
  return apagada;
}

function desfazer() {
  if (!apagada) return;
  lista.push(apagada);
  apagada = null;
  ordenar();
  avisarMudanca();
}

function fechada(nota) {
  return Boolean(nota.medida) && nota.veredito !== 'errado';
}

function conta(nota) {
  if (fechada(nota)) return false;
  if (nota.ia) return nota.veredito === 'ok';
  if (nota.de) return nota.veredito === 'errado';
  return true;
}

function decidir(id, veredito) {
  const nota = achar(id);
  if (nota) por({ ...nota, veredito });
}

R.notas = {
  todas: () => lista,
  fechada,
  contam: () => lista.filter(conta),
  decidir,
  achar,
  por,
  tirar,
  desfazer,
  carregar,
  trocar: trocarTodas,
  mexida: () => mexida,
};
