/* 数据管道模块 - 简化为点位→MQTT转发配置 */

async function loadPipelines() {
  const data = await api('/pipelines');
  const el = document.getElementById('pipelines-table');
  if (!data.length) { el.innerHTML = '<div class="empty">暂无数据管道</div>'; return; }
  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>源设备</th><th>动作</th><th>Broker</th><th>Topic前缀</th><th>启用</th><th>创建时间</th><th>操作</th>
  </tr></thead><tbody>${data.map(p => `<tr>
    <td><span class="mono">${esc(p.name)}</span></td>
    <td class="mono" style="font-size:11px">${p.source_device_id || '全部'}</td>
    <td><span class="badge badge-protocol">${p.action?.type || '-'}</span></td>
    <td class="mono" style="font-size:11px">${esc(p.action?.broker || '-')}</td>
    <td class="mono" style="font-size:11px">${esc(p.action?.topic_prefix || '-')}</td>
    <td>${p.enabled ? '<span class="badge badge-success">已启用</span>' : '<span class="badge badge-offline">已禁用</span>'}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${fmtDate(p.created_at)}</td>
    <td><button class="btn btn-danger btn-sm" onclick="deletePipeline('${p.id}')">删除</button></td>
  </tr>`).join('')}</tbody></table>`;
}

async function showCreatePipeline() {
  const devices = await api('/devices');
  openModal('新建数据管道', `
    <div class="form-group"><label class="form-label">名称 <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-name" placeholder="转发到MQTT"></div>
    <div class="form-group"><label class="form-label">源设备</label>
      <select class="form-select" id="pl-device"><option value="">全部设备</option>${devices.map(d => `<option value="${d.id}">${esc(d.name)}</option>`).join('')}</select></div>
    <div class="form-group"><label class="form-label">MQTT Broker <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-broker" value="localhost" placeholder="192.168.1.100"></div>
    <div class="form-group"><label class="form-label">MQTT 端口</label><input class="form-input" id="pl-port" type="number" value="1883"></div>
    <div class="form-group"><label class="form-label">Topic 前缀</label><input class="form-input" id="pl-topic-prefix" value="highwayview" placeholder="highwayview"></div>
    <div style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:11px;color:var(--text-2);margin-bottom:12px">
      转发格式: <span class="mono">{topic_prefix}/{device_id}/{point_name}</span><br>
      示例: <span class="mono">highwayview/设备ID/brightness</span>
    </div>
  `, `<button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" onclick="createPipeline()">创建</button>`);
}

async function createPipeline() {
  const name = document.getElementById('pl-name').value.trim();
  if (!name) { toast('请填写管道名称', 'error'); return; }
  try {
    await api('/pipelines', { method: 'POST', body: {
      name,
      source_device_id: document.getElementById('pl-device').value || null,
      action: {
        type: 'forward_mqtt',
        broker: document.getElementById('pl-broker').value,
        port: parseInt(document.getElementById('pl-port').value) || 1883,
        topic_prefix: document.getElementById('pl-topic-prefix').value || 'highwayview',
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
