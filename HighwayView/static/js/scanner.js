/**
 * 设备自动发现（IP 扫描）模块。
 *
 * 流程:
 * 1. openScannerModal() 弹出扫描表单（网段 + 端口 + 高级配置）
 * 2. startScan() 调用 POST /devices/scan 启动后台扫描，立即返回 task_id
 * 3. pollScanResult(task_id) 每 1s 轮询 GET /devices/scan/{task_id} 更新进度
 * 4. 扫描完成展示结果表（IP/端口/厂商/亮度/复选框）
 * 5. importSelected() 调用 POST /devices/scan/{task_id}/import 勾选导入
 *
 * 依赖全局函数: api(), openModal(), closeModal(), toast(), esc(), formatProtocolType()
 */

let _scanTaskId = null;
let _scanPollTimer = null;
let _scanResults = [];

/** 打开扫描 Modal */
function openScannerModal() {
  _scanTaskId = null;
  _scanResults = [];
  if (_scanPollTimer) { clearInterval(_scanPollTimer); _scanPollTimer = null; }

  openModal('设备自动发现', `
    <style>
      .scan-progress { margin: 16px 0; }
      .scan-progress-bar {
        height: 6px; background: var(--bg-3); border-radius: 3px;
        overflow: hidden; border: 1px solid var(--border);
      }
      .scan-progress-fill {
        height: 100%; background: var(--accent);
        transition: width 0.3s ease; width: 0%;
        box-shadow: 0 0 8px var(--accent-glow);
      }
      .scan-progress-text {
        font-size: 11px; color: var(--text-2);
        margin-top: 6px; font-variant-numeric: tabular-nums;
        display: flex; justify-content: space-between;
      }
      .scan-phase { color: var(--accent); font-weight: 600; }
      .scan-results { margin-top: 16px; max-height: 300px; overflow-y: auto; }
      .scan-results table { width: 100%; font-size: 12px; }
      .scan-results th { font-size: 10px; padding: 8px; text-align: left; }
      .scan-results td { padding: 8px; }
      .scan-empty { color: var(--text-3); text-align: center; padding: 24px; font-size: 12px; }
    </style>
    <div class="form-group">
      <label class="form-label" for="scan-cidr">网段 <span style="color:var(--danger)">*</span></label>
      <input class="form-input" id="scan-cidr" name="cidr" placeholder="如 192.168.1.0/24…" autocomplete="off">
    </div>
    <div class="form-group">
      <label class="form-label" for="scan-ports">端口 <span style="color:var(--danger)">*</span></label>
      <input class="form-input" id="scan-ports" name="ports" value="5000" placeholder="多个端口用逗号分隔，如 5000,502…" autocomplete="off">
    </div>
    <details style="margin: 12px 0;">
      <summary style="font-size: 11px; color: var(--text-2); cursor: pointer; touch-action: manipulation;">高级配置</summary>
      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px;">
        <div class="form-group" style="margin: 0;">
          <label class="form-label" for="scan-timeout">探测超时(秒)</label>
          <input class="form-input" id="scan-timeout" name="timeout" type="number" min="0.5" max="5" step="0.5" value="1.0">
        </div>
        <div class="form-group" style="margin: 0;">
          <label class="form-label" for="scan-concurrency">并发数</label>
          <input class="form-input" id="scan-concurrency" name="concurrency" type="number" min="1" max="500" value="50">
        </div>
      </div>
    </details>
    <div id="scan-progress-area"></div>
    <div id="scan-results-area"></div>
  `, `
    <button class="btn" onclick="closeModal()">关闭</button>
    <button class="btn btn-primary" id="scan-start-btn" onclick="startScan()">开始扫描</button>
  `, 'lg');
}

/** 启动扫描 */
async function startScan() {
  const cidr = document.getElementById('scan-cidr').value.trim();
  const portsRaw = document.getElementById('scan-ports').value.trim();
  const timeout = parseFloat(document.getElementById('scan-timeout').value) || 1.0;
  const concurrency = parseInt(document.getElementById('scan-concurrency').value, 10) || 50;

  if (!cidr) { toast('请输入网段', 'error'); return; }
  if (!portsRaw) { toast('请输入端口', 'error'); return; }

  const ports = portsRaw.split(',').map(s => parseInt(s.trim(), 10)).filter(n => !isNaN(n) && n > 0 && n < 65536);
  if (ports.length === 0) { toast('端口格式无效', 'error'); return; }

  const startBtn = document.getElementById('scan-start-btn');
  startBtn.disabled = true;
  startBtn.textContent = '扫描中…';

  try {
    const resp = await api('/devices/scan', {
      method: 'POST',
      body: { cidr, ports, probe_timeout: timeout, concurrency },
    });
    _scanTaskId = resp.task_id;
    _renderProgress('port_scan', 0, resp.total_ips, 0);
    _scanPollTimer = setInterval(() => _pollScanResult(), 1000);
  } catch (e) {
    toast('启动扫描失败: ' + e.message, 'error');
    startBtn.disabled = false;
    startBtn.textContent = '开始扫描';
  }
}

/** 轮询扫描结果 */
async function _pollScanResult() {
  if (!_scanTaskId) return;
  try {
    const resp = await api(`/devices/scan/${_scanTaskId}`);
    _renderProgress(resp.progress.phase, resp.progress.done, resp.progress.total, resp.progress.found);

    if (resp.status === 'done') {
      clearInterval(_scanPollTimer);
      _scanPollTimer = null;
      _scanResults = resp.devices || [];
      _renderResults();
      const btn = document.getElementById('scan-start-btn');
      btn.disabled = false;
      btn.textContent = '重新扫描';
      toast(`扫描完成，识别到 ${_scanResults.length} 台设备`, 'success');
    } else if (resp.status === 'error') {
      clearInterval(_scanPollTimer);
      _scanPollTimer = null;
      const btn = document.getElementById('scan-start-btn');
      btn.disabled = false;
      btn.textContent = '开始扫描';
      toast('扫描失败: ' + (resp.error || '未知错误'), 'error');
    }
  } catch (e) {
    clearInterval(_scanPollTimer);
    _scanPollTimer = null;
    toast('查询扫描状态失败: ' + e.message, 'error');
    const btn = document.getElementById('scan-start-btn');
    if (btn) { btn.disabled = false; btn.textContent = '开始扫描'; }
  }
}

/** 渲染进度条 */
function _renderProgress(phase, done, total, found) {
  const area = document.getElementById('scan-progress-area');
  if (!area) return;
  const phaseLabel = phase === 'port_scan' ? '端口扫描' : phase === 'vendor_probe' ? '厂商识别' : phase === 'done' ? '完成' : '准备中';
  const pct = total > 0 ? Math.min(100, (done / total) * 100) : 0;
  area.innerHTML = `
    <div class="scan-progress">
      <div class="scan-progress-bar"><div class="scan-progress-fill" style="width:${pct}%"></div></div>
      <div class="scan-progress-text">
        <span><span class="scan-phase">${phaseLabel}</span> ${done}/${total}</span>
        <span>已发现 ${found} 台</span>
      </div>
    </div>
  `;
}

/** 渲染扫描结果表 */
function _renderResults() {
  const area = document.getElementById('scan-results-area');
  if (!area) return;
  if (_scanResults.length === 0) {
    area.innerHTML = '<div class="scan-empty">未识别到设备</div>';
    return;
  }
  const rows = _scanResults.map((d, i) => `
    <tr>
      <td><input type="checkbox" class="scan-check" data-idx="${i}" checked></td>
      <td>${esc(d.ip)}</td>
      <td>${esc(String(d.port))}</td>
      <td>${esc(formatProtocolType(d.protocol_type))}</td>
      <td>${d.brightness != null ? esc(String(d.brightness)) : '—'}</td>
    </tr>
  `).join('');
  area.innerHTML = `
    <div class="scan-results">
      <table>
        <thead><tr>
          <th><input type="checkbox" id="scan-check-all" onchange="toggleAllScanChecks(this)" checked></th>
          <th>IP</th><th>端口</th><th>厂商</th><th>亮度</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
  // 更新底部按钮为导入
  document.getElementById('modal-footer').innerHTML = `
    <button class="btn" onclick="closeModal()">关闭</button>
    <button class="btn btn-primary" onclick="importSelected()">导入选中设备</button>
  `;
}

/** 全选/全不选 */
function toggleAllScanChecks(master) {
  document.querySelectorAll('.scan-check').forEach(cb => { cb.checked = master.checked; });
}

/** 导入选中的设备 */
async function importSelected() {
  const selected = [];
  document.querySelectorAll('.scan-check:checked').forEach(cb => {
    const idx = parseInt(cb.dataset.idx, 10);
    const d = _scanResults[idx];
    if (d) selected.push({ ip: d.ip, port: d.port, protocol_type: d.protocol_type });
  });
  if (selected.length === 0) { toast('请至少勾选一台设备', 'error'); return; }

  const footer = document.getElementById('modal-footer');
  const origHtml = footer.innerHTML;
  footer.innerHTML = '<button class="btn" disabled>导入中…</button>';

  try {
    const resp = await api(`/devices/scan/${_scanTaskId}/import`, {
      method: 'POST',
      body: { devices: selected },
    });
    toast(`导入完成: 成功 ${resp.created}，跳过 ${resp.skipped}，失败 ${resp.failed}`, 'success');
    // 刷新设备列表
    if (typeof loadDevices === 'function') loadDevices();
    closeModal();
  } catch (e) {
    toast('导入失败: ' + e.message, 'error');
    footer.innerHTML = origHtml;
  }
}
