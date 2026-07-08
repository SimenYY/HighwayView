/* 设备管理模块 - 选驱动+ip+port直接创建，无模板中间层 */

let detailWs = null;
let currentDeviceId = null;
let _interfaces = [];
let _selectedDevices = new Set();
let _deviceSort = { field: 'name', dir: 'asc' };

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

/** 格式化驱动名称：设备类型_品牌 */
function formatDriverName(iface) {
  // ponytail: id 已是 "vms_dianming" 格式，直接 uppercase 即可
  return iface ? iface.id.toUpperCase() : '未知驱动';
}

async function loadDevices() {
  if (!_interfaces.length) await loadInterfaces();
  showSkeleton('devices-table', 5);

  let data;
  try {
    data = await api('/devices');
  } catch (e) {
    document.getElementById('devices-table').innerHTML = '<div class="empty">加载设备列表失败</div>';
    toast(e.message, 'error');
    return;
  }

  // 更新统计卡片
  const total = data.length;
  const running = data.filter(d => d.driver_running).length;
  const online = data.filter(d => d.reachable).length;
  const alert = data.filter(d => d.driver_running && !d.reachable).length;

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
    case 'online':  filtered = data.filter(d => d.reachable); break;
    case 'offline': filtered = data.filter(d => !d.reachable); break;
    case 'alert':   filtered = data.filter(d => d.driver_running && !d.reachable); break;
  }

  // 应用排序
  const sortField = _deviceSort.field;
  const sortDir = _deviceSort.dir === 'asc' ? 1 : -1;
  const getSortVal = (d) => {
    switch (sortField) {
      case 'name':       return d.name || '';
      case 'driver':     return (getIface(d.protocol_type)?.device_type || '') + '_' + (getIface(d.protocol_type)?.name || '');
      case 'drv-status': return d.driver_running ? 1 : 0;
      case 'net-status': return d.reachable ? 1 : 0;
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
    ${sortArrow('net-status', '网络状态')}
    ${sortArrow('poll', '轮询间隔')}
    <th>操作</th>
  </tr></thead><tbody>${filtered.map((d, i) => {
    const iface = getIface(d.protocol_type);
    const driverName = formatDriverName(iface);
    const driverStatus = d.driver_running ? '运行中' : '已停止';
    const driverBadge = d.driver_running ? 'badge-success' : 'badge-offline';
    const networkStatus = d.reachable ? '在线' : '离线';
    const networkBadge = d.reachable ? 'badge-online' : 'badge-offline';
    const rowClass = d.driver_running ? 'row-active' : '';
    const isChecked = _selectedDevices.has(d.id) ? 'checked' : '';
    return `<tr class="${rowClass}" style="animation-delay: ${i * 0.05}s">
    <td><input type="checkbox" class="device-checkbox row-checkbox" value="${esc(d.id)}" ${isChecked} onchange="toggleDeviceSelection('${esc(d.id)}', this)" aria-label="选择${esc(d.name)}" /></td>
    <td><a class="device-name" href="javascript:void(0)" onclick="showDeviceDetail('${d.id}')">${esc(d.name)}</a></td>
    <td><span class="badge badge-protocol">${esc(driverName)}</span></td>
    <td><span class="badge ${driverBadge}">${driverStatus}</span></td>
    <td><span class="badge ${networkBadge}">${networkStatus}</span></td>
    <td class="mono">${d.poll_interval}秒</td>
    <td><div class="action-cell">
      <button type="button" class="btn btn-sm" onclick="showEditDevice('${d.id}')">编辑</button>
      <button type="button" class="btn btn-sm" onclick="copyDevice('${d.id}')">复制</button>
      <button type="button" class="btn btn-sm" onclick="pingDevice('${d.id}')">Ping</button>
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

/** 更新批量操作栏显示 */
function updateBulkActions() {
  const bulkActions = document.getElementById('bulk-actions');
  const bulkCount = document.getElementById('bulk-count');
  if (!bulkActions || !bulkCount) return;
  if (_selectedDevices.size > 0) {
    bulkActions.classList.remove('hidden');
    bulkCount.textContent = `${_selectedDevices.size} 已选`;
  } else {
    bulkActions.classList.add('hidden');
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

function onIfaceChange(fillExample) {
  const protocol = document.getElementById('dev-protocol').value;
  const iface = getIface(protocol);
  const hintDiv = document.getElementById('dev-config-hint');
  if (!iface || !hintDiv) return;

  const schema = iface.config_schema || {};
  const host = schema.host || '192.168.1.100';
  const port = schema.port || 5000;

  let pointsHtml = '';
  if (iface.data_points && iface.data_points.length) {
    pointsHtml = `<div style="margin-top:6px">可采集点位: <span style="color:var(--accent)">${iface.data_points.map(p => esc(p.name)).join(', ')}</span></div>`;
  } else {
    pointsHtml = `<div style="margin-top:6px;color:var(--text-2)">需在设备中手动定义数据点位</div>`;
  }

  hintDiv.innerHTML = `
    <div style="padding:10px;background:var(--bg-2);border-radius:var(--radius);font-size:12px;border:1px solid var(--border)">
      <div style="margin-bottom:6px;color:var(--text-1);font-weight:500">${esc(formatDriverName(iface))} · ${esc(iface.transport.toUpperCase())}</div>
      <div style="color:var(--text-2);font-family:var(--mono);font-size:11px;line-height:1.6">
        ${esc(iface.description || '')}${pointsHtml}
      </div>
    </div>
  `;

  if (fillExample) {
    const hostInput = document.getElementById('dev-host');
    const portInput = document.getElementById('dev-port');
    if (hostInput) hostInput.value = host;
    if (portInput) portInput.value = port;
  }
}

async function showCreateDevice(fillConfig) {
  await loadInterfaces();
  const initHost = fillConfig?.host || '192.168.1.100';
  const initPort = fillConfig?.port || 5000;
  openModal('新建设备', `
    <div class="form-group"><label class="form-label">名称 <span style="color:var(--danger)">*</span></label><input class="form-input" id="dev-name" placeholder="输入设备名称"></div>
    <div class="form-group"><label class="form-label">设备驱动 <span style="color:var(--danger)">*</span></label>
      <select class="form-select" id="dev-protocol" onchange="onIfaceChange(true)">${buildInterfaceOptions('')}</select></div>
    <div id="dev-config-hint" style="margin-bottom:12px"></div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 120px;gap:12px">
      <div class="form-group"><label class="form-label">设备地址 <span style="color:var(--danger)">*</span></label><input class="form-input" id="dev-host" placeholder="192.168.1.100" value="${initHost}"></div>
      <div class="form-group"><label class="form-label">端口 <span style="color:var(--danger)">*</span></label><input class="form-input" id="dev-port" type="number" placeholder="5000" value="${initPort}"></div>
    </div>
    <div class="form-group"><label class="form-label">轮询间隔 (秒)</label><input class="form-input" id="dev-poll" type="number" value="5" min="1"></div>
  `, `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="createDevice()">创建</button>`);
  onIfaceChange(true);
  if (fillConfig) {
    document.getElementById('dev-host').value = fillConfig.host || initHost;
    document.getElementById('dev-port').value = fillConfig.port || initPort;
  }
}

async function createDevice() {
  try {
    await api('/devices', { method: 'POST', body: {
      name: document.getElementById('dev-name').value,
      protocol_type: document.getElementById('dev-protocol').value,
      config: {
        host: document.getElementById('dev-host').value,
        port: parseInt(document.getElementById('dev-port').value) || 5000,
      },
      poll_interval: parseInt(document.getElementById('dev-poll').value) || 5,
    }});
    closeModal(); toast('设备创建成功'); loadDevices();
  } catch (e) { toast(e.message, 'error'); }
}

async function showEditDevice(id) {
  const d = await api('/devices/' + id);
  await loadInterfaces();
  const iface = getIface(d.protocol_type);
  const driverName = iface ? formatDriverName(iface) : d.protocol_type;
  const cfg = d.config || {};
  openModal('编辑设备', `
    <div class="form-group"><label class="form-label">名称</label><input class="form-input" id="dev-name" value="${esc(d.name)}"></div>
    <div class="form-group"><label class="form-label">设备驱动</label><div class="mono" style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:12px">${esc(driverName)} ${iface ? `(${esc(iface.transport.toUpperCase())})` : ''}</div></div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 120px;gap:12px">
      <div class="form-group"><label class="form-label">设备地址</label><input class="form-input" id="dev-host" value="${esc(cfg.host || '')}"></div>
      <div class="form-group"><label class="form-label">端口</label><input class="form-input" id="dev-port" type="number" value="${cfg.port || 5000}"></div>
    </div>
    <div class="form-group"><label class="form-label">轮询间隔 (秒)</label><input class="form-input" id="dev-poll" type="number" value="${d.poll_interval}"></div>
    <div class="form-group"><label class="form-label">启用状态</label>
      <select class="form-select" id="dev-enabled"><option value="true" ${d.enabled?'selected':''}>是</option><option value="false" ${!d.enabled?'selected':''}>否</option></select></div>
  `, `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="updateDevice('${id}')">保存</button>`);
}

async function updateDevice(id) {
  try {
    await api('/devices/' + id, { method: 'PUT', body: {
      name: document.getElementById('dev-name').value,
      config: {
        host: document.getElementById('dev-host').value,
        port: parseInt(document.getElementById('dev-port').value) || 5000,
      },
      poll_interval: parseInt(document.getElementById('dev-poll').value) || 5,
      enabled: document.getElementById('dev-enabled').value === 'true',
    }});
    closeModal(); toast('设备更新成功'); loadDevices();
  } catch (e) { toast(e.message, 'error'); }
}

async function copyDevice(id) {
  const d = await api('/devices/' + id);
  await loadInterfaces();
  showCreateDevice(d.config);
  document.getElementById('dev-name').value = d.name + '_copy';
  document.getElementById('dev-protocol').value = d.protocol_type;
  onIfaceChange(false);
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
    toast('已删除'); loadDevices();
  } catch (e) { toast(e.message, 'error'); }
}

async function startDevice(id) {
  try { await api('/devices/' + id + '/start', { method: 'POST' }); toast('设备已启动'); loadDevices(); }
  catch (e) { toast(e.message, 'error'); }
}

async function stopDevice(id) {
  try {
    await api('/devices/' + id + '/stop', { method: 'POST' });
    toast('设备已停止', 'success', {
      undoLabel: '撤销',
      onUndo: async () => {
        await api('/devices/' + id + '/start', { method: 'POST' });
        toast('设备已恢复运行');
        loadDevices();
      }
    });
    loadDevices();
  }
  catch (e) { toast(e.message, 'error'); }
}

async function pingDevice(id) {
  try {
    toast('正在检测设备网络...');
    const result = await api('/devices/' + id + '/ping', { method: 'POST' });
    toast(result.reachable ? '设备在线' : '设备离线', result.reachable ? 'success' : 'error');
    loadDevices();
  }
  catch (e) { toast(e.message, 'error'); }
}

async function showDeviceDetail(deviceId) {
  currentDeviceId = deviceId;
  showSkeleton('device-data-points-table', 5);

  const device = await api('/devices/' + deviceId);
  const points = await api('/devices/' + deviceId + '/points');
  const iface = getIface(device.protocol_type);

  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.getElementById('page-device-detail').classList.add('active');
  document.getElementById('breadcrumb').textContent = '/ 设备管理 / ' + device.name;
  document.getElementById('page-title').textContent = device.name;
  document.getElementById('device-detail-name').textContent = device.name;

  // 驱动状态
  const driverStatusEl = document.getElementById('device-detail-status');
  driverStatusEl.className = `badge ${device.driver_running ? 'badge-success' : 'badge-offline'}`;
  driverStatusEl.textContent = device.driver_running ? '运行中' : '已停止';

  // 网络状态
  const networkStatusEl = document.getElementById('device-detail-network');
  if (networkStatusEl) {
    networkStatusEl.className = `badge ${device.reachable ? 'badge-online' : 'badge-offline'}`;
    networkStatusEl.textContent = device.reachable ? '在线' : '离线';
  }

  document.getElementById('device-detail-protocol').textContent = iface ? iface.name : device.protocol_type;
  document.getElementById('device-detail-poll-interval').textContent = device.poll_interval + '秒';
  document.getElementById('device-detail-config').textContent = JSON.stringify(device.config, null, 2);
  document.getElementById('device-detail-last-seen').textContent = device.last_seen ? fmtDate(device.last_seen) : '-';

  const container = document.getElementById('device-data-points-table');
  if (!points || points.length === 0) {
    container.innerHTML = '<div class="empty">暂无数据点 (启动设备后自动发现)</div>';
  } else {
    container.innerHTML = `<table><thead><tr>
      <th>名称</th><th>地址</th><th>类型</th><th>当前值</th><th>原始值</th><th>单位</th><th>更新时间</th>
    </tr></thead><tbody>${points.map(p => `<tr data-point-address="${esc(p.address)}">
      <td class="mono">${esc(p.name)}</td>
      <td class="mono">${esc(p.address)}</td>
      <td class="mono">${esc(p.data_type)}</td>
      <td class="mono val">${p.value !== null && p.value !== undefined ? esc(p.value) : '-'}</td>
      <td class="mono cell-sm cell-muted">${esc(p.raw_value || '-')}</td>
      <td class="mono">${esc(p.unit || '-')}</td>
      <td class="mono cell-sm cell-muted">${p.updated_at ? fmtDate(p.updated_at) : '-'}</td>
    </tr>`).join('')}</tbody></table>`;
  }

  connectDetailWs(deviceId);
}

function connectDetailWs(deviceId) {
  if (detailWs) { detailWs.close(); detailWs = null; }

  const statusEl = document.getElementById('ws-status');
  const dotEl = document.getElementById('ws-dot');
  const setWsState = (state) => {
    if (statusEl) {
      statusEl.className = 'ws-status ' + state;
      statusEl.textContent = state === 'connected' ? '已连接' : state === 'reconnecting' ? '重连中...' : '已断开';
    }
    if (dotEl) {
      dotEl.className = 'status-dot ' + (state === 'connected' ? 'online pulse-animation' : state === 'reconnecting' ? 'warn' : 'offline');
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
          if (networkEl && msg.reachable !== undefined) {
            networkEl.className = `badge ${msg.reachable ? 'badge-online' : 'badge-offline'}`;
            networkEl.textContent = msg.reachable ? '在线' : '离线';
          }
        } else if (msg.type === 'data') {
          for (const [addr, val] of Object.entries(msg.data)) {
            const row = document.querySelector(`tr[data-point-address="${CSS.escape(addr)}"]`);
            if (row) {
              row.querySelector('td:nth-child(4)').textContent = val;
              row.querySelector('td:nth-child(5)').textContent = String(val);
              row.querySelector('td:nth-child(7)').textContent = new Date().toLocaleString('zh-CN');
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
  document.getElementById('breadcrumb').textContent = '/ 设备管理 /';
  document.getElementById('page-title').textContent = '设备管理';
  loadDevices();
}
