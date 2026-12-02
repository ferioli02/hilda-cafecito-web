// Pantalla de Promos.

// 3. Promos
async function loadAdminPromos() {
  try {
    const res = await fetch('/api/promociones?solo_activas=false');
    const promos = await res.json();
    const grid = document.getElementById('adminPromosGrid');

    if (promos.length === 0) {
      grid.innerHTML = '<p class="text-xs text-gray-500 py-6">No hay promociones creadas.</p>';
      return;
    }

    grid.innerHTML = promos.map(pr => `
      <div class="bg-white p-4 rounded-3xl border border-brand-pinkMuted shadow-xs flex flex-col justify-between">
        <div>
          <div class="flex items-center justify-between mb-1">
            <span class="bg-brand-pinkLight text-brand-pinkDark text-[9px] font-extrabold px-2 py-0.5 rounded-full">${pr.descuento_texto}</span>
            <span class="text-[10px] font-bold ${pr.activa ? 'text-emerald-700' : 'text-gray-400'}">${pr.activa ? '● Activa' : 'Pausada'}</span>
          </div>
          <h4 class="font-serif font-bold text-sm text-brand-greenDark">${pr.titulo}</h4>
          <p class="text-xs text-gray-600 mt-1">${pr.descripcion}</p>
        </div>
        <div class="mt-3 pt-2 border-t border-brand-pinkLight flex justify-end">
          <button onclick="togglePromo(${pr.id}, ${pr.activa ? 0 : 1})" class="px-3 py-1.5 rounded-xl text-xs font-bold ${pr.activa ? 'bg-rose-50 text-rose-700' : 'bg-emerald-50 text-emerald-700'}">
            ${pr.activa ? 'Desactivar' : 'Activar ✨'}
          </button>
        </div>
      </div>
    `).join('');
  } catch (e) { console.error(e); }
  lucide.createIcons();
}

function openPromoModal() { document.getElementById('promoModal').classList.remove('hidden'); }
function closePromoModal() { document.getElementById('promoModal').classList.add('hidden'); }

async function savePromo(e) {
  e.preventDefault();
  const data = {
    titulo: document.getElementById('promoTitle').value.trim(),
    descuento_texto: document.getElementById('promoBadge').value.trim() || 'PROMO ESPECIAL',
    descripcion: document.getElementById('promoDesc').value.trim()
  };
  const res = await adminFetch('/api/promociones', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
  if (!res.ok) return;
  closePromoModal();
  loadAdminPromos();
}

async function togglePromo(id, activa) {
  await adminFetch(`/api/promociones/${id}/toggle?activa=${activa}`, { method: 'PATCH' });
  loadAdminPromos();
}
