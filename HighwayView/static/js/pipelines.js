/* 流转模块 - mqtt / kafka / webhook 三种流转方式 */

/** 流转类型中文名 */
function formatActionType(type) {
  return { mqtt: 'MQTT', kafka: 'Kafka', webhook: 'Webhook' }[type] || type;
}

/** MQTT 模板中文名 */
function formatMqttTemplate(template) {
  return template === 'supaiot' ? '物联智控' : '通用';
}

async function loadPipelines() {
  const el = document.getElementById('pipelines-table');
  if (!el) return;
  showSkeleton('pipelines-table', 3);

  let data;
  try {
    data = await api('/pipelines');
  } catch (e) {
    el.innerHTML = '<div class="empty">加载流转失败</div>';
    toast(e.message, 'error');
    return;
  }

  if (!data.length) {
    el.innerHTML = '<div class="empty">暂无流转</div>';
    return;
  }

  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>类型</th><th>模板</th><th>流转设备</th><th>目标</th><th>认证</th><th>状态</th><th>创建时间</th><th>操作</th>
  </tr></thead><tbody>${data.map(p => {
    const a = p.action || {};
    const deviceName = p.source_device_id || '全部设备';
    let target = '-', auth = '否';
    if (a.type === 'mqtt') {
      target = a.broker || '-';
      auth = a.username ? '是' : '否';
    } else if (a.type === 'kafka') {
      target = a.bootstrap_servers || '-';
    } else if (a.type === 'webhook') {
      target = a.url || '-';
    }
    const tplLabel = a.type === 'mqtt' ? formatMqttTemplate(a.template) : '-';
    return `<tr>
    <td><span class="mono">${esc(p.name)}</span></td>
    <td>${formatActionType(a.type)}</td>
    <td>${tplLabel}</td>
    <td class="mono cell-sm">${esc(deviceName)}</td>
    <td class="mono cell-sm">${target}</td>
    <td class="mono cell-sm">${auth}</td>
    <td class="col-center">${p.enabled ? '<span class="badge badge-success">运行中</span>' : '<span class="badge badge-offline">已停止</span>'}</td>
    <td class="mono cell-sm cell-muted">${fmtDate(p.created_at)}</td>
    <td><div class="action-cell">
      ${p.enabled
        ? `<button type="button" class="btn btn-sm btn-stop" onclick="stopPipeline('${esc(p.id)}')">停止</button>`
        : `<button type="button" class="btn btn-sm btn-start" onclick="startPipeline('${esc(p.id)}')">启动</button>`}
      <button type="button" class="btn btn-sm" onclick="showEditPipeline('${esc(p.id)}')">编辑</button>
      <button type="button" class="btn btn-danger btn-sm" onclick="deletePipeline('${esc(p.id)}')">删除</button>
    </div></td>
  </tr>`;
  }).join('')}</tbody></table>`;
}

async function startPipeline(id) {
  try {
    await api('/pipelines/' + id + '/start', { method: 'POST' });
    toast('流转已启动'); loadPipelines();
  } catch (e) { toast(e.message, 'error'); }
}

async function stopPipeline(id) {
  try {
    await api('/pipelines/' + id + '/stop', { method: 'POST' });
    toast('流转已停止'); loadPipelines();
  } catch (e) { toast(e.message, 'error'); }
}

/** 加载设备数据点位 */
async function _loadDevicePoints(deviceId) {
  if (!deviceId) return [];
  try { return await api('/devices/' + deviceId + '/points'); }
  catch (e) { return []; }
}

/** 构建 MQTT 模板选择器 + 连接字段 + 模板特定字段 */
function _mqttFieldsHtml(action) {
  const template = action.template || 'default';
  const isSupaiot = template === 'supaiot';
  const broker = action.broker || 'localhost';
  const port = action.port || 1883;
  const clientId = action.client_id || '';
  const username = action.username || '';
  const password = action.password || '';
  const topic = action.topic || action.topic_prefix || 'highwayview';
  const version = action.version || '1.0';

  const tplSelector = `
    <div class="form-group"><label class="form-label" for="pl-template">消息模板</label>
      <select class="form-select" id="pl-template" onchange="onMqttTemplateChange()">
        <option value="default" ${!isSupaiot ? 'selected' : ''}>通用</option>
        <option value="supaiot" ${isSupaiot ? 'selected' : ''}>物联智控</option>
      </select>
    </div>`;

  const connFields = `
    <div class="form-row" style="display:grid;grid-template-columns:2fr 1fr;gap:12px">
      <div class="form-group"><label class="form-label" for="pl-broker">Broker 服务器地址 <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-broker" name="broker" value="${esc(broker)}" placeholder="192.168.1.100…" autocomplete="off"></div>
      <div class="form-group"><label class="form-label" for="pl-port">端口</label><input class="form-input" id="pl-port" name="port" type="number" value="${port}" autocomplete="off"></div>
    </div>
    <div class="form-group"><label class="form-label" for="pl-client-id">Client ID</label><input class="form-input" id="pl-client-id" name="client_id" value="${esc(clientId)}" placeholder="留空则自动生成…" autocomplete="off"></div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div class="form-group"><label class="form-label" for="pl-username">用户名</label><input class="form-input" id="pl-username" name="username" value="${esc(username)}" placeholder="可选…" autocomplete="username"></div>
      <div class="form-group"><label class="form-label" for="pl-password">密码</label><input class="form-input" id="pl-password" name="password" type="password" value="${esc(password)}" placeholder="可选…" autocomplete="new-password"></div>
    </div>`;

  // 物联智控模板：series/sn 从设备自动获取，不需要手动填
  const defaultFields = `
    <div class="form-group"><label class="form-label" for="pl-topic">主题</label><input class="form-input" id="pl-topic" name="topic" value="${esc(topic)}" placeholder="highwayview/data…"></div>
  `;
  const supaiotFields = `
    <div class="form-group"><label class="form-label" for="pl-version">协议版本</label><input class="form-input" id="pl-version" name="version" value="${esc(version)}"></div>
    <div style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:11px;color:var(--text-2);margin-bottom:12px">
      SERIES 和 SN 从设备实例自动获取（请在「设备」中设置）<br>
      Topic: /edge/{SERIES}/{SN}/{版本}/data — 物联智控实时数据上报
    </div>
  `;

  return tplSelector + connFields +
    `<div id="mqtt-template-fields">${isSupaiot ? supaiotFields : defaultFields}</div>`;
}

/** 构建 kafka 字段 */
function _kafkaFieldsHtml(action) {
  const bootstrap = action.bootstrap_servers || 'localhost:9092';
  const topic = action.topic || 'highwayview';
  const clientId = action.client_id || 'highwayview-pipeline';
  return `
    <div class="form-group"><label class="form-label" for="pl-bootstrap">Bootstrap 服务器 <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-bootstrap" name="bootstrap_servers" value="${esc(bootstrap)}" placeholder="localhost:9092…" autocomplete="off"></div>
    <div class="form-row" style="display:grid;grid-template-columns:2fr 1fr;gap:12px">
      <div class="form-group"><label class="form-label" for="pl-topic">Topic <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-topic" name="topic" value="${esc(topic)}" placeholder="highwayview…"></div>
      <div class="form-group"><label class="form-label" for="pl-client-id">Client ID</label><input class="form-input" id="pl-client-id" name="client_id" value="${esc(clientId)}" autocomplete="off"></div>
    </div>
    <div style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:11px;color:var(--text-2);margin-bottom:12px">
      payload: {device_id, point_name, value, timestamp} (JSON)
    </div>
  `;
}

/** 构建 webhook 字段 */
function _webhookFieldsHtml(action) {
  const url = action.url || '';
  const method = action.method || 'POST';
  const timeout = action.timeout || 10;
  return `
    <div class="form-group"><label class="form-label" for="pl-url">URL <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-url" name="url" type="url" value="${esc(url)}" placeholder="https://example.com/webhook…" autocomplete="off"></div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div class="form-group"><label class="form-label" for="pl-method">HTTP 方法</label>
        <select class="form-select" id="pl-method" name="method">
          <option value="POST" ${method==='POST'?'selected':''}>POST</option>
          <option value="PUT" ${method==='PUT'?'selected':''}>PUT</option>
        </select>
      </div>
      <div class="form-group"><label class="form-label" for="pl-timeout">超时 (秒)</label><input class="form-input" id="pl-timeout" name="timeout" type="number" value="${timeout}" min="1" autocomplete="off"></div>
    </div>
    <div style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:11px;color:var(--text-2);margin-bottom:12px">
      payload: {device_id, point_name, value, timestamp} (JSON Body)
    </div>
  `;
}

/** 构建点位映射表（通用，所有流转类型可用） */
function _pointMappingHtml(points, existingMapping = {}) {
  if (!points.length) {
    return '<div style="padding:12px;background:var(--bg-2);border-radius:var(--radius);font-size:12px;color:var(--text-2);text-align:center;border:1px dashed var(--border)">设备无点位数据或设备未启动（启动设备后会自动发现采集点位）</div>';
  }
  const rows = points.map(pt => {
    const mapped = existingMapping[pt.name] || '';
    return `<tr style="border-top:1px solid var(--border)">
      <td style="padding:4px 8px" class="mono">${esc(pt.name)}</td>
      <td style="padding:4px 8px"><input class="form-input" style="padding:4px 8px;font-size:12px" data-local-name="${esc(pt.name)}" value="${esc(mapped)}" placeholder="${esc(pt.name)}"></td>
    </tr>`;
  }).join('');
  return `
    <div style="max-height:200px;overflow-y:auto;border:1px solid var(--border);border-radius:var(--radius)">
      <table style="width:100%;font-size:12px">
        <thead><tr style="background:var(--bg-2)"><th style="text-align:left;padding:6px 8px">采集点位</th><th style="text-align:left;padding:6px 8px">转发名称</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

/** 构建流转表单 HTML（新建/编辑共用） */
async function _pipelineFormHtml(devices, p = {}) {
  const action = p.action || {};
  const actionType = action.type || 'mqtt';
  const deviceSel = p.source_device_id || '';

  let typeFields = '';
  if (actionType === 'mqtt') typeFields = _mqttFieldsHtml(action);
  else if (actionType === 'kafka') typeFields = _kafkaFieldsHtml(action);
  else if (actionType === 'webhook') typeFields = _webhookFieldsHtml(action);

  return `
    <div class="form-group"><label class="form-label" for="pl-name">名称 <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-name" name="name" value="${esc(p.name || '')}" placeholder="流转名称…" autocomplete="off"></div>
    <div class="form-row" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div class="form-group"><label class="form-label" for="pl-action-type">流转类型</label>
        <select class="form-select" id="pl-action-type" name="action_type" onchange="onActionTypeChange()">
          <option value="mqtt" ${actionType==='mqtt'?'selected':''}>MQTT</option>
          <option value="kafka" ${actionType==='kafka'?'selected':''}>Kafka</option>
          <option value="webhook" ${actionType==='webhook'?'selected':''}>Webhook</option>
        </select>
      </div>
      <div class="form-group"><label class="form-label" for="pl-device">流转设备</label>
        <select class="form-select" id="pl-device" name="device_id" onchange="onDeviceChange()"><option value="">全部设备</option>${devices.map(d => `<option value="${esc(d.id)}" ${d.id === deviceSel ? 'selected' : ''}>${esc(d.name)}</option>`).join('')}</select>
      </div>
    </div>
    <div id="type-specific-fields">${typeFields}</div>
    <div id="mapping-container"></div>
    <label class="alias-check-row" for="pl-use-aliases">
      <input type="checkbox" class="device-checkbox" id="pl-use-aliases" ${action.use_point_aliases ? 'checked' : ''}>
      <span>使用点位别名映射</span>
    </label>
    <div class="alias-check-hint">勾选后，该流转将自动采用各点位在「数据点位」页配置的别名输出，实现"定义一次，处处复用"。</div>
  `;
}

/** 流转类型切换 — 重建字段 */
async function onActionTypeChange() {
  const actionType = document.getElementById('pl-action-type').value;
  const fieldsDiv = document.getElementById('type-specific-fields');
  if (actionType === 'mqtt') {
    fieldsDiv.innerHTML = _mqttFieldsHtml({});
  } else if (actionType === 'kafka') {
    fieldsDiv.innerHTML = _kafkaFieldsHtml({});
  } else if (actionType === 'webhook') {
    fieldsDiv.innerHTML = _webhookFieldsHtml({});
  }
  // 刷新点位映射（所有类型通用）
  await _refreshPointMapping();
}

/** MQTT 模板切换 — 重建模板字段 + 名称默认 */
async function onMqttTemplateChange() {
  const template = document.getElementById('pl-template').value;
  const isSupaiot = template === 'supaiot';

  // 选物联智控模板时，名称默认为"物联智控"（仅当用户未手动修改时）
  const nameInput = document.getElementById('pl-name');
  if (isSupaiot && (!nameInput.value || nameInput.value === '')) {
    nameInput.value = '物联智控';
  }

  // 保留已填的连接字段
  const broker = document.getElementById('pl-broker')?.value || 'localhost';
  const port = document.getElementById('pl-port')?.value || '1883';
  const clientId = document.getElementById('pl-client-id')?.value || '';
  const username = document.getElementById('pl-username')?.value || '';
  const password = document.getElementById('pl-password')?.value || '';

  const fieldsDiv = document.getElementById('mqtt-template-fields');
  if (isSupaiot) {
    // 物联智控：不显示 series/sn（从设备自动获取），只显示版本
    fieldsDiv.innerHTML = `
      <div class="form-group"><label class="form-label" for="pl-version">协议版本</label><input class="form-input" id="pl-version" name="version" value="1.0"></div>
      <div style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:11px;color:var(--text-2);margin-bottom:12px">
        SERIES 和 SN 从设备实例自动获取（请在「设备」中设置）<br>
        Topic: /edge/{SERIES}/{SN}/{版本}/data — 物联智控实时数据上报
      </div>
    `;
  } else {
    fieldsDiv.innerHTML = `
      <div class="form-group"><label class="form-label" for="pl-topic">主题</label><input class="form-input" id="pl-topic" name="topic" value="highwayview" placeholder="highwayview/data…"></div>
    `;
  }
  // 刷新点位映射
  await _refreshPointMapping();
}

/** 刷新点位映射（所有流转类型通用） */
async function _refreshPointMapping() {
  const container = document.getElementById('mapping-container');
  if (!container) return;

  // 保留已填的映射值
  const existing = {};
  document.querySelectorAll('[data-local-name]').forEach(inp => {
    if (inp.value) existing[inp.dataset.localName] = inp.value;
  });

  const deviceId = document.getElementById('pl-device')?.value || '';

  // 始终显示区域标题，让用户知道这个功能存在
  const header = `
    <div style="margin-top:16px;padding-top:12px;border-top:1px solid var(--border)">
      <div style="display:flex;align-items:center;gap:6px;margin-bottom:8px">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color:var(--accent)"><path d="M17 1l4 4-4 4"/><path d="M3 11V9a4 4 0 014-4h14"/><path d="M7 23l-4-4 4-4"/><path d="M21 13v2a4 4 0 01-4 4H3"/></svg>
        <span style="font-size:13px;font-weight:600;color:var(--text-1)">点位映射</span>
        <span style="font-size:11px;color:var(--text-2)">（采集点位名称 → 转发名称，留空则用原名）</span>
      </div>
    </div>`;

  if (!deviceId) {
    container.innerHTML = header +
      '<div style="padding:12px;background:var(--bg-2);border-radius:var(--radius);font-size:12px;color:var(--text-2);text-align:center;border:1px dashed var(--border)">请先选择上方"流转设备"，选择后将自动加载设备的采集点位供映射</div>';
    return;
  }
  const points = await _loadDevicePoints(deviceId);
  container.innerHTML = header + _pointMappingHtml(points, existing);
}

/** 设备切换 — 刷新点位映射 */
async function onDeviceChange() {
  await _refreshPointMapping();
}

/** 从表单收集 action 配置 */
function _collectPipelineAction() {
  const actionType = document.getElementById('pl-action-type').value;
  const action = { type: actionType };

  if (actionType === 'mqtt') {
    action.broker = document.getElementById('pl-broker').value.trim();
    action.port = parseInt(document.getElementById('pl-port').value, 10) || 1883;
    const clientId = document.getElementById('pl-client-id').value.trim();
    const username = document.getElementById('pl-username').value.trim();
    const password = document.getElementById('pl-password').value;
    if (clientId) action.client_id = clientId;
    if (username) action.username = username;
    if (password) action.password = password;
    const template = document.getElementById('pl-template').value;
    action.template = template;
    if (template === 'supaiot') {
      // series/sn 从设备自动获取，不存入 action
      action.version = document.getElementById('pl-version').value.trim() || '1.0';
    } else {
      action.topic = document.getElementById('pl-topic').value.trim() || 'highwayview';
    }
  } else if (actionType === 'kafka') {
    action.bootstrap_servers = document.getElementById('pl-bootstrap').value.trim();
    action.topic = document.getElementById('pl-topic').value.trim() || 'highwayview';
    action.client_id = document.getElementById('pl-client-id').value.trim() || 'highwayview-pipeline';
  } else if (actionType === 'webhook') {
    action.url = document.getElementById('pl-url').value.trim();
    action.method = document.getElementById('pl-method').value;
    action.timeout = parseFloat(document.getElementById('pl-timeout').value) || 10;
  }

  // 点位映射（所有流转类型通用）
  const mapping = {};
  document.querySelectorAll('[data-local-name]').forEach(inp => {
    const localName = inp.dataset.localName;
    const mappedName = inp.value.trim();
    if (mappedName) mapping[localName] = mappedName;
  });
  if (Object.keys(mapping).length) action.point_mapping = mapping;

  // 点位别名映射开关（定义一次，处处复用）
  const useAliasEl = document.getElementById('pl-use-aliases');
  if (useAliasEl && useAliasEl.checked) action.use_point_aliases = true;

  return action;
}

/** 校验 action 必填字段 */
function _validateAction(action) {
  if (action.type === 'mqtt') {
    if (!action.broker) return '请填写 Broker 地址';
  } else if (action.type === 'kafka') {
    if (!action.bootstrap_servers) return '请填写 Kafka Bootstrap 服务器';
  } else if (action.type === 'webhook') {
    if (!action.url) return '请填写 Webhook URL';
  }
  return null;
}

async function showCreatePipeline() {
  const devices = await api('/devices');
  window._pipelineDevices = devices;
  const formHtml = await _pipelineFormHtml(devices);
  openModal('新建流转', formHtml,
    `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="createPipeline()">创建</button>`);
  // 初始化点位映射
  await _refreshPointMapping();
}

/** R5：物联智控流转缺失 series/sn 时，展示模板向导而非裸报错 */
function showConfigWizard(detail) {
  const w = detail.wizard || {};
  const missing = (w.missing || [])
    .map(k => `<li><code>${esc(k)}</code> —— ${esc((w.suggestions || {})[k] || '')}</li>`)
    .join('');
  const example = JSON.stringify({ series: '<设备序列号>', sn: '<设备SN>' }, null, 2);
  const body = `<div class="confirm-body">
    <p>设备 <strong>${esc(w.device_name || '')}</strong> 使用「物联智控」流转模板，需要先在设备管理器中补全以下配置，否则流转会失败：</p>
    <ul class="cfg-wizard-list">${missing}</ul>
    <p class="cfg-wizard-tip">请到「设备 → 编辑」中，把上述字段写入设备配置的 JSON：</p>
    <pre class="config-pre">${esc(example)}</pre>
  </div>`;
  const footer = `<button type="button" class="btn" onclick="closeModal()">知道了</button>`;
  openModal('配置引导：补全设备信息', body, footer, 'md');
}

async function createPipeline() {
  const name = document.getElementById('pl-name').value.trim();
  if (!name) { toast('请填写流转名称', 'error'); return; }
  const action = _collectPipelineAction();
  const err = _validateAction(action);
  if (err) { toast(err, 'error'); return; }
  try {
    await api('/pipelines', { method: 'POST', body: {
      name,
      source_device_id: document.getElementById('pl-device').value || null,
      action,
    }});
    closeModal(); toast('流转创建成功'); loadPipelines();
    track('flow_created', { source_device_id: document.getElementById('pl-device').value || null });
  } catch (e) {
    if (e.status === 400 && e.detail && e.detail.code === 'MISSING_DEVICE_CONFIG') {
      showConfigWizard(e.detail);
    } else {
      toast(e.message, 'error');
    }
  }
}

async function showEditPipeline(id) {
  const [devices, pipeline] = await Promise.all([
    api('/devices'), api('/pipelines'),
  ]);
  window._pipelineDevices = devices;
  const p = pipeline.find(x => x.id === id);
  if (!p) { toast('流转不存在', 'error'); return; }
  const formHtml = await _pipelineFormHtml(devices, p);
  openModal('编辑流转', formHtml,
    `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="updatePipeline('${esc(id)}')">保存</button>`);
  // 初始化点位映射
  await _refreshPointMapping();
}

async function updatePipeline(id) {
  const name = document.getElementById('pl-name').value.trim();
  if (!name) { toast('请填写流转名称', 'error'); return; }
  const action = _collectPipelineAction();
  const err = _validateAction(action);
  if (err) { toast(err, 'error'); return; }
  try {
    await api('/pipelines/' + id, { method: 'PUT', body: {
      name,
      source_device_id: document.getElementById('pl-device').value || null,
      action,
    }});
    closeModal(); toast('流转更新成功'); loadPipelines();
  } catch (e) {
    if (e.status === 400 && e.detail && e.detail.code === 'MISSING_DEVICE_CONFIG') {
      showConfigWizard(e.detail);
    } else {
      toast(e.message, 'error');
    }
  }
}

async function deletePipeline(id) {
  const confirmed = await confirmAction(
    '删除流转',
    '确定要删除此流转吗？',
    '此操作<strong style="color:var(--danger)">不可恢复</strong>。删除后流转配置和运行记录将永久移除。',
    'danger'
  );
  if (!confirmed) return;
  try {
    await api('/pipelines/' + id, { method: 'DELETE' });
    toast('已删除'); loadPipelines();
  } catch (e) {
    toast(e.message, 'error');
  }
}
