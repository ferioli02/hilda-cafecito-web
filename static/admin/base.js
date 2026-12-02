// Base del panel: sesión, login, adminFetch, permisos (T17) y cambio de pestaña.
// Se carga antes que las pantallas porque todas usan estas funciones.

let currentTab = 'dashboard';

function obtenerEmpleadoActual() {
  try {
    const raw = sessionStorage.getItem('hilda_user_data');
    return raw ? JSON.parse(raw) : null;
  } catch (e) {
    return null;
  }
}

function esSuperadmin() {
  const emp = obtenerEmpleadoActual();
  return !!emp && emp.rol === 'superadmin';
}

// Ocultar botones o secciones en el navegador es solo comodidad para no
// mostrar opciones que el empleado no va a poder usar; el control real de
// permisos siempre está en el servidor.
function puede(permiso) {
  const emp = obtenerEmpleadoActual();
  if (!emp) return false;
  return emp.rol === 'superadmin' || emp[permiso] === 1;
}

function aplicarPermisosEnPanel() {
  const emp = obtenerEmpleadoActual();
  const nameEl = document.getElementById('sidebarUserName');
  const roleEl = document.getElementById('sidebarUserRole');
  if (emp && nameEl) nameEl.innerText = emp.nombre || emp.usuario || 'Hilda Admin';
  if (emp && roleEl) roleEl.innerText = emp.rol === 'superadmin' ? 'Super Admin' : 'Empleado';

  document.getElementById('tabBtn-dashboard')?.classList.toggle('hidden', !puede('permiso_metricas'));
  document.getElementById('tabBtn-opiniones')?.classList.toggle('hidden', !puede('permiso_resenas'));
  document.getElementById('tabBtn-promos')?.classList.toggle('hidden', !puede('permiso_precios'));
  document.getElementById('tabBtn-equipo')?.classList.toggle('hidden', !esSuperadmin());
  document.getElementById('tabBtn-usuarios')?.classList.toggle('hidden', !esSuperadmin());

  document.getElementById('btnNuevoProducto')?.classList.toggle('hidden', !puede('permiso_precios'));
  document.getElementById('costosSeccion')?.classList.toggle('hidden', !puede('permiso_precios'));
}

function checkAdminSession() {
  const token = sessionStorage.getItem('hilda_admin_token');
  if (token) {
    document.getElementById('adminLoginScreen').classList.add('hidden');
    document.getElementById('adminPanelLayout').classList.remove('hidden');
    aplicarPermisosEnPanel();
    const tabInicial = puede('permiso_metricas') ? 'dashboard' : 'pedidos';
    switchTab(tabInicial);
    iniciarPollingPedidos();
  } else {
    document.getElementById('adminLoginScreen').classList.remove('hidden');
    document.getElementById('adminPanelLayout').classList.add('hidden');
    detenerPollingPedidos();
  }
}

// Todas las llamadas al panel admin pasan por acá: manda el token de sesión,
// desloguea si el servidor contesta 401 (token inválido o vencido) y avisa
// con el detail del servidor si llega un 403 (sin permiso).
async function adminFetch(url, options = {}) {
  const token = sessionStorage.getItem('hilda_admin_token');
  const headers = Object.assign({}, options.headers || {}, token ? { 'Authorization': `Bearer ${token}` } : {});
  const res = await fetch(url, Object.assign({}, options, { headers }));
  if (res.status === 401) {
    logoutAdmin();
    throw new Error('Sesión expirada, volvé a ingresar.');
  }
  if (res.status === 403) {
    const data = await res.clone().json().catch(() => ({}));
    alert(data.detail || 'No tenés permiso para realizar esta acción.');
  }
  return res;
}

async function handleAdminLogin(e) {
  e.preventDefault();
  const user = document.getElementById('adminUserInput').value.trim();
  const pass = document.getElementById('adminPassInput').value.trim();

  try {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ usuario: user, password: pass })
    });
    if (res.ok) {
      const data = await res.json();
      sessionStorage.setItem('hilda_admin_token', data.token);
      sessionStorage.setItem('hilda_user_data', JSON.stringify(data.empleado));
      checkAdminSession();
    } else if (res.status === 429) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || 'Demasiados intentos. Esperá un momento y volvé a intentar.');
    } else {
      alert('Usuario o contraseña incorrectos.');
    }
  } catch (err) {
    alert('Error de conexión con el servidor.');
  }
}

async function logoutAdmin() {
  const token = sessionStorage.getItem('hilda_admin_token');
  sessionStorage.removeItem('hilda_admin_token');
  sessionStorage.removeItem('hilda_user_data');
  const costosSec = document.getElementById('costosSeccion');
  if (costosSec) costosSec.open = false;
  costosProductosPorId = {};
  margenesCategoriaPorNombre = {};
  checkAdminSession();
  if (token) {
    try {
      await fetch('/api/auth/logout', { method: 'POST', headers: { 'Authorization': `Bearer ${token}` } });
    } catch (e) { /* ya desloguemos localmente, no importa si esto falla */ }
  }
}

function switchTab(tab) {
  currentTab = tab;
  ['pedidos', 'dashboard', 'productos', 'caja', 'mesas', 'promos', 'opiniones', 'usuarios', 'equipo'].forEach(t => {
    const viewEl = document.getElementById(`view-${t}`);
    const btnEl = document.getElementById(`tabBtn-${t}`);
    if (viewEl) viewEl.classList.add('hidden');
    if (btnEl) {
      btnEl.classList.remove('bg-white/20', 'text-white');
      btnEl.classList.add('text-white/80');
    }
  });

  document.getElementById(`view-${tab}`).classList.remove('hidden');
  document.getElementById(`tabBtn-${tab}`).classList.add('bg-white/20', 'text-white');

  const titles = {
    pedidos: 'Pedidos de hoy',
    dashboard: 'Dashboard & Métricas',
    productos: 'Catálogo de Productos & Control de Stock (ABM)',
    caja: 'Caja & Venta Mostrador',
    mesas: 'Mesas (QR para pedir y pagar)',
    promos: 'Promociones del Día / Mes',
    opiniones: 'Reseñas de Clientes',
    equipo: 'Gestión de Empleados & Permisos',
    usuarios: 'Clientes Registrados & Difusión de WhatsApp'
  };
  document.getElementById('viewTitle').innerText = titles[tab];
  loadCurrentViewData();
}

function loadCurrentViewData() {
  if (currentTab === 'pedidos') cargarPedidos();
  if (currentTab === 'dashboard') loadDashboard();
  if (currentTab === 'productos') loadAdminProducts();
  if (currentTab === 'caja') loadCajaView();
  if (currentTab === 'mesas') loadMesasView();
  if (currentTab === 'promos') loadAdminPromos();
  if (currentTab === 'opiniones') loadAdminOpiniones();
  if (currentTab === 'usuarios') loadAdminUsuarios();
  if (currentTab === 'equipo') loadAdminEmpleados();
}

document.addEventListener('DOMContentLoaded', () => {
  checkAdminSession();
  actualizarBotonAvisos();
  // Tras recargar la página el audio vuelve a quedar bloqueado: cualquier primer clic en el panel lo habilita.
  document.addEventListener('click', () => {
    try {
      const ctx = obtenerAudioCtx();
      if (ctx && ctx.state === 'suspended') ctx.resume();
    } catch (e) { /* sin audio, el aviso sigue siendo visual */ }
  }, { once: true });
  lucide.createIcons();
});
