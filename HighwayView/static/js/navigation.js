/* 导航模块 */

const pageTitleMap = {
  'dashboard': '仪表盘',
  'devices': '设备',
  'alerts': '告警',
  'points': '数据点位',
  'pipelines': '流转',
  'plugins': '插件',
  'logs': '日志'
};

function initNavigation() {
  document.querySelectorAll('.nav-item').forEach(item => {
    // 点击导航
    item.addEventListener('click', () => navigateTo(item));

    // 键盘导航：Enter / Space 触发
    item.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        navigateTo(item);
      }
    });
  });

  // ESC 关闭模态框
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
  });

  // 点击模态框外部关闭
  const modal = document.getElementById('modal');
  if (modal) {
    modal.addEventListener('click', (e) => {
      if (e.target === e.currentTarget) closeModal();
    });
  }
}

/** 导航到指定页面 */
function navigateTo(item) {
  document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
  item.classList.add('active');
  const page = item.dataset.page;

  document.querySelectorAll('.page').forEach(p => {
    p.classList.remove('active', 'no-animation');
  });

  const targetPage = document.getElementById('page-' + page);
  if (targetPage) {
    targetPage.classList.add('active');
    targetPage.style.animation = 'fadeIn 0.3s ease-out';
  }

  document.getElementById('page-title').textContent = pageTitleMap[page] || page;
  document.getElementById('breadcrumb').textContent = '/ ' + (pageTitleMap[page] || page) + ' /';
  track('page_view', { page });
  loadPageData(page);
}

function loadPageData(page) {
  if (page === 'dashboard') loadDashboard();
  else if (page === 'devices') loadDevices();
  else if (page === 'alerts') loadAlerts();
  else if (page === 'points') loadDataPoints();
  else if (page === 'pipelines') loadPipelines();
  else if (page === 'plugins') loadPlugins();
  else if (page === 'logs') loadLogs();
}

function refreshData() {
  const active = document.querySelector('.nav-item.active');
  if (active) loadPageData(active.dataset.page);
}
