/* 设备管理模块 - 选接口+ip+port直接创建，无模板中间层 */

let detailWs = null;
let currentDeviceId = null;
let _interfaces = [];

async function loadInterfaces() {
  _interfaces = await api('/interfaces');
}

function getIface(id) {
  return _interfaces.find(i => i.id === id);
}

async function loadDevices() {
  if (!_interfaces.length) await loadInterfaces();
  const data = await api('/devices');
  const el = document.getElementById('devices-table');
  if (!data.length) { el.innerHTML = '<div class="empty">暂无设备，点击「新建设备」接入</div>'; return; }
  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>驱动</th><th>驱动状态</th><th>网络状态</th><th>轮询</th><th>启用</th><th>最后在线</th><th>操作</th>
  </tr></thead><tbody>${data.map(d => {
    const iface = getIface(d.protocol_type);
    const ifaceName = iface ? esc(iface.name) : d.protocol_type.toUpperCase();
    const driverStatus = d.driver_running ? '运行中' : '已停止';
    const driverBadge = d.driver_running ? 'badge-success' : 'badge-offline';
    const networkStatus = d.reachable ? '在线' : '离线';
    const networkBadge = d.reachable ? 'badge-online' : 'badge-offline';
    return `<tr>
    <td><span class="mono">${esc(d.name)}</span></td>
    <td><span class="badge badge-protocol">${ifaceName}</span></td>
    <td><span class="badge ${driverBadge}">${driverStatus}</span></td>
    <td><span class="badge ${networkBadge}">${networkStatus}</span></td>
    <td class="mono">${d.poll_interval}秒</td>
    <td>${d.enabled ? '<span class="badge badge-success">已启用</span>' : '<span class="badge badge-offline">已禁用</span>'}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${d.last_seen ? fmtDate(d.last_seen) : '-'}</td>
    <td style="display:flex;gap:4px;flex-wrap:wrap">
      <button class="btn btn-sm" onclick="showDeviceDetail('${d.id}')">详情</button>
      <button class="btn btn-sm" onclick="startDevice('${d.id}')" ${d.driver_running ? 'disabled' : ''}>启动</button>
      <button class="btn btn-sm" onclick="stopDevice('${d.id}')" ${!d.driver_running ? 'disabled' : ''}>停止</button>
      <button class="btn btn-sm" onclick="pingDevice('${d.id}')">检测</button>
      <button class="btn btn-sm" onclick="showEditDevice('${d.id}')" ${d.driver_running ? 'disabled' : ''}>编辑</button>
      <button class="btn btn-sm" onclick="copyDevice('${d.id}')">复制</button>
      <button class="btn btn-danger btn-sm" onclick="deleteDevice('${d.id}')" ${d.driver_running ? 'disabled' : ''}>删除</button>
    </td>
  </tr>`;
  }).join('')}</tbody></table>`;
}

function buildInterfaceOptions(selected) {
  const sdkIfaces = _interfaces.filter(i => i.source === 'highway_sdk');
  const legacyIfaces = _interfaces.filter(i => i.source === 'legacy' && !['tcp', 'udp'].includes(i.transport.toLowerCase()));
  let html = '';
  if (sdkIfaces.length) {
    html += '<optgroup label="设备接口 (已开发,带报文解析)">';
    sdkIfaces.forEach(i => {
      html += `<option value="${i.id}" ${i.id === selected ? 'selected' : ''}>${esc(i.name)} — ${esc(i.device_type.toUpperCase())} (${i.transport.toUpperCase()})</option>`;
    });
    html += '</optgroup>';
  }
  if (legacyIfaces.length) {
    html += '<optgroup label="通用协议 (有数据语义)">';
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
