/* 数据管道模块 - 点位→MQTT转发配置 */

async function loadPipelines() {
  const el = document.getElementById('pipelines-table');
  if (!el) return;
  showSkeleton('pipelines-table', 3);

  let data;
  try {
    data = await api('/pipelines');
  } catch (e) {
    el.innerHTML = '<div class="empty">加载数据管道失败</div>';
    toast(e.message, 'error');
    return;
  }

  if (!data.length) {
    el.innerHTML = '<div class="empty">暂无数据管道</div>';
    return;
  }

  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>流转设备</th><th>Broker</th><th>主题</th><th>状态</th><th>创建时间</th><th>操作</th>
  </tr></thead><tbody>${data.map(p => {
    const deviceName = p.source_device_id || '全部设备';
    const topic = p.action?.topic || p.action?.topic_prefix || '-';
    return `<tr>
    <td><span class="mono">${esc(p.name)}</span></td>
    <td class="mono cell-sm">${esc(deviceName)}</td>
    <td class="mono cell-sm">${esc(p.action?.broker || '-')}</td>
    <td class="mono cell-sm">${esc(topic)}</td>
    <td>${p.enabled ? '<span class="badge badge-success">运行中</span>' : '<span class="badge badge-offline">已停止</span>'}</td>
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
    toast('管道已启动'); loadPipelines();
  } catch (e) { toast(e.message, 'error'); }
}

async function stopPipeline(id) {
  try {
    await api('/pipelines/' + id + '/stop', { method: 'POST' });
    toast('管道已停止'); loadPipelines();
  } catch (e) { toast(e.message, 'error'); }
}

/** 构建管道表单 HTML（新建/编辑共用） */
function _pipelineFormHtml(devices, p = {}) {
  const deviceSel = p.source_device_id || '';
  const broker = p.action?.broker || 'localhost';
  const port = p.action?.port || 1883;
  const topic = p.action?.topic || p.action?.topic_prefix || 'highwayview';
  return `
    <div class="form-group"><label class="form-label">名称 <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-name" value="${esc(p.name || '')}" placeholder="转发到MQTT"></div>
    <div class="form-group"><label class="form-label">流转设备</label>
      <select class="form-select" id="pl-device"><option value="">全部设备</option>${devices.map(d => `<option value="${esc(d.id)}" ${d.id === deviceSel ? 'selected' : ''}>${esc(d.name)}</option>`).join('')}</select></div>
    <div class="form-group"><label class="form-label">MQTT Broker <span style="color:var(--danger)">*</span></label><input class="form-input" id="pl-broker" value="${esc(broker)}" placeholder="192.168.1.100"></div>
    <div class="form-group"><label class="form-label">MQTT 端口</label><input class="form-input" id="pl-port" type="number" value="${port}"></div>
    <div class="form-group"><label class="form-label">主题</label><input class="form-input" id="pl-topic" value="${esc(topic)}" placeholder="highwayview/data"></div>
    <div style="padding:8px;background:var(--bg-2);border-radius:var(--radius);font-size:11px;color:var(--text-2);margin-bottom:12px">
      数据将发布到填写的主题，payload 含 device_id / point_name / value / timestamp
    </div>
  `;
}

/** 从表单收集 action 配置 */
function _collectPipelineAction() {
  return {
    type: 'forward_mqtt',
    broker: document.getElementById('pl-broker').value,
    port: parseInt(document.getElementById('pl-port').value) || 1883,
    topic: document.getElementById('pl-topic').value || 'highwayview',
  };
}

async function showCreatePipeline() {
  const devices = await api('/devices');
  openModal('新建数据管道', _pipelineFormHtml(devices),
    `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="createPipeline()">创建</button>`);
}

async function createPipeline() {
  const name = document.getElementById('pl-name').value.trim();
  if (!name) { toast('请填写管道名称', 'error'); return; }
  try {
    await api('/pipelines', { method: 'POST', body: {
      name,
      source_device_id: document.getElementById('pl-device').value || null,
      action: _collectPipelineAction(),
    }});
    closeModal(); toast('数据管道创建成功'); loadPipelines();
  } catch (e) { toast(e.message, 'error'); }
}

async function showEditPipeline(id) {
  const [devices, pipeline] = await Promise.all([
    api('/devices'), api('/pipelines'),
  ]);
  const p = pipeline.find(x => x.id === id);
  if (!p) { toast('管道不存在', 'error'); return; }
  openModal('编辑数据管道', _pipelineFormHtml(devices, p),
    `<button type="button" class="btn" onclick="closeModal()">取消</button><button type="button" class="btn btn-primary" onclick="updatePipeline('${esc(id)}')">保存</button>`);
}

async function updatePipeline(id) {
  const name = document.getElementById('pl-name').value.trim();
  if (!name) { toast('请填写管道名称', 'error'); return; }
  try {
    await api('/pipelines/' + id, { method: 'PUT', body: {
      name,
      source_device_id: document.getElementById('pl-device').value || null,
      action: _collectPipelineAction(),
    }});
    closeModal(); toast('数据管道更新成功'); loadPipelines();
  } catch (e) { toast(e.message, 'error'); }
}

async function deletePipeline(id) {
  const confirmed = await confirmAction(
    '删除数据管道',
    '确定要删除此数据管道吗？',
    '此操作<strong style="color:var(--danger)">不可恢复</strong>。删除后管道配置和运行记录将永久移除。',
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
