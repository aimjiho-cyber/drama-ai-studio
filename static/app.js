const state = {
  dramas: [],
  currentDramaId: null,
  currentDrama: null,
  pollTimer: null,
};

const $ = (sel) => document.querySelector(sel);

async function api(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `请求失败 (${res.status})`);
  }
  return data;
}

async function loadHealth() {
  try {
    const h = await api("/api/health");
    const badges = [
      `<span class="badge ${h.gemini_ready ? "ok" : "warn"}">Gemini API: ${
        h.gemini_ready ? `已就绪 (${h.gemini_model})` : "未配置（可用演示模式）"
      }</span>`,
      `<span class="badge ${h.ffmpeg_ready ? "ok" : "warn"}">FFmpeg: ${
        h.ffmpeg_ready ? "已就绪" : "未检测到"
      }</span>`,
      `<span class="badge">渲染并发: ${h.max_render_workers}</span>`,
    ];
    $("#envBadges").innerHTML = badges.join("");
  } catch (e) {
    $("#envBadges").innerHTML = `<span class="badge warn">后端连接异常</span>`;
  }
}

async function loadDramas() {
  const data = await api("/api/dramas");
  state.dramas = data.items || [];
  renderDramaList();
}

function renderDramaList() {
  const box = $("#dramaList");
  if (!state.dramas.length) {
    box.innerHTML = `<div class="empty-tip">暂无剧目，点击右上角新建</div>`;
    return;
  }
  box.innerHTML = state.dramas
    .map(
      (d) => `
      <div class="drama-item ${d.id === state.currentDramaId ? "active" : ""}" data-id="${d.id}">
        <h4>${escapeHtml(d.title)}</h4>
        <small>${escapeHtml(d.genre)} · ${d.episode_count} 集 · ${
          d.has_plan ? "已拆剧" : "未拆剧"
        } · ${d.completed_jobs} 成片</small>
      </div>`
    )
    .join("");

  box.querySelectorAll(".drama-item").forEach((el) => {
    el.addEventListener("click", () => selectDrama(Number(el.dataset.id)));
  });
}

async function selectDrama(dramaId) {
  state.currentDramaId = dramaId;
  renderDramaList();
  const detail = await api(`/api/dramas/${dramaId}`);
  state.currentDrama = detail;

  $("#emptyWorkspace").classList.add("hidden");
  $("#workspaceContent").classList.remove("hidden");

  $("#currentDramaTitle").textContent = detail.title;
  $("#currentDramaMeta").textContent = `${detail.genre} | 默认引导：${detail.cta_text}`;

  renderEpisodes(detail.episodes || []);
  if (detail.analysis_plan) {
    $("#planEditor").value = JSON.stringify(detail.analysis_plan, null, 2);
    $("#planMeta").textContent = `来源：${detail.analysis_source} · 更新于 ${detail.analysis_updated_at}`;
  } else {
    $("#planEditor").value = "";
    $("#planMeta").textContent = "尚未拆剧，请上传分集后点击「开始 AI 拆剧」";
  }

  const nextEp = (detail.episodes || []).length + 1;
  $("#episodeNo").value = nextEp;

  await loadJobs();
}

function renderEpisodes(episodes) {
  const box = $("#episodeList");
  if (!episodes.length) {
    box.innerHTML = `<div class="empty-tip">暂未上传分集视频</div>`;
    return;
  }
  box.innerHTML = episodes
    .map(
      (ep) => `
      <div class="episode-row">
        <span>第 ${ep.episode_no} 集 · ${escapeHtml(ep.filename)}</span>
        <span class="muted">${ep.duration_sec ? ep.duration_sec.toFixed(1) + " 秒" : "时长待探测"}</span>
      </div>`
    )
    .join("");
}

async function loadJobs() {
  if (!state.currentDramaId) return;
  const data = await api(`/api/jobs?drama_id=${state.currentDramaId}`);
  const jobs = data.items || [];
  const box = $("#jobList");
  if (!jobs.length) {
    box.innerHTML = `<div class="empty-tip">暂无渲染任务，去「批量剪辑台」提交任务吧</div>`;
    return;
  }

  const statusLabel = { queued: "排队中", running: "渲染中", completed: "已完成", failed: "失败" };
  const modeLabel = { plot_highlight: "纯剧情高能卡点版", narration_mix: "爽剧解说混剪版" };

  box.innerHTML = jobs
    .map((j) => {
      const actions =
        j.status === "completed"
          ? `<div class="action-row" style="margin-top:8px;">
               <button class="btn btn-primary btn-sm" onclick="openPreview('${encodeURIComponent(
                 j.output_filename
               )}')">在线预览</button>
               <a class="btn btn-secondary btn-sm" href="/api/jobs/${j.id}/download" style="text-decoration:none;">下载 MP4</a>
             </div>`
          : "";
      const errHtml = j.error_msg ? `<div class="job-error">${escapeHtml(j.error_msg)}</div>` : "";
      return `
        <div class="job-item">
          <div class="job-top">
            <strong>#${j.id} · 变体 ${j.variant_index}（${modeLabel[j.mode] || j.mode}）</strong>
            <span class="badge ${j.status === "completed" ? "ok" : j.status === "failed" ? "warn" : ""}">
              ${statusLabel[j.status] || j.status} · ${j.progress}%
            </span>
          </div>
          <div class="muted">${escapeHtml(j.message)} · ${j.updated_at}</div>
          <div class="progress-bar"><div class="progress-fill" style="width:${j.progress}%"></div></div>
          ${actions}
          ${errHtml}
        </div>`;
    })
    .join("");

  const hasActive = jobs.some((j) => j.status === "queued" || j.status === "running");
  clearTimeout(state.pollTimer);
  if (hasActive) {
    state.pollTimer = setTimeout(loadJobs, 2500);
  }
}

window.openPreview = function (encodedFilename) {
  const filename = decodeURIComponent(encodedFilename);
  $("#previewTitle").textContent = filename;
  const video = $("#previewVideo");
  video.src = `/outputs/${encodeURIComponent(filename)}`;
  $("#previewModal").classList.remove("hidden");
  video.play().catch(() => {});
};

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function bindEvents() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const target = btn.dataset.tab;
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
      $(`#tab-${target}`).classList.remove("hidden");
      if (target === "jobs") loadJobs();
    });
  });

  $("#btnOpenCreateDrama").addEventListener("click", () => $("#createDramaModal").classList.remove("hidden"));
  $("#btnCancelDrama").addEventListener("click", () => $("#createDramaModal").classList.add("hidden"));
  $("#createDramaForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const created = await api("/api/dramas", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: $("#newDramaTitle").value,
          genre: $("#newDramaGenre").value,
          description: $("#newDramaDesc").value,
          cta_text: $("#newDramaCta").value,
        }),
      });
      $("#createDramaModal").classList.add("hidden");
      $("#createDramaForm").reset();
      await loadDramas();
      await selectDrama(created.id);
    } catch (err) {
      alert(err.message);
    }
  });

  $("#uploadEpisodeForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.currentDramaId) return;
    const fileInput = $("#episodeFile");
    if (!fileInput.files.length) return;
    const fd = new FormData();
    fd.append("episode_no", $("#episodeNo").value);
    fd.append("file", fileInput.files[0]);

    try {
      await api(`/api/dramas/${state.currentDramaId}/episodes`, { method: "POST", body: fd });
      fileInput.value = "";
      await loadDramas();
      await selectDrama(state.currentDramaId);
    } catch (err) {
      alert(err.message);
    }
  });

  $("#btnRunAnalyze").addEventListener("click", async () => {
    if (!state.currentDramaId) return;
    const statusEl = $("#analyzeStatus");
    statusEl.textContent = "正在压制代理片并调用 Gemini 分析剧情，请稍候...";
    try {
      await api(`/api/dramas/${state.currentDramaId}/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          use_demo_fallback: $("#useDemoFallback").checked,
          custom_instruction: $("#customInstruction").value,
        }),
      });
      statusEl.textContent = "拆剧完成！方案已入库，可直接批量剪辑。";
      await loadDramas();
      await selectDrama(state.currentDramaId);
    } catch (err) {
      statusEl.textContent = `失败：${err.message}`;
    }
  });

  $("#btnSavePlan").addEventListener("click", async () => {
    if (!state.currentDramaId) return;
    try {
      const parsed = JSON.parse($("#planEditor").value);
      await api(`/api/dramas/${state.currentDramaId}/plan`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(parsed),
      });
      alert("拆剧方案已保存！");
      await selectDrama(state.currentDramaId);
    } catch (err) {
      alert("保存失败，请检查 JSON 格式：" + err.message);
    }
  });

  $("#renderMode").addEventListener("change", (e) => {
    $("#narrationOptions").classList.toggle("hidden", e.target.value !== "narration_mix");
  });

  $("#batchRenderForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.currentDramaId) return;
    const statusEl = $("#renderSubmitStatus");
    statusEl.textContent = "正在提交任务队列...";
    try {
      const res = await api("/api/jobs/batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          drama_id: state.currentDramaId,
          mode: $("#renderMode").value,
          variant_count: Number($("#variantCount").value),
          enable_dedup: $("#enableDedup").checked,
          show_top_banner: $("#showTopBanner").checked,
          add_cta_outro: $("#addCtaOutro").checked,
          cta_text: $("#renderCtaText").value,
          tts_voice: $("#ttsVoice").value,
          tts_rate: $("#ttsRate").value,
          original_audio_volume: Number($("#origVolume").value),
        }),
      });
      statusEl.textContent = `已成功提交 ${res.created} 条渲染任务！`;
      document.querySelector('.tab[data-tab="jobs"]').click();
    } catch (err) {
      statusEl.textContent = `提交失败：${err.message}`;
    }
  });

  $("#btnRefreshJobs").addEventListener("click", loadJobs);
  $("#btnClosePreview").addEventListener("click", () => {
    const video = $("#previewVideo");
    video.pause();
    video.src = "";
    $("#previewModal").classList.remove("hidden");
    $("#previewModal").classList.add("hidden");
  });
}

(async function init() {
  bindEvents();
  await loadHealth();
  await loadDramas();
})();
