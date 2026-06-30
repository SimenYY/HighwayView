/* 导航模块 */

// 页面标题映射
const pageTitleMap = {
  'dashboard': '仪表盘',
  'templates': '设备模板',
  'devices': '设备管理',
  'points': '数据点位',
  'pipelines': '数据管道',
  'rules': '规则引擎',
  'plugins': '插件管理',
  'logs': '系统日志'
};

// 初始化导航
function initNavigation() {
  document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', () => {
      document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
      item.classList.add('active');
      const page = item.dataset.page;
      
      // 页面切换动画
      document.querySelectorAll('.page').forEach(p => {
        p.classList.remove('active');
        p.style.animation = '';
      });
      
      const targetPage = document.getElementById('page-' + page);
      targetPage.classList.add('active');
      targetPage.style.animation = 'fadeIn 0.3s ease-out';
      
      document.getElementById('page-title').textContent = pageTitleMap[page] || page;
      document.getElementById('breadcrumb').textContent = '/ ' + (pageTitleMap[page] || page) + ' /';
      loadPageData(page);
    });
  });
}

// 加载页面数据
function loadPageData(page) {
  if (page === 'dashboard') loadDashboard();
  else if (page === 'templates') loadTemplates();
  else if (page === 'devices') loadDevices();
  else if (page === 'points') { loadDeviceFilter(); loadPoints(); }
  else if (page === 'pipelines') loadPipelines();
  else if (page === 'rules') loadRules();
  else if (page === 'plugins') loadPlugins();
  else if (page === 'logs') loadLogs();
}

// 刷新数据
function refreshData() {
  const active = document.querySelector('.nav-item.active');
  if (active) loadPageData(active.dataset.page);
}
