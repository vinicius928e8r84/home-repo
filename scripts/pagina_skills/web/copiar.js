const { document, navigator, getSelection } = globalThis;
const aviso = document.querySelector('.aviso');

document.addEventListener('click', async ({ target }) => {
  if (!target.matches('.comando button')) return;
  const codigo = target.previousElementSibling;
  try {
    await navigator.clipboard.writeText(codigo.textContent);
    target.textContent = 'Copied';
  } catch {
    getSelection().selectAllChildren(codigo);
    target.textContent = 'Selected';
  }
  aviso.textContent = target.textContent;
  setTimeout(() => { target.textContent = 'Copy'; aviso.textContent = ''; }, 2000);
});
