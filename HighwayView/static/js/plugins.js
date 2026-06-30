/* 插件管理模块 */

const PLUGIN_API = '/api/plugins';

// 加载插件列表
async function loadPlugins() {
  try {
    const res = await fetch(PLUGIN_API + '/');
    if (!res.ok) throw new Error('Failed to load plugins');
    const data = await res.json();
    const plugins = data.plugins || [];

    // 更新统计
    document.getElementById('stat-plugins-total').textContent = plugins.length;
    document.getElementById('stat-plugins-enabled').textContent = plugins.filter(p => p.enabled).length;

    // 渲染插件列表
    renderPlugins(plugins);
  } catch (err) {
    console.error('Load plugins error:', err);
    toast('加载插件列表失败', 'error');
  }
}

// 渲染插件列表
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
            <button class="btn btn-sm" onclick="reloadPlugin('${esc(p.name)}')">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="23 4 23 10 17 10"/>
                <path d="M20.49 15a9 9 0 11-2.12-9.36L23 10"/>
              </svg>
              重新加载
            </button>
            <button class="btn btn-danger btn-sm" onclick="deletePlugin('${esc(p.name)}')">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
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

// 处理文件选择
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

// 上传插件
async function uploadPlugin(file) {
  try {
    const formData = new FormData();
    formData.append('file', file);

    const res = await fetch(PLUGIN_API + '/upload', {
      method: 'POST',
      body: formData,
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Upload failed');
    }

    const data = await res.json();
    toast(`插件 ${data.metadata?.name || file.name} 上传成功`, 'success');
    loadPlugins();
  } catch (err) {
    console.error('Upload plugin error:', err);
    toast('上传插件失败: ' + err.message, 'error');
  }
}

// 重新加载插件
async function reloadPlugin(pluginName) {
  try {
    const res = await fetch(`${PLUGIN_API}/${pluginName}/reload`, {
      method: 'POST',
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Reload failed');
    }

    toast(`插件 ${pluginName} 重新加载成功`, 'success');
    loadPlugins();
  } catch (err) {
    console.error('Reload plugin error:', err);
    toast('重新加载插件失败: ' + err.message, 'error');
  }
}

// 删除插件
async function deletePlugin(pluginName) {
  if (!confirm(`确定要删除插件 "${pluginName}" 吗？`)) {
    return;
  }

  try {
    const res = await fetch(`${PLUGIN_API}/${pluginName}`, {
      method: 'DELETE',
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Delete failed');
    }

    toast(`插件 ${pluginName} 删除成功`, 'success');
    loadPlugins();
  } catch (err) {
    console.error('Delete plugin error:', err);
    toast('删除插件失败: ' + err.message, 'error');
  }
}

// 拖拽上传支持
const uploadZone = document.getElementById('upload-zone');
const fileInput = document.getElementById('plugin-file-input');

if (uploadZone) {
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
    if (file) {
      uploadPlugin(file);
    }
  });

  uploadZone.addEventListener('click', (e) => {
    if (e.target === uploadZone || e.target.closest('.upload-text')) {
      fileInput.click();
    }
  });
}
