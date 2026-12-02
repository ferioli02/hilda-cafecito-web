// Pantalla de Pedidos (comandera): consulta periódica, avisos con sonido y cambio de estado.

// Pedidos: un único intervalo de consulta, que vive mientras haya sesión.
let pedidosIntervalId = null;
let pedidosConsultando = false;
let pedidosUltimoIdVisto = null; // null = primera carga: se guarda el id pero no se avisa
let pedidosActuales = [];
let audioCtx = null;

// ===== PEDIDOS (comandera) =====
const ESTADOS_COLUMNA = ['pendiente', 'en_preparacion', 'listo'];

function iniciarPollingPedidos() {
  // checkAdminSession se llama varias veces con sesión activa: sin esta guarda se apilarían intervalos.
  if (pedidosIntervalId) return;
  cargarPedidos();
  // Corre en cualquier pestaña a propósito: el aviso tiene que llegar aunque se esté mirando otra vista.
  pedidosIntervalId = setInterval(cargarPedidos, 5000);
}

function detenerPollingPedidos() {
  if (pedidosIntervalId) {
    clearInterval(pedidosIntervalId);
    pedidosIntervalId = null;
  }
  // Al volver a entrar es una "primera carga" otra vez: no hay que avisar pedidos viejos.
  pedidosUltimoIdVisto = null;
  pedidosActuales = [];
  actualizarBadgePedidos();
}

async function cargarPedidos() {
  // Si una consulta tarda más de 5 segundos no se encima otra.
  if (pedidosConsultando) return;
  pedidosConsultando = true;
  try {
    const res = await adminFetch('/api/admin/pedidos');
    if (!res.ok) return;
    const data = await res.json();
    // Si se cerró la sesión mientras esperábamos la respuesta, no mostramos nada.
    if (!sessionStorage.getItem('hilda_admin_token')) return;

    const nuevos = pedidosUltimoIdVisto === null ? [] : data.pedidos.filter(p => p.id > pedidosUltimoIdVisto);
    if (pedidosUltimoIdVisto === null || data.ultimo_id > pedidosUltimoIdVisto) {
      pedidosUltimoIdVisto = data.ultimo_id;
    }
    pedidosActuales = data.pedidos;
    actualizarBadgePedidos();
    if (currentTab === 'pedidos') renderPedidos();
    if (nuevos.length) avisarPedidosNuevos(nuevos);
  } catch (e) {
    console.error('Error al cargar pedidos:', e);
  } finally {
    pedidosConsultando = false;
  }
}

function actualizarBadgePedidos() {
  const cuantos = pedidosActuales.filter(p => p.estado === 'pendiente').length;
  const badge = document.getElementById('pedidosBadge');
  badge.innerText = cuantos;
  badge.classList.toggle('hidden', cuantos === 0);
}

// --- Avisos (sonido + notificación del navegador) ---
function obtenerAudioCtx() {
  if (!audioCtx) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    audioCtx = new Ctx();
  }
  return audioCtx;
}

function pitidoPedidoNuevo() {
  try {
    const ctx = obtenerAudioCtx();
    // Sin un clic previo del usuario el navegador deja el audio suspendido: en ese caso no suena y listo.
    if (!ctx || ctx.state !== 'running') return;
    [0, 0.25].forEach(demora => {
      const osc = ctx.createOscillator();
      const ganancia = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.value = 880;
      const inicio = ctx.currentTime + demora;
      // Rampa de volumen para evitar el "clic" al cortar la onda de golpe.
      ganancia.gain.setValueAtTime(0.0001, inicio);
      ganancia.gain.exponentialRampToValueAtTime(0.3, inicio + 0.02);
      ganancia.gain.exponentialRampToValueAtTime(0.0001, inicio + 0.18);
      osc.connect(ganancia).connect(ctx.destination);
      osc.start(inicio);
      osc.stop(inicio + 0.2);
    });
  } catch (e) { console.error('No se pudo reproducir el aviso:', e); }
}

function avisarPedidosNuevos(nuevos) {
  pitidoPedidoNuevo();
  if (!('Notification' in window) || Notification.permission !== 'granted') return;
  // Tope de 3 para que una ráfaga de pedidos no llene la pantalla de notificaciones.
  nuevos.slice(-3).forEach(p => {
    const donde = p.mesa_numero ? `Mesa ${p.mesa_numero}` : `Take-away: ${p.cliente_nombre || 'sin nombre'}`;
    try {
      new Notification(`Nuevo pedido · ${donde}`, { tag: `pedido-${p.id}` });
    } catch (e) { /* algunos navegadores móviles exigen service worker; el pitido igual sonó */ }
  });
}

function actualizarBotonAvisos() {
  const btn = document.getElementById('btnActivarAvisos');
  if (!btn) return;
  const activo = 'Notification' in window && Notification.permission === 'granted';
  btn.innerText = activo ? 'Avisos activados' : 'Activar avisos';
}

async function activarAvisos() {
  // Este clic es el gesto que habilita el audio, además de pedir el permiso de notificaciones.
  try {
    const ctx = obtenerAudioCtx();
    if (ctx && ctx.state === 'suspended') await ctx.resume();
  } catch (e) { console.error('No se pudo habilitar el sonido:', e); }
  if ('Notification' in window && Notification.permission === 'default') {
    try { await Notification.requestPermission(); } catch (e) { /* permiso no disponible */ }
  }
  actualizarBotonAvisos();
  pitidoPedidoNuevo(); // pitido de prueba para que se sepa cómo suena
}

// --- Vista ---
function horaPedido(fecha) {
  // La base guarda UTC sin zona ("YYYY-MM-DD HH:MM:SS"): sin la Z el navegador lo leería como hora local.
  const d = new Date(String(fecha).replace(' ', 'T') + 'Z');
  if (isNaN(d)) return '';
  return d.toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' });
}

function botonesPedido(p) {
  const btn = (texto, estado, clases) =>
    `<button onclick="cambiarEstadoPedido(${p.id}, '${estado}')" class="flex-1 py-2 rounded-xl text-[11px] font-bold transition-all ${clases}">${texto}</button>`;
  const cancelar = btn('Cancelar', 'cancelado', 'bg-rose-50 text-rose-600 hover:bg-rose-100');
  if (p.estado === 'pendiente') return btn('Preparar', 'en_preparacion', 'bg-brand-greenDark text-white hover:bg-brand-greenAccent') + cancelar;
  if (p.estado === 'en_preparacion') return btn('Listo', 'listo', 'bg-brand-greenDark text-white hover:bg-brand-greenAccent') + cancelar;
  if (p.estado === 'listo') return btn('Entregado', 'entregado', 'bg-brand-greenDark text-white hover:bg-brand-greenAccent');
  return '';
}

function tarjetaPedido(p) {
  const donde = p.mesa_numero
    ? `<p class="text-2xl font-black font-serif text-brand-greenDark leading-tight">Mesa ${escapeHtml(p.mesa_numero)}</p>`
    : `<p class="text-sm font-black text-brand-greenDark leading-tight">Take-away · retira ${escapeHtml(p.tiempo_retiro)}</p>`;
  const cliente = (!p.mesa_numero && p.cliente_nombre)
    ? `<p class="text-xs text-gray-500">${escapeHtml(p.cliente_nombre)}</p>` : '';
  const pagado = p.mp_estado === 'processed'
    ? '<span class="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700">Pagado</span>' : '';
  const notas = p.notas
    ? `<p class="text-[11px] bg-amber-50 text-amber-800 rounded-lg px-2 py-1">Nota: ${escapeHtml(p.notas)}</p>` : '';
  const estadoCerrado = p.estado === 'entregado' || p.estado === 'cancelado'
    ? `<span class="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${p.estado === 'cancelado' ? 'bg-rose-100 text-rose-600' : 'bg-gray-200 text-gray-600'}">${p.estado === 'cancelado' ? 'Cancelado' : 'Entregado'}</span>` : '';
  return `
    <div class="bg-white p-4 rounded-2xl border border-brand-pinkMuted/70 shadow-xs space-y-2">
      <div class="flex items-center justify-between gap-2">
        <span class="text-[11px] font-bold text-gray-400">#${p.id} · ${escapeHtml(horaPedido(p.fecha))}</span>
        <span class="flex items-center gap-1">${pagado}${estadoCerrado}</span>
      </div>
      ${donde}
      ${cliente}
      <ul class="text-xs text-brand-greenDark space-y-0.5">
        ${(p.items || []).map(i => `<li>${escapeHtml(i.cantidad)} x ${escapeHtml(i.nombre_item)}</li>`).join('')}
      </ul>
      ${notas}
      <div class="flex items-center justify-between text-xs">
        <span class="text-gray-500">${escapeHtml(p.medio_pago)}</span>
        <span class="font-black text-brand-pinkDark">$${Number(p.total).toLocaleString('es-AR')}</span>
      </div>
      <div class="flex gap-2 pt-1">${botonesPedido(p)}</div>
    </div>`;
}

function renderPedidos() {
  ESTADOS_COLUMNA.forEach(estado => {
    const lista = pedidosActuales.filter(p => p.estado === estado);
    document.getElementById(`pedidosCuenta-${estado}`).innerText = lista.length ? `(${lista.length})` : '';
    document.getElementById(`pedidosCol-${estado}`).innerHTML = lista.length
      ? lista.map(tarjetaPedido).join('')
      : '<p class="text-xs text-gray-400">Sin pedidos.</p>';
  });
  const cerrados = pedidosActuales.filter(p => p.estado === 'entregado' || p.estado === 'cancelado').reverse();
  document.getElementById('pedidosCuenta-cerrados').innerText = cerrados.length ? `(${cerrados.length})` : '';
  document.getElementById('pedidosCerrados').innerHTML = cerrados.length
    ? cerrados.map(tarjetaPedido).join('')
    : '<p class="text-xs text-gray-400 col-span-full">Todavía no hay pedidos cerrados hoy.</p>';
  actualizarBotonAvisos();
}

async function cambiarEstadoPedido(id, estado) {
  if (estado === 'cancelado') {
    const p = pedidosActuales.find(x => x.id === id);
    let mensaje = `¿Cancelar el pedido #${id}? Se devuelve el stock.`;
    if (p && p.mp_estado === 'processed') {
      mensaje = 'Este pedido ya está pagado con Mercado Pago. Cancelarlo devuelve el stock pero NO devuelve la plata: eso se hace desde Mercado Pago.\n\n¿Cancelar igual?';
    }
    if (!confirm(mensaje)) return;
  }
  try {
    const res = await adminFetch(`/api/admin/pedidos/${id}/estado`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ estado })
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || 'No se pudo cambiar el estado del pedido.');
    }
  } catch (e) { alert('Error de conexión al cambiar el estado del pedido.'); }
  await cargarPedidos();
}
