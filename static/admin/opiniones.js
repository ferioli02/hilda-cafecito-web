// Pantalla de Reseñas: aprobar, ocultar y responder opiniones.

    // 4. Opiniones
  async function loadAdminOpiniones() {
  try {
    const res = await adminFetch('/api/admin/opiniones');
    if (!res.ok) return;
    const ops = await res.json();
    const list = document.getElementById('adminReviewsList');

    if (ops.length === 0) {
      list.innerHTML = '<p class="text-xs text-gray-500 py-6">No hay reseñas aún.</p>';
      return;
    }

    list.innerHTML = ops.map(op => `
      <div class="bg-white p-4 rounded-3xl border border-brand-pinkMuted shadow-xs flex flex-col justify-between gap-3">
        <div class="flex items-start justify-between gap-4">
          <div>
            <div class="flex items-center gap-2 mb-1">
              <span class="font-bold text-xs text-brand-greenDark">${escapeHtml(op.cliente_nombre)}</span>
              <span class="text-amber-500 text-xs">★ ${op.calificacion}/5</span>
              ${op.destacada ? '<span class="bg-brand-pinkMuted text-brand-pinkDark text-[9px] font-extrabold px-2 py-0.5 rounded-full">Destacada</span>' : ''}
            </div>
            <p class="text-xs text-brand-dark leading-relaxed">"${escapeHtml(op.comentario)}"</p>
            <span class="text-[10px] text-gray-400 mt-1 block">${op.fecha}</span>

            ${op.respuesta_oficial ? `
              <div class="mt-2 p-2 bg-emerald-50 rounded-xl border border-emerald-200 text-xs text-emerald-900">
                <strong>Respuesta Oficial (Hilda ✔️):</strong> ${escapeHtml(op.respuesta_oficial)}
              </div>
            ` : ''}
          </div>
          <button onclick="toggleDestacarOpinion(${op.id}, ${op.destacada ? 0 : 1})" class="px-2.5 py-1.5 rounded-xl text-xs font-bold bg-brand-pinkLight hover:bg-brand-pinkMuted text-brand-pinkDark shrink-0">
            ${op.destacada ? 'Quitar Destacada' : 'Destacar ★'}
          </button>
        </div>

        <!-- Formulario para responder como Hilda Oficial -->
        <div class="pt-2 border-t border-brand-pinkLight flex items-center gap-2">
          <input type="text" id="respInput-${op.id}" placeholder="Escribir respuesta oficial como Hilda Cafecito ✔️..." class="flex-1 bg-brand-pinkLight/40 text-xs px-3 py-1.5 rounded-xl border border-brand-pinkMuted">
          <button onclick="enviarRespuestaOficial(${op.id})" class="px-3 py-1.5 rounded-xl bg-brand-greenDark hover:bg-brand-greenAccent text-white text-xs font-bold shrink-0">
            Responder ✔️
          </button>
        </div>
      </div>
    `).join('');
  } catch (e) { console.error(e); }
  lucide.createIcons();
}

async function enviarRespuestaOficial(id) {
  const input = document.getElementById(`respInput-${id}`);
  const texto = input.value.trim();
  if (!texto) return;

  const res = await adminFetch(`/api/opiniones/${id}/responder`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ respuesta: texto, respondido_por: 'Hilda Cafecito ✔️' })
  });
  if (!res.ok) return;

  input.value = '';
  loadAdminOpiniones();
}
