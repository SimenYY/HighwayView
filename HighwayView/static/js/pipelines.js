/* 数据管道模块 */

async function loadPipelines() {
  const data = await api('/pipelines');
  const el = document.getElementById('pipelines-table');
  if (!data.length) { el.innerHTML = '<div class="empty">暂无数据管道</div>'; return; }
  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>源设备</th><th>过滤条件</th><th>动作</th><th>启用</th><th>创建时间</th><th>操作</th>
  </tr></thead><tbody>${data.map(p => `<tr>
    <td><span class="mono">${esc(p.name)}</span></td>
    <td class="mono" style="font-size:11px">${p.source_device_id || '全部'}</td>
    <td class="mono" style="font-size:11px">${esc(p.filter_expr || '-')}</td>
    <td><span class="badge badge-protocol">${p.action?.type || '-'}</span></td>
    <td>${p.enabled ? '<span class="badge badge-success">已启用</span>' : '<span class="badge badge-offline">已禁用</span>'}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${fmtDate(p.created_at)}</td>
    <td><button class="btn btn-danger btn-sm" onclick="deletePipeline('${p.id}')">删除</button></td>
  </tr>`).join('')}</tbody></table>`;
}

async function showCreatePipeline() {
  const devices = await api('/devices');
  openModal('新建数据管道', `
    <div class="form-group"><label class="form-label">名称</label><input class="form-input" id="pl-name"></div>
    <div class="form-group"><label class="form-label">源设备</label>
      <select class="form-select" id="pl-device"><option value="">全部设备</option>${devices.map(d => `<option value="${d.id}">${esc(d.name)}</option>`).join('')}</select></div>
    <div class="form-group"><label class="form-label">过滤表达式</label><input class="form-input" id="pl-filter" placeholder="value > 80 and point_name == 'temp'"></div>
    <div class="form-group"><label class="form-label">转换表达式</label><input class="form-input" id="pl-transform" placeholder="value * 1.8 + 32"></div>
    <div class="form-group"><label class="form-label">动作类型</label>
      <select class="form-select" id="pl-action-type">
        <option value="forward_mqtt">转发 MQTT</option>
        <option value="forward_kafka">转发 Kafka</option>
        <option value="webhook">Webhook</option>
        <option value="store_db">存储数据库</option>
      </select></div>
    <div class="form-group"><label class="form-label">动作配置 (JSON)</label><textarea class="form-textarea" id="pl-action-config" placeholder='{"topic":"sensors/data","host":"localhost"}'>{}</textarea></div>
  `, `<button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" onclick="createPipeline()">创建</button>`);
}

async function createPipeline() {
  try {
    await api('/pipelines', { method: 'POST', body: {
      name: document.getElementById('pl-name').value,
      source_device_id: document.getElementById('pl-device').value || null,
      filter_expr: document.getElementById('pl-filter').value || null,
      transform_expr: document.getElementById('pl-transform').value || null,
      action: {
        type: document.getElementById('pl-action-type').value,
        config: JSON.parse(document.getElementById('pl-action-config').value || '{}'),
      },
    }});
    closeModal(); toast('数据管道创建成功'); loadPipelines();
  } catch (e) { toast(e.message, 'error'); }
}

async function deletePipeline(id) {
  if (!confirm('确定要删除此数据管道吗？')) return;
  await api('/pipelines/' + id, { method: 'DELETE' });
  toast('已删除'); loadPipelines();
}
