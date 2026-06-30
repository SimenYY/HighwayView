/* 仪表盘模块 */

async function loadDashboard() {
  try {
    const [devices, pipelines, rules] = await Promise.all([
      api('/devices'), api('/pipelines'), api('/rules'),
    ]);
    
    // 数字动画效果
    animateValue('stat-devices', devices.length);
    animateValue('stat-online', devices.filter(d => d.status === 'online').length);
    animateValue('stat-pipelines', pipelines.length);
    animateValue('stat-rules', rules.length);

    const [dLogs, pLogs] = await Promise.all([
      api('/logs/device?limit=10'), api('/logs/pipeline?limit=10'),
    ]);
    renderDeviceLogs('dashboard-device-logs', dLogs);
    renderPipelineLogs('dashboard-pipeline-logs', pLogs);
  } catch (e) { console.error(e); }
}

// 数字递增动画
function animateValue(elementId, target) {
  const el = document.getElementById(elementId);
  if (!el) return;
  
  const start = parseInt(el.textContent) || 0;
  const duration = 500;
  const startTime = performance.now();
  
  function update(currentTime) {
    const elapsed = currentTime - startTime;
    const progress = Math.min(elapsed / duration, 1);
    
    // easeOutQuart
    const eased = 1 - Math.pow(1 - progress, 4);
    const current = Math.round(start + (target - start) * eased);
    
    el.textContent = current;
    
    if (progress < 1) {
      requestAnimationFrame(update);
    }
  }
  
  requestAnimationFrame(update);
}
