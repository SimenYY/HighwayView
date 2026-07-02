/* 设备管理模块 - 选驱动+ip+port直接创建，无模板中间层 */

let detailWs = null;
let currentDeviceId = null;
let _interfaces = [];
let _selectedDevices = new Set();

async function loadInterfaces() {
  _interfaces = await api('/interfaces');
}

function getIface(id) {
  return _interfaces.find(i => i.id === id);
}

// 格式化驱动名称：设备类型_品牌
function formatDriverName(iface) {
  if (!iface) return '未知驱动';
  const deviceType = iface.device_type ? iface.device_type.toUpperCase() : '';
  const name = iface.name || '';

  // 如果名称已经包含设备类型，直接返回
  if (name.includes(deviceType)) {
    return name;
  }

  // 组合：设备类型_品牌名称
  return deviceType ? `${deviceType}_${name}` : name;
}

async function loadDevices() {
  if (!_interfaces.length) await loadInterfaces();
  const data = await api('/devices');

  // 更新统计卡片
  const total = data.length;
  const running = data.filter(d => d.driver_running).length;
  const online = data.filter(d => d.reachable).length;
  const alert = data.filter(d => d.driver_running && !d.reachable).length;

  document.getElementById('stat-total').textContent = total;
  document.getElementById('stat-running').textContent = running;
  document.getElementById('stat-online').textContent = online;
  document.getElementById('stat-alert').textContent = alert;

  const el = document.getElementById('devices-table');
  if (!data.length) {
    el.innerHTML = '<div class="empty-state"><div class="empty-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg></div><div class="empty-title">暂无设备</div><div class="empty-desc">点击「新建设备」开始接入你的第一个设备</div></div>';
    updateBulkActions();
    return;
  }

  // 表格字段：复选框、设备名称、设备驱动、驱动状态、网络状态、轮询间隔、操作
  el.innerHTML = `<table><thead><tr>
    <th style="width:40px"><input type="checkbox" class="device-checkbox" onchange="toggleAllDevices(this)" /></th>
    <th>设备名称</th>
    <th>设备驱动</th>
    <th>驱动状态</th>
    <th>网络状态</th>
    <th>轮询间隔</th>
    <th>操作</th>
  </tr></thead><tbody>${data.map((d, i) => {
    const iface = getIface(d.protocol_type);
    const driverName = formatDriverName(iface);
    const driverStatus = d.driver_running ? '运行中' : '已停止';
    const driverBadge = d.driver_running ? 'badge-success' : 'badge-offline';
    const networkStatus = d.reachable ? '在线' : '离线';
    const networkBadge = d.reachable ? 'badge-online' : 'badge-offline';
    const rowClass = d.driver_running ? 'row-active' : '';
    const isChecked = _selectedDevices.has(d.id) ? 'checked' : '';
    return `<tr class="${rowClass}" style="animation-delay: ${i * 0.05}s">
    <td><input type="checkbox" class="device-checkbox" value="${d.id}" ${isChecked} onchange="toggleDeviceSelection('${d.id}', this)" /></td>
    <td><span class="device-name">${esc(d.name)}</span></td>
    <td><span class="badge badge-protocol">${esc(driverName)}</span></td>
    <td><span class="badge ${driverBadge}">${driverStatus}</span></td>
    <td><span class="badge ${networkBadge}">${networkStatus}</span></td>
    <td class="mono">${d.poll_interval}秒</td>
    <td><div class="action-cell">
      <button class="btn btn-sm" onclick="showEditDevice('${d.id}')">编辑</button>
      <button class="btn btn-sm" onclick="copyDevice('${d.id}')">复制</button>
      <button class="btn btn-sm" onclick="pingDevice('${d.id}')">Ping</button>
    </div></td>
  </tr>`;
  }).join('')}</tbody></table>`;

  updateBulkActions();
}

// 全选/取消全选
function toggleAllDevices(checkbox) {
  const checkboxes = document.querySelectorAll('.device-checkbox:not([onchange*="toggleAllDevices"])');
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

// 单个设备选择
function toggleDeviceSelection(deviceId, checkbox) {
  if (checkbox.checked) {
    _selectedDevices.add(deviceId);
  } else {
    _selectedDevices.delete(deviceId);
  }
  updateBulkActions();
}

// 更新批量操作栏显示
function updateBulkActions() {
  const bulkActions = document.getElementById('bulk-actions');
  const bulkCount = document.getElementById('bulk-count');
  if (_selectedDevices.size > 0) {
    bulkActions.style.display = 'flex';
    bulkCount.textContent = `${_selectedDevices.size} 已选`;
  } else {
    bulkActions.style.display = 'none';
  }
}

// 批量启动
async function bulkStartDevices() {
  if (_selectedDevices.size === 0) return;
  if (!confirm(`确定要启动 ${_selectedDevices.size} 个设备吗？`)) return;

  try {
    const promises = Array.from(_selectedDevices).map(id =>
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

// 批量停止
async function bulkStopDevices() {
  if (_selectedDevices.size === 0) return;
  if (!confirm(`确定要停止 ${_selectedDevices.size} 个设备吗？`)) return;

  try {
    const promises = Array.from(_selectedDevices).map(id =>
      api('/devices/' + id + '/stop', { method: 'POST' })
    );
    await Promise.all(promises);
    toast(`已停止 ${_selectedDevices.size} 个设备`);
    _selectedDevices.clear();
    loadDevices();
  } catch (e) {
    toast(e.message, 'error');
  }
}

// 批量删除
async function bulkDeleteDevices() {
  if (_selectedDevices.size === 0) return;
  if (!confirm(`确定要删除 ${_selectedDevices.size} 个设备吗？此操作不可恢复！`)) return;

  try {
    const promises = Array.from(_selectedDevices).map(id =>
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
      html += `<option value="${i.id}" ${i.id === selected ? 'selected' : ''}>${esc(displayName)} (${i.transport.toUpperCase()})</option>`;
    });
    html += '</optgroup>';
  }

  if (legacyIfaces.length) {
    html += '<optgroup label="通用协议">';
    legacyIfaces.forEach(i => {
      html += `<option value="${i.id}" ${i.id === selected ? 'selected' : ''}>${esc(i.name)} (${i.transport.toUpperCase()})</option>`;
    });
    html += '</optgroup>';
  }

  return html;
}

function onIfaceChange(fillExample) {
  const protocol = document.getElementById('dev-protocol').value;
  const iface = getIface(protocol);
  const hintDiv = document.getElementById('dev-config-hint');
  const configArea = document.getElementById('dev-config');
  if (!iface || !hintDiv) return;

  const configExample = Object.keys(iface.config_schema).length
    ? iface.config_schema
    : { host: '192.168.1.100', port: 5000 };
  const exampleJson = JSON.stringify(configExample, null, 2);

  let pointsHtml = '';
  if (iface.data_points && iface.data_points.length) {
    pointsHtml = `<div style="margin-top:6px">可采集点位: <span style="color:var(--accent)">${iface.data_points.map(p => esc(p.name)).join(', ')}</span></div>`;
  } else {
    pointsHtml = `<div style="margin-top:6px;color:var(--text-2)">需在设备中手动定义数据点位</div>`;
  }

  hintDiv.innerHTML = `
    <div style="padding:10px;background:var(--bg-2);border-radius:var(--radius);font-size:12px;border:1px solid var(--border)">
      <div style="margin-bottom:6px;color:var(--text-1);font-weight:500">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:middle;margin-right:4px">
          <circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>
        </svg>
        ${esc(iface.name)} 配置说明
      </div>
      <div style="color:var(--text-2);font-family:var(--mono);font-size:11px;line-height:1.6">
        传输层: <span style="color:var(--accent)">${iface.transport.toUpperCase()}</span><br>
        设备类型: <span style="color:var(--accent)">${esc(iface.device_type)}</span>
        ${pointsHtml}
        <div style="margin-top:6px">连接配置示例:<br>
        <pre style="margin:4px 0 0;padding:8px;background:var(--bg-1);border-radius:4px;overflow-x:auto;color:var(--text-1)">${esc(exampleJson)}</pre></div>
      </div>
    </div>
  `;

  if (fillExample && configArea) {
    configArea.value = exampleJson;
  }
}

async function showCreateDevice(fillConfig) {
  await loadInterfaces();
  openModal('新建设备', `
    <div class="form-group"><label class="form-label">名称 <span style="color:var(--danger)">*</span></label><input class="form-input" id="dev-name" placeholder="输入设备名称"></div>
    <div class="form-group"><label class="form-label">设备驱动 <span style="color:var(--danger)">*</span></label>
      <select class="form-select" id="dev-protocol" onchange="onIfaceChange(true)">${buildInterfaceOptions('')}</select></div>
    <div id="dev-config-hint" style="margin-bottom:12px"></div>
    <div class="form-group"><label class="form-label">连接配置 (JSON) <span style="color:var(--danger)">*</span></label><textarea class="form-textarea" id="dev-config" rows="5"></textarea></div>
    <div class="form-group"><label class="form-label">轮询间隔 (秒)</label><input class="form-input" id="dev-poll" type="number" value="5" min="1"></div>
  `, `<button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" onclick="createDevice()">创建</button>`);
  onIfaceChange(true);
  if (fillConfig) {
    document.getElementById('dev-config').value = JSON.stringify(fillConfig, null, 2);
  }
}

async function createDevice() {
  try {
    await api('/devices', { method: 'POST', body: {
      name: document.getElementById('dev-name').value,
      protocol_type: document.getElementById('dev-protocol').value,
      config: JSON.parse(document.getElementById('dev-config').value || '{}'),
      poll_interval: parseInt(document.getElementById('dev-poll').value) || 5,
    }});
    closeModal(); toast('设备创建成功'); loadDevices();
  } catch (e) { toast(e.message, 'error'); }
}

async function showEditDevice(id) {
  const d = await api('/devices/' + id);
  await loadInterfaces();
  const iface = getIface(d.protocol_type);
  openModal('编辑设备', `
    <div class="form-group"><label class="form-label">名称</label><input class="form-input" id="dev-name" value="${esc(d.name)}"></div>
    <div class="form-group"><label class="form-label">设备驱动</label><div class="mono" style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:12px">${iface ? esc(iface.name) : d.protocol_type} ${iface ? `(${iface.transport.toUpperCase()})` : ''}</div></div>
    <div class="form-group"><label class="form-label">连接配置 (JSON)</label><textarea class="form-textarea" id="dev-config">${JSON.stringify(d.config, null, 2)}</textarea></div>
    <div class="form-group"><label class="form-label">轮询间隔 (秒)</label><input class="form-input" id="dev-poll" type="number" value="${d.poll_interval}"></div>
    <div class="form-group"><label class="form-label">启用状态</label>
      <select class="form-select" id="dev-enabled"><option value="true" ${d.enabled?'selected':''}>是</option><option value="false" ${!d.enabled?'selected':''}>否</option></select></div>
  `, `<button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" onclick="updateDevice('${id}')">保存</button>`);
}

async function updateDevice(id) {
  try {
    await api('/devices/' + id, { method: 'PUT', body: {
      name: document.getElementById('dev-name').value,
      config: JSON.parse(document.getElementById('dev-config').value || '{}'),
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
  if (!confirm('确定要删除此设备吗？')) return;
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
  try { await api('/devices/' + id + '/stop', { method: 'POST' }); toast('设备已停止'); loadDevices(); }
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
  if (!points || points.length === 0) { container.innerHTML = '<div class="empty">暂无数据点 (启动设备后自动发现)</div>'; }
  else {
    container.innerHTML = `<table><thead><tr>
      <th>名称</th><th>地址</th><th>类型</th><th>当前值</th><th>原始值</th><th>单位</th><th>更新时间</th>
    </tr></thead><tbody>${points.map(p => `<tr data-point-address="${p.address}">
      <td class="mono">${esc(p.name)}</td>
      <td class="mono">${esc(p.address)}</td>
      <td class="mono">${esc(p.data_type)}</td>
      <td class="mono" style="color:var(--accent);font-weight:600">${p.value !== null ? p.value : '-'}</td>
      <td class="mono" style="font-size:11px;color:var(--text-2)">${esc(p.raw_value || '-')}</td>
      <td class="mono">${esc(p.unit || '-')}</td>
      <td class="mono" style="font-size:11px;color:var(--text-2)">${p.updated_at ? fmtDate(p.updated_at) : '-'}</td>
    </tr>`).join('')}</tbody></table>`;
  }

  connectDetailWs(deviceId);
}

function connectDetailWs(deviceId) {
  if (detailWs) { detailWs.close(); detailWs = null; }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const ws = new WebSocket(`${protocol}//${window.location.host}/api/ws/devices/${deviceId}`);
  ws.onmessage = (e) => {
    try {
      const msg = JSON.parse(e.data);
      if (msg.type === 'status') {
        // 更新驱动状态
        const driverEl = document.getElementById('device-detail-status');
        if (driverEl && msg.driver_running !== undefined) {
          driverEl.className = `badge ${msg.driver_running ? 'badge-success' : 'badge-offline'}`;
          driverEl.textContent = msg.driver_running ? '运行中' : '已停止';
        }
        // 更新网络状态
        const networkEl = document.getElementById('device-detail-network');
        if (networkEl && msg.reachable !== undefined) {
          networkEl.className = `badge ${msg.reachable ? 'badge-online' : 'badge-offline'}`;
          networkEl.textContent = msg.reachable ? '在线' : '离线';
        }
      } else if (msg.type === 'data') {
        for (const [addr, val] of Object.entries(msg.data)) {
          const row = document.querySelector(`tr[data-point-address="${addr}"]`);
          if (row) {
            row.querySelector('td:nth-child(4)').textContent = val;
            row.querySelector('td:nth-child(5)').textContent = String(val);
            row.querySelector('td:nth-child(7)').textContent = new Date().toLocaleString('zh-CN');
          }
        }
      }
    } catch {}
  };
  ws.onclose = () => { detailWs = null; };
  detailWs = ws;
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
