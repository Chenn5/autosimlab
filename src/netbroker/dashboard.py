from __future__ import annotations

import fnmatch
import io
import json
import re
import shutil
import tempfile
import webbrowser
from dataclasses import asdict
from email.parser import BytesParser
from email.policy import default as email_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote, unquote

from .job_templates import (
    render_generated_script,
    supported_templates,
    template_defaults,
    validate_generated_inputs,
)
from .models import AppConfig, Target
from .orchestrator import NetBroker
from .scheduler import infer_scheduler


EXCLUDED_UPLOAD_FILE_PATTERNS = (
    "*.out",
    "*.err",
    "slurm-*",
    "core*",
    ".DS_Store",
)
EXCLUDED_UPLOAD_DIR_NAMES = {
    "__pycache__",
    ".pytest_cache",
}


class DashboardRequestError(RuntimeError):
    def __init__(self, message: str, *, status: HTTPStatus) -> None:
        super().__init__(message)
        self.status = status


DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>HPC Cluster Kanban</title>
  <style>
    :root {
      --bg: #f4efe6;
      --paper: rgba(255, 251, 245, 0.82);
      --ink: #12252f;
      --muted: #5b6c72;
      --line: rgba(18, 37, 47, 0.12);
      --teal: #0f766e;
      --teal-soft: rgba(15, 118, 110, 0.12);
      --orange: #c2551a;
      --orange-soft: rgba(194, 85, 26, 0.12);
      --gold: #c59a32;
      --shadow: 0 24px 60px rgba(18, 37, 47, 0.12);
      --radius: 22px;
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(15, 118, 110, 0.18), transparent 34%),
        radial-gradient(circle at top right, rgba(197, 154, 50, 0.18), transparent 30%),
        linear-gradient(180deg, #f7f2e9 0%, #efe7da 100%);
      font-family: "Avenir Next", "Gill Sans", "Trebuchet MS", sans-serif;
    }

    .shell {
      min-height: 100vh;
      padding: 28px;
    }

    .hero {
      display: grid;
      grid-template-columns: minmax(0, 1.2fr) minmax(280px, 0.8fr);
      gap: 18px;
      margin-bottom: 18px;
    }

    .hero-card, .panel {
      background: var(--paper);
      border: 1px solid var(--line);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      backdrop-filter: blur(18px);
    }

    .hero-card {
      padding: 28px;
      overflow: hidden;
      position: relative;
    }

    .hero-card::after {
      content: "";
      position: absolute;
      inset: auto -60px -90px auto;
      width: 220px;
      height: 220px;
      background: radial-gradient(circle, rgba(15, 118, 110, 0.16), transparent 65%);
      border-radius: 50%;
    }

    .eyebrow {
      display: inline-block;
      padding: 6px 11px;
      border-radius: 999px;
      background: var(--teal-soft);
      color: var(--teal);
      font-size: 12px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      font-weight: 700;
    }

    h1, h2, h3 {
      margin: 0;
      font-family: "Iowan Old Style", "Palatino Linotype", "Book Antiqua", serif;
      letter-spacing: -0.03em;
    }

    h1 {
      margin-top: 14px;
      font-size: clamp(2rem, 4vw, 4.2rem);
      line-height: 0.95;
      max-width: 12ch;
    }

    .hero-copy {
      margin-top: 12px;
      max-width: 56ch;
      color: var(--muted);
      font-size: 15px;
      line-height: 1.65;
    }

    .hero-meta {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 18px;
    }

    .hero-chip {
      padding: 10px 12px;
      border-radius: 14px;
      border: 1px solid var(--line);
      background: rgba(255, 255, 255, 0.55);
      font-size: 13px;
      color: var(--muted);
    }

    .toolbar {
      padding: 24px;
      display: grid;
      gap: 14px;
      align-content: start;
    }

    .toolbar-row {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      align-items: center;
    }

    .button {
      appearance: none;
      border: none;
      border-radius: 14px;
      padding: 11px 14px;
      background: var(--ink);
      color: #fff;
      font-weight: 700;
      cursor: pointer;
    }

    .button.secondary {
      background: rgba(18, 37, 47, 0.08);
      color: var(--ink);
    }

    .status-pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 12px;
      border-radius: 999px;
      background: rgba(18, 37, 47, 0.08);
      color: var(--muted);
      font-size: 13px;
      font-weight: 600;
    }

    .status-pill.ok {
      background: var(--teal-soft);
      color: var(--teal);
    }

    .status-pill.warn {
      background: var(--orange-soft);
      color: var(--orange);
    }

    .layout {
      display: grid;
      grid-template-columns: 280px minmax(0, 1fr);
      gap: 18px;
    }

    .rail {
      padding: 16px;
      display: grid;
      gap: 12px;
      align-content: start;
    }

    .target-card {
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 14px;
      background: rgba(255, 255, 255, 0.52);
      cursor: pointer;
      transition: transform 160ms ease, border-color 160ms ease, background 160ms ease;
    }

    .target-card:hover {
      transform: translateY(-2px);
      border-color: rgba(15, 118, 110, 0.35);
    }

    .target-card.active {
      background: linear-gradient(135deg, rgba(15, 118, 110, 0.14), rgba(255, 255, 255, 0.76));
      border-color: rgba(15, 118, 110, 0.45);
    }

    .target-name {
      font-weight: 800;
      font-size: 16px;
    }

    .target-meta {
      margin-top: 6px;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.45;
    }

    .content {
      display: grid;
      gap: 18px;
    }

    .summary-grid, .recommend-grid, .bucket-grid {
      display: grid;
      gap: 14px;
    }

    .summary-grid {
      grid-template-columns: repeat(5, minmax(0, 1fr));
    }

    .recommend-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .bucket-grid {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }

    .panel {
      padding: 18px;
    }

    .panel-head {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: baseline;
      margin-bottom: 14px;
    }

    .panel-kicker {
      color: var(--muted);
      font-size: 13px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-weight: 700;
    }

    .metric-card, .rec-card, .bucket-card {
      border: 1px solid var(--line);
      border-radius: 18px;
      background: rgba(255, 255, 255, 0.58);
      padding: 16px;
    }

    .metric-value {
      font-family: "Iowan Old Style", "Palatino Linotype", serif;
      font-size: clamp(1.8rem, 3vw, 2.7rem);
      line-height: 1;
      margin-top: 10px;
    }

    .metric-label, .rec-label, .bucket-label {
      color: var(--muted);
      font-size: 13px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }

    .rec-queue {
      margin-top: 12px;
      font-size: 28px;
      font-weight: 800;
    }

    .rec-copy {
      margin-top: 8px;
      color: var(--muted);
      line-height: 1.55;
      font-size: 14px;
    }

    .bucket-body {
      margin-top: 12px;
      color: var(--ink);
      line-height: 1.6;
      font-size: 14px;
      word-break: break-word;
    }

    table {
      width: 100%;
      border-collapse: collapse;
    }

    th, td {
      text-align: left;
      padding: 12px 10px;
      border-bottom: 1px solid var(--line);
      vertical-align: top;
      font-size: 14px;
    }

    th {
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-size: 12px;
    }

    .queue-tag {
      display: inline-block;
      padding: 6px 10px;
      border-radius: 999px;
      background: rgba(18, 37, 47, 0.08);
      font-size: 12px;
      font-weight: 700;
    }

    .submission-bar {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
    }

    .submission-item {
      border: 1px solid var(--line);
      border-radius: 16px;
      background: rgba(255, 255, 255, 0.58);
      padding: 14px;
    }

    .submission-value {
      margin-top: 8px;
      font-weight: 800;
      font-size: 16px;
      word-break: break-word;
    }

    .submit-grid {
      display: grid;
      grid-template-columns: 1.1fr 0.9fr;
      gap: 14px;
    }

    .submit-card {
      border: 1px solid var(--line);
      border-radius: 18px;
      background: rgba(255, 255, 255, 0.58);
      padding: 16px;
    }

    .form-grid {
      display: grid;
      gap: 12px;
    }

    .form-label {
      display: grid;
      gap: 6px;
      color: var(--muted);
      font-size: 13px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }

    .text-input, .select-input, .file-input {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 14px;
      background: rgba(255, 255, 255, 0.76);
      color: var(--ink);
      padding: 12px 13px;
      font-size: 14px;
      font-family: inherit;
    }

    .submit-actions {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      align-items: center;
    }

    .submit-note {
      color: var(--muted);
      font-size: 13px;
      line-height: 1.55;
    }

    .submit-result {
      margin-top: 12px;
      border-radius: 16px;
      padding: 14px;
      border: 1px solid var(--line);
      background: rgba(15, 118, 110, 0.08);
      white-space: pre-wrap;
      word-break: break-word;
      font-size: 14px;
      line-height: 1.6;
    }

    .muted {
      color: var(--muted);
    }

    .hidden {
      display: none !important;
    }

    @media (max-width: 1100px) {
      .hero, .layout { grid-template-columns: 1fr; }
      .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .recommend-grid, .bucket-grid, .submission-bar, .submit-grid { grid-template-columns: 1fr; }
    }

    @media (max-width: 700px) {
      .shell { padding: 14px; }
      .summary-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <section class="hero">
      <div class="hero-card">
        <span class="eyebrow">HPC Cluster Kanban</span>
        <h1>先看队列和节点，再决定把作业投到哪里。</h1>
        <p class="hero-copy">这个看板把 CLI 用的同一份调度快照转换成面向提交决策的视图：当前哪些资源可用、哪些节点是 CPU 或 GPU、如果现在要提交或者所有资源都满了时应该排到哪里。</p>
        <div class="hero-meta">
          <div class="hero-chip">本地看板</div>
          <div class="hero-chip">感知 VPN 状态</div>
          <div class="hero-chip">为自动提交预留数据层</div>
        </div>
      </div>
      <div class="hero-card toolbar">
        <div class="toolbar-row">
          <button id="refreshButton" class="button">刷新快照</button>
          <button id="autoButton" class="button secondary">自动刷新：开启</button>
        </div>
        <div class="toolbar-row">
          <span id="statusPill" class="status-pill">{{INITIAL_STATUS}}</span>
        </div>
        <div class="toolbar-row muted" id="lastUpdated">{{INITIAL_LAST_UPDATED}}</div>
        <div class="toolbar-row muted" id="clientError"></div>
      </div>
    </section>

    <section class="layout">
      <aside class="panel rail">
        <div class="panel-head">
          <div>
            <div class="panel-kicker">目标集群</div>
            <h2>集群列表</h2>
          </div>
        </div>
        <div id="targetRail">{{INITIAL_TARGET_RAIL}}</div>
      </aside>

      <main class="content">
        <section class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">总览</div>
              <h2 id="overviewTitle">{{INITIAL_OVERVIEW_TITLE}}</h2>
            </div>
            <div id="overviewMeta" class="muted">{{INITIAL_OVERVIEW_META}}</div>
          </div>
          <div class="summary-grid" id="summaryGrid">{{INITIAL_SUMMARY}}</div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">节点视图</div>
              <h2>当前有哪些硬件资源</h2>
            </div>
          </div>
          <div class="bucket-grid" id="bucketGrid">{{INITIAL_BUCKETS}}</div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">投递决策</div>
              <h2>现在投哪里，满了排哪里</h2>
            </div>
          </div>
          <div class="recommend-grid" id="recommendGrid">{{INITIAL_RECOMMENDATIONS}}</div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">网页提交</div>
              <h2>上传本地任务目录并直接提交</h2>
            </div>
          </div>
          <div class="submit-grid">
            <div class="submit-card">
              <div class="form-grid">
                <label class="form-label">
                  本地任务目录
                  <input id="folderInput" class="file-input" type="file" webkitdirectory multiple>
                </label>
                <label class="form-label">
                  任务名
                  <input id="jobNameInput" class="text-input" type="text" placeholder="默认使用目录名">
                </label>
                <label class="form-label">
                  提交队列
                  <select id="queueSelect" class="select-input"></select>
                </label>
                <div class="submit-actions">
                  <button id="submitButton" class="button">上传并提交</button>
                  <span id="submitStatus" class="status-pill">等待任务目录</span>
                </div>
                <div class="submit-note">第一版使用现成目录提交：目录根部放 `job.pbs` 或 `job.slurm`，系统会先上传，再按当前推荐队列提交，你也可以手动改队列。</div>
              </div>
            </div>
            <div class="submit-card">
              <div class="form-grid">
                <div class="form-label">目标集群<div id="submitTargetPreview" class="submission-value">-</div></div>
                <div class="form-label">调度器<div id="submitSchedulerPreview" class="submission-value">-</div></div>
                <div class="form-label">远端根目录<div id="submitRootPreview" class="submission-value">-</div></div>
                <div class="form-label">默认推荐队列<div id="submitQueuePreview" class="submission-value">-</div></div>
                <div id="submitResult" class="submit-result hidden"></div>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">模板生成提交</div>
              <h2>只上传输入文件，由系统生成 PBS 脚本</h2>
            </div>
          </div>
          <div class="submit-grid">
            <div class="submit-card">
              <div class="form-grid">
                <label class="form-label">
                  软件模板
                  <select id="templateSoftwareSelect" class="select-input"></select>
                </label>
                <label class="form-label">
                  本地输入目录
                  <input id="templateFolderInput" class="file-input" type="file" webkitdirectory multiple>
                </label>
                <label class="form-label">
                  任务名
                  <input id="templateJobNameInput" class="text-input" type="text" placeholder="默认使用目录名">
                </label>
                <label class="form-label">
                  主输入文件（CP2K）
                  <select id="templateInputFileSelect" class="select-input"></select>
                </label>
                <label class="form-label">
                  提交队列
                  <select id="templateQueueSelect" class="select-input"></select>
                </label>
                <label class="form-label">
                  CPU 数 / PPN
                  <input id="templatePpnInput" class="text-input" type="number" min="1" step="1">
                </label>
                <label class="form-label">
                  Walltime
                  <input id="templateWalltimeInput" class="text-input" type="text" placeholder="例如 24:00:00">
                </label>
                <div class="submit-actions">
                  <button id="templateSubmitButton" class="button">生成脚本并提交</button>
                  <span id="templateSubmitStatus" class="status-pill">等待模板选择</span>
                </div>
                <div id="templateNotes" class="submit-note">当前目标如果支持 CP2K / VASP，会在这里显示模板说明和必需输入文件。</div>
              </div>
            </div>
            <div class="submit-card">
              <div class="form-grid">
                <div class="form-label">目标集群<div id="templateTargetPreview" class="submission-value">-</div></div>
                <div class="form-label">调度器<div id="templateSchedulerPreview" class="submission-value">-</div></div>
                <div class="form-label">远端根目录<div id="templateRootPreview" class="submission-value">-</div></div>
                <div class="form-label">推荐队列<div id="templateQueuePreview" class="submission-value">-</div></div>
                <div class="form-label">推荐配置<div id="templateDefaultsPreview" class="submission-value">-</div></div>
                <div id="templateSubmitResult" class="submit-result hidden"></div>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">提交准备</div>
              <h2>为下一步自动提交做准备</h2>
            </div>
          </div>
          <div class="submission-bar" id="submissionBar">{{INITIAL_SUBMISSION_BAR}}</div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">队列详情</div>
              <h2>每个队列挂了哪些节点、积压了多少作业</h2>
            </div>
          </div>
          <div style="overflow:auto;">
            <table>
              <thead>
                <tr>
                  <th>队列</th>
                  <th>类型</th>
                  <th>作业</th>
                  <th>节点</th>
                  <th>成员节点</th>
                </tr>
              </thead>
              <tbody id="queueTable">{{INITIAL_QUEUE_TABLE}}</tbody>
            </table>
          </div>
        </section>
      </main>
    </section>
  </div>

  <script>
    const state = {
      targets: [],
      selectedTarget: null,
      currentPayload: null,
      autoRefresh: true,
      timer: null,
    };

    const targetRail = document.getElementById("targetRail");
    const refreshButton = document.getElementById("refreshButton");
    const autoButton = document.getElementById("autoButton");
    const statusPill = document.getElementById("statusPill");
    const lastUpdated = document.getElementById("lastUpdated");
    const clientError = document.getElementById("clientError");
    const overviewTitle = document.getElementById("overviewTitle");
    const overviewMeta = document.getElementById("overviewMeta");
    const summaryGrid = document.getElementById("summaryGrid");
    const bucketGrid = document.getElementById("bucketGrid");
    const recommendGrid = document.getElementById("recommendGrid");
    const submissionBar = document.getElementById("submissionBar");
    const queueTable = document.getElementById("queueTable");
    const folderInput = document.getElementById("folderInput");
    const jobNameInput = document.getElementById("jobNameInput");
    const queueSelect = document.getElementById("queueSelect");
    const submitButton = document.getElementById("submitButton");
    const submitStatus = document.getElementById("submitStatus");
    const submitTargetPreview = document.getElementById("submitTargetPreview");
    const submitSchedulerPreview = document.getElementById("submitSchedulerPreview");
    const submitRootPreview = document.getElementById("submitRootPreview");
    const submitQueuePreview = document.getElementById("submitQueuePreview");
    const submitResult = document.getElementById("submitResult");
    const templateSoftwareSelect = document.getElementById("templateSoftwareSelect");
    const templateFolderInput = document.getElementById("templateFolderInput");
    const templateJobNameInput = document.getElementById("templateJobNameInput");
    const templateInputFileSelect = document.getElementById("templateInputFileSelect");
    const templateQueueSelect = document.getElementById("templateQueueSelect");
    const templatePpnInput = document.getElementById("templatePpnInput");
    const templateWalltimeInput = document.getElementById("templateWalltimeInput");
    const templateSubmitButton = document.getElementById("templateSubmitButton");
    const templateSubmitStatus = document.getElementById("templateSubmitStatus");
    const templateNotes = document.getElementById("templateNotes");
    const templateTargetPreview = document.getElementById("templateTargetPreview");
    const templateSchedulerPreview = document.getElementById("templateSchedulerPreview");
    const templateRootPreview = document.getElementById("templateRootPreview");
    const templateQueuePreview = document.getElementById("templateQueuePreview");
    const templateDefaultsPreview = document.getElementById("templateDefaultsPreview");
    const templateSubmitResult = document.getElementById("templateSubmitResult");

    function setStatus(text, kind = "") {
      statusPill.textContent = text;
      statusPill.className = "status-pill" + (kind ? " " + kind : "");
    }

    function setClientError(text) {
      clientError.textContent = text || "";
    }

    lastUpdated.textContent = "前端脚本已加载，准备请求数据...";
    setClientError("");

    function renderTargets() {
      targetRail.innerHTML = "";
      state.targets.forEach((target) => {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "target-card" + (target.name === state.selectedTarget ? " active" : "");
        card.innerHTML = `
          <div class="target-name">${escapeHtml(target.name)}</div>
          <div class="target-meta">${escapeHtml(target.description || "HPC 集群")}<br>${escapeHtml(target.scheduler.toUpperCase())} · ${escapeHtml(target.vpn_profile)} · ${escapeHtml(target.submit_command || "-")}</div>
        `;
        card.addEventListener("click", () => {
          state.selectedTarget = target.name;
          renderTargets();
          loadSnapshot();
        });
        targetRail.appendChild(card);
      });
    }

    function metricCard(label, value, caption) {
      return `
        <article class="metric-card">
          <div class="metric-label">${escapeHtml(label)}</div>
          <div class="metric-value">${escapeHtml(String(value))}</div>
          <div class="muted" style="margin-top:10px;">${escapeHtml(caption)}</div>
        </article>
      `;
    }

    function bucketCard(label, names) {
      return `
        <article class="bucket-card">
          <div class="bucket-label">${escapeHtml(label)}</div>
          <div class="bucket-body">${escapeHtml(renderNames(names))}</div>
        </article>
      `;
    }

    function recommendationCard(title, recommendation, tone) {
      const queue = recommendation && recommendation.queue ? recommendation.queue : "-";
      const reason = recommendation && recommendation.reason ? humanizeReason(recommendation.reason) : "暂无建议";
      return `
        <article class="rec-card" style="border-color:${tone}; box-shadow: inset 0 0 0 1px ${tone}22;">
          <div class="rec-label">${escapeHtml(title)}</div>
          <div class="rec-queue">${escapeHtml(queue)}</div>
          <div class="rec-copy">${escapeHtml(reason)}</div>
        </article>
      `;
    }

    function renderSnapshot(payload) {
      state.currentPayload = payload;
      const target = payload.target;
      const resources = payload.resources;
      const submission = payload.submission_context;
      const ensure = payload.ensure;

      overviewTitle.textContent = target.name;
      overviewMeta.textContent = `${target.scheduler.toUpperCase()} · ${target.vpn_profile} · ${target.submit_command || "-"}`;

      if (!ensure.ok || !resources) {
        summaryGrid.innerHTML = metricCard("VPN / 访问", "受阻", ensure.message || "当前无法连到目标集群");
        bucketGrid.innerHTML = bucketCard("原因", [ensure.message || "暂时拿不到快照"]);
        recommendGrid.innerHTML = recommendationCard("需要先处理", {queue: "-", reason: ensure.message || "请先修复连通性"}, "#c2551a");
        submissionBar.innerHTML = "";
        queueTable.innerHTML = "";
        renderSubmitPanel(payload);
        renderTemplatePanel(payload);
        setStatus("VPN 或可达性检查失败", "warn");
        return;
      }

      const allNodes = resources.nodes.map((node) => node.name);
      const cpuNodes = resources.nodes.filter((node) => node.cpus_total > 0).map((node) => node.name);
      const cpuOnlyNodes = resources.nodes.filter((node) => node.cpus_total > 0 && node.gpus_total === 0).map((node) => node.name);
      const gpuNodes = resources.nodes.filter((node) => node.gpus_total > 0).map((node) => node.name);
      const hybridNodes = resources.nodes.filter((node) => node.cpus_total > 0 && node.gpus_total > 0).map((node) => node.name);
      const idleNodes = resources.nodes.filter((node) => node.idle).map((node) => node.name);
      const mixedNodes = resources.nodes.filter((node) => node.mixed).map((node) => node.name);
      const busyNodes = resources.nodes.filter((node) => node.available && !node.idle && !node.mixed).map((node) => node.name);

      const activeQueues = resources.queues.filter((queue) => queue.idle_nodes + queue.mixed_nodes > 0).length;
      const bestNow = findRecommendation(resources.recommendations, "any");
      const bestFallback = findRecommendation(resources.fallbacks, "any");

      summaryGrid.innerHTML = [
        metricCard("队列", resources.queues.length, "当前调度器可见的队列 / 分区"),
        metricCard("节点", allNodes.length, "这个目标下当前识别到的全部节点"),
        metricCard("空闲", idleNodes.length, "现在就能直接使用的节点"),
        metricCard("GPU", gpuNodes.length, "带 GPU 资源的节点"),
        metricCard("现在最优", bestNow && bestNow.queue ? bestNow.queue : "-", `当前有 ${activeQueues} 个队列仍有可用空间`),
      ].join("");

      bucketGrid.innerHTML = [
        bucketCard("队列", resources.queues.map((queue) => queue.name)),
        bucketCard("全部节点", allNodes),
        bucketCard("CPU 节点", cpuNodes),
        bucketCard("纯 CPU 节点", cpuOnlyNodes),
        bucketCard("GPU 节点", gpuNodes),
        bucketCard("CPU+GPU 节点", hybridNodes),
        bucketCard("空闲节点", idleNodes),
        bucketCard("Mixed 节点", mixedNodes),
        bucketCard("忙碌节点", busyNodes),
      ].join("");

      recommendGrid.innerHTML = [
        recommendationCard("现在最适合投到哪里", bestNow, "#0f766e"),
        recommendationCard("如果都满了排哪里", bestFallback, "#c2551a"),
      ].join("");

      submissionBar.innerHTML = [
        submissionItem("目标", submission.target),
        submissionItem("调度器", submission.scheduler.toUpperCase()),
        submissionItem("提交命令", submission.submit_command || "-"),
        submissionItem("建议队列", submission.recommended_now.queue || "-"),
      ].join("");

      queueTable.innerHTML = resources.queues.map((queue) => {
        const members = resources.nodes.filter((node) => node.queues.includes(queue.name)).map((node) => node.name);
        return `
          <tr>
            <td><strong>${escapeHtml(queue.name)}</strong></td>
            <td><span class="queue-tag">${escapeHtml(queueType(queue))}</span></td>
            <td>${escapeHtml(`${queue.running_jobs} running / ${queue.queued_jobs} queued`)}</td>
            <td>${escapeHtml(`${queue.total_nodes} total / ${queue.idle_nodes} idle / ${queue.mixed_nodes} mixed / ${queue.busy_nodes} busy`)}</td>
            <td>${escapeHtml(renderNames(members))}</td>
          </tr>
        `;
      }).join("");

      renderSubmitPanel(payload);
      renderTemplatePanel(payload);
      setStatus("快照已更新", "ok");
    }

    function submissionItem(label, value) {
      return `
        <article class="submission-item">
          <div class="metric-label">${escapeHtml(label)}</div>
          <div class="submission-value">${escapeHtml(String(value))}</div>
        </article>
      `;
    }

    function renderSubmitPanel(payload) {
      const target = payload.target || {};
      const resources = payload.resources;
      const submission = payload.submission_context || {};
      const recommended = submission.recommended_now || {};
      const queueOptions = resources ? resources.queues.map((queue) => queue.name) : [];

      submitTargetPreview.textContent = target.name || "-";
      submitSchedulerPreview.textContent = submission.scheduler ? submission.scheduler.toUpperCase() : "-";
      submitRootPreview.textContent = target.submit_root || "未配置";
      submitQueuePreview.textContent = recommended.queue || "-";

      queueSelect.innerHTML = "";
      if (queueOptions.length === 0) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "当前没有可选队列";
        queueSelect.appendChild(option);
      } else {
        queueOptions.forEach((name) => {
          const option = document.createElement("option");
          option.value = name;
          option.textContent = name;
          queueSelect.appendChild(option);
        });
      }
      if (recommended.queue && queueOptions.includes(recommended.queue)) {
        queueSelect.value = recommended.queue;
      }

      const disabled = !payload.ensure.ok || !resources || !target.submit_root;
      queueSelect.disabled = disabled;
      folderInput.disabled = disabled;
      jobNameInput.disabled = disabled;
      submitButton.disabled = disabled;
      setSubmitStatus(
        disabled
          ? (!target.submit_root ? "目标未配置远端提交目录" : "等待目标可达后再提交")
          : "等待任务目录",
        disabled ? "warn" : "",
      );
    }

    function renderTemplatePanel(payload) {
      const target = payload.target || {};
      const resources = payload.resources;
      const templates = payload.generated_templates || [];
      const disabled = !payload.ensure.ok || !resources || templates.length === 0 || !target.submit_root;

      templateTargetPreview.textContent = target.name || "-";
      templateSchedulerPreview.textContent = target.scheduler ? target.scheduler.toUpperCase() : "-";
      templateRootPreview.textContent = target.submit_root || "未配置";

      templateSoftwareSelect.innerHTML = "";
      if (templates.length === 0) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "当前目标暂无模板";
        templateSoftwareSelect.appendChild(option);
      } else {
        templates.forEach((item) => {
          const option = document.createElement("option");
          option.value = item.software;
          option.textContent = item.software.toUpperCase();
          templateSoftwareSelect.appendChild(option);
        });
      }

      templateSoftwareSelect.disabled = disabled;
      templateFolderInput.disabled = disabled;
      templateJobNameInput.disabled = disabled;
      templateInputFileSelect.disabled = disabled;
      templateQueueSelect.disabled = disabled;
      templatePpnInput.disabled = disabled;
      templateWalltimeInput.disabled = disabled;
      templateSubmitButton.disabled = disabled;

      if (disabled) {
        setTemplateSubmitStatus(
          templates.length === 0
            ? "当前目标暂无可用模板"
            : (!target.submit_root ? "目标未配置远端提交目录" : "等待目标可达后再提交"),
          "warn",
        );
        templateNotes.textContent = "只有支持的软件模板才会显示在这里。当前已知支持：zstu_grjin 的 CP2K / VASP，zstu_zqjiang 的 CP2K。";
      } else {
        setTemplateSubmitStatus("等待输入目录", "");
      }

      syncTemplateForm(payload);
    }

    function syncTemplateForm(payload) {
      const templates = payload.generated_templates || [];
      const resources = payload.resources;
      const selected = templates.find((item) => item.software === templateSoftwareSelect.value) || templates[0];
      templateQueueSelect.innerHTML = "";
      if (resources) {
        resources.queues.forEach((queue) => {
          const option = document.createElement("option");
          option.value = queue.name;
          option.textContent = queue.name;
          templateQueueSelect.appendChild(option);
        });
      }
      if (!selected) {
        templateNotes.textContent = "当前目标暂无模板。";
        templateQueuePreview.textContent = "-";
        templateDefaultsPreview.textContent = "-";
        return;
      }
      if (selected.recommended_queue) {
        templateQueueSelect.value = selected.recommended_queue;
      }
      templatePpnInput.value = String(selected.default_ppn || "");
      templateWalltimeInput.value = selected.recommended_walltime || "";
      templateQueuePreview.textContent = selected.recommended_queue || "-";
      templateDefaultsPreview.textContent = `ppn=${selected.default_ppn}${selected.recommended_walltime ? ` / walltime=${selected.recommended_walltime}` : ""}`;
      const requiredText = selected.required_files.length > 0 ? `必需文件：${selected.required_files.join(", ")}` : "必需文件：无固定清单";
      const inputText = selected.input_extensions.length > 0 ? `主输入：${selected.input_extensions.join(", ")}` : "主输入：自动使用标准文件";
      templateNotes.textContent = `${selected.notes} ${requiredText}。${inputText}。`;
      syncTemplateInputFiles(selected);
    }

    function syncTemplateInputFiles(selectedTemplate) {
      const files = Array.from(templateFolderInput.files || []);
      const needsInput = selectedTemplate && selectedTemplate.input_extensions && selectedTemplate.input_extensions.length > 0;
      templateInputFileSelect.innerHTML = "";
      if (!needsInput) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "当前模板无需额外选择";
        templateInputFileSelect.appendChild(option);
        templateInputFileSelect.disabled = true;
        return;
      }
      const options = files
        .map((file) => file.webkitRelativePath || file.name)
        .filter((name) => selectedTemplate.input_extensions.some((ext) => name.toLowerCase().endsWith(ext)));
      if (options.length === 0) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "当前目录里没有可用输入文件";
        templateInputFileSelect.appendChild(option);
        templateInputFileSelect.disabled = false;
        return;
      }
      options.forEach((name) => {
        const option = document.createElement("option");
        option.value = name.split("/").slice(1).join("/") || name;
        option.textContent = option.value;
        templateInputFileSelect.appendChild(option);
      });
      templateInputFileSelect.disabled = false;
    }

    function setTemplateSubmitStatus(text, kind = "") {
      templateSubmitStatus.textContent = text;
      templateSubmitStatus.className = "status-pill" + (kind ? " " + kind : "");
    }

    function renderTemplateSubmitResult(payload, isError = false) {
      templateSubmitResult.classList.remove("hidden");
      templateSubmitResult.style.background = isError ? "rgba(194, 85, 26, 0.08)" : "rgba(15, 118, 110, 0.08)";
      templateSubmitResult.textContent = payload;
    }

    function setSubmitStatus(text, kind = "") {
      submitStatus.textContent = text;
      submitStatus.className = "status-pill" + (kind ? " " + kind : "");
    }

    function renderSubmitResult(payload, isError = false) {
      submitResult.classList.remove("hidden");
      submitResult.style.background = isError ? "rgba(194, 85, 26, 0.08)" : "rgba(15, 118, 110, 0.08)";
      submitResult.textContent = payload;
    }

    function findRecommendation(items, resource) {
      return (items || []).find((item) => item.resource === resource) || null;
    }

    function queueType(queue) {
      if (queue.supports_hybrid) return "CPU+GPU";
      if (queue.supports_gpu) return "GPU";
      if (queue.cpu_only_nodes > 0) return "纯 CPU";
      if (queue.supports_cpu) return "CPU";
      return "未知";
    }

    function renderNames(names) {
      if (!names || names.length === 0) return "-";
      if (names.length <= 10) return names.join(", ");
      return `${names.slice(0, 10).join(", ")}，...（另有 ${names.length - 10} 个）`;
    }

    function escapeHtml(value) {
      const replacements = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      };
      return String(value).replace(/[&<>"']/g, (char) => replacements[char] || char);
    }

    async function loadTargets() {
      const response = await fetch("/api/targets");
      const payload = await response.json();
      state.targets = payload.targets || [];
      if (!state.selectedTarget && state.targets.length > 0) {
        state.selectedTarget = state.targets[0].name;
      }
      renderTargets();
    }

    async function loadSnapshot() {
      if (!state.selectedTarget) return;
      setStatus("正在刷新快照...", "");
      lastUpdated.textContent = "加载中...";
      try {
        const response = await fetch(`/api/targets/${encodeURIComponent(state.selectedTarget)}/snapshot`);
        const payload = await response.json();
        renderSnapshot(payload);
        setClientError("");
        const stamp = new Date().toLocaleString();
        lastUpdated.textContent = `最近更新时间：${stamp}`;
      } catch (error) {
        setStatus("看板请求失败", "warn");
        setClientError(`前端错误：${String(error)}`);
        lastUpdated.textContent = String(error);
      }
    }

    function deriveFolderName(files) {
      if (!files || files.length === 0) return "";
      const first = files[0].webkitRelativePath || files[0].name;
      const parts = first.split("/").filter(Boolean);
      if (parts.length > 1) return parts[0];
      return files[0].name.replace(/\\.[^.]+$/, "");
    }

    async function submitUploadedTask() {
      if (!state.currentPayload || !state.selectedTarget) return;
      const files = Array.from(folderInput.files || []);
      if (files.length === 0) {
        setSubmitStatus("请先选择本地任务目录", "warn");
        renderSubmitResult("没有可上传的文件。", true);
        return;
      }
      const formData = new FormData();
      for (const file of files) {
        const relativePath = file.webkitRelativePath || file.name;
        formData.append("files", file, relativePath);
      }
      const jobName = jobNameInput.value.trim();
      if (jobName) {
        formData.append("job_name", jobName);
      }
      if (queueSelect.value) {
        formData.append("queue", queueSelect.value);
      }

      submitButton.disabled = true;
      setSubmitStatus("正在上传并提交...", "");
      renderSubmitResult("正在创建远端目录、上传文件并提交作业，请稍候。");
      try {
        const response = await fetch(`/api/targets/${encodeURIComponent(state.selectedTarget)}/submit`, {
          method: "POST",
          body: formData,
        });
        const payload = await response.json();
        if (!response.ok) {
          throw new Error(payload.error || "提交失败");
        }
        setSubmitStatus("提交成功", "ok");
        renderSubmitResult(
          [
            `Job ID: ${payload.job_id}`,
            `队列: ${payload.queue}`,
            `任务名: ${payload.job_name}`,
            `远端目录: ${payload.remote_dir}`,
            `提交命令: ${payload.submit_command}`,
          ].join("\n")
        );
        await loadSnapshot();
      } catch (error) {
        setSubmitStatus("提交失败", "warn");
        renderSubmitResult(String(error), true);
      } finally {
        submitButton.disabled = false;
      }
    }

    async function submitGeneratedTask() {
      if (!state.currentPayload || !state.selectedTarget) return;
      const files = Array.from(templateFolderInput.files || []);
      if (files.length === 0) {
        setTemplateSubmitStatus("请先选择输入目录", "warn");
        renderTemplateSubmitResult("没有可上传的输入文件。", true);
        return;
      }
      const software = templateSoftwareSelect.value;
      if (!software) {
        setTemplateSubmitStatus("请先选择软件模板", "warn");
        renderTemplateSubmitResult("当前没有可用模板。", true);
        return;
      }

      const formData = new FormData();
      for (const file of files) {
        const relativePath = file.webkitRelativePath || file.name;
        formData.append("files", file, relativePath);
      }
      formData.append("software", software);
      if (templateJobNameInput.value.trim()) {
        formData.append("job_name", templateJobNameInput.value.trim());
      }
      if (templateQueueSelect.value) {
        formData.append("queue", templateQueueSelect.value);
      }
      if (templatePpnInput.value.trim()) {
        formData.append("ppn", templatePpnInput.value.trim());
      }
      if (templateWalltimeInput.value.trim()) {
        formData.append("walltime", templateWalltimeInput.value.trim());
      }
      if (!templateInputFileSelect.disabled && templateInputFileSelect.value) {
        formData.append("input_file", templateInputFileSelect.value);
      }

      templateSubmitButton.disabled = true;
      setTemplateSubmitStatus("正在生成脚本并提交...", "");
      renderTemplateSubmitResult("正在根据模板生成脚本、上传文件并提交作业，请稍候。");
      try {
        const response = await fetch(`/api/targets/${encodeURIComponent(state.selectedTarget)}/submit-generated`, {
          method: "POST",
          body: formData,
        });
        const payload = await response.json();
        if (!response.ok) {
          throw new Error(payload.error || "模板提交失败");
        }
        setTemplateSubmitStatus("提交成功", "ok");
        renderTemplateSubmitResult(
          [
            `软件: ${payload.software}`,
            `Job ID: ${payload.job_id}`,
            `队列: ${payload.queue}`,
            `PPN: ${payload.ppn}`,
            `Walltime: ${payload.walltime || "-"}`,
            `远端目录: ${payload.remote_dir}`,
            `提交命令: ${payload.submit_command}`,
          ].join("\n")
        );
        await loadSnapshot();
      } catch (error) {
        setTemplateSubmitStatus("提交失败", "warn");
        renderTemplateSubmitResult(String(error), true);
      } finally {
        templateSubmitButton.disabled = false;
      }
    }

    function syncAutoButton() {
      autoButton.textContent = `自动刷新：${state.autoRefresh ? "开启" : "关闭"}`;
    }

    function installTimer() {
      if (state.timer) {
        clearInterval(state.timer);
        state.timer = null;
      }
      if (state.autoRefresh) {
        state.timer = window.setInterval(loadSnapshot, 30000);
      }
      syncAutoButton();
    }

    refreshButton.addEventListener("click", loadSnapshot);
    autoButton.addEventListener("click", () => {
      state.autoRefresh = !state.autoRefresh;
      installTimer();
    });
    folderInput.addEventListener("change", () => {
      const derived = deriveFolderName(folderInput.files);
      if (!jobNameInput.value.trim() && derived) {
        jobNameInput.value = derived;
      }
      if ((folderInput.files || []).length > 0) {
        setSubmitStatus(`已选 ${folderInput.files.length} 个文件`, "");
      }
    });
    templateSoftwareSelect.addEventListener("change", () => {
      if (state.currentPayload) {
        syncTemplateForm(state.currentPayload);
      }
    });
    templateFolderInput.addEventListener("change", () => {
      const derived = deriveFolderName(templateFolderInput.files);
      if (!templateJobNameInput.value.trim() && derived) {
        templateJobNameInput.value = derived;
      }
      if (state.currentPayload) {
        syncTemplateForm(state.currentPayload);
      }
      if ((templateFolderInput.files || []).length > 0) {
        setTemplateSubmitStatus(`已选 ${templateFolderInput.files.length} 个文件`, "");
      }
    });
    submitButton.addEventListener("click", submitUploadedTask);
    templateSubmitButton.addEventListener("click", submitGeneratedTask);

    window.addEventListener("error", (event) => {
      setStatus("前端脚本异常", "warn");
      setClientError(`脚本错误：${event.message}`);
    });

    window.addEventListener("unhandledrejection", (event) => {
      setStatus("前端脚本异常", "warn");
      setClientError(`Promise 错误：${String(event.reason)}`);
    });

    async function boot() {
      const requestedTarget = new URLSearchParams(window.location.search).get("target");
      await loadTargets();
      if (requestedTarget && state.targets.some((target) => target.name === requestedTarget)) {
        state.selectedTarget = requestedTarget;
        renderTargets();
      }
      await loadSnapshot();
      installTimer();
    }

    boot().catch((error) => {
      setStatus("前端脚本异常", "warn");
      setClientError(`启动失败：${String(error)}`);
      lastUpdated.textContent = "前端启动失败";
    });

    function humanizeReason(reason) {
      if (reason === "No snapshot yet") return "尚未拿到快照";
      if (reason === "No matching queues were detected") return "当前没有识别到匹配的队列";
      if (reason === "All matching queues look busy; this queue currently has the shortest pending backlog") {
        return "匹配队列都比较忙，这个队列当前排队最短";
      }
      const availableNow = reason.match(/^(\\d+) node group\\(s\\) available now \\(idle \\+ mixed\\)$/);
      if (availableNow) {
        return `当前还有 ${availableNow[1]} 组节点可用（idle + mixed）`;
      }
      return reason;
    }
  </script>
</body>
</html>
"""


class DashboardService:
    def __init__(self, broker: NetBroker) -> None:
        self.broker = broker
        self.config: AppConfig = broker.config

    def list_targets(self) -> list[dict[str, Any]]:
        targets = [target for target in self.config.targets.values() if target.kind == "hpc"]
        return [self._serialize_target(target) for target in sorted(targets, key=lambda item: item.name)]

    def target_payload(self, target_name: str) -> dict[str, Any]:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {target_name} is not an HPC target")

        ensure = self.broker.ensure(target_name)
        payload: dict[str, Any] = {
            "target": self._serialize_target(target),
            "ensure": asdict(ensure),
            "resources": None,
            "submission_context": self._submission_context(target),
            "generated_templates": [],
        }
        if not ensure.ok:
            return payload

        resources = self.broker.scheduler_snapshot(target_name)
        payload["resources"] = asdict(resources)
        payload["submission_context"] = {
            **payload["submission_context"],
            "recommended_now": asdict(_recommendation_for(resources.recommendations, "any")),
            "fallback_when_full": asdict(_recommendation_for(resources.fallbacks, "any")),
        }
        payload["generated_templates"] = template_defaults(target, resources)
        return payload

    def submit_uploaded_task(
        self,
        target_name: str,
        uploads: list[dict[str, Any]],
        *,
        queue: str | None,
        job_name: str | None,
    ) -> dict[str, Any]:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise DashboardRequestError(f"Target {target_name} is not an HPC target", status=HTTPStatus.NOT_FOUND)
        if not target.submit_root:
            raise DashboardRequestError(
                f"Target {target_name} missing submit_root in config/net/targets.yaml",
                status=HTTPStatus.BAD_REQUEST,
            )
        if not uploads:
            raise DashboardRequestError("No uploaded files were provided", status=HTTPStatus.BAD_REQUEST)

        prepared = _prepare_uploaded_entries(uploads)
        normalized_queue = queue.strip() if queue and queue.strip() else None
        with tempfile.TemporaryDirectory(prefix="netbroker-upload-") as temp_root:
            local_dir = Path(temp_root) / prepared["folder_name"]
            local_dir.mkdir(parents=True, exist_ok=True)
            written_count = 0
            for entry in prepared["entries"]:
                relative_path = Path(entry["relative_path"])
                if _should_exclude_upload(relative_path):
                    continue
                destination = local_dir / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                with destination.open("wb") as handle:
                    shutil.copyfileobj(entry["file"], handle)
                written_count += 1

            if written_count == 0:
                raise DashboardRequestError(
                    "All uploaded files were excluded; nothing remains to submit",
                    status=HTTPStatus.BAD_REQUEST,
                )

            expected_script = _expected_script_for_target(target)
            if not (local_dir / expected_script).exists():
                raise DashboardRequestError(
                    f"Uploaded task directory must contain {expected_script} at its root",
                    status=HTTPStatus.BAD_REQUEST,
                )

            result = self.broker.submit_task_directory(
                target_name,
                local_dir,
                queue=normalized_queue,
                job_name=job_name or prepared["folder_name"],
            )
        return asdict(result)

    def submit_generated_task(
        self,
        target_name: str,
        uploads: list[dict[str, Any]],
        *,
        software: str | None,
        queue: str | None,
        job_name: str | None,
        ppn: str | None,
        walltime: str | None,
        input_file: str | None,
    ) -> dict[str, Any]:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise DashboardRequestError(f"Target {target_name} is not an HPC target", status=HTTPStatus.NOT_FOUND)
        if not target.submit_root:
            raise DashboardRequestError(
                f"Target {target_name} missing submit_root in config/net/targets.yaml",
                status=HTTPStatus.BAD_REQUEST,
            )
        if not software:
            raise DashboardRequestError("Software is required for template submission", status=HTTPStatus.BAD_REQUEST)
        if software not in supported_templates(target_name):
            raise DashboardRequestError(
                f"Software {software!r} is not supported for {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )
        if not uploads:
            raise DashboardRequestError("No uploaded files were provided", status=HTTPStatus.BAD_REQUEST)

        payload = self.target_payload(target_name)
        generated = {item["software"]: item for item in payload.get("generated_templates", [])}
        template_info = generated.get(software)
        if template_info is None:
            raise DashboardRequestError(
                f"Software {software!r} is not available for {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )

        prepared = _prepare_uploaded_entries(uploads)
        selected_queue = queue.strip() if queue and queue.strip() else template_info.get("recommended_queue")
        if not selected_queue:
            raise DashboardRequestError(
                f"No queue recommendation is available for {software} on {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )
        try:
            selected_ppn = int(ppn.strip()) if ppn and ppn.strip() else int(template_info["default_ppn"])
        except ValueError as exc:
            raise DashboardRequestError("PPN must be an integer", status=HTTPStatus.BAD_REQUEST) from exc
        if selected_ppn <= 0:
            raise DashboardRequestError("PPN must be greater than zero", status=HTTPStatus.BAD_REQUEST)
        selected_walltime = walltime.strip() if walltime and walltime.strip() else template_info.get("recommended_walltime")

        with tempfile.TemporaryDirectory(prefix="netbroker-generated-") as temp_root:
            local_dir = Path(temp_root) / prepared["folder_name"]
            local_dir.mkdir(parents=True, exist_ok=True)
            written_count = 0
            for entry in prepared["entries"]:
                relative_path = Path(entry["relative_path"])
                if _should_exclude_upload(relative_path):
                    continue
                destination = local_dir / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                with destination.open("wb") as handle:
                    shutil.copyfileobj(entry["file"], handle)
                written_count += 1

            if written_count == 0:
                raise DashboardRequestError(
                    "All uploaded files were excluded; nothing remains to submit",
                    status=HTTPStatus.BAD_REQUEST,
                )

            normalized_input_file = input_file.strip() if input_file and input_file.strip() else None
            try:
                validate_generated_inputs(target_name, software=software, local_dir=local_dir, input_file=normalized_input_file)
                script_name, script_content = render_generated_script(
                    target_name,
                    software=software,
                    job_name=job_name or prepared["folder_name"],
                    queue=selected_queue,
                    ppn=selected_ppn,
                    walltime=selected_walltime,
                    input_file=normalized_input_file,
                )
            except RuntimeError as exc:
                raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

            (local_dir / script_name).write_text(script_content, encoding="utf-8")
            result = self.broker.submit_task_directory(
                target_name,
                local_dir,
                queue=selected_queue,
                job_name=job_name or prepared["folder_name"],
            )
        return {
            **asdict(result),
            "software": software,
            "ppn": selected_ppn,
            "walltime": selected_walltime,
            "generated_script_name": script_name,
        }

    def _serialize_target(self, target: Target) -> dict[str, Any]:
        return {
            "name": target.name,
            "description": target.description,
            "vpn_profile": target.vpn_profile,
            "scheduler": infer_scheduler(target.submit_command, target.scheduler),
            "submit_command": target.submit_command,
            "submit_root": target.submit_root,
            "sync_command": target.sync_command,
            "ssh_alias": target.ssh_alias,
        }

    def _submission_context(self, target: Target) -> dict[str, Any]:
        scheduler = infer_scheduler(target.submit_command, target.scheduler)
        return {
            "target": target.name,
            "scheduler": scheduler,
            "submit_command": target.submit_command,
            "submit_root": target.submit_root,
            "vpn_profile": target.vpn_profile,
            "recommended_now": {"resource": "any", "queue": None, "reason": "No snapshot yet", "idle_nodes": 0, "queued_jobs": 0},
            "fallback_when_full": {"resource": "any", "queue": None, "reason": "No snapshot yet", "idle_nodes": 0, "queued_jobs": 0},
        }


def create_dashboard_handler(service: DashboardService):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/":
                requested_target = None
                if "?" in self.path:
                    try:
                        query = self.path.split("?", 1)[1]
                        for token in query.split("&"):
                            if token.startswith("target="):
                                requested_target = unquote(token.split("=", 1)[1])
                                break
                    except Exception:
                        requested_target = None
                self._send_html(render_dashboard_html(service, requested_target))
                return

            if path == "/api/targets":
                self._send_json({"targets": service.list_targets()})
                return

            if path.startswith("/api/targets/") and path.endswith("/snapshot"):
                encoded_name = path[len("/api/targets/") : -len("/snapshot")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    self._send_json(service.target_payload(target_name))
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_json({"error": str(exc)}, status=exc.status)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path.startswith("/api/targets/") and path.endswith("/submit"):
                encoded_name = path[len("/api/targets/") : -len("/submit")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    body = self.rfile.read(content_length)
                    fields, uploads = _parse_multipart_form(
                        content_type=self.headers.get("Content-Type", ""),
                        body=body,
                    )
                    result = service.submit_uploaded_task(
                        target_name,
                        uploads,
                        queue=_first_field(fields, "queue"),
                        job_name=_first_field(fields, "job_name"),
                    )
                    self._send_json(result)
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_json({"error": str(exc)}, status=exc.status)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path.startswith("/api/targets/") and path.endswith("/submit-generated"):
                encoded_name = path[len("/api/targets/") : -len("/submit-generated")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    body = self.rfile.read(content_length)
                    fields, uploads = _parse_multipart_form(
                        content_type=self.headers.get("Content-Type", ""),
                        body=body,
                    )
                    result = service.submit_generated_task(
                        target_name,
                        uploads,
                        software=_first_field(fields, "software"),
                        queue=_first_field(fields, "queue"),
                        job_name=_first_field(fields, "job_name"),
                        ppn=_first_field(fields, "ppn"),
                        walltime=_first_field(fields, "walltime"),
                        input_file=_first_field(fields, "input_file"),
                    )
                    self._send_json(result)
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_json({"error": str(exc)}, status=exc.status)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

        def _send_html(self, html: str, status: HTTPStatus = HTTPStatus.OK) -> None:
            encoded = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    return Handler


def render_dashboard_html(service: DashboardService, focus_target: str | None) -> str:
    targets = service.list_targets()
    target_name = focus_target if focus_target and any(item["name"] == focus_target for item in targets) else None
    if target_name is None and targets:
        target_name = targets[0]["name"]

    initial_status = "等待首次加载"
    initial_last_updated = "尚未加载任何数据。"
    overview_title = "选择一个集群"
    overview_meta = ""
    summary = ""
    buckets = ""
    recommendations = ""
    submission_bar = ""
    queue_table = ""
    target_rail = _render_target_rail(targets, target_name)

    if target_name:
        try:
            payload = service.target_payload(target_name)
            overview_title = payload["target"]["name"]
            overview_meta = f'{payload["target"]["scheduler"].upper()} · {payload["target"]["vpn_profile"]} · {payload["target"]["submit_command"] or "-"}'
            if payload["ensure"]["ok"] and payload["resources"]:
                initial_status = "快照已更新"
                initial_last_updated = "服务端首屏已预渲染。"
                summary = _render_initial_summary(payload)
                buckets = _render_initial_buckets(payload)
                recommendations = _render_initial_recommendations(payload)
                submission_bar = _render_initial_submission_bar(payload)
                queue_table = _render_initial_queue_table(payload)
            else:
                initial_status = "VPN 或可达性检查失败"
                initial_last_updated = payload["ensure"].get("message") or "当前无法获取快照。"
        except Exception as exc:
            initial_status = "服务端首屏渲染失败"
            initial_last_updated = str(exc)

    html = DASHBOARD_HTML
    replacements = {
        "{{INITIAL_STATUS}}": _html_escape(initial_status),
        "{{INITIAL_LAST_UPDATED}}": _html_escape(initial_last_updated),
        "{{INITIAL_TARGET_RAIL}}": target_rail,
        "{{INITIAL_OVERVIEW_TITLE}}": _html_escape(overview_title),
        "{{INITIAL_OVERVIEW_META}}": _html_escape(overview_meta),
        "{{INITIAL_SUMMARY}}": summary,
        "{{INITIAL_BUCKETS}}": buckets,
        "{{INITIAL_RECOMMENDATIONS}}": recommendations,
        "{{INITIAL_SUBMISSION_BAR}}": submission_bar,
        "{{INITIAL_QUEUE_TABLE}}": queue_table,
    }
    for key, value in replacements.items():
        html = html.replace(key, value)
    return html


def run_dashboard_server(
    *,
    broker: NetBroker,
    host: str = "127.0.0.1",
    port: int = 8787,
    open_browser: bool = False,
    focus_target: str | None = None,
) -> int:
    service = DashboardService(broker)
    server = ThreadingHTTPServer((host, port), create_dashboard_handler(service))
    url = f"http://{host}:{server.server_address[1]}"
    print(f"Dashboard listening on {url}")
    if open_browser:
        browser_url = url
        if focus_target:
            browser_url = f"{url}/?target={quote(focus_target)}"
        webbrowser.open(browser_url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()
    return 0


def _recommendation_for(items: list[dict[str, Any]] | list[Any], resource: str) -> Any:
    for item in items:
        current = item if isinstance(item, dict) else asdict(item)
        if current.get("resource") == resource:
            return item
    raise RuntimeError(f"Missing {resource} recommendation in scheduler snapshot")


def _parse_multipart_form(*, content_type: str, body: bytes) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    if "multipart/form-data" not in content_type:
        raise DashboardRequestError("Content-Type must be multipart/form-data", status=HTTPStatus.BAD_REQUEST)

    raw_message = (
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + body
    )
    message = BytesParser(policy=email_policy).parsebytes(raw_message)
    fields: dict[str, list[str]] = {}
    uploads: list[dict[str, Any]] = []

    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename:
            uploads.append({"filename": filename, "file": io.BytesIO(payload)})
            continue
        fields.setdefault(name, []).append(payload.decode("utf-8"))

    return fields, uploads


def _first_field(fields: dict[str, list[str]], name: str) -> str | None:
    values = fields.get(name) or []
    return values[0] if values else None


def _prepare_uploaded_entries(uploads: list[dict[str, Any]]) -> dict[str, Any]:
    parsed: list[dict[str, Any]] = []
    roots: list[str] = []
    for upload in uploads:
        relative = str(upload["filename"]).replace("\\", "/").lstrip("/")
        pure = PurePosixPath(relative)
        if not pure.parts:
            continue
        if any(part in {"..", ""} for part in pure.parts):
            raise DashboardRequestError("Uploaded paths must stay inside the selected folder", status=HTTPStatus.BAD_REQUEST)
        parsed.append({"path": pure, "file": upload["file"]})
        if len(pure.parts) > 1:
            roots.append(pure.parts[0])

    if not parsed:
        raise DashboardRequestError("No uploaded files were provided", status=HTTPStatus.BAD_REQUEST)

    common_root = roots[0] if roots and all(root == roots[0] for root in roots) else None
    folder_name = common_root or parsed[0]["path"].parts[0].rsplit(".", 1)[0] or "uploaded-task"
    entries: list[dict[str, Any]] = []
    for item in parsed:
        path = item["path"]
        if common_root and len(path.parts) > 1 and path.parts[0] == common_root:
            relative_parts = path.parts[1:]
        else:
            relative_parts = path.parts
        if not relative_parts:
            continue
        entries.append(
            {
                "relative_path": str(Path(*relative_parts)),
                "file": item["file"],
            }
        )
    return {"folder_name": folder_name, "entries": entries}


def _should_exclude_upload(relative_path: Path) -> bool:
    if any(part in EXCLUDED_UPLOAD_DIR_NAMES for part in relative_path.parts[:-1]):
        return True
    filename = relative_path.name
    return any(fnmatch.fnmatch(filename, pattern) for pattern in EXCLUDED_UPLOAD_FILE_PATTERNS)


def _expected_script_for_target(target: Target) -> str:
    scheduler = infer_scheduler(target.submit_command, target.scheduler)
    if scheduler == "pbs":
        return "job.pbs"
    if scheduler == "slurm":
        return "job.slurm"
    raise DashboardRequestError(f"Unsupported scheduler for {target.name}", status=HTTPStatus.BAD_REQUEST)


def _render_target_rail(targets: list[dict[str, Any]], selected_name: str | None) -> str:
    cards: list[str] = []
    for target in targets:
        active = " active" if target["name"] == selected_name else ""
        cards.append(
            (
                f'<button type="button" class="target-card{active}">'
                f'<div class="target-name">{_html_escape(target["name"])}</div>'
                f'<div class="target-meta">{_html_escape(target.get("description") or "HPC 集群")}<br>'
                f'{_html_escape(target["scheduler"].upper())} · {_html_escape(target["vpn_profile"])} · {_html_escape(target.get("submit_command") or "-")}</div>'
                "</button>"
            )
        )
    return "".join(cards)


def _render_initial_summary(payload: dict[str, Any]) -> str:
    resources = payload["resources"]
    best_now = next((item for item in resources["recommendations"] if item["resource"] == "any"), None)
    nodes = resources["nodes"]
    gpu_nodes = [node for node in nodes if node["gpus_total"] > 0]
    idle_nodes = [node for node in nodes if node["idle"]]
    active_queues = [queue for queue in resources["queues"] if queue["idle_nodes"] + queue["mixed_nodes"] > 0]
    cards = [
        _metric_card_html("队列", str(len(resources["queues"])), "当前调度器可见的队列 / 分区"),
        _metric_card_html("节点", str(len(nodes)), "这个目标下当前识别到的全部节点"),
        _metric_card_html("空闲", str(len(idle_nodes)), "现在就能直接使用的节点"),
        _metric_card_html("GPU", str(len(gpu_nodes)), "带 GPU 资源的节点"),
        _metric_card_html("现在最优", best_now["queue"] if best_now and best_now.get("queue") else "-", f"当前有 {len(active_queues)} 个队列仍有可用空间"),
    ]
    return "".join(cards)


def _render_initial_buckets(payload: dict[str, Any]) -> str:
    nodes = payload["resources"]["nodes"]
    buckets = [
        ("队列", [queue["name"] for queue in payload["resources"]["queues"]]),
        ("全部节点", [node["name"] for node in nodes]),
        ("CPU 节点", [node["name"] for node in nodes if node["cpus_total"] > 0]),
        ("纯 CPU 节点", [node["name"] for node in nodes if node["cpus_total"] > 0 and node["gpus_total"] == 0]),
        ("GPU 节点", [node["name"] for node in nodes if node["gpus_total"] > 0]),
        ("CPU+GPU 节点", [node["name"] for node in nodes if node["cpus_total"] > 0 and node["gpus_total"] > 0]),
        ("空闲节点", [node["name"] for node in nodes if node["idle"]]),
        ("Mixed 节点", [node["name"] for node in nodes if node["mixed"]]),
        ("忙碌节点", [node["name"] for node in nodes if node["available"] and not node["idle"] and not node["mixed"]]),
    ]
    return "".join(_bucket_card_html(label, names) for label, names in buckets)


def _render_initial_recommendations(payload: dict[str, Any]) -> str:
    resources = payload["resources"]
    best_now = next((item for item in resources["recommendations"] if item["resource"] == "any"), None)
    best_fallback = next((item for item in resources["fallbacks"] if item["resource"] == "any"), None)
    return "".join(
        [
            _recommendation_card_html("现在最适合投到哪里", best_now, "#0f766e"),
            _recommendation_card_html("如果都满了排哪里", best_fallback, "#c2551a"),
        ]
    )


def _render_initial_submission_bar(payload: dict[str, Any]) -> str:
    submission = payload["submission_context"]
    cards = [
        _submission_item_html("目标", submission["target"]),
        _submission_item_html("调度器", submission["scheduler"].upper()),
        _submission_item_html("提交命令", submission.get("submit_command") or "-"),
        _submission_item_html("建议队列", submission["recommended_now"].get("queue") or "-"),
    ]
    return "".join(cards)


def _render_initial_queue_table(payload: dict[str, Any]) -> str:
    resources = payload["resources"]
    rows: list[str] = []
    for queue in resources["queues"]:
        members = [node["name"] for node in resources["nodes"] if queue["name"] in node["queues"]]
        jobs_text = f'{queue["running_jobs"]} running / {queue["queued_jobs"]} queued'
        nodes_text = (
            f'{queue["total_nodes"]} total / {queue["idle_nodes"]} idle / '
            f'{queue["mixed_nodes"]} mixed / {queue["busy_nodes"]} busy'
        )
        rows.append(
            "<tr>"
            f"<td><strong>{_html_escape(queue['name'])}</strong></td>"
            f"<td><span class=\"queue-tag\">{_html_escape(_queue_type_label(queue))}</span></td>"
            f"<td>{_html_escape(jobs_text)}</td>"
            f"<td>{_html_escape(nodes_text)}</td>"
            f"<td>{_html_escape(_render_names(members))}</td>"
            "</tr>"
        )
    return "".join(rows)


def _metric_card_html(label: str, value: str, caption: str) -> str:
    return (
        '<article class="metric-card">'
        f'<div class="metric-label">{_html_escape(label)}</div>'
        f'<div class="metric-value">{_html_escape(value)}</div>'
        f'<div class="muted" style="margin-top:10px;">{_html_escape(caption)}</div>'
        "</article>"
    )


def _bucket_card_html(label: str, names: list[str]) -> str:
    return (
        '<article class="bucket-card">'
        f'<div class="bucket-label">{_html_escape(label)}</div>'
        f'<div class="bucket-body">{_html_escape(_render_names(names))}</div>'
        "</article>"
    )


def _recommendation_card_html(title: str, recommendation: dict[str, Any] | None, tone: str) -> str:
    queue = recommendation.get("queue") if recommendation else "-"
    reason = recommendation.get("reason") if recommendation else "暂无建议"
    return (
        f'<article class="rec-card" style="border-color:{tone}; box-shadow: inset 0 0 0 1px {tone}22;">'
        f'<div class="rec-label">{_html_escape(title)}</div>'
        f'<div class="rec-queue">{_html_escape(queue or "-")}</div>'
        f'<div class="rec-copy">{_html_escape(_humanize_reason(reason))}</div>'
        "</article>"
    )


def _submission_item_html(label: str, value: str) -> str:
    return (
        '<article class="submission-item">'
        f'<div class="metric-label">{_html_escape(label)}</div>'
        f'<div class="submission-value">{_html_escape(value)}</div>'
        "</article>"
    )


def _queue_type_label(queue: dict[str, Any]) -> str:
    if queue.get("supports_hybrid"):
        return "CPU+GPU"
    if queue.get("supports_gpu"):
        return "GPU"
    if queue.get("cpu_only_nodes", 0) > 0:
        return "纯 CPU"
    if queue.get("supports_cpu"):
        return "CPU"
    return "未知"


def _render_names(names: list[str]) -> str:
    if not names:
        return "-"
    if len(names) <= 10:
        return ", ".join(names)
    return f"{', '.join(names[:10])}，...（另有 {len(names) - 10} 个）"


def _humanize_reason(reason: str | None) -> str:
    if reason == "No snapshot yet":
        return "尚未拿到快照"
    if reason == "No matching queues were detected":
        return "当前没有识别到匹配的队列"
    if reason == "All matching queues look busy; this queue currently has the shortest pending backlog":
        return "匹配队列都比较忙，这个队列当前排队最短"
    if reason:
        match = re.match(r"^(\d+) node group\(s\) available now \(idle \+ mixed\)$", reason)
        if match:
            return f"当前还有 {match.group(1)} 组节点可用（idle + mixed）"
    return reason or "暂无建议"


def _html_escape(value: str) -> str:
    replacements = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
    }
    return str(value).translate(str.maketrans(replacements))
