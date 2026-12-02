// Catálogo: productos, stock, costos, márgenes y el formulario para crear o editar un producto.

async function loadAdminProducts() {
  const puedeEditarCatalogo = puede('permiso_precios');
  const puedeControlarStock = puede('permiso_stock');
  if (puedeControlarStock) {
    cargarStockBajo();
  } else {
    document.getElementById('stockBajoBanner')?.classList.add('hidden');
  }
  try {
    const res = await fetch('/api/productos');
    const productos = await res.json();
    const grid = document.getElementById('adminProductsGrid');

    grid.innerHTML = productos.map(p => `
      <div class="bg-white rounded-3xl p-4 border border-brand-pinkMuted shadow-xs flex flex-col justify-between">
        <div class="flex items-start gap-3">
          <img src="${p.imagen_url}" class="w-16 h-16 rounded-2xl object-cover shrink-0">
          <div class="flex-1">
            <div class="flex items-center justify-between">
              <span class="text-[9px] uppercase font-bold px-2 py-0.5 rounded-full ${p.disponible ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}">
                ${p.disponible ? 'Disponible' : 'Agotado'}
              </span>
              <span class="text-[10px] text-gray-400 font-bold">Ventas: ${p.total_ventas || 0}</span>
            </div>
            <h4 class="font-serif font-bold text-sm text-brand-greenDark mt-1 leading-snug">${p.nombre}</h4>
            <p class="text-xs font-black text-brand-pinkDark">$${p.precio.toLocaleString('es-AR')}</p>
          </div>
        </div>

        ${p.controla_stock ? `
          <div class="mt-3 flex items-center justify-between gap-2 bg-brand-pinkLight/50 rounded-xl p-2 text-xs ${p.stock_actual <= p.stock_minimo ? 'ring-1 ring-amber-400' : ''}">
            <span class="font-bold ${p.stock_actual <= p.stock_minimo ? 'text-amber-700' : 'text-brand-greenDark'}">
              Stock: ${p.stock_actual}${p.stock_actual <= p.stock_minimo ? ' ⚠️' : ''}
            </span>
            ${puedeControlarStock ? `
              <div class="flex items-center gap-1">
                <button onclick="ajustarStockActual('${p.id}', -1, 'sumar')" class="w-5 h-5 rounded-full bg-white text-brand-pinkDark font-bold shadow-xs">-</button>
                <button onclick="ajustarStockActual('${p.id}', 1, 'sumar')" class="w-5 h-5 rounded-full bg-white text-brand-pinkDark font-bold shadow-xs">+</button>
                <button onclick="ajustarStockActual('${p.id}', 10, 'sumar')" class="px-1.5 h-5 rounded-full bg-white text-[10px] text-brand-greenDark font-bold shadow-xs">+10</button>
              </div>
            ` : ''}
          </div>
        ` : ''}

        ${(puedeControlarStock || puedeEditarCatalogo) ? `
          <div class="mt-3 pt-3 border-t border-brand-pinkLight flex items-center justify-between gap-2">
            ${puedeControlarStock ? `
              <button onclick="toggleProductStock('${p.id}', ${p.disponible ? 0 : 1})"
                      class="px-2.5 py-1.5 rounded-xl text-xs font-bold transition-all ${p.disponible ? 'bg-rose-50 text-rose-700 hover:bg-rose-100' : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'}">
                ${p.disponible ? 'Pausar (Sin Stock)' : 'Activar (Hay Stock)'}
              </button>
            ` : '<span></span>'}
            ${puedeEditarCatalogo ? `
              <div class="flex items-center gap-1">
                <button onclick="editProduct('${p.id}')" class="p-1.5 rounded-xl bg-brand-pinkLight hover:bg-brand-pinkMuted text-brand-pinkDark">
                  <i data-lucide="edit-3" class="w-4 h-4"></i>
                </button>
                <button onclick="deleteProduct('${p.id}')" class="p-1.5 rounded-xl bg-red-50 hover:bg-red-100 text-red-600">
                  <i data-lucide="trash-2" class="w-4 h-4"></i>
                </button>
              </div>
            ` : ''}
          </div>
        ` : ''}
      </div>
    `).join('');
  } catch (e) { console.error(e); }
  const costosSec = document.getElementById('costosSeccion');
  if (costosSec && costosSec.open && puedeEditarCatalogo) {
    await cargarCostosProductos();
  }
  lucide.createIcons();
}

async function toggleProductStock(id, nuevoEstado) {
  await adminFetch(`/api/productos/${id}/stock`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ disponible: nuevoEstado })
  });
  loadAdminProducts();
}

async function ajustarStockActual(id, cantidad, modo) {
  await adminFetch(`/api/productos/${id}/stock-actual`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ cantidad, modo })
  });
  loadAdminProducts();
}

async function cargarStockBajo() {
  try {
    const res = await adminFetch('/api/admin/stock-bajo');
    if (!res.ok) return;
    const bajos = await res.json();
    const banner = document.getElementById('stockBajoBanner');
    if (bajos.length > 0) {
      document.getElementById('stockBajoBannerTexto').innerText =
        `Stock bajo en ${bajos.length} producto(s): ${bajos.map(p => `${p.nombre} (${p.stock_actual})`).join(', ')}`;
      banner.classList.remove('hidden');
    } else {
      banner.classList.add('hidden');
    }
  } catch (e) { console.error('Error al cargar stock bajo:', e); }
}

// ===== COSTOS Y PRECIO SUGERIDO =====
let costosMargenPorDefecto = 70;
let costosProductosPorId = {};
let margenesCategoriaPorNombre = {};
const costosGuardandoPorId = {};

function formatearPesos(monto) {
  return `$${Number(monto).toLocaleString('es-AR')}`;
}

function mostrarCostosSinPermiso() {
  document.getElementById('costosPanel').classList.add('hidden');
  document.getElementById('costosSinPermiso').classList.remove('hidden');
}

function alAlternarSeccionCostos(detailsEl) {
  if (detailsEl && detailsEl.open) {
    cargarCostosProductos();
  }
}

function renderMargenRealHtml(item) {
  if (item.margen_real === null || item.margen_real === undefined) {
    return '<span class="text-gray-400">—</span>';
  }
  const cumple = item.margen_real >= item.margen_aplicado;
  const color = cumple ? 'text-emerald-700' : 'text-rose-600';
  const porcentaje = Number(item.margen_real).toLocaleString('es-AR', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1
  });
  return `<span class="font-bold ${color}">${porcentaje}%</span>`;
}

function renderMargenOrigenHtml(item) {
  if (item.margen_origen === 'categoria') {
    return '<div class="text-[10px] text-gray-400 mt-0.5">de la categoría</div>';
  }
  if (item.margen_origen === 'general') {
    return '<div class="text-[10px] text-gray-400 mt-0.5">general</div>';
  }
  return '';
}

function renderPrecioSugeridoHtml(item) {
  if (item.precio_sugerido === null || item.precio_sugerido === undefined) {
    return '<span class="text-gray-400">—</span>';
  }
  let avisoHtml = '';
  if (
    item.aviso_referencia === true &&
    item.diferencia_referencia !== null &&
    item.diferencia_referencia !== undefined
  ) {
    const difTexto = Number(item.diferencia_referencia).toLocaleString('es-AR', {
      maximumFractionDigits: 1
    });
    avisoHtml = ` <span class="inline-block ml-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">${escapeHtml(difTexto)}% arriba de la referencia</span>`;
  }
  return `<span class="font-black text-brand-greenDark">${formatearPesos(item.precio_sugerido)}</span>${avisoHtml}`;
}

function renderBloqueMargenes(margenesData) {
  costosMargenPorDefecto = margenesData.general;
  document.getElementById('margenGeneralInput').value = costosMargenPorDefecto;
  document.getElementById('costosExplicacionTexto').innerText =
    `El margen es qué parte del precio es ganancia. Con ${costosMargenPorDefecto}%, de cada $1.000 que cobrás, $${(costosMargenPorDefecto * 10).toLocaleString('es-AR')} te quedan para cubrir sueldos, alquiler y ganancia.`;

  const categorias = margenesData.categorias || [];
  margenesCategoriaPorNombre = {};
  categorias.forEach(c => { margenesCategoriaPorNombre[c.categoria] = c.margen; });

  const cont = document.getElementById('margenesCategoriaLista');
  if (!categorias.length) {
    cont.innerHTML = '<p class="text-xs text-gray-400">Todavía no hay categorías con productos.</p>';
    return;
  }
  cont.innerHTML = categorias.map(c => {
    const margenVal = (c.margen !== null && c.margen !== undefined) ? c.margen : '';
    const cantTexto = c.cantidad_productos === 1 ? '1 producto' : `${c.cantidad_productos} productos`;
    return `
      <div data-categoria="${escapeHtml(c.categoria)}" class="flex flex-wrap items-center gap-2 text-xs">
        <span class="font-semibold text-brand-greenDark min-w-28">
          ${escapeHtml(c.categoria)}
          <span class="text-[11px] font-normal text-gray-400">(${escapeHtml(cantTexto)})</span>
        </span>
        <input type="number" min="0" max="90" step="1"
               placeholder="${escapeHtml(costosMargenPorDefecto)}"
               value="${escapeHtml(margenVal)}"
               data-campo="margen_cat"
               class="w-20 bg-white text-xs px-2.5 py-1.5 rounded-xl border border-brand-pinkMuted focus:outline-none focus:border-brand-pinkAccent font-medium">
        <button type="button" onclick="guardarMargenCategoriaFila(this)"
                class="px-3 py-1.5 rounded-xl bg-brand-greenLight hover:bg-brand-greenMuted text-brand-greenDark text-xs font-bold transition-all">
          Guardar
        </button>
      </div>
    `;
  }).join('');
}

async function guardarMargenGeneral() {
  const input = document.getElementById('margenGeneralInput');
  const raw = input.value.trim();
  const margen = raw === '' ? NaN : Number(raw);
  if (!Number.isInteger(margen) || margen < 0 || margen > 90) {
    alert('El margen general tiene que ser un número entero entre 0 y 90.');
    input.value = costosMargenPorDefecto;
    return;
  }
  try {
    const res = await adminFetch('/api/admin/margenes/general', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ margen })
    });
    if (res.status === 403) {
      mostrarCostosSinPermiso();
      return;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      alert(data.detail || 'No se pudo guardar el margen general.');
      input.value = costosMargenPorDefecto;
      return;
    }
    await cargarCostosProductos();
  } catch (e) {
    alert('Error de conexión al guardar el margen general.');
    input.value = costosMargenPorDefecto;
  }
}

async function guardarMargenCategoriaFila(btnEl) {
  const fila = btnEl.closest('[data-categoria]');
  if (!fila) return;
  const categoria = fila.dataset.categoria;
  const input = fila.querySelector('input[data-campo="margen_cat"]');
  const anterior = margenesCategoriaPorNombre[categoria];
  const valorAnteriorStr = (anterior !== null && anterior !== undefined) ? anterior : '';

  const raw = input.value.trim();
  let margen = null;
  if (raw !== '') {
    const num = Number(raw);
    if (!Number.isInteger(num) || num < 0 || num > 90) {
      alert('El margen por categoría tiene que ser un número entero entre 0 y 90 (o vacío para usar el general).');
      input.value = valorAnteriorStr;
      return;
    }
    margen = num;
  }

  try {
    const res = await adminFetch(`/api/admin/margenes/categoria/${encodeURIComponent(categoria)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ margen })
    });
    if (res.status === 403) {
      mostrarCostosSinPermiso();
      return;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      alert(data.detail || 'No se pudo guardar el margen de la categoría.');
      input.value = valorAnteriorStr;
      return;
    }
    await cargarCostosProductos();
  } catch (e) {
    alert('Error de conexión al guardar el margen de la categoría.');
    input.value = valorAnteriorStr;
  }
}

function htmlFilaCosto(item) {
  const costoVal = (item.costo !== null && item.costo !== undefined) ? item.costo : '';
  const margenVal = (item.margen_objetivo !== null && item.margen_objetivo !== undefined) ? item.margen_objetivo : '';
  const refVal = (item.precio_referencia !== null && item.precio_referencia !== undefined) ? item.precio_referencia : '';
  const tieneSugerido = item.precio_sugerido !== null && item.precio_sugerido !== undefined;
  return `
    <tr data-producto-id="${escapeHtml(item.id)}" class="hover:bg-brand-pinkLight/30 transition-colors">
      <td class="p-3">
        <div class="font-bold text-brand-greenDark">${escapeHtml(item.nombre)}</div>
        <div class="text-[10px] text-gray-400 uppercase">${escapeHtml(item.categoria)}</div>
      </td>
      <td class="p-3 font-black text-brand-pinkDark whitespace-nowrap" data-col="precio">${formatearPesos(item.precio)}</td>
      <td class="p-3">
        <input type="number" min="0" max="10000000" step="1" placeholder="0" value="${escapeHtml(costoVal)}"
               onchange="guardarCostoFila(this)"
               data-campo="costo"
               class="w-24 bg-white text-xs px-2.5 py-1.5 rounded-xl border border-brand-pinkMuted focus:outline-none focus:border-brand-pinkAccent font-medium">
      </td>
      <td class="p-3">
        <input type="number" min="0" max="90" step="1" placeholder="${escapeHtml(item.margen_aplicado)}" value="${escapeHtml(margenVal)}"
               onchange="guardarCostoFila(this)"
               data-campo="margen"
               class="w-20 bg-white text-xs px-2.5 py-1.5 rounded-xl border border-brand-pinkMuted focus:outline-none focus:border-brand-pinkAccent font-medium">
        <div data-col="margen_origen">${renderMargenOrigenHtml(item)}</div>
      </td>
      <td class="p-3">
        <input type="number" min="0" max="10000000" step="1" placeholder="—" value="${escapeHtml(refVal)}"
               onchange="guardarCostoFila(this)"
               data-campo="referencia"
               class="w-24 bg-white text-xs px-2.5 py-1.5 rounded-xl border border-brand-pinkMuted focus:outline-none focus:border-brand-pinkAccent font-medium">
      </td>
      <td class="p-3 whitespace-nowrap" data-col="margen_real">${renderMargenRealHtml(item)}</td>
      <td class="p-3 whitespace-nowrap" data-col="precio_sugerido">${renderPrecioSugeridoHtml(item)}</td>
      <td class="p-3 text-right whitespace-nowrap">
        <button type="button" onclick="aplicarPrecioSugeridoFila(this)" data-col="aplicar"
                ${tieneSugerido ? '' : 'disabled'}
                class="px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${tieneSugerido ? 'bg-brand-greenDark hover:bg-brand-greenAccent text-white' : 'bg-gray-100 text-gray-400 cursor-not-allowed'}">
          Aplicar
        </button>
      </td>
    </tr>
  `;
}

function actualizarFilaCostoEnDom(tr, item, forzarInputs = false) {
  tr.querySelector('[data-col="precio"]').textContent = formatearPesos(item.precio);
  tr.querySelector('[data-col="margen_real"]').innerHTML = renderMargenRealHtml(item);
  tr.querySelector('[data-col="precio_sugerido"]').innerHTML = renderPrecioSugeridoHtml(item);
  tr.querySelector('[data-col="margen_origen"]').innerHTML = renderMargenOrigenHtml(item);

  const inputCosto = tr.querySelector('input[data-campo="costo"]');
  if (inputCosto && (forzarInputs || document.activeElement !== inputCosto)) {
    inputCosto.value = (item.costo !== null && item.costo !== undefined) ? item.costo : '';
  }
  const inputMargen = tr.querySelector('input[data-campo="margen"]');
  if (inputMargen) {
    inputMargen.placeholder = item.margen_aplicado;
    if (forzarInputs || document.activeElement !== inputMargen) {
      inputMargen.value = (item.margen_objetivo !== null && item.margen_objetivo !== undefined) ? item.margen_objetivo : '';
    }
  }
  const inputRef = tr.querySelector('input[data-campo="referencia"]');
  if (inputRef && (forzarInputs || document.activeElement !== inputRef)) {
    inputRef.value = (item.precio_referencia !== null && item.precio_referencia !== undefined) ? item.precio_referencia : '';
  }

  const btnAplicar = tr.querySelector('[data-col="aplicar"]');
  if (btnAplicar) {
    const tieneSugerido = item.precio_sugerido !== null && item.precio_sugerido !== undefined;
    btnAplicar.disabled = !tieneSugerido;
    btnAplicar.className = `px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
      tieneSugerido
        ? 'bg-brand-greenDark hover:bg-brand-greenAccent text-white'
        : 'bg-gray-100 text-gray-400 cursor-not-allowed'
    }`;
  }
}

async function cargarCostosProductos() {
  const tbody = document.getElementById('costosTableBody');
  try {
    const [resMargenes, resCostos] = await Promise.all([
      adminFetch('/api/admin/margenes'),
      adminFetch('/api/admin/costos')
    ]);
    if (resMargenes.status === 403 || resCostos.status === 403) {
      mostrarCostosSinPermiso();
      return;
    }
    if (!resMargenes.ok || !resCostos.ok) {
      tbody.innerHTML = '<tr><td colspan="8" class="p-3 text-rose-600">No se pudieron cargar los costos.</td></tr>';
      return;
    }
    const [margenesData, data] = await Promise.all([resMargenes.json(), resCostos.json()]);
    document.getElementById('costosSinPermiso').classList.add('hidden');
    document.getElementById('costosPanel').classList.remove('hidden');

    renderBloqueMargenes(margenesData);

    const productos = data.productos || [];
    costosProductosPorId = {};
    productos.forEach(p => { costosProductosPorId[p.id] = p; });

    if (!productos.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="p-3 text-gray-400">Todavía no hay productos cargados.</td></tr>';
      return;
    }
    tbody.innerHTML = productos.map(htmlFilaCosto).join('');
  } catch (e) {
    console.error('Error al cargar costos:', e);
  }
}

function guardarCostoFila(inputEl) {
  const tr = inputEl.closest('tr');
  if (!tr) return;
  const productoId = tr.dataset.productoId;
  const anterior = costosProductosPorId[productoId];

  const inputCosto = tr.querySelector('input[data-campo="costo"]');
  const inputMargen = tr.querySelector('input[data-campo="margen"]');
  const inputRef = tr.querySelector('input[data-campo="referencia"]');

  const costoStr = inputCosto.value.trim();
  const costo = costoStr === '' ? 0 : Number(costoStr);
  if (!Number.isInteger(costo) || costo < 0 || costo > 10000000) {
    alert('El costo tiene que ser un número entero entre 0 y 10.000.000.');
    if (anterior) actualizarFilaCostoEnDom(tr, anterior, true);
    return;
  }

  const margenStr = inputMargen.value.trim();
  let margenObjetivo = null;
  if (margenStr !== '') {
    const margenNum = Number(margenStr);
    if (!Number.isInteger(margenNum) || margenNum < 0 || margenNum > 90) {
      alert('El margen objetivo tiene que ser un número entero entre 0 y 90.');
      if (anterior) actualizarFilaCostoEnDom(tr, anterior, true);
      return;
    }
    margenObjetivo = margenNum;
  }

  const refStr = inputRef.value.trim();
  let precioReferencia = null;
  if (refStr !== '') {
    const refNum = Number(refStr);
    if (!Number.isInteger(refNum) || refNum < 0 || refNum > 10000000) {
      alert('El precio de referencia tiene que ser un número entero entre 0 y 10.000.000.');
      if (anterior) actualizarFilaCostoEnDom(tr, anterior, true);
      return;
    }
    precioReferencia = refNum;
  }

  // Guardamos la promesa en curso para que, si enseguida tocan "Aplicar",
  // espere a que termine este guardado antes de leer el precio sugerido.
  const promesa = (async () => {
    try {
      const res = await adminFetch(`/api/admin/costos/${encodeURIComponent(productoId)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          costo,
          margen_objetivo: margenObjetivo,
          precio_referencia: precioReferencia
        })
      });
      if (res.status === 403) {
        mostrarCostosSinPermiso();
        return;
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        alert(data.detail || 'No se pudo guardar el costo.');
        if (anterior) actualizarFilaCostoEnDom(tr, anterior, true);
        return;
      }
      costosProductosPorId[productoId] = data;
      actualizarFilaCostoEnDom(tr, data);
    } catch (e) {
      alert('Error de conexión al guardar el costo.');
      if (anterior) actualizarFilaCostoEnDom(tr, anterior, true);
    } finally {
      if (costosGuardandoPorId[productoId] === promesa) {
        delete costosGuardandoPorId[productoId];
      }
    }
  })();
  costosGuardandoPorId[productoId] = promesa;
}

async function aplicarPrecioSugeridoFila(btnEl) {
  const tr = btnEl.closest('tr');
  if (!tr) return;
  const productoId = tr.dataset.productoId;
  if (costosGuardandoPorId[productoId]) {
    await costosGuardandoPorId[productoId];
  }
  const item = costosProductosPorId[productoId];
  if (!item || item.precio_sugerido === null || item.precio_sugerido === undefined) {
    alert('Cargá el costo antes de aplicar el precio sugerido.');
    return;
  }

  const mensaje = `¿Cambiar el precio de ${item.nombre} de ${formatearPesos(item.precio)} a ${formatearPesos(item.precio_sugerido)}?`;
  if (!confirm(mensaje)) return;

  try {
    const res = await adminFetch(`/api/admin/costos/${encodeURIComponent(productoId)}/aplicar`, {
      method: 'POST'
    });
    if (res.status === 403) {
      mostrarCostosSinPermiso();
      return;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      alert(data.detail || 'No se pudo aplicar el precio sugerido.');
      return;
    }
    await loadAdminProducts();
  } catch (e) {
    alert('Error de conexión al aplicar el precio sugerido.');
  }
}


function handleCatSelectChange() {
  const select = document.getElementById('prodCatSelect');
  const customInput = document.getElementById('prodCatCustom');
  if (select.value === '__nueva__') {
    customInput.classList.remove('hidden');
    customInput.focus();
  } else {
    customInput.classList.add('hidden');
  }
}

function handleImageUpload(event) {
  const file = event.target.files[0];
  if (!file) return;
  if (!file.type.startsWith('image/')) {
    alert('El archivo tiene que ser una imagen (JPG, PNG, WEBP, etc).');
    event.target.value = '';
    return;
  }
  const MAX_BYTES = 2 * 1024 * 1024; // 2MB
  if (file.size > MAX_BYTES) {
    alert('La imagen pesa demasiado (máximo 2MB). Elegí una más liviana o comprimila antes de subirla.');
    event.target.value = '';
    return;
  }
  const reader = new FileReader();
  reader.onload = function(e) {
    const base64Data = e.target.result;
    document.getElementById('prodImageBase64').value = base64Data;
    document.getElementById('imagePreview').src = base64Data;
    document.getElementById('imagePreviewContainer').classList.remove('hidden');
  };
  reader.readAsDataURL(file);
}

function toggleStockFields() {
  const checked = document.getElementById('prodControlaStock').checked;
  document.getElementById('prodStockFields').classList.toggle('hidden', !checked);
}

function openProductModal(prod = null) {
  document.getElementById('productModal').classList.remove('hidden');
  document.getElementById('imagePreviewContainer').classList.add('hidden');
  document.getElementById('prodFileInput').value = '';

  if (prod) {
    document.getElementById('productModalTitle').innerText = 'Modificar Producto';
    document.getElementById('prodEditId').value = prod.id;
    document.getElementById('prodId').value = prod.id;
    document.getElementById('prodName').value = prod.nombre;
    document.getElementById('prodCatSelect').value = prod.categoria;
    document.getElementById('prodPrice').value = prod.precio;
    document.getElementById('prodBadge').value = prod.badge || '';
    document.getElementById('prodDesc').value = prod.descripcion || '';
    document.getElementById('prodImageBase64').value = prod.imagen_url || '';
    document.getElementById('prodControlaStock').checked = !!prod.controla_stock;
    document.getElementById('prodStockActual').value = prod.stock_actual || 0;
    document.getElementById('prodStockMinimo').value = prod.stock_minimo || 5;
    toggleStockFields();
    if (prod.imagen_url) {
      document.getElementById('imagePreview').src = prod.imagen_url;
      document.getElementById('imagePreviewContainer').classList.remove('hidden');
    }
  } else {
    document.getElementById('productModalTitle').innerText = 'Nuevo Producto';
    document.getElementById('prodEditId').value = '';
    // ID automático generado con timestamp aleatorio
    document.getElementById('prodId').value = 'prod_' + Date.now().toString().slice(-6) + Math.floor(Math.random()*1000).toString();
    document.getElementById('productForm').reset();
    document.getElementById('prodImageBase64').value = '';
    document.getElementById('prodControlaStock').checked = false;
    toggleStockFields();
  }
  lucide.createIcons();
}

function closeProductModal() { document.getElementById('productModal').classList.add('hidden'); }

async function editProduct(id) {
  const res = await fetch(`/api/productos`);
  const prods = await res.json();
  const p = prods.find(item => item.id === id);
  if (p) openProductModal(p);
}

async function deleteProduct(id) {
  if (confirm(`¿Estás seguro de eliminar el producto ${id}?`)) {
    await adminFetch(`/api/productos/${id}`, { method: 'DELETE' });
    loadAdminProducts();
  }
}

async function saveProduct(e) {
  e.preventDefault();
  const editId = document.getElementById('prodEditId').value;
  let categoria = document.getElementById('prodCatSelect').value;
  if (categoria === '__nueva__') {
    categoria = document.getElementById('prodCatCustom').value.trim().toLowerCase().replace(/\\s+/g, '-');
  }

  const imagenUrl = document.getElementById('prodImageBase64').value || 'https://images.unsplash.com/photo-1510591509098-f4fdc6d0ff04?auto=format&fit=crop&w=800&q=80';

  const controlaStock = document.getElementById('prodControlaStock').checked;
  const data = {
    id: document.getElementById('prodId').value.trim(),
    nombre: document.getElementById('prodName').value.trim(),
    categoria: categoria,
    precio: parseInt(document.getElementById('prodPrice').value),
    badge: document.getElementById('prodBadge').value.trim() || 'Especialidad',
    descripcion: document.getElementById('prodDesc').value.trim(),
    imagen_url: imagenUrl,
    controla_stock: controlaStock ? 1 : 0,
    stock_minimo: controlaStock ? (parseInt(document.getElementById('prodStockMinimo').value) || 5) : 5
  };
  // El stock_actual solo se manda al CREAR el producto (stock inicial). Al
  // editar uno existente no se incluye acá, para no pisar con un valor
  // viejo el stock real si cambió por ventas mientras el modal estaba
  // abierto — para ajustar stock de un producto ya creado se usan los
  // botones +/-/+10 de la tarjeta, que suman/restan en vez de reemplazar.
  if (!editId) {
    data.stock_actual = controlaStock ? (parseInt(document.getElementById('prodStockActual').value) || 0) : 0;
  }

  let res;
  if (editId) {
    res = await adminFetch(`/api/productos/${editId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
  } else {
    res = await adminFetch(`/api/productos`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
  }
  if (!res.ok) return;
  closeProductModal();
  loadAdminProducts();
}
