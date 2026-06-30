/* 模板管理模块 */

async function loadTemplates() {
  const data = await api('/templates');
  const el = document.getElementById('templates-table');
  if (!data.length) { el.innerHTML = '<div class="empty">暂无模板</div>'; return; }
  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>协议</th><th>描述</th><th>启用</th><th>创建时间</th><th>操作</th>
  </tr></thead><tbody>${data.map(t => `<tr>
    <td><span class="mono">${esc(t.name)}</span></td>
    <td><span class="badge badge-protocol">${t.protocol.toUpperCase()}</span></td>
    <td>${esc(t.description || '-')}</td>
    <td>${t.enabled ? '<span class="badge badge-success">已启用</span>' : '<span class="badge badge-offline">已禁用</span>'}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${fmtDate(t.created_at)}</td>
    <td><button class="btn btn-danger btn-sm" onclick="deleteTemplate('${t.id}')">删除</button></td>
  </tr>`).join('')}</tbody></table>`;
}

function showCreateTemplate() {
  openModal('新建模板', `
    <div class="form-group">
      <label class="form-label">名称 <span style="color:var(--danger)">*</span></label>
      <input class="form-input" id="tpl-name" placeholder="输入模板名称">
    </div>
    <div class="form-group">
      <label class="form-label">协议 <span style="color:var(--danger)">*</span></label>
      <select class="form-select" id="tpl-protocol" onchange="updateProtocolHint()">
        <optgroup label="通用协议">
          <option value="mqtt">MQTT</option>
          <option value="modbus_tcp">Modbus TCP</option>
          <option value="tcp">TCP</option>
          <option value="udp">UDP</option>
          <option value="http">HTTP</option>
          <option value="websocket">WebSocket</option>
          <option value="opcua">OPC-UA</option>
        </optgroup>
        <optgroup label="Highway SDK 厂商协议 (VMS)">
          <option value="vms_dianming">VMS - 点明</option>
          <option value="vms_fenghai">VMS - 丰海</option>
          <option value="vms_sanxi">VMS - 三思</option>
          <option value="vms_nova">VMS - 诺瓦</option>
          <option value="vms_xianke">VMS - 显科</option>
          <option value="vms_jinxiao">VMS - 金晓</option>
        </optgroup>
      </select>
    </div>
    <div class="form-group" id="protocol-hint-group">
      <label class="form-label">协议信息</label>
      <div id="protocol-hint" style="padding:10px;background:var(--bg-2);border-radius:var(--radius);font-size:11px;color:var(--text-1);font-family:var(--mono);border:1px solid var(--border)"></div>
    </div>
    <div class="form-group"><label class="form-label">描述</label><textarea class="form-textarea" id="tpl-desc" placeholder="可选，输入模板描述"></textarea></div>
    <div class="form-group"><label class="form-label">配置模式 (JSON)</label><textarea class="form-textarea" id="tpl-config" placeholder='{"host":"string","port":"int"}'>{}</textarea></div>
  `, `<button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" onclick="createTemplate()">创建</button>`);
  updateProtocolHint();
}

function updateProtocolHint() {
  const protocol = document.getElementById('tpl-protocol').value;
  const hintGroup = document.getElementById('protocol-hint-group');
  const hint = document.getElementById('protocol-hint');
  
  const hints = {
    'vms_dianming': '点明VMS协议<br>Config: {"host": "IP", "port": 端口, "auto_reconnect": true}<br>Tags: brightness, mode, text, duration, screen_in_mode...',
    'vms_fenghai': '丰海VMS协议<br>Config: {"host": "IP", "port": 端口, "auto_reconnect": true}<br>Tags: brightness, text, play_list...',
    'vms_sanxi': '三思VMS协议<br>Config: {"host": "IP", "port": 端口, "auto_reconnect": true}<br>Tags: brightness, text, play_list...',
    'vms_nova': '诺瓦VMS协议<br>Config: {"host": "IP", "port": 端口, "auto_reconnect": true}<br>Tags: brightness, text, play_list...',
    'vms_xianke': '显科VMS协议<br>Config: {"host": "IP", "port": 端口, "auto_reconnect": true}<br>Tags: brightness, text, play_list...',
    'vms_jinxiao': '金晓VMS协议<br>Config: {"host": "IP", "port": 端口, "auto_reconnect": true}<br>Tags: brightness, text, play_list...',
    'mqtt': 'MQTT协议<br>Config: {"host": "broker地址", "port": 1883, "topic": "主题"}',
    'modbus_tcp': 'Modbus TCP协议<br>Config: {"host": "IP", "port": 502, "unit_id": 1}',
    'tcp': 'TCP协议<br>Config: {"host": "IP", "port": 端口}',
    'udp': 'UDP协议<br>Config: {"host": "IP", "port": 端口}',
    'http': 'HTTP协议<br>Config: {"base_url": "http://...", "method": "GET/POST"}',
    'websocket': 'WebSocket协议<br>Config: {"url": "ws://..."}',
    'opcua': 'OPC-UA协议<br>Config: {"endpoint": "opc.tcp://..."}'
  };
  
  if (hints[protocol]) {
    hint.innerHTML = hints[protocol];
    hintGroup.style.display = 'block';
  } else {
    hintGroup.style.display = 'none';
  }
}

async function createTemplate() {
  const name = document.getElementById('tpl-name').value.trim();
  const protocol = document.getElementById('tpl-protocol').value;
  const description = document.getElementById('tpl-desc').value.trim();
  const configText = document.getElementById('tpl-config').value.trim();

  // Validate required fields
  if (!name) {
    toast('请填写模板名称', 'error');
    document.getElementById('tpl-name').focus();
    return;
  }

  // Parse config schema
  let configSchema = {};
  if (configText) {
    try {
      configSchema = JSON.parse(configText);
    } catch (e) {
      toast('配置模式 JSON 格式错误: ' + e.message, 'error');
      document.getElementById('tpl-config').focus();
      return;
    }
  }

  try {
    await api('/templates', { method: 'POST', body: {
      name,
      protocol,
      description,
      config_schema: configSchema,
    }});
    closeModal();
    toast('模板创建成功');
    loadTemplates();
  } catch (e) {
    // Parse backend error message
    let errMsg = e.message;
    try {
      const errData = JSON.parse(errMsg);
      if (errData.detail && Array.isArray(errData.detail)) {
        errMsg = errData.detail.map(d => d.msg || d.message).join(', ');
      }
    } catch (_) {}
    toast('创建失败: ' + errMsg, 'error');
  }
}

async function deleteTemplate(id) {
  if (!confirm('确定要删除此模板吗？')) return;
  await api('/templates/' + id, { method: 'DELETE' });
  toast('已删除'); loadTemplates();
}
