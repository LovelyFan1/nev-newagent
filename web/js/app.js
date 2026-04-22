/* global GalaxyBackground */
(function () {
  'use strict';

  (function checkLogin() {
    const token = localStorage.getItem('token');
    if (!token) window.location.replace('/');
  })();

  const chat = document.getElementById('chat');
  const input = document.getElementById('input');
  const sendBtn = document.getElementById('sendBtn');
  const newSessionBtn = document.getElementById('newSessionBtn');
  const logoutBtn = document.getElementById('logoutBtn');
  const btnEvidence = document.getElementById('btnEvidence');
  const evidencePanel = document.getElementById('evidencePanel');
  const sourcePanel = document.getElementById('sourcePanel');
  const refreshSourcesBtn = document.getElementById('refreshSourcesBtn');
  const agentStatus = document.getElementById('agentStatus');
  const agentError = document.getElementById('agentError');
  const chartPanel = document.getElementById('chartPanel');
  const toggleChartBtn = document.getElementById('toggleChartBtn');
  const collapseChartBtn = document.getElementById('collapseChartBtn');
  const flowHint = document.getElementById('flowHint');
  const flowHintText = document.getElementById('flowHintText');

  let currentSessionId = '';
  const DEFAULT_TIME_RANGE = '近3年';
  let userCollapsedChartThisSession = false;
  let flowTimer = null;
  let flowStepIndex = 0;
  const FLOW_STEPS = [
    '总控Agent 正在拆解问题...',
    '分析师正在提取关键指标...',
    '证据分析师正在校验证据...',
    '决策分析师正在生成结论...',
  ];

  const galaxy = (function () {
    try {
      if (!window.GalaxyBackground) return null;
      return window.GalaxyBackground.create();
    } catch (e) {
      append('sys', '背景渲染初始化失败：' + (e && e.message ? e.message : 'unknown'));
      return null;
    }
  })();

  function safeText(v, fallback) {
    const f = fallback === undefined ? '-' : fallback;
    if (v === undefined || v === null || v === '') return f;
    return String(v);
  }

  function append(role, text) {
    const d = document.createElement('div');
    d.className = 'msg ' + role;
    d.textContent = text;
    chat.appendChild(d);
    chat.scrollTop = chat.scrollHeight;
  }

  function extractErrorMessage(payload) {
    if (!payload) return '请求失败';
    const raw = payload.detail ?? payload.message ?? payload.msg ?? payload.error ?? payload;
    if (typeof raw === 'string') return raw;
    try {
      return JSON.stringify(raw);
    } catch (_) {
      return '请求失败';
    }
  }

  function fetchJson(url, options) {
    return fetch(url, options || {}).then(function (res) {
      return res
        .json()
        .catch(function () {
          return res.text().then(function (t) {
            return { detail: t };
          });
        })
        .then(function (data) {
          if (!res.ok) throw new Error(extractErrorMessage(data));
          return data;
        });
    });
  }

  function renderSources(sources) {
    if (!sources || !sources.length) {
      sourcePanel.textContent = '暂无证据';
      btnEvidence.textContent = '证据';
      return;
    }
    btnEvidence.textContent = '证据 (' + sources.length + ')';
    sourcePanel.textContent = sources
      .map(function (item, i) {
        return [
          i + 1 + '. [' + safeText(item.evidence_id) + '] ' + safeText(item.title),
          '来源: ' + safeText(item.source_type) + '/' + safeText(item.source),
          '置信度: ' + safeText(item.confidence),
          '链接: ' + safeText(item.url_or_path, 'N/A'),
          '摘要: ' + safeText(item.excerpt),
        ].join('\n');
      })
      .join('\n\n');
  }

  function renderAnswerMessage(answer) {
    const intent = answer.intent_type || 'analysis';
    const map = { low: '低', medium: '中', high: '高', unknown: '未知' };
    if (intent === 'chat') return '助手回复：' + safeText(answer.user_facing_reply, safeText(answer.summary));
    const reasons =
      (answer.key_findings || [])
        .slice(0, 4)
        .map(function (x, i) {
          return i + 1 + '. ' + safeText(x);
        })
        .join('\n') || '-';
    if (intent === 'decision') {
      return [
        '结论：' + safeText(answer.final_decision, '谨慎观望'),
        '解释：' + safeText(answer.user_facing_reply, safeText(answer.summary)),
        '置信度：' + safeText(answer.decision_confidence, 'medium'),
        '核心依据：\n' + reasons,
      ].join('\n\n');
    }
    return [
      '结论：' + safeText(answer.summary),
      '解释：' + safeText(answer.user_facing_reply, safeText(answer.summary)),
      answer.risk_level && answer.risk_level !== 'unknown' ? '风险等级：' + (map[answer.risk_level] || answer.risk_level) : '',
      '核心依据：\n' + reasons,
    ]
      .filter(Boolean)
      .join('\n\n');
  }

  function refreshSessionSources() {
    if (!currentSessionId) {
      sourcePanel.textContent = '暂无会话，无法加载证据';
      return Promise.resolve();
    }
    return fetchJson('/api/v1/agent/sources/' + currentSessionId).then(function (payload) {
      renderSources(payload.sources || []);
    });
  }

  function isChartCollapsed() {
    return localStorage.getItem('chartPanelCollapsed') === '1';
  }
  function syncChartButtons() {
    const collapsed = isChartCollapsed();
    collapseChartBtn.textContent = collapsed ? '展开' : '收起';
    toggleChartBtn.textContent = collapsed ? '展开左侧' : '收起左侧';
  }
  function setChartCollapsed(collapsed, byUser) {
    localStorage.setItem('chartPanelCollapsed', collapsed ? '1' : '0');
    if (byUser) userCollapsedChartThisSession = !!collapsed;
    if (collapsed) {
      chartPanel.classList.remove('show');
      if (galaxy) galaxy.restoreVisuals();
    }
    syncChartButtons();
  }

  function startLoading() {
    if (galaxy) galaxy.setLoading();
  }

  function playFlowHint(text) {
    if (!flowHint || !flowHintText) return;
    flowHint.classList.remove('fade-out');
    flowHint.classList.add('show');
    flowHintText.textContent = text;
    flowHintText.classList.remove('flash');
    void flowHintText.offsetWidth;
    flowHintText.classList.add('flash');
  }

  function startFlowProgress() {
    if (!flowHint || !flowHintText) return;
    stopFlowProgressInstant();
    flowStepIndex = 0;
    playFlowHint(FLOW_STEPS[flowStepIndex]);
    // 按真实请求生命周期单向前进，不循环，避免重复文字显得不专业。
    flowTimer = setTimeout(function () {
      flowStepIndex = 1;
      playFlowHint(FLOW_STEPS[flowStepIndex]);
      flowTimer = setTimeout(function () {
        flowStepIndex = 2;
        playFlowHint(FLOW_STEPS[flowStepIndex]);
        flowTimer = setTimeout(function () {
          flowStepIndex = 3;
          playFlowHint(FLOW_STEPS[flowStepIndex]);
        }, 1500);
      }, 1200);
    }, 800);
  }

  function stopFlowProgressInstant() {
    if (flowTimer) {
      clearInterval(flowTimer);
      clearTimeout(flowTimer);
      flowTimer = null;
    }
    if (!flowHint) return;
    flowHint.classList.remove('show');
    flowHint.classList.remove('fade-out');
  }

  function finishFlowProgress(finalText) {
    if (!flowHint || !flowHintText) return Promise.resolve();
    if (flowTimer) {
      clearInterval(flowTimer);
      clearTimeout(flowTimer);
      flowTimer = null;
    }
    playFlowHint(finalText || '分析完成');
    return new Promise(function (resolve) {
      setTimeout(function () {
        flowHint.classList.add('fade-out');
        setTimeout(function () {
          flowHint.classList.remove('show');
          flowHint.classList.remove('fade-out');
          resolve();
        }, 520);
      }, 420);
    });
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function finishLoading(answer) {
    if (galaxy) galaxy.setDone();
    const content = document.getElementById('chartContent');
    const riskMap = { low: '低风险', medium: '中风险', high: '高风险', unknown: '待确认' };
    const risk = riskMap[(answer && answer.risk_level) || 'unknown'] || '待确认';
    const score =
      answer && answer.decision_confidence === 'high'
        ? 88
        : answer && answer.decision_confidence === 'medium'
          ? 72
          : answer && answer.decision_confidence === 'low'
            ? 56
            : risk === '低风险'
              ? 82
              : risk === '中风险'
                ? 68
                : risk === '高风险'
                  ? 42
                  : 60;
    const findingsRaw = answer && answer.key_findings;
    const findings = Array.isArray(findingsRaw) ? findingsRaw : findingsRaw ? [String(findingsRaw)] : [];
    const findingsHtml = (findings.length ? findings.slice(0, 3) : ['暂无']).map(escapeHtml).join('<br>');
    content.innerHTML = [
      '<div class="chart-box"><h3>评分：' + score + '</h3><p>风险等级：' + escapeHtml(risk) + '</p></div>',
      '<div class="chart-box">核心依据：<br>' + findingsHtml + '</div>',
    ].join('');
  }

  let isComposing = false;
  input.addEventListener('compositionstart', function () {
    isComposing = true;
  });
  input.addEventListener('compositionend', function () {
    isComposing = false;
  });

  function sendMsg() {
    const question = input.value.trim();
    if (!question) return;
    if (question.length < 3) {
      agentError.textContent = '问题至少需要 3 个字符';
      return;
    }
    agentError.textContent = '';
    agentStatus.textContent = '正在分析...';
    append('user', question);
    input.value = '';
    sendBtn.disabled = true;
    startLoading();
    startFlowProgress();

    fetchJson('/api/v1/agent/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question: question,
        time_range: DEFAULT_TIME_RANGE,
        session_id: currentSessionId || null,
        output_mode: 'answer',
      }),
    })
      .then(function (result) {
        currentSessionId = result.session_id || currentSessionId;
        if (result.status === 'needs_clarification') {
          playFlowHint('问题解析完成，等待补充信息...');
          const qs = (result.clarification && result.clarification.questions) || [];
          append(
            'bot',
            '需要补充信息后才能继续：\n' +
              qs
                .map(function (q, i) {
                  return i + 1 + '. ' + q.question;
                })
                .join('\n')
          );
          finishFlowProgress('需补充信息').catch(function () {});
          chartPanel.classList.remove('show');
          if (galaxy) galaxy.restoreVisuals();
        } else {
          const answer = result.answer || {};
          if ((result.evidence || []).length > 0) {
            playFlowHint('证据提取完成，正在生成结论...');
          } else {
            playFlowHint('正在整理分析结论...');
          }
          append('bot', renderAnswerMessage(answer));
          finishLoading(answer);
          finishFlowProgress('分析完成').then(function () {
            if (!userCollapsedChartThisSession) {
              setChartCollapsed(false, false);
              chartPanel.classList.add('show');
            }
          });
        }
        renderSources(result.evidence || []);
        agentStatus.textContent = '响应完成';
      })
      .catch(function (e) {
        finishFlowProgress('分析中断').catch(function () {});
        append('sys', '执行失败：' + e.message);
        agentError.textContent = '执行失败：' + e.message;
        agentStatus.textContent = '';
        chartPanel.classList.remove('show');
        if (galaxy) galaxy.restoreVisuals();
      })
      .finally(function () {
        sendBtn.disabled = false;
      });
  }

  sendBtn.addEventListener('click', sendMsg);
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !isComposing) sendMsg();
  });

  newSessionBtn.addEventListener('click', function () {
    stopFlowProgressInstant();
    currentSessionId = '';
    sourcePanel.textContent = '暂无证据';
    btnEvidence.textContent = '证据';
    append('sys', '已新建会话（前端上下文已清空）。');
    agentStatus.textContent = '已新建会话，请输入新问题';
    agentError.textContent = '';
    chartPanel.classList.remove('show');
    if (galaxy) galaxy.restoreVisuals();
  });

  logoutBtn.addEventListener('click', function () {
    localStorage.removeItem('token');
    window.location.href = '/';
  });

  btnEvidence.addEventListener('click', function (e) {
    e.stopPropagation();
    evidencePanel.classList.toggle('open');
  });
  document.addEventListener('click', function (e) {
    if (!evidencePanel.contains(e.target) && e.target !== btnEvidence) evidencePanel.classList.remove('open');
  });
  refreshSourcesBtn.addEventListener('click', function () {
    agentError.textContent = '';
    refreshSessionSources()
      .then(function () {
        agentStatus.textContent = '会话证据已刷新';
      })
      .catch(function (e) {
        agentError.textContent = '刷新证据失败：' + e.message;
      });
  });

  toggleChartBtn.addEventListener('click', function () {
    const collapsed = isChartCollapsed();
    if (collapsed) {
      setChartCollapsed(false, true);
      chartPanel.classList.add('show');
    } else {
      setChartCollapsed(true, true);
      chartPanel.classList.remove('show');
    }
  });
  collapseChartBtn.addEventListener('click', function () {
    const collapsed = isChartCollapsed();
    if (collapsed) {
      setChartCollapsed(false, true);
      chartPanel.classList.add('show');
    } else {
      setChartCollapsed(true, true);
      chartPanel.classList.remove('show');
    }
  });

  if (isChartCollapsed()) {
    chartPanel.classList.remove('show');
    setTimeout(function () {
      if (galaxy) galaxy.restoreVisuals();
    }, 0);
    userCollapsedChartThisSession = false;
  }
  syncChartButtons();
  append('sys', '欢迎使用。你可连续追问，系统会复用当前会话上下文。');
})();
