/* 仪表盘模块 — 第一性原理指标：设备健康 / 采集点位 / 流转吞吐 / 近期告警 */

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
    const [devices, points, pipelines, dLogs, pLogs, alertEvents] = await Promise.all([
      api('/devices'),
      api('/data-points'),
      api('/pipelines'),
      api('/logs/device?limit=200'),
      api('/logs/pipeline?limit=200'),
      api('/alerts?active=true'),
    ]);

    // —— 设备健康 ——
    const total = devices.length;
    const healthy = devices.filter(d => d.driver_running && d.ip_reachable && d.reachable).length;
    const alert = devices.filter(d => d.driver_running && !(d.ip_reachable && d.reachable)).length;
    const stopped = devices.filter(d => !d.driver_running && d.enabled).length;
    animateValue('stat-healthy', healthy);
    document.getElementById('sub-healthy').innerHTML =
      `<span class="accent">${healthy}/${total} 正常</span> · ` +
      `<span class="danger">${alert} 异常</span> · ` +
      `<span class="warn">${stopped} 停止</span>`;

    // —— 采集点位 ——
    const ptTotal = points.length;
    const ptMapped = points.filter(p => p.mapped).length;
    const coverage = ptTotal ? Math.round(ptMapped / ptTotal * 100) : 0;
    const ptDevices = new Set(points.map(p => p.device_id)).size;
    animateValue('stat-points', ptTotal);
    document.getElementById('sub-points').innerHTML =
      `<span class="accent">${ptMapped} 已映射</span> · ` +
      `覆盖率 ${coverage}% · ${ptDevices} 设备`;

    // —— 流转吞吐 ——
    const enabledPipelines = pipelines.filter(p => p.enabled).length;
    const pTotal = pLogs.length;
    const pSuccess = pLogs.filter(l => l.status === 'success').length;
    const successRate = pTotal ? Math.round(pSuccess / pTotal * 100) : 0;
    animateValue('stat-flow', enabledPipelines);
    document.getElementById('sub-flow').innerHTML =
      `${pipelines.length} 条配置 · 成功率 ` +
      `<span class="${successRate >= 90 ? 'accent' : 'warn'}">${successRate}%</span>`;

    // —— 近期告警（活动告警数 + 设备日志错误/警告）——
    const activeAlerts = Array.isArray(alertEvents) ? alertEvents.length : 0;
    const errs = dLogs.filter(l => l.level === 'error').length;
    const warns = dLogs.filter(l => l.level === 'warning').length;
    animateValue('stat-alerts', activeAlerts);
    document.getElementById('sub-alerts').innerHTML =
      `<span class="danger">${errs} 错误</span> · <span class="warn">${warns} 警告</span>`;

    renderDashboardCharts(devices, points);

    const deviceMap = {};
    devices.forEach(d => { deviceMap[d.id] = d.name; });
    renderDeviceLogs('dashboard-device-logs', dLogs.slice(0, 10), deviceMap);
    renderPipelineLogs('dashboard-pipeline-logs', pLogs.slice(0, 10));
  } catch (e) {
    console.error('Dashboard load error:', e);
    toast('加载仪表盘数据失败', 'error');
  }
}

/** 渲染仪表面板图表（设备健康分布 + 点位映射覆盖率） */
function renderDashboardCharts(devices, points) {
  // 销毁旧图表
  Object.values(_dashboardCharts).forEach(c => c.destroy());
  _dashboardCharts = {};

  // —— 设备健康分布（互斥分桶，避免在线/运行重叠）——
  const healthy = devices.filter(d => d.driver_running && d.ip_reachable && d.reachable).length;
  const alert = devices.filter(d => d.driver_running && !(d.ip_reachable && d.reachable)).length;
  const stopped = devices.filter(d => !d.driver_running && d.enabled).length;
  const disabled = devices.filter(d => !d.enabled).length;

  const statusCtx = document.getElementById('chart-device-status');
  if (statusCtx) {
    _dashboardCharts.status = new Chart(statusCtx, {
      type: 'doughnut',
      data: {
        labels: ['正常运行', '异常', '已停止', '已禁用'],
        datasets: [{
          data: [healthy, alert, stopped, disabled],
          backgroundColor: [
            'rgba(0, 255, 157, 0.6)',
            'rgba(255, 51, 102, 0.6)',
            'rgba(255, 170, 0, 0.6)',
            'rgba(128, 154, 176, 0.5)',
          ],
          borderColor: ['#00ff9d', '#ff3366', '#ffaa00', '#809ab0'],
          borderWidth: 1,
          hoverBorderWidth: 2,
        }]
      },
      options: {
        ...CHART_DEFAULTS,
        cutout: '62%',
        plugins: {
          ...CHART_DEFAULTS.plugins,
          title: {
            display: true,
            text: `共 ${devices.length} 台 · 正常 ${healthy} · 异常 ${alert}`,
            color: '#6b8a9e',
            font: { family: "'JetBrains Mono', monospace", size: 11 },
            padding: { bottom: 4 }
          }
        }
      }
    });
  }

  // —— 点位映射覆盖率 ——
  const ptMapped = points.filter(p => p.mapped).length;
  const ptUnmapped = points.length - ptMapped;
  const covCtx = document.getElementById('chart-point-coverage');
  if (covCtx) {
    _dashboardCharts.coverage = new Chart(covCtx, {
      type: 'doughnut',
      data: {
        labels: ['已映射', '未映射'],
        datasets: [{
          data: [ptMapped, ptUnmapped],
          backgroundColor: [
            'rgba(0, 212, 255, 0.6)',
            'rgba(128, 154, 176, 0.4)',
          ],
          borderColor: ['#00d4ff', '#809ab0'],
          borderWidth: 1,
          hoverBorderWidth: 2,
        }]
      },
      options: {
        ...CHART_DEFAULTS,
        cutout: '62%',
        plugins: {
          ...CHART_DEFAULTS.plugins,
          title: {
            display: true,
            text: `共 ${points.length} 点位 · 覆盖率 ${points.length ? Math.round(ptMapped / points.length * 100) : 0}%`,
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
