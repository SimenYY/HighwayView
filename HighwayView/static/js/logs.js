/* 日志管理模块 */

let currentLogTab = 'device';

async function loadLogs() {
  const el = document.getElementById('logs-table');
  if (currentLogTab === 'device') {
    const data = await api('/logs/device?limit=200');
    renderDeviceLogs('logs-table', data);
  } else {
    const data = await api('/logs/pipeline?limit=200');
    renderPipelineLogs('logs-table', data);
  }
}

function switchLogTab(tab) {
  currentLogTab = tab;
  document.getElementById('log-tab-device').classList.toggle('active', tab === 'device');
  document.getElementById('log-tab-pipeline').classList.toggle('active', tab === 'pipeline');
  loadLogs();
}
