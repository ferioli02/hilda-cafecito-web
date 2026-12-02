// Pantalla de Mesas: crear mesas, sus QR y la hoja para imprimirlos.

// Dirección pública para los QR de mesas: se pide una sola vez (undefined = todavía no se pidió).
let appUrlPublica;

// ===== MESAS (QR para pedir y, más adelante, pagar) =====
async function cargarConfigAdmin() {
  if (appUrlPublica !== undefined) return;
  try {
    const res = await adminFetch('/api/admin/config');
    if (!res.ok) return;
    const data = await res.json();
    appUrlPublica = data.app_url || null;
  } catch (e) {
    // Si falla no guardamos nada, así se reintenta en la próxima carga y mientras tanto se usa el origen actual.
    console.error('Error al cargar la configuración:', e);
  }
}

function baseUrlMesas() {
  return appUrlPublica || window.location.origin;
}

// Un QR que apunta a la compu o a la red local no abre desde el celular de un cliente.
function baseUrlEsLocal(base) {
  return base.includes('127.0.0.1') || base.includes('localhost') || base.startsWith('http://192.168.');
}

async function loadMesasView() {
  await cargarConfigAdmin();
  document.getElementById('mesasAvisoUrl').classList.toggle('hidden', !baseUrlEsLocal(baseUrlMesas()));
  try {
    const res = await adminFetch('/api/mesas');
    const mesas = await res.json();
    renderMesas(mesas);
    lucide.createIcons();
  } catch (e) { console.error('Error al cargar mesas:', e); }
}

function urlMesa(mesa) {
  return `${baseUrlMesas()}/mesa/${encodeURIComponent(mesa.numero)}?token=${encodeURIComponent(mesa.token)}`;
}

async function imprimirQrMesas() {
  if (baseUrlEsLocal(baseUrlMesas()) &&
      !confirm('Estos QR todavía apuntan a esta compu y no van a abrir desde el celular de un cliente. ¿Imprimir igual para probar?')) {
    return;
  }

  const ventana = window.open('', '_blank');
  if (!ventana) {
    alert('Permití las ventanas emergentes para imprimir los QR de las mesas.');
    return;
  }

  try {
    const res = await adminFetch('/api/mesas');
    const mesas = await res.json();
    if (!res.ok) {
      ventana.close();
      alert(mesas.detail || 'No se pudieron cargar las mesas.');
      return;
    }

    const mesasActivas = mesas.filter(mesa => mesa.activa);
    if (!mesasActivas.length) {
      ventana.close();
      alert('No hay mesas activas para imprimir.');
      return;
    }

    const carteles = await Promise.all(mesasActivas.map(async mesa => {
      const qr = await QRCode.toDataURL(urlMesa(mesa), { width: 320, margin: 2 });
      return `
        <article class="cartel">
          <h1>Hilda Cafecito</h1>
          <h2>Mesa ${escapeHtml(mesa.numero)}</h2>
          <img src="${qr}" alt="QR para la Mesa ${escapeHtml(mesa.numero)}">
          <p>Escaneá para ver el menú y pedir</p>
        </article>
      `;
    }));

    ventana.document.open();
    ventana.document.write(`<!DOCTYPE html>
      <html lang="es">
      <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>QR de las mesas · Hilda Cafecito</title>
        <style>
          @page { size: A4; margin: 12mm; }
          * { box-sizing: border-box; }
          body { margin: 0; color: #212622; font-family: Arial, sans-serif; }
          main { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10mm; }
          .cartel {
            min-height: 120mm; padding: 10mm 6mm; border: 1px solid #d5d5d5;
            display: flex; flex-direction: column; align-items: center; justify-content: center;
            text-align: center; break-inside: avoid; page-break-inside: avoid;
          }
          h1 { margin: 0 0 6mm; font-size: 20pt; }
          h2 { margin: 0 0 5mm; font-size: 32pt; }
          img { width: 70mm; height: 70mm; object-fit: contain; }
          p { margin: 5mm 0 0; font-size: 14pt; font-weight: bold; }
          @media screen {
            body { padding: 12mm; background: #f3f4f6; }
            .cartel { background: white; }
          }
        </style>
      </head>
      <body><main>${carteles.join('')}</main>
        <script>
          const imagenes = Array.from(document.images);
          Promise.all(imagenes.map(imagen => imagen.complete
            ? Promise.resolve()
            : new Promise(resolve => {
                imagen.addEventListener('load', resolve, { once: true });
                imagen.addEventListener('error', resolve, { once: true });
              })
          )).then(() => window.print());
        <\/script>
      </body>
      </html>`);
    ventana.document.close();
  } catch (e) {
    ventana.close();
    console.error('Error al preparar los QR de las mesas para imprimir:', e);
    alert('No se pudieron preparar los QR para imprimir.');
  }
}

function renderMesas(mesas) {
  const grid = document.getElementById('mesasGrid');
  if (!mesas.length) {
    grid.innerHTML = '<p class="text-xs text-gray-400 col-span-full">Todavía no creaste ninguna mesa.</p>';
    return;
  }
  grid.innerHTML = mesas.map(m => `
    <div class="bg-white p-4 rounded-2xl border ${m.activa ? 'border-brand-pinkMuted/70' : 'border-gray-200 opacity-60'} shadow-xs flex flex-col items-center gap-3">
      <div class="w-full flex items-center justify-between">
        <h4 class="font-serif font-bold text-sm text-brand-greenDark">Mesa ${escapeHtml(m.numero)}</h4>
        <span class="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${m.activa ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-200 text-gray-500'}">${m.activa ? 'Activa' : 'Desactivada'}</span>
      </div>
      <canvas id="qrMesa-${m.id}" class="rounded-lg border border-brand-pinkMuted"></canvas>
      <p class="text-[10px] text-gray-400 break-all text-center px-2">${escapeHtml(urlMesa(m))}</p>
      <div class="grid grid-cols-2 gap-2 w-full text-[11px] font-bold">
        <button onclick="regenerarQrMesa(${m.id})" class="py-2 rounded-xl bg-brand-pinkLight text-brand-pinkDark hover:bg-brand-pinkMuted transition-all">Regenerar QR</button>
        <button onclick="toggleMesaActiva(${m.id}, ${m.activa ? 0 : 1})" class="py-2 rounded-xl ${m.activa ? 'bg-amber-100 text-amber-700 hover:bg-amber-200' : 'bg-emerald-100 text-emerald-700 hover:bg-emerald-200'} transition-all">${m.activa ? 'Desactivar' : 'Activar'}</button>
        <button onclick="eliminarMesa(${m.id})" class="col-span-2 py-2 rounded-xl bg-rose-50 text-rose-600 hover:bg-rose-100 transition-all">Eliminar</button>
      </div>
    </div>
  `).join('');

  // El <canvas> recién existe en el DOM después de inyectar el HTML de
  // arriba, así que el QR se dibuja en una segunda pasada.
  mesas.forEach(m => {
    const canvas = document.getElementById(`qrMesa-${m.id}`);
    if (canvas && window.QRCode) {
      QRCode.toCanvas(canvas, urlMesa(m), { width: 160, margin: 1 }, (err) => {
        if (err) console.error('Error generando QR de mesa:', err);
      });
    }
  });
}

async function crearMesa(e) {
  e.preventDefault();
  const input = document.getElementById('nuevaMesaNumero');
  const numero = input.value.trim();
  if (!numero) return;
  try {
    const res = await adminFetch('/api/mesas', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ numero })
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || 'No se pudo crear la mesa.');
      return;
    }
    input.value = '';
    await loadMesasView();
  } catch (e) { alert('Error de conexión al crear la mesa.'); }
}

async function regenerarQrMesa(mesaId) {
  if (!confirm('Esto invalida el QR impreso actual de esa mesa (el papel viejo deja de funcionar). ¿Regenerar?')) return;
  try {
    const res = await adminFetch(`/api/mesas/${mesaId}/regenerar-qr`, { method: 'POST' });
    if (!res.ok) { alert('No se pudo regenerar el QR.'); return; }
    await loadMesasView();
  } catch (e) { alert('Error de conexión al regenerar el QR.'); }
}

async function toggleMesaActiva(mesaId, nuevoEstado) {
  try {
    const res = await adminFetch(`/api/mesas/${mesaId}/activa?activa=${nuevoEstado}`, { method: 'PATCH' });
    if (!res.ok) { alert('No se pudo actualizar la mesa.'); return; }
    await loadMesasView();
  } catch (e) { alert('Error de conexión al actualizar la mesa.'); }
}

async function eliminarMesa(mesaId) {
  if (!confirm('¿Eliminar esta mesa? Los pedidos ya hechos quedan igual en el historial, solo se borra la mesa.')) return;
  try {
    const res = await adminFetch(`/api/mesas/${mesaId}`, { method: 'DELETE' });
    if (!res.ok) { alert('No se pudo eliminar la mesa.'); return; }
    await loadMesasView();
  } catch (e) { alert('Error de conexión al eliminar la mesa.'); }
}
