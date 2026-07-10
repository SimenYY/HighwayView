/* 仪表盘模块 — 统计卡片 + Chart.js 图表 + 最近日志 */

let _dashboardCharts = {};

/** Chart.js 暗色主题默认配置 */
const CHART_DEFAULTS = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      labels: {
        color: '#809ab0',
        font: { family: "'JetBrains Mono', monospace", size: 11 },
        padding: 16,
        usePointStyle: true,
        pointStyleWidth: 8,
      }
    },
    tooltip: {
      backgroundColor: '#131b26',
      titleColor: '#e8f0f8',
      bodyColor: '#809ab0',
      borderColor: '#243447',
      borderWidth: 1,
      padding: 12,
      titleFont: { family: "'Rajdhani', sans-serif", size: 13, weight: '600' },
      bodyFont: { family: "'JetBrains Mono', monospace", size: 11 },
      displayColors: false,
    }
  }
};

async function loadDashboard() {
  showSkeleton('dashboard-device-logs', 5);
  showSkeleton('dashboard-pipeline-logs', 5);

  try {
    const [devices, pipelines] = await Promise.all([
      api('/devices'), api('/pipelines'),
    ]);

    // 统计卡片
    animateValue('stat-devices', devices.length);
    animateValue('stat-running', devices.filter(d => d.driver_running).length);
    animateValue('stat-online', devices.filter(d => d.ip_reachable && d.reachable).length);
    animateValue('stat-pipelines', pipelines.length);

    // 图表
    renderDashboardCharts(devices, pipelines);

    // 日志
    const [dLogs, pLogs] = await Promise.all([
      api('/logs/device?limit=10'), api('/logs/pipeline?limit=10'),
    ]);
    const deviceMap = {};
    devices.forEach(d => { deviceMap[d.id] = d.name; });
    renderDeviceLogs('dashboard-device-logs', dLogs, deviceMap);
    renderPipelineLogs('dashboard-pipeline-logs', pLogs);
  } catch (e) {
    console.error('Dashboard load error:', e);
    toast('加载仪表盘数据失败', 'error');
  }
}

/** 渲染仪表面板图表（单张环形图） */
function renderDashboardCharts(devices, pipelines) {
  // 销毁旧图表
  Object.values(_dashboardCharts).forEach(c => c.destroy());
  _dashboardCharts = {};

  const online = devices.filter(d => d.ip_reachable && d.reachable).length;
  const offline = devices.filter(d => !(d.ip_reachable && d.reachable)).length;
  const running = devices.filter(d => d.driver_running).length;
  const alert = devices.filter(d => d.driver_running && !(d.ip_reachable && d.reachable)).length;

  const statusCtx = document.getElementById('chart-device-status');
  if (statusCtx) {
    _dashboardCharts.status = new Chart(statusCtx, {
      type: 'doughnut',
      data: {
        labels: ['在线', '离线', '运行中', '异常'],
        datasets: [{
          data: [online, offline, running, alert],
          backgroundColor: [
            'rgba(0, 255, 157, 0.6)',
            'rgba(255, 51, 102, 0.5)',
            'rgba(51, 153, 255, 0.6)',
            'rgba(255, 204, 0, 0.6)',
          ],
          borderColor: ['#00ff9d', '#ff3366', '#3399ff', '#ffcc00'],
          borderWidth: 1,
          hoverBorderWidth: 2,
        }]
      },
      options: {
        ...CHART_DEFAULTS,
        cutout: '60%',
        plugins: {
          ...CHART_DEFAULTS.plugins,
          title: {
            display: true,
            text: `共 ${devices.length} 台 · 在线 ${online} · 运行 ${running} · 异常 ${alert}`,
            color: '#6b8a9e',
            font: { family: "'JetBrains Mono', monospace", size: 11 },
            padding: { bottom: 4 }
          }
        }
      }
    });
  }
}

/**
 * 数值动画 —— 从当前值平滑过渡到目标值
 * @param {string} elementId - 元素 ID
 * @param {number} target - 目标值
 */
function animateValue(elementId, target) {
  const el = document.getElementById(elementId);
  if (!el) return;

  const start = parseInt(el.textContent) || 0;
  const duration = 500;
  const startTime = performance.now();

  function update(currentTime) {
    const elapsed = currentTime - startTime;
    const progress = Math.min(elapsed / duration, 1);

    // easeOutQuart 缓动函数
    const eased = 1 - Math.pow(1 - progress, 4);
    const current = Math.round(start + (target - start) * eased);

    el.textContent = current;

    if (progress < 1) {
      requestAnimationFrame(update);
    }
  }

  requestAnimationFrame(update);
}
