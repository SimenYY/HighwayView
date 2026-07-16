/* 数据点位模块 — 映射工作台（易用性增强版）
 *
 * 第一性原理：本页唯一的产品价值，是把"设备自动发现的原始信号"
 * 提炼为"规范化、可复用的数据定义"。因此 UI 的第一性（spine）是映射关系
 *   raw signal ──(alias/unit/topic)──▶ canonical output（下游一次定义，处处复用）
 *
 * 易用性增强（在不破坏映射骨架的前提下，让高频操作更顺手）：
 *  1. 统计卡片可点击 → 联动筛选（点"未映射"卡片直接筛未映射，少一步操作）；
 *  2. 设备组按"未映射优先"排序，待办一眼可见；组头显示未映射计数；
 *  3. 组头「全选本组」复选框 + 工具栏「全部展开/折叠」；
 *  4. 表头排序（名称 / 更新时间 / 映射状态 / 当前值）；
 *  5. 当前值附带单位 + 自动轮询刷新（开关，离开页面自动暂停）；
 *  6. 复制别名按钮（映射好后一键复制到下游配置）；
 *  7. 批量设置单位；空状态引导跳转设备页；搜索清除按钮。
 */

let _pointsDeviceFilterReady = false;
let _pointsCache = [];          // 当前筛选视图下的点位（用于渲染行）
let _pointsAllCache = [];       // 全量点位（用于统计与设备覆盖率，不受筛选影响）
let _mappedFilter = '';         // '' | 'mapped' | 'unmapped'
const _deviceMeta = {};         // device_id -> {name, status, protocol_type}
let _expandedDevices = new Set(); // 已展开的设备组（持久化于会话内）
const _selectedPoints = new Set(); // 批量选中的 point id
let _searchTimer = null;

// 排序状态（全局，应用于所有设备组内的点位行）
let _sortKey = 'name';          // 'name' | 'updated' | 'mapped' | 'value'
let _sortDir = 'asc';           // 'asc' | 'desc'

// 自动轮询
let _autoRefreshTimer = null;
const _AUTO_REFRESH_INTERVAL = 5000;

// 展开状态持久化（跨刷新，避免每次回到页面都重新展开）
const _EXPAND_KEY = 'hv_points_expanded_v1';
let _expandedRestored = false;

// “下一个待映射”导航游标
let _nextUnmappedIdx = -1;
let _pendingJump = null;          // 因搜索过滤需重载后再跳转的目标设备
let _deepLinkDeviceId = null;     // 去映射深链：设备详情→本页定位的目标设备

// 行键盘导航（roving tabindex）
let _activeRowId = null;

/** 属性选择器安全转义（设备 id 可能含特殊字符） */
function attrSel(v) {
  return "'" + String(v).replace(/'/g, "\\'") + "'";
}

const CHEVRON_SVG = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 6 15 12 9 18"/></svg>';
const SORT_ASC_SVG = '<svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 14 12 8 18 14"/></svg>';
const SORT_DESC_SVG = '<svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 10 12 16 18 10"/></svg>';
const COPY_SVG = '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>';

/** 加载数据点位总览（跨设备） */
async function loadDataPoints() {
  const el = document.getElementById('points-groups');
  const deviceFilter = document.getElementById('points-device-filter');
  const searchInput = document.getElementById('points-search');
  if (!el) return;

  showSkeleton('points-groups', 4);
  _selectedPoints.clear(); // 视图切换即清空选择（选择是"当前视图内"的概念）

  // 设备筛选下拉只需初始化一次（保留当前选择），同时缓存设备元信息供组头使用
  if (!_pointsDeviceFilterReady) {
    try {
      const devices = await api('/devices');
      const cur = deviceFilter.value;
      deviceFilter.innerHTML = '<option value="">全部设备</option>' + devices.map(d => {
        _deviceMeta[d.id] = { name: d.name, status: d.status, protocol_type: d.protocol_type };
        return `<option value="${esc(d.id)}">${esc(d.name)}</option>`;
      }).join('');
      deviceFilter.value = cur;
      _pointsDeviceFilterReady = true;
    } catch (e) {
      toast('加载设备列表失败: ' + e.message, 'error');
    }
  }

  // 构建查询参数（服务端过滤，避免大量数据一次性拉到前端）
  const params = new URLSearchParams();
  if (deviceFilter.value) params.set('device_id', deviceFilter.value);
  if (_mappedFilter === 'mapped') params.set('mapped', 'true');
  else if (_mappedFilter === 'unmapped') params.set('mapped', 'false');
  if (searchInput.value.trim()) params.set('search', searchInput.value.trim());

  // 搜索清除按钮显隐
  const clearBtn = document.getElementById('points-search-clear');
  if (clearBtn) clearBtn.hidden = !searchInput.value;

  try {
    const [tableData, allData] = await Promise.all([
      api('/data-points?' + params.toString()),
      api('/data-points'), // 无过滤，用于统计总览 + 设备覆盖率
    ]);
    _pointsCache = tableData;
    _pointsAllCache = allData;
    // 仅首次加载（用户尚未手动折叠/展开任何组、且无持久化状态）时，自动展开"尚有未映射点位"的设备，
    // 让待办工作自动浮到眼前；若全部已映射则全部展开以便检视。
    if (!_expandedRestored) {
      if (_expandedDevices.size === 0) _expandedDevices = computeAutoExpand(allData);
      _expandedRestored = true;
    }
    persistExpandedState();
    _nextUnmappedIdx = -1;
    renderPointsGroups();
    updatePointsStats(allData);
    updatePointsCoverage(allData);
    syncStatHighlight();
    ensureAutoRefresh();
    // 若"下一个待映射"因搜索过滤触发了重载，渲染完成后继续跳转
    if (_pendingJump) { const d = _pendingJump; _pendingJump = null; scrollToDevice(d); }
    // 去映射深链（R4）：从设备详情跳转后，展开并高亮目标设备组
    if (_deepLinkDeviceId) { const d = _deepLinkDeviceId; _deepLinkDeviceId = null; jumpToDevice(d); }
  } catch (e) {
    el.innerHTML = '<div class="empty">加载数据点位失败</div>';
    toast(e.message, 'error');
  }
}

/** 搜索防抖 */
function onPointsSearch() {
  clearTimeout(_searchTimer);
  _searchTimer = setTimeout(loadDataPoints, 300);
}

/** 清除搜索 */
function clearPointsSearch() {
  const searchInput = document.getElementById('points-search');
  if (!searchInput) return;
  searchInput.value = '';
  const clearBtn = document.getElementById('points-search-clear');
  if (clearBtn) clearBtn.hidden = true;
  loadDataPoints();
}

/** 统计卡片联动筛选（点"未映射"卡片 → 筛未映射） */
function filterByStat(val) {
  setMappedFilter(val);
}

/** 统计卡片键盘可达：Enter / Space 触发与点击相同的行为 */
function statCardActivate(e, val) {
  if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
    e.preventDefault();
    filterByStat(val);
  }
}

/** 分段筛选（全部 / 已映射 / 未映射） */
function setMappedFilter(v) {
  _mappedFilter = v;
  syncStatHighlight();
  loadDataPoints();
}

/** 同步统计卡片高亮（与当前筛选状态一致） */
function syncStatHighlight() {
  document.querySelectorAll('#points-stats-grid .stat-clickable').forEach(c => {
    const on = c.dataset.filter === _mappedFilter;
    c.classList.toggle('stat-active', on);
    c.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
}

/** 首次自动展开策略：优先展开有未映射点位的设备 */
function computeAutoExpand(all) {
  const byDev = groupByDevice(all);
  const expand = new Set();
  let anyUnmapped = false;
  for (const [devId, arr] of Object.entries(byDev)) {
    if (arr.some(p => !p.mapped)) { expand.add(devId); anyUnmapped = true; }
  }
  if (!anyUnmapped) Object.keys(byDev).forEach(id => expand.add(id));
  return expand;
}

/** 按设备分组 */
function groupByDevice(list) {
  const map = {};
  for (const p of list) (map[p.device_id] = map[p.device_id] || []).push(p);
  return map;
}

/** 设备覆盖率（基于全量缓存，滤除筛选影响，始终反映真实进度） */
function deviceCoverage(all) {
  const cov = {};
  for (const p of all) {
    const c = cov[p.device_id] || (cov[p.device_id] = { total: 0, mapped: 0, unmapped: 0 });
    c.total++;
    if (p.mapped) c.mapped++;
    else c.unmapped++;
  }
  return cov;
}

/** 设备组排序：未映射数降序 → 设备名升序（让待办设备排在最前） */
function sortGroups(groupsObj, cov) {
  return Object.values(groupsObj).sort((a, b) => {
    const ca = cov[a[0].device_id] || { unmapped: 0 };
    const cb = cov[b[0].device_id] || { unmapped: 0 };
    if (ca.unmapped !== cb.unmapped) return cb.unmapped - ca.unmapped; // 未映射多的在前
    return (a[0].device_name || '').localeCompare(b[0].device_name || '');
  });
}

/** 组内点位排序（按当前 _sortKey / _sortDir） */
function sortPointsInGroup(arr) {
  const dir = _sortDir === 'asc' ? 1 : -1;
  return [...arr].sort((a, b) => {
    let cmp = 0;
    switch (_sortKey) {
      case 'name':
        cmp = (a.name || '').localeCompare(b.name || ''); break;
      case 'updated':
        cmp = (new Date(a.updated_at || 0).getTime()) - (new Date(b.updated_at || 0).getTime()); break;
      case 'mapped':
        cmp = (a.mapped ? 1 : 0) - (b.mapped ? 1 : 0); break;
      case 'value':
        cmp = (a.value ?? -Infinity) - (b.value ?? -Infinity); break;
      default: cmp = 0;
    }
    return cmp * dir;
  });
}

/** 切换排序（表头点击） */
function toggleSort(key) {
  if (_sortKey === key) {
    _sortDir = _sortDir === 'asc' ? 'desc' : 'asc';
  } else {
    _sortKey = key;
    _sortDir = 'asc';
  }
  renderPointsGroups();
}

/** 点位字段中文释义（扁平化后的字段名 → 中文描述） */
const FIELD_LABELS = {
  brightness: '亮度',
  brightness_mode: '亮度模式',
  text: '文本内容',
  font: '字体',
  font_color: '字体颜色',
  font_size: '字体大小',
  image_name: '图片名称',
  duration: '停留时间',
  x: 'X坐标',
  y: 'Y坐标',
  timestamp: '时间戳',
  orig_play_item: '原始播放项',
  orig_play_list: '原始播放列表',
};

/** 获取点位的中文描述：先查 TASK_LABELS，再查 FIELD_LABELS，最后解析列表序号后缀 */
function pointDescription(name) {
  if (TASK_LABELS[name]) return TASK_LABELS[name];
  if (FIELD_LABELS[name]) return FIELD_LABELS[name];
  // 列表序号后缀：text_0 → 文本内容[0]、font_1 → 字体[1]
  const m = name.match(/^(.+)_(\d+)$/);
  if (m) {
    const base = FIELD_LABELS[m[1]];
    if (base) return `${base}[${m[2]}]`;
  }
  return name;
}

/** 渲染表头（含排序指示器，全局排序状态同步到所有组） */
function renderPointsTableHead() {
  const sortIcon = (key) => _sortKey === key
    ? `<span class="th-sort">${_sortDir === 'asc' ? SORT_ASC_SVG : SORT_DESC_SVG}</span>`
    : '';
  const th = (key, label, extraCls = '') =>
    `<th class="th-sortable ${extraCls}" role="button" tabindex="0" aria-label="按${label}排序，当前${_sortKey === key ? (_sortDir === 'asc' ? '升序' : '降序') : '未排序'}" ` +
    `onclick="toggleSort('${key}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();toggleSort('${key}')}">${label}${sortIcon(key)}</th>`;
  return `<tr>
    <th class="pt-col-select"></th>
    ${th('name', '点位名')}
    <th>描述</th>
    <th>别名</th>
    <th class="pt-col-type">类型</th>
    <th class="pt-col-unit-h">单位</th>
    ${th('value', '当前值')}
    <th class="pt-col-act"></th>
  </tr>`;
}

/** 渲染设备分组（映射工作台的骨架） */
function renderPointsGroups() {
  const el = document.getElementById('points-groups');
  if (!el) return;

  if (!_pointsCache.length) {
    const deviceFilter = document.getElementById('points-device-filter');
    const searchInput = document.getElementById('points-search');
    const hasFilter = _mappedFilter
      || (deviceFilter && deviceFilter.value)
      || (searchInput && searchInput.value.trim());
    el.innerHTML = hasFilter
      ? `<div class="empty empty-guide">
          <div class="empty-guide-icon">
            <svg viewBox="0 0 24 24" width="40" height="40" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="8" y1="11" x2="14" y2="11"/></svg>
          </div>
          <div class="empty-guide-title">无匹配结果</div>
          <div class="empty-guide-desc">当前筛选 / 搜索条件下没有点位。试试调整条件，或一键清除全部筛选。</div>
          <button type="button" class="btn btn-primary btn-sm" onclick="clearAllPointFilters()">清除筛选</button>
        </div>`
      : `<div class="empty empty-guide">
          <div class="empty-guide-icon">
            <svg viewBox="0 0 24 24" width="40" height="40" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/></svg>
          </div>
          <div class="empty-guide-title">暂无数据点位</div>
          <div class="empty-guide-desc">点位由设备自动发现。前往设备启动设备后，点位将自动出现在此。</div>
          <button type="button" class="btn btn-primary btn-sm" onclick="goToDevicePage()">前往设备</button>
        </div>`;
    refreshBatchBar();
    updateQuickActionStates();
    return;
  }

  const groups = groupByDevice(_pointsCache);
  const cov = deviceCoverage(_pointsAllCache);
  const sortedGroups = sortGroups(groups, cov);

  el.innerHTML = sortedGroups.map(arr => {
    const dev = arr[0];
    const c = cov[dev.device_id] || { total: arr.length, mapped: 0, unmapped: 0 };
    const pct = c.total ? Math.round(c.mapped / c.total * 100) : 0;
    const expanded = _expandedDevices.has(dev.device_id);
    const meta = _deviceMeta[dev.device_id] || {};
    const status = meta.status || '';
    const proto = dev.device_protocol_type || meta.protocol_type || '';
    const sortedArr = sortPointsInGroup(arr);
    const rows = sortedArr.map(renderPointRow).join('');
    const groupSelected = arr.length > 0 && arr.every(p => _selectedPoints.has(p.id));
    const groupPartial = !groupSelected && arr.some(p => _selectedPoints.has(p.id));
    const unmappedTag = c.unmapped > 0
      ? `<span class="dev-unmapped-tag" title="未映射点位数">${c.unmapped} 待映射</span>`
      : `<span class="dev-done-tag" title="全部已映射">✓ 已完成</span>`;
    return `<div class="dev-group" data-dev="${esc(dev.device_id)}">
      <button type="button" class="dev-group-head" aria-expanded="${expanded}" onclick="toggleDeviceGroup('${esc(dev.device_id)}')">
        <span class="dev-chevron" aria-hidden="true">${CHEVRON_SVG}</span>
        <span class="dev-group-select" onclick="event.stopPropagation()" role="group">
          <input type="checkbox" class="pt-select" ${groupSelected ? 'checked' : ''} onchange="toggleGroupSelect('${esc(dev.device_id)}', this)" aria-label="全选本组" title="全选本组">
        </span>
        <span class="dev-status-dot ${esc(status)}" title="${esc(status || '未知状态')}"></span>
        <span class="dev-name mono">${esc(dev.device_name)}</span>
        <span class="badge badge-protocol">${esc(formatProtocolType(proto))}</span>
        ${unmappedTag}
        <span class="dev-cov" title="已映射 / 总点位">
          <span class="dev-cov-bar"><span class="dev-cov-fill" style="width:${pct}%"></span></span>
          <span class="dev-cov-text">${c.mapped}/${c.total}</span>
        </span>
        <span class="dev-count">${arr.length} 点位</span>
      </button>
      <div class="dev-group-body" ${expanded ? '' : 'hidden'}>
        <table><thead>${renderPointsTableHead()}</thead><tbody>${rows}</tbody></table>
      </div>
    </div>`;
  }).join('');

  refreshBatchBar();
  updateGroupSelectStates();
  initRovingRows();
  updateQuickActionStates();
}

/** 跳转设备管理页 */
function goToDevicePage() {
  const navItem = document.querySelector('.nav-item[data-page="devices"]');
  if (navItem) navigateTo(navItem);
}

/** 全部展开 */
function expandAllDevices() {
  const groups = groupByDevice(_pointsCache);
  Object.keys(groups).forEach(id => _expandedDevices.add(id));
  persistExpandedState();
  // 局部更新，避免整页重渲染闪烁
  document.querySelectorAll('.dev-group').forEach(g => {
    const devId = g.dataset.dev;
    const body = g.querySelector('.dev-group-body');
    const head = g.querySelector('.dev-group-head');
    if (body && head) {
      body.hidden = false;
      head.setAttribute('aria-expanded', 'true');
    }
  });
}

/** 全部折叠 */
function collapseAllDevices() {
  _expandedDevices.clear();
  persistExpandedState();
  document.querySelectorAll('.dev-group').forEach(g => {
    const body = g.querySelector('.dev-group-body');
    const head = g.querySelector('.dev-group-head');
    if (body && head) {
      body.hidden = true;
      head.setAttribute('aria-expanded', 'false');
    }
  });
}

/** 全选/取消本组 */
function toggleGroupSelect(devId, cb) {
  const groups = groupByDevice(_pointsCache);
  const arr = groups[devId] || [];
  if (cb.checked) {
    arr.forEach(p => _selectedPoints.add(p.id));
  } else {
    arr.forEach(p => _selectedPoints.delete(p.id));
  }
  renderPointsGroups();
}

/** 折叠/展开设备组（局部切换，避免整页重渲染的闪烁） */
function toggleDeviceGroup(devId) {
  if (_expandedDevices.has(devId)) _expandedDevices.delete(devId);
  else _expandedDevices.add(devId);
  persistExpandedState();
  const group = document.querySelector(`.dev-group[data-dev="${esc(devId)}"]`);
  if (!group) return;
  const body = group.querySelector('.dev-group-body');
  const head = group.querySelector('.dev-group-head');
  const expanded = _expandedDevices.has(devId);
  body.hidden = !expanded;
  head.setAttribute('aria-expanded', expanded);
}

/** 判断别名是否为占位（R6）：等于点位名，或含 占位/TODO/待定 等字样 */
function isPlaceholderAlias(alias, pointName) {
  if (!alias) return false;
  if (alias === pointName) return true;
  return /占位|todo|待定|placeholder|tbd|未命名/i.test(alias);
}

/** 渲染单行：字段清晰、映射内联可编辑 */
function renderPointRow(p) {
  const mapping = p.mapping || {};
  const alias = mapping.alias || '';
  const selected = _selectedPoints.has(p.id);
  const typeBadge = `<span class="badge badge-type-${esc(p.data_type)}">${esc(p.data_type)}</span>`;

  // 占位别名警示标（R6）
  const placeholderWarn = isPlaceholderAlias(alias, p.name)
    ? `<span class="pt-placeholder-badge" title="疑似占位别名：建议使用业务可读名称（不等于点位名、不含 占位/TODO/待定）">疑似占位</span>`
    : '';

  // 别名单元格：已设置显示别名（可点击编辑），未设置显示虚线"设置别名"引导
  const aliasCell = alias
    ? `<button type="button" class="pt-alias-display" data-alias-cell="${esc(p.id)}" onclick="beginAliasEdit('${esc(p.id)}')" title="点击编辑别名">${esc(alias)}</button>${placeholderWarn}`
    : `<button type="button" class="pt-alias-guide" data-alias-cell="${esc(p.id)}" onclick="beginAliasEdit('${esc(p.id)}')">设置别名…</button>`;

  // 单位单元格：可点击编辑
  const unitCell = `<button type="button" class="pt-unit-edit" data-unit-cell="${esc(p.id)}" onclick="beginUnitEdit('${esc(p.id)}')" title="点击编辑单位">${esc(p.unit || '—')}</button>`;

  const rowTab = (p.id === _activeRowId) ? '0' : '-1';
  return `<tr tabindex="${rowTab}" role="row" data-pt-row="${esc(p.id)}" onclick="setActiveRow('${esc(p.id)}')" onkeydown="onPointRowKey(event, '${esc(p.id)}')">
    <td class="pt-col-select"><input type="checkbox" class="pt-select" ${selected ? 'checked' : ''} onchange="togglePointSelect('${esc(p.id)}', this)"></td>
    <td><span class="pt-name mono">${esc(p.name)}</span></td>
    <td class="pt-desc">${esc(pointDescription(p.name))}</td>
    <td>${aliasCell}</td>
    <td class="pt-col-type">${typeBadge}</td>
    <td class="pt-col-unit">${unitCell}</td>
    <td class="pt-col-val" data-pt-val="${esc(p.id)}">${renderValue(p)}</td>
    <td class="pt-col-act"><button type="button" class="btn btn-sm pt-action-btn" onclick="editPointMapping('${esc(p.id)}')" title="高级映射（Topic / 清除）" aria-label="高级映射设置">⚙</button></td>
  </tr>`;
}

/** 当前值 + 单位 + 新鲜度指示（让"点位是否活着"可感知） */
function renderValue(p) {
  return `<span class="pt-val">${renderValueInner(p)}</span>`;
}

function renderValueInner(p) {
  let v;
  if (p.value !== null && p.value !== undefined) {
    v = p.data_type === 'int' ? Math.round(p.value).toString() : fmtValue(p.value, 2);
    if (p.unit) v += ` <span class="pt-val-unit">${esc(p.unit)}</span>`;
  } else if (p.raw_value) {
    const raw = p.raw_value;
    const d = raw.length > 40 ? raw.slice(0, 40) + '…' : raw;
    v = `<span class="mono" title="${esc(raw)}">${esc(d)}</span>`;
  } else {
    v = '-';
  }
  const fresh = freshClass(p.updated_at);
  return `<span class="pt-fresh ${fresh}" title="数据新鲜度"></span><span class="pt-val-num">${v}</span>`;
}

/** 复制别名到剪贴板 */
async function copyAlias(id) {
  const p = findPoint(id);
  if (!p || !p.mapping || !p.mapping.alias) return;
  try {
    await navigator.clipboard.writeText(p.mapping.alias);
    toast('已复制别名: ' + p.mapping.alias, 'success');
  } catch {
    // 降级方案
    const ta = document.createElement('textarea');
    ta.value = p.mapping.alias;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); toast('已复制别名', 'success'); }
    catch { toast('复制失败，请手动选中复制', 'error'); }
    ta.remove();
  }
}

/** 相对时间（刷新感） */
function fmtAgo(ts) {
  if (!ts) return '-';
  const diff = (Date.now() - new Date(ts).getTime()) / 1000;
  if (diff < 60) return '刚刚';
  if (diff < 3600) return Math.floor(diff / 60) + ' 分钟前';
  if (diff < 86400) return Math.floor(diff / 3600) + ' 小时前';
  return Math.floor(diff / 86400) + ' 天前';
}

/** 新鲜度分级 */
function freshClass(ts) {
  if (!ts) return 'stale';
  const diff = (Date.now() - new Date(ts).getTime()) / 1000;
  if (diff < 60) return 'live';
  if (diff < 300) return 'recent';
  return 'stale';
}

// ─────────────────────────────────────────────────────────────────────────────
// 行内编辑（主路径：别名 / 单位）
// ─────────────────────────────────────────────────────────────────────────────

function beginAliasEdit(id) {
  const cell = document.querySelector(`[data-alias-cell="${esc(id)}"]`);
  if (!cell) return;
  const p = findPoint(id);
  if (!p) return;
  const cur = (p.mapping && p.mapping.alias) || '';
  cell.onclick = null;
  cell.classList.add('editing');
  cell.innerHTML = `<input class="pt-inline-input" value="${esc(cur)}" placeholder="规范化别名，如 cms.brightness…" autocomplete="off">`;
  focusInline(cell, id, 'alias');
}

function beginUnitEdit(id) {
  const cell = document.querySelector(`[data-unit-cell="${esc(id)}"]`);
  if (!cell) return;
  const p = findPoint(id);
  if (!p) return;
  const cur = p.unit || '';
  cell.onclick = null;
  cell.classList.add('editing');
  cell.innerHTML = `<input class="pt-inline-input" value="${esc(cur)}" placeholder="如 % / °C / lux…" autocomplete="off">`;
  focusInline(cell, id, 'unit');
}

function focusInline(cell, id, field) {
  const inp = cell.querySelector('input');
  inp.focus();
  inp.select();
  let done = false;
  const commit = () => { if (done) return; done = true; commitInlineEdit(id, field, inp.value); };
  inp.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); commit(); }
    else if (e.key === 'Escape') { e.preventDefault(); done = true; renderPointsGroups(); }
  });
  inp.addEventListener('blur', commit);
}

async function commitInlineEdit(id, field, rawValue) {
  const value = (rawValue || '').trim();
  const p = findPoint(id);
  if (!p) return;
  const cur = p.mapping || {};
  let body;
  if (field === 'alias') {
    // 别名清空即视为取消映射（与后端约定一致：mapping = alias ? {...} : null）
    body = { mapping: value ? { alias: value, topic: cur.topic || '' } : null, unit: p.unit || null };
  } else {
    body = { mapping: cur || null, unit: value || null };
  }
  try {
    await patchPoint(id, body);
    renderPointsGroups();
    updatePointsStats(_pointsAllCache);
    updatePointsCoverage(_pointsAllCache);
    if (field === 'alias' && value) toast('别名已保存', 'success');
  } catch (e) {
    toast('保存失败: ' + e.message, 'error');
    renderPointsGroups();
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// 批量操作（体现"定义一次，处处复用"）
// ─────────────────────────────────────────────────────────────────────────────

function togglePointSelect(id, cb) {
  if (cb.checked) _selectedPoints.add(id);
  else _selectedPoints.delete(id);
  refreshBatchBar();
  // 局部更新组头复选框状态（避免整表重渲染打断行内编辑）
  updateGroupSelectStates();
}

function clearPointSelection() {
  _selectedPoints.clear();
  refreshBatchBar();
  renderPointsGroups();
}

/** 选中当前筛选结果中的全部点位 */
function selectAllFiltered() {
  _pointsCache.forEach(p => _selectedPoints.add(p.id));
  refreshBatchBar();
  renderPointsGroups();
}

function refreshBatchBar() {
  const bar = document.getElementById('points-batch-bar');
  if (!bar) return;
  const n = _selectedPoints.size;
  if (n === 0) { bar.hidden = true; return; }
  bar.hidden = false;
  const label = bar.querySelector('.batch-count');
  if (label) label.textContent = `已选 ${n} 个点位`;
}

/** 更新所有组头复选框的选中/半选状态 */
function updateGroupSelectStates() {
  const groups = groupByDevice(_pointsCache);
  document.querySelectorAll('.dev-group').forEach(g => {
    const devId = g.dataset.dev;
    const arr = groups[devId] || [];
    const cb = g.querySelector('.dev-group-select .pt-select');
    if (!cb) return;
    const sel = arr.filter(p => _selectedPoints.has(p.id)).length;
    cb.checked = sel === arr.length && arr.length > 0;
    cb.indeterminate = sel > 0 && sel < arr.length;
  });
}

/** 批量基于"发现名"生成别名（最常见的梳理动作：接受设备给出的原名作为规范名） */
async function batchSetAlias() {
  const ids = [..._selectedPoints];
  if (!ids.length) return;
  let ok = 0;
  try {
    for (const id of ids) {
      const p = findPoint(id);
      if (!p) continue;
      const alias = (p.name || '').trim();
      if (!alias) continue;
      const cur = p.mapping || {};
      await patchPoint(id, { mapping: { alias, topic: cur.topic || '' }, unit: p.unit || null });
      ok++;
    }
    _selectedPoints.clear();
    refreshBatchBar();
    renderPointsGroups();
    updatePointsStats(_pointsAllCache);
    updatePointsCoverage(_pointsAllCache);
    toast(`已为 ${ok} 个点位设置别名（基于发现名，可继续行内微调）`, 'success');
  } catch (e) {
    toast('批量映射部分失败: ' + e.message, 'error');
    renderPointsGroups();
  }
}

/** 批量设置单位（弹窗输入） */
async function batchSetUnit() {
  const ids = [..._selectedPoints];
  if (!ids.length) return;
  const bodyHtml = `<div class="form-group">
    <label class="form-label" for="mp-batch-unit">显示单位</label>
    <input class="form-input" id="mp-batch-unit" placeholder="如 % / °C / lux…" autocomplete="off" autofocus>
    <div class="form-hint">将为选中的 ${ids.length} 个点位统一设置显示单位。留空则清除单位。</div>
  </div>`;
  const footerHtml = `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="doBatchSetUnit()">应用</button>`;
  openModal(`批量设置单位 · ${ids.length} 个点位`, bodyHtml, footerHtml, 'sm');
}

async function doBatchSetUnit() {
  const ids = [..._selectedPoints];
  const unit = (document.getElementById('mp-batch-unit')?.value || '').trim();
  if (!ids.length) return;
  let ok = 0;
  try {
    for (const id of ids) {
      const p = findPoint(id);
      if (!p) continue;
      const cur = p.mapping || {};
      await patchPoint(id, { mapping: cur || null, unit: unit || null });
      ok++;
    }
    closeModal();
    _selectedPoints.clear();
    refreshBatchBar();
    renderPointsGroups();
    updatePointsStats(_pointsAllCache);
    updatePointsCoverage(_pointsAllCache);
    toast(`已为 ${ok} 个点位${unit ? '设置' : '清除'}单位`, 'success');
  } catch (e) {
    toast('批量设置单位失败: ' + e.message, 'error');
    renderPointsGroups();
  }
}

/** 批量清除映射 */
async function batchClearMapping() {
  const ids = [..._selectedPoints];
  if (!ids.length) return;
  const snapshots = ids.map(id => {
    const p = findPoint(id);
    return { id, prev: (p && p.mapping) ? { ...p.mapping } : null, prevUnit: p ? p.unit : null };
  });
  const ok = await confirmAction(
    '批量清除映射',
    `确定清除选中的 ${ids.length} 个点位的映射吗？`,
    '清除后这些点位在流转中将<strong style="color:var(--danger)">恢复使用原始点位名</strong>输出。',
    'warn'
  );
  if (!ok) return;
  try {
    for (const id of ids) await patchPoint(id, { mapping: null });
    _selectedPoints.clear();
    refreshBatchBar();
    renderPointsGroups();
    updatePointsStats(_pointsAllCache);
    updatePointsCoverage(_pointsAllCache);
    toast(`已清除 ${ids.length} 个点位的映射`, 'success', {
      onUndo: async () => {
        for (const s of snapshots) await patchPoint(s.id, { mapping: s.prev || null, unit: s.prevUnit || null });
        renderPointsGroups();
        updatePointsStats(_pointsAllCache);
        updatePointsCoverage(_pointsAllCache);
        toast('已撤销清除', 'success');
      }
    });
  } catch (e) {
    toast('批量清除失败: ' + e.message, 'error');
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// 高级映射模态（长尾：Topic 覆盖 / 清除）
// ─────────────────────────────────────────────────────────────────────────────

/** 打开点位映射编辑弹窗 */
async function editPointMapping(pointId) {
  let point;
  try {
    point = await api('/data-points/' + pointId);
  } catch (e) {
    toast('加载点位详情失败: ' + e.message, 'error');
    return;
  }

  const mapping = point.mapping || {};
  const alias = mapping.alias || '';
  const topic = mapping.topic || '';

  const bodyHtml = `<div class="form-group">
      <label class="form-label">所属设备</label>
      <div class="form-static mono">${esc(point.device_name)}</div>
    </div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div class="form-group">
        <label class="form-label">点位名称</label>
        <div class="form-static mono">${esc(point.name)}</div>
      </div>
      <div class="form-group">
        <label class="form-label">采集地址</label>
        <div class="form-static mono">${esc(point.address)}</div>
      </div>
    </div>
    <div class="form-group">
      <label class="form-label" for="mp-alias">别名 (Alias)</label>
      <input class="form-input" id="mp-alias" value="${esc(alias)}" placeholder="如 cms.brightness，用于流转时重命名…" autocomplete="off">
      <div class="form-hint">设置别名后，该点位在下游流转（MQTT / Kafka / Webhook）中将以别名输出，实现"定义一次，处处复用"。</div>
    </div>
    <div class="form-group">
      <label class="form-label" for="mp-topic">目标主题 / Topic</label>
      <input class="form-input" id="mp-topic" value="${esc(topic)}" placeholder="可选，流转时的 topic 覆盖…" autocomplete="off">
    </div>
    <div class="form-group">
      <label class="form-label" for="mp-unit">显示单位</label>
      <input class="form-input" id="mp-unit" value="${esc(point.unit || '')}" placeholder="如 % / °C / lux…" autocomplete="off">
    </div>`;

  const clearBtn = alias
    ? `<button type="button" class="btn btn-danger" onclick="clearPointMapping('${esc(pointId)}')">清除映射</button>`
    : '';
  const footerHtml = `<button type="button" class="btn" onclick="closeModal()">取消</button>${clearBtn}<button type="button" class="btn btn-primary" onclick="savePointMapping('${esc(pointId)}', this)">保存</button>`;

  openModal('编辑点位映射 · ' + esc(point.name), bodyHtml, footerHtml, 'md');
}

/** 保存点位映射（PATCH /data-points/{id}） */
async function savePointMapping(pointId, btn) {
  const alias = document.getElementById('mp-alias').value.trim();
  const topic = document.getElementById('mp-topic').value.trim();
  const unit = document.getElementById('mp-unit').value.trim();
  const mapping = alias ? { alias, topic } : null;

  if (btn) { btn.disabled = true; btn.textContent = '保存中…'; }
  try {
    await patchPoint(pointId, { mapping, unit: unit || null });
    closeModal();
    renderPointsGroups();
    updatePointsStats(_pointsAllCache);
    updatePointsCoverage(_pointsAllCache);
    toast('点位映射已保存', 'success');
  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = '保存'; }
    toast('保存失败: ' + e.message, 'error');
  }
}

/** 清除点位映射 */
async function clearPointMapping(pointId) {
  const p = findPoint(pointId);
  const prev = (p && p.mapping) ? { ...p.mapping } : null;
  const prevUnit = p ? p.unit : null;
  const ok = await confirmAction(
    '清除映射',
    '确定要清除该点位的映射配置吗？',
    '清除后，流转中将<strong style="color:var(--danger)">恢复使用原始点位名</strong>输出。',
    'warn'
  );
  if (!ok) return;
  try {
    await patchPoint(pointId, { mapping: null });
    closeModal();
    renderPointsGroups();
    updatePointsStats(_pointsAllCache);
    updatePointsCoverage(_pointsAllCache);
    toast('映射已清除', 'success', {
      onUndo: async () => {
        await patchPoint(pointId, { mapping: prev || null, unit: prevUnit || null });
        renderPointsGroups();
        updatePointsStats(_pointsAllCache);
        updatePointsCoverage(_pointsAllCache);
        toast('已撤销清除', 'success');
      }
    });
  } catch (e) {
    toast('清除失败: ' + e.message, 'error');
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// 易用性增强：快捷操作 / 导航 / 键盘可达 / 状态持久化
// ─────────────────────────────────────────────────────────────────────────────

/** 读取持久化的展开状态（localStorage） */
function restoreExpandedState() {
  try {
    const raw = localStorage.getItem(_EXPAND_KEY);
    if (raw !== null) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr)) { _expandedDevices = new Set(arr); _expandedRestored = true; return; }
    }
  } catch { /* 忽略损坏的存储 */ }
  _expandedRestored = false;
}

/** 持久化展开状态 */
function persistExpandedState() {
  try { localStorage.setItem(_EXPAND_KEY, JSON.stringify([..._expandedDevices])); } catch { /* 隐私模式等 */ }
}

/** 清除全部筛选（设备 / 状态 / 搜索）并重新加载 */
function clearAllPointFilters() {
  const deviceFilter = document.getElementById('points-device-filter');
  if (deviceFilter) deviceFilter.value = '';
  _mappedFilter = '';
  document.querySelectorAll('#points-mapped-seg .seg-btn').forEach(b => b.classList.toggle('active', b.dataset.val === ''));
  syncStatHighlight();
  const searchInput = document.getElementById('points-search');
  if (searchInput) searchInput.value = '';
  const clearBtn = document.getElementById('points-search-clear');
  if (clearBtn) clearBtn.hidden = true;
  loadDataPoints();
}

/** 当前范围内（受设备筛选约束）的未映射点位数量 */
function scopeUnmappedCount() {
  const deviceFilter = document.getElementById('points-device-filter');
  const scope = deviceFilter && deviceFilter.value ? deviceFilter.value : null;
  return _pointsAllCache.filter(p => !p.mapped && (!scope || p.device_id === scope)).length;
}

/** 同步"一键映射未映射 / 下一个待映射"按钮的可用状态与计数 */
function updateQuickActionStates() {
  const unmapped = scopeUnmappedCount();
  const mapAll = document.getElementById('points-map-all');
  const nextBtn = document.getElementById('points-next-unmapped');
  if (mapAll) {
    mapAll.disabled = unmapped === 0;
    mapAll.innerHTML = `一键映射未映射${unmapped ? ` <span class="badge-count">${unmapped}</span>` : ''}`;
  }
  if (nextBtn) nextBtn.disabled = unmapped === 0;
}

/** 一键映射全部未映射（基于设备发现名），带确认与撤销 */
async function quickMapAll() {
  const deviceFilter = document.getElementById('points-device-filter');
  const scope = deviceFilter && deviceFilter.value ? deviceFilter.value : null;
  const candidates = _pointsAllCache.filter(p => !p.mapped && (!scope || p.device_id === scope));
  if (!candidates.length) { toast('没有待映射的点位', 'info'); return; }
  const ok = await confirmAction(
    '一键映射全部未映射',
    `将为 ${candidates.length} 个未映射点位，使用「设备发现名」作为别名。`,
    '别名可在行内或高级弹窗中继续微调。确认后可通过下方按钮 <strong style="color:var(--accent)">撤销</strong>。',
    'warn'
  );
  if (!ok) return;
  const btn = document.getElementById('points-map-all');
  if (btn) btn.disabled = true;
  const snapshots = [];
  let done = 0;
  try {
    for (const p of candidates) {
      snapshots.push({ id: p.id, prev: (p.mapping) ? { ...p.mapping } : null, prevUnit: p.unit });
      const cur = p.mapping || {};
      await patchPoint(p.id, { mapping: { alias: (p.name || '').trim(), topic: cur.topic || '' }, unit: p.unit || null });
      done++;
    }
    _nextUnmappedIdx = -1;
    updatePointsStats(_pointsAllCache);
    updatePointsCoverage(_pointsAllCache);
    renderPointsGroups();
    toast(`已为 ${done} 个未映射点位设置别名（基于发现名）`, 'success', {
      onUndo: async () => {
        for (const s of snapshots) await patchPoint(s.id, { mapping: s.prev || null, unit: s.prevUnit || null });
        updatePointsStats(_pointsAllCache);
        updatePointsCoverage(_pointsAllCache);
        renderPointsGroups();
        toast('已撤销映射', 'success');
      }
    });
  } catch (e) {
    toast('批量映射部分失败: ' + e.message, 'error');
    renderPointsGroups();
  } finally {
    // 渲染已触发 updateQuickActionStates，按钮可用状态由它决定，无需强制复位
    if (btn && !btn.disabled) btn.disabled = false;
  }
}

/** 取当前范围内"含有未映射点位"的设备 id 列表（按当前排序） */
function getUnmappedDeviceOrder() {
  const deviceFilter = document.getElementById('points-device-filter');
  const scope = deviceFilter && deviceFilter.value ? deviceFilter.value : null;
  const byDev = groupByDevice(_pointsAllCache);
  const cov = deviceCoverage(_pointsAllCache);
  return Object.values(byDev)
    .filter(arr => (!scope || arr[0].device_id === scope) && (cov[arr[0].device_id]?.unmapped > 0))
    .map(arr => arr[0].device_id);
}

/** 跳转到下一个有待映射点位的设备 */
function nextUnmapped() {
  const order = getUnmappedDeviceOrder();
  if (!order.length) { toast('全部设备已完成映射 ✓', 'success'); return; }
  _nextUnmappedIdx = (_nextUnmappedIdx + 1);
  if (_nextUnmappedIdx >= order.length) _nextUnmappedIdx = 0;
  jumpToDevice(order[_nextUnmappedIdx]);
}

/** 展开目标设备组并滚动 / 高亮到视野内（处理搜索过滤隐藏的情况） */
function jumpToDevice(devId) {
  _expandedDevices.add(devId);
  persistExpandedState();
  const searchInput = document.getElementById('points-search');
  if (searchInput && searchInput.value.trim() && !_pointsCache.some(p => p.device_id === devId)) {
    // 目标被搜索过滤隐藏：清除搜索并重载后再跳转
    searchInput.value = '';
    const cb = document.getElementById('points-search-clear');
    if (cb) cb.hidden = true;
    _pendingJump = devId;
    loadDataPoints();
    return;
  }
  renderPointsGroups();
  scrollToDevice(devId);
}

/** 去映射深链（R4）：从设备详情一键跳转到数据点位页并定位该设备 */
function navigateToPointsForDevice(deviceId) {
  if (!deviceId) return;
  const filterEl = document.getElementById('points-device-filter');
  if (filterEl) filterEl.value = deviceId;
  _deepLinkDeviceId = deviceId;
  track('deep_link', { from: 'device_detail', device_id: deviceId });
  const navItem = document.querySelector('.nav-item[data-page="points"]');
  if (navItem) navigateTo(navItem); // 触发 loadDataPoints，内部消费 _deepLinkDeviceId
}

/** 滚动到指定设备组并闪烁高亮 */
function scrollToDevice(devId) {
  requestAnimationFrame(() => {
    let target = null;
    document.querySelectorAll('.dev-group').forEach(g => { if (g.dataset.dev === devId) target = g; });
    if (!target) return;
    target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    target.classList.add('flash');
    setTimeout(() => target.classList.remove('flash'), 1600);
  });
}

// ── 行键盘导航（roving tabindex） ────────────────────────────────────────────

/** 设置当前活动行（仅活动行可被 Tab 聚焦，方向键在行间移动） */
function setActiveRow(newId) {
  const old = _activeRowId ? document.querySelector(`[data-pt-row=${attrSel(_activeRowId)}]`) : null;
  if (old) old.setAttribute('tabindex', '-1');
  _activeRowId = newId;
  const row = newId ? document.querySelector(`[data-pt-row=${attrSel(newId)}]`) : null;
  if (row) row.setAttribute('tabindex', '0');
}

/** 渲染后初始化活动行（无活动时取首个可见行） */
function initRovingRows() {
  if (_activeRowId && document.querySelector(`[data-pt-row=${attrSel(_activeRowId)}]`)) {
    setActiveRow(_activeRowId);
    return;
  }
  const firstGroup = document.querySelector('.dev-group');
  const firstRow = firstGroup ? firstGroup.querySelector('tbody tr') : null;
  setActiveRow(firstRow ? firstRow.dataset.ptRow : null);
}

/** 行内键盘交互：空格选中 / Enter 编辑 / 方向键移动焦点 */
function onPointRowKey(e, id) {
  if (e.target.tagName === 'INPUT') return;
  const tr = e.currentTarget;
  if (e.key === ' ' || e.key === 'Spacebar') {
    e.preventDefault();
    const cb = tr.querySelector('.pt-select');
    if (cb) { cb.checked = !cb.checked; togglePointSelect(id, cb); }
  } else if (e.key === 'Enter') {
    e.preventDefault();
    const p = findPoint(id);
    if (p && p.mapping && p.mapping.alias) editPointMapping(id);
    else beginAliasEdit(id);
  } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    moveRowFocus(tr, e.key === 'ArrowDown' ? 1 : -1);
  }
}

/** 在组内 / 跨组移动行焦点（自动展开相邻组） */
function moveRowFocus(tr, dir) {
  let target = dir > 0 ? tr.nextElementSibling : tr.previousElementSibling;
  if (!target) {
    const group = tr.closest('.dev-group');
    if (group) {
      const other = dir > 0 ? group.nextElementSibling : group.previousElementSibling;
      if (other && other.classList.contains('dev-group')) {
        if (other.querySelector('.dev-group-body').hidden) {
          const devId = other.dataset.dev;
          _expandedDevices.add(devId);
          persistExpandedState();
          renderPointsGroups();
          const ng = document.querySelector(`.dev-group[data-dev="${esc(devId)}"]`);
          const rows = ng ? ng.querySelectorAll('tbody tr') : [];
          target = dir > 0 ? rows[0] : rows[rows.length - 1];
        } else {
          const rows = other.querySelectorAll('tbody tr');
          target = dir > 0 ? rows[0] : rows[rows.length - 1];
        }
      }
    }
  }
  if (target && target.tagName === 'TR') {
    const newId = target.dataset.ptRow;
    setActiveRow(newId);
    target.focus();
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// 共享工具
// ─────────────────────────────────────────────────────────────────────────────

/** PATCH 单个点位并就地更新缓存（无全量刷新，交互即时） */
async function patchPoint(id, body) {
  const res = await api('/data-points/' + id, { method: 'PATCH', body });
  updatePointInCaches(res);
  // R7：映射保存埋点（仅当本次变更含映射）
  if (body && body.mapping) {
    const p = findPoint(id);
    track('mapping_set', {
      point_id: id,
      device_id: p ? p.device_id : null,
      has_alias: !!(body.mapping && body.mapping.alias),
    });
  }
  return res;
}

/** 把后端返回的最新点位同步进视图缓存与全量缓存 */
function updatePointInCaches(res) {
  for (const cache of [_pointsCache, _pointsAllCache]) {
    const i = cache.findIndex(p => p.id === res.id);
    if (i >= 0) cache[i] = { ...cache[i], ...res };
  }
}

function findPoint(id) {
  return _pointsCache.find(p => p.id === id) || _pointsAllCache.find(p => p.id === id);
}

/** 更新点位统计卡片（总览，不受当前筛选影响） */
function updatePointsStats(all) {
  const total = all.length;
  const mapped = all.filter(p => p.mapped).length;
  const unmapped = total - mapped;
  const devices = new Set(all.map(p => p.device_id)).size;
  animateValue('stat-points-total', total);
  animateValue('stat-points-mapped', mapped);
  animateValue('stat-points-unmapped', unmapped);
  animateValue('stat-points-devices', devices);
}

/** 顶部整体映射覆盖率条 */
function updatePointsCoverage(all) {
  const el = document.getElementById('points-coverage');
  if (!el) return;
  const total = all.length;
  const mapped = all.filter(p => p.mapped).length;
  const pct = total ? Math.round(mapped / total * 100) : 0;
  el.innerHTML = `<div class="cov-head"><span class="cov-label">整体映射覆盖率</span><span class="cov-pct">${pct}%</span></div>
    <div class="cov-track"><div class="cov-fill" style="width:${pct}%"></div></div>`;
}

// ─────────────────────────────────────────────────────────────────────────────
// 自动轮询：当前值实时刷新（让"点位是否活着"真正可感知）
// ─────────────────────────────────────────────────────────────────────────────

/** 切换自动刷新开关 */
function toggleAutoRefresh(on) {
  if (on) ensureAutoRefresh();
  else stopAutoRefresh();
}

/** 启动轮询（若已启动则跳过） */
function ensureAutoRefresh() {
  const cb = document.getElementById('points-autorefresh');
  if (cb && !cb.checked) return;
  if (_autoRefreshTimer) return;
  _autoRefreshTimer = setInterval(pollLiveValues, _AUTO_REFRESH_INTERVAL);
}

/** 停止轮询 */
function stopAutoRefresh() {
  if (_autoRefreshTimer) {
    clearInterval(_autoRefreshTimer);
    _autoRefreshTimer = null;
  }
}

/** 轮询：仅刷新展开设备组内点位的当前值，局部更新 DOM（不重渲染表格） */
async function pollLiveValues() {
  // 离开 points 页面时跳过（不停止定时器，回来即可恢复）
  const page = document.getElementById('page-points');
  if (!page || !page.classList.contains('active')) return;
  if (!_pointsCache.length || _expandedDevices.size === 0) return;

  // 收集展开设备的 id，逐个拉取最新值
  const expandedIds = [..._expandedDevices];
  let updated = 0;
  for (const devId of expandedIds) {
    try {
      const fresh = await api('/data-points?device_id=' + encodeURIComponent(devId));
      for (const np of fresh) updatePointLiveFields(np);
      updated++;
    } catch {
      // 静默失败，轮询不应打断用户
    }
  }
  if (updated > 0) updateValuesInDom();
}

/** 仅更新缓存中的"实时字段"（值/更新时间/原始值），不动映射状态 */
function updatePointLiveFields(np) {
  for (const cache of [_pointsCache, _pointsAllCache]) {
    const i = cache.findIndex(p => p.id === np.id);
    if (i >= 0) {
      cache[i].value = np.value;
      cache[i].updated_at = np.updated_at;
      cache[i].raw_value = np.raw_value;
    }
  }
}

/** 局部更新 DOM 中的值单元格（避免重渲染打断行内编辑） */
function updateValuesInDom() {
  document.querySelectorAll('[data-pt-val]').forEach(cell => {
    const id = cell.dataset.ptVal;
    const p = findPoint(id);
    if (!p) return;
    cell.innerHTML = renderValueInner(p);
  });
}

// 启动：恢复持久化的展开状态（在首次 loadDataPoints 之前）
restoreExpandedState();
