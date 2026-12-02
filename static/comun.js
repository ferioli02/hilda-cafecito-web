// Funciones que usan las dos páginas (el menú público y el panel).
// Va en un archivo aparte para que haya una sola copia: si se corrige algo acá, se corrige en las dos.

// Escapa texto que viene de clientes (nombre, comentarios, notas) antes de
// insertarlo con innerHTML, para evitar XSS persistente.
function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
