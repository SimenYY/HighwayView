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
    animateValue('stat-online', devices.filter(d => d.reachable).length);
    animateValue('stat-pipelines', pipelines.length);

    // 图表
    renderDashboardCharts(devices, pipelines);

    // 日志
    const [dLogs, pLogs] = await Promise.all([
      api('/logs/device?limit=10'), api('/logs/pipeline?limit=10'),
    ]);
    renderDeviceLogs('dashboard-device-logs', dLogs);
    renderPipelineLogs('dashboard-pipeline-logs', pLogs);
  } catch (e) {
    console.error('Dashboard load error:', e);
    toast('加载仪表盘数据失败', 'error');
  }
}

/** 渲染仪表面板所有图表 */
function renderDashboardCharts(devices, pipelines) {
  // 销毁旧图表
  Object.values(_dashboardCharts).forEach(c => c.destroy());
  _dashboardCharts = {};

  // 图表1: 设备状态分布 (环形图)
  const online = devices.filter(d => d.reachable).length;
  const offline = devices.length - online;
  const running = devices.filter(d => d.driver_running).length;
  const stopped = devices.length - running;
  const alert = devices.filter(d => d.driver_running && !d.reachable).length;

  const statusCtx = document.getElementById('chart-device-status');
  if (statusCtx) {
    _dashboardCharts.status = new Chart(statusCtx, {
      type: 'doughnut',
      data: {
        labels: ['在线', '离线', '运行中', '已停止'],
        datasets: [{
          data: [online, offline, running, stopped],
          backgroundColor: [
            'rgba(0, 255, 157, 0.6)',
            'rgba(255, 51, 102, 0.5)',
            'rgba(51, 153, 255, 0.6)',
            'rgba(107, 138, 158, 0.5)',
          ],
          borderColor: [
            '#00ff9d',
            '#ff3366',
            '#3399ff',
            '#6b8a9e',
          ],
          borderWidth: 1,
          hoverBorderWidth: 2,
        }]
      },
      options: {
        ...CHART_DEFAULTS,
        cutout: '65%',
        plugins: {
          ...CHART_DEFAULTS.plugins,
          title: {
            display: true,
            text: `共 ${devices.length} 台 · 异常 ${alert}`,
            color: '#6b8a9e',
            font: { family: "'JetBrains Mono', monospace", size: 11 },
            padding: { bottom: 4 }
          }
        }
      }
    });
  }

  // 图表2: 驱动类型分布 (横向柱状图)
  const typeCount = {};
  devices.forEach(d => {
    const t = d.protocol_type || '未指定';
    typeCount[t] = (typeCount[t] || 0) + 1;
  });
  const typeLabels = Object.keys(typeCount).sort((a, b) => typeCount[b] - typeCount[a]);
  const typeData = typeLabels.map(k => typeCount[k]);

  const typesCtx = document.getElementById('chart-device-types');
  if (typesCtx) {
    _dashboardCharts.types = new Chart(typesCtx, {
      type: 'bar',
      data: {
        labels: typeLabels,
        datasets: [{
          label: '设备数量',
          data: typeData,
          backgroundColor: typeLabels.map((_, i) =>
            `hsla(${160 + i * 40}, 100%, 55%, 0.5)`
          ),
          borderColor: typeLabels.map((_, i) =>
            `hsl(${160 + i * 40}, 100%, 55%)`
          ),
          borderWidth: 1,
          borderRadius: 4,
          hoverBorderWidth: 2,
        }]
      },
      options: {
        ...CHART_DEFAULTS,
        indexAxis: 'y',
        scales: {
          x: {
            grid: { color: 'rgba(36, 52, 71, 0.4)' },
            ticks: {
              color: '#6b8a9e',
              font: { family: "'JetBrains Mono', monospace", size: 10 },
              stepSize: 1,
            },
            border: { color: '#243447' },
          },
          y: {
            grid: { display: false },
            ticks: {
              color: '#809ab0',
              font: { family: "'JetBrains Mono', monospace", size: 10 },
            },
            border: { color: '#243447' },
          },
        },
        plugins: {
          ...CHART_DEFAULTS.plugins,
          legend: { display: false },
        }
      }
    });
  }

  // 图表3: 管道数据流转 (管道数量 + 活跃/非活跃)
  const activePipes = pipelines.filter(p => p.is_active).length;
  const inactivePipes = pipelines.length - activePipes;

  const alertsCtx = document.getElementById('chart-alerts');
  if (alertsCtx && pipelines.length > 0) {
    _dashboardCharts.alerts = new Chart(alertsCtx, {
      type: 'bar',
      data: {
        labels: ['管道状态'],
        datasets: [
          {
            label: '活跃',
            data: [activePipes],
            backgroundColor: 'rgba(0, 255, 157, 0.5)',
            borderColor: '#00ff9d',
            borderWidth: 1,
            borderRadius: 4,
          },
          {
            label: '非活跃',
            data: [inactivePipes],
            backgroundColor: 'rgba(107, 138, 158, 0.5)',
            borderColor: '#6b8a9e',
            borderWidth: 1,
            borderRadius: 4,
          },
        ]
      },
      options: {
        ...CHART_DEFAULTS,
        scales: {
          x: {
            stacked: true,
            grid: { color: 'rgba(36, 52, 71, 0.4)' },
            ticks: { color: '#6b8a9e', font: { family: "'JetBrains Mono', monospace", size: 11 } },
            border: { color: '#243447' },
          },
          y: {
            stacked: true,
            grid: { color: 'rgba(36, 52, 71, 0.4)' },
            ticks: {
              color: '#809ab0',
              font: { family: "'JetBrains Mono', monospace", size: 11 },
              stepSize: 1,
            },
            border: { color: '#243447' },
          },
        },
        plugins: {
          ...CHART_DEFAULTS.plugins,
          title: {
            display: true,
            text: `共 ${pipelines.length} 条管道`,
            color: '#6b8a9e',
            font: { family: "'JetBrains Mono', monospace", size: 11 },
          }
        }
      }
    });
  } else if (alertsCtx) {
    // No pipes - show empty state
    alertsCtx.parentElement.innerHTML =
      '<div class="empty" style="padding:40px;text-align:center">暂无管道数据</div>';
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
