// Pantallas de Equipo (empleados y permisos) y Clientes registrados.

let registeredUsersData = [];

// 5. Equipo (RBAC)
async function loadAdminEmpleados() {
  try {
    const res = await adminFetch('/api/empleados');
    if (!res.ok) return;
    const emps = await res.json();
    const grid = document.getElementById('adminEmpleadosGrid');

    grid.innerHTML = emps.map(e => `
      <div class="bg-white p-4 rounded-3xl border border-brand-pinkMuted shadow-xs flex flex-col justify-between">
        <div>
          <div class="flex items-center justify-between mb-1">
            <span class="bg-brand-greenLight text-brand-greenDark text-[9px] font-extrabold px-2 py-0.5 rounded-full uppercase">${e.rol}</span>
            ${e.id === 1 ? '<span class="text-[10px] text-amber-600 font-bold">Principal</span>' : `
              <button onclick="deleteEmpleado(${e.id})" class="text-rose-500 hover:text-rose-700 text-xs font-bold">Eliminar</button>
            `}
          </div>
          <h4 class="font-serif font-bold text-sm text-brand-greenDark mt-1">${e.nombre}</h4>
          <p class="text-xs text-gray-500 font-mono">@${e.usuario}</p>

          <div class="mt-3 text-[11px] text-gray-600 space-y-1 bg-brand-pinkLight/40 p-2 rounded-xl">
            ${e.id === 1 ? `
              <div>${e.permiso_stock ? '✅' : '❌'} Control de Stock</div>
              <div>${e.permiso_resenas ? '✅' : '❌'} Responder Reseñas</div>
              <div>${e.permiso_precios ? '✅' : '❌'} Editar Precios/Catálogo</div>
              <div>${e.permiso_metricas ? '✅' : '❌'} Ver Métricas de Dinero</div>
            ` : `
              <div class="cursor-pointer hover:opacity-60" title="Click para cambiar" onclick="togglePermiso(${e.id}, 'permiso_stock', ${e.permiso_stock})">${e.permiso_stock ? '✅' : '❌'} Control de Stock</div>
              <div class="cursor-pointer hover:opacity-60" title="Click para cambiar" onclick="togglePermiso(${e.id}, 'permiso_resenas', ${e.permiso_resenas})">${e.permiso_resenas ? '✅' : '❌'} Responder Reseñas</div>
              <div class="cursor-pointer hover:opacity-60" title="Click para cambiar" onclick="togglePermiso(${e.id}, 'permiso_precios', ${e.permiso_precios})">${e.permiso_precios ? '✅' : '❌'} Editar Precios/Catálogo</div>
              <div class="cursor-pointer hover:opacity-60" title="Click para cambiar" onclick="togglePermiso(${e.id}, 'permiso_metricas', ${e.permiso_metricas})">${e.permiso_metricas ? '✅' : '❌'} Ver Métricas de Dinero</div>
            `}
          </div>
        </div>
      </div>
    `).join('');
  } catch(err) { console.error(err); }
  lucide.createIcons();
}

function openEmpleadoModal() { document.getElementById('empleadoModal').classList.remove('hidden'); }
function closeEmpleadoModal() { document.getElementById('empleadoModal').classList.add('hidden'); }

async function saveEmpleado(e) {
  e.preventDefault();
  const data = {
    nombre: document.getElementById('empNombre').value.trim(),
    usuario: document.getElementById('empUsuario').value.trim(),
    password: document.getElementById('empPassword').value.trim(),
    rol: 'empleado',
    permiso_stock: document.getElementById('permStock').checked ? 1 : 0,
    permiso_resenas: document.getElementById('permResenas').checked ? 1 : 0,
    permiso_precios: document.getElementById('permPrecios').checked ? 1 : 0,
    permiso_metricas: document.getElementById('permMetricas').checked ? 1 : 0
  };

  const res = await adminFetch('/api/empleados', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });

  if (res.ok) {
    closeEmpleadoModal();
    loadAdminEmpleados();
  } else if (res.status !== 403) {
    const errData = await res.json().catch(() => ({}));
    alert(errData.detail || 'Error: el nombre de usuario ya existe.');
  }
}

async function deleteEmpleado(id) {
  if (confirm('¿Estás seguro de eliminar este acceso de empleado?')) {
    await adminFetch(`/api/empleados/${id}`, { method: 'DELETE' });
    loadAdminEmpleados();
  }
}

async function togglePermiso(empleadoId, campo, valorActual) {
  const nuevoValor = valorActual ? 0 : 1;
  await adminFetch(`/api/empleados/${empleadoId}/permisos`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ [campo]: nuevoValor })
  });
  loadAdminEmpleados();
}

// 6. Usuarios
async function loadAdminUsuarios() {
  try {
    const res = await adminFetch('/api/usuarios');
    if (!res.ok) return;
    registeredUsersData = await res.json();
    const tbody = document.getElementById('adminUsersTableBody');

    if (registeredUsersData.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" class="p-4 text-center text-gray-400">No hay clientes registrados aún.</td></tr>';
      return;
    }

    tbody.innerHTML = registeredUsersData.map(u => `
      <tr class="hover:bg-brand-pinkLight/40">
        <td class="p-3 font-bold text-brand-greenDark">#${u.id}</td>
        <td class="p-3 font-semibold">${u.nombre}</td>
        <td class="p-3">${u.email}</td>
        <td class="p-3 font-bold text-emerald-800">${u.telefono || '-'}</td>
        <td class="p-3 font-bold text-brand-pinkDark">${u.cupon_bienvenida || '-'}</td>
        <td class="p-3 text-gray-400 text-[11px]">${u.created_at}</td>
      </tr>
    `).join('');
  } catch (e) { console.error(e); }
  lucide.createIcons();
}

function copyWhatsappList() {
  const phones = registeredUsersData
    .map(u => u.telefono ? u.telefono.replace(/[^0-9]/g, '') : '')
    .filter(t => t.length >= 8);

  if (phones.length === 0) {
    alert('No hay números de teléfono registrados todavía.');
    return;
  }

  const text = phones.join(', ');
  navigator.clipboard.writeText(text);
  const btn = document.getElementById('copyWppBtnText');
  btn.innerText = '¡Copiados al portapapeles!';
  setTimeout(() => btn.innerText = 'Copiar Teléfonos', 3000);
}
