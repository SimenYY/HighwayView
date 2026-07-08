/* 插件管理模块 */

const PLUGIN_API = '/api/plugins';

/**
 * 插件 API 请求封装（独立于 iot api，路径前缀不同）
 * @param {string} path - API 路径
 * @param {object} opts - fetch 选项
 * @returns {Promise<any>}
 */
async function pluginApi(path, opts = {}) {
  const res = await fetch(PLUGIN_API + path, opts);
  if (!res.ok) {
    let msg = '请求失败';
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch { /* 非 JSON 响应 */ }
    throw new Error(msg);
  }
  return res.json();
}

/** 加载插件列表 */
async function loadPlugins() {
  const container = document.getElementById('plugins-container');
  if (container) {
    container.innerHTML = '<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>';
  }
  try {
    const data = await pluginApi('/');
    const plugins = data.plugins || [];

    document.getElementById('stat-plugins-total').textContent = plugins.length;
    document.getElementById('stat-plugins-enabled').textContent = plugins.filter(p => p.enabled).length;

    renderPlugins(plugins);
  } catch (err) {
    console.error('Load plugins error:', err);
    toast('加载插件列表失败: ' + err.message, 'error');
    if (container) container.innerHTML = '<div class="empty">加载插件列表失败</div>';
  }
}

/** 渲染插件列表 */
function renderPlugins(plugins) {
  const container = document.getElementById('plugins-container');

  if (!plugins || plugins.length === 0) {
    container.innerHTML = '<div class="empty">暂无已安装插件</div>';
    return;
  }

  container.innerHTML = `
    <div class="plugin-grid">
      ${plugins.map(p => `
        <div class="plugin-card">
          <div class="plugin-header">
            <div class="plugin-info">
              <div class="plugin-name">${esc(p.name)}</div>
              <div class="plugin-version">v${esc(p.version)}</div>
            </div>
            <div class="plugin-status ${p.enabled ? 'enabled' : 'disabled'}">
              ${p.enabled ? '已启用' : '已禁用'}
            </div>
          </div>
          <div class="plugin-meta">
            <div class="plugin-meta-item">
              <span class="plugin-meta-label">协议类型:</span>
              <span class="plugin-meta-value">${esc(p.protocol_type)}</span>
            </div>
            <div class="plugin-meta-item">
              <span class="plugin-meta-label">驱动类:</span>
              <span class="plugin-meta-value">${esc(p.driver_class)}</span>
            </div>
            ${p.author ? `
            <div class="plugin-meta-item">
              <span class="plugin-meta-label">作者:</span>
              <span class="plugin-meta-value">${esc(p.author)}</span>
            </div>
            ` : ''}
            ${p.description ? `
            <div class="plugin-meta-item">
              <span class="plugin-meta-label">描述:</span>
              <span class="plugin-meta-value">${esc(p.description)}</span>
            </div>
            ` : ''}
            <div class="plugin-meta-item">
              <span class="plugin-meta-label">加载时间:</span>
              <span class="plugin-meta-value">${fmtDate(p.loaded_at)}</span>
            </div>
          </div>
          <div class="plugin-actions">
            <button type="button" class="btn btn-sm" onclick="reloadPlugin('${esc(p.name)}')">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                <polyline points="23 4 23 10 17 10"/>
                <path d="M20.49 15a9 9 0 11-2.12-9.36L23 10"/>
              </svg>
              重新加载
            </button>
            <button type="button" class="btn btn-danger btn-sm" onclick="deletePlugin('${esc(p.name)}')">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                <polyline points="3 6 5 6 21 6"/>
                <path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2"/>
              </svg>
              删除
            </button>
          </div>
        </div>
      `).join('')}
    </div>
  `;
}

/** 处理文件选择 */
async function handleFileSelect(event) {
  const file = event.target.files[0];
  if (!file) return;

  if (!file.name.endsWith('.py') && !file.name.endsWith('.zip')) {
    toast('只支持 .py 和 .zip 格式', 'error');
    return;
  }

  await uploadPlugin(file);
  event.target.value = '';
}

/** 上传插件 */
async function uploadPlugin(file) {
  try {
    const formData = new FormData();
    formData.append('file', file);

    const data = await pluginApi('/upload', {
      method: 'POST',
      body: formData,
    });

    toast(`插件 ${data.metadata?.name || file.name} 上传成功`, 'success');
    loadPlugins();
  } catch (err) {
    console.error('Upload plugin error:', err);
    toast('上传插件失败: ' + err.message, 'error');
  }
}

/** 重新加载插件 */
async function reloadPlugin(pluginName) {
  try {
    await pluginApi(`/${encodeURIComponent(pluginName)}/reload`, { method: 'POST' });
    toast(`插件 ${pluginName} 重新加载成功`, 'success');
    loadPlugins();
  } catch (err) {
    console.error('Reload plugin error:', err);
    toast('重新加载插件失败: ' + err.message, 'error');
  }
}

/** 删除插件 */
async function deletePlugin(pluginName) {
  const confirmed = await confirmAction(
    '删除插件',
    `确定要删除插件 "${pluginName}" 吗？`,
    '此操作<strong style="color:var(--danger)">不可恢复</strong>。插件相关的配置和依赖将被移除。',
    'danger'
  );
  if (!confirmed) return;
  try {
    await pluginApi(`/${encodeURIComponent(pluginName)}`, { method: 'DELETE' });
    toast(`插件 ${pluginName} 删除成功`, 'success');
    loadPlugins();
  } catch (err) {
    console.error('Delete plugin error:', err);
    toast('删除插件失败: ' + err.message, 'error');
  }
}

// 拖拽上传支持 —— 延迟绑定，确保 DOM 就绪
function initUploadZone() {
  const uploadZone = document.getElementById('upload-zone');
  const fileInput = document.getElementById('plugin-file-input');
  if (!uploadZone || !fileInput) return;

  uploadZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    uploadZone.classList.add('dragover');
  });

  uploadZone.addEventListener('dragleave', () => {
    uploadZone.classList.remove('dragover');
  });

  uploadZone.addEventListener('drop', (e) => {
    e.preventDefault();
    uploadZone.classList.remove('dragover');
    const file = e.dataTransfer.files[0];
    if (file) uploadPlugin(file);
  });

  uploadZone.addEventListener('click', (e) => {
    if (e.target === uploadZone || e.target.closest('.upload-text')) {
      fileInput.click();
    }
  });
}

// DOM 就绪后初始化拖拽区
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initUploadZone);
} else {
  initUploadZone();
}
