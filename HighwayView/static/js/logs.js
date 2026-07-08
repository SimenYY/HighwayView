/* 日志管理模块 - 支持按设备、等级、时间筛选 */

let currentLogTab = 'device';
let _logDevices = [];

async function loadLogFilters() {
  _logDevices = await api('/devices');
  const devSel = document.getElementById('log-device-filter');
  if (devSel) {
    devSel.innerHTML = '<option value="">所有设备</option>' + _logDevices.map(d => `<option value="${esc(d.id)}">${esc(d.name)}</option>`).join('');
  }
}

async function loadLogs() {
  const el = document.getElementById('logs-table');
  if (!el) return;
  showSkeleton('logs-table', 8);

  try {
    if (currentLogTab === 'device') {
      await loadLogFilters();
      const params = new URLSearchParams();
      const devId = document.getElementById('log-device-filter')?.value;
      const level = document.getElementById('log-level-filter')?.value;
      const startTime = document.getElementById('log-start-time')?.value;
      const endTime = document.getElementById('log-end-time')?.value;
      if (devId) params.set('device_id', devId);
      if (level) params.set('level', level);
      if (startTime) params.set('start_time', new Date(startTime).toISOString());
      if (endTime) params.set('end_time', new Date(endTime).toISOString());
      params.set('limit', '500');
      const data = await api('/logs/device?' + params.toString());
      renderDeviceLogs('logs-table', data);
    } else {
      const data = await api('/logs/pipeline?limit=500');
      renderPipelineLogs('logs-table', data);
    }
  } catch (e) {
    el.innerHTML = '<div class="empty">加载日志失败</div>';
    toast(e.message, 'error');
  }
}

function switchLogTab(tab) {
  currentLogTab = tab;
  const deviceTab = document.getElementById('log-tab-device');
  const pipelineTab = document.getElementById('log-tab-pipeline');
  if (deviceTab) {
    deviceTab.classList.toggle('active', tab === 'device');
    deviceTab.setAttribute('aria-pressed', tab === 'device');
  }
  if (pipelineTab) {
    pipelineTab.classList.toggle('active', tab === 'pipeline');
    pipelineTab.setAttribute('aria-pressed', tab === 'pipeline');
  }
  const filterBar = document.getElementById('log-filter-bar');
  if (filterBar) filterBar.style.display = tab === 'device' ? 'flex' : 'none';
  loadLogs();
}
