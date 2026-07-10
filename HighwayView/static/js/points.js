/* 数据点位模块 - 跨设备总览 + 点位映射（服务于"数据流转：定义一次，处处复用"） */

let _pointsDeviceFilterReady = false;

/** 加载数据点位总览（跨设备） */
async function loadDataPoints() {
  const el = document.getElementById('points-table');
  const deviceFilter = document.getElementById('points-device-filter');
  const mappedFilter = document.getElementById('points-mapped-filter');
  const searchInput = document.getElementById('points-search');
  if (!el) return;

  showSkeleton('points-table', 6);

  // 设备筛选下拉只需初始化一次（保留当前选择）
  if (!_pointsDeviceFilterReady) {
    try {
      const devices = await api('/devices');
      const cur = deviceFilter.value;
      deviceFilter.innerHTML = '<option value="">全部设备</option>' +
        devices.map(d => `<option value="${esc(d.id)}">${esc(d.name)}</option>`).join('');
      deviceFilter.value = cur;
      _pointsDeviceFilterReady = true;
    } catch (e) {
      toast('加载设备列表失败: ' + e.message, 'error');
    }
  }

  // 构建查询参数（服务端过滤，避免大量数据一次性拉到前端）
  const params = new URLSearchParams();
  if (deviceFilter.value) params.set('device_id', deviceFilter.value);
  if (mappedFilter.value === 'mapped') params.set('mapped', 'true');
  else if (mappedFilter.value === 'unmapped') params.set('mapped', 'false');
  if (searchInput.value.trim()) params.set('search', searchInput.value.trim());

  try {
    const [tableData, allData] = await Promise.all([
      api('/data-points?' + params.toString()),
      api('/data-points'), // 无过滤，用于统计总览
    ]);
    renderPointsTable(tableData);
    updatePointsStats(allData);
  } catch (e) {
    el.innerHTML = '<div class="empty">加载数据点位失败</div>';
    toast(e.message, 'error');
  }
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

/** 渲染点位表格 */
function renderPointsTable(data) {
  const el = document.getElementById('points-table');
  if (!el) return;

  if (!data.length) {
    el.innerHTML = '<div class="empty">暂无数据点位（启动设备后自动发现）</div>';
    return;
  }

  el.innerHTML = `<table><thead><tr>
    <th>设备</th>
    <th>点位名称</th>
    <th>地址</th>
    <th>类型</th>
    <th>当前值</th>
    <th>单位</th>
    <th>映射状态</th>
    <th>更新时间</th>
    <th>操作</th>
  </tr></thead><tbody>${data.map(p => {
    const mapping = p.mapping || {};
    const alias = mapping.alias || '';
    const mapBadge = p.mapped
      ? `<span class="badge badge-success" title="${esc(alias)}">已映射</span>`
      : `<span class="badge badge-offline">未映射</span>`;
    return `<tr>
      <td class="mono cell-sm">${esc(p.device_name)}</td>
      <td><span class="mono">${esc(p.name)}</span></td>
      <td class="mono cell-sm">${esc(p.address)}</td>
      <td><span class="badge badge-protocol">${esc(p.data_type)}</span></td>
      <td class="val">${fmtValue(p.value, 2)}</td>
      <td>${esc(p.unit || '-')}</td>
      <td>${mapBadge}${alias ? `<div class="cell-sub mono">${esc(alias)}</div>` : ''}</td>
      <td class="mono cell-sm cell-muted">${p.updated_at ? fmtDate(p.updated_at) : '-'}</td>
      <td><button type="button" class="btn btn-sm" onclick="editPointMapping('${esc(p.id)}')">映射</button></td>
    </tr>`;
  }).join('')}</tbody></table>`;
}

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
      <input class="form-input" id="mp-alias" value="${esc(alias)}" placeholder="如 cms.brightness，用于流转时重命名" autocomplete="off">
      <div class="form-hint">设置别名后，该点位在下游流转（MQTT / Kafka / Webhook）中将以别名输出，实现"定义一次，处处复用"。</div>
    </div>
    <div class="form-group">
      <label class="form-label" for="mp-topic">目标主题 / Topic</label>
      <input class="form-input" id="mp-topic" value="${esc(topic)}" placeholder="可选，流转时的 topic 覆盖" autocomplete="off">
    </div>
    <div class="form-group">
      <label class="form-label" for="mp-unit">显示单位</label>
      <input class="form-input" id="mp-unit" value="${esc(point.unit || '')}" placeholder="如 % / °C / lux" autocomplete="off">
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
    await api('/data-points/' + pointId, {
      method: 'PATCH',
      body: { mapping, unit: unit || null },
    });
    closeModal();
    toast('点位映射已保存', 'success');
    loadDataPoints();
  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = '保存'; }
    toast('保存失败: ' + e.message, 'error');
  }
}

/** 清除点位映射 */
async function clearPointMapping(pointId) {
  const ok = await confirmAction(
    '清除映射',
    '确定要清除该点位的映射配置吗？',
    '清除后，流转中将<strong style="color:var(--danger)">恢复使用原始点位名</strong>输出。',
    'warn'
  );
  if (!ok) return;
  try {
    await api('/data-points/' + pointId, {
      method: 'PATCH',
      body: { mapping: null },
    });
    closeModal();
    toast('映射已清除', 'success');
    loadDataPoints();
  } catch (e) {
    toast('清除失败: ' + e.message, 'error');
  }
}
