/* 工具函数模块 */

const API = '/api/iot';

async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) {
    const err = await res.text();
    const e = new Error(err);
    e.status = res.status;
    throw e;
  }
  return res.status === 204 ? null : res.json();
}

function toast(msg, type = 'success') {
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  el.textContent = msg;
  document.getElementById('toasts').appendChild(el);
  setTimeout(() => {
    el.style.animation = 'slideIn 0.3s ease-out reverse';
    setTimeout(() => el.remove(), 300);
  }, 3000);
}

function openModal(title, bodyHtml, footerHtml) {
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-body').innerHTML = bodyHtml;
  document.getElementById('modal-footer').innerHTML = footerHtml;
  document.getElementById('modal').classList.add('show');
}
function closeModal() {
  document.getElementById('modal').classList.remove('show');
}

function esc(s) {
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}

function fmtDate(s) {
  if (!s) return '-';
  const d = new Date(s);
  return d.toLocaleString('zh-CN', {
    month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit'
  });
}

// 渲染设备日志 - 含等级列
function renderDeviceLogs(elementId, logs) {
  const el = document.getElementById(elementId);
  if (!el) return;

  if (!logs.length) {
    el.innerHTML = '<div class="empty">暂无设备日志</div>';
    return;
  }

  el.innerHTML = `<table><thead><tr>
    <th>时间</th><th>设备</th><th>等级</th><th>事件</th><th>方向</th><th>内容</th>
  </tr></thead><tbody>${logs.map(l => {
    const levelClass = l.level === 'error' ? 'error' : l.level === 'warning' ? 'offline' : 'success';
    return `<tr>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${fmtDate(l.created_at)}</td>
    <td class="mono" style="font-size:11px">${l.device_id.slice(0,8)}</td>
    <td><span class="badge badge-${levelClass}">${esc(l.level || 'info')}</span></td>
    <td><span class="badge badge-${l.event_type === 'error' ? 'error' : l.event_type === 'connect' ? 'online' : 'offline'}">${l.event_type}</span></td>
    <td class="mono" style="font-size:11px">${l.direction}</td>
    <td class="mono" style="font-size:11px;max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(l.payload || '')}</td>
  </tr>`;
  }).join('')}</tbody></table>`;
}

// 渲染管道日志
function renderPipelineLogs(elementId, logs) {
  const el = document.getElementById(elementId);
  if (!el) return;

  if (!logs.length) {
    el.innerHTML = '<div class="empty">暂无管道日志</div>';
    return;
  }

  el.innerHTML = `<table><thead><tr>
    <th>时间</th><th>管道</th><th>设备</th><th>状态</th><th>错误</th>
  </tr></thead><tbody>${logs.map(l => `<tr>
    <td class="mono" style="font-size:11px;color:var(--text-2)">${fmtDate(l.created_at)}</td>
    <td class="mono" style="font-size:11px">${(l.pipeline_id || '-').slice(0,8)}</td>
    <td class="mono" style="font-size:11px">${l.device_id ? l.device_id.slice(0,8) : '-'}</td>
    <td><span class="badge badge-${l.status === 'success' ? 'success' : 'failed'}">${l.status}</span></td>
    <td class="mono" style="font-size:11px;color:var(--danger);max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(l.error_msg || '')}</td>
  </tr>`).join('')}</tbody></table>`;
}
