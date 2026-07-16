/* 工具函数模块 */

const API = '/api/iot';

/** 驱动类型中文名映射（全局共享，仪表盘/设备页通用） */
const PROTOCOL_LABELS = {
  'cms_dianming': '可变信息标志-电明',
  'cms_fenghai': '可变信息标志-丰海',
  'cms_sansi': '可变信息标志-三思',
  'cms_nova': '可变信息标志-诺瓦',
  'cms_xianke': '可变信息标志-显科',
};

/** 将 protocol_type 字符串转为中文名 */
function formatProtocolType(protocol_type) {
  if (!protocol_type) return '未指定';
  return PROTOCOL_LABELS[protocol_type] || protocol_type;
}

/**
 * 统一 API 请求封装
 * @param {string} path - API 路径
 * @param {object} opts - fetch 选项（body 为对象时自动 JSON 序列化）
 * @returns {Promise<any>}
 */
async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) {
    let msg = res.statusText || '请求失败';
    let detail = null;
    try {
      const err = await res.json();
      detail = err;
      msg = err.detail || err.message || msg;
      // 后端可能返回结构化 detail（如配置向导），保留原始对象供上层判断
      if (typeof err.detail === 'object' && err.detail !== null) detail = err.detail;
    } catch {
      // 响应不是 JSON，使用 statusText
    }
    const e = new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
    e.status = res.status;
    e.detail = detail;
    throw e;
  }
  return res.status === 204 ? null : res.json();
}

/**
 * 显示 toast 通知
 * @param {string} msg - 消息内容
 * @param {'success'|'error'|'info'} type - 通知类型
 * @param {{undoLabel?: string, onUndo?: Function, duration?: number}} [opts] - 可选配置
 */
function toast(msg, type = 'success', opts = {}) {
  const { undoLabel = '撤销', onUndo, duration = 3000 } = opts;
  const hasUndo = typeof onUndo === 'function';
  const toastDuration = hasUndo ? Math.max(duration, 10000) : duration;

  // 写入通知历史
  addNotificationItem(msg, type);

  const el = document.createElement('div');
  el.className = 'toast ' + type + (hasUndo ? ' has-undo' : '');

  const body = document.createElement('span');
  body.className = 'toast-body';
  body.textContent = msg;
  el.appendChild(body);

  if (hasUndo) {
    let countdown = Math.ceil(toastDuration / 1000);
    const btn = document.createElement('button');
    btn.className = 'toast-undo';
    btn.textContent = undoLabel + ' (' + countdown + 's)';

    let dismissed = false;

    btn.addEventListener('click', () => {
      dismissed = true;
      onUndo();
      el.style.opacity = '0';
      el.style.transform = 'translateX(100%)';
      el.style.transition = 'all 0.3s ease';
      setTimeout(() => el.remove(), 300);
    });

    const timer = setInterval(() => {
      if (dismissed) { clearInterval(timer); return; }
      countdown--;
      if (countdown <= 0) {
        clearInterval(timer);
        btn.textContent = undoLabel;
        btn.classList.add('undo-countdown');
        // auto-dismiss will handle removal
      } else {
        btn.textContent = undoLabel + ' (' + countdown + 's)';
      }
    }, 1000);

    el.appendChild(btn);
  }

  document.getElementById('toasts').appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transform = 'translateX(100%)';
    el.style.transition = 'all 0.3s ease';
    setTimeout(() => el.remove(), 300);
  }, toastDuration);
}

/**
 * 打开模态框
 * @param {string} title - 标题
 * @param {string} bodyHtml - 内容 HTML
 * @param {string} footerHtml - 底部按钮 HTML
 * @param {'sm'|'md'|'lg'} [size='md'] - 尺寸变体
 */
function openModal(title, bodyHtml, footerHtml, size = 'md') {
  const overlay = document.getElementById('modal');
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-body').innerHTML = bodyHtml;
  document.getElementById('modal-footer').innerHTML = footerHtml;
  overlay.classList.add('show');
  overlay.classList.remove('modal-sm', 'modal-lg');
  if (size === 'sm') overlay.classList.add('modal-sm');
  else if (size === 'lg') overlay.classList.add('modal-lg');
}

/**
 * 自定义确认对话框（替代原生 confirm，匹配工业控制室风格）
 * @param {string} title - 对话框标题
 * @param {string} message - 主要提示文字
 * @param {string} [summary] - 补充说明（影响范围等，支持 HTML）
 * @param {'danger'|'warn'} [level='danger'] - 严重程度
 * @returns {Promise<boolean>} 用户是否确认
 */
function confirmAction(title, message, summary = '', level = 'danger') {
  return new Promise((resolve) => {
    const iconSvg = level === 'danger'
      ? `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 9v4"/><path d="M10.3 4.3l-8 14a1 1 0 0 0 .9 1.5h17.6a1 1 0 0 0 .9-1.5l-8-14a1 1 0 0 0-1.7 0z"/><circle cx="12" cy="17" r="1"/></svg>`
      : `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>`;

    const iconClass = level === 'danger' ? 'danger' : 'warn';
    const confirmBtnClass = level === 'danger' ? 'btn-danger' : 'btn-warn';
    const confirmLabel = level === 'danger' ? '确认删除' : '确认执行';

    const bodyHtml = `<div class="confirm-body">
      <div class="confirm-icon ${iconClass}">${iconSvg}</div>
      <div class="confirm-text">
        <p>${esc(message)}</p>
        ${summary ? '<div class="confirm-summary">' + summary + '</div>' : ''}
      </div>
    </div>`;

    let resolved = false;
    const footerHtml = `<button class="btn" onclick="window._confirmCancel()">取消</button>
      <button class="btn ${confirmBtnClass}" onclick="window._confirmOk()">${confirmLabel}</button>`;

    window._confirmOk = () => { if (!resolved) { resolved = true; resolve(true); closeModal(); } };
    window._confirmCancel = () => { if (!resolved) { resolved = true; resolve(false); closeModal(); } };

    openModal(title, bodyHtml, footerHtml);
    document.getElementById('modal').classList.add('confirm-dialog', 'modal-sm');
  });
}

/** 关闭模态框 */
function closeModal() {
  document.getElementById('modal').classList.remove('show', 'confirm-dialog', 'modal-sm', 'modal-lg');
}

/**
 * HTML 转义，防止 XSS
 * @param {string} s - 原始字符串
 * @returns {string} 转义后的安全字符串
 */
function esc(s) {
  if (s === null || s === undefined) return '';
  const d = document.createElement('div');
  d.textContent = String(s);
  return d.innerHTML;
}

/**
 * 格式化日期为 zh-CN 简短格式
 * @param {string} s - ISO 日期字符串
 * @returns {string} 格式化后的日期
 */
function fmtDate(s) {
  if (!s) return '-';
  const d = new Date(s);
  return d.toLocaleString('zh-CN', {
    month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit'
  });
}

/**
 * 安全格式化数值，避免 toFixed 崩溃
 * @param {any} val - 原始值
 * @param {number} digits - 小数位数
 * @returns {string} 格式化后的字符串
 */
function fmtValue(val, digits = 2) {
  if (val === null || val === undefined) return '-';
  const num = Number(val);
  if (isNaN(num)) return String(val);
  return num.toFixed(digits);
}

/**
 * 显示加载骨架屏
 * @param {string} elementId - 目标元素 ID
 * @param {number} rows - 骨架行数
 */
function showSkeleton(elementId, rows = 5) {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.innerHTML = Array(rows).fill('<div class="skeleton skeleton-row"></div>').join('');
}

// ════════════════════════════════════════════════════════════════════════════
// ════════════════════════════════════════════════════════════════════════════
// 最小行为埋点（R7）
// ════════════════════════════════════════════════════════════════════════════

/** 会话 ID（持久化于 localStorage，用于去重计算周活跃配置操作数 WAO） */
const _SESSION_ID = (() => {
  try {
    let s = localStorage.getItem('hwv-sid');
    if (!s) {
      s = (crypto.randomUUID ? crypto.randomUUID() : 's' + Date.now() + Math.random().toString(16).slice(2));
      localStorage.setItem('hwv-sid', s);
    }
    return s;
  } catch {
    return 'anon';
  }
})();

/**
 * 上报行为事件（不阻塞主流程，失败静默）
 * @param {string} event - 事件名（page_view / mapping_set / flow_created / alert_ack / deep_link 等）
 * @param {object} [payload] - 事件载荷
 */
function track(event, payload = {}) {
  try {
    const body = JSON.stringify({ event, payload, session_id: _SESSION_ID });
    if (navigator.sendBeacon) {
      navigator.sendBeacon(API + '/events', new Blob([body], { type: 'application/json' }));
    } else {
      fetch(API + '/events', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        keepalive: true,
      }).catch(() => {});
    }
  } catch {
    // 埋点失败不影响业务
  }
}

// ════════════════════════════════════════════════════════════════════════════
// ════════════════════════════════════════════════════════════════════════════
// 通知中心
// ════════════════════════════════════════════════════════════════════════════
const _NOTIFS = [];
const _NOTIF_MAX = 20;

function addNotificationItem(msg, type) {
  _NOTIFS.unshift({
    msg,
    type,
    time: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  });
  if (_NOTIFS.length > _NOTIF_MAX) _NOTIFS.length = _NOTIF_MAX;
  updateNotifBadge();
  // 如果面板已打开则实时更新
  if (document.getElementById('notif-panel')?.classList.contains('open')) {
    renderNotifications();
  }
}

function updateNotifBadge() {
  const badge = document.getElementById('notif-badge');
  if (!badge) return;
  const count = _NOTIFS.length;
  badge.textContent = count > 0 ? (count > 99 ? '99+' : count) : '';
}

function toggleNotifications() {
  const panel = document.getElementById('notif-panel');
  const bell = document.querySelector('.notif-bell');
  const open = panel.classList.toggle('open');
  bell.setAttribute('aria-expanded', open);
  if (open) {
    renderNotifications();
    // 点击外部关闭
    setTimeout(() => {
      document.addEventListener('click', _notifClickOutside);
    }, 0);
  }
}

let _notifClickOutside = null;

function renderNotifications() {
  const list = document.getElementById('notif-list');
  if (!_NOTIFS.length) {
    list.innerHTML = '<div class="notif-empty">暂无通知</div>';
    return;
  }
  list.innerHTML = _NOTIFS.map(n => `<div class="notif-item">
    <span class="notif-dot ${n.type}"></span>
    <span>${esc(n.msg)}</span>
    <span class="notif-time">${n.time}</span>
  </div>`).join('');

  _notifClickOutside = (e) => {
    if (!e.target.closest('#notif-wrap')) {
      document.getElementById('notif-panel').classList.remove('open');
      document.querySelector('.notif-bell').setAttribute('aria-expanded', 'false');
      document.removeEventListener('click', _notifClickOutside);
    }
  };
}

function clearNotifications() {
  _NOTIFS.length = 0;
  updateNotifBadge();
  document.getElementById('notif-list').innerHTML = '<div class="notif-empty">暂无通知</div>';
}

// ════════════════════════════════════════════════════════════════════════════
// 主题切换
// ════════════════════════════════════════════════════════════════════════════
function toggleTheme() {
  const current = document.documentElement.getAttribute('data-theme');
  const next = current === 'light' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', next);
  try { localStorage.setItem('hwv-theme', next); } catch {}
}

function initTheme() {
  const saved = (() => { try { return localStorage.getItem('hwv-theme'); } catch { return null; } })();
  if (saved) {
    document.documentElement.setAttribute('data-theme', saved);
  }
}

// 日志渲染函数
// ════════════════════════════════════════════════════════════════════════════

/** 渲染设备日志表 */
function renderDeviceLogs(elementId, logs, deviceMap = {}) {
  const el = document.getElementById(elementId);
  if (!el) return;

  if (!logs || !logs.length) {
    el.innerHTML = '<div class="empty">暂无设备日志</div>';
    return;
  }

  el.innerHTML = `<table><thead><tr>
    <th>时间</th><th>设备</th><th>等级</th><th>事件</th><th>方向</th><th>内容</th>
  </tr></thead><tbody>${logs.map(l => {
    const levelClass = l.level === 'error' ? 'error' : l.level === 'warning' ? 'offline' : 'success';
    const eventClass = l.event_type === 'error' ? 'error' : l.event_type === 'connect' ? 'online' : 'offline';
    const devName = deviceMap[l.device_id] || (l.device_id || '').slice(0, 8);
    return `<tr>
    <td class="mono cell-sm cell-muted">${fmtDate(l.created_at)}</td>
    <td class="mono cell-sm">${esc(devName)}</td>
    <td class="col-center"><span class="badge badge-${levelClass}">${esc(l.level || 'info')}</span></td>
    <td class="col-center"><span class="badge badge-${eventClass}">${esc(l.event_type || '-')}</span></td>
    <td class="mono cell-sm">${esc(l.direction || '-')}</td>
    <td class="mono cell-sm cell-ellipsis">${esc(l.payload || '')}</td>
  </tr>`;
  }).join('')}</tbody></table>`;
}

/** 渲染流转日志表 */
function renderPipelineLogs(elementId, logs) {
  const el = document.getElementById(elementId);
  if (!el) return;

  if (!logs || !logs.length) {
    el.innerHTML = '<div class="empty">暂无流转日志</div>';
    return;
  }

  el.innerHTML = `<table><thead><tr>
    <th>时间</th><th>流转</th><th>设备</th><th>状态</th><th>错误</th>
  </tr></thead><tbody>${logs.map(l => `<tr>
    <td class="mono cell-sm cell-muted">${fmtDate(l.created_at)}</td>
    <td class="mono cell-sm">${esc((l.pipeline_id || '-').slice(0, 8))}</td>
    <td class="mono cell-sm">${l.device_id ? esc(l.device_id.slice(0, 8)) : '-'}</td>
    <td class="col-center"><span class="badge badge-${l.status === 'success' ? 'success' : 'failed'}">${esc(l.status || '-')}</span></td>
    <td class="mono cell-sm cell-ellipsis cell-danger">${esc(l.error_msg || '')}</td>
  </tr>`).join('')}</tbody></table>`;
}
