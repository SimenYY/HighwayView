/* 告警中心模块（R1/R2/R3）
 * 活动告警列表（确认 / 指派责任链）+ 告警规则管理（新建 / 启停 / 删除）
 */

let _alertsDevices = [];
let _alertsPoints = [];

/** 加载告警页（活动告警 + 规则） */
async function loadAlerts() {
  const list = document.getElementById('alerts-list');
  if (list) showSkeleton('alerts-list', 4);
  try {
    const [alerts, rules, devices, points] = await Promise.all([
      api('/alerts?active=true'),
      api('/alert-rules'),
      api('/devices'),
      api('/data-points'),
    ]);
    _alertsDevices = devices;
    _alertsPoints = points;
    renderAlerts(alerts, rules);
    renderRules(rules);
    const badge = document.getElementById('alerts-badge');
    if (badge) {
      const n = alerts.length;
      badge.textContent = n > 0 ? (n > 99 ? '99+' : n) : '';
      badge.style.display = n > 0 ? '' : 'none';
    }
  } catch (e) {
    if (list) list.innerHTML = '<div class="empty">加载告警失败：' + esc(e.message) + '</div>';
  }
}

function _sevClass(sev) {
  return {
    low: 'badge-offline',
    medium: 'badge-warn',
    high: 'badge-danger',
    critical: 'badge-danger',
  }[sev] || 'badge-warn';
}

function _statusLabel(a) {
  if (a.status === 'acked') return '<span class="badge badge-offline">已确认</span>';
  if (a.status === 'resolved') return '<span class="badge badge-success">已恢复</span>';
  const chain = a.escalated_to
    ? `升级→${esc(a.escalated_to)}`
    : (a.assigned_to ? `指派 ${esc(a.assigned_to)}` : '未指派');
  return `<span class="badge badge-danger">活动</span><span class="alert-chain">${chain}</span>`;
}

function renderAlerts(alerts, rules) {
  const el = document.getElementById('alerts-list');
  if (!el) return;
  if (!alerts || !alerts.length) {
    el.innerHTML = '<div class="empty">暂无活动告警 ✓</div>';
    return;
  }
  const ruleName = id => (rules.find(r => r.id === id) || {}).name || id.slice(0, 8);
  const devName = id => (id && _alertsDevices.find(d => d.id === id) || {}).name || (id ? id.slice(0, 8) : '-');
  el.innerHTML = `<table><thead><tr>
    <th>级别</th><th>规则</th><th>设备</th><th>当前值</th><th>说明</th><th>状态 / 责任链</th><th>操作</th>
  </tr></thead><tbody>${alerts.map(a => `<tr data-alert="${esc(a.id)}">
    <td class="col-center"><span class="badge ${_sevClass(a.severity || 'medium')}">${esc(a.severity || 'medium')}</span></td>
    <td class="mono cell-sm">${esc(ruleName(a.rule_id))}</td>
    <td class="mono cell-sm">${esc(devName(a.device_id))}</td>
    <td class="mono cell-sm">${a.value !== null && a.value !== undefined ? esc(a.value) : '-'}</td>
    <td class="cell-ellipsis">${esc(a.message || '')}</td>
    <td>${_statusLabel(a)}</td>
    <td class="cell-sm">
      ${a.status === 'active' ? `<button type="button" class="btn btn-sm" onclick="ackAlert('${esc(a.id)}')">确认</button>
       <button type="button" class="btn btn-sm" onclick="assignAlert('${esc(a.id)}')">指派</button>` : ''}
    </td>
  </tr>`).join('')}</tbody></table>`;
}

function renderRules(rules) {
  const el = document.getElementById('rules-list');
  if (!el) return;
  if (!rules || !rules.length) {
    el.innerHTML = '<div class="empty">暂无规则，点击右上角「新建规则」开启主动告警。</div>';
    return;
  }
  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>目标</th><th>条件</th><th>级别</th><th>启用</th><th>操作</th>
  </tr></thead><tbody>${rules.map(r => {
    const target = r.target_type === 'device'
      ? `设备 ${esc((_alertsDevices.find(d => d.id === r.target_id) || {}).name || r.target_id.slice(0, 8))} · ${esc(r.metric)}`
      : `点位 ${esc((_alertsPoints.find(p => p.id === r.target_id) || {}).name || r.target_id.slice(0, 8))}`;
    const cond = `${esc(r.metric === 'value' ? '值' : r.metric)} ${esc(r.op)} ${esc(r.threshold)}`;
    const chans = (r.channels || []).map(c => c.type === 'webhook' ? 'Webhook' : '站内').join('/') || '站内';
    return `<tr data-rule="${esc(r.id)}">
      <td>${esc(r.name)}</td>
      <td class="mono cell-sm">${target}</td>
      <td class="mono cell-sm">${cond}</td>
      <td class="col-center"><span class="badge ${_sevClass(r.severity)}">${esc(r.severity)}</span></td>
      <td><input type="checkbox" ${r.enabled ? 'checked' : ''} onchange="toggleRule('${esc(r.id)}', this.checked)" aria-label="启用规则"></td>
      <td class="cell-sm"><button type="button" class="btn btn-sm btn-danger" onclick="deleteRule('${esc(r.id)}')">删除</button></td>
    </tr>`;
  }).join('')}</tbody></table>`;
}

function toggleRulesPanel() {
  const p = document.getElementById('rules-panel');
  if (p) p.hidden = !p.hidden;
}

/** 确认告警（闭合责任链） */
async function ackAlert(id) {
  try {
    await api('/alerts/' + id + '/ack', { method: 'POST' });
    track('alert_ack', { alert_id: id });
    toast('已确认告警');
    loadAlerts();
  } catch (e) { toast(e.message, 'error'); }
}

/** 指派告警给责任人 */
async function assignAlert(id) {
  const assignee = window.prompt('指派给（责任人姓名 / 工号）：');
  if (assignee === null) return;
  try {
    await api('/alerts/' + id + '/assign', { method: 'POST', body: { assignee: assignee.trim() } });
    toast('已指派：' + assignee.trim());
    loadAlerts();
  } catch (e) { toast(e.message, 'error'); }
}

/** 启停规则 */
async function toggleRule(id, enabled) {
  try {
    await api('/alert-rules/' + id, { method: 'PUT', body: { enabled } });
    loadAlerts();
  } catch (e) { toast(e.message, 'error'); }
}

/** 删除规则 */
async function deleteRule(id) {
  const ok = await confirmAction('删除告警规则', '确定删除该规则？删除后不再评估。', '', 'danger');
  if (!ok) return;
  try {
    await api('/alert-rules/' + id, { method: 'DELETE' });
    toast('已删除规则');
    loadAlerts();
  } catch (e) { toast(e.message, 'error'); }
}

/** 新建规则弹窗 */
async function openRuleModal() {
  if (!_alertsDevices.length) {
    try { _alertsDevices = await api('/devices'); _alertsPoints = await api('/data-points'); } catch {}
  }
  const pointOpts = _alertsPoints.map(p =>
    `<option value="point::${esc(p.id)}">${esc((_alertsDevices.find(d => d.id === p.device_id) || {}).name || '')} / ${esc(p.name)}</option>`
  ).join('');
  const devOpts = _alertsDevices.map(d =>
    `<option value="device::${esc(d.id)}">${esc(d.name)}</option>`
  ).join('');

  const body = `<div class="form-group"><label class="form-label">规则名称</label>
    <input class="form-input" id="rule-name" placeholder="如：情报板亮度超阈值"></div>
  <div class="form-group"><label class="form-label">目标类型</label>
    <select class="form-select" id="rule-target-type" onchange="onRuleTargetTypeChange()">
      <option value="point">数据点位（按当前值）</option>
      <option value="device">设备（离线 / 不可达）</option>
    </select></div>
  <div class="form-group"><label class="form-label">目标</label>
    <select class="form-select" id="rule-target">${pointOpts}</select></div>
  <div id="rule-metric-wrap" hidden class="form-group"><label class="form-label">设备指标</label>
    <select class="form-select" id="rule-metric">
      <option value="offline">离线</option>
      <option value="unreachable">通信不可达</option>
    </select></div>
  <div class="form-row" id="rule-cond-wrap">
    <div class="form-group"><label class="form-label">比较</label>
      <select class="form-select" id="rule-op"><option>&gt;</option><option>&gt;=</option><option>&lt;</option><option>&lt;=</option><option>==</option><option>!=</option></select></div>
    <div class="form-group"><label class="form-label">阈值</label>
      <input class="form-input" id="rule-threshold" type="number" value="90" step="any"></div>
    <div class="form-group"><label class="form-label">级别</label>
      <select class="form-select" id="rule-severity">
        <option value="low">低</option><option value="medium" selected>中</option><option value="high">高</option><option value="critical">紧急</option>
      </select></div>
  </div>
  <div class="form-group"><label class="form-label">默认指派人（责任链）</label>
    <input class="form-input" id="rule-assignee" placeholder="可选，超时未确认将升级至此人"></div>
  <div class="form-group"><label class="form-label">通知渠道</label>
    <label class="form-check"><input type="checkbox" id="rule-ch-inapp" checked> 站内通知</label>
    <label class="form-check"><input type="checkbox" id="rule-ch-webhook"> Webhook</label>
    <input class="form-input mt-2" id="rule-webhook-url" placeholder="https://... (勾选 Webhook 时填写)" style="display:none"></div>`;

  const footer = `<button type="button" class="btn" onclick="closeModal()">取消</button>
    <button type="button" class="btn btn-primary" onclick="saveRule()">保存规则</button>`;
  openModal('新建告警规则', body, footer, 'md');

  // Webhook URL 显隐联动
  document.getElementById('rule-ch-webhook').addEventListener('change', (e) => {
    document.getElementById('rule-webhook-url').style.display = e.target.checked ? '' : 'none';
  });
}

function onRuleTargetTypeChange() {
  const type = document.getElementById('rule-target-type').value;
  const targetSel = document.getElementById('rule-target');
  const metricWrap = document.getElementById('rule-metric-wrap');
  const condWrap = document.getElementById('rule-cond-wrap');
  if (type === 'device') {
    targetSel.innerHTML = _alertsDevices.map(d =>
      `<option value="device::${esc(d.id)}">${esc(d.name)}</option>`).join('');
    metricWrap.hidden = false;
    // 设备离线/不可达由引擎归一为 0/1，阈值无需用户输入
    condWrap.hidden = true;
  } else {
    targetSel.innerHTML = _alertsPoints.map(p =>
      `<option value="point::${esc(p.id)}">${esc((_alertsDevices.find(d => d.id === p.device_id) || {}).name || '')} / ${esc(p.name)}</option>`).join('');
    metricWrap.hidden = true;
    condWrap.hidden = false;
  }
}

async function saveRule() {
  const name = document.getElementById('rule-name').value.trim();
  if (!name) { toast('请填写规则名称', 'error'); return; }
  const type = document.getElementById('rule-target-type').value;
  const [tType, tId] = document.getElementById('rule-target').value.split('::');
  const severity = document.getElementById('rule-severity').value;
  const assignee = document.getElementById('rule-assignee').value.trim() || null;
  const metric = type === 'device' ? document.getElementById('rule-metric').value : 'value';
  // 设备离线/不可达规则：阈值由引擎归一为 0/1，固定 op>=threshold=1.0
  const op = type === 'device' ? '>=' : document.getElementById('rule-op').value;
  const threshold = type === 'device' ? 1.0 : parseFloat(document.getElementById('rule-threshold').value);

  const channels = [];
  if (document.getElementById('rule-ch-inapp').checked) channels.push({ type: 'in_app' });
  if (document.getElementById('rule-ch-webhook').checked) {
    const url = document.getElementById('rule-webhook-url').value.trim();
    if (!url) { toast('请填写 Webhook URL', 'error'); return; }
    channels.push({ type: 'webhook', url });
  }

  const body = {
    name, target_type: type, target_id: tId, metric, op, threshold,
    severity, enabled: true, channels, default_assignee: assignee,
  };
  try {
    await api('/alert-rules', { method: 'POST', body });
    closeModal();
    toast('规则已保存');
    loadAlerts();
  } catch (e) { toast(e.message, 'error'); }
}
