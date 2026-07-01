/* 数据点位模块 - 只读查看（点位在设备启动时自动发现） */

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
  if (!data.length) { el.innerHTML = '<div class="empty">暂无数据点位 (启动设备后自动发现)</div>'; return; }
  el.innerHTML = `<table><thead><tr>
    <th>设备</th><th>名称</th><th>地址</th><th>类型</th><th>值</th><th>单位</th><th>更新时间</th>
  </tr></thead><tbody>${data.map(p => `<tr>
    <td class="mono" style="font-size:11px">${esc(p.device_name || p.device_id)}</td>
    <td><span class="mono">${esc(p.name)}</span></td>
    <td class="mono" style="font-size:11px">${esc(p.address)}</td>
    <td><span class="badge badge-protocol">${p.data_type}</span></td>
    <td class="val">${p.value !== null ? p.value.toFixed(2) : '-'}</td>
    <td>${esc(p.unit || '-')}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${p.updated_at ? fmtDate(p.updated_at) : '-'}</td>
  </tr>`).join('')}</tbody></table>`;
}
