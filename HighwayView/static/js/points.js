/* 数据点位模块 - 只读查看（点位在设备启动时自动发现） */

async function loadDeviceFilter() {
  const devices = await api('/devices');
  const sel = document.getElementById('points-device-filter');
  sel.innerHTML = '<option value="">所有设备</option>' + devices.map(d => `<option value="${esc(d.id)}">${esc(d.name)}</option>`).join('');
}

async function loadPoints() {
  const el = document.getElementById('points-table');
  if (!el) return;
  showSkeleton('points-table', 5);

  const deviceId = document.getElementById('points-device-filter').value;
  let data = [];

  try {
    if (deviceId) {
      data = await api('/devices/' + deviceId + '/points');
    } else {
      // 并行请求所有设备的点位，避免串行 N+1 查询
      const devices = await api('/devices');
      const results = await Promise.all(
        devices.map(d =>
          api('/devices/' + d.id + '/points')
            .then(pts => pts.map(p => ({ ...p, device_name: d.name })))
            .catch(() => [])  // 单个设备失败不影响整体
        )
      );
      data = results.flat();
    }
  } catch (e) {
    el.innerHTML = '<div class="empty">加载数据点位失败</div>';
    toast(e.message, 'error');
    return;
  }

  if (!data.length) {
    el.innerHTML = '<div class="empty">暂无数据点位 (启动设备后自动发现)</div>';
    return;
  }

  el.innerHTML = `<table><thead><tr>
    <th>设备</th><th>名称</th><th>地址</th><th>类型</th><th>值</th><th>单位</th><th>更新时间</th>
  </tr></thead><tbody>${data.map(p => `<tr>
    <td class="mono cell-sm">${esc(p.device_name || p.device_id)}</td>
    <td><span class="mono">${esc(p.name)}</span></td>
    <td class="mono cell-sm">${esc(p.address)}</td>
    <td><span class="badge badge-protocol">${esc(p.data_type)}</span></td>
    <td class="val">${fmtValue(p.value, 2)}</td>
    <td>${esc(p.unit || '-')}</td>
    <td class="mono cell-sm cell-muted">${p.updated_at ? fmtDate(p.updated_at) : '-'}</td>
  </tr>`).join('')}</tbody></table>`;
}
