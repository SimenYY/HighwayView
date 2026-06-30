/* 设备管理模块 */

async function loadDevices() {
  const data = await api('/devices');
  const el = document.getElementById('devices-table');
  if (!data.length) { el.innerHTML = '<div class="empty">暂无设备</div>'; return; }
  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>状态</th><th>轮询间隔</th><th>启用</th><th>最后在线</th><th>创建时间</th><th>操作</th>
  </tr></thead><tbody>${data.map(d => `<tr>
    <td><span class="mono">${esc(d.name)}</span></td>
    <td><span class="badge badge-${d.status}">${d.status === 'online' ? '在线' : d.status === 'offline' ? '离线' : '错误'}</span></td>
    <td class="mono">${d.poll_interval}秒</td>
    <td>${d.enabled ? '<span class="badge badge-success">已启用</span>' : '<span class="badge badge-offline">已禁用</span>'}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${d.last_seen ? fmtDate(d.last_seen) : '-'}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${fmtDate(d.created_at)}</td>
    <td style="display:flex;gap:4px">
      <button class="btn btn-sm" onclick="startDevice('${d.id}')" ${d.status === 'online' ? 'disabled' : ''}>启动</button>
      <button class="btn btn-sm" onclick="stopDevice('${d.id}')" ${d.status === 'offline' ? 'disabled' : ''}>停止</button>
      <button class="btn btn-sm" onclick="showEditDevice('${d.id}')">编辑</button>
      <button class="btn btn-danger btn-sm" onclick="deleteDevice('${d.id}')">删除</button>
    </td>
  </tr>`).join('')}</tbody></table>`;
}

async function showCreateDevice() {
  const templates = await api('/templates');
  openModal('新建设备', `
    <div class="form-group"><label class="form-label">名称</label><input class="form-input" id="dev-name"></div>
    <div class="form-group"><label class="form-label">模板</label>
      <select class="form-select" id="dev-template" onchange="updateDeviceConfigHint()">${templates.map(t => `<option value="${t.id}" data-protocol="${t.protocol}">${esc(t.name)} (${t.protocol})</option>`).join('')}</select></div>
    <div class="form-group" id="device-config-hint-group" style="display:none">
      <label class="form-label">配置提示</label>
      <div id="device-config-hint" style="padding:10px;background:var(--bg-2);border-radius:var(--radius);font-size:11px;color:var(--text-1);font-family:var(--mono)"></div>
    </div>
    <div class="form-group"><label class="form-label">配置 (JSON)</label><textarea class="form-textarea" id="dev-config" placeholder='{"host":"192.168.1.1","port":502}'>{}</textarea></div>
    <div class="form-group"><label class="form-label">轮询间隔 (秒)</label><input class="form-input" id="dev-poll" type="number" value="5"></div>
  `, `<button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" onclick="createDevice()">创建</button>`);
  updateDeviceConfigHint();
}

function updateDeviceConfigHint() {
  const sel = document.getElementById('dev-template');
  const protocol = sel.options[sel.selectedIndex]?.dataset.protocol || '';
  const hintGroup = document.getElementById('device-config-hint-group');
  const hint = document.getElementById('device-config-hint');
  
  const hints = {
    'vms_dianming': '点明VMS设备配置<br>{"host": "192.168.1.100", "port": 8001, "auto_reconnect": true}',
    'vms_fenghai': '丰海VMS设备配置<br>{"host": "192.168.1.100", "port": 8001, "auto_reconnect": true}',
    'vms_sanxi': '三思VMS设备配置<br>{"host": "192.168.1.100", "port": 8001, "auto_reconnect": true}',
    'vms_nova': '诺瓦VMS设备配置<br>{"host": "192.168.1.100", "port": 8001, "auto_reconnect": true}',
    'vms_xianke': '显科VMS设备配置<br>{"host": "192.168.1.100", "port": 8001, "auto_reconnect": true}',
    'vms_jinxiao': '金晓VMS设备配置<br>{"host": "192.168.1.100", "port": 8001, "auto_reconnect": true}',
    'mqtt': 'MQTT设备配置<br>{"host": "192.168.1.100", "port": 1883, "topic": "device/data"}',
    'modbus_tcp': 'Modbus TCP设备配置<br>{"host": "192.168.1.100", "port": 502, "unit_id": 1}',
    'tcp': 'TCP设备配置<br>{"host": "192.168.1.100", "port": 8080}',
    'udp': 'UDP设备配置<br>{"host": "192.168.1.100", "port": 8080}',
    'http': 'HTTP设备配置<br>{"base_url": "http://192.168.1.100:8080", "method": "GET"}',
    'websocket': 'WebSocket设备配置<br>{"url": "ws://192.168.1.100:8080/ws"}',
    'opcua': 'OPC-UA设备配置<br>{"endpoint": "opc.tcp://192.168.1.100:4840"}'
  };
  
  if (hints[protocol]) {
    hint.innerHTML = hints[protocol];
    hintGroup.style.display = 'block';
  } else {
    hintGroup.style.display = 'none';
  }
}

async function createDevice() {
  try {
    await api('/devices', { method: 'POST', body: {
      name: document.getElementById('dev-name').value,
      template_id: document.getElementById('dev-template').value,
      config: JSON.parse(document.getElementById('dev-config').value || '{}'),
      poll_interval: parseInt(document.getElementById('dev-poll').value) || 5,
    }});
    closeModal(); toast('设备创建成功'); loadDevices();
  } catch (e) { toast(e.message, 'error'); }
}

async function showEditDevice(id) {
  const d = await api('/devices/' + id);
  openModal('编辑设备', `
    <div class="form-group"><label class="form-label">名称</label><input class="form-input" id="dev-name" value="${esc(d.name)}"></div>
    <div class="form-group"><label class="form-label">配置 (JSON)</label><textarea class="form-textarea" id="dev-config">${JSON.stringify(d.config, null, 2)}</textarea></div>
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

async function deleteDevice(id) {
  if (!confirm('确定要删除此设备吗？')) return;
  await api('/devices/' + id, { method: 'DELETE' });
  toast('已删除'); loadDevices();
}

async function startDevice(id) {
  try {
    await api('/devices/' + id + '/start', { method: 'POST' });
    toast('设备已启动');
    loadDevices();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function stopDevice(id) {
  try {
    await api('/devices/' + id + '/stop', { method: 'POST' });
    toast('设备已停止');
    loadDevices();
  } catch (e) {
    toast(e.message, 'error');
  }
}
