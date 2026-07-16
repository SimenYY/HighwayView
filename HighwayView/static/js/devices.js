/* 设备管理模块 - 选驱动+ip+port直接创建，无模板中间层 */

let detailWs = null;
let currentDeviceId = null;
let _interfaces = [];
let _allDevices = [];
let _selectedDevices = new Set();
let _deviceSort = { field: 'name', dir: 'asc' };

// 采集任务中文名映射（与后端 TASK_LABELS 保持一致）
const TASK_LABELS = {
  brightness: '亮度及控制方式',
  play_item: '当前播放项',
  play_list: '当前播放表',
  screen_size: '屏幕尺寸',
};

/** 获取采集任务的中文名，未知任务回退到原始名 */
function taskLabel(name) {
  return TASK_LABELS[name] || name;
}

/** 改变排序列 */
function sortDevices(field) {
  if (_deviceSort.field === field) {
    _deviceSort.dir = _deviceSort.dir === 'asc' ? 'desc' : 'asc';
  } else {
    _deviceSort.field = field;
    _deviceSort.dir = 'asc';
  }
  loadDevices();
}

async function loadInterfaces() {
  _interfaces = await api('/interfaces');
}

function getIface(id) {
  return _interfaces.find(i => i.id === id);
}

/** 根据 ID 从已加载设备列表中获取设备名称 */
function getDeviceName(id) {
  const d = _allDevices.find(d => d.id === id);
  return d ? d.name : id.slice(0, 8);
}

/** 渲染通信状态：一行显示 IP 可达 | 端口开放（用分隔符隔开，颜色区分） */
function renderNetStatus(d) {
  const ipOk = d.ip_reachable;
  const portOk = d.reachable;
  return `<span class="comm-status">
    <span class="comm-dot ${ipOk ? 'on' : 'off'}" aria-hidden="true"></span>
    <span class="comm-text ${ipOk ? 'on' : 'off'}">${ipOk ? 'IP可达' : 'IP不可达'}</span>
    <span class="comm-sep" aria-hidden="true">|</span>
    <span class="comm-dot ${portOk ? 'on' : 'off'}" aria-hidden="true"></span>
    <span class="comm-text ${portOk ? 'on' : 'off'}">${portOk ? '端口开放' : '端口关闭'}</span>
  </span>`;
}

/** 手动刷新所有设备的通信状态（点击"刷新通信状态"按钮触发） */
async function refreshAllStatus() {
  const btn = document.getElementById('btn-refresh-status');
  if (btn) { btn.disabled = true; btn.textContent = '检测中...'; }
  try {
    const result = await api('/devices/refresh-status', { method: 'POST' });
    toast(`通信状态已刷新：${result.online}/${result.total} 在线`);
    loadDevices();
  } catch (e) {
    toast(e.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '刷新通信状态'; }
  }
}

/** 格式化驱动名称：使用全局 formatProtocolType */
function formatDriverName(iface) {
  if (!iface) return '未知驱动';
  return formatProtocolType(iface.id);
}

/** 格式化数据点原始值：JSON 字符串美化显示并带语法高亮，其他直接返回 */
function formatRawValue(raw) {
  if (!raw) return '<span class="raw-scalar">-</span>';
  const trimmed = String(raw).trim();
  if ((trimmed.startsWith('{') && trimmed.endsWith('}')) ||
      (trimmed.startsWith('[') && trimmed.endsWith(']'))) {
    try {
      const parsed = JSON.parse(trimmed);
      return `<pre class="raw-json">${highlightJson(parsed)}</pre>`;
    } catch { /* 非 JSON，回退到原文 */ }
  }
  return `<span class="raw-scalar">${esc(trimmed)}</span>`;
}

/** JSON 语法高亮：key/string/number/boolean/null 用不同颜色 */
function highlightJson(obj) {
  const json = JSON.stringify(obj, null, 2);
  // 先转义 HTML，再用正则着色（顺序很重要：先 esc 再着色，避免 XSS）
  return esc(json)
    .replace(/("(?:\\.|[^"\\])*")(\s*:)/g, '<span class="jk">$1</span>$2')  // key
    .replace(/:\s*("(?:\\.|[^"\\])*")/g, ': <span class="js">$1</span>')    // string value
    .replace(/:\s*(-?\d+\.?\d*(?:[eE][+-]?\d+)?)/g, ': <span class="jn">$1</span>')  // number
    .replace(/:\s*(true|false)/g, ': <span class="jb">$1</span>')           // boolean
    .replace(/:\s*(null)/g, ': <span class="ju">$1</span>');                // null
}

async function loadDevices() {
  if (!_interfaces.length) await loadInterfaces();
  showSkeleton('devices-table', 5);

  let data;
  try {
    data = await api('/devices');
    _allDevices = data;
  } catch (e) {
    document.getElementById('devices-table').innerHTML = '<div class="empty">加载设备列表失败</div>';
    toast(e.message, 'error');
    return;
  }

  // 更新统计卡片
  const total = data.length;
  const running = data.filter(d => d.driver_running).length;
  const online = data.filter(d => d.ip_reachable && d.reachable).length;
  const alert = data.filter(d => d.driver_running && !(d.ip_reachable && d.reachable)).length;

  document.getElementById('stat-total').textContent = total;
  document.getElementById('stat-running').textContent = running;
  document.getElementById('stat-online').textContent = online;
  document.getElementById('stat-alert').textContent = alert;

  // 应用状态筛选
  const filterVal = document.getElementById('device-status-filter')?.value || 'all';
  let filtered = data;
  switch (filterVal) {
    case 'running': filtered = data.filter(d => d.driver_running); break;
    case 'stopped': filtered = data.filter(d => !d.driver_running); break;
    case 'online':  filtered = data.filter(d => d.ip_reachable && d.reachable); break;
    case 'offline': filtered = data.filter(d => !(d.ip_reachable && d.reachable)); break;
    case 'alert':   filtered = data.filter(d => d.driver_running && !(d.ip_reachable && d.reachable)); break;
  }

  // 应用排序
  const sortField = _deviceSort.field;
  const sortDir = _deviceSort.dir === 'asc' ? 1 : -1;
  const getSortVal = (d) => {
    switch (sortField) {
      case 'name':       return d.name || '';
      case 'driver':     return (getIface(d.protocol_type)?.device_type || '') + '_' + (getIface(d.protocol_type)?.name || '');
      case 'drv-status': return d.driver_running ? 1 : 0;
      case 'net-status': return (d.ip_reachable ? 2 : 0) + (d.reachable ? 1 : 0);
      case 'poll':       return d.poll_interval || 0;
      default:           return d.name || '';
    }
  };
  filtered.sort((a, b) => {
    const va = getSortVal(a), vb = getSortVal(b);
    if (typeof va === 'string') return va.localeCompare(vb) * sortDir;
    return (va - vb) * sortDir;
  });

  const el = document.getElementById('devices-table');
  if (!filtered.length) {
    el.innerHTML = `<div class="empty">${filterVal === 'all' ? '暂无设备，点击「新建设备」开始接入' : '没有符合筛选条件的设备'}</div>`;
    updateBulkActions();
    return;
  }

  const sortArrow = (field, label) => {
    const isActive = _deviceSort.field === field;
    const arrow = isActive ? (_deviceSort.dir === 'asc' ? ' ▲' : ' ▼') : '';
    return `<th class="sortable" onclick="sortDevices('${field}')">${label}<span class="sort-arrow${isActive ? ' active' : ''}">${arrow}</span></th>`;
  };

  el.innerHTML = `<table><thead><tr>
    <th class="w-40"><input type="checkbox" class="device-checkbox select-all" onchange="toggleAllDevices(this)" aria-label="全选" /></th>
    ${sortArrow('name', '设备名称')}
    ${sortArrow('driver', '设备驱动')}
    ${sortArrow('drv-status', '驱动状态')}
    <th class="sortable" onclick="sortDevices('net-status')">通信状态<span class="th-nonrealtime" title="通信状态为手动刷新时的快照，非实时数据">非实时</span><span class="sort-arrow${_deviceSort.field === 'net-status' ? ' active' : ''}">${_deviceSort.field === 'net-status' ? (_deviceSort.dir === 'asc' ? ' ▲' : ' ▼') : ''}</span></th>
    ${sortArrow('poll', '轮询间隔')}
    <th>操作</th>
  </tr></thead><tbody>${filtered.map((d, i) => {
    const iface = getIface(d.protocol_type);
    const driverName = formatDriverName(iface);
    const driverStatus = d.driver_running ? '运行中' : '已停止';
    const driverBadge = d.driver_running ? 'badge-success' : 'badge-offline';
    const rowClass = d.driver_running ? 'row-active' : '';
    const isChecked = _selectedDevices.has(d.id) ? 'checked' : '';
    return `<tr class="${rowClass}" style="animation-delay: ${i * 0.05}s">
    <td><input type="checkbox" class="device-checkbox row-checkbox" value="${esc(d.id)}" ${isChecked} onchange="toggleDeviceSelection('${esc(d.id)}', this)" aria-label="选择${esc(d.name)}" /></td>
    <td><a class="device-name" href="javascript:void(0)" onclick="showDeviceDetail('${d.id}')">${esc(d.name)}</a></td>
    <td class="col-center"><span class="badge badge-protocol">${esc(driverName)}</span></td>
    <td class="col-center"><span class="badge ${driverBadge}">${driverStatus}</span></td>
    <td>${renderNetStatus(d)}</td>
    <td class="mono">${d.poll_interval}秒</td>
    <td><div class="action-cell">
      <button type="button" class="btn btn-sm" onclick="showEditDevice('${d.id}')">编辑</button>
      <button type="button" class="btn btn-sm" onclick="copyDevice('${d.id}')">复制</button>
    </div></td>
  </tr>`;
  }).join('')}</tbody></table>`;

  updateBulkActions();
}

/** 全选/取消全选 */
function toggleAllDevices(checkbox) {
  const checkboxes = document.querySelectorAll('.device-checkbox.row-checkbox');
  checkboxes.forEach(cb => {
    cb.checked = checkbox.checked;
    if (checkbox.checked) {
      _selectedDevices.add(cb.value);
    } else {
      _selectedDevices.delete(cb.value);
    }
  });
  updateBulkActions();
}

/** 单个设备选择 */
function toggleDeviceSelection(deviceId, checkbox) {
  if (checkbox.checked) {
    _selectedDevices.add(deviceId);
  } else {
    _selectedDevices.delete(deviceId);
  }
  updateBulkActions();
}

/** 更新批量操作栏：始终可见，按选择状态切换按钮可用性与提示文案 */
function updateBulkActions() {
  const bulkActions = document.getElementById('bulk-actions');
  const bulkCount = document.getElementById('bulk-count');
  if (!bulkActions || !bulkCount) return;
  const hasSelection = _selectedDevices.size > 0;
  bulkActions.querySelectorAll('button').forEach(btn => { btn.disabled = !hasSelection; });
  if (hasSelection) {
    bulkCount.textContent = `${_selectedDevices.size} 已选`;
    bulkCount.classList.remove('hint');
  } else {
    bulkCount.textContent = '勾选设备即可批量操作';
    bulkCount.classList.add('hint');
  }
}

/** 批量启动 */
async function bulkStartDevices() {
  if (_selectedDevices.size === 0) return;
  const ids = Array.from(_selectedDevices);
  const confirmed = await confirmAction(
    '批量启动设备',
    `确定要启动 ${_selectedDevices.size} 个设备吗？`,
    `将启动 <code>${ids.length}</code> 个设备的驱动进程，设备将开始数据采集。`,
    'warn'
  );
  if (!confirmed) return;
  try {
    const promises = ids.map(id =>
      api('/devices/' + id + '/start', { method: 'POST' })
    );
    await Promise.all(promises);
    toast(`已启动 ${_selectedDevices.size} 个设备`);
    _selectedDevices.clear();
    loadDevices();
  } catch (e) {
    toast(e.message, 'error');
  }
}

/** 批量停止 */
async function bulkStopDevices() {
  if (_selectedDevices.size === 0) return;
  const ids = Array.from(_selectedDevices);
  const confirmed = await confirmAction(
    '批量停止设备',
    `确定要停止 ${_selectedDevices.size} 个设备吗？`,
    `停止后将中断 <code>${ids.length}</code> 个设备的数据采集，设备状态将变为"已停止"。`,
    'warn'
  );
  if (!confirmed) return;
  try {
    const promises = ids.map(id =>
      api('/devices/' + id + '/stop', { method: 'POST' })
    );
    await Promise.all(promises);
    toast(`已停止 ${_selectedDevices.size} 个设备`, 'success', {
      undoLabel: '撤销停止',
      onUndo: async () => {
        await Promise.all(ids.map(id => api('/devices/' + id + '/start', { method: 'POST' })));
        toast(`已恢复 ${ids.length} 个设备`);
        loadDevices();
      }
    });
    _selectedDevices.clear();
    loadDevices();
  } catch (e) {
    toast(e.message, 'error');
  }
}

/** 批量删除 */
async function bulkDeleteDevices() {
  if (_selectedDevices.size === 0) return;
  const ids = Array.from(_selectedDevices);
  const confirmed = await confirmAction(
    '批量删除设备',
    `确定要删除 ${_selectedDevices.size} 个设备吗？`,
    `此操作<strong style="color:var(--danger)">不可恢复</strong>。将永久移除 <code>${ids.length}</code> 个设备及其所有配置和数据。`,
    'danger'
  );
  if (!confirmed) return;
  try {
    const promises = ids.map(id =>
      api('/devices/' + id, { method: 'DELETE' })
    );
    await Promise.all(promises);
    toast(`已删除 ${_selectedDevices.size} 个设备`);
    _selectedDevices.clear();
    loadDevices();
  } catch (e) {
    toast(e.message, 'error');
  }
}

function buildInterfaceOptions(selected) {
  const sdkIfaces = _interfaces.filter(i => i.source === 'highway_sdk');
  const legacyIfaces = _interfaces.filter(i => i.source === 'legacy');
  let html = '';

  if (sdkIfaces.length) {
    html += '<optgroup label="设备驱动 (highway_sdk)">';
    sdkIfaces.forEach(i => {
      const displayName = formatDriverName(i);
      html += `<option value="${esc(i.id)}" ${i.id === selected ? 'selected' : ''}>${esc(displayName)} (${esc(i.transport.toUpperCase())})</option>`;
    });
    html += '</optgroup>';
  }

  if (legacyIfaces.length) {
    html += '<optgroup label="通用协议">';
    legacyIfaces.forEach(i => {
      html += `<option value="${esc(i.id)}" ${i.id === selected ? 'selected' : ''}>${esc(i.name)} (${esc(i.transport.toUpperCase())})</option>`;
    });
    html += '</optgroup>';
  }

  return html;
}

function onIfaceChange(fillExample, protocolOverride) {
  // protocolOverride is used by the edit panel, which has no #dev-protocol
  // select (the driver is shown read-only there).
  const protocol = protocolOverride || document.getElementById('dev-protocol')?.value;
  if (!protocol) return;
  const iface = getIface(protocol);
  const hintDiv = document.getElementById('dev-config-hint');
  if (!iface || !hintDiv) return;

  const schema = iface.config_schema || {};
  const host = schema.host || '192.168.1.100';
  const port = schema.port || 5000;

  // 采集任务勾选列表（老奶奶也能看懂的中文描述）
  let tasksHtml = '';
  if (iface.data_points && iface.data_points.length) {
    const checkboxes = iface.data_points.map((p, i) => {
      const label = p.label || p.name;
      return `<label style="display:flex;align-items:center;gap:6px;padding:6px 10px;background:var(--bg-1);border-radius:4px;cursor:pointer;border:1px solid var(--border);font-size:12px;color:var(--text-1)">
        <input type="checkbox" class="task-checkbox" value="${esc(p.name)}" checked style="accent-color:var(--accent)" />
        ${esc(label)}
      </label>`;
    }).join('');
    tasksHtml = `<div style="margin-top:8px"><div style="color:var(--text-2);font-size:11px;margin-bottom:6px">采集任务（勾选要自动获取的数据）</div><div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">${checkboxes}</div></div>`;
  }

  hintDiv.innerHTML = `
    <div style="padding:12px;background:var(--bg-2);border-radius:var(--radius);font-size:12px;border:1px solid var(--border)">
      <div style="margin-bottom:4px;color:var(--text-1);font-weight:500;font-size:13px">${esc(formatDriverName(iface))}</div>
      <div style="color:var(--text-2);font-size:11px;line-height:1.5">${esc(iface.description || '')}</div>
      ${tasksHtml}
    </div>
  `;

  if (fillExample) {
    const hostInput = document.getElementById('dev-host');
    const portInput = document.getElementById('dev-port');
    if (hostInput) hostInput.value = host;
    if (portInput) portInput.value = port;
    // Auto-suggest device name: driverName-N (N = existing count + 1)
    const nameInput = document.getElementById('dev-name');
    if (nameInput) {
      const count = _allDevices.filter(d => d.protocol_type === protocol).length;
      nameInput.value = formatDriverName(iface) + '-' + (count + 1);
    }
  }
}

function getSelectedTasks() {
  return Array.from(document.querySelectorAll('.task-checkbox:checked')).map(cb => cb.value);
}

async function showCreateDevice(fillConfig) {
  await loadInterfaces();
  const initHost = fillConfig?.host || '192.168.1.100';
  const initPort = fillConfig?.port || 5000;
  const initTasks = fillConfig?.tasks;
  openModal('新建设备', `
    <div class="form-group"><label class="form-label" for="dev-name">名称 <span style="color:var(--danger)">*</span></label><input class="form-input" id="dev-name" name="name" placeholder="输入设备名称…" autocomplete="off"></div>
    <div class="form-group"><label class="form-label" for="dev-protocol">设备驱动 <span style="color:var(--danger)">*</span></label>
      <select class="form-select" id="dev-protocol" name="protocol_type" onchange="onIfaceChange(true)">${buildInterfaceOptions('')}</select></div>
    <div id="dev-config-hint" style="margin-bottom:12px"></div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 120px;gap:12px">
      <div class="form-group"><label class="form-label" for="dev-host">设备地址 <span style="color:var(--danger)">*</span></label><input class="form-input" id="dev-host" name="host" placeholder="192.168.1.100…" value="${initHost}" autocomplete="off"></div>
      <div class="form-group"><label class="form-label" for="dev-port">端口 <span style="color:var(--danger)">*</span></label><input class="form-input" id="dev-port" name="port" type="number" placeholder="5000…" value="${initPort}" autocomplete="off"></div>
    </div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div class="form-group"><label class="form-label" for="dev-series">SERIES</label><input class="form-input" id="dev-series" name="series" placeholder="设备产品型号（物联智控接入用）…" autocomplete="off"></div>
      <div class="form-group"><label class="form-label" for="dev-sn">SN</label><input class="form-input" id="dev-sn" name="sn" placeholder="设备唯一标识（物联智控接入用）…" autocomplete="off"></div>
    </div>
    <div class="form-group"><label class="form-label" for="dev-poll">轮询间隔 (秒)</label><input class="form-input" id="dev-poll" name="poll_interval" type="number" value="5" min="1" autocomplete="off"></div>
  `, `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="createDevice()">创建</button>`);
  onIfaceChange(true);
  if (fillConfig) {
    document.getElementById('dev-host').value = fillConfig.host || initHost;
    document.getElementById('dev-port').value = fillConfig.port || initPort;
    if (initTasks && Array.isArray(initTasks)) {
      document.querySelectorAll('.task-checkbox').forEach(cb => {
        cb.checked = initTasks.includes(cb.value);
      });
    }
  }
}

async function createDevice() {
  try {
    const config = {
      host: document.getElementById('dev-host').value,
      port: parseInt(document.getElementById('dev-port').value, 10) || 5000,
      tasks: getSelectedTasks(),
    };
    const series = document.getElementById('dev-series').value.trim();
    const sn = document.getElementById('dev-sn').value.trim();
    if (series) config.series = series;
    if (sn) config.sn = sn;
    await api('/devices', { method: 'POST', body: {
      name: document.getElementById('dev-name').value,
      protocol_type: document.getElementById('dev-protocol').value,
      config,
      poll_interval: parseInt(document.getElementById('dev-poll').value, 10) || 5,
    }});
    closeModal(); toast(`设备「${document.getElementById('dev-name').value}」创建成功`); loadDevices();
  } catch (e) { toast(e.message, 'error'); }
}

async function showEditDevice(id) {
  const d = await api('/devices/' + id);
  await loadInterfaces();
  const iface = getIface(d.protocol_type);
  const driverName = iface ? formatDriverName(iface) : d.protocol_type;
  const cfg = d.config || {};
  openModal('编辑设备', `
    <div class="form-group"><label class="form-label" for="dev-name">名称</label><input class="form-input" id="dev-name" name="name" value="${esc(d.name)}" autocomplete="off"></div>
    <div class="form-group"><label class="form-label">设备驱动</label><div class="mono" style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:12px">${esc(driverName)} ${iface ? `(${esc(iface.transport.toUpperCase())})` : ''}</div></div>
    <div id="dev-config-hint" style="margin-bottom:12px"></div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 120px;gap:12px">
      <div class="form-group"><label class="form-label" for="dev-host">设备地址</label><input class="form-input" id="dev-host" name="host" value="${esc(cfg.host || '')}" autocomplete="off"></div>
      <div class="form-group"><label class="form-label" for="dev-port">端口</label><input class="form-input" id="dev-port" name="port" type="number" value="${cfg.port || 5000}" autocomplete="off"></div>
    </div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div class="form-group"><label class="form-label" for="dev-series">SERIES</label><input class="form-input" id="dev-series" name="series" value="${esc(cfg.series || '')}" placeholder="设备产品型号（物联智控接入用）…" autocomplete="off"></div>
      <div class="form-group"><label class="form-label" for="dev-sn">SN</label><input class="form-input" id="dev-sn" name="sn" value="${esc(cfg.sn || '')}" placeholder="设备唯一标识（物联智控接入用）…" autocomplete="off"></div>
    </div>
    <div class="form-group"><label class="form-label" for="dev-poll">轮询间隔 (秒)</label><input class="form-input" id="dev-poll" name="poll_interval" type="number" value="${d.poll_interval}" autocomplete="off"></div>
    <div class="form-group"><label class="form-label" for="dev-enabled">启用状态</label>
      <select class="form-select" id="dev-enabled" name="enabled"><option value="true" ${d.enabled?'selected':''}>是</option><option value="false" ${!d.enabled?'selected':''}>否</option></select></div>
  `, `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="updateDevice('${id}')">保存</button>`);
  // 渲染采集任务勾选列表，并按已保存的 tasks 预选
  onIfaceChange(false, d.protocol_type);
  document.getElementById('dev-host').value = cfg.host || '';
  document.getElementById('dev-port').value = cfg.port || 5000;
  if (Array.isArray(cfg.tasks)) {
    document.querySelectorAll('.task-checkbox').forEach(cb => {
      cb.checked = cfg.tasks.includes(cb.value);
    });
  }
}

async function updateDevice(id) {
  try {
    const config = {
      host: document.getElementById('dev-host').value,
      port: parseInt(document.getElementById('dev-port').value, 10) || 5000,
      tasks: getSelectedTasks(),
    };
    const series = document.getElementById('dev-series').value.trim();
    const sn = document.getElementById('dev-sn').value.trim();
    if (series) config.series = series;
    if (sn) config.sn = sn;
    await api('/devices/' + id, { method: 'PUT', body: {
      name: document.getElementById('dev-name').value,
      config,
      poll_interval: parseInt(document.getElementById('dev-poll').value, 10) || 5,
      enabled: document.getElementById('dev-enabled').value === 'true',
    }});
    closeModal(); toast(`设备「${document.getElementById('dev-name').value}」更新成功`); loadDevices();
  } catch (e) { toast(e.message, 'error'); }
}

async function copyDevice(id) {
  const d = await api('/devices/' + id);
  await loadInterfaces();
  const srcTasks = Array.isArray(d.config?.tasks) ? d.config.tasks : null;
  showCreateDevice(d.config);
  document.getElementById('dev-name').value = d.name + '_copy';
  document.getElementById('dev-protocol').value = d.protocol_type;
  onIfaceChange(false);
  document.getElementById('dev-host').value = d.config?.host || '192.168.1.100';
  document.getElementById('dev-port').value = d.config?.port || 5000;
  document.getElementById('dev-series').value = d.config?.series || '';
  document.getElementById('dev-sn').value = d.config?.sn || '';
  if (srcTasks) {
    document.querySelectorAll('.task-checkbox').forEach(cb => {
      cb.checked = srcTasks.includes(cb.value);
    });
  }
}

async function deleteDevice(id) {
  const d = await api('/devices/' + id);
  const confirmed = await confirmAction(
    '删除设备',
    `确定要删除设备 "${d.name}" 吗？`,
    '此操作<strong style="color:var(--danger)">不可恢复</strong>。将永久移除该设备及其所有配置和数据。',
    'danger'
  );
  if (!confirmed) return;
  try {
    await api('/devices/' + id, { method: 'DELETE' });
    toast(`设备「${d.name}」已删除`); loadDevices();
  } catch (e) { toast(e.message, 'error'); }
}

async function startDevice(id) {
  try { await api('/devices/' + id + '/start', { method: 'POST' }); toast(`设备「${getDeviceName(id)}」已启动`); loadDevices(); }
  catch (e) { toast(e.message, 'error'); }
}

async function stopDevice(id) {
  try {
    await api('/devices/' + id + '/stop', { method: 'POST' });
    toast(`设备「${getDeviceName(id)}」已停止`, 'success', {
      undoLabel: '撤销',
      onUndo: async () => {
        await api('/devices/' + id + '/start', { method: 'POST' });
        toast(`设备「${getDeviceName(id)}」已恢复运行`);
        loadDevices();
      }
    });
    loadDevices();
  }
  catch (e) { toast(e.message, 'error'); }
}

async function pingDevice(id) {
  // ponytail: ping 功能已下线 — 通信状态由"刷新通信状态"按钮统一检测。
  // 保留函数避免遗留 onclick 引用报错。
  toast('请使用列表上方的"刷新通信状态"按钮');
}

async function showDeviceDetail(deviceId) {
  currentDeviceId = deviceId;
  showSkeleton('device-data-points-table', 5);

  const device = await api('/devices/' + deviceId);
  const points = await api('/devices/' + deviceId + '/points');
  const iface = getIface(device.protocol_type);

  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.getElementById('page-device-detail').classList.add('active');
  document.getElementById('breadcrumb').textContent = '/ 设备 / ' + device.name;
  document.getElementById('page-title').textContent = device.name;
  document.getElementById('device-detail-name').textContent = device.name;

  // 驱动状态
  const driverStatusEl = document.getElementById('device-detail-status');
  driverStatusEl.className = `badge ${device.driver_running ? 'badge-success' : 'badge-offline'}`;
  driverStatusEl.textContent = device.driver_running ? '运行中' : '已停止';

  // 通信状态（IP + 端口双指标）
  const networkStatusEl = document.getElementById('device-detail-network');
  if (networkStatusEl) {
    networkStatusEl.innerHTML = renderNetStatus(device);
  }

  document.getElementById('device-detail-protocol').textContent = iface ? iface.name : device.protocol_type;
  document.getElementById('device-detail-poll-interval').textContent = device.poll_interval + '秒';
  document.getElementById('device-detail-config').textContent = JSON.stringify(device.config, null, 2);
  document.getElementById('device-detail-last-seen').textContent = device.last_seen ? fmtDate(device.last_seen) : '-';

  const container = document.getElementById('device-data-points-table');
  if (!points || points.length === 0) {
    container.innerHTML = '<div class="empty">暂无数据点 (启动设备后自动发现)</div>';
  } else {
    // 按激活的采集任务过滤显示：只展示 config.tasks 中选中的任务对应的数据点
    // 如果 config.tasks 为空或缺省，则显示全部（向后兼容）
    const selectedTasks = (device.config && Array.isArray(device.config.tasks))
      ? device.config.tasks : [];
    const visible = selectedTasks.length
      ? points.filter(p => selectedTasks.includes(p.name))
      : points;

    if (!visible.length) {
      container.innerHTML = '<div class="empty">当前未启用任何采集任务 (请在编辑面板勾选采集任务)</div>';
    } else {
      // 按 config.tasks 顺序排列
      const ordered = [...visible].sort((a, b) => {
        const ai = selectedTasks.indexOf(a.name);
        const bi = selectedTasks.indexOf(b.name);
        const aRank = ai === -1 ? Number.MAX_SAFE_INTEGER : ai;
        const bRank = bi === -1 ? Number.MAX_SAFE_INTEGER : bi;
        return aRank - bRank;
      });
      container.innerHTML = `<div class="dp-card-grid">${ordered.map(p => renderDpCard(p)).join('')}</div>`;
    }
  }

  connectDetailWs(deviceId);
}

/** 渲染单个数据点卡片：标题=任务中文名，正文=格式化 JSON */
function renderDpCard(p) {
  const label = taskLabel(p.name);
  const updated = p.updated_at ? fmtDate(p.updated_at) : '-';
  const rawHtml = formatRawValue(p.raw_value);
  return `<div class="dp-card" data-point-address="${esc(p.address)}">
    <div class="dp-card-header">
      <span class="dp-card-title">${esc(label)}</span>
      <span class="dp-card-time mono">${updated}</span>
    </div>
    <div class="dp-card-body">${rawHtml}</div>
    <div class="dp-card-footer">
      <span class="dp-card-addr mono">${esc(p.address)}</span>
      ${p.value !== null && p.value !== undefined
        ? `<span class="dp-card-val mono">标量值: ${esc(p.value)}${p.unit ? ' ' + esc(p.unit) : ''}</span>`
        : ''}
    </div>
  </div>`;
}

function connectDetailWs(deviceId) {
  if (detailWs) { detailWs.close(); detailWs = null; }

  const dotEl = document.getElementById('ws-dot');
  const textEl = document.getElementById('ws-status-text');
  const setWsState = (state) => {
    if (dotEl) {
      dotEl.className = 'status-dot ' + (state === 'connected' ? 'online pulse-animation' : 'offline');
    }
    if (textEl) {
      textEl.textContent = state === 'connected' ? '实时' : '离线';
      textEl.className = 'ws-indicator-text ' + (state === 'connected' ? 'connected' : 'disconnected');
    }
  };

  let reconnectAttempts = 0;
  const maxAttempts = 5;
  const doConnect = () => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${protocol}//${window.location.host}/api/ws/devices/${deviceId}`);

    ws.onopen = () => {
      reconnectAttempts = 0;
      setWsState('connected');
    };
    ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);
        if (msg.type === 'status') {
          const driverEl = document.getElementById('device-detail-status');
          if (driverEl && msg.driver_running !== undefined) {
            driverEl.className = `badge ${msg.driver_running ? 'badge-success' : 'badge-offline'}`;
            driverEl.textContent = msg.driver_running ? '运行中' : '已停止';
          }
          const networkEl = document.getElementById('device-detail-network');
          if (networkEl && (msg.reachable !== undefined || msg.ip_reachable !== undefined)) {
            // 用消息中的最新值，缺省时回退到 _allDevices 缓存
            const cached = _allDevices.find(d => d.id === deviceId) || {};
            const ipOk = msg.ip_reachable !== undefined ? msg.ip_reachable : cached.ip_reachable;
            const portOk = msg.reachable !== undefined ? msg.reachable : cached.reachable;
            networkEl.innerHTML = renderNetStatus({
              ip_reachable: ipOk,
              reachable: portOk,
            });
          }
        } else if (msg.type === 'data') {
          for (const [addr, val] of Object.entries(msg.data)) {
            const card = document.querySelector(`.dp-card[data-point-address="${CSS.escape(addr)}"]`);
            if (card) {
              const isObj = val !== null && typeof val === 'object';
              const body = card.querySelector('.dp-card-body');
              if (body) {
                if (isObj) {
                  body.innerHTML = `<pre class="raw-json">${highlightJson(val)}</pre>`;
                } else {
                  body.innerHTML = `<span class="raw-scalar">${esc(String(val ?? '-'))}</span>`;
                }
              }
              const timeEl = card.querySelector('.dp-card-time');
              if (timeEl) timeEl.textContent = new Date().toLocaleString('zh-CN');
              const valEl = card.querySelector('.dp-card-val');
              if (valEl && !isObj) {
                valEl.textContent = '标量值: ' + (val ?? '-');
              }
              // 刷新动画提示：卡片边框闪一下，让用户看到数据已更新
              card.classList.remove('dp-card-flash');
              void card.offsetWidth;  // 触发 reflow 重置动画
              card.classList.add('dp-card-flash');
            }
          }
        }
      } catch { /* 忽略解析错误 */ }
    };
    ws.onclose = () => {
      detailWs = null;
      if (currentDeviceId === deviceId) {
        setWsState('reconnecting');
        reconnectAttempts++;
        if (reconnectAttempts <= maxAttempts) {
          setTimeout(doConnect, Math.min(3000 * reconnectAttempts, 15000));
        } else {
          setWsState('disconnected');
          toast('WebSocket 连接已断开（已达最大重试次数）', 'error');
        }
      }
    };
    ws.onerror = () => { /* onclose will follow */ };
    detailWs = ws;
  };

  setWsState('reconnecting');
  doConnect();
}

function backToDeviceList() {
  currentDeviceId = null;
  if (detailWs) { detailWs.close(); detailWs = null; }
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.getElementById('page-devices').classList.add('active');
  document.getElementById('breadcrumb').textContent = '/ 设备 /';
  document.getElementById('page-title').textContent = '设备';
  loadDevices();
}
