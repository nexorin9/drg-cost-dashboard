/**
 * DRG在途成本实时仪表盘 - 前端应用
 * 使用 Plotly.js 实现可视化，纯原生 JS，无框架依赖
 */

// API 基础路径配置
// 优先级：1. 页面 data-api-base 属性 2. window.API_BASE_URL 环境变量 3. 默认值
const API_BASE_URL = (function() {
    // 从页面 data 属性读取
    const htmlElement = document.querySelector('html');
    if (htmlElement && htmlElement.dataset.apiBase) {
        return htmlElement.dataset.apiBase;
    }
    // 从 window 全局变量读取
    if (window.API_BASE_URL) {
        return window.API_BASE_URL;
    }
    // 默认值
    return 'http://localhost:8000';
})();

// 应用状态
const state = {
    patients: [],
    alerts: [],
    deptSummary: {},
    currentDept: '',
    currentView: 'patients',
    selectedPatientId: null,
    autoRefreshInterval: null
};

// ==================== API 调用封装 ====================

/**
 * 统一 API 调用封装
 * @param {string} endpoint - API 端点
 * @param {object} options - Fetch 选项
 * @returns {Promise<any>}
 */

/**
 * 让 Plotly 图表响应容器大小变化
 * @param {HTMLElement} container - 图表容器
 */
function observeContainerResize(container) {
    if (typeof ResizeObserver !== 'undefined') {
        const resizeObserver = new ResizeObserver(() => {
            Plotly.Plots.resize(container);
        });
        resizeObserver.observe(container);
    }
}
async function apiCall(endpoint, options = {}) {
    const url = `${API_BASE_URL}${endpoint}`;
    const defaultOptions = {
        headers: {
            'Content-Type': 'application/json'
        }
    };
    const mergedOptions = { ...defaultOptions, ...options };

    // 自动重连机制：最多重试 3 次
    const maxRetries = 3;
    let lastError;

    for (let attempt = 1; attempt <= maxRetries; attempt++) {
        try {
            const response = await fetch(url, mergedOptions);
            if (!response.ok) {
                throw new Error(`API 请求失败: ${response.status} ${response.statusText}`);
            }
            return await response.json();
        } catch (error) {
            lastError = error;
            console.warn(`API 调用错误 [${endpoint}] (尝试 ${attempt}/${maxRetries}):`, error);
            if (attempt < maxRetries) {
                // 指数退避：1s, 2s
                await new Promise(resolve => setTimeout(resolve, attempt * 1000));
            }
        }
    }

    // 所有重试都失败后
    console.error(`API 调用最终失败 [${endpoint}]:`, lastError);
    showError(`无法连接到 API 服务 (${endpoint})。请确保 API 服务已启动。`);
    throw lastError;
}

// ==================== 数据获取 ====================

/**
 * 获取所有患者列表
 */
async function fetchPatients() {
    try {
        showLoading(true);
        const data = await apiCall('/patients');
        state.patients = data.patients || data;
        renderPatientList(state.patients);
        updateAlertStats();
    } catch (error) {
        console.error('获取患者列表失败:', error);
    } finally {
        showLoading(false);
    }
}

/**
 * 获取患者费用详情
 * @param {string} patientId
 */
async function fetchPatientDetail(patientId) {
    try {
        const data = await apiCall(`/patients/${patientId}`);
        state.selectedPatientId = patientId;
        renderPatientModal(data);
    } catch (error) {
        console.error('获取患者详情失败:', error);
    }
}

/**
 * 获取科室汇总数据
 * @param {string} dept
 */
async function fetchDeptSummary(dept) {
    try {
        if (dept) {
            const data = await apiCall(`/departments/${encodeURIComponent(dept)}/summary`);
            renderDeptSummary(dept, data);
        } else {
            // 获取所有科室汇总
            const data = await apiCall('/departments');
            renderAllDeptSummary(data);
        }
    } catch (error) {
        console.error('获取科室汇总失败:', error);
    }
}

/**
 * 获取预警列表
 * @param {object} filters - 过滤参数
 */
async function fetchAlerts(filters = {}) {
    try {
        const params = new URLSearchParams();
        if (filters.level) params.append('level', filters.level);
        if (filters.dept) params.append('dept', filters.dept);
        if (filters.min_ratio) params.append('min_ratio', filters.min_ratio);

        const queryString = params.toString();
        const endpoint = queryString ? `/alerts?${queryString}` : '/alerts';
        const data = await apiCall(endpoint);
        state.alerts = data.alerts || data;
        return state.alerts;
    } catch (error) {
        console.error('获取预警列表失败:', error);
        return [];
    }
}

/**
 * 刷新所有数据
 */
async function fetchAll() {
    try {
        showLoading(true);
        await Promise.all([
            fetchPatients(),
            fetchAlerts()
        ]);
        updateAlertStats();
    } catch (error) {
        console.error('刷新数据失败:', error);
    } finally {
        showLoading(false);
    }
}

// ==================== 渲染函数 ====================

/**
 * 渲染患者列表
 * @param {Array} patients
 */
function renderPatientList(patients) {
    const container = document.getElementById('patient-list');

    if (!patients || patients.length === 0) {
        container.innerHTML = '<div class="empty-state">暂无患者数据</div>';
        return;
    }

    // 排序
    const sortSelect = document.getElementById('sort-select');
    const sortValue = sortSelect.value;
    const sortedPatients = [...patients].sort((a, b) => {
        switch (sortValue) {
            case 'ratio-desc': return (b.consumption_ratio || 0) - (a.consumption_ratio || 0);
            case 'ratio-asc': return (a.consumption_ratio || 0) - (b.consumption_ratio || 0);
            case 'cost-desc': return (b.total_cost || 0) - (a.total_cost || 0);
            case 'cost-asc': return (a.total_cost || 0) - (b.total_cost || 0);
            default: return 0;
        }
    });

    // 按科室过滤
    const deptFilter = state.currentDept;
    const filteredPatients = deptFilter
        ? sortedPatients.filter(p => p.dept === deptFilter)
        : sortedPatients;

    container.innerHTML = filteredPatients.map(patient => createPatientCard(patient)).join('');

    // 绑定点击事件
    container.querySelectorAll('.patient-card').forEach(card => {
        card.addEventListener('click', () => {
            fetchPatientDetail(card.dataset.patientId);
        });
    });
}

/**
 * 创建患者卡片 HTML
 * @param {object} patient
 * @returns {string}
 */
function createPatientCard(patient) {
    const ratio = patient.consumption_ratio || 0;
    const ratioPercent = (ratio * 100).toFixed(1);
    const alertLevel = getAlertLevel(ratio);
    const ratioClass = getRatioClass(ratio);
    const progressClass = getProgressClass(ratio);

    return `
        <div class="patient-card" data-patient-id="${patient.patient_id}">
            <div class="patient-card-header">
                <div>
                    <div class="patient-name">${patient.patient_name}</div>
                    <div class="patient-dept">${patient.dept}</div>
                </div>
                ${alertLevel !== 'safe' ? `<span class="alert-badge ${alertLevel}">${getAlertLabel(alertLevel)}</span>` : ''}
            </div>
            <div class="patient-info">
                <div class="info-item">
                    <span class="info-label">入院日期</span>
                    <span class="info-value">${patient.admission_date || '-'}</span>
                </div>
                <div class="info-item">
                    <span class="info-label">住院天数</span>
                    <span class="info-value">${patient.days || '-'}</span>
                </div>
                <div class="info-item">
                    <span class="info-label">当前费用</span>
                    <span class="info-value">¥${formatNumber(patient.total_cost || 0)}</span>
                </div>
                <div class="info-item">
                    <span class="info-label">DRG标准</span>
                    <span class="info-value">¥${formatNumber(patient.drg_standard || 0)}</span>
                </div>
            </div>
            <div class="cost-summary">
                <div class="cost-text">
                    <div>消耗比例</div>
                    <div class="cost-amount">¥${formatNumber(patient.total_cost || 0)} / ¥${formatNumber(patient.drg_standard || 0)}</div>
                </div>
                <div class="ratio-display">
                    <div class="ratio-value ${ratioClass}">${ratioPercent}%</div>
                    <div class="progress-bar">
                        <div class="progress-fill ${progressClass}" style="width: ${Math.min(ratioPercent, 100)}%"></div>
                    </div>
                </div>
            </div>
        </div>
    `;
}

/**
 * 渲染患者详情弹窗
 * @param {object} data
 */
function renderPatientModal(data) {
    const modal = document.getElementById('patient-modal');

    // 基本信息
    document.getElementById('modal-patient-name').textContent = data.patient_name || '患者详情';
    document.getElementById('modal-dept').textContent = data.dept || '-';
    document.getElementById('modal-admission-date').textContent = data.admission_date || '-';
    document.getElementById('modal-days').textContent = data.days_in_hospital || '-';
    document.getElementById('modal-drg').textContent = data.drg_code ? `${data.drg_code} ${data.drg_name || ''}`.trim() : '-';

    // 费用概览
    const currentCost = data.total_cost || 0;
    const standardCost = data.drg_standard || 0;
    const remaining = standardCost - currentCost;
    const ratio = data.consumption_ratio || 0;
    const ratioPercent = (ratio * 100).toFixed(1);

    document.getElementById('modal-current-cost').textContent = `¥${formatNumber(currentCost)}`;
    document.getElementById('modal-standard-cost').textContent = `¥${formatNumber(standardCost)}`;
    document.getElementById('modal-remaining').textContent = `¥${formatNumber(remaining)}`;
    document.getElementById('modal-ratio').textContent = `${ratioPercent}%`;

    const ratioBar = document.getElementById('modal-ratio-bar');
    ratioBar.style.width = `${Math.min(ratioPercent, 100)}%`;
    ratioBar.className = `progress-fill ${getProgressClass(ratio)}`;

    // 费用分类图表
    if (data.category_costs) {
        renderCategoryChart(data.category_costs);
    }

    // 每日趋势图表
    if (data.daily_costs) {
        renderDailyTrendChart(data.daily_costs);
    }

    // DRG历史对比
    if (data.drg_statistics) {
        renderDRGComparison(data);
    } else {
        document.getElementById('modal-drg-comparison').classList.add('hidden');
    }

    // 超支预测
    if (data.prediction) {
        renderPrediction(data.prediction, data.drg_standard);
    } else {
        document.getElementById('modal-prediction').classList.add('hidden');
    }

    // 费用明细表
    renderDetailTable(data.orders || []);

    modal.classList.remove('hidden');
}

/**
 * 渲染DRG历史对比
 * @param {object} data
 */
function renderDRGComparison(data) {
    const section = document.getElementById('modal-drg-comparison');
    section.classList.remove('hidden');

    const stats = data.drg_statistics || {};
    const currentCost = data.total_cost || 0;
    const avgCost = stats.avg_cost || 0;
    const medianCost = stats.median_cost || 0;
    const percentile = data.drg_percentile;
    const vsAvg = data.vs_drg_avg;
    const vsAvgPct = data.vs_drg_avg_pct;

    // 数值卡片
    document.getElementById('modal-compare-current').textContent = `¥${formatNumber(currentCost)}`;
    document.getElementById('modal-compare-avg').textContent = stats.patient_count > 1 ? `¥${formatNumber(avgCost)}` : '-';
    document.getElementById('modal-compare-median').textContent = stats.patient_count > 1 ? `¥${formatNumber(medianCost)}` : '-';

    if (percentile !== undefined && percentile !== null && stats.patient_count > 1) {
        document.getElementById('modal-compare-percentile').textContent = `${percentile.toFixed(1)}%`;
    } else {
        document.getElementById('modal-compare-percentile').textContent = '-';
    }

    // 与均值对比说明
    const vsAvgEl = document.getElementById('modal-vs-avg');
    if (vsAvg !== undefined && vsAvg !== null && stats.patient_count > 1) {
        const sign = vsAvg >= 0 ? '+' : '';
        const pctSign = vsAvgPct >= 0 ? '+' : '';
        vsAvgEl.textContent = `当前费用 vs DRG组均值: ${sign}¥${formatNumber(vsAvg)} (${pctSign}${vsAvgPct}%)`;
        vsAvgEl.className = `vs-avg ${vsAvg >= 0 ? 'negative' : 'positive'}`;
    } else {
        vsAvgEl.textContent = 'DRG组历史数据不足（需要2名以上同DRG患者）';
        vsAvgEl.className = 'vs-avg';
    }

    // 百分位进度条
    const percentileBar = document.getElementById('modal-percentile-bar');
    if (percentile !== undefined && percentile !== null && stats.patient_count > 1) {
        percentileBar.style.setProperty('--percentile-width', `${percentile}%`);
        percentileBar.innerHTML = `<div class="percentile-marker" style="position:absolute;left:${percentile}%;top:-4px;width:3px;height:16px;background:var(--primary);border-radius:2px;"></div>`;
    } else {
        percentileBar.innerHTML = '';
    }

    // 对比表格
    const tbody = document.getElementById('modal-comparison-tbody');
    if (stats.patient_count > 1) {
        tbody.innerHTML = `
            <tr>
                <td>费用金额</td>
                <td style="color:var(--primary);font-weight:600;">¥${formatNumber(currentCost)}</td>
                <td>¥${formatNumber(avgCost)}</td>
                <td>¥${formatNumber(medianCost)}</td>
                <td>¥${formatNumber(stats.min_cost || 0)}</td>
                <td>¥${formatNumber(stats.max_cost || 0)}</td>
            </tr>
        `;
    } else {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:var(--text-secondary);">DRG组历史数据不足（需要2名以上同DRG患者）</td></tr>';
    }
}

/**
 * 渲染费用分类图表
 * @param {object} categoryCosts
 */
function renderCategoryChart(categoryCosts) {
    const container = document.getElementById('modal-category-chart');
    const categories = Object.keys(categoryCosts);
    const values = Object.values(categoryCosts);

    const trace = {
        x: categories,
        y: values,
        type: 'bar',
        marker: {
            color: ['#3b82f6', '#16a34a', '#f59e0b', '#ea580c', '#8b5cf6', '#ec4899']
        }
    };

    Plotly.newPlot(container, [trace], {
        margin: { t: 20, r: 20, b: 60, l: 60 },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
        xaxis: {
            title: '费用类别',
            gridcolor: '#e2e8f0'
        },
        yaxis: {
            title: '金额 (元)',
            gridcolor: '#e2e8f0'
        }
    }, { responsive: true });
    observeContainerResize(container);
}

/**
 * 渲染每日费用趋势图
 * @param {Array} dailyCosts
 */
function renderDailyTrendChart(dailyCosts) {
    const container = document.getElementById('modal-daily-chart');
    const dates = dailyCosts.map(d => d.date);
    const costs = dailyCosts.map(d => d.total);

    const trace = {
        x: dates,
        y: costs,
        type: 'scatter',
        mode: 'lines+markers',
        line: {
            color: '#1a56db',
            width: 2
        },
        marker: {
            size: 8,
            color: '#1a56db'
        }
    };

    const standard = document.getElementById('modal-standard-cost').textContent.replace(/[^0-9.]/g, '');
    const standardValue = parseFloat(standard) || 0;

    const layout = {
        margin: { t: 20, r: 20, b: 60, l: 60 },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
        shapes: [{
            type: 'line',
            x0: 0,
            x1: 1,
            y0: standardValue,
            y1: standardValue,
            xref: 'paper',
            line: {
                color: '#dc2626',
                width: 2,
                dash: 'dash'
            }
        }],
        xaxis: {
            title: '日期',
            gridcolor: '#e2e8f0'
        },
        yaxis: {
            title: '金额 (元)',
            gridcolor: '#e2e8f0'
        }
    };

    Plotly.newPlot(container, [trace], layout, { responsive: true });
    observeContainerResize(container);
}

/**
 * 渲染超支预测
 * @param {object} prediction - 预测数据
 * @param {number} drgStandard - DRG支付标准
 */
function renderPrediction(prediction, drgStandard) {
    const section = document.getElementById('modal-prediction');
    section.classList.remove('hidden');

    const predictedTotal = prediction.predicted_total || 0;
    const predictedExcess = prediction.predicted_excess || 0;
    const daysToExceed = prediction.days_to_exceed;
    const excessRisk = prediction.excess_risk || 'unknown';
    const dailyAvg = prediction.daily_avg || 0;
    const expectedDays = prediction.expected_days || 0;
    const currentDays = prediction.current_days || 0;
    const predictedRatio = prediction.predicted_ratio || 0;

    document.getElementById('modal-pred-total').textContent = `¥${formatNumber(predictedTotal)}`;

    // 超支金额
    const excessEl = document.getElementById('modal-pred-excess');
    if (predictedExcess > 0) {
        excessEl.textContent = `¥${formatNumber(predictedExcess)}`;
        excessEl.style.color = 'var(--overbudget)';
    } else {
        excessEl.textContent = '暂无超支';
        excessEl.style.color = 'var(--success)';
    }

    // 超支临界天数
    const daysEl = document.getElementById('modal-pred-days-exceed');
    if (daysToExceed === 0) {
        daysEl.textContent = '已超支';
        daysEl.style.color = 'var(--overbudget)';
    } else if (daysToExcess === null || daysToExcess === undefined) {
        daysEl.textContent = '-';
        daysEl.style.color = 'var(--text-primary)';
    } else {
        daysEl.textContent = `${daysToExceed}天`;
        daysEl.style.color = daysToExceed <= 3 ? 'var(--critical)' : 'var(--text-primary)';
    }

    // 超支风险
    const riskEl = document.getElementById('modal-pred-risk');
    const riskLabels = {
        'low': '低风险',
        'medium': '中等风险',
        'high': '高风险',
        'critical': '危急',
        'unknown': '未知'
    };
    riskEl.textContent = riskLabels[excessRisk] || excessRisk;
    riskEl.className = `prediction-value risk-${excessRisk}`;

    // 详细信息
    document.getElementById('modal-pred-daily-avg').textContent = `¥${formatNumber(dailyAvg)}/天`;
    document.getElementById('modal-pred-expected-days').textContent = `${expectedDays}天`;
    document.getElementById('modal-pred-current-days').textContent = `${currentDays}天`;

    // 预测进度条
    const predBar = document.getElementById('modal-pred-bar');
    const ratioPercent = (predictedRatio * 100).toFixed(1);
    predBar.style.width = `${Math.min(ratioPercent, 100)}%`;
    predBar.className = `prediction-bar ${excessRisk}`;
}

/**
 * 渲染费用明细表
 * @param {Array} orders
 */
function renderDetailTable(orders) {
    const tbody = document.getElementById('modal-detail-tbody');

    if (!orders || orders.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;">暂无明细数据</td></tr>';
        return;
    }

    tbody.innerHTML = orders.map(order => `
        <tr>
            <td>${order.order_date || '-'}</td>
            <td>${order.item_name || '-'}</td>
            <td>${order.category || '-'}</td>
            <td>${order.quantity || 0}</td>
            <td>¥${formatNumber(order.unit_price || 0)}</td>
            <td>¥${formatNumber(order.total_price || 0)}</td>
        </tr>
    `).join('');
}

/**
 * 渲染科室散点图
 * @param {Array} patients - 患者数据
 * @param {HTMLElement} container - 图表容器元素
 */
function renderDeptScatterChart(patients, container) {
    const scatterData = patients.map(p => ({
        x: p.days_in_hospital || p.days || 0,
        y: p.consumption_ratio || 0,
        size: (p.total_cost || 0) / 1000,
        color: getAlertLevel(p.consumption_ratio || 0),
        text: `${p.patient_name} (${p.consumption_ratio ? (p.consumption_ratio * 100).toFixed(1) : 0}%)`
    }));

    const trace = {
        x: scatterData.map(d => d.x),
        y: scatterData.map(d => d.y),
        mode: 'markers',
        type: 'scatter',
        marker: {
            size: scatterData.map(d => Math.max(d.size, 10)),
            color: scatterData.map(d => {
                switch (d.color) {
                    case 'warning': return '#f59e0b';
                    case 'critical': return '#ea580c';
                    case 'overbudget': return '#dc2626';
                    default: return '#16a34a';
                }
            })
        },
        text: scatterData.map(d => d.text),
        hovertemplate: '%{text}<extra></extra>'
    };

    Plotly.newPlot(container, [trace], {
        margin: { t: 20, r: 20, b: 60, l: 60 },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
        xaxis: { title: '住院天数', gridcolor: '#e2e8f0' },
        yaxis: { title: '消耗比例', gridcolor: '#e2e8f0' },
        shapes: [{
            type: 'line', x0: 0, x1: 1, y0: 0.7, y1: 0.7,
            xref: 'paper', line: { color: '#f59e0b', width: 1, dash: 'dash' }
        }, {
            type: 'line', x0: 0, x1: 1, y0: 0.9, y1: 0.9,
            xref: 'paper', line: { color: '#ea580c', width: 1, dash: 'dash' }
        }, {
            type: 'line', x0: 0, x1: 1, y0: 1.0, y1: 1.0,
            xref: 'paper', line: { color: '#dc2626', width: 1, dash: 'dash' }
        }]
    }, { responsive: true });
    observeContainerResize(container);
}

/**
 * 渲染科室预警患者表格
 * @param {Array} patients - 该科室所有患者数据
 * @param {HTMLElement} container - 表格容器元素
 */
function renderDeptAlertTable(patients, container) {
    // 筛选出有预警的患者
    const alertPatients = patients.filter(p => getAlertLevel(p.consumption_ratio || 0) !== 'safe');

    if (alertPatients.length === 0) {
        container.innerHTML = '<p style="text-align:center;color:#64748b;padding:20px;">暂无预警患者</p>';
        return;
    }

    // 按预警级别排序：overbudget > critical > warning
    const levelOrder = { overbudget: 0, critical: 1, warning: 2 };
    alertPatients.sort((a, b) => {
        const levelA = levelOrder[getAlertLevel(a.consumption_ratio || 0)] ?? 3;
        const levelB = levelOrder[getAlertLevel(b.consumption_ratio || 0)] ?? 3;
        return levelA - levelB;
    });

    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>患者姓名</th>
                    <th>住院天数</th>
                    <th>当前费用</th>
                    <th>DRG标准</th>
                    <th>消耗比例</th>
                    <th>预警级别</th>
                </tr>
            </thead>
            <tbody>
                ${alertPatients.map(p => {
                    const ratio = p.consumption_ratio || 0;
                    const ratioPercent = (ratio * 100).toFixed(1);
                    const alertLevel = getAlertLevel(ratio);
                    const alertClass = alertLevel;
                    const alertLabel = getAlertLabel(alertLevel);
                    return `
                        <tr>
                            <td><a href="javascript:void(0)" onclick="fetchPatientDetail('${p.patient_id}')" class="patient-link">${p.patient_name}</a></td>
                            <td>${p.days_in_hospital || p.days || '-'}</td>
                            <td>¥${formatNumber(p.total_cost || 0)}</td>
                            <td>¥${formatNumber(p.drg_standard || 0)}</td>
                            <td><span class="ratio-text ${getRatioClass(ratio)}">${ratioPercent}%</span></td>
                            <td><span class="alert-badge ${alertClass}">${alertLabel}</span></td>
                        </tr>
                    `;
                }).join('')}
            </tbody>
        </table>
    `;
}

/**
 * 渲染科室汇总视图
 * @param {string} dept
 * @param {object} data
 */
function renderDeptSummary(dept, data) {
    const chartContainer = document.getElementById('dept-chart');
    const alertContainer = document.getElementById('dept-alert-table');
    const tableContainer = document.getElementById('dept-table');

    const patients = data.patients || [];

    // 渲染散点图
    renderDeptScatterChart(patients, chartContainer);

    // 渲染科室预警患者表格
    renderDeptAlertTable(patients, alertContainer);

    // 渲染汇总表
    const totalCost = patients.reduce((sum, p) => sum + (p.total_cost || 0), 0);
    const avgRatio = patients.length > 0
        ? patients.reduce((sum, p) => sum + (p.consumption_ratio || 0), 0) / patients.length
        : 0;
    const alertCount = patients.filter(p => getAlertLevel(p.consumption_ratio || 0) !== 'safe').length;

    tableContainer.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>指标</th>
                    <th>数值</th>
                </tr>
            </thead>
            <tbody>
                <tr><td>科室</td><td>${dept}</td></tr>
                <tr><td>患者数</td><td>${patients.length}</td></tr>
                <tr><td>总费用</td><td>¥${formatNumber(totalCost)}</td></tr>
                <tr><td>平均费用</td><td>¥${formatNumber(patients.length > 0 ? totalCost / patients.length : 0)}</td></tr>
                <tr><td>平均消耗比例</td><td>${(avgRatio * 100).toFixed(1)}%</td></tr>
                <tr><td>预警患者数</td><td>${alertCount}</td></tr>
            </tbody>
        </table>
    `;
}

/**
 * 渲染全院科室汇总
 * @param {Array} departments
 */
function renderAllDeptSummary(departments) {
    const chartContainer = document.getElementById('dept-chart');
    const alertContainer = document.getElementById('dept-alert-table');
    const tableContainer = document.getElementById('dept-table');

    // 隐藏预警区域（全院视图不显示科室预警表）
    if (alertContainer) {
        alertContainer.innerHTML = '';
    }

    if (!departments || departments.length === 0) {
        chartContainer.innerHTML = '<p style="text-align:center;color:#64748b;">暂无科室数据</p>';
        tableContainer.innerHTML = '';
        return;
    }

    // 处理两种数据格式：字符串数组或对象数组
    const isStringArray = departments.length > 0 && typeof departments[0] === 'string';

    if (isStringArray) {
        // API 返回的是科室名称字符串数组，需要获取每个科室的汇总数据
        // 显示提示信息，引导用户选择具体科室
        chartContainer.innerHTML = `
            <div style="text-align:center;padding:40px 20px;color:#64748b;">
                <p style="font-size:1rem;margin-bottom:12px;">请从侧边栏选择一个具体科室</p>
                <p style="font-size:0.875rem;">选择科室后可查看该科室内患者的费用分布散点图和预警情况</p>
            </div>
        `;
        tableContainer.innerHTML = `
            <table>
                <thead>
                    <tr><th>科室</th></tr>
                </thead>
                <tbody>
                    ${departments.map(d => `<tr><td>${d}</td></tr>`).join('')}
                </tbody>
            </table>
        `;
        return;
    }

    // 对象数组格式（备用，未来API扩展后可用）
    const depts = departments.map(d => d.dept || d.name);
    const avgRatios = departments.map(d => d.avg_ratio || 0);
    const patientCounts = departments.map(d => d.patient_count || 0);

    const trace = {
        x: depts,
        y: avgRatios,
        type: 'bar',
        marker: {
            color: avgRatios.map(r => {
                if (r >= 1.0) return '#dc2626';
                if (r >= 0.9) return '#ea580c';
                if (r >= 0.7) return '#f59e0b';
                return '#16a34a';
            })
        }
    };

    Plotly.newPlot(chartContainer, [trace], {
        margin: { t: 20, r: 20, b: 60, l: 60 },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
        xaxis: { title: '科室', gridcolor: '#e2e8f0' },
        yaxis: { title: '平均消耗比例', gridcolor: '#e2e8f0' }
    }, { responsive: true });
    observeContainerResize(chartContainer);

    tableContainer.innerHTML = `
        <table>
            <thead>
                <tr><th>科室</th><th>患者数</th><th>平均消耗比例</th></tr>
            </thead>
            <tbody>
                ${departments.map(d => `
                    <tr>
                        <td>${d.dept || d.name}</td>
                        <td>${d.patient_count || 0}</td>
                        <td>${((d.avg_ratio || 0) * 100).toFixed(1)}%</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

/**
 * 渲染预警列表
 * @param {Array} alerts
 */
function renderAlertList(alerts) {
    const container = document.getElementById('alerts-list');

    if (!alerts || alerts.length === 0) {
        container.innerHTML = '<div class="empty-state">暂无预警信息</div>';
        return;
    }

    container.innerHTML = alerts.map(alert => {
        const ratio = alert.ratio || alert.consumption_ratio || 0;
        const ratioPercent = (ratio * 100).toFixed(1);
        const level = alert.level || 'warning';
        const alertClass = level;
        const levelLabel = getAlertLabel(level);
        const progressClass = getProgressClass(ratio);

        // 格式化预警时间
        const alertTime = alert.timestamp || alert.triggered_at || alert.alert_time || new Date().toLocaleString('zh-CN');

        return `
        <div class="alert-item ${alertClass}">
            <div class="alert-item-header">
                <div class="alert-patient-info">
                    <span class="alert-patient-name">${alert.patient_name || '未知患者'}</span>
                    <span class="alert-dept">${alert.dept || ''}</span>
                </div>
                <span class="alert-badge ${alertClass}">${levelLabel}</span>
            </div>
            <div class="alert-item-body">
                <div class="alert-cost-info">
                    <div class="cost-detail">
                        <span class="cost-label">当前费用</span>
                        <span class="cost-value">¥${formatNumber(alert.cost || alert.total_cost || 0)}</span>
                    </div>
                    <div class="cost-detail">
                        <span class="cost-label">DRG标准</span>
                        <span class="cost-value">¥${formatNumber(alert.standard || alert.drg_standard || 0)}</span>
                    </div>
                    <div class="cost-detail">
                        <span class="cost-label">消耗比例</span>
                        <span class="cost-value ratio-${alertClass}">${ratioPercent}%</span>
                    </div>
                </div>
                <div class="alert-progress">
                    <div class="progress-bar">
                        <div class="progress-fill ${progressClass}" style="width: ${Math.min(ratioPercent, 100)}%"></div>
                    </div>
                    <div class="progress-labels">
                        <span>0%</span>
                        <span>70%</span>
                        <span>90%</span>
                        <span>100%</span>
                    </div>
                </div>
            </div>
            <div class="alert-item-footer">
                <div class="alert-message">
                    <span class="alert-message-icon">⚠️</span>
                    <span>${alert.message || `消耗比例已达 ${ratioPercent}%，${level === 'overbudget' ? '已超支' : level === 'critical' ? '接近超支' : '需要注意'}，`}</span>
                    <span class="alert-time">预警时间: ${alertTime}</span>
                </div>
                <button class="btn btn-sm btn-detail" onclick="fetchPatientDetail('${alert.patient_id}')">查看详情</button>
            </div>
        </div>
    `}).join('');

    // 绑定查看详情按钮
    container.querySelectorAll('.btn-detail').forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
        });
    });
}

// ==================== UI 辅助函数 ====================

/**
 * 更新预警统计
 */
function updateAlertStats() {
    const totalPatients = state.patients.length;
    const warningCount = state.patients.filter(p => {
        const r = p.consumption_ratio || 0;
        return r >= 0.7 && r < 0.9;
    }).length;
    const criticalCount = state.patients.filter(p => {
        const r = p.consumption_ratio || 0;
        return r >= 0.9 && r < 1.0;
    }).length;
    const overbudgetCount = state.patients.filter(p => {
        const r = p.consumption_ratio || 0;
        return r >= 1.0;
    }).length;

    document.getElementById('stat-total-patients').textContent = totalPatients;
    document.getElementById('stat-warning-count').textContent = warningCount;
    document.getElementById('stat-critical-count').textContent = criticalCount;
    document.getElementById('stat-overbudget-count').textContent = overbudgetCount;
}

/**
 * 显示/隐藏加载状态
 * @param {boolean} show
 */
function showLoading(show) {
    const overlay = document.getElementById('loading-overlay');
    if (show) {
        overlay.classList.remove('hidden');
    } else {
        overlay.classList.add('hidden');
    }
}

/**
 * 显示错误提示
 * @param {string} message
 */
function showError(message) {
    alert(message);
}

/**
 * 获取预警级别
 * @param {number} ratio
 * @returns {string}
 */
function getAlertLevel(ratio) {
    if (ratio >= 1.0) return 'overbudget';
    if (ratio >= 0.9) return 'critical';
    if (ratio >= 0.7) return 'warning';
    return 'safe';
}

/**
 * 获取预警标签
 * @param {string} level
 * @returns {string}
 */
function getAlertLabel(level) {
    switch (level) {
        case 'warning': return '警告';
        case 'critical': return '严重';
        case 'overbudget': return '超支';
        default: return '';
    }
}

/**
 * 获取消耗比例样式类
 * @param {number} ratio
 * @returns {string}
 */
function getRatioClass(ratio) {
    if (ratio >= 1.0) return 'ratio-overbudget';
    if (ratio >= 0.9) return 'ratio-critical';
    if (ratio >= 0.7) return 'ratio-warning';
    return 'ratio-safe';
}

/**
 * 获取进度条样式类
 * @param {number} ratio
 * @returns {string}
 */
function getProgressClass(ratio) {
    if (ratio >= 1.0) return 'progress-overbudget';
    if (ratio >= 0.9) return 'progress-critical';
    if (ratio >= 0.7) return 'progress-warning';
    return 'progress-safe';
}

/**
 * 格式化数字
 * @param {number} num
 * @returns {string}
 */
function formatNumber(num) {
    return num.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

// ==================== 事件绑定 ====================

document.addEventListener('DOMContentLoaded', function() {
    // 汉堡菜单按钮
    const hamburgerBtn = document.getElementById('btn-hamburger');
    const sidebar = document.querySelector('.sidebar');
    const sidebarOverlay = document.getElementById('sidebar-overlay');

    function toggleSidebar() {
        sidebar.classList.toggle('active');
        hamburgerBtn.classList.toggle('active');
        sidebarOverlay.classList.toggle('active');
    }

    function closeSidebar() {
        sidebar.classList.remove('active');
        hamburgerBtn.classList.remove('active');
        sidebarOverlay.classList.remove('active');
    }

    hamburgerBtn.addEventListener('click', toggleSidebar);
    sidebarOverlay.addEventListener('click', closeSidebar);

    // 刷新按钮
    document.getElementById('btn-refresh').addEventListener('click', fetchAll);

    // 科室选择
    document.getElementById('dept-select').addEventListener('change', function() {
        state.currentDept = this.value;
        renderPatientList(state.patients);
        if (state.currentView === 'dept') {
            fetchDeptSummary(state.currentDept);
        }
    });

    // 排序选择
    document.getElementById('sort-select').addEventListener('change', function() {
        renderPatientList(state.patients);
    });

    // 视图切换
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', function() {
            const view = this.dataset.view;
            state.currentView = view;

            // 更新标签样式
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            this.classList.add('active');

            // 显示对应视图
            document.querySelectorAll('.view-content').forEach(v => v.classList.remove('active'));
            document.getElementById(`view-${view}`).classList.add('active');

            // 加载视图数据
            if (view === 'dept') {
                fetchDeptSummary(state.currentDept);
            }
        });
    });

    // 侧边栏快捷视图按钮
    document.getElementById('btn-view-patients').addEventListener('click', function() {
        document.querySelector('[data-view="patients"]').click();
    });

    document.getElementById('btn-view-dept').addEventListener('click', function() {
        document.querySelector('[data-view="dept"]').click();
    });

    // 患者详情弹窗关闭
    document.getElementById('btn-close-modal').addEventListener('click', function() {
        document.getElementById('patient-modal').classList.add('hidden');
    });

    document.getElementById('btn-close-modal-2').addEventListener('click', function() {
        document.getElementById('patient-modal').classList.add('hidden');
    });

    // 预警中心按钮
    document.getElementById('btn-alerts').addEventListener('click', async function() {
        const levelFilter = document.getElementById('alerts-level-filter').value;
        const alerts = await fetchAlerts({ level: levelFilter });
        renderAlertList(alerts);
        document.getElementById('alerts-modal').classList.remove('hidden');
    });

    // 预警弹窗关闭
    document.getElementById('btn-close-alerts').addEventListener('click', function() {
        document.getElementById('alerts-modal').classList.add('hidden');
    });

    // 预警级别过滤
    document.getElementById('alerts-level-filter').addEventListener('change', async function() {
        const alerts = await fetchAlerts({ level: this.value });
        renderAlertList(alerts);
    });

    // 导出PDF按钮
    document.getElementById('btn-export-pdf').addEventListener('click', async function() {
        if (!state.selectedPatientId) return;
        try {
            window.open(`${API_BASE_URL}/export/patient/${state.selectedPatientId}/pdf`, '_blank');
        } catch (error) {
            alert('PDF导出功能暂不可用');
        }
    });

    // 导出预警报告
    document.getElementById('btn-export-alerts').addEventListener('click', async function() {
        try {
            window.open(`${API_BASE_URL}/export/alerts/pdf`, '_blank');
        } catch (error) {
            alert('预警报告导出功能暂不可用');
        }
    });

    // 自动刷新（30秒间隔）
    state.autoRefreshInterval = setInterval(fetchAll, 30000);

    // 初始化加载
    fetchAll();
});
