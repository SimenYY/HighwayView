/* 数据点位模块 */

async function loadDeviceFilter() {
  const devices = await api('/devices');
  const sel = document.getElementById('points-device-filter');
  sel.innerHTML = '<option value="">所有设备</option>' + devices.map(d => `<option value="${d.id}">${esc(d.name)}</option>`).join('');
}

async function loadPoints() {
  const deviceId = document.getElementById('points-device-filter').value;
  let data = [];
  if (deviceId) {
    data = await api('/devices/' + deviceId + '/points');
  } else {
    const devices = await api('/devices');
    for (const d of devices) {
      const pts = await api('/devices/' + d.id + '/points');
      data.push(...pts.map(p => ({ ...p, device_name: d.name })));
    }
  }
  const el = document.getElementById('points-table');
  if (!data.length) { el.innerHTML = '<div class="empty">暂无数据点位</div>'; return; }
  el.innerHTML = `<table><thead><tr>
    <th>设备</th><th>名称</th><th>地址</th><th>类型</th><th>值</th><th>单位</th><th>更新时间</th><th>操作</th>
  </tr></thead><tbody>${data.map(p => `<tr>
    <td class="mono" style="font-size:11px">${esc(p.device_name || p.device_id)}</td>
    <td><span class="mono">${esc(p.name)}</span></td>
    <td class="mono" style="font-size:11px">${esc(p.address)}</td>
    <td><span class="badge badge-protocol">${p.data_type}</span></td>
    <td class="val">${p.value !== null ? p.value.toFixed(2) : '-'}</td>
    <td>${esc(p.unit || '-')}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${p.updated_at ? fmtDate(p.updated_at) : '-'}</td>
    <td><button class="btn btn-danger btn-sm" onclick="deletePoint('${p.id}')">删除</button></td>
  </tr>`).join('')}</tbody></table>`;
}

async function showCreatePoint() {
  const devices = await api('/devices');
  openModal('新建数据点位', `
    <div class="form-group"><label class="form-label">设备</label>
      <select class="form-select" id="pt-device">${devices.map(d => `<option value="${d.id}">${esc(d.name)}</option>`).join('')}</select></div>
    <div class="form-group"><label class="form-label">名称</label><input class="form-input" id="pt-name" placeholder="temperature"></div>
    <div class="form-group"><label class="form-label">地址</label><input class="form-input" id="pt-address" placeholder="40001 或 topic/path"></div>
    <div class="form-group"><label class="form-label">数据类型</label>
      <select class="form-select" id="pt-type"><option value="float">浮点数</option><option value="int">整数</option><option value="bool">布尔值</option><option value="string">字符串</option></select></div>
    <div class="form-group"><label class="form-label">单位</label><input class="form-input" id="pt-unit" placeholder="°C, %, rpm..."></div>
  `, `<button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" onclick="createPoint()">创建</button>`);
}

async function createPoint() {
  try {
    await api('/devices/' + document.getElementById('pt-device').value + '/points', {
      method: 'POST', body: {
        device_id: document.getElementById('pt-device').value,
        name: document.getElementById('pt-name').value,
        address: document.getElementById('pt-address').value,
        data_type: document.getElementById('pt-type').value,
        unit: document.getElementById('pt-unit').value,
    }});
    closeModal(); toast('数据点位创建成功'); loadPoints();
  } catch (e) { toast(e.message, 'error'); }
}

async function deletePoint(id) {
  if (!confirm('确定要删除此数据点位吗？')) return;
  await api('/points/' + id, { method: 'DELETE' });
  toast('已删除'); loadPoints();
}
