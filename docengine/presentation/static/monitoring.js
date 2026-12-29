(() => {
  const modeLabels = {hybrid: 'Híbrido', local_lan: 'Local LAN', cloud: 'Cloud', pwa: 'PWA', apk: 'APK'};
  const healthLabels = {online: 'En línea', offline: 'Offline', degraded: 'Degradado', unknown: 'Desconocido'};
  const levelLabels = {info: 'Info', warn: 'Advertencia', security: 'Seguridad', error: 'Error'};
  const $ = (selector) => document.querySelector(selector);
  let deploymentKey = '';
  let latestEvents = [];
  let loading = false;

  const escapeHtml = (value) => String(value ?? '').replace(/[&<>'"]/g, (char) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;'
  })[char]);
  const formatDate = (value) => value ? new Date(value).toLocaleString('es-VE') : '—';

  function setBadge(text, className) {
    const badge = $('#connection-badge');
    if (badge) { badge.textContent = text; badge.className = `badge ${className}`; }
  }

  function renderDeploymentOptions(rows) {
    const select = $('#log-deployment');
    if (!select) return;
    const selected = select.value;
    select.innerHTML = '<option value="">Todos los despliegues</option>' + rows.map((d) =>
      `<option value="${d.id}">${escapeHtml(d.business_name)} · ${escapeHtml(d.product_name)}</option>`
    ).join('');
    select.value = selected;
  }

  function renderDeployments(rows) {
    const body = $('#deployments-table tbody');
    if (!body) return;
    const count = $('#deployment-count');
    if (count) count.textContent = `${rows.length} ${rows.length === 1 ? 'despliegue' : 'despliegues'}`;
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="6" class="empty">No hay despliegues registrados.</td></tr>';
      return;
    }
    body.innerHTML = rows.map((d) => `<tr data-deployment-id="${d.id}">
      <td class="cell-title">${escapeHtml(d.business_name)}</td>
      <td>${escapeHtml(d.product_name)}</td>
      <td>${escapeHtml(modeLabels[d.mode] || d.mode)}</td>
      <td>${escapeHtml(d.app_version)}</td>
      <td><span class="badge ${escapeHtml(d.health_status)}">${escapeHtml(healthLabels[d.health_status] || d.health_status)}</span></td>
      <td>${escapeHtml(formatDate(d.last_heartbeat_at))}</td></tr>`).join('');
  }

  function renderEvents(events) {
    const body = $('#event-feed');
    if (!body) return;
    const level = $('#log-level')?.value || '';
    const deployment = $('#log-deployment')?.value || '';
    const filtered = events.filter((event) =>
      (!level || event.level === level) &&
      (!deployment || String(event.deployment_id) === deployment)
    );
    if (!filtered.length) {
      body.innerHTML = '<tr><td colspan="5" class="empty">No hay eventos con estos filtros.</td></tr>';
      return;
    }
    body.innerHTML = filtered.map((event) => `<tr data-level="${escapeHtml(event.level)}" data-deployment-id="${event.deployment_id}">
      <td class="nowrap">${escapeHtml(formatDate(event.created_at))}</td>
      <td><span class="badge level-${escapeHtml(event.level)}">${escapeHtml(levelLabels[event.level] || event.level)}</span></td>
      <td>${escapeHtml(event.business_name)}<div class="cell-sub">${escapeHtml(event.product_name)}</div></td>
      <td class="cell-title">${escapeHtml(event.event_type)}</td>
      <td>${escapeHtml(event.message)}</td></tr>`).join('');
  }

  async function loadState() {
    if (!deploymentKey || loading) return;
    loading = true;
    try {
      const response = await fetch('/api/telemetry/state', {
        cache: 'no-store',
        headers: {'X-Deployment-Key': deploymentKey},
      });
      if (response.status === 401) {
        deploymentKey = '';
        setBadge('Clave inválida', 'offline');
        const status = $('#auth-status');
        if (status) status.textContent = 'La clave no es válida. Pega una clave de despliegue nuevamente.';
        return;
      }
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const state = await response.json();
      const rows = state.deployments || [];
      latestEvents = state.events || [];
      renderDeploymentOptions(rows);
      renderDeployments(rows);
      renderEvents(latestEvents);
      $('#monitoring-data').hidden = false;
      setBadge('En línea', 'online');
      const updated = $('#last-updated');
      if (updated) updated.textContent = `Actualizado ${new Date().toLocaleTimeString('es-VE')}`;
    } catch (error) {
      setBadge('Sin conexión', 'offline');
      console.error('No se pudo actualizar el monitoreo', error);
    } finally {
      loading = false;
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('#telemetry-connection')?.addEventListener('submit', (event) => {
      event.preventDefault();
      const input = $('#deployment-key');
      const key = input?.value.trim() || '';
      if (!key) return;
      deploymentKey = key;
      if (input) input.value = '';
      loadState();
    });
    $('#log-level')?.addEventListener('change', () => renderEvents(latestEvents));
    $('#log-deployment')?.addEventListener('change', () => renderEvents(latestEvents));
    window.setInterval(loadState, 5000);
  });
})();
