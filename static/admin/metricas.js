// Pantalla de Métricas (dashboard con gráficos).

let chartProductsInstance = null;
let chartPaymentsInstance = null;

async function loadDashboard() {
  try {
    const res = await adminFetch('/api/admin/metrics');
    if (!res.ok) return;
    const data = await res.json();

    document.getElementById('kpiTotalPedidos').innerText = data.total_pedidos;
    document.getElementById('kpiTotalIngresos').innerText = `$${data.total_ingresos.toLocaleString('es-AR')}`;
    document.getElementById('kpiTicketPromedio').innerText = `$${data.ticket_promedio.toLocaleString('es-AR')}`;

    const ctxP = document.getElementById('chartTopProducts').getContext('2d');
    if (chartProductsInstance) chartProductsInstance.destroy();
    chartProductsInstance = new Chart(ctxP, {
      type: 'bar',
      data: {
        labels: data.top_productos.map(p => p.nombre),
        datasets: [{ label: 'Unidades', data: data.top_productos.map(p => p.unidades_pedidas), backgroundColor: '#DB6A86', borderRadius: 8 }]
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }
    });

    const ctxPay = document.getElementById('chartPaymentMethods').getContext('2d');
    if (chartPaymentsInstance) chartPaymentsInstance.destroy();
    chartPaymentsInstance = new Chart(ctxPay, {
      type: 'doughnut',
      data: {
        labels: data.por_medio_pago.map(p => p.medio_pago),
        datasets: [{ data: data.por_medio_pago.map(p => p.cantidad), backgroundColor: ['#2D4B35', '#DB6A86', '#EAA838'] }]
      },
      options: { responsive: true, maintainAspectRatio: false }
    });

    const tbody = document.getElementById('recentOrdersTableBody');
    tbody.innerHTML = data.pedidos_recientes.map(p => `
      <tr class="hover:bg-brand-pinkLight/50 transition-colors">
        <td class="p-3 font-bold text-brand-greenDark">#${p.id}</td>
        <td class="p-3 font-semibold">${escapeHtml(p.cliente_nombre)}</td>
        <td class="p-3 text-brand-pinkDark font-bold">${p.tiempo_retiro}</td>
        <td class="p-3">${p.medio_pago}</td>
        <td class="p-3 font-black text-brand-greenDark">$${p.total.toLocaleString('es-AR')}</td>
        <td class="p-3 text-[11px] text-gray-500">${escapeHtml(p.notas) || '-'}</td>
        <td class="p-3 text-[10px] text-gray-400">${p.fecha}</td>
      </tr>
    `).join('');
  } catch (e) { console.error(e); }
  lucide.createIcons();
}
