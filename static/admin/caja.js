// Pantalla de Caja: abrir, cerrar e historial de cierres.
// La venta de mostrador está en la misma pestaña, pero su código vive en mostrador.js.

// ===== CAJA & VENTA MOSTRADOR =====

async function loadCajaView() {
  await cargarEstadoCaja();
  await cargarHistorialCaja();
  try {
    const res = await fetch('/api/productos?solo_disponibles=true');
    mostradorProductosCache = await res.json();
    renderMostradorProductos();
  } catch (e) { console.error('Error al cargar productos para mostrador:', e); }
  renderCarritoMostrador();
  lucide.createIcons();
}

async function cargarEstadoCaja() {
  try {
    const res = await adminFetch('/api/caja/actual');
    const data = await res.json();
    const btnAbrir = document.getElementById('btnAbrirCaja');
    const btnCerrar = document.getElementById('btnCerrarCaja');
    const resumen = document.getElementById('cajaResumenActual');
    if (data.abierta) {
      document.getElementById('cajaEstadoTexto').innerText = `Caja abierta desde ${data.fecha_apertura}`;
      btnAbrir.classList.add('hidden');
      btnCerrar.classList.remove('hidden');
      resumen.classList.remove('hidden');
      document.getElementById('cajaKpiPedidos').innerText = data.total_pedidos || 0;
      document.getElementById('cajaKpiTotal').innerText = `$${(data.total_ingresos || 0).toLocaleString('es-AR')}`;
      const porMedio = data.por_medio_pago || {};
      document.getElementById('cajaPorMedioPago').innerHTML = Object.keys(porMedio).length
        ? Object.entries(porMedio).map(([medio, total]) => `
            <span class="inline-block mr-3 text-xs"><strong>${escapeHtml(medio)}:</strong> $${total.toLocaleString('es-AR')}</span>
          `).join('')
        : '<span class="text-xs text-gray-400">Todavía no hay ventas en esta caja.</span>';
    } else {
      document.getElementById('cajaEstadoTexto').innerText = 'No hay ninguna caja abierta.';
      btnAbrir.classList.remove('hidden');
      btnCerrar.classList.add('hidden');
      resumen.classList.add('hidden');
    }
  } catch (e) { console.error('Error al cargar estado de caja:', e); }
}

async function abrirCaja() {
  try {
    const res = await adminFetch('/api/caja/abrir', { method: 'POST' });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || 'No se pudo abrir la caja.');
      return;
    }
    await cargarEstadoCaja();
  } catch (e) { alert('Error de conexión al abrir la caja.'); }
}

async function cerrarCaja() {
  if (!confirm('¿Cerrar la caja? Se guarda un resumen con los totales de este turno.')) return;
  try {
    const res = await adminFetch('/api/caja/cerrar', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ notas: '' })
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || 'No se pudo cerrar la caja.');
      return;
    }
    await cargarEstadoCaja();
    await cargarHistorialCaja();
  } catch (e) { alert('Error de conexión al cerrar la caja.'); }
}

async function cargarHistorialCaja() {
  try {
    const res = await adminFetch('/api/caja/historial');
    const historial = await res.json();
    document.getElementById('cajaHistorialTableBody').innerHTML = historial.map(c => `
      <tr>
        <td class="p-3">${c.fecha_apertura}</td>
        <td class="p-3">${c.fecha_cierre || '-'}</td>
        <td class="p-3 font-bold text-brand-greenDark">${c.total_pedidos}</td>
        <td class="p-3 font-black text-brand-pinkDark">$${(c.total_ingresos || 0).toLocaleString('es-AR')}</td>
        <td class="p-3 text-[11px] text-gray-500">${escapeHtml(c.notas) || '-'}</td>
      </tr>
    `).join('') || '<tr><td colspan="5" class="p-3 text-gray-400">Todavía no hay cierres registrados.</td></tr>';
  } catch (e) { console.error('Error al cargar historial de caja:', e); }
}
