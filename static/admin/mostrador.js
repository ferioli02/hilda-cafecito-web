// Venta de mostrador: carrito y cobro con QR de Mercado Pago (caja HILDAMOSTRADOR).

let cobroQrIntervalId = null;
let cobroQrPedidoId = null;
let cobroQrApprovalTimeoutId = null;
let cobroQrEstadoFinal = false;
let mostradorCarrito = [];
let mostradorProductosCache = [];

function renderMostradorProductos() {
  const filtro = (document.getElementById('mostradorBuscar').value || '').toLowerCase();
  const grid = document.getElementById('mostradorProductosGrid');
  const filtrados = mostradorProductosCache.filter(p => p.nombre.toLowerCase().includes(filtro));
  grid.innerHTML = filtrados.map(p => `
    <button onclick="agregarAlCarritoMostrador('${p.id}')" class="text-left bg-white border border-brand-pinkMuted rounded-xl p-2.5 hover:border-brand-pinkAccent transition-all">
      <p class="text-[11px] font-bold text-brand-greenDark leading-tight">${escapeHtml(p.nombre)}</p>
      <p class="text-xs font-black text-brand-pinkDark">$${p.precio.toLocaleString('es-AR')}</p>
    </button>
  `).join('') || '<p class="text-xs text-gray-400 col-span-full">No se encontraron productos.</p>';
}

function agregarAlCarritoMostrador(productoId) {
  const prod = mostradorProductosCache.find(p => p.id === productoId);
  if (!prod) return;
  const existente = mostradorCarrito.find(i => i.id === productoId);
  if (existente) {
    existente.cantidad += 1;
  } else {
    mostradorCarrito.push({ id: prod.id, nombre: prod.nombre, precio: prod.precio, cantidad: 1 });
  }
  renderCarritoMostrador();
}

function cambiarCantidadCarritoMostrador(productoId, delta) {
  const item = mostradorCarrito.find(i => i.id === productoId);
  if (!item) return;
  item.cantidad += delta;
  if (item.cantidad <= 0) {
    mostradorCarrito = mostradorCarrito.filter(i => i.id !== productoId);
  }
  renderCarritoMostrador();
}

function vaciarCarritoMostrador() {
  mostradorCarrito = [];
  renderCarritoMostrador();
}

function renderCarritoMostrador() {
  const lista = document.getElementById('mostradorCarritoLista');
  if (mostradorCarrito.length === 0) {
    // Reconstruimos el aviso de "carrito vacío" en vez de reutilizar el
    // <p> original: ese nodo se pierde para siempre la primera vez que
    // lista.innerHTML se reemplaza con ítems (quedaba fuera del DOM sin
    // volver a crearse), y entonces document.getElementById de acá abajo
    // devolvía null en cualquier render posterior — eso rompía el carrito
    // a partir del segundo producto agregado (quedaba "trabado").
    lista.innerHTML = '<p class="text-xs text-gray-400" id="mostradorCarritoVacio">Todavía no agregaste productos.</p>';
  } else {
    lista.innerHTML = mostradorCarrito.map(item => `
      <div class="flex items-center justify-between text-xs bg-white rounded-lg px-2.5 py-1.5">
        <span class="font-semibold text-brand-dark truncate pr-2">${escapeHtml(item.nombre)}</span>
        <div class="flex items-center gap-1.5 shrink-0">
          <button onclick="cambiarCantidadCarritoMostrador('${item.id}', -1)" class="w-5 h-5 rounded-full bg-brand-pinkLight text-brand-pinkDark font-bold">-</button>
          <span class="w-4 text-center font-bold">${item.cantidad}</span>
          <button onclick="cambiarCantidadCarritoMostrador('${item.id}', 1)" class="w-5 h-5 rounded-full bg-brand-pinkLight text-brand-pinkDark font-bold">+</button>
          <span class="font-black text-brand-greenDark w-14 text-right">$${(item.precio * item.cantidad).toLocaleString('es-AR')}</span>
        </div>
      </div>
    `).join('');
  }
  const total = mostradorCarrito.reduce((sum, i) => sum + i.precio * i.cantidad, 0);
  document.getElementById('mostradorTotal').innerText = `$${total.toLocaleString('es-AR')}`;
}

async function confirmarVentaMostrador() {
  if (mostradorCarrito.length === 0) {
    alert('Agregá al menos un producto al carrito.');
    return;
  }
  const medioPago = document.getElementById('mostradorMedioPago').value;
  const total = mostradorCarrito.reduce((sum, i) => sum + i.precio * i.cantidad, 0);
  try {
    const res = await fetch('/api/pedidos', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        cliente_nombre: 'Venta Mostrador',
        tiempo_retiro: 'Ya estoy en el local',
        medio_pago: medioPago,
        total: total,
        notas: '',
        items: mostradorCarrito.map(i => ({
          producto_id: i.id, nombre_item: i.nombre, cantidad: i.cantidad, precio_unitario: i.precio
        }))
      })
    });
    const data = await res.json();
    if (!res.ok) {
      alert(`No se pudo registrar la venta: ${data.detail || 'error desconocido'}`);
      return;
    }

    if (medioPago === 'Mercado Pago QR') {
      await iniciarCobroQrMostrador(data.pedido_id, data.total);
    } else {
      alert(`Venta registrada (#${data.pedido_id}) por $${data.total.toLocaleString('es-AR')}.`);
      await finalizarVentaMostrador();
    }
  } catch (e) {
    alert('Error de conexión al registrar la venta.');
  }
}

async function finalizarVentaMostrador() {
  vaciarCarritoMostrador();
  await cargarEstadoCaja();
  const res = await fetch('/api/productos?solo_disponibles=true');
  mostradorProductosCache = await res.json();
  renderMostradorProductos();
}

async function iniciarCobroQrMostrador(pedidoId, total) {
  try {
    const res = await adminFetch(`/api/pedidos/${pedidoId}/cobro-qr`, { method: 'POST' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      alert(data.detail || 'No se pudo iniciar el cobro con Mercado Pago.');
      return;
    }

    cobroQrPedidoId = pedidoId;
    cobroQrEstadoFinal = false;
    document.getElementById('cobroQrTitulo').innerText =
      `Cobrando $${total.toLocaleString('es-AR')}: el cliente escanea el QR impreso del mostrador. Si no lo tiene a mano, también puede escanear este:`;
    document.getElementById('cobroQrDescripcion').innerText = '';
    document.getElementById('cobroQrEstado').innerText = '';
    document.getElementById('cobroQrEstado').className = 'text-sm font-bold mt-4 min-h-5';
    document.getElementById('cobroQrCancelar').classList.remove('hidden');
    document.getElementById('cobroQrCerrar').classList.add('hidden');

    const canvas = document.getElementById('cobroQrCanvas');
    if (data.qr_data && typeof QRCode !== 'undefined') {
      canvas.classList.remove('hidden');
      try {
        await QRCode.toCanvas(canvas, data.qr_data, { width: 220, margin: 2 });
      } catch (e) {
        canvas.classList.add('hidden');
      }
    } else {
      canvas.classList.add('hidden');
    }

    document.getElementById('cobroQrModal').classList.remove('hidden');
    lucide.createIcons();

    if (cobroQrIntervalId) clearInterval(cobroQrIntervalId);
    cobroQrIntervalId = setInterval(() => consultarCobroQrMostrador(pedidoId), 3000);
  } catch (e) {
    alert('Error de conexión al iniciar el cobro QR.');
  }
}

async function consultarCobroQrMostrador(pedidoId) {
  try {
    const res = await adminFetch(`/api/pedidos/${pedidoId}/cobro-qr`);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) return;

    if (data.estado === 'processed') {
      if (cobroQrIntervalId) {
        clearInterval(cobroQrIntervalId);
        cobroQrIntervalId = null;
      }
      cobroQrEstadoFinal = true;
      const estado = document.getElementById('cobroQrEstado');
      estado.innerText = 'Pago aprobado';
      estado.className = 'text-sm font-bold mt-4 min-h-5 text-emerald-700';
      document.getElementById('cobroQrCancelar').classList.add('hidden');
      document.getElementById('cobroQrCerrar').classList.remove('hidden');

      await finalizarVentaMostrador();
      cobroQrApprovalTimeoutId = setTimeout(() => {
        cerrarModalCobroQr();
      }, 2000);
    } else if (data.estado === 'canceled' || data.estado === 'expired') {
      if (cobroQrIntervalId) {
        clearInterval(cobroQrIntervalId);
        cobroQrIntervalId = null;
      }
      cobroQrEstadoFinal = true;
      const estado = document.getElementById('cobroQrEstado');
      estado.innerText =
        `No se cobró. El pedido #${pedidoId} quedó registrado sin pagar: cobralo con otro medio.`;
      estado.className = 'text-sm font-bold mt-4 min-h-5 text-rose-700';
      document.getElementById('cobroQrCancelar').classList.add('hidden');
      document.getElementById('cobroQrCerrar').classList.remove('hidden');
    }
  } catch (e) {
    console.error('Error al consultar el cobro QR:', e);
  }
}

async function cancelarCobroQr() {
  if (!cobroQrPedidoId) return;
  const pedidoId = cobroQrPedidoId;
  try {
    const res = await adminFetch(`/api/pedidos/${pedidoId}/cobro-qr/cancelar`, { method: 'POST' });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || 'No se pudo cancelar el cobro.');
    }
  } catch (e) {
    alert('Error de conexión al cancelar el cobro.');
  }
  cerrarModalCobroQr();
}

function manejarCierreCobroQr() {
  if (cobroQrEstadoFinal) {
    cerrarModalCobroQr();
  } else {
    cancelarCobroQr();
  }
}

function cerrarModalCobroQr() {
  if (cobroQrIntervalId) {
    clearInterval(cobroQrIntervalId);
    cobroQrIntervalId = null;
  }
  if (cobroQrApprovalTimeoutId) {
    clearTimeout(cobroQrApprovalTimeoutId);
    cobroQrApprovalTimeoutId = null;
  }
  document.getElementById('cobroQrModal').classList.add('hidden');
  document.getElementById('cobroQrCanvas').classList.add('hidden');
  cobroQrEstadoFinal = false;
  cobroQrPedidoId = null;
}

function urlSeguraQr(url) {
  try {
    const direccion = new URL(url);
    return direccion.protocol === 'https:' ? direccion.href : null;
  } catch (e) {
    return null;
  }
}

async function abrirQrFijoMostrador() {
  try {
    const res = await adminFetch('/api/mp/qr-mostrador');
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      alert(data.detail || 'No se pudo cargar el QR fijo del mostrador.');
      return;
    }

    const imagen = urlSeguraQr(data.image);
    const pdf = urlSeguraQr(data.template_document);
    const plantillaImagen = urlSeguraQr(data.template_image);
    if (!imagen || !pdf || !plantillaImagen) {
      alert('Mercado Pago no devolvió todas las imágenes y plantillas del QR.');
      return;
    }

    document.getElementById('qrFijoMostradorImagen').src = imagen;
    document.getElementById('qrFijoMostradorPdf').href = pdf;
    document.getElementById('qrFijoMostradorPlantillaImagen').href = plantillaImagen;
    document.getElementById('qrFijoMostradorModal').classList.remove('hidden');
    lucide.createIcons();
  } catch (e) {
    alert('Error de conexión al cargar el QR fijo del mostrador.');
  }
}

function cerrarQrFijoMostrador() {
  document.getElementById('qrFijoMostradorModal').classList.add('hidden');
}
