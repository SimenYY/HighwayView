/* 规则管理模块 */

async function loadRules() {
  const data = await api('/rules');
  const el = document.getElementById('rules-table');
  if (!data.length) { el.innerHTML = '<div class="empty">暂无规则</div>'; return; }
  el.innerHTML = `<table><thead><tr>
    <th>名称</th><th>条件</th><th>动作</th><th>启用</th><th>创建时间</th><th>操作</th>
  </tr></thead><tbody>${data.map(r => `<tr>
    <td><span class="mono">${esc(r.name)}</span></td>
    <td><span class="mono" style="font-size:11px">${esc(r.condition)}</span></td>
    <td><span class="mono" style="font-size:11px">${esc(r.action)}</span></td>
    <td>${r.enabled ? '<span class="badge badge-success">已启用</span>' : '<span class="badge badge-offline">已禁用</span>'}</td>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${fmtDate(r.created_at)}</td>
    <td><button class="btn btn-danger btn-sm" onclick="deleteRule('${r.id}')">删除</button></td>
  </tr>`).join('')}</tbody></table>`;
}

async function showCreateRule() {
  const devices = await api('/devices');
  openModal('新建规则', `
    <div class="form-group"><label class="form-label">名称</label><input class="form-input" id="rule-name"></div>
    <div class="form-group"><label class="form-label">条件</label><input class="form-input" id="rule-condition" placeholder="value > 80"></div>
    <div class="form-group"><label class="form-label">动作</label><input class="form-input" id="rule-action" placeholder="log('warning')"></div>
  `, `<button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" onclick="createRule()">创建</button>`);
}

async function createRule() {
  try {
    await api('/rules', { method: 'POST', body: {
      name: document.getElementById('rule-name').value,
      condition: document.getElementById('rule-condition').value,
      action: document.getElementById('rule-action').value,
    }});
    closeModal(); toast('规则创建成功'); loadRules();
  } catch (e) { toast(e.message, 'error'); }
}

async function deleteRule(id) {
  if (!confirm('确定要删除此规则吗？')) return;
  await api('/rules/' + id, { method: 'DELETE' });
  toast('已删除'); loadRules();
}
