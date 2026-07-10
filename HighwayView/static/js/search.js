/* 全局搜索模块 — 命令面板式设备/管道模糊匹配 */

let _searchCache = null; // { devices: [], pipelines: [] }
let _searchIdx = -1;     // 当前高亮索引
let _searchItems = [];   // 当前结果 DOM 节点列表

/** 初始化搜索监听 */
function initSearch() {
  const input = document.getElementById('global-search');
  const panel = document.getElementById('search-panel');
  if (!input || !panel) return;

  input.addEventListener('input', () => performSearch());
  input.addEventListener('focus', () => { if (_searchCache) performSearch(); });

  // 键盘导航
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); moveFocus(1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); moveFocus(-1); }
    else if (e.key === 'Enter') { e.preventDefault(); selectFocused(); }
    else if (e.key === 'Escape') { closeSearch(); }
  });

  // 点击外部关闭
  document.addEventListener('click', (e) => {
    if (!e.target.closest('#search-wrap')) closeSearch();
  });

  // 全局快捷键
  document.addEventListener('keydown', (e) => {
    // 不在输入框内才触发页面切换快捷键
    const isInput = e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'SELECT';

    // Ctrl+K: 全局搜索
    if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
      e.preventDefault();
      input.focus();
      input.select();
      return;
    }

    // Ctrl+R: 刷新当前页面
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key === 'r') {
      e.preventDefault();
      refreshData();
      return;
    }

    // Ctrl+1~6: 快速切换导航页面
    if ((e.ctrlKey || e.metaKey) && !isInput) {
      const pageKeys = { '1': 'dashboard', '2': 'devices', '3': 'points', '4': 'pipelines', '5': 'plugins', '6': 'logs' };
      const page = pageKeys[e.key];
      if (page) {
        e.preventDefault();
        const nav = document.querySelector(`.nav-item[data-page="${page}"]`);
        if (nav) navigateTo(nav);
      }
    }
  });
}

/** 预热搜索缓存 */
async function warmSearchCache() {
  if (_searchCache) return;
  try {
    const [devices, pipelines] = await Promise.all([
      api('/devices'),
      api('/pipelines'),
    ]);
    _searchCache = { devices, pipelines };
  } catch {
    _searchCache = { devices: [], pipelines: [] };
  }
}

/** 执行搜索 */
async function performSearch() {
  await warmSearchCache();
  const input = document.getElementById('global-search');
  const panel = document.getElementById('search-panel');
  const q = input.value.trim().toLowerCase();

  if (!q) { closeSearch(); return; }
  if (!_searchCache) return;

  _searchIdx = -1;
  _searchItems = [];

  const dResults = _searchCache.devices.filter(d =>
    d.name.toLowerCase().includes(q) ||
    (d.id || '').toLowerCase().includes(q) ||
    (d.config?.ip || '').toLowerCase().includes(q)
  );
  const pResults = _searchCache.pipelines.filter(p =>
    (p.name || '').toLowerCase().includes(q) ||
    (p.id || '').toLowerCase().includes(q)
  );

  const total = dResults.length + pResults.length;
  if (total === 0) {
    panel.innerHTML = '<div class="search-empty">未找到匹配结果</div>';
  } else {
    let html = '';
    if (dResults.length) {
      html += '<div class="search-group">设备 (' + dResults.length + ')</div>';
      dResults.slice(0, 8).forEach(d => {
        const statusClass = d.reachable ? 'online' : 'offline';
        const statusLabel = d.reachable ? '在线' : '离线';
        html += `<div class="search-item" data-type="device" data-id="${esc(d.id)}" onclick="navigateToDevice('${esc(d.id)}')">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>
          <span class="search-item-name">${esc(d.name)}</span>
          <span class="search-item-badge ${statusClass}">${statusLabel}</span>
        </div>`;
      });
      if (dResults.length > 8) html += `<div class="search-group">… 还有 ${dResults.length - 8} 个设备</div>`;
    }
    if (pResults.length) {
      html += '<div class="search-group">流转 (' + pResults.length + ')</div>';
      pResults.slice(0, 8).forEach(p => {
        html += `<div class="search-item" data-type="pipeline" data-id="${esc(p.id)}" onclick="navigateToPipeline('${esc(p.id)}')">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
          <span class="search-item-name">${esc(p.name || p.id || '未命名流转')}</span>
        </div>`;
      });
      if (pResults.length > 8) html += `<div class="search-group">… 还有 ${pResults.length - 8} 个流转</div>`;
    }
    panel.innerHTML = html;
  }

  panel.classList.add('open');
  document.getElementById('global-search').setAttribute('aria-expanded', 'true');
  _searchItems = Array.from(panel.querySelectorAll('.search-item'));
}

/** 键盘移动光标 */
function moveFocus(delta) {
  if (!_searchItems.length) return;
  _searchIdx = (_searchIdx + delta + _searchItems.length) % _searchItems.length;
  _searchItems.forEach((el, i) => {
    el.classList.toggle('focused', i === _searchIdx);
    if (i === _searchIdx) el.scrollIntoView({ block: 'nearest' });
  });
}

/** 选中当前高亮项 */
function selectFocused() {
  if (_searchIdx >= 0 && _searchIdx < _searchItems.length) {
    _searchItems[_searchIdx].click();
  }
}

/** 关闭搜索面板 */
function closeSearch() {
  const panel = document.getElementById('search-panel');
  panel.classList.remove('open');
  panel.innerHTML = '';
  _searchIdx = -1;
  _searchItems = [];
  document.getElementById('global-search').setAttribute('aria-expanded', 'false');
}

/** 搜索结果导航 — 跳转到设备 */
function navigateToDevice(id) {
  closeSearch();
  document.getElementById('global-search').value = '';
  // 切换到设备页面并打开详情
  document.querySelectorAll('.nav-item').forEach(el => el.classList.remove('active'));
  const deviceNav = document.querySelector('.nav-item[data-page="devices"]');
  if (deviceNav) deviceNav.classList.add('active');
  document.querySelectorAll('.page').forEach(el => el.classList.remove('active'));
  document.getElementById('page-devices').classList.add('active');
  document.getElementById('page-title').textContent = '设备管理';
  document.getElementById('breadcrumb').textContent = '设备 /';
  loadDevices();
  // small delay to let devices load, then show detail
  setTimeout(() => showDeviceDetail(id), 500);
}

/** 搜索结果导航 — 跳转到流转 */
function navigateToPipeline(id) {
  closeSearch();
  document.getElementById('global-search').value = '';
  document.querySelectorAll('.nav-item').forEach(el => el.classList.remove('active'));
  const pipeNav = document.querySelector('.nav-item[data-page="pipelines"]');
  if (pipeNav) pipeNav.classList.add('active');
  document.querySelectorAll('.page').forEach(el => el.classList.remove('active'));
  document.getElementById('page-pipelines').classList.add('active');
  document.getElementById('page-title').textContent = '数据流转';
  document.getElementById('breadcrumb').textContent = '数据流转 /';
  loadPipelines();
}
