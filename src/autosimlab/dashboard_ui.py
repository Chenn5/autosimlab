DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AutoSimLab Live Monitor</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1024 1024'%3E%3Cdefs%3E%3ClinearGradient id='b' x1='0' y1='0' x2='1024' y2='1024' gradientUnits='userSpaceOnUse'%3E%3Cstop offset='0%25' stop-color='%23141926'/%3E%3Cstop offset='100%25' stop-color='%230a0d14'/%3E%3C/linearGradient%3E%3ClinearGradient id='h' x1='0' y1='0' x2='1024' y2='1024' gradientUnits='userSpaceOnUse'%3E%3Cstop offset='0%25' stop-color='rgba(255,255,255,0.12)'/%3E%3Cstop offset='100%25' stop-color='rgba(0,0,0,0.4)'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect x='100' y='100' width='824' height='824' rx='180' fill='url(%23b)'/%3E%3Crect x='100' y='100' width='824' height='824' rx='180' fill='url(%23h)'/%3E%3Cg transform='translate(512,512)'%3E%3Cpath d='M0,-140 L120,-70 120,70 0,140 -120,70 -120,-70Z' fill='%231e293b' stroke='%233b82f6' stroke-width='12' stroke-linejoin='round'/%3E%3Cpath d='M0,0 L0,-140 M0,0 L120,70 M0,0 L-120,70' stroke='%230ea5e9' stroke-width='8' stroke-linecap='round'/%3E%3Ccircle cx='0' cy='0' r='16' fill='%2338bdf8'/%3E%3Ccircle cx='120' cy='-70' r='12' fill='%238b5cf6'/%3E%3Ccircle cx='-120' cy='70' r='12' fill='%232dd4bf'/%3E%3C/g%3E%3Cpolyline points='200,680 340,540 450,620 620,440 820,500' fill='none' stroke='%2306b6d4' stroke-width='18' stroke-linecap='round' stroke-linejoin='round'/%3E%3Ccircle cx='820' cy='500' r='16' fill='%23fff'/%3E%3Ccircle cx='820' cy='500' r='8' fill='%231d4ed8'/%3E%3Ccircle cx='512' cy='512' r='280' fill='none' stroke='rgba(255,255,255,0.1)' stroke-width='12'/%3E%3C/svg%3E">
  <script>
    (function() {
      const storageKey = "autosimlab.dashboard.theme";
      let theme = "light";
      try {
        const saved = localStorage.getItem(storageKey);
        if (saved === "dark" || saved === "light") theme = saved;
      } catch (err) {
        theme = "light";
      }
      document.documentElement.dataset.theme = theme;
    })();
  </script>
  <style>
    /* macOS Native Theme System */
    :root {
      color-scheme: dark;

      /* — macOS Design Tokens — */
      --mac-bg-primary: #1E1E1E;
      --mac-bg-secondary: #2C2C2E;
      --mac-bg-tertiary: rgba(255, 255, 255, 0.08);
      --mac-bg-sidebar: rgba(40, 40, 42, 0.85);
      --mac-bg-toolbar: rgba(44, 44, 46, 0.88);
      --mac-bg-hover: rgba(255, 255, 255, 0.06);
      --mac-bg-active: rgba(0, 122, 255, 0.2);
      --mac-text-primary: #F5F5F7;
      --mac-text-secondary: #98989D;
      --mac-text-tertiary: #636366;
      --mac-blue: #007AFF;
      --mac-green: #34C759;
      --mac-orange: #FF9500;
      --mac-red: #FF3B30;
      --mac-purple: #AF52DE;
      --mac-border: rgba(255, 255, 255, 0.08);
      --mac-divider: rgba(255, 255, 255, 0.06);
      --mac-radius-window: 12px;
      --mac-radius-card: 10px;
      --mac-radius-component: 6px;
      --mac-radius-full: 9999px;
      --mac-transition-fast: 0.15s ease;
      --mac-transition-normal: 0.25s cubic-bezier(0.4, 0, 0.2, 1);
      --mac-transition-sidebar: 0.28s cubic-bezier(0.4, 0, 0.2, 1);

      /* — Theme Variables (mapped to macOS palette) — */
      --rail-width: 400px;
      --bg-base: #1E1E1E;
      --bg-gradient: linear-gradient(180deg, #1E1E1E 0%, #2C2C2E 100%);
      --glass-bg: rgba(40, 40, 42, 0.72);
      --glass-border: rgba(255, 255, 255, 0.08);
      --glass-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.37);
      --glass-blur: blur(20px);

      --text-main: #F5F5F7;
      --text-muted: #98989D;
      --font-body: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      --font-heading: "TsangerJinKai02-W04", "STKaiti", "Kaiti SC", serif;
      --font-mono: "JetBrains Mono", "TsangerJinKai02-W04", "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace;
      --heading-gradient: linear-gradient(135deg, #ffffff 0%, #cbd5e1 100%);
      --accent: #007AFF;
      --accent-hover: #0056CC;
      --accent-soft: rgba(0, 122, 255, 0.15);
      --accent-border: rgba(0, 122, 255, 0.32);
      --accent-strong-soft: rgba(0, 122, 255, 0.12);
      --accent-strong-border: rgba(0, 122, 255, 0.28);
      --accent-contrast: #ffffff;
      --accent-text-soft: #64b5ff;
      --accent-shadow: 0 4px 12px rgba(0, 122, 255, 0.3);

      --success: #34C759;
      --success-soft: rgba(52, 199, 89, 0.15);
      --success-border: rgba(52, 199, 89, 0.3);
      --warning: #FF9500;
      --warning-soft: rgba(255, 149, 0, 0.15);
      --warning-border: rgba(255, 149, 0, 0.3);
      --danger: #FF3B30;
      --danger-soft: rgba(255, 59, 48, 0.15);
      --danger-border: rgba(255, 59, 48, 0.28);
      --danger-shadow: 0 4px 12px rgba(255, 59, 48, 0.18);

      --surface-soft: rgba(255, 255, 255, 0.02);
      --surface-muted: rgba(255, 255, 255, 0.04);
      --surface-raised: rgba(255, 255, 255, 0.06);
      --surface-emphasis: rgba(255, 255, 255, 0.08);
      --surface-hover: rgba(255, 255, 255, 0.06);
      --surface-border: rgba(255, 255, 255, 0.08);
      --surface-strong-border: rgba(255, 255, 255, 0.12);
      --surface-hover-border: rgba(255, 255, 255, 0.2);

      --field-bg: rgba(28, 28, 30, 0.6);
      --field-panel-bg: rgba(28, 28, 30, 0.35);
      --field-elevated-bg: rgba(44, 44, 46, 0.36);
      --field-muted-bg: rgba(28, 28, 30, 0.22);
      --field-subtle-bg: rgba(28, 28, 30, 0.24);
      --result-bg: rgba(0, 0, 0, 0.2);

      --chart-bg: rgba(255, 255, 255, 0.03);
      --chart-border: rgba(255, 255, 255, 0.08);
      --chart-axis: rgba(255, 255, 255, 0.35);
      --chart-label: rgba(255, 255, 255, 0.72);

      --tab-active-bg: rgba(0, 122, 255, 0.15);
      --tab-active-border: rgba(0, 122, 255, 0.3);
      --tab-active-text: #64b5ff;

      --primary-card-bg: linear-gradient(180deg, rgba(0, 50, 100, 0.4), rgba(28, 28, 30, 0.32));
      --primary-card-border: rgba(0, 122, 255, 0.28);
      --primary-card-shadow: inset 0 1px 0 rgba(100, 181, 255, 0.08);
      --primary-card-text: #bfdbfe;
      --warning-card-bg: linear-gradient(180deg, rgba(80, 50, 0, 0.4), rgba(28, 28, 30, 0.34));
      --warning-card-border: rgba(255, 149, 0, 0.34);
      --warning-card-shadow: inset 0 1px 0 rgba(255, 200, 100, 0.08);
      --warning-card-text: #fde68a;
      --critical-card-bg: linear-gradient(180deg, rgba(80, 10, 10, 0.45), rgba(28, 28, 30, 0.36));
      --critical-card-border: rgba(255, 59, 48, 0.38);
      --critical-card-shadow: inset 0 1px 0 rgba(252, 165, 165, 0.08);
      --critical-card-text: #fecaca;

      --stall-soft: rgba(255, 149, 0, 0.12);
      --stall-text: #fdba74;
      --progress-track-bg: rgba(152, 152, 157, 0.18);
      --progress-main-color: #007AFF;
      --progress-runtime-color: #FF9500;

      --radius: 12px;
      --radius-sm: 10px;
    }

    html[data-theme="light"] {
      color-scheme: light;

      /* — macOS Design Tokens — Light */
      --mac-bg-primary: #FFFFFF;
      --mac-bg-secondary: #F5F5F7;
      --mac-bg-tertiary: rgba(0, 0, 0, 0.04);
      --mac-bg-sidebar: rgba(236, 236, 238, 0.82);
      --mac-bg-toolbar: rgba(246, 246, 248, 0.88);
      --mac-bg-hover: rgba(0, 0, 0, 0.04);
      --mac-bg-active: rgba(0, 122, 255, 0.12);
      --mac-text-primary: #1D1D1F;
      --mac-text-secondary: #6E6E73;
      --mac-text-tertiary: #AEAEB2;
      --mac-border: rgba(0, 0, 0, 0.08);
      --mac-divider: rgba(0, 0, 0, 0.06);

      /* — Theme Variables — Light */
      --bg-base: #F5F5F7;
      --bg-gradient: linear-gradient(180deg, #FFFFFF 0%, #F5F5F7 100%);
      --glass-bg: rgba(255, 255, 255, 0.82);
      --glass-border: rgba(0, 0, 0, 0.08);
      --glass-shadow: 0 4px 24px 0 rgba(0, 0, 0, 0.08);

      --text-main: #1D1D1F;
      --text-muted: #6E6E73;
      --heading-gradient: linear-gradient(135deg, #1D1D1F 0%, #3A3A3C 100%);
      --accent: #007AFF;
      --accent-hover: #0056CC;
      --accent-soft: rgba(0, 122, 255, 0.1);
      --accent-border: rgba(0, 122, 255, 0.24);
      --accent-strong-soft: rgba(0, 122, 255, 0.1);
      --accent-strong-border: rgba(0, 122, 255, 0.2);
      --accent-contrast: #ffffff;
      --accent-text-soft: #003d99;
      --accent-shadow: 0 4px 12px rgba(0, 122, 255, 0.15);

      --success: #34C759;
      --success-soft: rgba(52, 199, 89, 0.1);
      --success-border: rgba(52, 199, 89, 0.24);
      --warning: #FF9500;
      --warning-soft: rgba(255, 149, 0, 0.1);
      --warning-border: rgba(255, 149, 0, 0.24);
      --danger: #FF3B30;
      --danger-soft: rgba(255, 59, 48, 0.1);
      --danger-border: rgba(255, 59, 48, 0.2);
      --danger-shadow: 0 4px 12px rgba(255, 59, 48, 0.1);

      --surface-soft: rgba(0, 0, 0, 0.015);
      --surface-muted: rgba(0, 0, 0, 0.025);
      --surface-raised: rgba(255, 255, 255, 0.8);
      --surface-emphasis: rgba(0, 0, 0, 0.04);
      --surface-hover: rgba(0, 0, 0, 0.04);
      --surface-border: rgba(0, 0, 0, 0.08);
      --surface-strong-border: rgba(0, 0, 0, 0.12);
      --surface-hover-border: rgba(0, 0, 0, 0.15);

      --field-bg: rgba(245, 245, 247, 0.9);
      --field-panel-bg: rgba(245, 245, 247, 0.9);
      --field-elevated-bg: rgba(255, 255, 255, 0.9);
      --field-muted-bg: rgba(245, 245, 247, 0.85);
      --field-subtle-bg: rgba(245, 245, 247, 0.88);
      --result-bg: rgba(255, 255, 255, 0.85);

      --chart-bg: rgba(255, 255, 255, 0.8);
      --chart-border: rgba(0, 0, 0, 0.08);
      --chart-axis: rgba(0, 0, 0, 0.35);
      --chart-label: rgba(0, 0, 0, 0.65);

      --tab-active-bg: rgba(0, 122, 255, 0.08);
      --tab-active-border: rgba(0, 122, 255, 0.2);
      --tab-active-text: #007AFF;

      --primary-card-bg: linear-gradient(180deg, rgba(219, 234, 254, 0.85), rgba(240, 249, 255, 0.75));
      --primary-card-border: rgba(0, 122, 255, 0.2);
      --primary-card-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85);
      --primary-card-text: #003d99;
      --warning-card-bg: linear-gradient(180deg, rgba(255, 237, 186, 0.85), rgba(255, 248, 225, 0.75));
      --warning-card-border: rgba(255, 149, 0, 0.24);
      --warning-card-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.82);
      --warning-card-text: #7c3a00;
      --critical-card-bg: linear-gradient(180deg, rgba(254, 226, 226, 0.85), rgba(254, 242, 242, 0.75));
      --critical-card-border: rgba(255, 59, 48, 0.2);
      --critical-card-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.82);
      --critical-card-text: #991b1b;

      --stall-soft: rgba(255, 149, 0, 0.12);
      --stall-text: #c2410c;
      --progress-track-bg: rgba(174, 174, 178, 0.2);
      --progress-main-color: #007AFF;
      --progress-runtime-color: #FF9500;
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      color: var(--text-main);
      background: var(--bg-gradient);
      background-attachment: fixed;
      font-family: var(--font-body);
      height: 100vh;
      overflow: hidden;
      -webkit-font-smoothing: antialiased;
      transition: background 0.25s ease, color 0.25s ease;
    }

    .shell {
      display: flex;
      flex-direction: column;
      height: 100vh;
      overflow: hidden;
      animation: fadeIn 0.6s ease-out;
    }

    @keyframes fadeIn {
      from { opacity: 0; transform: translateY(10px); }
      to { opacity: 1; transform: translateY(0); }
    }

    .glass-panel {
      background: transparent;
      border: none;
      border-radius: 0;
      box-shadow: none;
      border-bottom: 0.5px solid var(--mac-divider);
    }

    /* macOS TitleBar */
    .titlebar {
      min-height: 38px;
      flex-shrink: 0;
      display: grid;
      grid-template-columns: auto minmax(0, 1fr) auto auto;
      grid-template-areas: "left center actions right";
      align-items: center;
      gap: 8px;
      padding: 0 12px;
      background: var(--mac-bg-toolbar);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border-bottom: 0.5px solid var(--mac-divider);
      z-index: 200;
      position: relative;
    }
    .titlebar-left {
      grid-area: left;
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }
    .titlebar-logo {
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .titlebar-logo svg {
      width: 20px;
      height: 20px;
      border-radius: 5px;
    }
    .titlebar-toggle {
      width: 30px;
      height: 30px;
      display: flex;
      align-items: center;
      justify-content: center;
      border: none;
      background: transparent;
      color: var(--text-muted);
      border-radius: var(--mac-radius-component);
      cursor: pointer;
      transition: background var(--mac-transition-fast), color var(--mac-transition-fast);
    }
    .titlebar-toggle:hover {
      background: var(--mac-bg-hover);
      color: var(--text-main);
    }
    .titlebar-toggle.active {
      background: var(--mac-bg-active);
      color: var(--text-main);
    }
    .titlebar-center {
      grid-area: center;
      min-width: 0;
      font-size: 13px;
      font-weight: 600;
      color: var(--text-main);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .titlebar-right {
      grid-area: right;
      display: flex;
      align-items: center;
      justify-content: flex-end;
      flex-wrap: wrap;
      gap: 8px;
      min-width: 0;
      font-size: 11px;
      color: var(--text-muted);
    }
    .titlebar-right .status-pill {
      font-size: 11px;
      padding: 2px 8px;
    }
    .titlebar-right .titlebar-meta {
      max-width: min(24vw, 18ch);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .titlebar-right .titlebar-meta:empty {
      display: none;
    }

    /* Content scroll + statusbar */
    .content-scroll {
      flex: 1;
      overflow-y: auto;
      overflow-x: hidden;
      padding: 20px 24px;
    }
    .content-statusbar {
      display: none;
    }

    .hero {
      display: none;
    }

    .hero-card {
      padding: 24px;
      position: relative;
      overflow: hidden;
    }
    
    .hero-card::after {
      content: "";
      position: absolute;
      top: -50px; right: -50px;
      width: 200px; height: 200px;
      background: radial-gradient(circle, var(--accent-soft), transparent 70%);
      border-radius: 50%;
      pointer-events: none;
    }

    .eyebrow {
      display: inline-block;
      padding: 4px 12px;
      border-radius: var(--mac-radius-full);
      background: var(--mac-bg-tertiary);
      color: var(--mac-blue);
      font-size: 12px;
      font-weight: 600;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      margin-bottom: 10px;
    }

    h1, h2, h3 {
      margin: 0;
      font-weight: 600;
      letter-spacing: -0.01em;
    }

    h1, h2 {
      font-family: var(--font-heading);
    }

    h3 {
      font-family: var(--font-body);
    }

    h1 {
      font-size: clamp(1.6rem, 2.8vw, 2.2rem);
      line-height: 1.15;
      margin-bottom: 8px;
      color: var(--text-main);
    }

    .hero-copy {
      color: var(--text-muted);
      font-size: 14px;
      line-height: 1.6;
      max-width: 600px;
    }

    .toolbar {
      display: none;
    }

    /* Titlebar inline action buttons */
    .titlebar-actions {
      grid-area: actions;
      display: flex;
      align-items: center;
      gap: 2px;
    }
    .titlebar-btn {
      width: 26px;
      height: 26px;
      display: flex;
      align-items: center;
      justify-content: center;
      border: none;
      background: transparent;
      color: var(--text-muted);
      border-radius: var(--mac-radius-component);
      cursor: pointer;
      transition: background var(--mac-transition-fast), color var(--mac-transition-fast);
      position: relative;
    }
    .titlebar-btn:hover {
      background: var(--mac-bg-hover);
      color: var(--text-main);
    }
    .titlebar-btn.active {
      color: var(--mac-blue);
    }
    .titlebar-btn.active:hover {
      background: rgba(0, 122, 255, 0.1);
    }
    /* Theme icon visibility */
    html[data-theme="light"] .theme-icon-dark,
    html:not([data-theme="light"]) .theme-icon-light {
      display: none;
    }

    .toolbar-left, .toolbar-right {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      align-items: center;
    }

    .toolbar-row {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      align-items: center;
    }

    .module-manager {
      position: relative;
    }

    .module-menu {
      position: absolute;
      top: calc(100% + 6px);
      right: 0;
      width: min(360px, 88vw);
      padding: 12px;
      border-radius: var(--mac-radius-card);
      border: 0.5px solid var(--mac-border);
      background: var(--mac-bg-secondary);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      box-shadow: 0 8px 32px rgba(0, 0, 0, 0.22), 0 0.5px 0 rgba(255, 255, 255, 0.06) inset;
      display: none;
      z-index: 300;
    }

    .module-menu.open {
      display: grid;
      gap: 10px;
    }

    .module-menu-head {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
    }

    .module-menu-actions {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }

    .module-menu-grid {
      display: grid;
      gap: 8px;
    }

    .module-menu-row {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
      padding: 8px 12px;
      border-radius: var(--mac-radius-component);
      background: var(--mac-bg-tertiary);
      border: none;
      transition: background var(--mac-transition-fast);
    }
    .module-menu-row:hover {
      background: var(--mac-bg-hover);
    }

    .module-menu-label {
      display: grid;
      gap: 3px;
      min-width: 0;
    }

    .module-menu-label strong {
      font-size: 13px;
      line-height: 1.3;
    }

    .module-menu-label span {
      color: var(--text-muted);
      font-size: 12px;
      line-height: 1.4;
    }

    .module-menu-note {
      color: var(--text-muted);
      font-size: 12px;
      line-height: 1.5;
    }

    .panel-hidden {
      display: none !important;
    }

    .mobile-nav {
      display: none;
      padding: 12px;
      margin-bottom: 0;
      background: var(--mac-bg-toolbar);
      border-bottom: 0.5px solid var(--mac-divider);
    }

    .mobile-only {
      display: none !important;
    }

    body.mobile-focus-mode .mobile-only {
      display: block !important;
    }

    body.mobile-focus-mode .mobile-only.form-group {
      display: flex !important;
    }

    .mobile-nav-row {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
    }

    .mobile-nav-button {
      appearance: none;
      width: 100%;
      border: 0.5px solid var(--mac-border);
      border-radius: var(--mac-radius-component);
      padding: 10px 10px;
      background: var(--mac-bg-tertiary);
      color: var(--mac-text-secondary);
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: all var(--mac-transition-fast);
    }

    .mobile-nav-button.active {
      background: var(--mac-bg-active);
      border-color: var(--mac-blue);
      color: var(--text-main);
    }

    .mobile-nav-meta {
      margin-top: 10px;
      color: var(--text-muted);
      font-size: 12px;
      line-height: 1.5;
    }

    body.mobile-focus-mode .panel[data-mobile-focus] { display: none; }
    body.mobile-focus-mode[data-mobile-focus="runs"] .panel[data-mobile-focus="runs"] { display: block; }
    body.mobile-focus-mode[data-mobile-focus="submit"] .panel[data-mobile-focus="submit"] { display: block; }
    body.mobile-focus-mode[data-mobile-focus="info"] .panel[data-mobile-focus="info"] { display: block; }

    /* Buttons */
    .button {
      appearance: none;
      border: 0.5px solid var(--mac-border);
      border-radius: var(--mac-radius-component);
      padding: 4px 10px;
      background: var(--mac-bg-tertiary);
      color: var(--text-main);
      font-weight: 500;
      font-size: 12px;
      cursor: pointer;
      transition: filter var(--mac-transition-fast), transform var(--mac-transition-fast);
      display: inline-flex;
      align-items: center;
      gap: 5px;
      line-height: 1.3;
    }
    .button:hover:not(:disabled) {
      filter: brightness(1.1);
    }
    .button:active:not(:disabled) {
      transform: scale(0.98);
    }
    .button.primary {
      background: var(--mac-blue);
      color: #fff;
      border: none;
    }
    .button.primary:hover:not(:disabled) {
      filter: brightness(1.12);
    }
    .button.danger {
      background: var(--mac-red);
      color: #fff;
      border: none;
    }
    .button.danger:hover:not(:disabled) {
      filter: brightness(1.1);
    }
    .button.small {
      padding: 3px 8px;
      font-size: 11px;
    }
    .button:disabled {
      opacity: 0.5;
      cursor: not-allowed;
      filter: none;
      transform: none;
    }

    /* Pills / Badges */
    .status-pill {
      display: inline-flex;
      align-items: center;
      padding: 3px 10px;
      border-radius: var(--mac-radius-full);
      font-size: 12px;
      font-weight: 600;
      background: var(--mac-bg-tertiary);
      color: var(--text-muted);
      border: none;
    }
    .status-pill.ok { background: var(--success-soft); color: var(--success); }
    .status-pill.warn { background: var(--warning-soft); color: var(--warning); }
    .status-pill.danger { background: var(--danger-soft); color: var(--danger); }

    /* Layout */
    .layout {
      display: flex;
      flex: 1;
      position: relative;
      overflow: hidden;
    }

    .rail-backdrop {
      position: absolute;
      inset: 0;
      border: none;
      padding: 0;
      margin: 0;
      background: rgba(15, 23, 42, 0.34);
      opacity: 0;
      pointer-events: none;
      transition: opacity var(--mac-transition-normal);
      z-index: 40;
      cursor: pointer;
    }

    /* Sidebar */
    .rail {
      width: 280px;
      flex-shrink: 0;
      background: var(--mac-bg-sidebar);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border-right: 0.5px solid var(--mac-divider);
      border-radius: 0;
      box-shadow: none;
      border-top: none;
      border-bottom: none;
      border-left: none;
      transition: width var(--mac-transition-sidebar);
      overflow: hidden;
    }

    .rail-inner {
      width: 280px;
      padding: 10px;
      box-sizing: border-box;
      display: flex;
      flex-direction: column;
      gap: 10px;
      height: 100%;
      overflow-y: auto;
      overflow-x: hidden;
    }

    .rail-section {
      display: flex;
      flex-direction: column;
      gap: 8px;
      min-width: 0;
      overflow: hidden;
    }

    .rail-section-title {
      display: flex;
      align-items: center;
      gap: 8px;
      color: var(--mac-text-secondary);
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      padding: 4px;
    }
    .rail-section-icon {
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .rail-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      transition: opacity var(--mac-transition-fast), height var(--mac-transition-fast);
    }

    body[data-rail-state="collapsed"] .rail {
      width: 40px;
    }
    body[data-rail-state="collapsed"] .rail-inner {
      align-items: center;
    }
    body[data-rail-state="collapsed"] .rail-section {
      align-items: center;
    }
    body[data-rail-state="collapsed"] .rail-section-title span {
      display: none;
    }
    body[data-rail-state="collapsed"] .rail-section-title {
      justify-content: center;
      padding: 8px 0;
    }
    body[data-rail-state="collapsed"] .rail-header {
      opacity: 0;
      height: 0;
      overflow: hidden;
      margin: 0;
      padding: 0;
    }
    body[data-rail-state="collapsed"] .target-card,
    body[data-rail-state="collapsed"] .rail-run-pane {
      display: none;
    }

    /* Main content area */
    .content {
      flex: 1;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      background: var(--mac-bg-primary);
    }

    .target-card {
      width: 100%;
      text-align: left;
      border: none;
      border-radius: var(--mac-radius-component);
      padding: 10px 12px;
      background: transparent;
      cursor: pointer;
      transition: background var(--mac-transition-fast);
      position: relative;
      overflow: hidden;
    }

    .target-card:hover {
      background: var(--mac-bg-hover);
    }

    .target-card.active {
      background: var(--mac-bg-active);
    }

    .target-card.active::before {
      content: "";
      position: absolute;
      left: 0; top: 0; bottom: 0;
      width: 3px;
      border-radius: 0 2px 2px 0;
      background: var(--mac-blue);
    }

    .target-name {
      font-weight: 600;
      font-size: 14px;
      color: var(--text-main);
      margin-bottom: 2px;
    }

    .target-meta {
      color: var(--mac-text-secondary);
      font-size: 11px;
      line-height: 1.5;
    }

    /* Main Content */
    .content {
      display: flex;
      flex-direction: column;
      gap: 18px;
    }

    .panel {
      padding: 20px;
    }

    .panel-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      margin-bottom: 14px;
      border-bottom: 0.5px solid var(--mac-divider);
      padding-bottom: 10px;
      cursor: pointer;
      user-select: none;
      transition: opacity var(--mac-transition-fast);
    }
    .panel-head:hover {
      opacity: 0.85;
    }
    .panel-title-area {
      flex: 1;
    }
    .panel-controls {
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .collapse-icon {
      font-size: 13px;
      color: var(--mac-text-secondary);
      transition: transform var(--mac-transition-normal);
      display: flex;
      align-items: center;
      justify-content: center;
      width: 24px;
      height: 24px;
      border-radius: var(--mac-radius-component);
      background: var(--mac-bg-tertiary);
    }
    .panel.collapsed .collapse-icon {
      transform: rotate(-90deg);
    }
    .panel.collapsed .panel-body {
      display: none;
    }

    .panel-kicker {
      color: var(--mac-blue);
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      margin-bottom: 4px;
    }

    .panel h2 {
      font-size: 1.4rem;
      color: var(--text-main);
      font-weight: 600;
    }

    /* Grids */
    .summary-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
    .recommend-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; }
    .bucket-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
    .template-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
    .template-chip-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
    .template-chip {
      display: inline-flex;
      align-items: center;
      padding: 3px 10px;
      border-radius: var(--mac-radius-full);
      background: var(--mac-bg-tertiary);
      border: 0.5px solid var(--mac-border);
      color: var(--mac-text-secondary);
      font-size: 12px;
      line-height: 1.4;
    }
    .template-chip.warn {
      background: var(--warning-soft);
      border-color: var(--warning-border);
      color: var(--warning);
    }
    .template-chip.target-chip {
      background: var(--accent-strong-soft);
      border-color: var(--accent-strong-border);
      color: var(--accent-text-soft);
    }
    .template-preview {
      min-height: 280px;
      max-height: 520px;
      overflow: auto;
    }
    .template-preview-meta {
      display: grid;
      gap: 12px;
      margin-bottom: 12px;
    }

    /* Cards */
    .data-card {
      background: var(--mac-bg-secondary);
      border: 0.5px solid var(--mac-border);
      border-radius: var(--mac-radius-card);
      padding: 16px;
      transition: background var(--mac-transition-fast);
    }
    .data-card:hover {
      background: var(--mac-bg-hover);
    }

    .metric-value {
      font-size: 2rem;
      font-weight: 700;
      color: var(--text-main);
      margin: 6px 0;
      font-family: var(--font-mono);
      letter-spacing: -0.02em;
    }

    .data-label {
      color: var(--mac-text-secondary);
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }
    
    .data-caption {
      color: var(--text-muted);
      font-size: 13px;
      line-height: 1.5;
    }

    .rec-card { border-left-width: 3px; }
    .rec-queue { font-size: 1.6rem; font-weight: 700; margin: 10px 0 8px; color: var(--text-main); letter-spacing: -0.02em; }
    
    .bucket-body {
      margin-top: 12px;
      font-size: 13px;
      line-height: 1.6;
      color: var(--text-main);
      word-break: break-word;
    }

    /* Tables */
    .table-container { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; }
    th, td {
      text-align: left;
      padding: 10px 14px;
      border-bottom: 0.5px solid var(--mac-divider);
      font-size: 13px;
    }
    th {
      color: var(--mac-text-secondary);
      font-weight: 600;
      text-transform: uppercase;
      font-size: 11px;
      letter-spacing: 0.05em;
      background: transparent;
    }
    tr:hover td { background: var(--mac-bg-hover); }

    .queue-tag {
      background: var(--accent-soft);
      color: var(--mac-blue);
      padding: 3px 10px;
      border-radius: var(--mac-radius-component);
      font-size: 12px;
      font-weight: 500;
    }

    #plannerPanel .rec-queue,
    #plannerPanel .bucket-body,
    #plannerPanel .queue-tag,
    #plannerPanel tbody td {
      font-family: var(--font-mono);
    }

    /* Forms */
    .submit-grid {
      display: grid;
      grid-template-columns: 1.2fr 0.8fr;
      gap: 16px;
    }

    .runs-workspace {
      grid-template-columns: minmax(0, 1fr);
      align-items: start;
    }

    .run-list-pane,
    .run-detail-pane {
      min-width: 0;
    }

    .run-detail-pane {
      min-height: 320px;
    }

    .rail-run-pane {
      padding: 6px;
      overflow: hidden;
      background: transparent;
      border: none;
      border-radius: 0;
      min-width: 0;
      max-width: 100%;
      box-sizing: border-box;
    }

    .rail-run-pane > * {
      min-width: 0;
      overflow-wrap: anywhere;
      word-break: break-word;
    }

    .rail-run-pane .run-toolbar {
      margin-bottom: 8px;
    }

    .rail-run-pane .run-card-actions {
      gap: 6px;
    }

    .rail-run-pane .button.small {
      padding: 4px 8px;
      font-size: 11px;
    }

    .form-group {
      display: flex;
      flex-direction: column;
      gap: 8px;
      min-width: 0;
    }

    .form-label {
      color: var(--mac-text-secondary);
      font-size: 12px;
      font-weight: 500;
    }

    .form-value {
      min-width: 0;
      line-height: 1.45;
      overflow-wrap: anywhere;
      word-break: break-word;
    }

    .form-value-strong {
      font-weight: 600;
    }

    .input-control {
      background: var(--mac-bg-tertiary);
      border: none;
      border-radius: var(--mac-radius-component);
      color: var(--text-main);
      padding: 7px 12px;
      height: 34px;
      font-size: 13px;
      font-family: inherit;
      transition: box-shadow var(--mac-transition-fast);
      box-sizing: border-box;
    }

    textarea.input-control {
      height: auto;
      min-height: 80px;
      padding: 10px 12px;
    }

    .input-control:focus {
      outline: none;
      box-shadow: 0 0 0 3px rgba(0, 122, 255, 0.3);
    }

    .input-control:disabled {
      opacity: 0.4;
      cursor: not-allowed;
    }

    .form-grid-inner {
      display: grid;
      gap: 16px;
    }

    .form-caption {
      color: var(--text-muted);
      font-size: 11px;
      line-height: 1.4;
    }

    .submit-actions {
      display: flex;
      gap: 12px;
      align-items: center;
      margin-top: 8px;
      flex-wrap: wrap;
    }

    .submit-result {
      margin-top: 16px;
      border-radius: var(--mac-radius-card);
      padding: 14px;
      background: var(--result-bg);
      border: 0.5px solid var(--mac-border);
      white-space: pre-wrap;
      font-family: var(--font-mono);
      font-size: 13px;
      line-height: 1.6;
    }

    .submit-result.success { border-color: var(--success-border); color: var(--success); }
    .submit-result.error { border-color: var(--danger-border); color: var(--danger); }
    .hidden { display: none !important; }
    .muted { color: var(--text-muted); }

    .cp2k-builder-toggle {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: auto;
      max-width: 100%;
      min-width: 0;
      padding: 4px 10px;
      border: 0.5px solid var(--mac-border);
      border-radius: 999px;
      background: var(--field-elevated-bg);
      color: var(--text-main);
      cursor: pointer;
      text-align: left;
      transition: border-color var(--mac-transition-fast), background var(--mac-transition-fast), transform var(--mac-transition-fast);
    }

    .cp2k-builder-toggle:hover {
      transform: translateY(-1px);
      border-color: var(--surface-hover-border);
      background: var(--surface-hover);
    }

    .cp2k-builder-toggle.active {
      border-color: var(--accent-border);
      background: var(--accent-soft);
      box-shadow: 0 0 0 1px rgba(0, 122, 255, 0.10);
    }

    .cp2k-builder-toggle:disabled {
      opacity: 0.5;
      cursor: not-allowed;
      transform: none;
    }

    .cp2k-builder-stage {
      display: grid;
      gap: 16px;
      margin-top: 16px;
      align-items: start;
      grid-template-columns: minmax(0, 1fr);
    }

    .cp2k-builder-stage[data-builder-columns="split"] {
      grid-template-columns: minmax(0, 1.2fr) minmax(0, 0.8fr);
      align-items: stretch;
    }

    .cp2k-builder-section {
      display: grid;
      gap: 6px;
      justify-items: stretch;
      align-content: start;
      min-width: 0;
    }

    .cp2k-builder-stage[data-builder-columns="split"] .cp2k-builder-section {
      grid-template-rows: auto minmax(0, 1fr);
      align-self: stretch;
    }

    .cp2k-builder-dock {
      display: grid;
      min-width: 0;
      width: 100%;
    }

    .cp2k-builder-stage[data-builder-columns="split"] .cp2k-builder-dock {
      height: clamp(320px, 50vh, 520px);
    }

    .cp2k-builder-panel,
    .cp2k-patch-panel {
      display: grid;
      gap: 8px;
      min-height: 0;
      min-width: 0;
    }

    .cp2k-builder-stage[data-builder-columns="split"] .cp2k-builder-panel {
      grid-template-rows: auto minmax(0, 1fr);
      height: 100%;
    }

    .cp2k-builder-card-label {
      color: var(--text-muted);
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.05em;
      text-transform: uppercase;
    }

    .cp2k-builder-status-pill,
    .cp2k-builder-legend-item,
    .cp2k-patch-state {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 2px 6px;
      border-radius: 999px;
      border: 1px solid transparent;
      font-size: 10px;
      font-weight: 600;
      line-height: 1.2;
      white-space: nowrap;
    }

    .cp2k-builder-status-pill.is-supported,
    .cp2k-builder-legend-item.is-supported {
      background: rgba(31, 122, 77, 0.10);
      border-color: rgba(31, 122, 77, 0.18);
      color: #1f7a4d;
    }

    .cp2k-builder-status-pill.is-risky,
    .cp2k-builder-legend-item.is-risky {
      background: rgba(154, 107, 0, 0.10);
      border-color: rgba(154, 107, 0, 0.18);
      color: #9a6b00;
    }

    .cp2k-builder-status-pill.is-planned,
    .cp2k-builder-legend-item.is-planned {
      background: rgba(95, 107, 133, 0.10);
      border-color: rgba(95, 107, 133, 0.18);
      color: #5f6b85;
    }

    .cp2k-builder-status-pill.is-blocked,
    .cp2k-builder-legend-item.is-blocked {
      background: rgba(154, 47, 47, 0.10);
      border-color: rgba(154, 47, 47, 0.18);
      color: #9a2f2f;
    }

    .cp2k-builder-legend,
    .cp2k-patch-selected-row {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
    }

    .cp2k-patch-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
      gap: 6px;
      min-width: 0;
    }

    .cp2k-builder-stage[data-builder-columns="split"] .cp2k-patch-panel {
      align-content: start;
      overflow-y: auto;
      overflow-x: hidden;
      padding-right: 2px;
    }

    .cp2k-builder-matrix-cell {
      display: grid;
      gap: 0;
      min-width: 0;
      min-height: 28px;
      min-width: 30px;
      padding: 3px 4px;
      border-radius: 8px;
      border: 0.5px solid var(--surface-border);
      background: var(--field-elevated-bg);
      color: var(--text-main);
      cursor: pointer;
      text-align: center;
      justify-items: center;
      transition: transform var(--mac-transition-fast), border-color var(--mac-transition-fast), background var(--mac-transition-fast);
    }

    .cp2k-builder-matrix-cell:hover {
      transform: translateY(-1px);
      border-color: var(--surface-hover-border);
      background: var(--surface-hover);
    }

    .cp2k-builder-matrix-cell.active {
      border-color: var(--accent-border);
      background: var(--accent-soft);
      box-shadow: 0 0 0 1px rgba(0, 122, 255, 0.10);
    }

    .cp2k-builder-matrix-cell.is-supported {
      border-color: rgba(31, 122, 77, 0.18);
    }

    .cp2k-builder-matrix-cell.is-risky {
      border-color: rgba(154, 107, 0, 0.18);
    }

    .cp2k-builder-matrix-cell.is-planned {
      border-color: rgba(95, 107, 133, 0.18);
    }

    .cp2k-builder-matrix-cell.is-blocked {
      border-color: rgba(154, 47, 47, 0.18);
    }

    .cp2k-builder-matrix-cell.is-supported {
      color: #1f7a4d;
    }

    .cp2k-builder-matrix-cell.is-risky {
      color: #9a6b00;
    }

    .cp2k-builder-matrix-cell.is-planned {
      color: #5f6b85;
    }

    .cp2k-builder-matrix-cell.is-blocked {
      color: #9a2f2f;
    }

    .cp2k-builder-table-wrap {
      min-height: 0;
      overflow: auto;
    }

    .cp2k-builder-table {
      width: 100%;
      min-width: 0;
      table-layout: fixed;
    }

    .cp2k-builder-table th {
      position: sticky;
      top: 0;
      z-index: 1;
      background: var(--field-elevated-bg);
      padding: 6px 5px;
      text-align: center;
    }

    .cp2k-builder-table td {
      white-space: nowrap;
      padding: 4px 3px;
      text-align: center;
    }

    .cp2k-builder-table th:first-child,
    .cp2k-builder-table td:first-child {
      width: 76px;
      text-align: left;
    }

    .cp2k-builder-axis-label {
      display: block;
      font-size: 10px;
      line-height: 1.1;
      white-space: normal;
      overflow-wrap: anywhere;
      word-break: break-word;
    }

    .cp2k-builder-axis-label.is-column {
      text-align: center;
    }

    .cp2k-builder-matrix-symbol {
      font-size: 13px;
      font-weight: 700;
      line-height: 1;
    }

    .cp2k-builder-table-meta {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
      margin-bottom: 6px;
      color: var(--text-muted);
      font-size: 11px;
      line-height: 1.25;
    }

    .cp2k-patch-summary {
      display: grid;
      gap: 6px;
    }

    .cp2k-patch-tile {
      position: relative;
      display: grid;
      gap: 3px;
      min-width: 0;
      padding: 8px 10px;
      border-radius: 10px;
      border: 0.5px solid var(--surface-border);
      background: var(--surface-raised);
      transition: border-color var(--mac-transition-fast), background var(--mac-transition-fast), transform var(--mac-transition-fast);
      cursor: pointer;
    }

    .cp2k-patch-tile:hover {
      transform: translateY(-1px);
      border-color: var(--surface-hover-border);
      background: var(--surface-hover);
    }

    .cp2k-patch-tile.active {
      border-color: var(--accent-border);
      background: var(--accent-soft);
      box-shadow: 0 0 0 1px rgba(0, 122, 255, 0.10);
    }

    .cp2k-patch-tile.disabled {
      opacity: 0.62;
      background: var(--surface-soft);
      cursor: not-allowed;
    }

    .cp2k-patch-checkbox {
      position: absolute;
      top: 9px;
      right: 9px;
      margin: 0;
    }

    .cp2k-patch-title-row {
      display: flex;
      gap: 6px;
      align-items: flex-start;
      justify-content: space-between;
      padding-right: 24px;
    }

    .cp2k-patch-title {
      color: var(--text-main);
      font-size: 12px;
      font-weight: 600;
      line-height: 1.2;
    }

    .cp2k-patch-code {
      color: var(--text-muted);
      font-size: 10px;
      font-family: var(--font-mono);
      line-height: 1.15;
    }

    .cp2k-patch-state.is-active {
      background: var(--accent-soft);
      border-color: var(--accent-border);
      color: var(--accent-text-soft);
    }

    .cp2k-patch-state.is-available {
      background: var(--surface-muted);
      border-color: var(--surface-border);
      color: var(--text-muted);
    }

    .cp2k-patch-state.is-disabled {
      background: var(--warning-soft);
      border-color: var(--warning-border);
      color: #9a6b00;
    }

    .run-toolbar {
      display: flex;
      gap: 12px;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      margin-bottom: 16px;
    }

    .run-import-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }

    .run-tree {
      display: grid;
      gap: 6px;
      min-width: 0;
      overflow: hidden;
    }

    .run-tree-branch {
      margin: 0;
      min-width: 0;
      overflow: hidden;
    }

    .run-tree-branch summary {
      list-style: none;
    }

    .run-tree-branch summary::-webkit-details-marker {
      display: none;
    }

    .run-tree-row {
      display: grid;
      grid-template-columns: 14px auto minmax(40px, 1fr) auto;
      gap: 6px;
      align-items: center;
      width: 100%;
      padding: 5px 6px;
      border-radius: var(--mac-radius-component);
      background: transparent;
      border: 0.5px solid transparent;
      cursor: pointer;
      transition: background var(--mac-transition-fast);
      min-width: 0;
      overflow: hidden;
    }

    .run-tree-row:hover {
      background: var(--mac-bg-hover);
      border-color: var(--mac-border);
    }

    .run-tree-caret {
      width: 12px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--mac-text-secondary);
      transition: transform var(--mac-transition-fast);
    }

    .run-tree-branch[open] > summary .run-tree-caret {
      transform: rotate(90deg);
    }

    .run-tree-kind {
      color: var(--text-muted);
      font-size: 9px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      min-width: 12px;
      max-width: 16px;
      overflow: hidden;
    }

    .run-tree-label {
      color: var(--text-main);
      font-size: 12px;
      font-weight: 600;
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .run-tree-row-main {
      min-width: 0;
      display: grid;
      gap: 2px;
    }

    .run-tree-meta {
      color: var(--text-muted);
      font-size: 11px;
      line-height: 1.4;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .run-tree-tail {
      display: flex;
      gap: 4px;
      align-items: center;
      justify-content: flex-end;
      flex-wrap: wrap;
      min-width: 0;
    }

    .run-tree-tail .status-pill,
    .run-tree-tail .compact-chip,
    .run-tree-tail .template-chip {
      max-width: 100%;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-size: 10px;
      padding: 2px 6px;
    }

    .run-tree-children {
      margin-left: 10px;
      padding-left: 10px;
      border-left: 0.5px solid var(--mac-divider);
      display: grid;
      gap: 4px;
      margin-top: 4px;
    }

    .run-tree-leaf {
      appearance: none;
      display: grid;
      grid-template-columns: auto minmax(0, 1fr);
      gap: 6px;
      align-items: center;
      width: 100%;
      padding: 5px 6px;
      border-radius: var(--mac-radius-component);
      border: 0.5px solid transparent;
      background: transparent;
      text-align: left;
      cursor: pointer;
      transition: background var(--mac-transition-fast);
      min-width: 0;
      overflow: hidden;
    }

    .run-tree-leaf:hover {
      background: var(--mac-bg-hover);
      border-color: var(--mac-border);
    }

    .run-tree-leaf.active {
      background: var(--mac-bg-active);
      border-color: rgba(0, 122, 255, 0.3);
    }

    .compact-chip {
      padding: 3px 8px;
      font-size: 11px;
    }

    .run-card-actions {
      display: flex;
      gap: 8px;
      align-items: center;
      justify-content: flex-end;
      flex-wrap: wrap;
    }

    .run-detail-shell {
      gap: 16px;
    }

    .run-detail-empty {
      display: grid;
      gap: 10px;
      min-height: 260px;
      align-content: center;
      justify-items: start;
      color: var(--text-muted);
    }

    .run-detail-header {
      display: flex;
      justify-content: space-between;
      gap: 16px;
      align-items: flex-start;
      flex-wrap: wrap;
    }

    .run-detail-title {
      display: grid;
      gap: 8px;
      min-width: 0;
    }

    .run-detail-title h3 {
      font-size: clamp(1.25rem, 2vw, 1.7rem);
      line-height: 1.15;
    }

    .run-detail-meta-line {
      color: var(--text-muted);
      font-size: 13px;
      line-height: 1.5;
      word-break: break-word;
    }

    .run-detail-action-group {
      display: flex;
      gap: 10px;
      align-items: center;
      justify-content: flex-end;
      flex-wrap: wrap;
    }

    .run-summary-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
    }

    .run-summary-card-hero {
      grid-column: 1 / -1;
    }

    .run-summary-card {
      border: 0.5px solid var(--mac-border);
      border-radius: var(--mac-radius-card);
      background: var(--mac-bg-secondary);
      padding: 12px 14px;
      display: grid;
      gap: 6px;
      min-width: 0;
    }

    .run-summary-kicker {
      color: var(--mac-text-secondary);
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }

    .run-summary-value {
      font-size: 22px;
      font-weight: 700;
      font-family: var(--font-mono);
      line-height: 1.15;
      word-break: break-word;
    }

    .run-summary-meta {
      color: var(--text-muted);
      font-size: 13px;
      line-height: 1.5;
      word-break: break-word;
    }

    .run-detail-section {
      border: 0.5px solid var(--mac-border);
      border-radius: var(--mac-radius-card);
      background: var(--mac-bg-secondary);
      overflow: hidden;
    }

    .run-detail-section.collapsed .run-detail-section-body {
      display: none;
    }

    .run-detail-section-toggle {
      appearance: none;
      width: 100%;
      border: none;
      background: transparent;
      color: inherit;
      padding: 12px 14px;
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
      text-align: left;
      cursor: pointer;
      transition: background var(--mac-transition-fast);
    }

    .run-detail-section-toggle:hover {
      background: var(--mac-bg-hover);
    }

    .run-detail-section-heading {
      display: grid;
      gap: 4px;
      min-width: 0;
    }

    .run-detail-section-heading strong {
      font-size: 15px;
      line-height: 1.3;
    }


    .run-detail-section-meta,
    .run-detail-section-indicator {
      color: var(--text-muted);
      font-size: 12px;
      line-height: 1.4;
    }

    .run-detail-section-indicator {
      white-space: nowrap;
    }

    .run-detail-section-body {
      padding: 0 14px 14px;
      display: grid;
      gap: 12px;
    }

    .run-detail-section-primary {
      border-left: 3px solid var(--accent);
    }

    .run-detail-section-primary .run-detail-section-heading strong {
      font-size: 16px;
    }

    .run-detail-section-primary .run-detail-section-toggle {
      padding: 14px 16px;
    }

    .run-detail-section-primary:not(.collapsed) {
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
    }

    .run-detail-section-secondary {
      border-color: var(--mac-divider);
    }

    .run-detail-section-secondary > .run-detail-section-toggle {
      padding: 10px 14px;
    }

    .run-detail-section-secondary > .run-detail-section-toggle .run-detail-section-heading strong {
      font-size: 13px;
    }

    .run-detail-section-body > .run-detail-section {
      border-color: var(--mac-divider);
      background: transparent;
    }

    .run-detail-section-secondary .run-detail-section-body {
      gap: 10px;
    }

    .run-detail-section[data-section-id="live-curves"] .run-detail-section-body {
      content-visibility: auto;
    }

    .run-detail-tabs {
      display: grid;
      gap: 12px;
    }

    .run-detail-tab-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 2px;
      background: var(--mac-bg-tertiary);
      border-radius: var(--mac-radius-component);
      padding: 2px;
    }

    .run-detail-tab {
      appearance: none;
      border: none;
      border-radius: calc(var(--mac-radius-component) - 1px);
      background: transparent;
      color: var(--mac-text-secondary);
      padding: 6px 14px;
      font-size: 13px;
      font-weight: 500;
      line-height: 1.2;
      cursor: pointer;
      transition: all var(--mac-transition-fast);
    }

    .run-detail-tab:hover {
      color: var(--text-main);
    }

    .run-detail-tab.active {
      background: var(--mac-bg-secondary);
      color: var(--text-main);
      box-shadow: 0 0.5px 2px rgba(0, 0, 0, 0.12);
    }

    .run-detail-tab-panel {
      border: 0.5px solid var(--mac-border);
      border-radius: var(--mac-radius-card);
      background: var(--mac-bg-secondary);
      padding: 12px;
      display: grid;
      gap: 12px;
    }

    .run-detail-columns {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
      align-items: start;
    }

    .run-detail-column {
      display: grid;
      gap: 16px;
      min-width: 0;
    }

    .run-inline-details,
    .run-detail-subgroup {
      border: 0.5px solid var(--mac-border);
      border-radius: var(--mac-radius-card);
      background: var(--mac-bg-secondary);
      overflow: hidden;
    }

    .run-inline-details summary,
    .run-detail-subgroup summary {
      cursor: pointer;
      list-style: none;
      padding: 12px 14px;
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
    }

    .run-inline-details summary::-webkit-details-marker,
    .run-detail-subgroup summary::-webkit-details-marker {
      display: none;
    }

    .run-inline-details[open] summary,
    .run-detail-subgroup[open] summary {
      border-bottom: 0.5px solid var(--mac-divider);
    }

    .run-inline-details-body,
    .run-detail-subgroup-body {
      padding: 12px 14px 14px;
      display: grid;
      gap: 12px;
    }

    .run-detail-subgroup-summary {
      color: var(--text-muted);
      font-size: 12px;
      line-height: 1.4;
      white-space: nowrap;
    }

    .run-key-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }

    .run-key-item {
      border: 0.5px solid var(--mac-border);
      border-radius: var(--mac-radius-card);
      background: var(--mac-bg-tertiary);
      padding: 12px 14px;
      display: grid;
      gap: 6px;
      min-width: 0;
    }

    .run-key-item-primary {
      border-color: var(--primary-card-border);
      background: var(--primary-card-bg);
      box-shadow: var(--primary-card-shadow);
    }

    .run-key-item-warning {
      border-color: var(--warning-card-border);
      background: var(--warning-card-bg);
      box-shadow: var(--warning-card-shadow);
    }

    .run-key-item-critical {
      border-color: var(--critical-card-border);
      background: var(--critical-card-bg);
      box-shadow: var(--critical-card-shadow);
    }

    .run-key-item-primary .form-label,
    .run-key-item-primary .run-key-value {
      color: var(--primary-card-text);
    }

    .run-key-item-warning .form-label,
    .run-key-item-warning .run-key-value {
      color: var(--warning-card-text);
    }

    .run-key-item-critical .form-label,
    .run-key-item-critical .run-key-value {
      color: var(--critical-card-text);
    }

    .run-key-value {
      font-family: var(--font-mono);
      font-weight: 600;
      line-height: 1.5;
      word-break: break-word;
    }

    .run-progress-primary,
    .run-status-banner {
      font-family: var(--font-mono);
    }

    .run-key-caption {
      color: var(--text-muted);
      font-size: 12px;
      line-height: 1.45;
      word-break: break-word;
    }

    .run-key-item-head,
    .run-reason-head,
    .run-detail-tab-head {
      display: flex;
      justify-content: space-between;
      gap: 10px;
      align-items: flex-start;
    }

    .run-key-help {
      position: relative;
      flex: 0 0 auto;
      margin-left: auto;
    }

    .run-key-help summary {
      list-style: none;
      width: 22px;
      height: 22px;
      border-radius: 999px;
      border: 1px solid var(--accent-border);
      background: var(--accent-soft);
      color: var(--accent);
      font-family: var(--font-mono);
      font-size: 12px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      user-select: none;
    }

    .run-key-help summary::-webkit-details-marker {
      display: none;
    }

    .run-key-help[open] summary {
      border-color: var(--warning-border);
      background: var(--warning-soft);
      color: var(--warning);
    }

    .run-key-help-body {
      position: absolute;
      top: calc(100% + 8px);
      right: 0;
      width: min(340px, 78vw);
      padding: 12px 14px;
      border-radius: var(--mac-radius-card);
      border: 0.5px solid var(--mac-border);
      background: var(--mac-bg-secondary);
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.18), 0 0.5px 0 rgba(255, 255, 255, 0.06) inset;
      color: var(--text-main);
      font-size: 13px;
      line-height: 1.6;
      white-space: normal;
      z-index: 15;
    }

    .run-key-help-body.wide {
      width: min(420px, 84vw);
    }

    .form-label-row {
      display: flex;
      justify-content: space-between;
      gap: 10px;
      align-items: flex-start;
    }

    .run-key-value-mono {
      font-family: var(--font-mono);
    }

    .run-key-value-emphasis {
      font-size: clamp(1.18rem, 1.4vw, 1.55rem);
      line-height: 1.18;
      letter-spacing: -0.02em;
    }

    .run-key-grid-technical .run-key-item {
      gap: 10px;
    }

    .run-key-grid-technical {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }

    .run-key-grid-technical .form-label {
      font-size: 12px;
    }

    .run-key-grid-technical .run-key-value {
      font-family: var(--font-mono);
      font-size: clamp(1.32rem, 1.7vw, 1.85rem);
      line-height: 1.12;
      letter-spacing: -0.02em;
    }

    .run-reason-formula {
      font-family: var(--font-mono);
      font-size: clamp(1.05rem, 1.25vw, 1.28rem);
      line-height: 1.35;
      letter-spacing: -0.02em;
      word-break: break-word;
    }

    .run-meta-grid {
      font-family: var(--font-mono);
    }

    .run-reason-list,
    .run-chart-stack {
      display: grid;
      gap: 10px;
    }

    .run-reason-item {
      border-radius: var(--mac-radius-card);
      background: var(--mac-bg-tertiary);
      border: 0.5px solid var(--mac-border);
      padding: 12px 14px;
      line-height: 1.5;
    }

    body.mobile-focus-mode .runs-workspace[data-mobile-run-view="list"] .run-detail-pane { display: none; }
    body.mobile-focus-mode .runs-workspace[data-mobile-run-view="detail"] .run-list-pane { display: none; }

    body.mobile-focus-mode .titlebar {
      min-height: 72px;
      padding: 8px 12px;
      grid-template-columns: auto minmax(0, 1fr) auto;
      grid-template-areas:
        "left center actions"
        "right right right";
      row-gap: 8px;
    }

    body.mobile-focus-mode .titlebar-right {
      justify-self: stretch;
      justify-content: space-between;
      gap: 6px 10px;
    }

    body.mobile-focus-mode .titlebar-right .titlebar-meta {
      max-width: 100%;
    }

    body.mobile-focus-mode #clientErrorTb:not(:empty) {
      flex-basis: 100%;
      text-align: left;
    }

    body.mobile-focus-mode .layout {
      flex-direction: row;
    }

    body.mobile-focus-mode .rail {
      position: absolute;
      top: 0;
      left: 0;
      bottom: 0;
      width: min(320px, calc(100vw - 48px));
      max-width: calc(100vw - 48px);
      height: auto;
      max-height: none;
      border-right: 0.5px solid var(--mac-divider);
      border-bottom: none;
      box-shadow: 0 24px 48px rgba(0, 0, 0, 0.28);
      transform: translateX(calc(-100% - 18px));
      transition: transform var(--mac-transition-sidebar), box-shadow var(--mac-transition-normal);
      z-index: 60;
    }

    body.mobile-focus-mode .rail-inner {
      width: 100%;
      height: 100%;
      align-items: stretch;
      flex-direction: column;
      flex-wrap: nowrap;
      padding: 12px;
    }

    body.mobile-focus-mode .rail-section {
      align-items: stretch;
    }

    body.mobile-focus-mode .rail-section-title {
      justify-content: flex-start;
      padding: 4px;
    }

    body.mobile-focus-mode .rail-section-title span {
      display: inline;
    }

    body.mobile-focus-mode .rail-header {
      opacity: 1;
      height: auto;
      overflow: visible;
      margin: 0;
      padding: 0;
    }

    body.mobile-focus-mode .target-card,
    body.mobile-focus-mode .rail-run-pane {
      display: block;
    }

    body.mobile-focus-mode .target-card {
      min-width: 0;
    }

    body.mobile-focus-mode .rail-run-pane {
      padding: 6px 0 0;
    }

    body.mobile-focus-mode[data-mobile-rail-open="true"] .rail {
      transform: translateX(0);
    }

    body.mobile-focus-mode[data-mobile-rail-open="true"] .rail-backdrop {
      opacity: 1;
      pointer-events: auto;
    }

    /* Responsive */
    @media (max-width: 1024px) {
      .rail { width: 240px; }
      .rail-inner { width: 240px; }
      .submit-grid { grid-template-columns: 1fr; }
      .cp2k-builder-stage[data-builder-columns="split"] { grid-template-columns: 1fr; }
      .cp2k-builder-stage[data-builder-columns="split"] .cp2k-builder-dock { height: auto; }
      .bucket-grid { grid-template-columns: repeat(2, 1fr); }
      .run-import-grid { grid-template-columns: 1fr; }
      .run-group-header, .run-attempt-row { flex-direction: column; align-items: stretch; }
      .run-card-actions { justify-content: flex-start; }
      .run-key-grid-technical { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 860px) {
      body.mobile-focus-mode .toolbar { padding: 8px 12px; }
      body.mobile-focus-mode .panel { padding: 18px; }
      body.mobile-focus-mode .data-card { padding: 16px; }
      body.mobile-focus-mode .toolbar-row.mass-actions { display: none; }
    }
    @media (max-width: 640px) {
      .content-scroll { padding: 16px; }
      .bucket-grid { grid-template-columns: 1fr; }
      .mobile-nav-row { grid-template-columns: repeat(3, minmax(0, 1fr)); }
      .run-detail-header { flex-direction: column; align-items: stretch; }
      .run-summary-grid,
      .run-key-grid,
      .run-detail-columns { grid-template-columns: 1fr; }
      .run-detail-action-group { justify-content: flex-start; }
      body.mobile-focus-mode .titlebar {
        padding: 8px 10px;
      }
      body.mobile-focus-mode .titlebar-center {
        font-size: 12px;
      }
      body.mobile-focus-mode .titlebar-actions {
        gap: 0;
      }
      body.mobile-focus-mode .titlebar-btn,
      body.mobile-focus-mode .titlebar-toggle {
        width: 24px;
        height: 24px;
      }
      body.mobile-focus-mode #lastUpdatedTb {
        display: none;
      }
    }
    @media (max-width: 420px) {
      body.mobile-focus-mode .titlebar {
        grid-template-columns: auto 1fr;
        grid-template-areas:
          "left actions"
          "right right";
      }
      body.mobile-focus-mode .titlebar-center {
        display: none;
      }
      body.mobile-focus-mode .titlebar-actions {
        justify-self: end;
      }
    }
  </style>
</head>
<body>
  <div class="shell">
    <section class="hero glass-panel">
      <div class="hero-card">
        <span class="eyebrow">AutoSimLab Live Monitor</span>
        <h1>DFT / AIMD / ML-MD Live Ops</h1>
        <p class="hero-copy">Track submit, queue, runtime health, and live scientific signals while AutoSimLab evolves toward a full simulation research pipeline.</p>
      </div>
    </section>

    <!-- macOS TitleBar -->
    <header class="titlebar">
      <div class="titlebar-left">
        <div class="titlebar-logo" title="AutoSimLab">
          <svg width="20" height="20" viewBox="0 0 1024 1024" xmlns="http://www.w3.org/2000/svg">
            <defs>
              <linearGradient id="tlBg" x1="0" y1="0" x2="1024" y2="1024" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#141926"/><stop offset="100%" stop-color="#0a0d14"/></linearGradient>
              <linearGradient id="tlHl" x1="0" y1="0" x2="1024" y2="1024" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="rgba(255,255,255,0.12)"/><stop offset="100%" stop-color="rgba(0,0,0,0.4)"/></linearGradient>
            </defs>
            <rect x="100" y="100" width="824" height="824" rx="180" fill="url(#tlBg)"/>
            <rect x="100" y="100" width="824" height="824" rx="180" fill="url(#tlHl)"/>
            <g transform="translate(512,512)">
              <path d="M0,-140 L120,-70 120,70 0,140 -120,70 -120,-70Z" fill="#1e293b" stroke="#3b82f6" stroke-width="12" stroke-linejoin="round"/>
              <path d="M0,0 L0,-140 M0,0 L120,70 M0,0 L-120,70" stroke="#0ea5e9" stroke-width="8" stroke-linecap="round"/>
              <circle cx="0" cy="0" r="16" fill="#38bdf8"/>
              <circle cx="120" cy="-70" r="12" fill="#8b5cf6"/>
              <circle cx="-120" cy="70" r="12" fill="#2dd4bf"/>
            </g>
            <polyline points="200,680 340,540 450,620 620,440 820,500" fill="none" stroke="#06b6d4" stroke-width="18" stroke-linecap="round" stroke-linejoin="round"/>
            <circle cx="820" cy="500" r="16" fill="#fff"/><circle cx="820" cy="500" r="8" fill="#1d4ed8"/>
            <circle cx="512" cy="512" r="280" fill="none" stroke="rgba(255,255,255,0.1)" stroke-width="12"/>
            <rect x="102" y="102" width="820" height="820" rx="180" fill="none" stroke="rgba(255,255,255,0.3)" stroke-width="4"/>
          </svg>
        </div>
        <button id="railToggleButton" class="titlebar-toggle" onclick="toggleRail()" title="折叠/展开侧边栏" aria-controls="targetRailDrawer" aria-expanded="true">
          <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="2" width="14" height="12" rx="2"/><line x1="5.5" y1="2" x2="5.5" y2="14"/></svg>
        </button>
      </div>
      <div class="titlebar-center" id="titlebarTitle">AutoSimLab Live Monitor</div>
      <div class="titlebar-actions">
        <button id="refreshButton" class="titlebar-btn" title="刷新"><svg width="14" height="14" viewBox="0 0 13 13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M1.5 6.5a5 5 0 0 1 9-3M11.5 6.5a5 5 0 0 1-9 3"/><polyline points="1.5,2.5 1.5,4.5 3.5,4.5"/><polyline points="11.5,10.5 11.5,8.5 9.5,8.5"/></svg></button>
        <button id="autoButton" class="titlebar-btn active" title="自动刷新：开启"><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="6"/><polyline points="8,4.5 8,8 10.5,9.5"/></svg></button>
        <button id="themeButton" class="titlebar-btn" title="主题：浅色"><svg class="theme-icon-light" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="3"/><line x1="8" y1="1.5" x2="8" y2="3"/><line x1="8" y1="13" x2="8" y2="14.5"/><line x1="1.5" y1="8" x2="3" y2="8"/><line x1="13" y1="8" x2="14.5" y2="8"/><line x1="3.4" y1="3.4" x2="4.5" y2="4.5"/><line x1="11.5" y1="11.5" x2="12.6" y2="12.6"/><line x1="3.4" y1="12.6" x2="4.5" y2="11.5"/><line x1="11.5" y1="4.5" x2="12.6" y2="3.4"/></svg><svg class="theme-icon-dark" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M13.5 8.5a5.5 5.5 0 0 1-7-7 6 6 0 1 0 7 7z"/></svg></button>
        <div class="module-manager">
          <button id="moduleButton" class="titlebar-btn" type="button" title="模块"><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="1.5" y="1.5" width="5" height="5" rx="1"/><rect x="9.5" y="1.5" width="5" height="5" rx="1"/><rect x="1.5" y="9.5" width="5" height="5" rx="1"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/></svg></button>
          <div id="moduleMenu" class="module-menu" aria-hidden="true"></div>
        </div>
        <button class="titlebar-btn" onclick="document.querySelectorAll('.panel').forEach(p => p.classList.remove('collapsed'))" title="全部展开"><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="4,6 8,2 12,6"/><polyline points="4,10 8,14 12,10"/></svg></button>
        <button class="titlebar-btn" onclick="document.querySelectorAll('.panel').forEach(p => p.classList.add('collapsed'))" title="全部折叠"><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="4,2 8,6 12,2"/><polyline points="4,14 8,10 12,14"/></svg></button>
      </div>
      <div class="titlebar-right">
        <span id="statusPillTb" class="status-pill">{{INITIAL_STATUS}}</span>
        <span class="titlebar-meta" id="lastUpdatedTb">{{INITIAL_LAST_UPDATED}}</span>
        <span class="titlebar-meta" style="color: var(--danger)" id="clientErrorTb"></span>
      </div>
    </header>

    <section class="mobile-nav mobile-only glass-panel" id="mobileNav">
      <div class="mobile-nav-row">
        <button type="button" id="mobileRunsButton" class="mobile-nav-button" onclick="selectMobileFocus('runs')">Runs</button>
        <button type="button" id="mobileSubmitButton" class="mobile-nav-button" onclick="selectMobileFocus('submit')">Prepare</button>
        <button type="button" id="mobileInfoButton" class="mobile-nav-button" onclick="selectMobileFocus('info')">Info</button>
      </div>
      <div id="mobileFocusMeta" class="mobile-nav-meta">手机端优先显示 Runs 和 Prepare & Submit。</div>
    </section>

    <section class="layout">
      <button type="button" id="railBackdrop" class="rail-backdrop" hidden aria-label="关闭侧边栏"></button>
      <aside id="targetRailDrawer" class="rail">
        <div class="rail-inner">
        <div class="rail-section">
          <div class="rail-section-title">
            <span class="rail-section-icon"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2" width="12" height="5" rx="1.5"/><rect x="2" y="9" width="12" height="5" rx="1.5"/></svg></span>
            <span>Clusters</span>
          </div>
          <div id="targetRail">{{INITIAL_TARGET_RAIL}}</div>
        </div>
        <div class="rail-section">
          <div class="rail-section-title">
            <span class="rail-section-icon"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polygon points="6,3 13,8 6,13"/></svg></span>
            <span>Runs</span>
          </div>
          <div id="runListPane" class="data-card run-list-pane rail-run-pane">
            <div class="run-toolbar">
              <div class="run-card-actions" style="flex-wrap: nowrap; width: 100%;">
                <button id="runImportToggleButton" class="button primary small" style="flex: 1; white-space: nowrap; justify-content: center;">Import Run</button>
                <button id="runLocalDataOpenButton" class="button small" style="flex: 1; white-space: nowrap; justify-content: center;">Local Folder</button>
              </div>
            </div>
            <div id="runLocalDataMeta" class="muted" style="display:none"></div>
            <div id="runImportForm" class="form-grid-inner hidden">
              <div class="run-import-grid">
                <div class="form-group">
                  <span class="form-label">Target</span>
                  <input id="runImportTarget" class="input-control" type="text" disabled>
                </div>
                <div class="form-group">
                  <span class="form-label">Software</span>
                  <select id="runImportSoftware" class="input-control"></select>
                </div>
                <div class="form-group">
                  <span class="form-label">Job ID</span>
                  <input id="runImportJobId" class="input-control" type="text" placeholder="Required">
                </div>
                <div class="form-group">
                  <span class="form-label">Remote Dir</span>
                  <input id="runImportRemoteDir" class="input-control" type="text" placeholder="Required">
                </div>
                <div class="form-group">
                  <span class="form-label">Task Profile</span>
                  <input id="runImportTaskProfile" class="input-control" type="text" value="cp2k">
                </div>
                <div class="form-group">
                  <span class="form-label">Input File</span>
                  <input id="runImportInputFile" class="input-control" type="text" placeholder="Optional">
                </div>
                <div class="form-group">
                  <span class="form-label">Job Name</span>
                  <input id="runImportJobName" class="input-control" type="text" placeholder="Optional">
                </div>
                <div class="form-group">
                  <span class="form-label">Queue</span>
                  <input id="runImportQueue" class="input-control" type="text" placeholder="Optional">
                </div>
                <div class="form-group">
                  <span class="form-label">PPN</span>
                  <input id="runImportPpn" class="input-control" type="number" min="1" placeholder="Optional">
                </div>
                <div class="form-group">
                  <span class="form-label">Walltime</span>
                  <input id="runImportWalltime" class="input-control" type="text" placeholder="Optional">
                </div>
                <div class="form-group">
                  <span class="form-label">Account</span>
                  <input id="runImportAccount" class="input-control" type="text" placeholder="default">
                </div>
              </div>
              <div class="submit-actions">
                <button id="runImportSubmitButton" class="button primary">Import Remote Run</button>
                <button id="runImportCancelButton" class="button" type="button">Close</button>
              </div>
            </div>
            <div id="runImportResult" class="submit-result hidden"></div>
            <div id="runList" class="bucket-body">No runs yet.</div>
          </div>
        </div>
        </div>
      </aside>

      <main class="content">
        <!-- Toolbar merged into titlebar -->
        <div class="content-scroll">
        <!-- Overview -->
        <section id="overviewPanel" class="glass-panel panel" data-mobile-focus="info">
          <div class="panel-head" onclick="this.parentElement.classList.toggle('collapsed')">
            <div class="panel-title-area">
              <div class="panel-kicker">Overview</div>
              <h2 id="overviewTitle">{{INITIAL_OVERVIEW_TITLE}}</h2>
            </div>
            <div class="panel-controls">
              <div id="overviewMeta" class="muted" style="font-size: 13px">{{INITIAL_OVERVIEW_META}}</div>
              <div class="collapse-icon"><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="2.5,4.5 6,8 9.5,4.5"/></svg></div>
            </div>
          </div>
          <div class="panel-body">
            <div class="summary-grid" id="summaryGrid"></div>
          </div>
        </section>

        <section id="runsPanel" class="glass-panel panel" data-mobile-focus="runs">
          <div class="panel-head" onclick="this.parentElement.classList.toggle('collapsed')">
            <div class="panel-title-area">
              <div class="panel-kicker">Automation</div>
              <h2>Attempt Detail</h2>
            </div>
            <div class="panel-controls"><div class="collapse-icon"><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="2.5,4.5 6,8 9.5,4.5"/></svg></div></div>
          </div>
          <div class="panel-body">
            <div id="runsWorkspace" class="submit-grid runs-workspace" data-mobile-run-view="list">
              <div id="runDetailPane" class="data-card run-detail-pane">
                <div class="form-grid-inner run-detail-shell" id="runDetail"></div>
              </div>
            </div>
          </div>
        </section>

        <!-- Submission -->
        <section id="submitPanel" class="glass-panel panel collapsed" data-mobile-focus="submit">
          <div class="panel-head" onclick="this.parentElement.classList.toggle('collapsed')">
            <div class="panel-title-area">
              <div class="panel-kicker">Submission</div>
              <h2>Prepare & Submit</h2>
            </div>
            <div class="panel-controls"><div class="collapse-icon"><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="2.5,4.5 6,8 9.5,4.5"/></svg></div></div>
          </div>
          <div class="panel-body">
            <div class="data-card" style="margin-bottom: 16px;">
              <div class="form-grid-inner">
                <div class="form-group">
                  <div class="form-label-row">
                    <span class="form-label">提交方式</span>
                    <div id="submissionModeHelp"></div>
                  </div>
                  <select id="submissionModeSelect" class="input-control"></select>
                </div>
              </div>
            </div>
            <div id="directSubmitPane">
              <div class="submit-grid">
                <div class="data-card">
                  <div class="form-grid-inner">
                    <div class="form-group">
                      <div class="form-label-row">
                        <span class="form-label">本地任务目录</span>
                        <details class="run-key-help">
                          <summary aria-label="本地任务目录说明" title="本地任务目录说明">!</summary>
                          <div class="run-key-help-body wide">上传已包含提交脚本的目录直接提交。目录根部支持 <code>job.pbs</code> / <code>job.slurm</code>，也支持单个 <code>*.pbs</code> / <code>*.slurm</code> 文件自动识别。手机端如果目录选择不可用，可改传一个 ZIP 包。</div>
                        </details>
                      </div>
                      <input id="folderInput" class="input-control" type="file" webkitdirectory multiple>
                    </div>
                    <div class="form-group mobile-only">
                      <span class="form-label">ZIP 包 (移动端备用)</span>
                      <input id="folderZipInput" class="input-control" type="file" accept=".zip,application/zip">
                    </div>
                    <div class="form-group">
                      <span class="form-label">任务名 (可选)</span>
                      <input id="jobNameInput" class="input-control" type="text" placeholder="默认使用目录名">
                    </div>
                    <div class="form-group">
                      <span class="form-label">项目名 (可选)</span>
                      <input id="projectNameInput" class="input-control" type="text" list="projectNameSuggestions" placeholder="不填则默认上传目录名">
                    </div>
                    <div class="form-group">
                      <span class="form-label">任务画像</span>
                      <select id="taskProfileSelect" class="input-control"></select>
                    </div>
                    <div class="form-group">
                      <span class="form-label">提交队列</span>
                      <select id="queueSelect" class="input-control"></select>
                    </div>
                    <div class="submit-actions">
                      <button id="submitButton" class="button primary">上传并提交</button>
                      <span id="submitStatus" class="status-pill">等待任务目录</span>
                    </div>
                  </div>
                </div>
                <div class="data-card">
                  <div class="form-grid-inner" id="submitPreviewGrid"></div>
                  <div id="submitResult" class="submit-result hidden"></div>
                </div>
              </div>
            </div>
            <div id="generatedSubmitPane" class="hidden">
              <div class="submit-grid">
                <div class="data-card">
                  <div class="form-grid-inner">
                    <div class="form-group">
                      <span class="form-label">软件模板</span>
                      <select id="templateSoftwareSelect" class="input-control"></select>
                    </div>
                    <div class="form-group">
                      <div class="form-label-row">
                        <span class="form-label">本地输入目录</span>
                        <details class="run-key-help">
                          <summary aria-label="本地输入目录说明" title="本地输入目录说明">!</summary>
                          <div class="run-key-help-body">手机端若目录选择不可用，可上传一个 ZIP 包；这时浏览器端不会预览包内文件。</div>
                        </details>
                      </div>
                      <input id="templateFolderInput" class="input-control" type="file" webkitdirectory multiple>
                    </div>
                    <div class="form-group mobile-only">
                      <span class="form-label">ZIP 包 (移动端备用)</span>
                      <input id="templateZipInput" class="input-control" type="file" accept=".zip,application/zip">
                    </div>
                    <div class="form-group">
                      <span class="form-label">任务名 (可选)</span>
                      <input id="templateJobNameInput" class="input-control" type="text" placeholder="默认使用目录名">
                    </div>
                    <div class="form-group">
                      <span class="form-label">项目名 (可选)</span>
                      <input id="templateProjectNameInput" class="input-control" type="text" list="projectNameSuggestions" placeholder="不填则默认上传目录名">
                    </div>
                    <div class="form-group">
                      <span class="form-label">主输入文件</span>
                      <select id="templateInputFileSelect" class="input-control"></select>
                    </div>
                    <div class="form-group">
                      <span class="form-label">提交队列</span>
                      <select id="templateQueueSelect" class="input-control"></select>
                    </div>
                    <div class="submit-actions">
                        <div class="form-group" style="flex: 1">
                        <span class="form-label">PPN</span>
                        <input id="templatePpnInput" class="input-control" type="number" min="1" step="1">
                        </div>
                        <div class="form-group" style="flex: 2">
                        <span class="form-label">Walltime</span>
                        <input id="templateWalltimeInput" class="input-control" type="text" placeholder="e.g. 24:00:00">
                        </div>
                    </div>
                    <div class="submit-actions">
                      <button id="templateSubmitButton" class="button primary">生成脚本并提交</button>
                      <span id="templateSubmitStatus" class="status-pill">等待模板选择</span>
                    </div>
                    <div id="templateNotes" class="muted" style="font-size: 13px; margin-top: 4px;"></div>
                  </div>
                </div>
                <div class="data-card">
                  <div class="form-grid-inner" id="templatePreviewGrid"></div>
                  <div id="templateSubmitResult" class="submit-result hidden"></div>
                </div>
              </div>
            </div>
            <div id="cp2kSpecSubmitPane" class="hidden">
              <div class="submit-grid">
                <div class="data-card">
                  <div class="form-grid-inner">
                    <select id="cp2kRecipeSelect" class="input-control hidden"></select>
                    <div class="form-group">
                      <span class="form-label">体系母板</span>
                      <select id="cp2kBuilderSystemSelect" class="input-control"></select>
                    </div>
                    <div class="form-group">
                      <span class="form-label">任务矩阵</span>
                      <select id="cp2kBuilderTaskSelect" class="input-control"></select>
                    </div>
                    <div class="form-group">
                      <span class="form-label">上一步任务（可选）</span>
                      <select id="cp2kPreviousTaskSelect" class="input-control"></select>
                    </div>
                    <div class="form-group">
                      <span class="form-label">下游目标（可选）</span>
                      <select id="cp2kDownstreamGoalSelect" class="input-control"></select>
                    </div>
                    <div class="form-group">
                      <span class="form-label">Resolved Task ID / Advanced Override</span>
                      <select id="cp2kTaskSelect" class="input-control"></select>
                    </div>
                    <div class="form-group">
                      <div class="form-label-row">
                        <span class="form-label">结构文件 (.cif / POSCAR)</span>
                        <details class="run-key-help">
                          <summary aria-label="结构文件说明" title="结构文件说明">!</summary>
                          <div class="run-key-help-body">上传一个 <code>cif</code> 或 <code>POSCAR</code> 后，AutoSimLab 会按你手选的 task 生成 <code>render_context</code>、<code>input.inp</code> 和对应集群提交脚本。</div>
                        </details>
                      </div>
                      <input id="cp2kCifInput" class="input-control" type="file">
                    </div>
                    <div class="form-group">
                      <span class="form-label">项目名 (可选)</span>
                      <input id="cp2kProjectNameInput" class="input-control" type="text" placeholder="不填则使用 render_context 里的 PROJECT">
                    </div>
                    <div class="form-group">
                      <span class="form-label">任务名 (可选)</span>
                      <input id="cp2kJobNameInput" class="input-control" type="text" placeholder="不填则使用 PROJECT">
                    </div>
                    <div class="form-group">
                      <span class="form-label">提交队列</span>
                      <select id="cp2kQueueSelect" class="input-control"></select>
                    </div>
                    <div class="submit-actions">
                      <div class="form-group" style="flex: 1">
                        <span class="form-label">PPN</span>
                        <input id="cp2kPpnInput" class="input-control" type="number" min="1" step="1">
                      </div>
                      <div class="form-group" style="flex: 2">
                        <span class="form-label">Walltime</span>
                        <input id="cp2kWalltimeInput" class="input-control" type="text" placeholder="e.g. 24:00:00">
                      </div>
                    </div>
                    <textarea id="cp2kContextTextarea" class="input-control hidden" rows="18" spellcheck="false"></textarea>
                    <div class="form-group">
                      <span class="form-label">参数覆盖</span>
                      <div id="cp2kParameterOverrideGrid" class="run-import-grid"></div>
                      <div class="submit-actions">
                        <button id="cp2kSyncParamsButton" class="button small" type="button">从 input 同步参数</button>
                        <div id="cp2kParameterValidation" class="muted" style="font-size: 13px;"></div>
                      </div>
                    </div>
                    <div class="submit-actions">
                      <button id="cp2kPreviewButton" class="button" type="button">从结构文件生成 inp 预览</button>
                      <button id="cp2kExportLocalButton" class="button" type="button">只生成 inp 到本地</button>
                      <button id="cp2kSpecSubmitButton" class="button primary">准备并提交 CP2K 任务</button>
                      <span id="cp2kSpecSubmitStatus" class="status-pill">等待任务选择</span>
                    </div>
                    <div id="cp2kSpecNotes" class="muted" style="font-size: 13px; margin-top: 4px;"></div>
                    <div id="cp2kPolicySummaryGrid" class="form-grid-inner" style="margin-top: 12px;"></div>
                  </div>
                </div>
                <div class="data-card">
                  <div class="form-grid-inner" id="cp2kSpecPreviewGrid"></div>
                  <div class="form-group">
                    <div class="form-label-row">
                      <span class="form-label">input.inp 预览 (可编辑)</span>
                      <details class="run-key-help">
                        <summary aria-label="input.inp 预览说明" title="input.inp 预览说明">!</summary>
                        <div class="run-key-help-body">默认会先给一版推荐参数草稿。提交前你可以微调，但最好保持 <code>PROJECT</code> 和输出文件命名约定不变。</div>
                      </details>
                    </div>
                    <textarea id="cp2kInputTextarea" class="input-control" rows="20" spellcheck="false"></textarea>
                  </div>
                  <div class="form-group">
                    <span class="form-label">提交脚本预览</span>
                    <div id="cp2kScriptPreview" class="submit-result template-preview"></div>
                  </div>
                  <div id="cp2kSpecSubmitResult" class="submit-result hidden"></div>
                </div>
              </div>
              <div id="cp2kBuilderStage" class="cp2k-builder-stage hidden">
                <div id="cp2kBuilderMatrixSection" class="cp2k-builder-section hidden">
                  <button id="cp2kBuilderMatrixToggle" class="cp2k-builder-toggle" type="button">任务状态表格</button>
                  <div id="cp2kBuilderMatrixDock" class="data-card cp2k-builder-dock hidden">
                    <div id="cp2kBuilderMatrix" class="cp2k-builder-panel"></div>
                  </div>
                </div>
                <div id="cp2kBuilderPatchSection" class="cp2k-builder-section hidden">
                  <button id="cp2kBuilderPatchToggle" class="cp2k-builder-toggle" type="button">模块补丁</button>
                  <div id="cp2kBuilderPatchDock" class="data-card cp2k-builder-dock hidden">
                    <div id="cp2kBuilderPatchGrid" class="cp2k-patch-panel"></div>
                  </div>
                </div>
              </div>
            </div>
            <datalist id="projectNameSuggestions"></datalist>
          </div>
        </section>

        <!-- Template Library -->
        <section id="templateLibraryPanel" class="glass-panel panel collapsed" data-mobile-focus="info">
          <div class="panel-head" onclick="this.parentElement.classList.toggle('collapsed')">
            <div class="panel-title-area">
              <div class="panel-kicker">Template Library</div>
              <h2>Browse & Fill Gaps</h2>
            </div>
            <div class="panel-controls"><div class="collapse-icon"><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="2.5,4.5 6,8 9.5,4.5"/></svg></div></div>
          </div>
          <div class="panel-body">
            <div class="summary-grid" id="templateLibrarySummary"></div>
            <div class="data-card" style="margin-top: 16px;">
              <div class="form-grid-inner">
                <div class="form-group">
                  <span class="form-label">Coverage by Target</span>
                  <div class="muted">快速看每个 HPC target 已配置了多少模板、还缺多少模板入口，便于决定下一步先补哪里。</div>
                </div>
                <div class="template-grid" id="templateCoverageGrid"></div>
              </div>
            </div>
            <div class="submit-grid" style="margin-top: 16px;">
              <div class="data-card">
                <div class="form-grid-inner">
                  <div class="form-group">
                    <span class="form-label">Configured Templates</span>
                    <div class="muted">当前 target 已可用于自动生成脚本提交的模板。点击卡片可查看脚本预览。</div>
                  </div>
                  <div class="template-grid" id="templateCatalogGrid"></div>
                </div>
                <div class="form-grid-inner" style="margin-top: 20px;">
                  <div class="form-group">
                    <span class="form-label">Gap Candidates</span>
                    <div class="muted">根据 target 的 task profiles 推出的待补充模板候选，方便继续完善模版库。</div>
                  </div>
                  <div class="template-grid" id="templateGapGrid"></div>
                </div>
              </div>
              <div class="data-card">
                <div class="form-grid-inner">
                  <div class="form-group">
                    <span class="form-label">Preview Script</span>
                    <div id="templateLibraryPreviewMeta" class="template-preview-meta muted"></div>
                  </div>
                  <div id="templateLibraryPreview" class="submit-result template-preview"></div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <!-- Resource Planner -->
        <section id="plannerPanel" class="glass-panel panel" data-mobile-focus="info">
          <div class="panel-head" onclick="this.parentElement.classList.toggle('collapsed')">
            <div class="panel-title-area">
              <div class="panel-kicker">Resource Planner</div>
              <h2>Recommendation, Nodes & Queues</h2>
            </div>
            <div class="panel-controls"><div class="collapse-icon"><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="2.5,4.5 6,8 9.5,4.5"/></svg></div></div>
          </div>
          <div class="panel-body">
            <div class="data-card" style="margin-bottom: 16px;">
              <div class="form-grid-inner" style="margin-bottom: 8px;">
                <div class="form-group">
                  <span class="form-label">Recommendation</span>
                </div>
              </div>
              <div class="recommend-grid" id="recommendGrid"></div>
            </div>
            <div class="data-card">
              <div class="form-grid-inner" style="margin-bottom: 8px;">
                <div class="form-group">
                  <span class="form-label">Nodes & Queues</span>
                </div>
              </div>
              <div class="bucket-grid" id="bucketGrid"></div>
              <div class="table-container" style="margin-top: 16px;">
                <table>
                  <thead>
                    <tr>
                      <th>队列</th>
                      <th>类型</th>
                      <th>负载</th>
                      <th>节点</th>
                      <th>成员节点</th>
                    </tr>
                  </thead>
                  <tbody id="queueTable"></tbody>
                </table>
              </div>
            </div>
          </div>
        </section>

        </div><!-- /content-scroll -->
        <!-- Status Bar -->
        <div class="content-statusbar">
          <span id="statusPill" class="status-pill">{{INITIAL_STATUS}}</span>
          <span class="muted" style="font-size: 12px" id="lastUpdated">{{INITIAL_LAST_UPDATED}}</span>
          <span class="muted" style="font-size: 12px; color: var(--danger)" id="clientError"></span>
        </div>
      </main>
    </section>
  </div>

  <script>
    {{SESSION_BOOTSTRAP}}

    // Targeted DOM updates to prevent focus/state destruction on auto-refresh
    const updateElementHTML = (el, newHtml) => { if (el && el.innerHTML !== newHtml) { el.innerHTML = newHtml; } };
    const updateElementText = (el, newText) => { if (el && el.textContent !== newText) { el.textContent = newText; } };

    const themeStorageKey = "autosimlab.dashboard.theme";
    const railStateStorageKey = "autosimlab.dashboard.railState";
    const moduleVisibilityStorageKey = "autosimlab.dashboard.moduleVisibility";
    const themeModes = new Set(["light", "dark"]);
    const initialThemeMode = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const railStateModes = {
      collapsed: "collapsed",
      expanded: "expanded"
    };

    // Core state
    const state = {
      targets: [],
      selectedTarget: null,
      currentPayload: null,
      submissionMode: "auto",
      selectedTemplateSoftware: null,
      selectedMonitorSchema: null,
      autoRefresh: true,
      timer: null,
      submitQueueDirty: false,
      templateSoftwareDirty: false,
      templateQueueDirty: false,
      templatePpnDirty: false,
      cp2kTaskDirty: false,
      cp2kQueueDirty: false,
      cp2kPpnDirty: false,
      cp2kContextDirty: false,
      cp2kInputDirty: false,
      cp2kPreviewPayload: null,
      cp2kBuilderPatchIds: [],
      cp2kBuilderMatrixExpanded: false,
      cp2kBuilderPatchExpanded: false,
      cp2kParameterValues: {},
      cp2kOverridesDirty: false,
      cp2kParsedInputParameters: {},
      cp2kParameterMismatchKeys: [],
      runs: [],
      runGroups: [],
      projectNameSuggestions: [],
      localRunsDataDir: "",
      localRunsDbPath: "",
      selectedRunId: null,
      selectedRunAttemptIndex: null,
      selectedRunDetail: null,
      retryEditor: null,
      mobileRunView: "list",
      themeMode: initialThemeMode,
      railState: "expanded",
      moduleVisibility: {},
      moduleMenuOpen: false,
      runDetailSections: {},
      runDetailTab: null,
      runElectronicTab: null,
      runDiagnosticsTab: null,
      snapshotRetryTimer: null,
      mobileMode: false,
      mobileRailOpen: false,
      mobileFocus: "runs",
      forceMobileMode: false,
    };

    const sessionState = {
      enabled: Boolean(window.__AUTOSIMLAB_SESSION_ENABLED),
      timer: null,
      heartbeatMs: Number(window.__AUTOSIMLAB_SESSION_HEARTBEAT_MS || 2000),
      disconnectSent: false,
    };

    // DOM Elements
    const els = {
      mobileNav: document.getElementById("mobileNav"),
      mobileRunsButton: document.getElementById("mobileRunsButton"),
      mobileSubmitButton: document.getElementById("mobileSubmitButton"),
      mobileInfoButton: document.getElementById("mobileInfoButton"),
      mobileFocusMeta: document.getElementById("mobileFocusMeta"),
      railToggleButton: document.getElementById("railToggleButton"),
      railBackdrop: document.getElementById("railBackdrop"),
      targetRail: document.getElementById("targetRail"),
      refreshButton: document.getElementById("refreshButton"),
      autoButton: document.getElementById("autoButton"),
      themeButton: document.getElementById("themeButton"),
      moduleButton: document.getElementById("moduleButton"),
      moduleMenu: document.getElementById("moduleMenu"),
      statusPill: document.getElementById("statusPillTb"),
      lastUpdated: document.getElementById("lastUpdatedTb"),
      clientError: document.getElementById("clientErrorTb"),
      overviewPanel: document.getElementById("overviewPanel"),
      runsPanel: document.getElementById("runsPanel"),
      submitPanel: document.getElementById("submitPanel"),
      templateLibraryPanel: document.getElementById("templateLibraryPanel"),
      plannerPanel: document.getElementById("plannerPanel"),
      overviewTitle: document.getElementById("overviewTitle"),
      overviewMeta: document.getElementById("overviewMeta"),
      summaryGrid: document.getElementById("summaryGrid"),
      templateLibrarySummary: document.getElementById("templateLibrarySummary"),
      templateCoverageGrid: document.getElementById("templateCoverageGrid"),
      templateCatalogGrid: document.getElementById("templateCatalogGrid"),
      templateGapGrid: document.getElementById("templateGapGrid"),
      templateLibraryPreviewMeta: document.getElementById("templateLibraryPreviewMeta"),
      templateLibraryPreview: document.getElementById("templateLibraryPreview"),
      bucketGrid: document.getElementById("bucketGrid"),
      recommendGrid: document.getElementById("recommendGrid"),
      queueTable: document.getElementById("queueTable"),
      runsWorkspace: document.getElementById("runsWorkspace"),
      runListPane: document.getElementById("runListPane"),
      runDetailPane: document.getElementById("runDetailPane"),
      runList: document.getElementById("runList"),
      runDetail: document.getElementById("runDetail"),
      runLocalDataMeta: document.getElementById("runLocalDataMeta"),
      runLocalDataOpenButton: document.getElementById("runLocalDataOpenButton"),
      runImportToggleButton: document.getElementById("runImportToggleButton"),
      runImportForm: document.getElementById("runImportForm"),
      runImportTarget: document.getElementById("runImportTarget"),
      runImportSoftware: document.getElementById("runImportSoftware"),
      runImportJobId: document.getElementById("runImportJobId"),
      runImportRemoteDir: document.getElementById("runImportRemoteDir"),
      runImportTaskProfile: document.getElementById("runImportTaskProfile"),
      runImportInputFile: document.getElementById("runImportInputFile"),
      runImportJobName: document.getElementById("runImportJobName"),
      runImportQueue: document.getElementById("runImportQueue"),
      runImportPpn: document.getElementById("runImportPpn"),
      runImportWalltime: document.getElementById("runImportWalltime"),
      runImportAccount: document.getElementById("runImportAccount"),
      runImportSubmitButton: document.getElementById("runImportSubmitButton"),
      runImportCancelButton: document.getElementById("runImportCancelButton"),
      runImportResult: document.getElementById("runImportResult"),

      submissionModeSelect: document.getElementById("submissionModeSelect"),
      submissionModeHelp: document.getElementById("submissionModeHelp"),
      directSubmitPane: document.getElementById("directSubmitPane"),
      generatedSubmitPane: document.getElementById("generatedSubmitPane"),
      cp2kSpecSubmitPane: document.getElementById("cp2kSpecSubmitPane"),
      
      folderInput: document.getElementById("folderInput"),
      folderZipInput: document.getElementById("folderZipInput"),
      jobNameInput: document.getElementById("jobNameInput"),
      projectNameInput: document.getElementById("projectNameInput"),
      projectNameSuggestions: document.getElementById("projectNameSuggestions"),
      taskProfileSelect: document.getElementById("taskProfileSelect"),
      queueSelect: document.getElementById("queueSelect"),
      submitButton: document.getElementById("submitButton"),
      submitStatus: document.getElementById("submitStatus"),
      submitPreviewGrid: document.getElementById("submitPreviewGrid"),
      submitResult: document.getElementById("submitResult"),
      
      tSoftSelect: document.getElementById("templateSoftwareSelect"),
      tFolderInput: document.getElementById("templateFolderInput"),
      tZipInput: document.getElementById("templateZipInput"),
      tJobNameInput: document.getElementById("templateJobNameInput"),
      tProjectNameInput: document.getElementById("templateProjectNameInput"),
      tInputFileSelect: document.getElementById("templateInputFileSelect"),
      tQueueSelect: document.getElementById("templateQueueSelect"),
      tPpn: document.getElementById("templatePpnInput"),
      tWalltime: document.getElementById("templateWalltimeInput"),
      tSubBtn: document.getElementById("templateSubmitButton"),
      tSubStatus: document.getElementById("templateSubmitStatus"),
      tNotes: document.getElementById("templateNotes"),
      tPreviewGrid: document.getElementById("templatePreviewGrid"),
      tSubResult: document.getElementById("templateSubmitResult"),

      cp2kRecipeSelect: document.getElementById("cp2kRecipeSelect"),
      cp2kBuilderSystemSelect: document.getElementById("cp2kBuilderSystemSelect"),
      cp2kBuilderTaskSelect: document.getElementById("cp2kBuilderTaskSelect"),
      cp2kBuilderMatrixToggle: document.getElementById("cp2kBuilderMatrixToggle"),
      cp2kBuilderPatchToggle: document.getElementById("cp2kBuilderPatchToggle"),
      cp2kBuilderStage: document.getElementById("cp2kBuilderStage"),
      cp2kBuilderMatrixSection: document.getElementById("cp2kBuilderMatrixSection"),
      cp2kBuilderPatchSection: document.getElementById("cp2kBuilderPatchSection"),
      cp2kBuilderMatrixDock: document.getElementById("cp2kBuilderMatrixDock"),
      cp2kBuilderPatchDock: document.getElementById("cp2kBuilderPatchDock"),
      cp2kBuilderMatrix: document.getElementById("cp2kBuilderMatrix"),
      cp2kBuilderPatchGrid: document.getElementById("cp2kBuilderPatchGrid"),
      cp2kPreviousTaskSelect: document.getElementById("cp2kPreviousTaskSelect"),
      cp2kDownstreamGoalSelect: document.getElementById("cp2kDownstreamGoalSelect"),
      cp2kTaskSelect: document.getElementById("cp2kTaskSelect"),
      cp2kCifInput: document.getElementById("cp2kCifInput"),
      cp2kProjectNameInput: document.getElementById("cp2kProjectNameInput"),
      cp2kJobNameInput: document.getElementById("cp2kJobNameInput"),
      cp2kQueueSelect: document.getElementById("cp2kQueueSelect"),
      cp2kPpnInput: document.getElementById("cp2kPpnInput"),
      cp2kWalltimeInput: document.getElementById("cp2kWalltimeInput"),
      cp2kContextTextarea: document.getElementById("cp2kContextTextarea"),
      cp2kParameterOverrideGrid: document.getElementById("cp2kParameterOverrideGrid"),
      cp2kSyncParamsButton: document.getElementById("cp2kSyncParamsButton"),
      cp2kParameterValidation: document.getElementById("cp2kParameterValidation"),
      cp2kInputTextarea: document.getElementById("cp2kInputTextarea"),
      cp2kScriptPreview: document.getElementById("cp2kScriptPreview"),
      cp2kPreviewButton: document.getElementById("cp2kPreviewButton"),
      cp2kExportLocalButton: document.getElementById("cp2kExportLocalButton"),
      cp2kSpecSubmitButton: document.getElementById("cp2kSpecSubmitButton"),
      cp2kSpecSubmitStatus: document.getElementById("cp2kSpecSubmitStatus"),
      cp2kSpecNotes: document.getElementById("cp2kSpecNotes"),
      cp2kPolicySummaryGrid: document.getElementById("cp2kPolicySummaryGrid"),
      cp2kSpecPreviewGrid: document.getElementById("cp2kSpecPreviewGrid"),
      cp2kSpecSubmitResult: document.getElementById("cp2kSpecSubmitResult")
    };

    const moduleDefinitions = [
      {key: "overviewPanel", label: "Overview", hint: "Cluster summary and top-level health.", focus: "info", defaultVisible: true, element: els.overviewPanel},
      {key: "runsPanel", label: "Attempt Detail", hint: "Run detail, approvals, and monitoring.", focus: "runs", defaultVisible: true, element: els.runsPanel},
      {key: "submitPanel", label: "Prepare & Submit", hint: "Task preparation and submission flows.", focus: "submit", defaultVisible: true, element: els.submitPanel},
      {key: "templateLibraryPanel", label: "Browse & Fill Gaps", hint: "Template coverage and gap scanning.", focus: "info", defaultVisible: false, element: els.templateLibraryPanel},
      {key: "plannerPanel", label: "Recommendation, Nodes & Queues", hint: "Resource planning and queue layout.", focus: "info", defaultVisible: true, element: els.plannerPanel},
    ];

    function applyRailState(mode) {
      const normalized = railStateModes[mode] ? mode : "expanded";
      state.railState = normalized;
      document.body.dataset.railState = normalized;
      try {
        localStorage.setItem(railStateStorageKey, normalized);
      } catch (err) {}
      syncRailControls();
    }

    function syncRailControls() {
      const mobileOpen = state.mobileMode && state.mobileRailOpen;
      document.body.dataset.mobileRailOpen = mobileOpen ? "true" : "false";
      if (els.railBackdrop) {
        els.railBackdrop.hidden = !state.mobileMode;
        els.railBackdrop.setAttribute("aria-hidden", String(!mobileOpen));
      }
      if (!els.railToggleButton) return;
      els.railToggleButton.classList.toggle("active", mobileOpen);
      els.railToggleButton.setAttribute("aria-expanded", String(state.mobileMode ? mobileOpen : state.railState !== "collapsed"));
      els.railToggleButton.setAttribute(
        "title",
        state.mobileMode
          ? (mobileOpen ? "收起侧边栏" : "打开侧边栏")
          : (state.railState === "collapsed" ? "展开侧边栏" : "折叠侧边栏"),
      );
    }

    function setMobileRailOpen(open) {
      state.mobileRailOpen = Boolean(open) && state.mobileMode;
      syncRailControls();
    }

    window.toggleRail = () => {
      if (state.mobileMode) {
        setMobileRailOpen(!state.mobileRailOpen);
        return;
      }
      const newMode = state.railState === "expanded" ? "collapsed" : "expanded";
      applyRailState(newMode);
    };

    function defaultModuleVisibility() {
      return Object.fromEntries(moduleDefinitions.map((item) => [item.key, item.defaultVisible !== false]));
    }

    function normalizeModuleVisibility(value) {
      const defaults = defaultModuleVisibility();
      if (!value || typeof value !== "object") return defaults;
      const normalized = {...defaults};
      moduleDefinitions.forEach((item) => {
        if (typeof value[item.key] === "boolean") normalized[item.key] = value[item.key];
      });
      return normalized;
    }

    function visibleModulesForFocus(focus) {
      return moduleDefinitions.filter((item) => item.focus === focus && state.moduleVisibility[item.key] !== false);
    }

    function ensureVisibleMobileFocus() {
      const activeCount = visibleModulesForFocus(state.mobileFocus).length;
      if (activeCount > 0) return;
      const fallback = ["runs", "submit", "info"].find((focus) => visibleModulesForFocus(focus).length > 0) || "runs";
      state.mobileFocus = fallback;
      document.body.dataset.mobileFocus = state.mobileFocus;
    }

    function syncModuleButton() {
      if (!els.moduleButton) return;
      const visibleCount = moduleDefinitions.filter((item) => state.moduleVisibility[item.key] !== false).length;
      els.moduleButton.setAttribute("title", `模块 ${visibleCount}/${moduleDefinitions.length}`);
      els.moduleButton.setAttribute("aria-pressed", String(state.moduleMenuOpen));
    }

    function renderModuleMenu() {
      if (!els.moduleMenu) return;
      const rows = moduleDefinitions.map((item) => {
        const visible = state.moduleVisibility[item.key] !== false;
        return `
          <div class="module-menu-row">
            <div class="module-menu-label">
              <strong>${escapeHtml(item.label)}</strong>
              <span>${escapeHtml(item.hint)}</span>
            </div>
            <button class="button small${visible ? "" : " danger"}" type="button" data-module-action="toggle" data-module-key="${escapeHtml(item.key)}">${visible ? "隐藏" : "显示"}</button>
          </div>
        `;
      }).join("");
      updateElementHTML(els.moduleMenu, `
        <div class="module-menu-head">
          <div class="module-menu-label">
            <strong>模块显示</strong>
            <span>手动控制顶层模块的显示与隐藏。</span>
          </div>
          <div class="module-menu-actions">
            <button class="button small" type="button" data-module-action="show-all">全部显示</button>
            <button class="button small" type="button" data-module-action="defaults">恢复默认</button>
          </div>
        </div>
        <div class="module-menu-grid">${rows}</div>
        <div class="module-menu-note">Browse & Fill Gaps 当前默认隐藏，但你可以随时手动打开。</div>
      `);
      els.moduleMenu.classList.toggle("open", state.moduleMenuOpen);
      els.moduleMenu.setAttribute("aria-hidden", String(!state.moduleMenuOpen));
      syncModuleButton();
    }

    function applyModuleVisibility({persist = true} = {}) {
      state.moduleVisibility = normalizeModuleVisibility(state.moduleVisibility);
      moduleDefinitions.forEach((item) => {
        if (!item.element) return;
        item.element.classList.toggle("panel-hidden", state.moduleVisibility[item.key] === false);
      });
      ensureVisibleMobileFocus();
      syncRunsWorkspaceMode();
      syncMobileFocusButtons();
      renderModuleMenu();
      if (!persist) return;
      try {
        localStorage.setItem(moduleVisibilityStorageKey, JSON.stringify(state.moduleVisibility));
      } catch (err) {}
    }

    function setModuleMenuOpen(open) {
      state.moduleMenuOpen = Boolean(open);
      renderModuleMenu();
    }

    function toggleModuleVisibility(key) {
      if (!moduleDefinitions.some((item) => item.key === key)) return;
      state.moduleVisibility = {...state.moduleVisibility, [key]: !(state.moduleVisibility[key] !== false)};
      applyModuleVisibility();
    }

    const mobileFocuses = new Set(["runs", "submit", "info"]);
    const cp2kParameterMeta = {
      CHARGE: {label: "Charge", type: "number", step: "1"},
      MULTIPLICITY: {label: "Multiplicity", type: "number", step: "1"},
      UKS: {label: "UKS", type: "select", options: [{value: "F", label: "F"}, {value: "T", label: "T"}]},
      CUTOFF_RY: {label: "Cutoff (Ry)", type: "number", step: "1"},
      REL_CUTOFF_RY: {label: "Rel Cutoff (Ry)", type: "number", step: "1"},
      EPS_SCF: {label: "EPS_SCF", type: "number", step: "0.000001"},
      MAX_SCF: {label: "MAX_SCF", type: "number", step: "1"},
      OUTER_EPS_SCF: {label: "OUTER_EPS_SCF", type: "number", step: "0.000001"},
      OUTER_MAX_SCF: {label: "OUTER_MAX_SCF", type: "number", step: "1"},
      KX: {label: "KX", type: "number", step: "1"},
      KY: {label: "KY", type: "number", step: "1"},
      KZ: {label: "KZ", type: "number", step: "1"},
      ADDED_MOS: {label: "ADDED_MOS", type: "number", step: "1"},
      BAND_ADDED_MOS: {label: "BAND_ADDED_MOS", type: "number", step: "1"},
      ELEC_TEMP_K: {label: "Elec Temp (K)", type: "number", step: "1"},
      MD_STEPS: {label: "MD_STEPS", type: "number", step: "1"},
      TIMESTEP_FS: {label: "Timestep (fs)", type: "number", step: "0.1"},
      TEMPERATURE_K: {label: "Temperature (K)", type: "number", step: "1"},
      THERMOSTAT_TYPE: {label: "Thermostat", type: "select", options: [{value: "CSVR", label: "CSVR"}, {value: "NOSE", label: "NOSE"}]},
      THERMO_TIMECON_FS: {label: "Thermo TIMECON (fs)", type: "number", step: "1"},
      BARO_TIMECON_FS: {label: "Baro Tau (fs)", type: "number", step: "1"},
      PRESSURE_BAR: {label: "Pressure (bar)", type: "number", step: "1"},
      MIXING_METHOD: {label: "MIXING METHOD", type: "text"},
      MIXING_ALPHA: {label: "MIXING ALPHA", type: "number", step: "0.01"},
      MIXING_BETA: {label: "MIXING BETA", type: "number", step: "0.01"},
      MIXING_NBROYDEN: {label: "MIXING NBROYDEN", type: "number", step: "1"},
      OT_MINIMIZER: {label: "OT MINIMIZER", type: "select", options: [{value: "DIIS", label: "DIIS"}, {value: "CG", label: "CG"}]},
      OT_LINESEARCH: {label: "OT LINESEARCH", type: "select", options: [{value: "2PNT", label: "2PNT"}, {value: "3PNT", label: "3PNT"}, {value: "GOLD", label: "GOLD"}]},
      MAX_GEO_ITER: {label: "MAX_GEO_ITER", type: "number", step: "1"},
      MAX_CELL_ITER: {label: "MAX_CELL_ITER", type: "number", step: "1"},
    };
    const cp2kParameterOrder = [
      "CHARGE", "MULTIPLICITY", "UKS",
      "CUTOFF_RY", "REL_CUTOFF_RY", "EPS_SCF", "MAX_SCF", "OUTER_EPS_SCF", "OUTER_MAX_SCF",
      "KX", "KY", "KZ", "ADDED_MOS", "BAND_ADDED_MOS", "ELEC_TEMP_K",
      "MD_STEPS", "TIMESTEP_FS", "TEMPERATURE_K", "THERMOSTAT_TYPE", "THERMO_TIMECON_FS", "PRESSURE_BAR", "BARO_TIMECON_FS",
      "MIXING_METHOD", "MIXING_ALPHA", "MIXING_BETA", "MIXING_NBROYDEN",
      "OT_MINIMIZER", "OT_LINESEARCH",
      "MAX_GEO_ITER", "MAX_CELL_ITER",
    ];
    const cp2kInputParameterPatterns = {
      CHARGE: /^\\s*CHARGE\\s+(.+?)\\s*$/im,
      MULTIPLICITY: /^\\s*MULTIPLICITY\\s+(.+?)\\s*$/im,
      UKS: /^\\s*UKS\\s+(.+?)\\s*$/im,
      CUTOFF_RY: /^\\s*CUTOFF\\s+(.+?)\\s*$/im,
      REL_CUTOFF_RY: /^\\s*REL_CUTOFF\\s+(.+?)\\s*$/im,
      EPS_SCF: /^\\s*EPS_SCF\\s+(.+?)\\s*$/im,
      MAX_SCF: /^\\s*MAX_SCF\\s+(.+?)\\s*$/im,
      OUTER_EPS_SCF: /&OUTER_SCF[\\s\\S]*?^\\s*EPS_SCF\\s+(.+?)\\s*$/im,
      OUTER_MAX_SCF: /&OUTER_SCF[\\s\\S]*?^\\s*MAX_SCF\\s+(.+?)\\s*$/im,
      ADDED_MOS: /^\\s*ADDED_MOS\\s+(.+?)\\s*$/im,
      BAND_ADDED_MOS: /&BAND_STRUCTURE[\\s\\S]*?^\\s*ADDED_MOS\\s+(.+?)\\s*$/im,
      ELEC_TEMP_K: /^\\s*ELECTRONIC_TEMPERATURE\\s+\\[K\\]\\s+(.+?)\\s*$/im,
      MD_STEPS: /^\\s*STEPS\\s+(.+?)\\s*$/im,
      TIMESTEP_FS: /^\\s*TIMESTEP\\s+\\[fs\\]\\s+(.+?)\\s*$/im,
      TEMPERATURE_K: /^\\s*TEMPERATURE\\s+\\[K\\]\\s+(.+?)\\s*$/im,
      THERMOSTAT_TYPE: /&THERMOSTAT[\\s\\S]*?^\\s*TYPE\\s+(.+?)\\s*$/im,
      PRESSURE_BAR: /^\\s*PRESSURE\\s+\\[bar\\]\\s+(.+?)\\s*$/im,
      MIXING_METHOD: /&MIXING[\\s\\S]*?^\\s*METHOD\\s+(.+?)\\s*$/im,
      MIXING_ALPHA: /&MIXING[\\s\\S]*?^\\s*ALPHA\\s+(.+?)\\s*$/im,
      MIXING_BETA: /&MIXING[\\s\\S]*?^\\s*BETA\\s+(.+?)\\s*$/im,
      MIXING_NBROYDEN: /&MIXING[\\s\\S]*?^\\s*NBROYDEN\\s+(.+?)\\s*$/im,
      OT_MINIMIZER: /&OT\\s+T[\\s\\S]*?^\\s*MINIMIZER\\s+(.+?)\\s*$/im,
      OT_LINESEARCH: /&OT\\s+T[\\s\\S]*?^\\s*LINESEARCH\\s+(.+?)\\s*$/im,
      MAX_GEO_ITER: /&GEO_OPT[\\s\\S]*?^\\s*MAX_ITER\\s+(.+?)\\s*$/im,
      MAX_CELL_ITER: /&CELL_OPT[\\s\\S]*?^\\s*MAX_ITER\\s+(.+?)\\s*$/im,
    };
    const mobileRunViews = new Set(["list", "detail"]);
    const mobileViewportQuery = window.matchMedia ? window.matchMedia("(max-width: 860px)") : null;
    const normalizeThemeMode = (value) => {
      const mode = String(value || "").trim().toLowerCase();
      return themeModes.has(mode) ? mode : "light";
    };
    const syncThemeButton = () => {
      if (!els.themeButton) return;
      const current = normalizeThemeMode(state.themeMode);
      const next = current === "light" ? "深色" : "浅色";
      els.themeButton.setAttribute("title", `主题：${current === "light" ? "浅色" : "深色"}`);
      els.themeButton.setAttribute("aria-label", `切换到${next}主题`);
      els.themeButton.setAttribute("title", `切换到${next}主题`);
      els.themeButton.setAttribute("aria-pressed", String(current === "light"));
    };
    const applyThemeMode = (value, {persist = true} = {}) => {
      const mode = normalizeThemeMode(value);
      state.themeMode = mode;
      document.documentElement.dataset.theme = mode;
      syncThemeButton();
      if (!persist) return;
      try {
        localStorage.setItem(themeStorageKey, mode);
      } catch (err) {
        // Ignore storage failures; the theme still applies for this session.
      }
    };
    const toggleThemeMode = () => {
      applyThemeMode(state.themeMode === "light" ? "dark" : "light");
    };
    const normalizeMobileFocus = (value) => {
      const focus = String(value || "").trim().toLowerCase();
      return mobileFocuses.has(focus) ? focus : "runs";
    };
    const normalizeMobileRunView = (value) => {
      const view = String(value || "").trim().toLowerCase();
      return mobileRunViews.has(view) ? view : "list";
    };
    const readCurrentURL = () => new URL(window.location.href);
    const updateURLSearchParam = (name, value) => {
      if (!window.history || typeof window.history.replaceState !== "function") return;
      const url = readCurrentURL();
      if (value) {
        url.searchParams.set(name, value);
      } else {
        url.searchParams.delete(name);
      }
      window.history.replaceState({}, "", url.toString());
    };
    const currentUploadSelection = (folderInput, zipInput) => {
      const zipFiles = Array.from(zipInput?.files || []);
      if (zipFiles.length) return {files: zipFiles, source: "zip"};
      return {files: Array.from(folderInput?.files || []), source: "directory"};
    };
    const zipStem = (file) => String(file?.name || "").replace(/\\.zip$/i, "") || "uploaded-task";
    const ensureMobileFocusPanelsExpanded = (focus) => {
      const groups = {
        runs: [els.runsPanel],
        submit: [els.submitPanel],
        info: [els.overviewPanel],
      };
      (groups[focus] || []).forEach((panel) => {
        if (panel) panel.classList.remove("collapsed");
      });
    };
    const syncRunsWorkspaceMode = () => {
      if (!els.runsWorkspace) return;
      els.runsWorkspace.dataset.mobileRunView = normalizeMobileRunView(state.mobileRunView);
    };
    const setMobileRunView = (view) => {
      state.mobileRunView = normalizeMobileRunView(view);
      syncRunsWorkspaceMode();
      syncMobileFocusButtons();
    };
    const syncMobileFocusButtons = () => {
      [
        ["runs", els.mobileRunsButton],
        ["submit", els.mobileSubmitButton],
        ["info", els.mobileInfoButton],
      ].forEach(([focus, button]) => {
        if (!button) return;
        const active = state.mobileFocus === focus;
        button.classList.toggle("active", active);
        button.setAttribute("aria-pressed", String(active));
      });
      const bits = [];
      if (state.selectedTarget) bits.push(`Target ${state.selectedTarget}`);
      if (state.mobileFocus === "runs") {
        if (state.mobileMode && state.mobileRunView === "detail" && state.selectedRunId) {
          bits.push(`当前查看详情 ${state.selectedRunId}`);
        } else {
          bits.push("优先查看 run 列表、详情、审批和远程导入。");
        }
      } else if (state.mobileFocus === "submit") {
        bits.push("优先显示 Prepare & Submit，适合手机上快速提交。");
      } else {
        bits.push("查看 Overview、模板覆盖和队列建议。");
      }
      updateElementText(els.mobileFocusMeta, bits.join(" · "));
    };
    const applyMobileLayoutMode = () => {
      const mobileViewport = mobileViewportQuery ? mobileViewportQuery.matches : window.innerWidth <= 860;
      const mobile = state.forceMobileMode || mobileViewport;
      state.mobileMode = mobile;
      document.body.classList.toggle("mobile-focus-mode", mobile);
      document.body.dataset.mobileFocus = state.mobileFocus;
      if (!mobile) state.mobileRailOpen = false;
      if (mobile) ensureMobileFocusPanelsExpanded(state.mobileFocus);
      syncRunsWorkspaceMode();
      syncMobileFocusButtons();
      syncRailControls();
    };
    window.selectMobileFocus = (focus) => {
      state.mobileFocus = normalizeMobileFocus(focus);
      ensureVisibleMobileFocus();
      document.body.dataset.mobileFocus = state.mobileFocus;
      ensureMobileFocusPanelsExpanded(state.mobileFocus);
      if (state.mobileMode) setMobileRailOpen(false);
      syncRunsWorkspaceMode();
      syncMobileFocusButtons();
      updateURLSearchParam("tab", state.mobileFocus);
    };

    const initialURL = readCurrentURL();
    const initialPath = String(initialURL.pathname || "/").replace(/\\/+$/, "") || "/";
    state.forceMobileMode = Boolean(window.__AUTOSIMLAB_MOBILE_MODE) || initialURL.searchParams.get("mobile") === "1" || initialPath === "/mobile";
    state.mobileFocus = normalizeMobileFocus(initialURL.searchParams.get("tab"));

    const escapeHtml = (v) => String(v).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
    const encodeDataValue = (v) => encodeURIComponent(String(v ?? ""));
    const decodeDataValue = (v) => decodeURIComponent(String(v || ""));
    const excludedUploadDirNames = new Set(["__pycache__", ".pytest_cache"]);
    const excludedUploadFilePatterns = [
      /^slurm-.*$/i,
      /^core.*$/i,
      /^\\.DS_Store$/i,
      /^.*\\.out$/i,
      /^.*\\.err$/i,
    ];
    const findQueue = (resources, queueName) => (resources?.queues || []).find(q => q.name === queueName) || null;
    const findTaskProfile = (sub, profileName) => (sub?.task_profiles || []).find(p => p.name === profileName) || null;
    const currentTaskProfile = (payload) => {
      const sub = payload?.submission_context;
      const items = sub?.task_profiles || [];
      return findTaskProfile(sub, els.taskProfileSelect.value) || items[0] || null;
    };
    const queueDefaultPpn = (resources, queueName, fallback = "") => {
      const queue = findQueue(resources, queueName);
      if (queue && queue.max_node_cpus) return String(queue.max_node_cpus);
      return fallback ? String(fallback) : "";
    };
    const renderNameList = (names) => {
      const items = Array.isArray(names) ? names.filter(Boolean).map((item) => String(item)) : [];
      if (!items.length) return "-";
      if (items.length <= 10) return items.join(", ");
      return `${items.slice(0, 10).join(", ")}，...（另有 ${items.length - 10} 个）`;
    };
    const humanizeRecommendationReason = (reason) => {
      const text = String(reason || "").trim();
      if (!text) return "暂无建议";
      if (text === "No snapshot yet") return "尚未拿到快照";
      if (text === "No matching queues were detected") return "当前没有识别到匹配的队列";
      if (text === "All matching queues look busy; this queue currently has the shortest pending backlog") {
        return "匹配队列都比较忙，这个队列当前排队最短";
      }
      const availableNow = text.match(/^(\\d+) node group\\(s\\) available now \\(idle \\+ mixed\\)$/);
      if (availableNow) return `当前还有 ${availableNow[1]} 组节点可用（idle + mixed）`;
      return text;
    };
    const queueTypeLabel = (queue) => {
      if (queue?.supports_hybrid) return "CPU+GPU";
      if (queue?.supports_gpu) return "GPU";
      if (Number(queue?.cpu_only_nodes || 0) > 0) return "CPU";
      if (queue?.supports_cpu) return "CPU";
      return "未知";
    };
    const resourceBucketSpecs = (resources) => {
      const nodes = Array.isArray(resources?.nodes) ? resources.nodes : [];
      return [
        {label: "CPU", names: nodes.filter((node) => Number(node.cpus_total || 0) > 0 && Number(node.gpus_total || 0) === 0).map((node) => node.name)},
        {label: "GPU", names: nodes.filter((node) => Number(node.gpus_total || 0) > 0).map((node) => node.name)},
        {label: "Mixed", names: nodes.filter((node) => Boolean(node.mixed)).map((node) => node.name)},
      ];
    };
    const bucketCardHtml = (label, names) => `
      <div class="data-card">
        <div class="data-label">${escapeHtml(`${label} · ${names.length}`)}</div>
        <div class="bucket-body">${escapeHtml(renderNameList(names))}</div>
      </div>
    `;
    const recommendationCardHtml = (title, recommendation, tone) => `
      <article class="data-card rec-card" style="border-color:${tone}">
        <div class="data-label">${escapeHtml(title)}</div>
        <div class="rec-queue">${escapeHtml(recommendation?.queue || "-")}</div>
        <div class="data-caption">${escapeHtml(humanizeRecommendationReason(recommendation?.reason))}</div>
      </article>
    `;
    const queueJobsLabel = (queue) => `运行 ${Number(queue?.running_jobs || 0)} / 排队 ${Number(queue?.queued_jobs || 0)}`;
    const queueNodeLoadLabel = (queue) => (
      `${Number(queue?.total_nodes || 0)} total / ${Number(queue?.idle_nodes || 0)} idle / `
      + `${Number(queue?.mixed_nodes || 0)} mixed / ${Number(queue?.busy_nodes || 0)} busy`
    );
    const availableSubmissionModes = (payload) => {
      const modes = [{label: "现成脚本目录", value: "direct"}];
      if ((payload?.cp2k_task_catalog || []).length) {
        modes.unshift({label: "CP2K 任务规格", value: "cp2k-spec"});
      }
      if ((payload?.generated_templates || []).length) {
        return [
          ...modes,
          {label: "强制生成脚本", value: "generated"},
        ];
      }
      return modes;
    };

    async function sendSessionHeartbeat() {
      if (!sessionState.enabled) return;
      try {
        await fetch("/api/session/heartbeat", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: "{}",
          keepalive: true,
        });
        sessionState.disconnectSent = false;
      } catch (err) {
        // Browser close detection is best-effort; ignore transient heartbeat failures.
      }
    }

    function sendSessionDisconnect() {
      if (!sessionState.enabled || sessionState.disconnectSent) return;
      sessionState.disconnectSent = true;
      try {
        if (navigator.sendBeacon) {
          const payload = new Blob(["{}"], {type: "application/json"});
          navigator.sendBeacon("/api/session/disconnect", payload);
          return;
        }
      } catch (err) {
        // Fall through to fetch keepalive below.
      }
      fetch("/api/session/disconnect", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: "{}",
        keepalive: true,
      }).catch(() => {});
    }

    function startSessionHeartbeat() {
      if (!sessionState.enabled) return;
      sendSessionHeartbeat();
      if (sessionState.timer) clearInterval(sessionState.timer);
      sessionState.timer = setInterval(sendSessionHeartbeat, Math.max(sessionState.heartbeatMs, 1000));
    }

    function stopSessionHeartbeat() {
      if (sessionState.timer) clearInterval(sessionState.timer);
      sessionState.timer = null;
    }
    const displayRunStatus = (status) => {
      const labels = {
        awaiting_submit_approval: "Awaiting Approval",
        awaiting_retry_approval: "Awaiting Retry Approval",
        submit_failed: "Submit Failed",
        stalled: "Stalled",
        queued: "Queued",
        submitting: "Submitting",
        cancelling: "Cancelling",
        running: "Running",
        completed: "Completed",
        cancelled: "Cancelled",
        draft: "Draft",
      };
      return labels[status] || status || "-";
    };
    function retryReasonLabel(value) {
      const labels = {
        walltime_exhausted: "Walltime Exhausted",
        ionic_step_budget_exhausted: "Ionic Step Budget Exhausted",
        scheduler_preempted_or_node_failure: "Scheduler Preemption / Node Failure",
        submit_failed: "Submit Failed",
        benign_no_progress_stall: "No Meaningful Progress",
        electronic_divergence_or_trajectory_unstable: "Electronic Divergence / Unstable Trajectory",
        task_requires_rerun: "Task Requires Rerun",
        operator_requested_retry: "Operator Requested Retry",
        operator_cancelled: "Operator Cancelled",
        unknown: "Unknown",
      };
      return labels[value] || value || "-";
    }
    function retryActionLabel(value) {
      const labels = {
        resume_exact: "Exact Resume",
        resume_warm: "Warm Restart",
        rerun_fresh: "Fresh Rerun",
        stop_and_debug: "Stop & Debug",
      };
      return labels[value] || value || "-";
    }
    function finalSyncStateLabel(value) {
      const labels = {
        not_started: "Not Started",
        pending: "Finalizing Outputs",
        running: "Finalizing Outputs",
        succeeded: "Frozen Final Results",
        failed: "Final Sync Failed",
        legacy_unverified: "Legacy Unverified",
      };
      return labels[value] || value || "-";
    }
    function stitchCapabilityLabel(value) {
      const labels = {
        strict_stitch: "Strict Stitch",
        warm_stitch: "Warm Stitch (Non-Strict)",
        no_stitch: "No Stitch",
      };
      return labels[value] || value || "-";
    }
    function completenessCapabilityLabel(value) {
      const labels = {
        complete: "Complete",
        partial: "Partial",
        unavailable: "Unavailable",
      };
      return labels[value] || value || "-";
    }
    const runPriority = (status) => {
      if (status === "running") return 0;
      if (status === "queued") return 1;
      if (status === "cancelling") return 2;
      if (status === "submitting") return 2;
      if (status === "awaiting_submit_approval" || status === "awaiting_retry_approval") return 3;
      if (status === "stalled") return 4;
      if (status === "submit_failed") return 5;
      if (status === "completed") return 6;
      if (status === "cancelled") return 7;
      return 99;
    };
    const statusPillClass = (status) => {
      if (status === "running" || status === "completed") return "ok";
      if (status === "queued" || status === "submitting" || status === "awaiting_submit_approval" || status === "awaiting_retry_approval") return "warn";
      if (status === "cancelling") return "warn";
      if (status === "stalled" || status === "submit_failed" || status === "cancelled") return "danger";
      return "";
    };
    function pickRepresentativeRun(current, candidate) {
      if (!current) return candidate;
      const currentPriority = runPriority(current.status);
      const candidatePriority = runPriority(candidate.status);
      if (candidatePriority < currentPriority) return candidate;
      if (candidatePriority > currentPriority) return current;
      const currentStamp = String(current.updated_at || current.created_at || "");
      const candidateStamp = String(candidate.updated_at || candidate.created_at || "");
      return candidateStamp > currentStamp ? candidate : current;
    }
    function updateProjectNameSuggestions(runs) {
      const names = Array.from(new Set(
        (runs || [])
          .map(run => String(run.project_name || run.task_group_label || "").trim())
          .filter(Boolean)
      )).sort((left, right) => left.localeCompare(right));
      state.projectNameSuggestions = names;
      const html = names.map(name => `<option value="${escapeHtml(name)}"></option>`).join("");
      updateElementHTML(els.projectNameSuggestions, html);
    }
    function detectBatchSubdirectoryUpload(files) {
      const topDirectories = new Set();
      for (const name of uploadedRelativeNames(files)) {
        const parts = String(name).split('/').filter(Boolean);
        if (!parts.length) continue;
        if (parts.slice(0, -1).some(part => excludedUploadDirNames.has(part))) continue;
        const leaf = parts[parts.length - 1] || "";
        if (excludedUploadFilePatterns.some(pattern => pattern.test(leaf))) continue;
        if (parts.length <= 1) {
          continue;
        }
        topDirectories.add(parts[0]);
      }
      return {
        enabled: topDirectories.size > 1,
        subdirectories: Array.from(topDirectories).sort((left, right) => left.localeCompare(right)),
      };
    }
    function groupRunsByProject(runs, selectedTarget) {
      const groups = new Map();
      for (const run of runs || []) {
        const key = run.project_id || run.task_group_id || `${run.target}::${run.software}::${run.run_id}`;
        const current = groups.get(key) || {
          group_id: key,
          representative: null,
          runs: [],
          latest_stamp: "",
        };
        current.runs.push(run);
        current.representative = pickRepresentativeRun(current.representative, run);
        current.latest_stamp = [current.latest_stamp, String(run.updated_at || run.created_at || "")]
          .sort((left, right) => right.localeCompare(left))[0];
        groups.set(key, current);
      }
      return Array.from(groups.values())
        .map(group => {
          const representative = group.representative || group.runs[0];
          const attempts = [...group.runs].sort((left, right) => String(right.created_at || "").localeCompare(String(left.created_at || "")));
          const targets = Array.from(new Set(attempts.map(item => item.target).filter(Boolean)))
            .sort((left, right) => String(left).localeCompare(String(right)));
          return {
            group_id: group.group_id,
            representative,
            runs: attempts,
            latest_stamp: group.latest_stamp,
            project_name: representative.project_name || representative.task_group_label || representative.job_name || representative.run_id,
            project_source: representative.project_source || representative.task_group_source || representative.input_dir || "-",
            software: representative.software,
            targets,
            status: representative.status,
            attempt_count: attempts.length,
            is_imported: attempts.some(item => Boolean(item.is_imported)),
            contains_selected_target: !selectedTarget || attempts.some(item => item.target === selectedTarget),
          };
        })
        .filter(group => group.contains_selected_target)
        .sort((left, right) => String(right.latest_stamp || "").localeCompare(String(left.latest_stamp || "")));
    }
    function findRun(runId) {
      return (state.runs || []).find(run => run.run_id === runId) || null;
    }
    function findRunGroup(groupId) {
      return (state.runGroups || []).find(group => group.group_id === groupId) || null;
    }
    function findRunGroupByRunId(runId) {
      return (state.runGroups || []).find(group => group.runs.some(run => run.run_id === runId)) || null;
    }
    function isRunDetailSectionOpen(sectionId, defaultOpen = false) {
      if (Object.prototype.hasOwnProperty.call(state.runDetailSections, sectionId)) {
        return Boolean(state.runDetailSections[sectionId]);
      }
      return defaultOpen;
    }
    function setRunDetailSectionOpen(sectionId, open) {
      state.runDetailSections[sectionId] = Boolean(open);
    }

    function getRunDetailTab(defaultTab, availableTabs) {
      const available = new Set((availableTabs || []).map(item => item.id));
      if (state.runDetailTab && available.has(state.runDetailTab)) return state.runDetailTab;
      return available.has(defaultTab) ? defaultTab : ((availableTabs || [])[0]?.id || null);
    }

    function setRunDetailTab(tabId) {
      state.runDetailTab = tabId || null;
    }

    function getRunElectronicTab(defaultTab, availableTabs) {
      const available = new Set((availableTabs || []).map(item => item.id));
      if (state.runElectronicTab && available.has(state.runElectronicTab)) return state.runElectronicTab;
      return available.has(defaultTab) ? defaultTab : ((availableTabs || [])[0]?.id || null);
    }

    function setRunElectronicTab(tabId) {
      state.runElectronicTab = tabId || null;
    }

    function getRunDiagnosticsTab(defaultTab, availableTabs) {
      const available = new Set((availableTabs || []).map(item => item.id));
      if (state.runDiagnosticsTab && available.has(state.runDiagnosticsTab)) return state.runDiagnosticsTab;
      return available.has(defaultTab) ? defaultTab : ((availableTabs || [])[0]?.id || null);
    }

    function setRunDiagnosticsTab(tabId) {
      state.runDiagnosticsTab = tabId || null;
    }
    function renderRunDetailEmpty(message) {
      updateElementHTML(
        els.runDetail,
        `
          <div class="run-detail-empty">
            <div class="run-summary-kicker">Run Detail</div>
            <div style="font-size: 20px; font-weight: 700; color: var(--text-main);">等待查看详情</div>
            <div>${escapeHtml(message)}</div>
          </div>
        `,
      );
    }
    function renderRunLocalDataMeta() {
      if (els.runLocalDataOpenButton) {
        els.runLocalDataOpenButton.disabled = !state.localRunsDataDir;
      }
    }
    function availableImportWorkflows(payload) {
      return (payload?.generated_templates || []).filter(item => String(item.software || "").toLowerCase() === "cp2k");
    }
    function renderRunImportControls(payload) {
      const workflows = availableImportWorkflows(payload);
      const options = workflows.map(item => ({label: String(item.software || "").toUpperCase(), value: item.software}));
      const enabled = Boolean(state.selectedTarget && options.length);
      els.runImportTarget.value = state.selectedTarget || "";
      syncSelectOptions(els.runImportSoftware, options, "cp2k");
      if (!els.runImportTaskProfile.value || els.runImportTaskProfile.value === "cp2k") {
        els.runImportTaskProfile.value = els.runImportSoftware.value || (options[0]?.value || "");
      }
      if (!els.runImportAccount.value) els.runImportAccount.value = "default";
      [
        els.runImportToggleButton,
        els.runImportSoftware,
        els.runImportJobId,
        els.runImportRemoteDir,
        els.runImportTaskProfile,
        els.runImportInputFile,
        els.runImportJobName,
        els.runImportQueue,
        els.runImportPpn,
        els.runImportWalltime,
        els.runImportAccount,
        els.runImportSubmitButton,
      ].forEach(el => {
        if (el) el.disabled = !enabled;
      });
      if (!enabled) {
        els.runImportForm.classList.add("hidden");
        updateElementText(els.runImportToggleButton, "Import Remote Run");
      } else if (els.runImportToggleButton.textContent.trim() === "") {
        updateElementText(els.runImportToggleButton, "Import Remote Run");
      }
    }
    function renderTrendChart(points, {title, color, unit, xLabel = "step", digits = 3}) {
      if (!points || points.length < 2) {
        return `<div class="muted">No ${escapeHtml(title)} data yet.</div>`;
      }
      const width = 560;
      const height = 220;
      const padL = 52;
      const padR = 18;
      const padT = 24;
      const padB = 34;
      const xs = points.map(p => Number(p.step_index));
      const ys = points.map(p => Number(p.value));
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);
      const spanX = (maxX - minX) || 1;
      const spanY = (maxY - minY) || 1;
      const chartW = width - padL - padR;
      const chartH = height - padT - padB;
      const polyline = points.map(p => {
        const x = padL + ((Number(p.step_index) - minX) / spanX) * chartW;
        const y = padT + chartH - ((Number(p.value) - minY) / spanY) * chartH;
        return `${x.toFixed(2)},${y.toFixed(2)}`;
      }).join(" ");
      return `
        <div style="margin-top:10px">
          <div class="muted" style="font-size:12px; margin-bottom:6px">${escapeHtml(title)} (${escapeHtml(unit)})</div>
          <svg viewBox="0 0 ${width} ${height}" style="width:100%; max-width:560px; height:auto; border-radius:10px; background:var(--chart-bg); border:0.5px solid var(--chart-border)">
            <line x1="${padL}" y1="${padT + chartH}" x2="${padL + chartW}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
            <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
            <polyline fill="none" stroke="${escapeHtml(color)}" stroke-width="2.5" points="${polyline}"/>
            <text x="${padL}" y="${height - 10}" fill="var(--chart-label)" font-size="11">${escapeHtml(xLabel)} ${escapeHtml(String(minX))}</text>
            <text x="${padL + chartW - 72}" y="${height - 10}" fill="var(--chart-label)" font-size="11">${escapeHtml(xLabel)} ${escapeHtml(String(maxX))}</text>
            <text x="8" y="${padT + 8}" fill="var(--chart-label)" font-size="11">${escapeHtml(String(maxY.toFixed(digits)))}</text>
            <text x="8" y="${padT + chartH}" fill="var(--chart-label)" font-size="11">${escapeHtml(String(minY.toFixed(digits)))}</text>
          </svg>
        </div>
      `;
    }

    function formatScientific(value, digits = 2) {
      if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) return "-";
      return Number(value).toExponential(digits).replace("e", "E");
    }

    function buildFallbackOptimizationStep(ionicProgress) {
      const checks = Array.isArray(ionicProgress?.convergence_checks) ? ionicProgress.convergence_checks : [];
      const convergence = {};
      checks.forEach((item) => {
        const key = String(item?.metric_id || "").trim();
        if (!key) return;
        convergence[key] = {
          value: item?.value ?? null,
          limit: item?.limit ?? null,
          converged: item?.converged ?? null,
        };
      });
      if (ionicProgress?.pressure_check) {
        convergence.pressure = {
          value: ionicProgress.pressure_check.value ?? null,
          limit: ionicProgress.pressure_check.limit ?? null,
          converged: ionicProgress.pressure_check.converged ?? null,
        };
      }
      if (!Object.keys(convergence).length && !hasDisplayValue(ionicProgress?.current_step)) return null;
      return {
        step_number: ionicProgress?.current_step ?? null,
        opt_method: ionicProgress?.opt_method ?? null,
        total_energy: ionicProgress?.energy_current_au ?? null,
        energy_change: ionicProgress?.latest_energy_change_au ?? null,
        energy_decrease: ionicProgress?.energy_decrease ?? null,
        used_time: ionicProgress?.used_time_seconds ?? null,
        convergence,
        all_converged: ionicProgress?.all_converged ?? null,
        lattice_a: ionicProgress?.lattice_a ?? null,
        lattice_b: ionicProgress?.lattice_b ?? null,
        lattice_c: ionicProgress?.lattice_c ?? null,
        lattice_alpha: ionicProgress?.lattice_alpha ?? null,
        lattice_beta: ionicProgress?.lattice_beta ?? null,
        lattice_gamma: ionicProgress?.lattice_gamma ?? null,
        volume: ionicProgress?.volume_current ?? null,
      };
    }

    function getOptimizationSteps(curves, ionicProgress) {
      const steps = Array.isArray(curves?.opt_steps) ? curves.opt_steps.filter((item) => hasDisplayValue(item?.step_number)) : [];
      if (steps.length) return steps;
      const fallback = buildFallbackOptimizationStep(ionicProgress);
      return fallback ? [fallback] : [];
    }

    function getOptimizationChecks(step, ionicProgress = {}) {
      const convergence = step?.convergence && typeof step.convergence === "object" ? step.convergence : {};
      const checks = [
        {metric_id: "max_step", label: "Maximum step size", unit: "bohr", payload: convergence.max_step},
        {metric_id: "rms_step", label: "RMS step size", unit: "bohr", payload: convergence.rms_step},
        {metric_id: "max_grad", label: "Maximum gradient", unit: "Ha/Bohr", payload: convergence.max_grad},
        {metric_id: "rms_grad", label: "RMS gradient", unit: "Ha/Bohr", payload: convergence.rms_grad},
      ].map((item) => ({
        metric_id: item.metric_id,
        label: item.label,
        unit: item.unit,
        value: item.payload?.value ?? null,
        limit: item.payload?.limit ?? null,
        converged: item.payload?.converged ?? null,
      })).filter((item) => hasDisplayValue(item.value) || hasDisplayValue(item.limit) || item.converged === true || item.converged === false);
      if (convergence.pressure || ionicProgress?.pressure_check) {
        const payload = convergence.pressure || ionicProgress.pressure_check;
        checks.push({
          metric_id: "pressure",
          label: "Pressure deviation",
          unit: payload?.unit || "GPa",
          value: payload?.value ?? null,
          limit: payload?.limit ?? null,
          converged: payload?.converged ?? null,
        });
      }
      return checks;
    }

    function analyzeOptimizationSteps(optSteps) {
      const baseMetricIds = ["max_step", "rms_step", "max_grad", "rms_grad"];
      const reboundStepsByMetric = {};
      const stalledMetrics = new Set();
      const energyIncreaseSteps = new Set();
      baseMetricIds.forEach((metricId) => {
        reboundStepsByMetric[metricId] = [];
        const series = optSteps
          .map((step) => ({stepNumber: Number(step?.step_number), value: Number(step?.convergence?.[metricId]?.value)}))
          .filter((item) => Number.isFinite(item.stepNumber) && Number.isFinite(item.value) && item.value > 0);
        for (let index = 1; index < series.length; index += 1) {
          if (series[index].value > series[index - 1].value) reboundStepsByMetric[metricId].push(series[index].stepNumber);
        }
        const tail = series.slice(-10);
        if (tail.length >= 10) {
          let stalled = true;
          for (let index = 1; index < tail.length; index += 1) {
            const prev = tail[index - 1].value;
            const curr = tail[index].value;
            if (!(prev > 0) || Math.abs(curr - prev) / prev >= 0.01) {
              stalled = false;
              break;
            }
          }
          if (stalled) stalledMetrics.add(metricId);
        }
      });
      optSteps.forEach((step) => {
        if (step?.energy_decrease === false || Number(step?.energy_change) > 0) {
          energyIncreaseSteps.add(Number(step?.step_number));
        }
      });
      const bottleneckMetrics = new Set();
      const tail = optSteps.slice(-5);
      if (tail.length >= 5) {
        const unresolved = tail.map((step) => baseMetricIds.filter((metricId) => step?.convergence?.[metricId]?.converged === false));
        const unique = new Set(unresolved.map((items) => (items.length === 1 ? items[0] : "")));
        if (unique.size === 1) {
          const onlyMetric = Array.from(unique)[0];
          if (onlyMetric) bottleneckMetrics.add(onlyMetric);
        }
      }
      const latest = optSteps[optSteps.length - 1] || {};
      return {
        reboundStepsByMetric,
        stalledMetrics,
        bottleneckMetrics,
        energyIncreaseSteps,
        tooManySteps: Number(latest?.step_number) > 100 && latest?.all_converged === false,
      };
    }

    function renderOptimizationHowToRead(ionicProgress, curves, cellOptTask) {
      const optSteps = getOptimizationSteps(curves, ionicProgress);
      const latest = optSteps[optSteps.length - 1];
      if (!latest) return "";
      const checks = getOptimizationChecks(latest, ionicProgress);
      if (!checks.length) return "";
      const baseChecks = checks.filter((item) => item.metric_id !== "pressure");
      const yesCount = baseChecks.filter((item) => item.converged === true).length;
      const totalCount = baseChecks.length;
      const unresolved = baseChecks.filter((item) => item.converged === false).map((item) => item.label);
      const analysis = analyzeOptimizationSteps(optSteps);
      const bottleneck = Array.from(analysis.bottleneckMetrics).map((metricId) => {
        const item = baseChecks.find((check) => check.metric_id === metricId);
        return item?.label || metricId;
      }).filter(Boolean);
      const formula = `${yesCount} / ${totalCount} convergence metrics are currently YES${cellOptTask && checks.find((item) => item.metric_id === "pressure") ? ` · pressure ${checks.find((item) => item.metric_id === "pressure")?.converged === true ? "YES" : "NO"}` : ""}`;
      const explanation = cellOptTask
        ? "GEO_OPT / CELL_OPT 要同时看 Maximum/RMS step size 和 Maximum/RMS gradient；CELL_OPT 还要额外看 pressure deviation。实线是当前值，虚线是 limit，降到虚线以下才算达标。"
        : "GEO_OPT 要同时看 Maximum/RMS step size 和 Maximum/RMS gradient。实线是当前值，虚线是 limit，降到虚线以下才算达标。";
      let conclusion = "当前还在收敛过程中。";
      if (latest?.all_converged === true) conclusion = "最新一步的收敛指标已经全部达标，可以把它视为已收敛。";
      else if (bottleneck.length) conclusion = `当前最明显的瓶颈指标是 ${bottleneck.join(", ")}。`;
      else if (unresolved.length) conclusion = `当前还没过线的指标主要是 ${unresolved.join(", ")}。`;
      return renderDiagnosticInterpretation("How To Read", formula, explanation, conclusion);
    }

    function getOptimizationStatusDisplay(ionicProgress, curves) {
      const optSteps = getOptimizationSteps(curves, ionicProgress);
      const latest = optSteps[optSteps.length - 1];
      const checks = latest ? getOptimizationChecks(latest, ionicProgress) : [];
      const allConverged = Boolean(latest && (latest?.all_converged === true || (checks.length && checks.every((item) => item.converged === true))));
      const maxIterReached = Boolean(
        ionicProgress?.max_iter_reached
        || (latest && Number(ionicProgress?.target_steps) > 0 && Number(latest?.step_number) >= Number(ionicProgress?.target_steps) && allConverged === false)
      );
      const status = allConverged
        ? {
            text: "✓ 优化已收敛",
            tone: "success",
            color: "var(--success)",
            bg: "var(--success-soft)",
          }
        : (maxIterReached
          ? {
              text: "✗ 优化未收敛",
              tone: "danger",
              color: "var(--danger)",
              bg: "var(--danger-soft)",
            }
          : {
              text: "继续优化",
              tone: "watch",
              color: "var(--warning)",
              bg: "var(--warning-soft)",
            });
      return {latest, checks, allConverged, maxIterReached, status};
    }

    function renderOptimizationStatusSummary(ionicProgress, curves) {
      const info = getOptimizationStatusDisplay(ionicProgress, curves);
      if (!info.latest) return "";
      return `
        <div class="run-status-banner" style="margin-bottom:12px; padding:10px 12px; border-radius:10px; background:${info.status.bg}; color:${info.status.color}; border:1px solid var(--surface-border); font-weight:700;">
          ${escapeHtml(info.status.text)}
        </div>
      `;
    }

    function renderOptimizationStatusCard(ionicProgress, curves) {
      const info = getOptimizationStatusDisplay(ionicProgress, curves);
      const latest = info.latest;
      if (!latest) return `<div class="muted">No optimization convergence block parsed yet.</div>`;
      const checks = info.checks;
      if (!checks.length) return `<div class="muted">No optimization convergence block parsed yet.</div>`;
      const optSteps = getOptimizationSteps(curves, ionicProgress);
      const analysis = analyzeOptimizationSteps(optSteps);
      const rows = checks.map((item) => {
        const valueGood = Number.isFinite(Number(item.value)) && Number.isFinite(Number(item.limit)) ? Number(item.value) <= Number(item.limit) : null;
        const valueColor = valueGood === true ? "var(--success)" : (valueGood === false ? "var(--danger)" : "var(--text-main)");
        const statusColor = item.converged === true ? "var(--success)" : (item.converged === false ? "var(--danger)" : "var(--text-main)");
        const tags = [];
        if (analysis.bottleneckMetrics.has(item.metric_id)) tags.push(`<span style="padding:2px 8px; border-radius:999px; background:var(--warning-soft); color:var(--warning); font-size:11px;">bottleneck</span>`);
        if (analysis.stalledMetrics.has(item.metric_id)) tags.push(`<span style="padding:2px 8px; border-radius:999px; background:var(--stall-soft); color:var(--stall-text); font-size:11px;">stall</span>`);
        return `
          <div style="display:grid; grid-template-columns:minmax(0,1.8fr) minmax(120px,0.8fr) minmax(120px,0.8fr) 70px; gap:10px; align-items:center; font-family:var(--font-mono); font-size:12px; padding:8px 0; border-top:1px solid var(--surface-border);">
            <div style="display:flex; align-items:center; gap:8px; min-width:0;">
              <span>${escapeHtml(item.label)}</span>
              ${tags.join("")}
            </div>
            <div style="color:${valueColor};">${escapeHtml(formatNumeric(item.value, 10))}</div>
            <div class="muted">limit ${escapeHtml(formatNumeric(item.limit, 10))}</div>
            <div style="color:${statusColor}; font-weight:700;">${escapeHtml(item.converged === true ? "YES" : (item.converged === false ? "NO" : "-"))}</div>
          </div>
        `;
      }).join("");
      const pressureRow = checks.find((item) => item.metric_id === "pressure");
      const tooManySteps = analysis.tooManySteps
        ? `<div style="margin-top:10px; color:var(--warning); font-size:12px;">优化步数已经超过 100，而且还没有全部达标。</div>`
        : "";
      const header = `Step ${escapeHtml(String(latest?.step_number ?? "-"))} | ${escapeHtml(String(latest?.opt_method || "-"))} | Energy: ${escapeHtml(formatNumeric(latest?.total_energy, 6))} Ha | dE: ${escapeHtml(formatScientific(latest?.energy_change, 2))} Ha`;
      const usedTime = hasDisplayValue(latest?.used_time) ? `<div class="muted" style="font-size:12px; margin-top:6px;">Used time: ${escapeHtml(formatSeconds(latest.used_time))}</div>` : "";
      const energyNote = latest?.energy_decrease === false
        ? `<div style="margin-top:8px; color:var(--danger); font-size:12px;">最新一步 Decrease in energy = NO。</div>`
        : "";
      return `
        <div class="run-key-item" style="gap:10px;">
          <div class="run-key-value" style="font-family:var(--font-mono); font-size:13px;">${escapeHtml(header)}</div>
          ${usedTime}
          <div style="display:grid; gap:0;">${rows}</div>
          ${energyNote}
          ${pressureRow ? "" : ""}
          ${tooManySteps}
        </div>
      `;
    }

    function renderOptimizationConvergenceChart(curves, ionicProgress) {
      const optSteps = getOptimizationSteps(curves, ionicProgress);
      const metricDefs = [
        {metricId: "max_step", label: "Maximum step size", color: "#f97316"},
        {metricId: "rms_step", label: "RMS step size", color: "#fb7185"},
        {metricId: "max_grad", label: "Maximum gradient", color: "#38bdf8"},
        {metricId: "rms_grad", label: "RMS gradient", color: "#22c55e"},
      ];
      const series = metricDefs.map((def) => {
        const points = optSteps
          .map((step) => ({
            stepNumber: Number(step?.step_number),
            value: Number(step?.convergence?.[def.metricId]?.value),
          }))
          .filter((item) => Number.isFinite(item.stepNumber) && Number.isFinite(item.value) && item.value > 0);
        const limit = [...optSteps].reverse().map((step) => Number(step?.convergence?.[def.metricId]?.limit)).find((value) => Number.isFinite(value) && value > 0);
        return {...def, points, limit};
      }).filter((item) => item.points.length >= 2 && Number.isFinite(item.limit));
      if (!series.length) return `<div class="muted">No convergence history parsed yet.</div>`;
      const analysis = analyzeOptimizationSteps(optSteps);
      const width = 640;
      const height = 260;
      const padL = 58;
      const padR = 18;
      const padT = 26;
      const padB = 40;
      const chartW = width - padL - padR;
      const chartH = height - padT - padB;
      const xValues = series.flatMap((item) => item.points.map((point) => point.stepNumber));
      const yValues = series.flatMap((item) => item.points.map((point) => point.value)).concat(series.map((item) => item.limit));
      const positiveY = yValues.filter((value) => Number.isFinite(value) && value > 0);
      const minX = Math.min(...xValues);
      const maxX = Math.max(...xValues);
      const minY = Math.min(...positiveY);
      const maxY = Math.max(...positiveY);
      const spanX = (maxX - minX) || 1;
      const logMin = Math.log10(minY);
      const logMax = Math.log10(maxY);
      const logSpan = (logMax - logMin) || 1;
      const xFor = (stepNumber) => padL + ((stepNumber - minX) / spanX) * chartW;
      const yFor = (value) => padT + chartH - ((Math.log10(value) - logMin) / logSpan) * chartH;
      const polylines = series.map((item) => {
        const polyline = item.points.map((point) => `${xFor(point.stepNumber).toFixed(2)},${yFor(point.value).toFixed(2)}`).join(" ");
        const limitY = yFor(item.limit);
        const rebounds = (analysis.reboundStepsByMetric[item.metricId] || [])
          .map((stepNumber) => item.points.find((point) => point.stepNumber === stepNumber))
          .filter(Boolean)
          .map((point) => `<circle cx="${xFor(point.stepNumber).toFixed(2)}" cy="${yFor(point.value).toFixed(2)}" r="3.5" fill="var(--danger)"/>`)
          .join("");
        return `
          <line x1="${padL}" y1="${limitY.toFixed(2)}" x2="${(padL + chartW).toFixed(2)}" y2="${limitY.toFixed(2)}" stroke="${item.color}" stroke-width="1.4" stroke-dasharray="6 5" opacity="0.55"/>
          <polyline fill="none" stroke="${item.color}" stroke-width="2.5" points="${polyline}"/>
          ${rebounds}
        `;
      }).join("");
      const legend = series.map((item) => `
        <div style="display:flex; align-items:center; gap:8px; font-size:12px; color:var(--text-muted);">
          <span style="width:16px; height:2px; background:${item.color}; display:inline-block;"></span>
          <span>${escapeHtml(item.label)}</span>
          <span class="muted">limit ${escapeHtml(formatScientific(item.limit, 2))}</span>
        </div>
      `).join("");
      return `
        <div style="margin-top:12px;">
          <div class="muted" style="font-size:12px; margin-bottom:6px;">Convergence history (log scale)</div>
          <div style="display:flex; gap:16px; align-items:flex-start; flex-wrap:wrap;">
            <svg viewBox="0 0 ${width} ${height}" style="flex:1 1 0%; min-width:300px; max-width:640px; height:auto; border-radius:10px; background:var(--chart-bg); border:0.5px solid var(--chart-border)">
              <line x1="${padL}" y1="${padT + chartH}" x2="${padL + chartW}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
              <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
              ${polylines}
              <text x="${padL}" y="${height - 12}" fill="var(--chart-label)" font-size="11">step ${escapeHtml(String(minX))}</text>
              <text x="${padL + chartW - 72}" y="${height - 12}" fill="var(--chart-label)" font-size="11">step ${escapeHtml(String(maxX))}</text>
              <text x="8" y="${padT + 8}" fill="var(--chart-label)" font-size="11">${escapeHtml(formatScientific(maxY, 1))}</text>
              <text x="8" y="${padT + chartH}" fill="var(--chart-label)" font-size="11">${escapeHtml(formatScientific(minY, 1))}</text>
            </svg>
            <div style="display:grid; gap:6px; padding-top:10px;">${legend}</div>
          </div>
        </div>
      `;
    }

    function renderOptimizationEnergyChart(curves, ionicProgress) {
      const optSteps = getOptimizationSteps(curves, ionicProgress).filter((step) => Number.isFinite(Number(step?.step_number)) && Number.isFinite(Number(step?.total_energy)));
      if (optSteps.length < 2) return `<div class="muted">No optimization energy trend parsed yet.</div>`;
      const analysis = analyzeOptimizationSteps(optSteps);
      const width = 640;
      const height = 240;
      const padL = 58;
      const padR = 18;
      const padT = 26;
      const padB = 40;
      const chartW = width - padL - padR;
      const chartH = height - padT - padB;
      const xs = optSteps.map((item) => Number(item.step_number));
      const ys = optSteps.map((item) => Number(item.total_energy));
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);
      const spanX = (maxX - minX) || 1;
      const spanY = (maxY - minY) || 1;
      const xFor = (stepNumber) => padL + ((stepNumber - minX) / spanX) * chartW;
      const yFor = (value) => padT + chartH - ((value - minY) / spanY) * chartH;
      const polyline = optSteps.map((step) => `${xFor(Number(step.step_number)).toFixed(2)},${yFor(Number(step.total_energy)).toFixed(2)}`).join(" ");
      const highlighted = optSteps
        .filter((step) => analysis.energyIncreaseSteps.has(Number(step.step_number)))
        .map((step) => `<circle cx="${xFor(Number(step.step_number)).toFixed(2)}" cy="${yFor(Number(step.total_energy)).toFixed(2)}" r="3.5" fill="var(--danger)"/>`)
        .join("");
      return `
        <div style="margin-top:12px;">
          <div class="muted" style="font-size:12px; margin-bottom:6px;">Energy vs optimization step</div>
          <svg viewBox="0 0 ${width} ${height}" style="width:100%; max-width:640px; height:auto; border-radius:10px; background:var(--chart-bg); border:0.5px solid var(--chart-border)">
            <line x1="${padL}" y1="${padT + chartH}" x2="${padL + chartW}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
            <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
            <polyline fill="none" stroke="#38bdf8" stroke-width="2.5" points="${polyline}"/>
            ${highlighted}
            <text x="${padL}" y="${height - 12}" fill="var(--chart-label)" font-size="11">step ${escapeHtml(String(minX))}</text>
            <text x="${padL + chartW - 72}" y="${height - 12}" fill="var(--chart-label)" font-size="11">step ${escapeHtml(String(maxX))}</text>
            <text x="8" y="${padT + 8}" fill="var(--chart-label)" font-size="11">${escapeHtml(formatNumeric(maxY, 6))}</text>
            <text x="8" y="${padT + chartH}" fill="var(--chart-label)" font-size="11">${escapeHtml(formatNumeric(minY, 6))}</text>
          </svg>
          <div class="muted" style="font-size:12px; margin-top:8px;">Red points mark steps where Decrease in energy = NO or the reported dE is positive.</div>
        </div>
      `;
    }

    function renderCellOptLatticeChart(curves, ionicProgress) {
      const optSteps = getOptimizationSteps(curves, ionicProgress).filter((step) => Number.isFinite(Number(step?.step_number)));
      const leftSeries = [
        {label: "a", color: "#38bdf8", points: optSteps.filter((step) => Number.isFinite(Number(step?.lattice_a))).map((step) => ({stepNumber: Number(step.step_number), value: Number(step.lattice_a)}))},
        {label: "b", color: "#22c55e", points: optSteps.filter((step) => Number.isFinite(Number(step?.lattice_b))).map((step) => ({stepNumber: Number(step.step_number), value: Number(step.lattice_b)}))},
        {label: "c", color: "#f97316", points: optSteps.filter((step) => Number.isFinite(Number(step?.lattice_c))).map((step) => ({stepNumber: Number(step.step_number), value: Number(step.lattice_c)}))},
      ].filter((item) => item.points.length >= 2);
      const volumeSeries = optSteps.filter((step) => Number.isFinite(Number(step?.volume))).map((step) => ({stepNumber: Number(step.step_number), value: Number(step.volume)}));
      if (!leftSeries.length && volumeSeries.length < 2) return "";
      const width = 640;
      const height = 240;
      const padL = 58;
      const padR = 46;
      const padT = 26;
      const padB = 40;
      const chartW = width - padL - padR;
      const chartH = height - padT - padB;
      const xValues = optSteps.map((item) => Number(item.step_number));
      const minX = Math.min(...xValues);
      const maxX = Math.max(...xValues);
      const spanX = (maxX - minX) || 1;
      const leftValues = leftSeries.flatMap((item) => item.points.map((point) => point.value));
      const rightValues = volumeSeries.map((point) => point.value);
      const minLeft = leftValues.length ? Math.min(...leftValues) : 0;
      const maxLeft = leftValues.length ? Math.max(...leftValues) : 1;
      const minRight = rightValues.length ? Math.min(...rightValues) : 0;
      const maxRight = rightValues.length ? Math.max(...rightValues) : 1;
      const spanLeft = (maxLeft - minLeft) || 1;
      const spanRight = (maxRight - minRight) || 1;
      const xFor = (stepNumber) => padL + ((stepNumber - minX) / spanX) * chartW;
      const yLeftFor = (value) => padT + chartH - ((value - minLeft) / spanLeft) * chartH;
      const yRightFor = (value) => padT + chartH - ((value - minRight) / spanRight) * chartH;
      const leftPolylines = leftSeries.map((item) => {
        const polyline = item.points.map((point) => `${xFor(point.stepNumber).toFixed(2)},${yLeftFor(point.value).toFixed(2)}`).join(" ");
        return `<polyline fill="none" stroke="${item.color}" stroke-width="2.5" points="${polyline}"/>`;
      }).join("");
      const volumePolyline = volumeSeries.length >= 2
        ? `<polyline fill="none" stroke="#eab308" stroke-width="2.5" points="${volumeSeries.map((point) => `${xFor(point.stepNumber).toFixed(2)},${yRightFor(point.value).toFixed(2)}`).join(" ")}"/>`
        : "";
      const legend = leftSeries.map((item) => `
        <div style="display:flex; align-items:center; gap:8px; font-size:12px; color:var(--text-muted);">
          <span style="width:16px; height:2px; background:${item.color}; display:inline-block;"></span>
          <span>${escapeHtml(item.label)} (A)</span>
        </div>
      `).join("") + (volumeSeries.length >= 2 ? `
        <div style="display:flex; align-items:center; gap:8px; font-size:12px; color:var(--text-muted);">
          <span style="width:16px; height:2px; background:#eab308; display:inline-block;"></span>
          <span>Volume (A^3)</span>
        </div>
      ` : "");
      return `
        <div style="margin-top:12px;">
          <div class="muted" style="font-size:12px; margin-bottom:6px;">Cell parameters vs optimization step</div>
          <div style="display:flex; gap:16px; align-items:flex-start; flex-wrap:wrap;">
            <svg viewBox="0 0 ${width} ${height}" style="flex:1 1 0%; min-width:300px; max-width:640px; height:auto; border-radius:10px; background:var(--chart-bg); border:0.5px solid var(--chart-border)">
              <line x1="${padL}" y1="${padT + chartH}" x2="${padL + chartW}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
              <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
              <line x1="${padL + chartW}" y1="${padT}" x2="${padL + chartW}" y2="${padT + chartH}" stroke="var(--chart-axis)" stroke-width="1.5"/>
              ${leftPolylines}
              ${volumePolyline}
              <text x="${padL}" y="${height - 12}" fill="var(--chart-label)" font-size="11">step ${escapeHtml(String(minX))}</text>
              <text x="${padL + chartW - 72}" y="${height - 12}" fill="var(--chart-label)" font-size="11">step ${escapeHtml(String(maxX))}</text>
              <text x="8" y="${padT + 8}" fill="var(--chart-label)" font-size="11">${escapeHtml(formatNumeric(maxLeft, 3))}</text>
              <text x="8" y="${padT + chartH}" fill="var(--chart-label)" font-size="11">${escapeHtml(formatNumeric(minLeft, 3))}</text>
              <text x="${padL + chartW + 4}" y="${padT + 8}" fill="var(--chart-label)" font-size="11">${escapeHtml(formatNumeric(maxRight, 3))}</text>
              <text x="${padL + chartW + 4}" y="${padT + chartH}" fill="var(--chart-label)" font-size="11">${escapeHtml(formatNumeric(minRight, 3))}</text>
            </svg>
            <div style="display:grid; gap:6px; padding-top:10px;">${legend}</div>
          </div>
        </div>
      `;
    }

    // Status helpers
    function setStatus(text, kind = "") {
      updateElementText(els.statusPill, text);
      const newClass = "status-pill" + (kind ? " " + kind : "");
      if(els.statusPill.className !== newClass) els.statusPill.className = newClass;
    }
    const setClientError = (txt) => updateElementText(els.clientError, txt || "");

    function clearSnapshotRetryTimer() {
      if (state.snapshotRetryTimer) {
        clearTimeout(state.snapshotRetryTimer);
        state.snapshotRetryTimer = null;
      }
    }

    function scheduleSnapshotRetry(targetName) {
      clearSnapshotRetryTimer();
      state.snapshotRetryTimer = setTimeout(() => {
        if (state.selectedTarget === targetName) {
          loadSnapshot({targetName, skipRuns: true, quiet: true});
        }
      }, 1500);
    }

    function updateSnapshotTimestamp(payload) {
      const snapshotMeta = payload?.snapshot_meta || {};
      const refreshedAt = Number(snapshotMeta.refreshed_at_epoch || 0);
      const stamp = refreshedAt > 0 ? new Date(refreshedAt * 1000) : new Date();
      const mode = snapshotMeta.pending
        ? (snapshotMeta.refreshing ? "warming" : "pending")
        : (snapshotMeta.cached ? (snapshotMeta.refreshing ? "cached, refreshing" : "cached") : "live");
      updateElementText(els.lastUpdated, `Update: ${stamp.toLocaleString()} · ${mode}`);
    }

    // Diff options for <select> elements to preserve selection
    function syncSelectOptions(selectEl, newValues, fallbackRecommend = null) {
      if (!selectEl) return;
      // Get current valid choices to see if they match exactly
      const currentOpts = Array.from(selectEl.options).map(o => o.value);
      const isIdentical = currentOpts.length === newValues.length && currentOpts.every((v, i) => v === newValues[i]);
      
      const currentVal = selectEl.value;
      if (!isIdentical) {
        selectEl.innerHTML = "";
        if (newValues.length === 0) {
          selectEl.add(new Option("无可用选项", ""));
        } else {
          newValues.forEach(val => selectEl.add(new Option(val.label || val, val.value || val)));
        }
      }
      
      // Try to preserve value, else fallback, else leave first
      const validVals = newValues.map(v => v.value || v);
      if (currentVal && validVals.includes(currentVal)) {
        if(selectEl.value !== currentVal) selectEl.value = currentVal;
      } else if (fallbackRecommend && validVals.includes(fallbackRecommend)) {
        if(selectEl.value !== fallbackRecommend) selectEl.value = fallbackRecommend;
      }
    }

    async function loadSnapshot(options = {}) {
      const targetName = options.targetName || state.selectedTarget;
      if (!targetName) return;
      if (!options.quiet) {
        setStatus(options.forceRefresh ? "Refreshing..." : "Loading...", "");
      }
      try {
        const suffix = options.forceRefresh ? "?refresh=1" : "";
        const res = await fetch(`/api/targets/${encodeURIComponent(targetName)}/snapshot${suffix}`);
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || `Failed to load snapshot for ${targetName}`);
        if (targetName !== state.selectedTarget) return;
        clearSnapshotRetryTimer();
        renderSnapshot(payload);
        if (!options.skipRuns) {
          await loadRuns(options);
        }
        setClientError("");
        updateSnapshotTimestamp(payload);
        if (payload?.snapshot_meta?.refreshing && !options.forceRefresh) {
          scheduleSnapshotRetry(targetName);
        }
      } catch (err) {
        setStatus("Fetch Failed", "danger");
        setClientError(String(err));
      }
    }

    function renderSnapshot(payload) {
      state.currentPayload = payload;
      const { target, ensure, resources, submission_context: sub } = payload;
      const snapshotMeta = payload.snapshot_meta || {};
      renderRunImportControls(payload);
      
      updateElementText(els.overviewTitle, target.name);
      updateElementText(els.overviewMeta, `${target.scheduler.toUpperCase()} • ${target.vpn_profile} • ${target.submit_command || "-"}`);

      if (snapshotMeta.pending) {
        const pendingMessage = ensure?.message || "Cluster snapshot is loading in the background.";
        updateElementHTML(
          els.summaryGrid,
          `<div class="data-card"><div class="data-label">Cluster Snapshot</div><div class="metric-value">Loading</div><div class="data-caption">${escapeHtml(pendingMessage)}</div></div>`,
        );
        updateElementHTML(els.bucketGrid, "");
        updateElementHTML(els.recommendGrid, "");
        updateElementHTML(els.queueTable, "");
        renderSubmissionModule(payload);
        renderTemplateLibraryModule(payload);
        setStatus(snapshotMeta.refreshing ? "Loading Snapshot in Background" : "Preparing Snapshot", "");
        return;
      }

      if (!ensure.ok || !resources) {
        // Render failure state
        updateElementHTML(els.summaryGrid, `<div class="data-card"><div class="data-label">VPN State</div><div class="metric-value" style="color:var(--danger)">Offline</div><div class="data-caption">${escapeHtml(ensure.message)}</div></div>`);
        updateElementHTML(els.bucketGrid, "");
        updateElementHTML(els.recommendGrid, "");
        updateElementHTML(els.queueTable, "");
        renderSubmissionModule(payload);
        renderTemplateLibraryModule(payload);
        setStatus("VPN Unreachable", "danger");
        return;
      }

      // 1. Calculate Metrics
      const nodes = resources.nodes;
      const qs = resources.queues;
      const gpu = nodes.filter(n=>n.gpus_total>0).map(n=>n.name);
      const idle = nodes.filter(n=>n.idle).map(n=>n.name);
      
      const bestNow = (resources.recommendations || []).find(r=>r.resource==='any');
      const bestFb = (resources.fallbacks || []).find(r=>r.resource==='any');
      
      // 2. Overview HTML construction
      let htmlSum = `<div class="data-card"><div class="data-label">Queues</div><div class="metric-value">${qs.length}</div></div>`;
      htmlSum += `<div class="data-card"><div class="data-label">Nodes</div><div class="metric-value">${nodes.length}</div></div>`;
      htmlSum += `<div class="data-card"><div class="data-label">Idle Nodes</div><div class="metric-value" style="color:var(--success)">${idle.length}</div></div>`;
      htmlSum += `<div class="data-card"><div class="data-label">GPU Nodes</div><div class="metric-value">${gpu.length}</div></div>`;
      htmlSum += `<div class="data-card"><div class="data-label">Best Queue</div><div class="metric-value" style="color:var(--accent)">${escapeHtml(bestNow?.queue || "-")}</div></div>`;
      updateElementHTML(els.summaryGrid, htmlSum);

      const htmlBuc = resourceBucketSpecs(resources)
        .map((bucket) => bucketCardHtml(bucket.label, bucket.names))
        .join("");
      updateElementHTML(els.bucketGrid, htmlBuc);
      
      let htmlRec = recommendationCardHtml("Current Recommendation", bestNow, "var(--success)");
      htmlRec += recommendationCardHtml("Fallback", bestFb, "var(--warning)");
      updateElementHTML(els.recommendGrid, htmlRec);
      
      // Queue Detail Table
      const tbHtml = qs.map(q => {
        const mems = nodes
          .filter((node) => Array.isArray(node.queues) && node.queues.includes(q.name))
          .map((node) => node.name);
        return `<tr>
          <td><strong>${escapeHtml(q.name)}</strong></td>
          <td><span class="queue-tag">${escapeHtml(queueTypeLabel(q))}</span></td>
          <td>${escapeHtml(queueJobsLabel(q))}</td>
          <td>${escapeHtml(queueNodeLoadLabel(q))}</td>
          <td style="font-size: 13px; color: var(--text-muted)">${escapeHtml(renderNameList(mems))}</td>
        </tr>`;
      }).join("");
      updateElementHTML(els.queueTable, tbHtml);
      
      renderSubmissionModule(payload);
      renderTemplateLibraryModule(payload);
      if (snapshotMeta.cached && snapshotMeta.refreshing) {
        setStatus("Cached Snapshot · Refreshing", "");
      } else if (snapshotMeta.cached) {
        setStatus(snapshotMeta.stale ? "Showing Cached Snapshot" : "Cached Snapshot", "");
      } else {
        setStatus("Snapshot Updated", "ok");
      }
    }

    function renderSubmissionModule(payload) {
      const modes = availableSubmissionModes(payload);
      if (!modes.some(item => item.value === state.submissionMode)) {
        state.submissionMode = modes[0]?.value || "direct";
      }
      if (state.submissionMode === "auto") {
        state.submissionMode = (payload?.cp2k_task_catalog || []).length ? "cp2k-spec" : "direct";
      }
      syncSelectOptions(els.submissionModeSelect, modes, state.submissionMode);
      if (els.submissionModeSelect.value !== state.submissionMode) {
        els.submissionModeSelect.value = state.submissionMode;
      }
      const directActive = state.submissionMode === "direct";
      const generatedActive = state.submissionMode === "generated";
      const cp2kSpecActive = state.submissionMode === "cp2k-spec";
      if (els.directSubmitPane) els.directSubmitPane.classList.toggle("hidden", !directActive);
      if (els.generatedSubmitPane) els.generatedSubmitPane.classList.toggle("hidden", !generatedActive);
      if (els.cp2kSpecSubmitPane) els.cp2kSpecSubmitPane.classList.toggle("hidden", !cp2kSpecActive);

      let modeHelp = "当前目标只开放现成脚本目录直提。";
      if (state.submissionMode === "cp2k-spec") {
        modeHelp = "先手动选 CP2K task，再上传 CIF/POSCAR 自动生成 render_context / input.inp / 提交脚本；你确认或微调后，再走现有 automation/worker 流提交。";
      } else if (state.submissionMode === "generated") {
        modeHelp = "忽略已有脚本，按下面的软件模板自动生成脚本后提交。";
      } else if (modes.length > 1) {
        modeHelp = "上传已包含提交脚本的目录直接提交。根目录支持 `job.pbs` / `job.slurm`，也支持单个 *.pbs / *.slurm 文件自动识别。";
      }
      if (state.mobileMode) {
        modeHelp += " 手机端如果目录选择不可用，可改上传一个 ZIP 包。";
      }
      updateElementHTML(els.submissionModeHelp, renderInfoToggle(modeHelp, "提交方式说明", {wide: true}));

      renderSubmitPanel(payload);
      renderTemplatePanel(payload);
      renderCp2kSpecPanel(payload);
    }

    function uploadedRelativeNames(files) {
      return files
        .map(file => {
          const full = file.webkitRelativePath || file.name;
          const parts = full.split('/').filter(Boolean);
          const relative = parts.length > 1 ? parts.slice(1).join('/') : parts[0];
          return relative || full;
        })
        .filter(Boolean);
    }

    function recommendTemplateSoftwareFromFiles(templates, files) {
      const names = uploadedRelativeNames(files);
      if (!templates?.length || !names.length) return null;
      const lowered = names.map(name => name.toLowerCase());
      const basenames = new Set(names.map(name => name.split('/').pop().toLowerCase()));
      const candidates = [];
      for (const tpl of templates) {
        const required = (tpl.required_files || []).map(item => String(item));
        const exts = (tpl.input_extensions || []).map(item => String(item).toLowerCase());
        const matchedRequired = required.filter(name => basenames.has(name.toLowerCase()) || lowered.includes(name.toLowerCase()));
        const matchedInputs = names.filter(name => exts.some(ext => name.toLowerCase().endsWith(ext)));
        let score = 0;
        let reason = "";
        if (required.length && matchedRequired.length === required.length) {
          score = 1000 + matchedRequired.length * 20 + Math.min(matchedInputs.length, 9);
          reason = `Matched required files: ${matchedRequired.join(", ")}.`;
        } else if (required.length && matchedRequired.length) {
          score = 100 + matchedRequired.length * 20 + Math.min(matchedInputs.length, 9);
          reason = `Matched some required files: ${matchedRequired.join(", ")}.`;
        } else if (matchedInputs.length) {
          score = 300 + Math.min(matchedInputs.length, 99);
          reason = `Found matching input files: ${matchedInputs.slice(0, 3).join(", ")}.`;
        }
        if (score <= 0) continue;
        candidates.push({
          software: tpl.software,
          score,
          reason,
          matchedRequiredCount: matchedRequired.length,
          matchedInputCount: matchedInputs.length,
        });
      }
      if (!candidates.length) return null;
      candidates.sort((left, right) => (
        right.score - left.score
        || right.matchedRequiredCount - left.matchedRequiredCount
        || right.matchedInputCount - left.matchedInputCount
        || String(left.software).localeCompare(String(right.software))
      ));
      const best = candidates[0];
      const tied = candidates.filter(item =>
        item.score === best.score
        && item.matchedRequiredCount === best.matchedRequiredCount
        && item.matchedInputCount === best.matchedInputCount
      );
      if (tied.length > 1) {
        return {
          software: null,
          reason: `Multiple templates match equally well: ${tied.map(item => item.software.toUpperCase()).join(", ")}.`,
        };
      }
      return best;
    }

    function renderMonitorLibraryModule(payload) {
      const library = payload?.monitor_library || {};
      const summary = library.summary || {};
      const coverage = library.targets || [];
      const current = library.current_target || {};
      const registered = current.registered || [];
      const missing = current.missing || [];

      if (!registered.some(item => item.kind === state.selectedMonitorSchema)) {
        state.selectedMonitorSchema = registered[0]?.kind || null;
      }
      const selected = registered.find(item => item.kind === state.selectedMonitorSchema) || registered[0] || null;

      const summaryHtml = [
        {label: "Registered", value: summary.registered_schemas ?? 0, caption: "已注册可供 runs 详情消费的任务定义总数"},
        {label: "Targets Covered", value: summary.targets_with_registered ?? 0, caption: "至少有一个 task profile 已接入任务定义的 HPC target"},
        {label: "Gap Candidates", value: summary.missing_candidates ?? 0, caption: "当前各 target 的 task profiles 中仍缺任务定义的候选软件数"},
        {label: "HPC Targets", value: summary.hpc_targets ?? 0, caption: "当前配置中纳入 schema 覆盖检查的 HPC target"},
      ].map(item => `
        <div class="data-card">
          <div class="data-label">${escapeHtml(item.label)}</div>
          <div class="metric-value">${escapeHtml(String(item.value))}</div>
          <div class="data-caption">${escapeHtml(item.caption)}</div>
        </div>
      `).join("");
      updateElementHTML(els.monitorLibrarySummary, summaryHtml);

      const coverageHtml = coverage.length
        ? coverage.map(item => {
            const active = item.target === payload?.target?.name ? " active" : "";
            const registeredSoftwares = (item.registered_softwares || []).join(", ") || "none";
            const missingSoftwares = (item.missing_softwares || []).join(", ") || "none";
            return `
              <div class="target-card${active}" style="cursor:default">
                <div class="target-name">${escapeHtml(item.target)}</div>
                <div class="target-meta">${escapeHtml(String(item.scheduler || "-").toUpperCase())} • ${escapeHtml(`${item.registered_count} schemas / ${item.missing_count} gaps`)}</div>
                <div class="target-meta" style="margin-top: 8px;">Registered: ${escapeHtml(registeredSoftwares)}</div>
                <div class="target-meta">Gaps: ${escapeHtml(missingSoftwares)}</div>
              </div>
            `;
          }).join("")
        : `<div class="muted">No task definition coverage data yet.</div>`;
      updateElementHTML(els.monitorCoverageGrid, coverageHtml);

      const catalogHtml = registered.length
        ? registered.map(item => {
            const active = item.kind === (selected?.kind || "") ? " active" : "";
            const keyMetricLabels = (item.key_metrics || []).map(metric => metric.label).join(", ") || "none";
            const artifactLabels = (item.artifacts || []).map(artifact => artifact.label).join(", ") || "none";
            const sourceChip = item.source === "user"
              ? `<span class="template-chip">user override</span>`
              : `<span class="template-chip">built-in</span>`;
            return `
              <button class="target-card${active}" onclick="selectMonitorLibrarySchema('${escapeHtml(item.kind)}')">
                <div class="target-name">${escapeHtml(item.title || item.kind)}</div>
                <div class="target-meta">${escapeHtml(String(item.software || "-").toUpperCase())} • ${escapeHtml(item.task_family || "-")}</div>
                <div class="target-meta" style="margin-top: 8px;">Progress: ${escapeHtml(item.progress_kind || "-")} • Curves: ${item.supports_live_curves ? "yes" : "no"} • Steps: ${item.supports_step_metrics ? "yes" : "no"}</div>
                <div class="target-meta">Key metrics: ${escapeHtml(keyMetricLabels)}</div>
                <div class="target-meta">Artifacts: ${escapeHtml(artifactLabels)}</div>
                <div class="template-chip-row">${sourceChip}</div>
              </button>
            `;
          }).join("")
        : `<div class="muted">Current target has no registered task definitions yet.</div>`;
      updateElementHTML(els.monitorCatalogGrid, catalogHtml);

      const gapHtml = missing.length
        ? missing.map(item => `
          <div class="data-card">
            <div class="data-label">Gap Candidate</div>
            <div class="target-name" style="margin-top: 8px;">${escapeHtml(String(item.software || "-").toUpperCase())}</div>
            <div class="data-caption" style="margin-top: 10px;">${escapeHtml(item.reason || "")}</div>
            <div class="submit-actions" style="margin-top: 12px;">
              <button class="button small primary" type="button" onclick="createMonitorLibrarySchema('${escapeHtml(item.software || "")}')">Create Definition</button>
            </div>
            <div class="template-chip-row">
              <span class="template-chip warn">todo schema</span>
            </div>
          </div>
        `).join("")
        : `<div class="muted">Current target has no obvious task definition gaps from its task profiles.</div>`;
      updateElementHTML(els.monitorGapGrid, gapHtml);

      if (!selected) {
        updateElementHTML(
          els.monitorLibraryPreviewMeta,
          `<div>当前 target 暂无可预览的 task definition。可以先看左侧 Gap Candidates 决定下一步先补哪个 definition。</div>`,
        );
        updateElementText(els.monitorLibraryPreview, "No task definition preview available yet.");
        createMonitorLibrarySchema(missing[0]?.software || "");
        return;
      }

      const metaBits = [
        `Target: ${selected.target || payload?.target?.name || "-"}`,
        `Software: ${String(selected.software || "-").toUpperCase()}`,
        `Source: ${selected.source || "built_in"}`,
        `Task family: ${selected.task_family || "-"}`,
        `Priority: ${selected.priority ?? 0}`,
        `Progress: ${selected.progress_kind || "-"}${selected.progress_unit ? ` (${selected.progress_unit})` : ""}`,
        `Live curves: ${selected.supports_live_curves ? "yes" : "no"}`,
        `Step metrics: ${selected.supports_step_metrics ? "yes" : "no"}`,
      ];
      updateElementHTML(
        els.monitorLibraryPreviewMeta,
        metaBits.map(item => `<div>${escapeHtml(String(item))}</div>`).join(""),
      );
      const previewLines = [
        selected.title || selected.kind,
        `kind: ${selected.kind || "-"}`,
        `software: ${selected.software || "-"}`,
        `task_family: ${selected.task_family || "-"}`,
        `priority: ${selected.priority ?? 0}`,
        `progress_kind: ${selected.progress_kind || "-"}`,
        "",
        "input_matchers:",
        JSON.stringify(selected.input_matchers || {}, null, 2),
        "",
        "extraction:",
        JSON.stringify(selected.extraction || {}, null, 2),
        "",
        "health_rules:",
        JSON.stringify(selected.health_rules || {}, null, 2),
        "",
        "key_metrics:",
      ];
      if ((selected.key_metrics || []).length) {
        selected.key_metrics.forEach(item => {
          previewLines.push(`- ${item.label || item.key}${item.unit ? ` (${item.unit})` : ""}`);
        });
      } else {
        previewLines.push("- none");
      }
      previewLines.push("");
      previewLines.push("artifacts:");
      if ((selected.artifacts || []).length) {
        selected.artifacts.forEach(item => {
          const flags = [item.optional ? "optional" : "required", item.previewable ? "previewable" : null].filter(Boolean).join(", ");
          previewLines.push(`- ${item.label || item.kind}${flags ? ` [${flags}]` : ""}`);
        });
      } else {
        previewLines.push("- none");
      }
      updateElementText(els.monitorLibraryPreview, previewLines.join("\\n"));
      populateMonitorSchemaForm(selected);
    }

    function formatMonitorSchemaMetrics(metrics) {
      return (metrics || []).map(item => [item.key || "", item.label || "", item.unit || ""].join("|")).join("\\n");
    }

    function formatMonitorSchemaArtifacts(artifacts) {
      return (artifacts || []).map(item => [item.kind || "", item.label || "", String(Boolean(item.optional)), String(Boolean(item.previewable))].join("|")).join("\\n");
    }

    function setMonitorSchemaFormStatus(text, kind = "") {
      updateElementText(els.monitorSchemaFormStatus, text || "");
      els.monitorSchemaFormStatus.className = "status-pill" + (kind ? ` ${kind}` : "");
    }

    function populateMonitorSchemaForm(schema) {
      const item = schema || {};
      els.monitorSchemaKind.value = item.kind || "";
      els.monitorSchemaTitle.value = item.title || "";
      els.monitorSchemaSoftware.value = item.software || "";
      els.monitorSchemaTaskFamily.value = item.task_family || "";
      els.monitorSchemaInputMatchers.value = JSON.stringify(item.input_matchers || {}, null, 2);
      els.monitorSchemaExtraction.value = JSON.stringify(item.extraction || {}, null, 2);
      els.monitorSchemaHealthRules.value = JSON.stringify(item.health_rules || {}, null, 2);
      els.monitorSchemaProgressKind.value = item.progress_kind || "none";
      els.monitorSchemaProgressLabel.value = item.progress_label || "Progress";
      els.monitorSchemaProgressUnit.value = item.progress_unit || "";
      els.monitorSchemaRunningPhase.value = item.running_phase || "running";
      els.monitorSchemaRunningPhaseLabel.value = item.running_phase_label || "Running";
      els.monitorSchemaSupportsCurves.value = item.supports_live_curves ? "true" : "false";
      els.monitorSchemaSupportsSteps.value = item.supports_step_metrics ? "true" : "false";
      els.monitorSchemaMetrics.value = formatMonitorSchemaMetrics(item.key_metrics || []);
      els.monitorSchemaArtifacts.value = formatMonitorSchemaArtifacts(item.artifacts || []);
      setMonitorSchemaFormStatus(item.kind ? `Editing ${item.kind} (${item.source || "built_in"})` : "新建 definition", item.kind ? "" : "warn");
    }

    function parseMonitorSchemaMetrics(text) {
      return String(text || "")
        .split(/\\r?\\n/)
        .map(line => line.trim())
        .filter(Boolean)
        .map(line => {
          const [key = "", label = "", unit = ""] = line.split("|");
          return {key: key.trim(), label: label.trim(), unit: unit.trim() || null};
        });
    }

    function parseMonitorSchemaArtifacts(text) {
      return String(text || "")
        .split(/\\r?\\n/)
        .map(line => line.trim())
        .filter(Boolean)
        .map(line => {
          const [kind = "", label = "", optional = "false", previewable = "false"] = line.split("|");
          return {
            kind: kind.trim(),
            label: label.trim(),
            optional: /^true$/i.test(optional.trim()),
            previewable: /^true$/i.test(previewable.trim()),
          };
        });
    }

    function parseMonitorSchemaJson(text, fallback = {}) {
      const trimmed = String(text || "").trim();
      if (!trimmed) return fallback;
      return JSON.parse(trimmed);
    }

    function currentMonitorSchemaFormPayload() {
      return {
        kind: els.monitorSchemaKind.value.trim(),
        title: els.monitorSchemaTitle.value.trim(),
        software: els.monitorSchemaSoftware.value.trim(),
        task_family: els.monitorSchemaTaskFamily.value.trim(),
        priority: 0,
        input_matchers: parseMonitorSchemaJson(els.monitorSchemaInputMatchers.value, {}),
        extraction: parseMonitorSchemaJson(els.monitorSchemaExtraction.value, {}),
        health_rules: parseMonitorSchemaJson(els.monitorSchemaHealthRules.value, {}),
        progress_kind: els.monitorSchemaProgressKind.value.trim(),
        progress_label: els.monitorSchemaProgressLabel.value.trim(),
        progress_unit: els.monitorSchemaProgressUnit.value.trim(),
        running_phase: els.monitorSchemaRunningPhase.value.trim(),
        running_phase_label: els.monitorSchemaRunningPhaseLabel.value.trim(),
        supports_live_curves: els.monitorSchemaSupportsCurves.value === "true",
        supports_step_metrics: els.monitorSchemaSupportsSteps.value === "true",
        key_metrics: parseMonitorSchemaMetrics(els.monitorSchemaMetrics.value),
        artifacts: parseMonitorSchemaArtifacts(els.monitorSchemaArtifacts.value),
      };
    }

    window.createMonitorLibrarySchema = (software = "") => {
      const normalizedSoftware = String(software || "").trim().toLowerCase();
      state.selectedMonitorSchema = null;
      populateMonitorSchemaForm({
        kind: normalizedSoftware ? `${normalizedSoftware}_custom` : "",
        title: normalizedSoftware ? `${normalizedSoftware.toUpperCase()} Custom Monitor` : "",
        software: normalizedSoftware,
        task_family: "generic",
        input_matchers: {},
        extraction: {},
        health_rules: {},
        progress_kind: "none",
        progress_label: "Progress",
        progress_unit: "",
        running_phase: "running",
        running_phase_label: "Running",
        supports_live_curves: false,
        supports_step_metrics: false,
        key_metrics: [],
        artifacts: [],
        source: "user",
      });
      if (els.monitorSchemaKind.value) els.monitorSchemaKind.focus();
    };

    async function saveMonitorSchema() {
      try {
        setMonitorSchemaFormStatus("Saving definition...", "");
        const res = await fetch("/api/monitor-schemas/save", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({target: state.selectedTarget, schema: currentMonitorSchemaFormPayload()}),
        });
        const result = await res.json();
        if (!res.ok) throw new Error(result.error || "Failed to save task definition");
        if (state.currentPayload) {
          state.currentPayload.monitor_library = result.monitor_library || state.currentPayload.monitor_library;
        }
        state.selectedMonitorSchema = result.schema?.kind || state.selectedMonitorSchema;
        if (state.currentPayload) renderMonitorLibraryModule(state.currentPayload);
        setMonitorSchemaFormStatus(`Saved ${state.selectedMonitorSchema || "definition"}`, "ok");
      } catch (err) {
        setMonitorSchemaFormStatus(String(err), "danger");
      }
    }

    function formatMonitorDefinitionPreview(preview) {
      const lines = [
        `matched: ${preview?.matched ? "yes" : "no"}`,
        `monitor_kind: ${preview?.definition?.kind || "-"}`,
        `task_family: ${preview?.definition?.task_family || "-"}`,
        `run_type: ${preview?.facts?.run_type || "-"}`,
        `sections: ${Array.isArray(preview?.facts?.sections) ? preview.facts.sections.join(", ") : "-"}`,
        "",
        "values:",
      ];
      const values = preview?.values || {};
      const valueKeys = Object.keys(values);
      if (valueKeys.length) {
        valueKeys.sort().forEach(key => {
          lines.push(`- ${key}: ${values[key]}`);
        });
      } else {
        lines.push("- none");
      }
      lines.push("");
      lines.push("artifacts:");
      const artifacts = preview?.artifacts || [];
      if (artifacts.length) {
        artifacts.forEach(item => {
          lines.push(`- ${item.label || item.kind}: ${item.ready ? "ready" : "waiting"}${item.path ? ` (${item.path})` : ""}`);
        });
      } else {
        lines.push("- none");
      }
      lines.push("");
      lines.push("health:");
      lines.push(`- state: ${preview?.health?.health_state || "-"}`);
      lines.push(`- recommendation: ${preview?.health?.recommendation || "-"}`);
      const reasons = preview?.health?.reasons || [];
      if (reasons.length) {
        reasons.forEach(item => lines.push(`- reason: ${item}`));
      }
      return lines.join("\\n");
    }

    async function previewMonitorSchema() {
      try {
        setMonitorSchemaFormStatus("Running preview...", "");
        const res = await fetch("/api/monitor-schemas/preview", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            schema: currentMonitorSchemaFormPayload(),
            sample_input_text: els.monitorSchemaSampleInput.value,
            sample_main_output_text: els.monitorSchemaSampleMainOutput.value,
            sample_stdout_text: els.monitorSchemaSampleStdout.value,
            sample_artifact_names: String(els.monitorSchemaSampleArtifacts.value || "").split(/\\r?\\n/).map(item => item.trim()).filter(Boolean),
            run_status: els.monitorSchemaPreviewRunStatus.value,
          }),
        });
        const result = await res.json();
        if (!res.ok) throw new Error(result.error || "Failed to preview task definition");
        updateElementText(els.monitorSchemaPreviewResult, formatMonitorDefinitionPreview(result.preview || {}));
        setMonitorSchemaFormStatus("Preview updated", "ok");
      } catch (err) {
        updateElementText(els.monitorSchemaPreviewResult, String(err));
        setMonitorSchemaFormStatus(String(err), "danger");
      }
    }

    async function deleteMonitorSchemaEntry() {
      const kind = els.monitorSchemaKind.value.trim();
      if (!kind) {
        setMonitorSchemaFormStatus("Definition kind is required to delete or reset.", "danger");
        return;
      }
      if (!window.confirm(`Delete or reset definition ${kind}?`)) return;
      try {
        setMonitorSchemaFormStatus("Deleting definition...", "");
        const res = await fetch("/api/monitor-schemas/delete", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({target: state.selectedTarget, kind}),
        });
        const result = await res.json();
        if (!res.ok) throw new Error(result.error || "Failed to delete task definition");
        if (state.currentPayload) {
          state.currentPayload.monitor_library = result.monitor_library || state.currentPayload.monitor_library;
        }
        state.selectedMonitorSchema = null;
        if (state.currentPayload) renderMonitorLibraryModule(state.currentPayload);
        createMonitorLibrarySchema("");
        setMonitorSchemaFormStatus(`Removed override for ${kind}`, "ok");
      } catch (err) {
        setMonitorSchemaFormStatus(String(err), "danger");
      }
    }

    function renderTemplateLibraryModule(payload) {
      const library = payload?.template_library || {};
      const summary = library.summary || {};
      const coverage = library.targets || [];
      const current = library.current_target || {};
      const configured = current.configured || [];
      const missing = current.missing || [];

      if (!configured.some(item => item.software === state.selectedTemplateSoftware)) {
        state.selectedTemplateSoftware = configured[0]?.software || null;
      }
      const selected = configured.find(item => item.software === state.selectedTemplateSoftware) || configured[0] || null;

      const summaryHtml = [
        {label: "Configured", value: summary.configured_templates ?? 0, caption: "模版库里已配置的软件模板总数"},
        {label: "Targets Ready", value: summary.targets_with_templates ?? 0, caption: "至少已有一个模板的 HPC target"},
        {label: "Gap Candidates", value: summary.missing_candidates ?? 0, caption: "根据 task profiles 推导出的待补充模板候选"},
        {label: "HPC Targets", value: summary.hpc_targets ?? 0, caption: "当前配置中纳入模板覆盖扫描的集群"},
      ].map(item => `
        <div class="data-card">
          <div class="data-label">${escapeHtml(item.label)}</div>
          <div class="metric-value">${escapeHtml(String(item.value))}</div>
          <div class="data-caption">${escapeHtml(item.caption)}</div>
        </div>
      `).join("");
      updateElementHTML(els.templateLibrarySummary, summaryHtml);

      const coverageHtml = coverage.length
        ? coverage.map(item => {
            const active = item.target === payload?.target?.name ? " active" : "";
            const configuredSoftwares = (item.configured_softwares || []).join(", ") || "none";
            const missingSoftwares = (item.missing_softwares || []).join(", ") || "none";
            return `
              <div class="target-card${active}" style="cursor:default">
                <div class="target-name">${escapeHtml(item.target)}</div>
                <div class="target-meta">${escapeHtml(String(item.scheduler || "-").toUpperCase())} • ${escapeHtml(`${item.configured_count} configured / ${item.missing_count} gaps`)}</div>
                <div class="target-meta" style="margin-top: 8px;">Configured: ${escapeHtml(configuredSoftwares)}</div>
                <div class="target-meta">Gaps: ${escapeHtml(missingSoftwares)}</div>
              </div>
            `;
          }).join("")
        : `<div class="muted">No template coverage data yet.</div>`;
      updateElementHTML(els.templateCoverageGrid, coverageHtml);

      const catalogHtml = configured.length
        ? configured.map(item => {
            const active = item.software === (selected?.software || "") ? " active" : "";
            const reqFiles = item.required_files?.length ? item.required_files.join(", ") : "no fixed file set";
            const inputExts = item.input_extensions?.length ? item.input_extensions.join(", ") : "none";
            const previewStatus = item.preview?.error ? "Preview blocked" : "Preview ready";
            return `
              <button class="target-card${active}" onclick="selectTemplateLibraryTemplate('${escapeHtml(item.software)}')">
                <div class="target-name">${escapeHtml(String(item.software || "-").toUpperCase())}</div>
                <div class="target-meta">${escapeHtml(String(item.scheduler || "-").toUpperCase())} • profile ${escapeHtml(item.task_profile || "-")}</div>
                <div class="target-meta" style="margin-top: 8px;">Queue: ${escapeHtml(item.recommended_queue || "-")} • PPN: ${escapeHtml(String(item.recommended_ppn || item.default_ppn || "-"))}</div>
                <div class="target-meta">Required files: ${escapeHtml(reqFiles)}</div>
                <div class="target-meta">Input extensions: ${escapeHtml(inputExts)}</div>
                <div class="template-chip-row">
                  <span class="template-chip">${escapeHtml(previewStatus)}</span>
                </div>
              </button>
            `;
          }).join("")
        : `<div class="muted">Current target has no configured script templates yet.</div>`;
      updateElementHTML(els.templateCatalogGrid, catalogHtml);

      const gapHtml = missing.length
        ? missing.map(item => `
          <div class="data-card">
            <div class="data-label">Gap Candidate</div>
            <div class="target-name" style="margin-top: 8px;">${escapeHtml(String(item.software || "-").toUpperCase())}</div>
            <div class="target-meta">${escapeHtml(String(item.scheduler || "-").toUpperCase())} • policy ${escapeHtml(item.policy || "-")}</div>
            <div class="data-caption" style="margin-top: 10px;">${escapeHtml(item.reason || "")}</div>
            <div class="template-chip-row">
              <span class="template-chip warn">todo template</span>
            </div>
          </div>
        `).join("")
        : `<div class="muted">Current target has no obvious template gaps from its task profiles.</div>`;
      updateElementHTML(els.templateGapGrid, gapHtml);

      if (!selected) {
        updateElementHTML(
          els.templateLibraryPreviewMeta,
          `<div>当前 target 暂无可预览模板。可以先从左侧 Gap Candidates 里决定下一步优先补哪个模板。</div>`,
        );
        updateElementText(els.templateLibraryPreview, "No template preview available yet.");
        return;
      }

      const preview = selected.preview || {};
      const metaBits = [
        `Target: ${selected.target || payload?.target?.name || "-"}`,
        `Software: ${String(selected.software || "-").toUpperCase()}`,
        `Queue: ${preview.queue || selected.recommended_queue || "-"}`,
        `PPN: ${preview.ppn || selected.recommended_ppn || selected.default_ppn || "-"}`,
        `Walltime: ${preview.walltime || "-"}`,
        `Input file: ${preview.input_file || "-"}`,
      ];
      if (preview.uses_placeholder_queue) {
        metaBits.push("Preview queue uses a placeholder because no live recommendation is available.");
      }
      if (selected.notes) metaBits.push(selected.notes);
      updateElementHTML(
        els.templateLibraryPreviewMeta,
        metaBits.map(item => `<div>${escapeHtml(String(item))}</div>`).join(""),
      );
      updateElementText(els.templateLibraryPreview, preview.error || preview.content || "Preview content is not available.");
    }

    async function loadRuns(options = {}) {
      const targetName = state.selectedTarget;
      const preferredRunId = options.preferredRunId || null;
      const clearSelection = Boolean(options.clearSelection);
      try {
        const params = new URLSearchParams();
        if (targetName) params.set("target", targetName);
        if (options.forceRefresh || options.forceRefreshRuns) params.set("refresh", "1");
        const suffix = params.toString() ? `?${params.toString()}` : "";
        const res = await fetch(`/api/runs${suffix}`);
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || "Failed to load runs");
        if (targetName !== state.selectedTarget) return;
        state.localRunsDataDir = payload.local_data_dir || "";
        state.localRunsDbPath = payload.local_runs_db || "";
        renderRunLocalDataMeta();
        state.runs = payload.runs || [];
        updateProjectNameSuggestions(state.runs);
        state.runGroups = groupRunsByProject(state.runs, state.selectedTarget);
        const availableRunIds = new Set(state.runGroups.flatMap(group => group.runs.map(run => run.run_id)));
        if (preferredRunId && availableRunIds.has(preferredRunId)) {
          state.selectedRunId = preferredRunId;
        } else if (clearSelection) {
          state.selectedRunId = null;
          state.selectedRunAttemptIndex = null;
        } else if (state.selectedRunId && !availableRunIds.has(state.selectedRunId)) {
          state.selectedRunId = null;
          state.selectedRunAttemptIndex = null;
        }
        if (state.selectedRunId) {
          const selectedRun = state.runs.find(run => run.run_id === state.selectedRunId);
          const availableAttempts = Array.isArray(selectedRun?.attempts) ? selectedRun.attempts.map(item => Number(item.attempt_index)) : [];
          if (!availableAttempts.length) {
            state.selectedRunAttemptIndex = Number(selectedRun?.current_attempt_index ?? 0);
          } else if (!availableAttempts.includes(Number(state.selectedRunAttemptIndex))) {
            state.selectedRunAttemptIndex = Number(selectedRun?.current_attempt_index ?? availableAttempts[0] ?? 0);
          }
        }
        if (state.mobileMode && !state.selectedRunId) {
          setMobileRunView("list");
        }
        syncRunsWorkspaceMode();
        renderRunsPanel();
        if (state.selectedRunId) {
          const detailOptions = (options.forceRefresh || options.forceRefreshRuns)
            ? {...options, forceRefresh: false, forceRefreshRuns: false}
            : options;
          if (state.selectedRunAttemptIndex != null) detailOptions.attemptIndex = state.selectedRunAttemptIndex;
          await loadRunDetail(state.selectedRunId, detailOptions);
        } else {
          if (state.runGroups.length > 0) {
            renderRunDetailEmpty("点击左侧 attempt 以查看当前监测详情。");
          } else {
            renderRunDetailEmpty("当前集群暂无任务。");
          }
        }
      } catch (err) {
        updateElementHTML(els.runList, `<div class="muted">${escapeHtml(String(err))}</div>`);
        renderRunDetailEmpty(String(err));
      }
    }

    function renderRunsPanel() {
      if (!state.runGroups.length) {
        updateElementHTML(els.runList, '<div class="muted">当前 target 还没有 runs。</div>');
        return;
      }
      const html = state.runGroups.map(group => {
        const importedChip = group.is_imported ? `<span class="template-chip">imported</span>` : "";
        const taskCount = group.runs.length;
        const totalAttemptCount = group.runs.reduce((sum, run) => sum + (Array.isArray(run.attempts) && run.attempts.length ? run.attempts.length : 1), 0);
        const attemptsChip = `<span class="template-chip compact-chip">${escapeHtml(`T${taskCount} · A${totalAttemptCount}`)}</span>`;
        const taskNodes = group.runs.map(run => {
          const taskName = run.job_name || run.run_id;
          const attempts = Array.isArray(run.attempts) && run.attempts.length
            ? [...run.attempts].sort((left, right) => Number(right.attempt_index || 0) - Number(left.attempt_index || 0))
            : [{attempt_index: Number(run.current_attempt_index ?? 0), status: run.status, queue: run.queue, job_id: run.job_id, remote_dir: run.remote_dir}];
          const currentAttemptIndex = Number(run.current_attempt_index ?? 0);
          const attemptRows = attempts.map((attempt) => {
            const attemptIndex = Number(attempt?.attempt_index ?? 0);
            const active = run.run_id === state.selectedRunId && attemptIndex === Number(state.selectedRunAttemptIndex ?? currentAttemptIndex) ? " active" : "";
            const attemptStatus = attemptIndex === currentAttemptIndex ? displayRunStatus(run.status) : displayRunStatus(String(attempt?.status || "completed"));
            const attemptLabel = attemptIndex === currentAttemptIndex ? `A${attemptIndex} *` : `A${attemptIndex}`;
            return `
              <button type="button" class="run-tree-leaf${active}" data-run-action="select-attempt" data-run-id="${escapeHtml(encodeDataValue(run.run_id))}" data-attempt-index="${escapeHtml(encodeDataValue(String(attemptIndex)))}">
                <span class="run-tree-kind">A</span>
                <span class="run-tree-row-main">
                  <span class="run-tree-label">${escapeHtml(attemptLabel)}</span>
                  <span class="run-tree-meta">${escapeHtml(attemptStatus)}</span>
                </span>
              </button>
            `;
          }).join("");
          const taskOpen = run.run_id === state.selectedRunId;
          return `
            <details class="run-tree-branch"${taskOpen ? " open" : ""}>
              <summary class="run-tree-row">
                <span class="run-tree-caret"><svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="3.5,2 7,5 3.5,8"/></svg></span>
                <span class="run-tree-kind">T</span>
                <span class="run-tree-row-main">
                  <span class="run-tree-label">${escapeHtml(taskName)}</span>
                  <span class="run-tree-meta">${escapeHtml(run.run_id)}</span>
                </span>
                <span class="run-tree-tail">
                  <button class="button danger small" data-run-action="delete-run" data-run-id="${escapeHtml(encodeDataValue(run.run_id))}">删除</button>
                </span>
              </summary>
              <div class="run-tree-children">${attemptRows}</div>
            </details>
          `;
        }).join("");
        const projectOpen = group.runs.some(run => run.run_id === state.selectedRunId);
        return `
          <details class="run-tree-branch"${projectOpen ? " open" : ""}>
            <summary class="run-tree-row">
              <span class="run-tree-caret"><svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="3.5,2 7,5 3.5,8"/></svg></span>
              <span class="run-tree-kind">P</span>
              <span class="run-tree-row-main">
                <span class="run-tree-label">${escapeHtml(group.project_name)}</span>
                <span class="run-tree-meta">${escapeHtml(String(group.software || "-").toUpperCase())}</span>
              </span>
              <span class="run-tree-tail">
                ${attemptsChip}
                ${importedChip}
                <button class="button danger small" data-run-action="delete-group" data-group-id="${escapeHtml(encodeDataValue(group.group_id))}">删除</button>
              </span>
            </summary>
            <div class="run-tree-children">${taskNodes}</div>
          </details>
        `;
      }).join("");
      updateElementHTML(els.runList, `<div class="run-tree">${html}</div>`);
    }

    async function loadRunDetail(runId, options = {}) {
      try {
        const params = new URLSearchParams();
        if (options.forceRefresh || options.forceRefreshRuns) params.set("refresh", "1");
        if (options.attemptIndex !== undefined && options.attemptIndex !== null) params.set("attempt", String(options.attemptIndex));
        const suffix = params.toString() ? `?${params.toString()}` : "";
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}${suffix}`);
        const detail = await res.json();
        if (!res.ok) throw new Error(detail.error || `Failed to load run ${runId}`);
        if (runId !== state.selectedRunId) return;
        if (detail.current_attempt_index != null) state.selectedRunAttemptIndex = Number(detail.current_attempt_index);
        state.selectedRunDetail = detail;
        renderRunDetail(detail);
      } catch (err) {
        state.selectedRunDetail = null;
        renderRunDetailEmpty(String(err));
      }
    }

    function recommendationLabel(value) {
      const labels = {
        continue: "Run",
        continue_watch: "Watch",
        consider_adjust: "Adjust",
        inspect_or_stop: "Inspect / Stop",
        stop_and_debug: "Stop / Debug",
      };
      return labels[value] || value || "-";
    }

    function decisionBannerStyle(healthState) {
      const lightTheme = normalizeThemeMode(state.themeMode || document.documentElement.dataset.theme) === "light";
      const palette = lightTheme
        ? {
            healthy: {bg: "rgba(34, 197, 94, 0.1)", border: "#16a34a", text: "#166534"},
            watch: {bg: "rgba(59, 130, 246, 0.08)", border: "#0ea5e9", text: "#0f766e"},
            warning: {bg: "rgba(249, 115, 22, 0.1)", border: "#ea580c", text: "#9a3412"},
            stalled: {bg: "rgba(239, 68, 68, 0.1)", border: "#dc2626", text: "#991b1b"},
            failed: {bg: "rgba(127, 29, 29, 0.12)", border: "#991b1b", text: "#7f1d1d"},
          }
        : {
            healthy: {bg: "rgba(34, 197, 94, 0.12)", border: "#16a34a", text: "#dcfce7"},
            watch: {bg: "rgba(59, 130, 246, 0.12)", border: "#facc15", text: "#fef3c7"},
            warning: {bg: "rgba(249, 115, 22, 0.14)", border: "#f97316", text: "#ffedd5"},
            stalled: {bg: "rgba(239, 68, 68, 0.14)", border: "#ef4444", text: "#fee2e2"},
            failed: {bg: "rgba(127, 29, 29, 0.3)", border: "#7f1d1d", text: "#fecaca"},
          };
      return palette[healthState] || (lightTheme
        ? {bg: "rgba(148, 163, 184, 0.1)", border: "#64748b", text: "#334155"}
        : {bg: "rgba(148, 163, 184, 0.12)", border: "#64748b", text: "#e2e8f0"});
    }

    function formatSeconds(value) {
      if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) return "-";
      const seconds = Number(value);
      if (seconds >= 3600) return `${(seconds / 3600).toFixed(1)} h`;
      if (seconds >= 60) return `${(seconds / 60).toFixed(1)} min`;
      return `${seconds.toFixed(0)} s`;
    }

    function formatNumeric(value, digits = 2) {
      if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) return "-";
      return Number(value).toFixed(digits);
    }

    function formatSimulationTimeFs(value) {
      if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) return "-";
      const fs = Number(value);
      if (fs >= 1000) return `${(fs / 1000).toFixed(2)} ps`;
      return `${fs.toFixed(1)} fs`;
    }

    function formatScfStatus(status, innerMaxHitCount, lastInnerMaxSteps) {
      const text = String(status || "").trim().toLowerCase();
      if (!text && !innerMaxHitCount) return "-";
      if (text === "not_converged") return "Not conv";
      if (text === "running") return "Running";
      if (text === "inner_loop_max_hit") {
        return `Inner MAX hit${lastInnerMaxSteps ? ` (${lastInnerMaxSteps})` : ""}`;
      }
      if (text === "converged" && Number(innerMaxHitCount || 0) > 0) {
        return `Conv after MAX hit${lastInnerMaxSteps ? ` (${lastInnerMaxSteps})` : ""}`;
      }
      if (text === "converged") return "Conv";
      return status || "-";
    }

    function compactScfToken(token) {
      const text = String(token || "").trim().toLowerCase();
      if (!text) return "-";
      const labels = {
        monotonic: "mono",
        monotonic_slow: "mono-slow",
        oscillatory_converged: "osc-ok",
        oscillatory_unconverged: "osc-fail",
        oscillatory_in_progress: "osc...",
        flat: "flat",
        ot_in_progress: "OT...",
        ot_normal: "OT ok",
        ot_slow: "OT slow",
        ot_energy_rise: "OT E+",
        ot_density_stagnation: "OT dRho~",
        ot_density_oscillation: "OT dRho osc",
        ot_not_converged: "OT fail",
        diag_in_progress: "DG...",
        diag_direct_converged: "DG dir-ok",
        diag_oscillatory_converging: "DG osc-ok",
        diag_oscillatory_diverging: "DG osc-up",
        diag_slow: "DG slow",
        diag_charge_sloshing: "DG slosh",
        diag_not_converged: "DG fail",
        scf_method_conflict: "OT+DG clash",
      };
      return labels[text] || token;
    }

    function formatScfPattern(mode) {
      return compactScfToken(mode);
    }

    function formatScfDiagnosticMode(mode) {
      return compactScfToken(mode);
    }

    function renderProgressBar(label, fraction, primary, secondary, color) {
      const percent = Math.max(0, Math.min(100, Number.isFinite(fraction) ? fraction * 100 : 0));
      return `
        <div class="form-group">
          <span class="form-label">${escapeHtml(label)}</span>
          <div style="display:flex; justify-content:space-between; gap:12px; margin-bottom:8px; font-size:13px">
            <strong class="run-progress-primary">${escapeHtml(primary || "-")}</strong>
            <span class="muted">${escapeHtml(secondary || "-")}</span>
          </div>
          <div style="height:10px; border-radius:999px; background:var(--progress-track-bg); overflow:hidden">
            <div style="height:100%; width:${percent.toFixed(2)}%; background:${color}; border-radius:999px"></div>
          </div>
        </div>
      `;
    }

    function formatTimestamp(value) {
      const text = String(value || "").trim();
      if (!text) return "-";
      return text.replace("T", " ").replace("Z", "").slice(0, 19) || text;
    }

    function renderInfoToggle(content, label = "查看说明", options = {}) {
      const htmlMode = Boolean(options?.html);
      const raw = htmlMode ? String(content || "").trim() : String(content || "").trim();
      if (!raw) return "";
      const bodyClass = ["run-key-help-body", options?.wide ? "wide" : "", options?.className || ""].filter(Boolean).join(" ");
      const body = htmlMode ? raw : escapeHtml(raw);
      return `
        <details class="run-key-help">
          <summary aria-label="${escapeHtml(label)}" title="${escapeHtml(label)}">!</summary>
          <div class="${escapeHtml(bodyClass)}">${body}</div>
        </details>
      `;
    }

    function renderRunKeyItem(label, value, caption = "", options = {}) {
      const tone = String(options?.tone || "").trim().toLowerCase();
      const valueClass = [
        "run-key-value",
        options?.mono ? "run-key-value-mono" : "",
        options?.emphasis ? "run-key-value-emphasis" : "",
      ].filter(Boolean).join(" ");
      const itemClass = ["run-key-item", tone ? `run-key-item-${tone}` : ""].filter(Boolean).join(" ");
      const helpToggle = caption ? renderInfoToggle(caption, `${label} 说明`) : "";
      return `
        <div class="${escapeHtml(itemClass)}">
          <div class="run-key-item-head">
            <span class="form-label">${escapeHtml(label)}</span>
            ${helpToggle}
          </div>
          <div class="${escapeHtml(valueClass)}">${escapeHtml(value || "-")}</div>
        </div>
      `;
    }

    function hasDisplayValue(value) {
      if (value === null || value === undefined) return false;
      if (typeof value === "number") return !Number.isNaN(value);
      if (typeof value === "boolean") return true;
      if (Array.isArray(value)) return value.length > 0;
      if (typeof value === "object") return Object.keys(value).length > 0;
      const text = String(value).trim();
      return Boolean(text && text !== "-" && text !== "- / -" && text !== "undefined" && text !== "null");
    }

    function renderRunKeyGridFromEntries(entries, emptyText = "No structured data yet.", gridOptions = {}) {
      const baseItemOptions = gridOptions?.itemOptions && typeof gridOptions.itemOptions === "object" ? gridOptions.itemOptions : {};
      const items = (entries || [])
        .filter((entry) => Array.isArray(entry) && entry.length >= 2 && (hasDisplayValue(entry[1]) || Boolean(entry[3]?.showWhenEmpty)))
        .map(([label, value, caption, options]) => {
          const displayValue = hasDisplayValue(value) ? String(value) : "-";
          return renderRunKeyItem(label, displayValue, caption ? String(caption) : "", {...baseItemOptions, ...(options || {})});
        });
      const gridClass = ["run-key-grid", gridOptions?.className || ""].filter(Boolean).join(" ");
      return items.length
        ? `<div class="${escapeHtml(gridClass)}">${items.join("")}</div>`
        : `<div class="muted">${escapeHtml(emptyText)}</div>`;
    }

    function renderMonitorMetricItem(metric) {
      const label = metric?.label || metric?.key || "Metric";
      const unit = metric?.unit ? ` ${metric.unit}` : "";
      return renderRunKeyItem(label, `${metric?.value || "-"}${unit}`);
    }

    function renderMonitorArtifactItem(artifact) {
      const status = artifact?.ready ? "Ready" : (artifact?.optional ? "Optional" : "Waiting");
      const path = artifact?.path ? `\n${artifact.path}` : "";
      return renderRunKeyItem(artifact?.label || artifact?.kind || "Artifact", `${status}${path}`);
    }

    function formatWhyStatus(value) {
      const text = String(value || "").trim().toLowerCase();
      const labels = {
        watch: "Watch",
        warning: "Act",
        healthy: "OK",
        failed: "Fail",
      };
      return labels[text] || value || "-";
    }

    function formatWhyTitle(title, measured) {
      const rawTitle = String(title || "").trim();
      const rawMeasured = String(measured || "").trim().toLowerCase();
      if (rawTitle === "SCF Convergence Pattern") {
        if (rawMeasured.includes("oscillatory")) return "电子收敛有振荡迹象";
        if (rawMeasured.includes("slow") || rawMeasured.includes("monotonic")) return "电子收敛偏慢";
        return "电子收敛需要继续观察";
      }
      const labels = {
        "SCF Not Converged": "有电子步未收敛",
        "Late SCF Re-Hardening": "后期电子收敛再次变难",
        "Optimization Not Converged": "结构优化还没收敛",
        "Energy Spike": "优化能量出现异常上跳",
        "Energy Oscillation": "优化路径在来回震荡",
        "Convergence Stall": "优化开始停滞",
        "Too Many Ionic Steps": "优化步数偏多",
        "Pulay Stress Risk": "可能存在 Pulay stress 风险",
      };
      return labels[rawTitle] || rawTitle || "Rule";
    }

    function summarizeWhyItem(item) {
      const title = String(item?.title || "").trim();
      const measured = String(item?.measured || "").trim();
      const detail = String(item?.detail || "").trim();
      if (title === "SCF Convergence Pattern") {
        if (/current=\\d+/i.test(measured)) return "当前离子步的 SCF 还在进行中，先继续观察。";
      }
      if (title === "SCF Convergence Pattern") {
        const currentMatch = measured.match(/current=([0-9.]+)\\s*iter/i);
        const avgMatch = measured.match(/μ=([0-9.]+)\\s*±\\s*([0-9.]+)\\s*iter/i);
        const oscillatory = /oscillatory/i.test(measured);
        const slow = /slow/i.test(measured) || /monotonic/i.test(measured);
        if (currentMatch) {
          if (oscillatory) return `当前这个优化步的 SCF 已经跑到 ${currentMatch[1]} 次迭代，仍有明显振荡。`;
          if (slow) return `当前这个优化步的 SCF 已经跑到 ${currentMatch[1]} 次迭代，收敛明显偏慢。`;
          return `当前这个优化步的 SCF 已经跑到 ${currentMatch[1]} 次迭代，建议继续观察。`;
        }
        if (avgMatch) {
          if (oscillatory) return `近期 SCF 周期整体有振荡迹象，平均约 ${avgMatch[1]} ± ${avgMatch[2]} 次迭代。`;
          if (slow) return `近期 SCF 周期整体收敛偏慢，平均约 ${avgMatch[1]} ± ${avgMatch[2]} 次迭代。`;
        }
      }
      if (title === "SCF Not Converged") {
        const countMatch = measured.match(/([0-9]+)\\s+unconverged cycle/i);
        if (countMatch) return `已经出现 ${countMatch[1]} 个明确未收敛的 SCF 周期，后续力和能量暂时不能直接信。`;
      }
      return detail;
    }

    function renderWhyItem(item) {
      const rawTitle = item?.title || "Rule";
      const measured = String(item?.measured || "").trim();
      const detailText = String(item?.detail || "").trim();
      const summaryText = summarizeWhyItem(item);
      const displayTitle = formatWhyTitle(rawTitle, measured);
      const inProgressScfWhy = rawTitle === "SCF Convergence Pattern" && /current=\\d+/i.test(measured);
      const displayDetail = !inProgressScfWhy && detailText && detailText !== summaryText
        ? `<div class="muted" style="font-size:12px;">${escapeHtml(detailText)}</div>`
        : "";
      const suggestion = (!inProgressScfWhy && item?.suggestion) ? `<div class="muted" style="font-size:12px; white-space:pre-line;"><strong>建议处理：</strong> ${escapeHtml(String(item.suggestion))}</div>` : "";
      const status = item?.status ? `<div class="run-summary-kicker" style="font-size:11px;">${escapeHtml(formatWhyStatus(String(item.status)))}</div>` : "";
      const technicalRows = [];
      if (measured) {
        technicalRows.push(`<div class="muted" style="font-size:12px;"><strong>Observed:</strong> ${escapeHtml(measured)}</div>`);
      }
      if (item?.thresholds) {
        technicalRows.push(`<div class="muted" style="font-size:12px;"><strong>Thresholds:</strong> ${escapeHtml(String(item.thresholds))}</div>`);
      }
      const technical = technicalRows.length ? `
        <details class="run-inline-details" style="margin-top:4px;">
          <summary>
            <span class="run-summary-kicker">技术细节</span>
            <span class="run-detail-subgroup-summary">展开原始诊断字段</span>
          </summary>
          <div class="run-inline-details-body">${technicalRows.join("")}</div>
        </details>
      ` : "";
      return `
        <div class="run-key-item">
          ${status}
          <span class="form-label">${escapeHtml(String(displayTitle))}</span>
          ${summaryText ? `<div class="run-key-value">${escapeHtml(summaryText)}</div>` : ""}
          ${displayDetail}
          ${suggestion}
          ${technical}
        </div>
      `;
    }

    function formatConvergenceFlag(value) {
      if (value === true) return "YES";
      if (value === false) return "NO";
      return "-";
    }

    function formatListValue(value) {
      return Array.isArray(value) && value.length ? value.join(", ") : "-";
    }

    function formatCountMap(value) {
      if (!value || typeof value !== "object") return "-";
      const entries = Object.entries(value)
        .filter(([key, count]) => String(key || "").trim() && hasDisplayValue(count))
        .map(([key, count]) => `${compactScfToken(key)} x${count}`);
      return entries.length ? entries.join(" · ") : "-";
    }

    function summarizeRawMetricValues(values) {
      if (!values || typeof values !== "object") return "-";
      const scalarEntries = Object.entries(values)
        .filter(([_, value]) => value !== null && value !== undefined && value !== "" && !Array.isArray(value) && typeof value !== "object")
        .slice(0, 4)
        .map(([key, value]) => `${key}=${String(value)}`);
      if (scalarEntries.length) return scalarEntries.join(" · ");
      if (Array.isArray(values.rows)) return `${values.rows.length} row(s)`;
      return `${Object.keys(values).length} field(s)`;
    }

    function renderRawCp2kMetricItem(metric) {
      const title = metric?.what || metric?.metric_id || "Metric";
      const status = metric?.status ? ` [${metric.status}]` : "";
      const valueText = summarizeRawMetricValues(metric?.values || {});
      return renderRunKeyItem(`${title}${status}`, valueText);
    }

    function renderDiagnosticInterpretation(title, formula, explanation, conclusion) {
      if (!formula && !explanation && !conclusion) return "";
      const detailRows = [];
      if (explanation) detailRows.push(`<div class="muted">${escapeHtml(explanation)}</div>`);
      if (conclusion) detailRows.push(`<div>${escapeHtml(conclusion)}</div>`);
      const helpToggle = renderInfoToggle(detailRows.join(""), `${title} 说明`, {html: true, wide: true});
      return `
        <div class="run-reason-item">
          <div class="run-reason-head">
            <div class="run-summary-kicker">${escapeHtml(title)}</div>
            ${helpToggle}
          </div>
          ${formula ? `<div class="run-reason-formula">${escapeHtml(formula)}</div>` : ""}
        </div>
      `;
    }

    function diagnosticInterpretation(diag, sectionId) {
      if (!diag || typeof diag !== "object") return "";
      if (sectionId === "temperature") {
        const sigma = Number(diag.temperature?.theoretical_sigma_k || NaN);
        const delta = Number(diag.temperature?.average_delta_k || NaN);
        const observedSigma = Number(diag.temperature?.std_k || NaN);
        if (Number.isFinite(sigma) && sigma > 0 && Number.isFinite(delta)) {
          const ratio = delta / sigma;
          const sigmaRatio = Number.isFinite(observedSigma) ? observedSigma / sigma : NaN;
          let conclusion = "平均温度和目标温度基本一致。";
          if (ratio >= 3) conclusion = "平均温度偏离已经超过 3σ，属于明显异常。";
          else if (ratio >= 2) conclusion = "平均温度偏得比较明显，建议结合 Drift 和 SCF 一起看。";
          else if (ratio >= 1) conclusion = "平均温度有偏，但还不到特别严重的程度。";
          return renderDiagnosticInterpretation(
            "How To Read",
            `ΔT / σ ≈ ${formatNumeric(ratio, 2)}${Number.isFinite(sigmaRatio) ? ` · σ_obs / σ_theory ≈ ${formatNumeric(sigmaRatio, 2)}` : ""}`,
            "Reference 是目标温度，Theory Sigma 是理论正常波动尺度，Mean Delta 是生产阶段平均温度偏离目标的量。",
            conclusion,
          );
        }
      }
      if (sectionId === "energy") {
        const sigma = Number(diag.energy?.potential_sigma_au || NaN);
        const spike = Number(diag.energy?.potential_spike_au || NaN);
        const nveDrift = Number(diag.energy?.nve_energy_drift_mev_atom_ps || NaN);
        if (Number.isFinite(nveDrift)) {
          let conclusion = "NVE 漂移还在可接受范围内。";
          if (nveDrift > 2) conclusion = "NVE 总能漂移已经偏大，优先检查数值精度。";
          else if (nveDrift > 0.5) conclusion = "NVE 总能有点漂，建议继续关注。";
          return renderDiagnosticInterpretation(
            "How To Read",
            `drift ≈ ${formatNumeric(nveDrift, 3)} meV/atom/ps`,
            "NVE 下最关键的是总能漂移，不是势能本身。",
            conclusion,
          );
        }
        if (Number.isFinite(sigma) && sigma > 0 && Number.isFinite(spike)) {
          const ratio = spike / sigma;
          let conclusion = "势能很平稳，单步突跳还在正常波动里。";
          if (ratio >= 10) conclusion = "势能突跳已经非常明显，常见于坏力或结构突变。";
          else if (ratio >= 6) conclusion = "势能突跳偏大，建议结合 Temperature Spike 和 SCF 一起看。";
          return renderDiagnosticInterpretation(
            "How To Read",
            `ΔE_pot,max / σ_pot ≈ ${formatNumeric(ratio, 2)}`,
            "Pot Sigma 是正常势能波动尺度，Pot Spike 是相邻两步里最大的那次突跳。",
            conclusion,
          );
        }
      }
      if (sectionId === "pressure") {
        const delta = Number(diag.pressure?.target_delta || NaN);
        const sigma = Number(diag.pressure?.block_std || NaN);
        const ready = diag.pressure?.comparison_ready === true;
        if (!ready) {
          return renderDiagnosticInterpretation(
            "How To Read",
            "Target comparison unavailable",
            "这里看的是 block average，不看瞬时压力；如果 stress 文件单位不明，就不会直接和目标压力比较。",
            "当前只适合看趋势，不适合拿它做严格目标偏差判断。",
          );
        }
        if (Number.isFinite(delta) && Number.isFinite(sigma) && sigma > 0) {
          const ratio = delta / sigma;
          let conclusion = "block average 压力和目标还算一致。";
          if (ratio >= 3) conclusion = "block average 压力和目标偏得比较明显。";
          else if (ratio >= 2) conclusion = "block average 压力有偏，建议继续观察。";
          return renderDiagnosticInterpretation(
            "How To Read",
            `ΔP / σ_block ≈ ${formatNumeric(ratio, 2)}`,
            "NPT 下瞬时压力很吵，所以这里只比较分块平均压力和目标压力。",
            conclusion,
          );
        }
      }
      if (sectionId === "cell") {
        const drift = Number(diag.cell?.volume_drift_percent_per_ps || NaN);
        if (Number.isFinite(drift)) {
          let conclusion = "体积基本稳住了。";
          if (drift >= 0.1) conclusion = "体积还在持续漂，通常说明 cell 还没平衡。";
          else if (drift >= 0.05) conclusion = "体积还有点漂，建议继续观察。";
          return renderDiagnosticInterpretation(
            "How To Read",
            `volume drift ≈ ${formatNumeric(drift, 3)} %/ps`,
            "Volume Drift 看的是体积是否还在持续往一个方向走，不是单步噪声。",
            conclusion,
          );
        }
      }
      if (sectionId === "trajectory") {
        const anomalies = Number(diag.trajectory?.distance_anomaly_count || NaN);
        const distance = Number(diag.trajectory?.worst_distance_anomaly_angstrom || NaN);
        const threshold = Number(diag.trajectory?.worst_distance_threshold_angstrom || NaN);
        if (Number.isFinite(anomalies) && anomalies > 0 && Number.isFinite(distance) && Number.isFinite(threshold) && threshold > 0) {
          const ratio = distance / threshold;
          return renderDiagnosticInterpretation(
            "How To Read",
            `d / threshold ≈ ${formatNumeric(ratio, 2)} · worst pair ${String(diag.trajectory?.worst_distance_pair || "-")}`,
            "Trajectory 里的距离阈值是元素对自适应阈值，不是固定 1.0 Å。",
            "已经有 pair-specific 距离越线，应该立刻检查对应帧和结构。",
          );
        }
        if (Number.isFinite(Number(diag.trajectory?.window_frame_count || NaN))) {
          return renderDiagnosticInterpretation(
            "How To Read",
            `checked ${String(diag.trajectory?.window_frame_count || 0)} frame(s)`,
            "在线监控只扫最近窗口，不做全轨迹逐帧暴力检查。",
            "最近窗口里还没看到 pair-specific 距离越线。",
          );
        }
      }
      return "";
    }

    function buildAimdObservableSections(diag) {
      if (!diag || typeof diag !== "object" || !Object.keys(diag).length) return [];
      const sections = [];
      const ensemble = String(diag.ensemble || "").trim().toLowerCase();
      const addSection = (id, title, entries) => {
        const visible = entries.filter(([, value]) => hasDisplayValue(value));
        if (!visible.length) return;
        const preview = visible.slice(0, 3).map(([label, value]) => `${label}: ${String(value)}`).join(" · ");
        sections.push({
          id,
          label: title,
          summary: preview,
          content: `
            ${diagnosticInterpretation(diag, id)}
            ${renderRunKeyGridFromEntries(visible, "", {className: "run-key-grid-technical"})}
          `,
        });
      };
      const fmtList = (value) => Array.isArray(value) && value.length ? value.join(", ") : null;
      addSection("temperature", "Temperature", [
        ["Reference (K)", formatNumeric(diag.temperature?.reference_k, 3)],
        ["Theory Sigma (K)", formatNumeric(diag.temperature?.theoretical_sigma_k, 3)],
        ["Mean Delta (K)", formatNumeric(diag.temperature?.average_delta_k, 3)],
        ["Observed Sigma (K)", formatNumeric(diag.temperature?.std_k, 3)],
        ["Drift (K/ps)", formatNumeric(diag.temperature?.drift_k_per_ps, 3)],
        ["Spike (K)", formatNumeric(diag.temperature?.spike_k, 3)],
        ["Spike Step", diag.temperature?.spike_step],
        ["Production Points", diag.temperature?.production_points],
      ]);
      addSection("energy", "Energy", [
        ["Pot Sigma (a.u.)", formatNumeric(diag.energy?.potential_sigma_au, 6)],
        ["Pot Spike (a.u.)", formatNumeric(diag.energy?.potential_spike_au, 6)],
        ["Pot Spike Step", diag.energy?.potential_spike_step],
        ["Early/Late Delta (a.u.)", formatNumeric(diag.energy?.potential_early_late_delta_au, 6)],
        ["Conserved Drift (a.u.)", formatNumeric(diag.energy?.conserved_energy_total_drift_au, 6)],
        ["NVE Drift (meV/atom/ps)", formatNumeric(diag.energy?.nve_energy_drift_mev_atom_ps, 6)],
        ["Production Points", diag.energy?.production_points],
      ]);
      if (ensemble === "npt") {
        addSection("pressure", "Pressure", [
          ["Current", formatNumeric(diag.pressure?.pressure_current, 6)],
          ["Block Size", diag.pressure?.block_size],
          ["Block Mean", formatNumeric(diag.pressure?.block_mean, 6)],
          ["Block Sigma", formatNumeric(diag.pressure?.block_std, 6)],
          ["Target Delta", formatNumeric(diag.pressure?.target_delta, 6)],
          ["Blocks", diag.pressure?.block_count],
          ["Unit Hint", diag.pressure?.unit_hint],
          ["Target Compare", diag.pressure?.comparison_ready === false ? "unavailable (unknown stress unit)" : (diag.pressure?.comparison_ready === true ? "ready" : null)],
        ]);
      }
      if (ensemble === "npt") {
        addSection("cell", "Cell", [
          ["Volume Drift (%/ps)", formatNumeric(diag.cell?.volume_drift_percent_per_ps, 6)],
          ["Volume Sigma", formatNumeric(diag.cell?.volume_sigma, 6)],
          ["Volume Spike", formatNumeric(diag.cell?.volume_spike, 6)],
          ["Volume Spike Step", diag.cell?.volume_spike_step],
          ["Cubic Reference", diag.cell?.cubic_reference === true ? "yes" : (diag.cell?.cubic_reference === false ? "no" : null)],
          ["Length Asymmetry (%)", hasDisplayValue(diag.cell?.max_length_asymmetry_rel) ? formatNumeric((Number(diag.cell.max_length_asymmetry_rel) || 0) * 100, 4) : null],
          ["Length Asymmetry Step", diag.cell?.max_length_asymmetry_step],
          ["Angle Deviation (deg)", formatNumeric(diag.cell?.max_angle_deviation_deg, 4)],
          ["Angle Deviation Step", diag.cell?.max_angle_deviation_step],
        ]);
      }
      addSection("trajectory", "Trajectory", [
        ["Atom Count", diag.trajectory?.atom_count],
        ["Frames Scanned", diag.trajectory?.window_frame_count],
        ["Total Frames", diag.trajectory?.frame_count],
        ["Check Interval", diag.trajectory?.check_interval],
        ["Calibration Frames", diag.trajectory?.calibration_frame_count],
        ["Adaptive Threshold Pairs", diag.trajectory?.adaptive_threshold_count],
        ["Hard-Floor Pairs", diag.trajectory?.hard_floor_threshold_count],
        ["Distance Anomalies", diag.trajectory?.distance_anomaly_count],
        ["Anomaly Frames", diag.trajectory?.distance_anomaly_frame_count],
        ["Worst Pair", diag.trajectory?.worst_distance_pair],
        ["Worst Distance (Å)", formatNumeric(diag.trajectory?.worst_distance_anomaly_angstrom, 4)],
        ["Worst Threshold (Å)", formatNumeric(diag.trajectory?.worst_distance_threshold_angstrom, 4)],
        ["Worst Hard Floor (Å)", formatNumeric(diag.trajectory?.worst_distance_hard_floor_angstrom, 4)],
        ["Min Distance (Å)", formatNumeric(diag.trajectory?.min_distance_angstrom, 4)],
        ["Min Distance Step", diag.trajectory?.min_distance_step],
        ["Max Displacement (Å)", formatNumeric(diag.trajectory?.max_displacement_angstrom, 4)],
        ["Max Displacement Step", diag.trajectory?.max_displacement_step],
      ]);
      return sections;
    }

    function renderStructuredDiagnostics(diag, config = {}) {
      if (!diag || typeof diag !== "object" || !Array.isArray(diag.entries) || !diag.entries.length) return "";
      const sectionOrder = Array.isArray(config.sectionOrder) ? config.sectionOrder : [];
      const sectionLabels = config && typeof config.sectionLabels === "object" ? config.sectionLabels : {};
      const renderHowToRead = typeof config.renderHowToRead === "function" ? config.renderHowToRead : (() => "");
      const grouped = {};
      diag.entries.forEach((entry) => {
        const section = String(entry?.section || "other");
        if (!grouped[section]) grouped[section] = [];
        grouped[section].push(entry);
      });
      const orderedSections = [
        ...sectionOrder.filter((section) => Array.isArray(grouped[section]) && grouped[section].length),
        ...Object.keys(grouped).filter((section) => !sectionOrder.includes(section)),
      ];
      const sections = orderedSections.map((section) => {
        const entries = grouped[section];
        const preview = entries.slice(0, 2).map((entry) => `${entry.title}: ${entry.summary || entry.conclusion || "-"}`).join(" · ");
        const howToRead = renderHowToRead(section, entries, diag) || "";
        const cards = entries.map((entry) => `
          <div class="run-reason-item">
            <div class="run-reason-head">
              <div>
                <div class="run-summary-kicker">${escapeHtml(formatWhyStatus(String(entry.status || "watch")))}</div>
                <div style="font-weight:700; line-height:1.5;">${escapeHtml(String(entry.title || "-"))}</div>
              </div>
              ${renderInfoToggle([
                entry.summary ? `<div>${escapeHtml(String(entry.summary))}</div>` : "",
                entry.evidence ? `<div class="muted"><strong>Evidence:</strong> ${escapeHtml(String(entry.evidence))}</div>` : "",
                entry.conclusion ? `<div class="muted">${escapeHtml(String(entry.conclusion))}</div>` : "",
                entry.suggestion ? `<div class="muted" style="white-space:pre-line;"><strong>Suggested:</strong> ${escapeHtml(String(entry.suggestion))}</div>` : "",
              ].filter(Boolean).join(""), `${String(entry.title || "诊断")} 说明`, {html: true, wide: true})}
            </div>
          </div>
        `).join("");
        return {
          id: section,
          label: sectionLabels[section] || section,
          summary: preview,
          content: `<div class="run-reason-list">${howToRead}${cards}</div>`,
        };
      });
      if (!sections.length) return "";
      const activeTab = getRunDiagnosticsTab(sections[0].id, sections);
      return renderDiagnosticsTabs(sections, activeTab);
    }

    function renderAimdDiagnostics(diag) {
      return renderStructuredDiagnostics(diag, {
        sectionOrder: ["temperature", "energy", "pressure", "cell", "trajectory", "other"],
        sectionLabels: {
          temperature: "Temperature",
          energy: "Energy",
          pressure: "Pressure",
          cell: "Cell",
          trajectory: "Trajectory",
          other: "Other",
        },
      });
    }

    function renderNonAimdScfHowToRead(diag, electronicProgress) {
      const entries = Array.isArray(diag?.entries) ? diag.entries.filter((entry) => entry?.section === "scf") : [];
      if (!entries.length) return "";
      const currentIter = Number(electronicProgress?.scf_iteration || NaN);
      const method = String(electronicProgress?.scf_method || electronicProgress?.last_scf_method || "").trim().toUpperCase();
      const running = String(electronicProgress?.last_scf_status || "").trim().toLowerCase() === "running";
      const primary = entries[0];
      if (running && Number.isFinite(currentIter) && currentIter > 0) {
        return renderDiagnosticInterpretation(
          "How To Read",
          `${method || "SCF"} still in progress · current iter ≈ ${formatNumeric(currentIter, 0)}`,
          "SCF 区先判断求解器类型，再看完整 SCF 块内部的能量/密度变化模式。当前这个块还没结束时，只给早期预警，不提前下最终故障结论。",
          "现在主要看这一块能不能顺利收敛结束；如果后续多个离子步重复出现同样模式，再把它当成需要调参的稳定诊断。",
        );
      }
      return renderDiagnosticInterpretation(
        "How To Read",
        `${method || "SCF"} · ${String(primary?.title || "-")}`,
        "这里显示的是已经根据 solver 类型、块内变化模式和参数上下文整理过的 SCF 诊断结论，不是原始 monitor 键值。",
        String(primary?.conclusion || primary?.summary || ""),
      );
    }

    function renderNonAimdDiagnostics(diag, context = {}) {
      return renderStructuredDiagnostics(diag, {
        sectionOrder: ["scf", "geometry", "cell", "other"],
        sectionLabels: {
          scf: "SCF",
          geometry: "Geometry",
          cell: "Cell",
          other: "Other",
        },
        renderHowToRead: (section) => {
          if (section === "scf") return renderNonAimdScfHowToRead(diag, context.electronicProgress);
          if (section === "geometry" || section === "cell") {
            return renderOptimizationHowToRead(context.ionicProgress, context.curves, Boolean(context.cellOptTask));
          }
          return "";
        },
      });
    }

    function analysisFileUrl(runId, kind, name) {
      const params = new URLSearchParams();
      params.set("kind", kind);
      if (name) params.set("name", name);
      return `/api/runs/${encodeURIComponent(runId)}/analysis-file?${params.toString()}`;
    }

    function renderAnalysisLinks(runId, mapping, kind) {
      const entries = Object.entries(mapping || {});
      if (!entries.length) return "<div class='muted'>No files yet.</div>";
      return `<div class="run-key-grid">${entries.map(([name, path]) => `
        <div class="run-key-item">
          <span class="form-label">${escapeHtml(name)}</span>
          <div class="run-key-value">
            <a href="${escapeHtml(analysisFileUrl(runId, kind, name))}" target="_blank" rel="noreferrer">${escapeHtml(String(path || "").split("/").pop() || path || name)}</a>
          </div>
          <div class="muted" style="font-size:12px; margin-top:6px;">${escapeHtml(String(path || "-"))}</div>
        </div>
      `).join("")}</div>`;
    }

    function renderAnalysisSection(runId, analysis) {
      const summary = analysis?.summary || {};
      const summaryMetrics = summary?.summary_metrics || {};
      const metricEntries = Object.entries(summaryMetrics || {});
      const summaryPath = analysis?.summary_path || "";
      const tablePaths = analysis?.table_paths || {};
      const plotPaths = analysis?.plot_paths || {};
      const plotEntries = Object.entries(plotPaths);
      const summaryMetricsHtml = metricEntries.length
        ? `<div class="run-key-grid">${metricEntries.map(([key, value]) => renderRunKeyItem(key, String(value ?? "-"))).join("")}</div>`
        : `<div class="muted">No summary metrics yet.</div>`;
      const summaryLinkHtml = summaryPath
        ? `<div class="form-group"><span class="form-label">Summary JSON</span><div class="run-key-value"><a href="${escapeHtml(analysisFileUrl(runId, "summary"))}" target="_blank" rel="noreferrer">${escapeHtml(String(summaryPath).split("/").pop() || "summary.json")}</a></div><div class="muted" style="font-size:12px; margin-top:6px;">${escapeHtml(summaryPath)}</div></div>`
        : `<div class="muted">No summary file yet.</div>`;
      const plotsPreviewHtml = plotEntries.length
        ? `<div class="run-chart-stack">${plotEntries.map(([name, path]) => `
            <div class="glass-panel" style="padding:12px;">
              <div class="run-summary-kicker">${escapeHtml(name)}</div>
              <div class="run-detail-meta-line" style="margin-bottom:10px;"><a href="${escapeHtml(analysisFileUrl(runId, "plot", name))}" target="_blank" rel="noreferrer">${escapeHtml(String(path || "").split("/").pop() || name)}</a></div>
              <img src="${escapeHtml(analysisFileUrl(runId, "plot", name))}" alt="${escapeHtml(name)}" style="width:100%; border-radius:12px; border:1px solid rgba(148,163,184,0.2);" />
            </div>
          `).join("")}</div>`
        : `<div class="muted">No plot outputs yet.</div>`;
      const content = `
        ${summaryLinkHtml}
        ${summaryMetricsHtml}
        ${renderRunDetailSection("analysis-tables-inner", "Tables", "Structured tables exported by the analysis pipeline.", renderAnalysisLinks(runId, tablePaths, "table"), false)}
        ${renderRunDetailSection("analysis-plots-inner", "Plots", "PNG outputs generated from task_spec.post_analysis.", plotsPreviewHtml, false)}
      `;
      return renderRunDetailSection("analysis", "Analysis", summaryPath ? "Summary, tables, and generated figures." : "No analysis outputs yet.", content, false);
    }

    function renderRunDetailSection(sectionId, title, summary, content, defaultOpen = false, tier = "") {
      const open = isRunDetailSectionOpen(sectionId, defaultOpen);
      const tierClass = tier ? ` run-detail-section-${tier}` : "";
      return `
        <section class="run-detail-section${tierClass}${open ? "" : " collapsed"}" data-section-id="${escapeHtml(sectionId)}">
          <button class="run-detail-section-toggle" type="button" data-run-detail-action="toggle-section" data-section-id="${escapeHtml(sectionId)}" aria-expanded="${open ? "true" : "false"}">
            <span class="run-detail-section-heading">
              <strong>${escapeHtml(title)}</strong>
              ${summary ? `<span class="run-detail-section-meta">${escapeHtml(summary)}</span>` : ""}
            </span>
            <span class="run-detail-section-indicator">${open ? "收起" : "展开"}</span>
          </button>
          <div class="run-detail-section-body">${content}</div>
        </section>
      `;
    }

    function activeRetryEditor(runId) {
      return state.retryEditor && state.retryEditor.runId === runId ? state.retryEditor : null;
    }

    function renderRetryEditor(runId) {
      const editor = activeRetryEditor(runId);
      if (!editor) return "";
      const restartPointOptions = Array.isArray(editor.candidate_restart_points) && editor.candidate_restart_points.length
        ? editor.candidate_restart_points
        : (editor.candidate_restart_files || []).map((item) => ({name: item, label: item}));
      const restartOptions = [`<option value="">Auto</option>`]
        .concat(restartPointOptions.map((item) => {
          const name = String(item?.name || "");
          const label = String(item?.label || name || "");
          return `<option value="${escapeHtml(name)}"${String(editor.selected_restart_file || "") === name ? " selected" : ""}>${escapeHtml(label)}</option>`;
        }))
        .join("");
      const wfnOptions = [`<option value="">Auto</option>`]
        .concat((editor.candidate_wfn_files || []).map((item) => `<option value="${escapeHtml(item)}"${String(editor.selected_wfn_file || "") === String(item) ? " selected" : ""}>${escapeHtml(item)}</option>`))
        .join("");
      const editorForm = `
        <div class="run-import-grid">
          <div class="form-group">
            <span class="form-label">Retry Reason</span>
            <div class="run-key-value">${escapeHtml(retryReasonLabel(String(editor.retry_reason || "")) || "-")}</div>
          </div>
          <div class="form-group">
            <span class="form-label">Policy</span>
            <div class="run-key-value">${escapeHtml(String(editor.retry_policy || "-"))}</div>
          </div>
          <div class="form-group">
            <span class="form-label">Queue</span>
            <input class="input-control" type="text" data-retry-editor-field="queue" value="${escapeHtml(String(editor.queue || ""))}">
          </div>
          <div class="form-group">
            <span class="form-label">PPN</span>
            <input class="input-control" type="number" step="1" data-retry-editor-field="ppn" value="${escapeHtml(String(editor.ppn ?? ""))}">
          </div>
          <div class="form-group">
            <span class="form-label">Walltime</span>
            <input class="input-control" type="text" data-retry-editor-field="walltime" value="${escapeHtml(String(editor.walltime || ""))}">
          </div>
          <div class="form-group">
            <span class="form-label">Retry Action</span>
            <select class="input-control" data-retry-editor-field="retry_action_type">
              <option value="resume_exact"${String(editor.retry_action_type || "") === "resume_exact" ? " selected" : ""}>resume_exact</option>
              <option value="resume_warm"${String(editor.retry_action_type || "") === "resume_warm" ? " selected" : ""}>resume_warm</option>
              <option value="rerun_fresh"${String(editor.retry_action_type || "") === "rerun_fresh" ? " selected" : ""}>rerun_fresh</option>
            </select>
          </div>
          <div class="form-group">
            <span class="form-label">Restart File</span>
            <select class="input-control" data-retry-editor-field="selected_restart_file">${restartOptions}</select>
          </div>
          <div class="form-group">
            <span class="form-label">Resume Step</span>
            <input class="input-control" type="number" min="1" step="1" data-retry-editor-field="selected_resume_step" value="${escapeHtml(String(editor.selected_resume_step ?? ""))}">
          </div>
          <div class="form-group">
            <span class="form-label">WFN File</span>
            <select class="input-control" data-retry-editor-field="selected_wfn_file">${wfnOptions}</select>
          </div>
        </div>
        ${editor.user_message ? `<div class="run-reason-item" style="margin-top: 12px;">${escapeHtml(String(editor.user_message))}</div>` : ""}
        <div class="run-detail-meta-line" style="margin: 12px 0;">除 input.inp 外，其余 run 目录内容按现有 retry/restart 流复用；如果改了恢复方式、backup step 或 restart 文件，请先点“重新生成重试输入”。</div>
        <div class="form-group">
          <span class="form-label">Retry input.inp</span>
          <textarea class="input-control" rows="24" data-retry-editor-field="input_text" style="font-family: ui-monospace, SFMono-Regular, Menlo, monospace;">${escapeHtml(String(editor.input_text || ""))}</textarea>
        </div>
        <div class="submit-actions">
          <button class="button" type="button" data-run-detail-action="retry-editor-refresh" data-run-id="${escapeHtml(encodeDataValue(runId))}">重新生成重试输入</button>
          <button class="button primary" type="button" data-run-detail-action="retry-editor-save" data-run-id="${escapeHtml(encodeDataValue(runId))}">保存重试申请</button>
          <button class="button" type="button" data-run-detail-action="retry-editor-cancel" data-run-id="${escapeHtml(encodeDataValue(runId))}">取消</button>
        </div>
      `;
      return renderRunDetailSection("retry-editor", "Retry Prepare", "手动确认并修改本次重试的 input.inp / 资源 / 恢复方式。", editorForm, true);
    }

    function renderRunDetailTabs(tabs, activeTabId) {
      if (!Array.isArray(tabs) || !tabs.length) return "";
      const active = tabs.find(item => item.id === activeTabId) || tabs[0];
      const summaryToggle = active.summary ? renderInfoToggle(active.summary, `${active.label} 说明`) : "";
      const buttons = tabs.map((item) => `
        <button
          class="run-detail-tab${item.id === active.id ? " active" : ""}"
          type="button"
          data-run-detail-action="select-detail-tab"
          data-tab-id="${escapeHtml(item.id)}"
        >${escapeHtml(item.label)}</button>
      `).join("");
      return `
        <div class="run-detail-tabs">
          <div class="run-detail-tab-bar">${buttons}</div>
          <div class="run-detail-tab-panel">
            <div class="run-detail-tab-head">
              <div class="run-summary-kicker">${escapeHtml(active.label)}</div>
              ${summaryToggle}
            </div>
            ${active.content}
          </div>
        </div>
      `;
    }

    function renderDiagnosticsTabs(tabs, activeTabId) {
      if (!Array.isArray(tabs) || !tabs.length) return "";
      const active = tabs.find(item => item.id === activeTabId) || tabs[0];
      const summaryToggle = active.summary ? renderInfoToggle(active.summary, `${active.label} 说明`) : "";
      const buttons = tabs.map((item) => `
        <button
          class="run-detail-tab${item.id === active.id ? " active" : ""}"
          type="button"
          data-run-detail-action="select-diagnostics-tab"
          data-tab-id="${escapeHtml(item.id)}"
        >${escapeHtml(item.label)}</button>
      `).join("");
      return `
        <div class="run-detail-tabs">
          <div class="run-detail-tab-bar">${buttons}</div>
          <div class="run-detail-tab-panel">
            <div class="run-detail-tab-head">
              <div class="run-summary-kicker">${escapeHtml(active.label)}</div>
              ${summaryToggle}
            </div>
            ${active.content}
          </div>
        </div>
      `;
    }

    function renderElectronicTabs(tabs, activeTabId) {
      if (!Array.isArray(tabs) || !tabs.length) return "";
      const active = tabs.find(item => item.id === activeTabId) || tabs[0];
      const summaryToggle = active.summary ? renderInfoToggle(active.summary, `${active.label} 说明`) : "";
      const buttons = tabs.map((item) => `
        <button
          class="run-detail-tab${item.id === active.id ? " active" : ""}"
          type="button"
          data-run-detail-action="select-electronic-tab"
          data-tab-id="${escapeHtml(item.id)}"
        >${escapeHtml(item.label)}</button>
      `).join("");
      return `
        <div class="run-detail-tabs">
          <div class="run-detail-tab-bar">${buttons}</div>
          <div class="run-detail-tab-panel">
            <div class="run-detail-tab-head">
              <div class="run-summary-kicker">${escapeHtml(active.label)}</div>
              ${summaryToggle}
            </div>
            ${active.content}
          </div>
        </div>
      `;
    }

    function renderRunDetail(detail) {
      const run = detail.run || {};
      const analysis = run.analysis || {};
      const cp2kMeta = (run.manifest || {}).cp2k || {};
      const shownStatus = displayRunStatus(run.status);
      const live = detail.live_monitor || {};
      const hasLive = Boolean(live && Object.keys(live).length);
      const stepMetrics = Array.isArray(detail.step_metrics) ? detail.step_metrics : [];
      const curves = detail.live_curves || {};
      const approvals = Array.isArray(detail.approvals) ? detail.approvals : [];
      const pending = approvals.find(item => item.status === "pending");
      const retryAssessment = run.retry_assessment && typeof run.retry_assessment === "object" ? run.retry_assessment : {};
      const attempts = Array.isArray(detail.attempts || run.attempts) ? (detail.attempts || run.attempts) : [];
      const currentAttemptIndex = Number(detail.current_attempt_index ?? run.current_attempt_index ?? 0);
      const currentAttempt = (run.current_attempt && typeof run.current_attempt === "object")
        ? run.current_attempt
        : (attempts.find(item => Number(item?.attempt_index) === currentAttemptIndex) || {});
      const pendingRetryPayload = pending?.action === "retry" && pending?.payload && typeof pending.payload === "object"
        ? pending.payload
        : {};
      const actionButtons = [];
      const encodedRunId = escapeHtml(encodeDataValue(run.run_id));
      const encodedAttemptIndex = escapeHtml(encodeDataValue(String(currentAttemptIndex)));
      const deletedAttempts = Array.isArray(detail.deleted_attempts || run.deleted_attempts) ? (detail.deleted_attempts || run.deleted_attempts) : [];
      const finalSyncState = currentAttempt.final_sync_state || run.final_sync_state || "not_started";
      const finalSyncLabel = finalSyncStateLabel(String(finalSyncState || ""));
      if (pending?.action === "submit") actionButtons.push(`<button class="button primary" data-run-detail-action="approve" data-run-id="${encodedRunId}" data-attempt-index="${encodedAttemptIndex}" data-approval-action="submit">批准提交</button>`);
      if (pending?.action === "retry") actionButtons.push(`<button class="button primary" data-run-detail-action="approve" data-run-id="${encodedRunId}" data-attempt-index="${encodedAttemptIndex}" data-approval-action="retry">批准重试</button>`);
      if (pending?.action === "retry") actionButtons.push(
        `<button class="button" data-run-detail-action="request-retry" data-run-id="${encodedRunId}" data-attempt-index="${encodedAttemptIndex}" data-run-queue="${escapeHtml(encodeDataValue(String(pendingRetryPayload.queue ?? run.queue ?? "")))}" data-run-ppn="${escapeHtml(encodeDataValue(String(pendingRetryPayload.ppn ?? (run.ppn == null ? "" : run.ppn))))}" data-run-walltime="${escapeHtml(encodeDataValue(String(pendingRetryPayload.walltime ?? run.walltime ?? "")))}">编辑重试申请</button>`
      );
      if (pending?.action === "retry") actionButtons.push(`<button class="button danger" data-run-detail-action="withdraw-retry" data-run-id="${encodedRunId}" data-attempt-index="${encodedAttemptIndex}">撤销重试申请</button>`);
      if (!pending && retryAssessment?.retry_policy && ["direct_retry", "cancel_then_retry"].includes(String(retryAssessment.retry_policy))) {
        actionButtons.push(
          `<button class="button primary" data-run-detail-action="request-retry" data-run-id="${encodedRunId}" data-attempt-index="${encodedAttemptIndex}" data-run-queue="${escapeHtml(encodeDataValue(run.queue || ""))}" data-run-ppn="${escapeHtml(encodeDataValue(run.ppn == null ? "" : String(run.ppn)))}" data-run-walltime="${escapeHtml(encodeDataValue(run.walltime || ""))}">申请重试</button>`
        );
      }
      if (String(run.software || "").toLowerCase() === "cp2k" && (run.status === "completed" || Object.keys(analysis || {}).length)) {
        actionButtons.push(`<button class="button" data-run-detail-action="analyze" data-run-id="${encodedRunId}" data-attempt-index="${encodedAttemptIndex}">${analysis?.summary_path ? "刷新分析" : "运行分析"}</button>`);
      }
      if (!["completed", "cancelled", "cancelling"].includes(run.status)) actionButtons.push(`<button class="button" data-run-detail-action="cancel" data-run-id="${encodedRunId}">取消任务</button>`);
      actionButtons.push(`<button class="button danger" data-run-detail-action="delete-attempt" data-run-id="${encodedRunId}" data-attempt-index="${encodedAttemptIndex}">删除本次尝试</button>`);
      const healthDecision = live.health_decision && typeof live.health_decision === "object" ? live.health_decision : {};
      const electronicProgress = live.electronic_progress && typeof live.electronic_progress === "object" ? live.electronic_progress : {};
      const ionicProgress = live.ionic_progress && typeof live.ionic_progress === "object" ? live.ionic_progress : {};
      const artifactReadiness = live.artifact_readiness && typeof live.artifact_readiness === "object" ? live.artifact_readiness : {};
      const vibrationalTask = String(live.task_family || "") === "vibrational_analysis";
      const cellOptTask = String(cp2kMeta.task_id || "").startsWith("cell_opt_");
      const hasMeaningfulElectronicDetail = Boolean(
        hasDisplayValue(electronicProgress.scf_iteration)
        || hasDisplayValue(electronicProgress.scf_iteration_limit)
        || hasDisplayValue(electronicProgress.last_scf_status)
        || hasDisplayValue(electronicProgress.inner_scf_max_hit_count)
        || hasDisplayValue(electronicProgress.last_inner_loop_max_steps)
        || hasDisplayValue(electronicProgress.near_max_scf_ratio)
        || hasDisplayValue(electronicProgress.scf_cycle_count)
        || hasDisplayValue(electronicProgress.scf_iteration_mean)
        || hasDisplayValue(electronicProgress.last_scf_mode)
        || hasDisplayValue(electronicProgress.scf_not_converged_steps)
        || hasDisplayValue(electronicProgress.scf_iteration_outlier_steps)
        || hasDisplayValue(electronicProgress.scf_mode_counts)
        || hasDisplayValue(electronicProgress.scf_late_rise_detected)
      );
      const whyItems = Array.isArray(healthDecision.why_items) ? healthDecision.why_items : [];
      const reasons = Array.isArray(healthDecision.reasons) && healthDecision.reasons.length
        ? healthDecision.reasons
        : (Array.isArray(live.reasons) ? live.reasons : []);
      const structuredMetrics = Array.isArray(live.key_metrics) ? live.key_metrics : [];
      const diagnosticMetricExclusions = new Set([
        "artifact_readiness",
        "cp2k_monitor_status",
        "energy",
        "ensemble",
        "estimated_core_hours",
        "last_output_update_at",
        "opt_step",
        "run_type",
        "scf_iteration",
        "scf_warning_count_recent",
        "simulated_time",
        "temperature",
      ]);
      const diagnosticMetrics = structuredMetrics.filter((metric) => !diagnosticMetricExclusions.has(String(metric?.key || "").trim()));
      const artifacts = Array.isArray(live.artifacts) ? live.artifacts : [];
      const supportsLiveCurves = Boolean(live.supports_live_curves);
      const supportsStepMetrics = Boolean(live.supports_step_metrics);
      const geometryOptimizationTask = String(live.task_family || "") === "geometry_optimization";
      const curveSpecs = [
        {key: "energy_points", title: "Energy vs Step", color: "var(--progress-main-color)", unit: "a.u.", digits: 6, xLabel: "step"},
        {key: "temperature_points", title: "Temperature vs Step", color: "var(--progress-runtime-color)", unit: "K", digits: 2, xLabel: "step"},
        {key: "max_force_points", title: "Max Force vs Step", color: "#be123c", unit: "Ha/Bohr", digits: 6, xLabel: "step"},
        {key: "rms_force_points", title: "RMS Force vs Step", color: "#e11d48", unit: "Ha/Bohr", digits: 6, xLabel: "step"},
        {key: "max_gradient_points", title: "Max Gradient vs Step", color: "#1d4ed8", unit: "Ha/Bohr", digits: 6, xLabel: "step"},
        {key: "rms_gradient_points", title: "RMS Gradient vs Step", color: "#2563eb", unit: "Ha/Bohr", digits: 6, xLabel: "step"},
        {key: "max_displacement_points", title: "Max Step Size vs Step", color: "#7c3aed", unit: "bohr", digits: 6, xLabel: "step"},
        {key: "rms_displacement_points", title: "RMS Step Size vs Step", color: "#8b5cf6", unit: "bohr", digits: 6, xLabel: "step"},
        {key: "stress_or_pressure_points", title: "Stress / Pressure vs Step", color: "var(--progress-main-color)", unit: "arb.", digits: 6, xLabel: "step"},
        {key: "volume_points", title: "Volume vs Step", color: "#92400e", unit: "arb.", digits: 4, xLabel: "step"},
        {key: "scf_iteration_points", title: "SCF 迭代数 vs 步号", color: "#0ea5e9", unit: "iter", digits: 0, xLabel: "step"},
        {key: "latest_scf_energy_points", title: "最近一轮 SCF 能量 vs 迭代", color: "#0284c7", unit: "a.u.", digits: 8, xLabel: "iter"},
        {key: "latest_scf_density_change_points", title: "最近一轮密度变化 vs 迭代", color: "#0369a1", unit: "delta", digits: 8, xLabel: "iter"},
      ];
      const curveCharts = curveSpecs
        .filter((spec) => !(
          geometryOptimizationTask
          && ["energy_points", "max_displacement_points", "rms_displacement_points", "max_gradient_points", "rms_gradient_points"].includes(spec.key)
        ))
        .filter((spec) => Array.isArray(curves[spec.key]) && curves[spec.key].length >= 2)
        .map((spec) => renderTrendChart(curves[spec.key], spec));
      const curveChartsHtml = curveCharts.length
        ? `<div class="run-chart-stack">${curveCharts.join("")}</div>`
        : `<div class="muted">No live curve data yet.</div>`;
      const liveHealthState = healthDecision.health_state || live.health_state;
      const liveRecommendation = healthDecision.recommendation || live.recommendation;
      const liveHealthMessage = healthDecision.health_message || live.health_message;
      const bannerStyle = decisionBannerStyle(liveHealthState);
      const recommendationText = hasLive ? recommendationLabel(liveRecommendation) : "暂无实时监测数据";
      const healthText = hasLive
        ? `${liveHealthState || "-"}${liveHealthMessage ? ` · ${liveHealthMessage}` : ""}`
        : "当前只显示任务元数据和操作。";
      const reasonsHtml = reasons.length
        ? `<div class="run-reason-list">${reasons.map(item => `<div class="run-reason-item">${escapeHtml(String(item))}</div>`).join("")}</div>`
        : "<div class='muted'>No structured reasons yet.</div>";
      const progressNoteHtml = (
        hasLive
        && ["stalled", "watch", "warning", "failed"].includes(String(liveHealthState || "").toLowerCase())
        && hasDisplayValue(live.last_progress_at)
      )
        ? `<div class="run-reason-item">${
            String(liveHealthState || "").toLowerCase() === "stalled"
              ? `No progress since ${escapeHtml(formatTimestamp(live.last_progress_at))}`
              : `Last progress seen at ${escapeHtml(formatTimestamp(live.last_progress_at))}`
          }</div>`
        : "";
      const derivedProgressKind = ionicProgress.available
        ? "steps"
        : (electronicProgress.available ? "iterations" : (artifactReadiness.available ? "artifacts" : "none"));
      const progressKind = live.progress_kind || derivedProgressKind;
      const progressLabel = live.progress_label || "Progress";
      const progressUnit = live.progress_unit || (
        progressKind === "steps" ? "step" : (progressKind === "iterations" ? "iter" : (progressKind === "artifacts" ? "file" : ""))
      );
      const progressCurrent = progressKind === "steps"
        ? (live.progress_current ?? ionicProgress.current_step ?? null)
        : (progressKind === "iterations"
          ? (live.progress_current ?? electronicProgress.scf_iteration ?? null)
          : (progressKind === "artifacts"
            ? (live.progress_current ?? artifactReadiness.required_ready_count ?? artifactReadiness.ready_count ?? null)
            : (live.progress_current
              ?? ionicProgress.current_step
              ?? electronicProgress.scf_iteration
              ?? artifactReadiness.required_ready_count
              ?? artifactReadiness.ready_count
              ?? null)));
      const progressTotal = progressKind === "steps"
        ? (live.progress_total ?? ionicProgress.target_steps ?? null)
        : (progressKind === "iterations"
          ? (live.progress_total ?? electronicProgress.scf_iteration_limit ?? null)
          : (progressKind === "artifacts"
            ? (live.progress_total ?? artifactReadiness.required_count ?? null)
            : (live.progress_total
              ?? ionicProgress.target_steps
              ?? electronicProgress.scf_iteration_limit
              ?? artifactReadiness.required_count
              ?? null)));
      const progressPercent = Number(progressKind === "steps"
        ? (live.progress_percent ?? ionicProgress.progress_percent ?? 0)
        : (progressKind === "iterations"
          ? (live.progress_percent ?? electronicProgress.progress_percent ?? 0)
          : (progressKind === "artifacts"
            ? (live.progress_percent ?? artifactReadiness.progress_percent ?? 0)
            : (live.progress_percent
              ?? ionicProgress.progress_percent
              ?? electronicProgress.progress_percent
              ?? artifactReadiness.progress_percent
              ?? 0))));
      const stepFraction = progressPercent / 100;
      const progressPrimary = progressKind === "none"
        ? "No structured progress"
        : `${progressCurrent ?? "-"} / ${progressTotal ?? "-"}${progressUnit ? ` ${progressUnit}${Number(progressTotal) === 1 ? "" : "s"}` : ""}`;
      const progressSecondary = progressKind === "steps" && (ionicProgress.timestep_fs ?? live.timestep_fs)
        ? `${formatSimulationTimeFs(ionicProgress.simulated_time_current_fs ?? live.simulated_time_current_fs)} / ${formatSimulationTimeFs(ionicProgress.simulated_time_target_fs ?? live.simulated_time_target_fs)}`
        : (Number.isFinite(progressPercent) && progressPercent > 0 ? `${formatNumeric(progressPercent, 1)}%` : (live.phase_label || "Waiting for progress signal"));
      const mainProgressKind = progressKind === "steps"
        ? "ionic"
        : (progressKind === "iterations" ? "electronic" : (progressKind === "artifacts" ? "artifacts" : "none"));
      const mainProgressTitle = mainProgressKind === "ionic"
        ? (vibrationalTask ? "Displacement Progress" : "Ionic Progress")
        : (mainProgressKind === "electronic" ? "电子收敛进度" : (mainProgressKind === "artifacts" ? "Artifact Readiness" : "Main Progress"));
      const mainProgressMeta = /^-?\\d+(?:\\.\\d+)?%$/.test(String(progressSecondary || "").trim())
        ? ""
        : `${mainProgressTitle} · ${progressSecondary}`;
      const mainProgressSummary = "";
      const runtimeTotal = Number(live.estimated_total_runtime_seconds || 0);
      const runtimeRemaining = Number(live.estimated_remaining_seconds || 0);
      const runtimeElapsed = runtimeTotal > 0 ? Math.max(runtimeTotal - runtimeRemaining, 0) : null;
      const runtimeFraction = runtimeTotal > 0 ? runtimeElapsed / runtimeTotal : 0;
      const runtimePrimary = runtimeTotal > 0
        ? `${formatSeconds(runtimeElapsed)} / ${formatSeconds(runtimeTotal)}`
        : (live.phase_label || shownStatus);
      const runtimeSecondary = runtimeTotal > 0
        ? `ETA ${formatSeconds(live.estimated_remaining_seconds)}`
        : `${live.monitor_title || "Structured monitor"} · ${live.task_family || "generic"}`;
      const projectName = run.project_name || run.task_group_label || run.job_name || run.run_id;
      const headerTitle = run.job_name || run.run_id;
      const jobLabel = run.job_id || "-";
      const queueLabel = `${run.queue || "-"} / ${String(run.ppn || "-")}`;
      const updatedAt = formatTimestamp(run.updated_at || live.last_progress_at || run.created_at);
      const createdAt = formatTimestamp(run.created_at);
      const approvalLabel = pending ? `Pending: ${pending.action === "retry" ? "Retry" : "Submit"}` : "No Pending Approval";
      const importedLabel = run.is_imported ? "Yes" : "No";
      const artifactSummary = artifactReadiness.required_count != null
        ? `${artifactReadiness.required_ready_count ?? artifactReadiness.ready_count ?? 0} / ${artifactReadiness.required_count} ready`
        : (artifacts.length
          ? `${artifacts.filter(item => item.ready).length} / ${artifacts.filter(item => !item.optional).length || artifacts.length} ready`
          : "No structured artifacts");
      const schedulerPrimary = String(live.scheduler_state || run.status || "-").replace(/_/g, " ");
      const mobileBackButton = state.mobileMode
        ? `<button class="button small" type="button" data-run-detail-action="back-to-list">返回列表</button>`
        : "";

      const summaryCards = [
        `
          <div class="run-summary-card run-summary-card-hero" style="background:${bannerStyle.bg}; border-color:${bannerStyle.border}; color:${bannerStyle.text}">
            <div class="run-summary-kicker">Recommendation</div>
            <div class="run-summary-value">${escapeHtml(recommendationText)}</div>
            <div class="run-summary-meta">${escapeHtml(healthText)}</div>
          </div>
        `,
        `
          <div class="run-summary-card">
            <div class="run-summary-kicker">Main Progress</div>
            <div class="run-summary-value">${escapeHtml(progressPrimary)}</div>
            ${progressKind === "none" ? "" : `<div class="run-summary-meta">${escapeHtml(formatNumeric(progressPercent, 1))}%</div>`}
            ${progressKind === "none" ? "" : `<div style="height:6px; border-radius:999px; background:var(--progress-track-bg); overflow:hidden"><div style="height:100%; width:${Math.max(0, Math.min(100, Number.isFinite(stepFraction) ? stepFraction * 100 : 0)).toFixed(2)}%; background:var(--progress-main-color); border-radius:999px"></div></div>`}
          </div>
        `,
        `
          <div class="run-summary-card">
            <div class="run-summary-kicker">${runtimeTotal > 0 ? "Runtime / ETA" : "Current Phase"}</div>
            <div class="run-summary-value">${escapeHtml(runtimePrimary)}</div>
            ${runtimeTotal > 0 ? `<div class="run-summary-meta">${escapeHtml("ETA " + formatSeconds(live.estimated_remaining_seconds))}</div>` : ""}
            ${runtimeTotal > 0 ? `<div style="height:6px; border-radius:999px; background:var(--progress-track-bg); overflow:hidden"><div style="height:100%; width:${Math.max(0, Math.min(100, Number.isFinite(runtimeFraction) ? runtimeFraction * 100 : 0)).toFixed(2)}%; background:var(--progress-runtime-color); border-radius:999px"></div></div>` : ""}
          </div>
        `,
        `
          <div class="run-summary-card">
            <div class="run-summary-kicker">Scheduler</div>
            <div class="run-summary-value">${escapeHtml(schedulerPrimary || "-")}</div>
            <div class="run-summary-meta">${escapeHtml(`Job ${jobLabel} · Queue / PPN ${queueLabel}`)}</div>
            <div class="run-summary-meta">${escapeHtml(`Updated ${updatedAt}`)}</div>
          </div>
        `,
      ].join("");

      const metadataContent = `
        <div class="run-key-grid run-meta-grid">
          ${renderRunKeyItem("Run ID", run.run_id || "-")}
          ${renderRunKeyItem("当前尝试", String(currentAttemptIndex))}
          ${renderRunKeyItem("监控器", live.monitor_title || "-")}
          ${renderRunKeyItem("任务类型", live.run_type || "-")}
          ${renderRunKeyItem("系综", String(live.ensemble || "").toUpperCase() || "-")}
          ${renderRunKeyItem("任务家族", live.task_family || "-")}
          ${renderRunKeyItem("输出更新时间", formatTimestamp(live.last_output_update_at))}
          ${renderRunKeyItem("进度来源", live.progress_source || "-")}
          ${renderRunKeyItem("导入任务", importedLabel)}
          ${renderRunKeyItem("审批状态", approvalLabel)}
          ${renderRunKeyItem("创建时间", createdAt)}
          ${renderRunKeyItem("更新时间", updatedAt)}
          ${renderRunKeyItem("账户", run.account || "-")}
          ${renderRunKeyItem("输入文件", run.input_file || "-")}
          ${renderRunKeyItem("结果封版", finalSyncLabel)}
          ${renderRunKeyItem("封版时间", formatTimestamp(currentAttempt.raw_results_frozen_at || run.raw_results_frozen_at))}
          ${renderRunKeyItem("远端目录", run.remote_dir || "-")}
          ${renderRunKeyItem("目标集群", run.target || "-")}
        </div>
      `;
      const restartContent = Object.keys(cp2kMeta || {}).length ? `
        <div class="run-key-grid">
          ${renderRunKeyItem("Task ID", String(cp2kMeta.task_id || "-"))}
          ${renderRunKeyItem("恢复级别", String(cp2kMeta.resume_level || "-"))}
          ${renderRunKeyItem("恢复模式", String(cp2kMeta.resume_mode || "-"))}
          ${renderRunKeyItem("重启代次", String(cp2kMeta.restart_generation ?? "-"))}
          ${renderRunKeyItem("最终结果状态", finalSyncLabel)}
          ${renderRunKeyItem("恢复方式", retryActionLabel(String(retryAssessment.retry_action_type || currentAttempt.retry_action_type || currentAttempt.startup_capability || cp2kMeta.startup_capability || "-")))}
          ${renderRunKeyItem("轨迹拼接能力", stitchCapabilityLabel(String(retryAssessment.stitch_capability || currentAttempt.stitch_capability || cp2kMeta.stitch_capability || "-")))}
          ${renderRunKeyItem("分析完整度", completenessCapabilityLabel(String(currentAttempt.analysis_capability || cp2kMeta.analysis_capability || "-")))}
          ${renderRunKeyItem("诊断完整度", completenessCapabilityLabel(String(currentAttempt.diagnostic_capability || cp2kMeta.diagnostic_capability || "-")))}
          ${renderRunKeyItem("上下文文件", String(cp2kMeta.context_file || "-"))}
          ${renderRunKeyItem("模板", String(cp2kMeta.template || "-"))}
          ${renderRunKeyItem("关键续接文件", Array.isArray(cp2kMeta.resume_files) ? cp2kMeta.resume_files.join(", ") : "-")}
          ${renderRunKeyItem("恢复说明", Array.isArray(cp2kMeta.resume_notes) ? cp2kMeta.resume_notes.join(" | ") : "-")}
        </div>
      ` : `<div class="muted">当前还没有 CP2K 续跑留痕。</div>`;
      const attemptCardsHtml = attempts.length
        ? `<div class="run-key-grid">${attempts.map((item) => renderWhyItem({
            title: `第 ${Number(item?.attempt_index ?? 0)} 代`,
            measured: `${displayRunStatus(Number(item?.attempt_index) === currentAttemptIndex ? run.status : (item?.status || ""))} · ${retryActionLabel(String(item?.retry_action_type || item?.startup_capability || (Number(item?.attempt_index) === 0 ? "rerun_fresh" : "")))} · ${finalSyncStateLabel(String(item?.final_sync_state || ""))}`,
            detail: `Remote Dir: ${item?.remote_dir || "-"}\nJob ID: ${item?.job_id || "-"}\nRetry Reason: ${retryReasonLabel(String(item?.retry_reason || ""))}\nStitch: ${stitchCapabilityLabel(String(item?.stitch_capability || ""))}\nFinal Sync: ${finalSyncStateLabel(String(item?.final_sync_state || ""))}`,
            status: Number(item?.attempt_index) === currentAttemptIndex ? "primary" : "watch",
          })).join("")}</div>`
        : "<div class='muted'>暂无尝试历史。</div>";
      const deletedAttemptCardsHtml = deletedAttempts.length
        ? `<div class="run-key-grid">${deletedAttempts.map((item) => `
            <div class="data-card">
              <div class="data-label">已删除 Attempt</div>
              <div class="target-name" style="margin-top: 8px;">${escapeHtml(`A${Number(item?.attempt_index ?? 0)}`)}</div>
              <div class="data-caption" style="margin-top: 8px;">${escapeHtml(`删除时间：${formatTimestamp(item?.deleted_at)}`)}</div>
              <div class="data-caption" style="margin-top: 4px;">${escapeHtml(`远端目录：${item?.remote_dir || "-"}`)}</div>
              <div class="submit-actions" style="margin-top: 12px;">
                <button class="button small" type="button" data-run-detail-action="restore-attempt" data-run-id="${encodedRunId}" data-attempt-index="${escapeHtml(encodeDataValue(String(item?.attempt_index ?? 0)))}">恢复</button>
              </div>
            </div>
          `).join("")}</div>`
        : "";
      const fileAvailability = retryAssessment.file_availability && typeof retryAssessment.file_availability === "object"
        ? retryAssessment.file_availability
        : (currentAttempt.file_availability || cp2kMeta.file_availability || {});
      const fileCapabilityContent = fileAvailability && Object.keys(fileAvailability).length
        ? `<div class="run-key-grid">
            ${renderRunKeyItem("启动文件", (fileAvailability.startup_files?.required || []).join(", ") || "-")}
            ${renderRunKeyItem("连续性文件", (fileAvailability.continuity_files?.required || []).join(", ") || "-")}
            ${renderRunKeyItem("分析文件", (fileAvailability.analysis_files?.required || []).join(", ") || "-")}
            ${renderRunKeyItem("诊断文件", (fileAvailability.diagnostic_files?.required || []).join(", ") || "-")}
            ${renderRunKeyItem("缺失关键文件", Object.values(retryAssessment.missing_required_files || {}).flat().join(", ") || "-")}
            ${renderRunKeyItem("缺失增强文件", Object.values(retryAssessment.missing_preferred_files || {}).flat().join(", ") || "-")}
          </div>`
        : `<div class="muted">当前还没有可用的文件能力摘要。</div>`;

      const diagnosticsMetricsHtml = diagnosticMetrics.length
        ? `<div class="run-key-grid">${diagnosticMetrics.map(renderMonitorMetricItem).join("")}</div>`
        : "";
      const primaryWhyItems = whyItems.slice(0, 3);
      const secondaryWhyItems = whyItems.slice(3);
      const whyCardsHtml = whyItems.length
        ? `
          <div class="run-key-grid">${primaryWhyItems.map(renderWhyItem).join("")}</div>
          ${secondaryWhyItems.length ? `
            <details class="run-inline-details">
              <summary>
                <span class="run-summary-kicker">More Signals</span>
                <span class="run-detail-subgroup-summary">+ ${secondaryWhyItems.length} additional evidence item(s)</span>
              </summary>
              <div class="run-inline-details-body">
                <div class="run-key-grid">${secondaryWhyItems.map(renderWhyItem).join("")}</div>
              </div>
            </details>
          ` : ""}
        `
        : "<div class='muted'>暂无结构化规则证据。</div>";
      const aimdDiagnosticsHtml = renderAimdDiagnostics(live.aimd_diagnostics);
      const nonAimdDiagnosticsHtml = renderNonAimdDiagnostics(live.non_aimd_diagnostics, {electronicProgress, ionicProgress, curves, cellOptTask});
      const geometryHowToRead = (!vibrationalTask && String(live.task_family || "") === "geometry_optimization")
        ? renderOptimizationHowToRead(ionicProgress, curves, cellOptTask)
        : "";
      const groupedDiagnosticsFallback = String(live.task_family || "") === "aimd"
        ? "No grouped AIMD diagnostics yet."
        : "暂无分组诊断。";
      const groupedDiagnosticsHtml = aimdDiagnosticsHtml || nonAimdDiagnosticsHtml || geometryHowToRead || `<div class='muted'>${groupedDiagnosticsFallback}</div>`;
      const diagnosticsContent = hasLive ? `
        ${groupedDiagnosticsHtml}
      ` : `<div class="muted">暂无诊断信息。</div>`;
      const decisionContent = hasLive ? `
        ${reasonsHtml}
        ${progressNoteHtml}
        ${whyCardsHtml}
        <div class="run-detail-subgroup" style="margin-top:16px;">
          <div class="run-summary-kicker">Diagnostics Summary</div>
          ${diagnosticsContent}
        </div>
      ` : `<div class="muted">暂无实时监测数据。当前 run 还没有结构化 progress / health 信号。</div>`;
      const mainProgressGrid = mainProgressKind === "ionic"
        ? (vibrationalTask
          ? renderRunKeyGridFromEntries(
              [
                ["Completed / Target", `${formatNumeric(ionicProgress.current_step, 0)} / ${formatNumeric(ionicProgress.target_steps, 0)}`],
                ["ETA", formatSeconds(live.estimated_remaining_seconds)],
              ],
              "暂无位移进度数据。",
              {className: "run-key-grid-technical"}
            )
          : renderRunKeyGridFromEntries(
              [
                ["Current / Target", `${formatNumeric(ionicProgress.current_step, 0)} / ${formatNumeric(ionicProgress.target_steps, 0)}`],
                ["ETA", formatSeconds(live.estimated_remaining_seconds)],
              ],
              "暂无离子进度数据。",
              {className: "run-key-grid-technical"}
            ))
        : (mainProgressKind === "electronic"
          ? renderRunKeyGridFromEntries(
              [
                ["Current SCF / Limit", `${formatNumeric(electronicProgress.scf_iteration, 0)} / ${formatNumeric(electronicProgress.scf_iteration_limit, 0)}`],
                ["Method", electronicProgress.scf_method],
              ],
              "暂无电子收敛进度数据。",
              {className: "run-key-grid-technical"}
            )
          : (mainProgressKind === "artifacts"
            ? renderRunKeyGridFromEntries(
                [
                  ["Required Ready", `${artifactReadiness.required_ready_count ?? artifactReadiness.ready_count ?? "-"} / ${artifactReadiness.required_count ?? "-"}`],
                  ["Preview Ready", `${artifactReadiness.preview_ready_count ?? "-"} / ${artifactReadiness.previewable_required_count ?? "-"}`],
                ],
                "暂无产物就绪度数据。",
                {className: "run-key-grid-technical"}
              )
            : `<div class="muted">暂无结构化进度。</div>`));
      const mainProgressContent = `
        ${progressKind === "none" ? `<div class="muted">暂无结构化进度。</div>` : renderProgressBar(progressLabel, stepFraction, progressPrimary, progressSecondary, "var(--progress-main-color)")}
        ${mainProgressGrid}
      `;
      const scfStatusRaw = String(electronicProgress.last_scf_status || "").trim().toLowerCase();
      const scfDiagModeRaw = String(electronicProgress.last_scf_diagnostic_mode || "").trim().toLowerCase();
      const scfMethodRaw = String(electronicProgress.scf_method || "").trim().toLowerCase();
      const unconvergedCount = Number(electronicProgress.scf_not_converged_count || 0);
      const outlierCount = Number(electronicProgress.scf_iteration_outlier_count || 0);
      const outerScfTotal = Number(electronicProgress.outer_scf_total || 0);
      const innerMaxHits = Number(electronicProgress.inner_scf_max_hit_count || 0);
      const nearMaxRatioValue = Number(electronicProgress.near_max_scf_ratio || 0);
      const scfIterationUsageRatio = hasDisplayValue(electronicProgress.near_max_scf_ratio)
        ? Number(electronicProgress.near_max_scf_ratio || 0)
        : (hasDisplayValue(electronicProgress.progress_percent) ? (Number(electronicProgress.progress_percent || 0) / 100.0) : 0);
      const lateRiseDetected = electronicProgress.scf_late_rise_detected === true;
      const methodConflictDetected = electronicProgress.scf_method_conflict === true;
      const showCompletedScfStatus = Boolean(scfStatusRaw && scfStatusRaw !== "running");
      const statusTone = unconvergedCount > 0 || scfStatusRaw === "not_converged"
        ? "critical"
        : ((scfStatusRaw === "inner_loop_max_hit" || innerMaxHits > 0) ? "warning" : "primary");
      const currentIterationTone = unconvergedCount > 0
        ? "critical"
        : ((scfIterationUsageRatio >= 0.9 || innerMaxHits > 0) ? "warning" : "primary");
      const diagnosticTone = !scfDiagModeRaw
        ? "primary"
        : ([
            "ot_normal",
            "ot_in_progress",
            "diag_in_progress",
            "diag_direct_converged",
          ].includes(scfDiagModeRaw)
          ? "primary"
          : "warning");
      const showOtParameterBlock = ["ot", "conflict"].includes(scfMethodRaw)
        || hasDisplayValue(electronicProgress.ot_minimizer)
        || hasDisplayValue(electronicProgress.ot_preconditioner)
        || hasDisplayValue(electronicProgress.ot_linesearch)
        || hasDisplayValue(electronicProgress.ot_energy_gap);
      const showDiagParameterBlock = ["diag", "conflict"].includes(scfMethodRaw)
        || hasDisplayValue(electronicProgress.diag_mixing_method)
        || hasDisplayValue(electronicProgress.diag_alpha)
        || hasDisplayValue(electronicProgress.diag_nbuffer)
        || hasDisplayValue(electronicProgress.scf_added_mos)
        || electronicProgress.scf_smearing_enabled === true
        || electronicProgress.scf_smearing_enabled === false;
      const electronicFocusGrid = renderRunKeyGridFromEntries(
        [
          ["未收敛轮数", electronicProgress.scf_not_converged_count, "明确未收敛的 SCF 轮数。只要不是 0，就说明至少有一部分能量或力暂时不该直接信。", {tone: unconvergedCount > 0 ? "critical" : "primary"}],
          ["当前/最近一轮迭代数", electronicProgress.scf_iteration, "当前这一轮或最近一轮 SCF 已经跑了多少次迭代。越接近 SCF 上限，说明这一步越难收敛。", {tone: currentIterationTone}],
          ["接近上限比例", formatNumeric(electronicProgress.near_max_scf_ratio, 3), "最近一轮 SCF 已经用了多少比例的 MAX_SCF。越接近 1，越接近撞上限。", {tone: currentIterationTone}],
          ["平均迭代数 ± 波动", (hasDisplayValue(electronicProgress.scf_iteration_mean) || hasDisplayValue(electronicProgress.scf_iteration_std)) ? `${formatNumeric(electronicProgress.scf_iteration_mean, 1)} ± ${formatNumeric(electronicProgress.scf_iteration_std, 1)}` : null, "最近多轮 SCF 的平均迭代步数 ± 波动。均值大说明整体偏慢；波动大说明不同步之间难度不稳定。", {tone: "primary"}],
          ["异常偏慢轮数", electronicProgress.scf_iteration_outlier_count, "明显比平时更难的 SCF 轮数。当前规则是迭代步数高于平均值 + 3 倍标准差。", {tone: outlierCount > 0 ? "warning" : "primary"}],
          ["异常偏慢发生在", formatListValue(electronicProgress.scf_iteration_outlier_steps), "哪些步属于异常难收敛的 outlier。", {tone: outlierCount > 0 ? "warning" : "primary"}],
          ["使用外层 SCF 的轮数", electronicProgress.outer_scf_total, "触发 OUTER_SCF 的总次数。偶尔出现没关系，次数太多通常说明内层电子迭代不够顺。", {tone: outerScfTotal > 0 ? "warning" : "primary"}],
          ["使用外层 SCF 的比例", hasDisplayValue(electronicProgress.outer_scf_fraction) ? `${formatNumeric(Number(electronicProgress.outer_scf_fraction) * 100.0, 1)}%` : null, "有多少比例的 SCF 轮次需要靠 OUTER_SCF 辅助。", {tone: outerScfTotal > 0 ? "warning" : "primary"}],
          ["碰到内层上限次数", electronicProgress.inner_scf_max_hit_count, "有多少次碰到了内层 SCF 迭代上限。次数多通常说明电子求解已经比较吃力。", {tone: innerMaxHits > 0 ? "warning" : "primary"}],
          ["最近一轮结果", showCompletedScfStatus ? formatScfStatus(electronicProgress.last_scf_status, electronicProgress.inner_scf_max_hit_count, electronicProgress.last_inner_loop_max_steps) : null, "这里只显示已经走到明确结果的最近一轮，例如 Converged、Not converged、Inner MAX_SCF hit。对正在跑的任务，更该优先看迭代数、接近上限比例和未收敛轮数。", {tone: statusTone}],
          ["后期 SCF 再次变难", formatConvergenceFlag(electronicProgress.scf_late_rise_detected), "优化后期 SCF 是否又重新变难。对几何优化来说，这是很有用的早期预警。", {tone: lateRiseDetected ? "warning" : "primary"}],
        ],
        "暂无关键 SCF 信号。",
        {className: "run-key-grid-technical"}
      );
      const electronicDiagnosticGrid = renderRunKeyGridFromEntries(
        [
          ["方法冲突", formatConvergenceFlag(electronicProgress.scf_method_conflict), "同时检测到 OT 和 DIAG 标记。出现 YES 时，方法相关建议要更谨慎地看。", {tone: methodConflictDetected ? "critical" : "primary"}],
          ["自动诊断标签", formatScfDiagnosticMode(electronicProgress.last_scf_diagnostic_mode), "系统自动识别的更具体收敛问题类型，比如 OT 振荡、charge sloshing、收敛变慢等。", {tone: diagnosticTone}],
          ["未收敛发生在", formatListValue(electronicProgress.scf_not_converged_steps), "哪些离子步或 MD 步出现了未收敛 SCF。", {tone: unconvergedCount > 0 ? "critical" : "primary"}],
          ["SCF 上限 (MAX_SCF)", electronicProgress.scf_iteration_limit, "输入里设置的 MAX_SCF 上限，用来判断当前电子步离上限还有多远。"],
          ["已解析 SCF 轮数", electronicProgress.scf_cycle_count, "已经解析到多少轮 SCF cycle。"],
          ["电子求解方法", electronicProgress.scf_method, "整体识别到的电子求解路线，常见是 OT 或对角化（DIAG）。"],
          ["收敛形状统计", formatCountMap(electronicProgress.scf_mode_counts), "不同粗粒度收敛形状在最近各轮里分别出现了多少次。"],
          ["诊断标签统计", formatCountMap(electronicProgress.scf_diagnostic_mode_counts), "不同自动诊断标签出现的次数。"],
          ["最近一轮收敛形状", formatScfPattern(electronicProgress.last_scf_mode), "最近一轮 SCF 的整体形状，比如单调下降、振荡但收敛、振荡且未收敛。"],
          ["后期变难起点", electronicProgress.scf_late_rise_start_step, "从哪一个后期步开始，SCF 平均迭代数明显重新抬头。"],
          ["前期稳定均值", formatNumeric(electronicProgress.scf_late_rise_baseline_mean, 2), "前面相对稳定阶段的平均 SCF 迭代步数。"],
          ["后期窗口均值", formatNumeric(electronicProgress.scf_late_rise_late_mean, 2), "后期窗口里的平均 SCF 迭代步数。若比前期稳定均值高很多，说明后期电子求解在变难。"],
          ["后期上升斜率", formatNumeric(electronicProgress.scf_late_iteration_slope, 3), "后期迭代成本是否还在继续上升。"],
          ["最近密度变化", formatNumeric(electronicProgress.last_scf_density_change, 8), "最近一轮 SCF 结束时的密度改变量。通常越小说明越接近真正自洽。"],
          ["最近 dE (a.u.)", formatNumeric(electronicProgress.last_scf_energy_delta, 8), "最近一轮 SCF 最后一次电子能量变化，用来判断它是在平稳下降、振荡，还是反弹。"],
          ["当前总能量 (a.u.)", formatNumeric(electronicProgress.energy_current_au, 6), "当前总能量，更多是上下文值，本身不是主要的 SCF 健康评分。"],
        ],
        "暂无 SCF 诊断信号。",
        {className: "run-key-grid-technical"}
      );
      const electronicParameterGrid = renderRunKeyGridFromEntries(
        [
          ["展宽设置 (SMEARING)", electronicProgress.scf_smearing_enabled === true ? "enabled" : (electronicProgress.scf_smearing_enabled === false ? "missing" : null), "是否检测到了显式占据展宽。对金属或小带隙体系，DIAG 路线通常更依赖它。", {showWhenEmpty: showDiagParameterBlock}],
          ["电子温度 (K)", formatNumeric(electronicProgress.scf_electronic_temperature_k, 1), "smearing 使用的电子温度。太低可能不够平滑，太高又可能把占据抹得过头。", {showWhenEmpty: showDiagParameterBlock}],
          ["额外空轨道数 (ADDED_MOS)", formatNumeric(electronicProgress.scf_added_mos, 0), "额外保留的未占据轨道数。对金属、小带隙体系和 DIAG 收敛都比较关键。", {showWhenEmpty: showDiagParameterBlock}],
          ["OT 最小化器", electronicProgress.ot_minimizer, "OT 路线当前使用的 minimizer 关键字。OT 出现振荡或变慢时，常常先回头看它。", {showWhenEmpty: showOtParameterBlock}],
          ["OT 预条件器", electronicProgress.ot_preconditioner, "OT 使用的预条件器设置。它会明显影响 OT 的稳定性和速度。", {showWhenEmpty: showOtParameterBlock}],
          ["OT 线搜索", electronicProgress.ot_linesearch, "OT 的 line search 设置。OT 能量不降反升时，这项尤其值得检查。", {showWhenEmpty: showOtParameterBlock}],
          ["OT 辅助能隙", formatNumeric(electronicProgress.ot_energy_gap, 3), "OT 的辅助能隙参数，小带隙体系里常会影响收敛稳定性。", {showWhenEmpty: showOtParameterBlock}],
          ["DIAG 混合方法", electronicProgress.diag_mixing_method, "对角化路线使用的 mixing 方法。", {showWhenEmpty: showDiagParameterBlock}],
          ["DIAG 混合强度 (ALPHA)", formatNumeric(electronicProgress.diag_alpha, 3), "对角化 mixing 的激进程度。太大容易振荡，太小则可能过慢。", {showWhenEmpty: showDiagParameterBlock}],
          ["DIAG 历史缓冲", formatNumeric(electronicProgress.diag_nbuffer, 0), "对角化 mixing 的历史缓冲长度。太小会让 charge sloshing 更难压住。", {showWhenEmpty: showDiagParameterBlock}],
        ],
        "暂无 SCF 参数上下文。",
        {className: "run-key-grid-technical"}
      );
      const electronicTabs = [
        {id: "focus", label: "重点", summary: "先看是否卡住、接近上限或已经出问题。", content: electronicFocusGrid},
        {id: "diagnostics", label: "诊断", summary: "再看是振荡、变慢、方法冲突还是后期变难。", content: electronicDiagnosticGrid},
        {id: "parameters", label: "参数", summary: "最后看展宽、空轨道、OT、DIAG 等收敛相关设置。", content: electronicParameterGrid},
      ];
      const activeElectronicTab = getRunElectronicTab("focus", electronicTabs);
      const electronicContent = renderElectronicTabs(electronicTabs, activeElectronicTab);
      const ionicContent = renderRunKeyGridFromEntries(
        vibrationalTask
          ? [
              ["Completed / Target", `${formatNumeric(ionicProgress.current_step)} / ${formatNumeric(ionicProgress.target_steps)}`],
              ["DX (bohr)", formatNumeric(ionicProgress.dx_bohr, 4)],
              ["Initial Max Force", formatNumeric(ionicProgress.initial_max_force, 6)],
              ["Imaginary Modes", formatNumeric(ionicProgress.imaginary_mode_count, 0)],
              ["Quasi-Zero / Expected", `${formatNumeric(ionicProgress.quasi_zero_mode_count, 0)} / ${formatNumeric(ionicProgress.expected_zero_modes, 0)}`],
              ["Frequencies / Expected", `${formatNumeric(ionicProgress.frequency_count, 0)} / ${formatNumeric(ionicProgress.expected_frequency_count, 0)}`],
              ["Average Disp Time", formatSeconds(ionicProgress.average_step_duration_seconds ?? live.average_step_duration_seconds)],
              ["Last Disp Time", formatSeconds(ionicProgress.last_step_duration_seconds ?? live.last_step_duration_seconds)],
              ["Est. Remaining", formatNumeric(ionicProgress.remaining_steps_estimate, 1)],
              ["ZPE (kJ/mol)", formatNumeric(live.zero_point_energy_kj_mol, 3)],
              ["Entropy (J/mol/K)", formatNumeric(live.entropy_j_mol_k, 3)],
              ["Enthalpy (kJ/mol)", formatNumeric(live.enthalpy_kj_mol, 3)],
              ["Gibbs (kJ/mol)", formatNumeric(live.gibbs_free_energy_kj_mol, 3)],
            ]
          : null,
        vibrationalTask ? "当前尝试暂无位移信号。" : "当前尝试暂无离子进度信号。",
        {className: "run-key-grid-technical"}
      );
      const optimizationIonicContent = !vibrationalTask ? `
        ${renderOptimizationStatusSummary(ionicProgress, curves)}
        ${renderRunKeyGridFromEntries(
          [
            ["Current / Target", `${formatNumeric(ionicProgress.current_step, 0)} / ${formatNumeric(ionicProgress.target_steps, 0)}`],
            ["Program Step Time", formatSeconds(live.cpu_time_per_step_median_recent ?? live.cpu_time_per_step)],
            ["Last Step Time", formatSeconds(ionicProgress.last_step_duration_seconds ?? live.last_step_duration_seconds)],
            ["Average Step Time", formatSeconds(ionicProgress.average_step_duration_seconds ?? live.average_step_duration_seconds)],
            ["Latest dE (Ha)", formatScientific(ionicProgress.latest_energy_change_au, 2)],
            ["Used Time", formatSeconds(ionicProgress.used_time_seconds)],
            ["Energy Decrease", formatConvergenceFlag(ionicProgress.energy_decrease)],
            ["All Converged", formatConvergenceFlag(ionicProgress.all_converged)],
            ["Est. Remaining Steps", formatNumeric(ionicProgress.remaining_steps_estimate, 1)],
            ["Volume", formatNumeric(ionicProgress.volume_current, 6)],
          ],
          "当前尝试暂无离子进度信号。",
          {className: "run-key-grid-technical"}
        )}
        ${renderOptimizationStatusCard(ionicProgress, curves)}
        ${renderOptimizationConvergenceChart(curves, ionicProgress)}
        ${renderOptimizationEnergyChart(curves, ionicProgress)}
        ${cellOptTask ? renderCellOptLatticeChart(curves, ionicProgress) : ""}
      ` : "";
      const ionicContentFinal = vibrationalTask ? ionicContent : optimizationIonicContent;
      const artifactReadinessGrid = renderRunKeyGridFromEntries(
        [
          ["Required Ready", `${artifactReadiness.required_ready_count ?? artifactReadiness.ready_count ?? "-"} / ${artifactReadiness.required_count ?? "-"}`],
          ["Preview Ready", `${artifactReadiness.preview_ready_count ?? "-"} / ${artifactReadiness.previewable_required_count ?? "-"}`],
          ["All Required Ready", artifactReadiness.all_required_ready === true ? "yes" : (artifactReadiness.all_required_ready === false ? "no" : null)],
          ["Progress", hasDisplayValue(artifactReadiness.progress_percent) ? `${formatNumeric(artifactReadiness.progress_percent, 1)}%` : null],
        ],
        "当前尝试暂无产物就绪信号。",
        {className: "run-key-grid-technical"}
      );
      const artifactItemsHtml = artifacts.length
        ? `<div class="run-key-grid">${artifacts.map(renderMonitorArtifactItem).join("")}</div>`
        : `<div class="muted">当前监控定义还没有注册结构化产物。</div>`;
      const artifactContent = `
        ${artifactReadinessGrid}
        ${artifactItemsHtml}
      `;
      const cellObservableSection = cellOptTask
        ? (() => {
            const cellEntries = [
              ["Volume", formatNumeric(ionicProgress.volume_current, 6)],
              ["a", formatNumeric(ionicProgress.lattice_a, 6)],
              ["b", formatNumeric(ionicProgress.lattice_b, 6)],
              ["c", formatNumeric(ionicProgress.lattice_c, 6)],
              ["alpha (deg)", formatNumeric(ionicProgress.lattice_alpha, 4)],
              ["beta (deg)", formatNumeric(ionicProgress.lattice_beta, 4)],
              ["gamma (deg)", formatNumeric(ionicProgress.lattice_gamma, 4)],
              ["Stress / Pressure", formatNumeric(ionicProgress.stress_or_pressure_current, 6)],
              ["Stress / Pressure Limit", formatNumeric(ionicProgress.stress_or_pressure_limit, 6)],
              ["Pressure Converged", formatConvergenceFlag(ionicProgress.stress_or_pressure_converged)],
            ].filter(([, value]) => hasDisplayValue(value));
            if (!cellEntries.length) return "";
            const summary = cellEntries.slice(0, 3).map(([label, value]) => `${label}: ${String(value)}`).join(" · ");
            const content = renderRunKeyGridFromEntries(cellEntries, "", {className: "run-key-grid-technical"});
            return renderRunDetailSection("cell-state", "Cell", summary, content, false, "primary");
          })()
        : "";
      const aimdObservableSections = buildAimdObservableSections(live.aimd_diagnostics);
      const aimdObservableSectionsHtml = aimdObservableSections.map((aimdSection) => (
        renderRunDetailSection(`aimd-${aimdSection.id}`, aimdSection.label, aimdSection.summary, aimdSection.content, false, "primary")
      )).join("");

      const stepRows = stepMetrics.map(item => `
        <tr>
          <td>${escapeHtml(String(item.step_index))}</td>
          <td>${escapeHtml(formatSeconds(item.duration_seconds))}</td>
          <td>${escapeHtml(formatNumeric(item.step_energy, 6))}</td>
          <td>${escapeHtml(formatNumeric(item.step_temperature, 2))}</td>
          <td>${escapeHtml(formatTimestamp(item.observed_at))}</td>
        </tr>
      `).join("");
      const stepTable = stepRows ? `
        <div class="table-container">
          <table>
            <thead>
              <tr>
                <th>Step</th>
                <th>Duration(s)</th>
                <th>Energy</th>
                <th>Temp(K)</th>
                <th>Observed At</th>
              </tr>
            </thead>
            <tbody>${stepRows}</tbody>
          </table>
        </div>
      ` : `<div class="muted">当前尝试还没有记录步数据。</div>`;
      const decisionSection = renderRunDetailSection("decision", "Assessment", hasLive ? `${recommendationText} · ${live.phase_label || shownStatus}` : "暂无判断证据。", decisionContent, false, "primary");
      const mainProgressSection = renderRunDetailSection("main-progress", "Main Progress", mainProgressSummary, mainProgressContent, false);
      const electronicSection = (electronicProgress.available && hasMeaningfulElectronicDetail)
        ? renderRunDetailSection("electronic", "SCF", "", electronicContent, true, "primary")
        : "";
      const ionicSection = ionicProgress.available
        ? renderRunDetailSection("ionic", vibrationalTask ? "Displacements" : "Ionic", "", ionicContentFinal, true, "primary")
        : "";
      const artifactSection = (artifactReadiness.available || artifacts.length)
        ? renderRunDetailSection("artifacts", "Artifacts", artifactSummary, artifactContent, false, "secondary")
        : "";
      const liveCurvesSection = supportsLiveCurves
        ? renderRunDetailSection("live-curves", "Live Curves", "", curveChartsHtml, false, "primary")
        : "";
      const recentStepsSection = supportsStepMetrics
        ? renderRunDetailSection("recent-steps", "Recent Steps", stepRows ? `已记录 ${stepMetrics.length} 条最近步样本。` : "当前还没有步进样本。", stepTable, false, "secondary")
        : "";
      const retryEditorSection = renderRetryEditor(run.run_id || "");
      const attemptsRestartSummaryParts = [];
      if (attempts.length) attemptsRestartSummaryParts.push(`${attempts.length} attempts`);
      if (Object.keys(cp2kMeta || {}).length) attemptsRestartSummaryParts.push("restart trace");
      if (deletedAttempts.length) attemptsRestartSummaryParts.push(`${deletedAttempts.length} deleted`);
      const attemptsRestartContent = `
        <div class="run-detail-columns">
          <div class="run-detail-column">
            <div class="run-summary-kicker">Attempts</div>
            ${attemptCardsHtml}
          </div>
          <div class="run-detail-column">
            <div class="run-summary-kicker">Restart Trace</div>
            ${restartContent}
          </div>
        </div>
        ${deletedAttempts.length ? `
          <details class="run-inline-details">
            <summary>
              <span class="run-summary-kicker">Deleted Attempts</span>
              <span class="run-detail-subgroup-summary">${deletedAttempts.length} item(s) in local trash</span>
            </summary>
            <div class="run-inline-details-body">${deletedAttemptCardsHtml}</div>
          </details>
        ` : ""}
      `;
      const attemptsRestartSection = renderRunDetailSection(
        "attempts-restart",
        "Attempts & Restart",
        attemptsRestartSummaryParts.join(" · ") || "No attempt history yet.",
        attemptsRestartContent,
        false,
        "secondary"
      );
      const analysisSection = renderAnalysisSection(run.run_id || "", analysis);
      const runMetaSection = renderRunDetailSection("run-meta", "Run Metadata", "任务标识、来源、时间戳与静态上下文。", metadataContent, false, "secondary");
      const moreDetailsContent = `
        ${artifactSection}
        ${recentStepsSection}
        ${attemptsRestartSection}
        ${analysisSection}
        ${runMetaSection}
      `;
      const moreDetailsSummaryParts = [
        artifactSection ? "Artifacts" : "",
        recentStepsSection ? "Steps" : "",
        attempts.length ? "Attempts" : "",
        analysis?.summary_path ? "Analysis" : "",
        "Metadata",
      ].filter(Boolean).join(" · ");
      const moreDetailsSection = renderRunDetailSection("more-details", "More Details", moreDetailsSummaryParts, moreDetailsContent, false, "secondary");
      const html = `
        <div class="run-detail-header">
          <div class="run-detail-title">
            ${mobileBackButton}
            <div class="run-summary-kicker">Overview</div>
            <h3>${escapeHtml(headerTitle)}</h3>
          </div>
          <div class="run-detail-action-group">
            <span class="status-pill ${statusPillClass(run.status)}">${escapeHtml(shownStatus)}</span>
            ${actionButtons.join(" ") || "<span class='muted'>No actions available.</span>"}
          </div>
        </div>
        <div class="run-summary-grid">${summaryCards}</div>
        ${decisionSection}
        ${retryEditorSection}
        ${electronicSection}
        ${ionicSection}
        ${cellObservableSection}
        ${aimdObservableSectionsHtml}
        ${liveCurvesSection}
        ${moreDetailsSection}
      `;
      updateElementHTML(els.runDetail, html);
    }

    function setRunImportResult(kind, message, actions) {
      if (!message) {
        els.runImportResult.className = "submit-result hidden";
        els.runImportResult.textContent = "";
        return;
      }
      els.runImportResult.className = kind ? `submit-result ${kind}` : "submit-result";
      const actionButtons = Array.isArray(actions) && actions.length
        ? `<div class="submit-actions" style="margin-top: 12px;">${actions.map((item) => `
            <button
              class="button small"
              type="button"
              data-run-result-action="${escapeHtml(item.action || "")}"
              data-run-id="${escapeHtml(encodeDataValue(String(item.runId || "")))}"
              data-attempt-index="${escapeHtml(encodeDataValue(String(item.attemptIndex ?? "")))}"
            >${escapeHtml(item.label || "执行")}</button>
          `).join("")}</div>`
        : "";
      updateElementHTML(els.runImportResult, `<div>${escapeHtml(String(message)).replace(/\\n/g, "<br>")}</div>${actionButtons}`);
    }

    function toggleRunImportForm(forceOpen) {
      const shouldOpen = forceOpen === null || forceOpen === undefined
        ? els.runImportForm.classList.contains("hidden")
        : Boolean(forceOpen);
      els.runImportForm.classList.toggle("hidden", !shouldOpen);
      updateElementText(els.runImportToggleButton, shouldOpen ? "Hide Remote Import" : "Import Remote Run");
      if (shouldOpen) els.runImportJobId.focus();
    }

    async function submitRunImport() {
      const payload = {
        software: els.runImportSoftware.value,
        target: state.selectedTarget,
        job_id: els.runImportJobId.value.trim(),
        remote_dir: els.runImportRemoteDir.value.trim(),
        task_profile: els.runImportTaskProfile.value.trim(),
        input_file: els.runImportInputFile.value.trim(),
        job_name: els.runImportJobName.value.trim(),
        queue: els.runImportQueue.value.trim(),
        ppn: els.runImportPpn.value.trim(),
        walltime: els.runImportWalltime.value.trim(),
        account: els.runImportAccount.value.trim() || "default",
      };
      if (!payload.job_id || !payload.remote_dir) {
        setRunImportResult("error", "job_id and remote_dir are required.");
        return;
      }
      els.runImportSubmitButton.disabled = true;
      setRunImportResult("", "Importing remote run...");
      try {
        const res = await fetch("/api/runs/import-remote", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(payload),
        });
        const result = await res.json();
        if (res.status === 409) {
          const existingRunId = result.run?.run_id || null;
          setRunImportResult("error", `Already tracked\nRun ID: ${existingRunId || "-"}\nRemote import was not duplicated.`);
          toggleRunImportForm(false);
          await loadRuns({preferredRunId: existingRunId});
          return;
        }
        if (!res.ok) throw new Error(result.error || "Failed to import remote run");
        setRunImportResult("success", `Imported remote run\nRun ID: ${result.run.run_id}\nJob ID: ${result.run.job_id || payload.job_id}`);
        els.runImportJobId.value = "";
        els.runImportRemoteDir.value = "";
        els.runImportInputFile.value = "";
        els.runImportJobName.value = "";
        els.runImportQueue.value = "";
        els.runImportPpn.value = "";
        els.runImportWalltime.value = "";
        toggleRunImportForm(false);
        await loadRuns({preferredRunId: result.run.run_id});
      } catch (err) {
        setRunImportResult("error", String(err));
      } finally {
        renderRunImportControls(state.currentPayload);
      }
    }

    async function openLocalRunsDataDir() {
      try {
        const res = await fetch("/api/runs/open-local-data", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: "{}",
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || "Failed to open local runs folder");
        state.localRunsDataDir = payload.local_data_dir || state.localRunsDataDir;
        state.localRunsDbPath = payload.local_runs_db || state.localRunsDbPath;
        renderRunLocalDataMeta();
        setRunImportResult("success", `Opened local runs folder\n${payload.local_data_dir || "-"}`);
      } catch (err) {
        setRunImportResult("error", String(err));
      }
    }

    function runDeleteMessage(subject) {
      return `${subject}\n\nThis only removes local tracking and local downloaded/generated files.\nThe remote job and the remote directory will not be touched.`;
    }

    async function deleteLocalRun(runId) {
      try {
        const run = findRun(runId);
        if (!run) return;
        if (!window.confirm(runDeleteMessage(`Delete local attempt ${runId}?`))) return;
        const group = findRunGroupByRunId(runId);
        const sibling = group ? group.runs.find(item => item.run_id !== runId) : null;
        const deletedSelected = state.selectedRunId === runId;
        const nextRunId = deletedSelected ? (sibling?.run_id || null) : state.selectedRunId;
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/delete`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: "{}",
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || `Failed to delete ${runId}`);
        setRunImportResult("success", `Deleted local attempt\nRun ID: ${runId}`);
        await loadRuns({preferredRunId: nextRunId, clearSelection: deletedSelected && !sibling});
      } catch (err) {
        setRunImportResult("error", String(err));
      }
    }

    async function deleteRunAttempt(runId, attemptIndex) {
      try {
        const numericAttemptIndex = Number(attemptIndex);
        if (!Number.isFinite(numericAttemptIndex)) return;
        const run = findRun(runId);
        if (!run) return;
        if (!window.confirm(runDeleteMessage(`Move local attempt A${numericAttemptIndex} of ${runId} to trash?`) + `\n\nYou can restore it later from this run detail.`)) return;
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/attempt-delete`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({attempt_index: numericAttemptIndex}),
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || `Failed to delete attempt A${numericAttemptIndex}`);
        const nextAttemptIndex = Number(payload.current_attempt_index ?? state.selectedRunAttemptIndex ?? 0);
        state.selectedRunAttemptIndex = Number.isFinite(nextAttemptIndex) ? nextAttemptIndex : 0;
        setRunImportResult(
          "success",
          `Moved local attempt A${numericAttemptIndex} to trash\nRun ID: ${runId}`,
          [{action: "restore-attempt", label: "Undo", runId, attemptIndex: numericAttemptIndex}],
        );
        await loadRuns({preferredRunId: runId});
        await loadRunDetail(runId, {attemptIndex: state.selectedRunAttemptIndex});
      } catch (err) {
        setRunImportResult("error", String(err));
      }
    }

    async function restoreDeletedAttempt(runId, attemptIndex) {
      try {
        const numericAttemptIndex = Number(attemptIndex);
        if (!Number.isFinite(numericAttemptIndex)) return;
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/attempt-restore`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({attempt_index: numericAttemptIndex}),
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || `Failed to restore attempt A${numericAttemptIndex}`);
        state.selectedRunAttemptIndex = numericAttemptIndex;
        setRunImportResult("success", `Restored local attempt A${numericAttemptIndex}\nRun ID: ${runId}`);
        await loadRuns({preferredRunId: runId});
        await loadRunDetail(runId, {attemptIndex: numericAttemptIndex});
      } catch (err) {
        setRunImportResult("error", String(err));
      }
    }

    async function deleteRunGroup(groupId) {
      try {
        const group = findRunGroup(groupId);
        if (!group) return;
        if (!window.confirm(runDeleteMessage(`Delete local project ${group.project_name}?`))) return;
        const selectedInside = group.runs.some(run => run.run_id === state.selectedRunId);
        const res = await fetch("/api/run-groups/delete", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({group_id: groupId}),
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || `Failed to delete ${group.project_name}`);
        setRunImportResult("success", `Deleted local project\nProject: ${group.project_name}\nRuns removed: ${(payload.deleted_run_ids || []).length}`);
        await loadRuns({preferredRunId: selectedInside ? null : state.selectedRunId, clearSelection: selectedInside});
      } catch (err) {
        setRunImportResult("error", String(err));
      }
    }

    async function approveRun(runId, action) {
      try {
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/approve`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({action, attempt_index: state.selectedRunAttemptIndex == null ? null : Number(state.selectedRunAttemptIndex)})
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || `Failed to approve ${action}`);
        if (action === "retry") state.selectedRunAttemptIndex = null;
        state.retryEditor = null;
        await loadSnapshot({preferredRunId: runId});
      } catch (err) {
        setClientError(String(err));
      }
    }

    async function loadRetryEditorPreview(runId, payload = {}, {render = true} = {}) {
      const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/retry-preview`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "加载重试预览失败");
      state.retryEditor = {
        runId,
        attempt_index: data.source_attempt_index ?? payload.attempt_index ?? state.selectedRunAttemptIndex ?? 0,
        queue: data.queue ?? "",
        ppn: data.ppn ?? "",
        walltime: data.walltime ?? "",
        retry_reason: data.retry_reason || "",
        retry_policy: data.retry_policy || "",
        retry_action_type: data.retry_action_type || "rerun_fresh",
        candidate_restart_files: Array.isArray(data.candidate_restart_files) ? data.candidate_restart_files : [],
        candidate_restart_points: Array.isArray(data.candidate_restart_points) ? data.candidate_restart_points : [],
        candidate_wfn_files: Array.isArray(data.candidate_wfn_files) ? data.candidate_wfn_files : [],
        selected_restart_file: data.selected_restart_file || "",
        selected_resume_step: data.selected_resume_step ?? "",
        selected_wfn_file: data.selected_wfn_file || "",
        resume_files: Array.isArray(data.resume_files) ? data.resume_files : [],
        resume_notes: Array.isArray(data.resume_notes) ? data.resume_notes : [],
        user_message: data.user_message || "",
        input_text: data.input_text || "",
      };
      if (render && state.selectedRunDetail && state.selectedRunDetail.run?.run_id === runId) {
        renderRunDetail(state.selectedRunDetail);
      }
      return state.retryEditor;
    }

    function updateRetryEditorField(field, value) {
      if (!state.retryEditor) return;
      state.retryEditor[field] = value;
    }

    async function requestRetry(runId, defaults = {}) {
      try {
        await loadRetryEditorPreview(runId, {
          attempt_index: defaults.attemptIndex == null || defaults.attemptIndex === "" ? null : Number(defaults.attemptIndex),
          queue: defaults.queue || null,
          ppn: defaults.ppn == null || defaults.ppn === "" ? null : Number(defaults.ppn),
          walltime: defaults.walltime || null,
        });
      } catch (err) {
        setClientError(String(err));
      }
    }

    async function refreshRetryEditor(runId) {
      const editor = activeRetryEditor(runId);
      if (!editor) return;
      try {
        await loadRetryEditorPreview(runId, {
          attempt_index: editor.attempt_index == null || editor.attempt_index === "" ? null : Number(editor.attempt_index),
          queue: String(editor.queue || "").trim() || null,
          ppn: String(editor.ppn || "").trim() ? Number(String(editor.ppn).trim()) : null,
          walltime: String(editor.walltime || "").trim() || null,
          retry_action_type: String(editor.retry_action_type || "").trim() || null,
          selected_restart_file: String(editor.selected_restart_file || "").trim() || null,
          selected_resume_step: String(editor.selected_resume_step || "").trim() ? Number(String(editor.selected_resume_step).trim()) : null,
          selected_wfn_file: String(editor.selected_wfn_file || "").trim() || null,
          rebuild_input: true,
        });
      } catch (err) {
        setClientError(String(err));
      }
    }

    async function saveRetryEditor(runId) {
      const editor = activeRetryEditor(runId);
      if (!editor) return;
      try {
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/retry`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            attempt_index: editor.attempt_index == null || editor.attempt_index === "" ? null : Number(editor.attempt_index),
            queue: String(editor.queue || "").trim() || null,
            ppn: String(editor.ppn || "").trim() ? Number(String(editor.ppn).trim()) : null,
            walltime: String(editor.walltime || "").trim() || null,
            retry_action_type: String(editor.retry_action_type || "").trim() || null,
            selected_restart_file: String(editor.selected_restart_file || "").trim() || null,
            selected_resume_step: String(editor.selected_resume_step || "").trim() ? Number(String(editor.selected_resume_step).trim()) : null,
            selected_wfn_file: String(editor.selected_wfn_file || "").trim() || null,
            edited_input_text: String(editor.input_text || ""),
          }),
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || "申请重试失败");
        state.retryEditor = null;
        await loadSnapshot({preferredRunId: runId});
      } catch (err) {
        setClientError(String(err));
      }
    }

    async function withdrawRetry(runId) {
      try {
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/retry-withdraw`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({attempt_index: state.selectedRunAttemptIndex == null ? null : Number(state.selectedRunAttemptIndex)}),
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || "撤销重试申请失败");
        await loadSnapshot({preferredRunId: runId});
      } catch (err) {
        setClientError(String(err));
      }
    }

    async function cancelRun(runId) {
      try {
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/cancel`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({})
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || "Failed to cancel run");
        await loadSnapshot({preferredRunId: runId});
      } catch (err) {
        setClientError(String(err));
      }
    }

    async function analyzeRun(runId) {
      try {
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/analyze`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({attempt_index: state.selectedRunAttemptIndex == null ? null : Number(state.selectedRunAttemptIndex)})
        });
        const payload = await res.json();
        if (!res.ok) throw new Error(payload.error || "Failed to analyze run");
        await loadSnapshot({preferredRunId: runId});
      } catch (err) {
        setClientError(String(err));
      }
    }

    function renderSubmitPanel(payload) {
      const { ensure, target, resources, submission_context: sub } = payload;
      const opts = resources ? resources.queues.map(q=>q.name) : [];
      const profileOpts = (sub?.task_profiles || []).map(item => ({
        label: `${item.name} (${item.policy})`,
        value: item.name,
      }));
      const disabled = !ensure.ok || !resources || !target.submit_root;

      syncSelectOptions(els.taskProfileSelect, profileOpts, "default");
      const selectedProfile = currentTaskProfile(payload);
      const fallbackQueue = selectedProfile?.recommended_now?.queue || sub?.recommended_now?.queue;
      syncSelectOptions(els.queueSelect, opts);
      if ((!state.submitQueueDirty || !opts.includes(els.queueSelect.value)) && fallbackQueue && opts.includes(fallbackQueue)) {
        els.queueSelect.value = fallbackQueue;
      }

      if(els.taskProfileSelect.disabled !== disabled) els.taskProfileSelect.disabled = disabled;
      if(els.queueSelect.disabled !== disabled) els.queueSelect.disabled = disabled;
      if(els.folderInput.disabled !== disabled) els.folderInput.disabled = disabled;
      if(els.folderZipInput.disabled !== disabled) els.folderZipInput.disabled = disabled;
      if(els.jobNameInput.disabled !== disabled) els.jobNameInput.disabled = disabled;
      if(els.projectNameInput.disabled !== disabled) els.projectNameInput.disabled = disabled;
      if(els.submitButton.disabled !== disabled) els.submitButton.disabled = disabled;
      
      const btnTxt = disabled
        ? (!target.submit_root ? "No Remote Root" : "Offline")
        : (state.mobileMode ? "等待目录 / ZIP" : "等待任务目录");
      if(els.submitStatus.textContent !== btnTxt) {
        els.submitStatus.textContent = btnTxt;
        els.submitStatus.className = "status-pill " + (disabled?"warn":"");
      }

      const pHTML = `<div class="form-group"><span class="form-label">Cluster</span><div style="font-weight:600">${escapeHtml(target.name)}</div></div>
       <div class="form-group"><span class="form-label">Task Profile</span><div>${escapeHtml(selectedProfile?.name || "-")}</div></div>
       <div class="form-group"><span class="form-label">Scheduler</span><div>${escapeHtml((sub?.scheduler||"-").toUpperCase())}</div></div>
       <div class="form-group"><span class="form-label">Suggested Queue</span><div>${escapeHtml(selectedProfile?.recommended_now?.queue || "-")}</div></div>
       <div class="form-group"><span class="form-label">Remote Path</span><div>${escapeHtml(target.submit_root||"-")}</div></div>`;
      updateElementHTML(els.submitPreviewGrid, pHTML);
    }
    
    function renderTemplatePanel(payload) {
      const { ensure, target, resources, generated_templates: tpls, submission_context: sub } = payload;
      const disabled = !ensure.ok || !resources || !target.submit_root || !tpls || tpls.length===0;
      const templateUpload = currentUploadSelection(els.tFolderInput, els.tZipInput);
      const templateRecommendation = templateUpload.source === "directory"
        ? recommendTemplateSoftwareFromFiles(tpls || [], templateUpload.files)
        : null;

      const items = (tpls||[]).map(t => ({label: t.software.toUpperCase(), value: t.software}));
      const recommendedSoftware = (!state.templateSoftwareDirty && templateRecommendation?.software) ? templateRecommendation.software : null;
      syncSelectOptions(els.tSoftSelect, items, recommendedSoftware);
      if (recommendedSoftware && items.some(item => item.value === recommendedSoftware) && els.tSoftSelect.value !== recommendedSoftware) {
        els.tSoftSelect.value = recommendedSoftware;
      }
      
      const qOpts = resources ? resources.queues.map(q=>q.name) : [];
      const selectedTpl = (tpls||[]).find(t => t.software === els.tSoftSelect.value) || (tpls||[])[0];
      syncSelectOptions(els.tQueueSelect, qOpts);
      if ((!state.templateQueueDirty || !qOpts.includes(els.tQueueSelect.value)) && selectedTpl?.recommended_queue && qOpts.includes(selectedTpl.recommended_queue)) {
        els.tQueueSelect.value = selectedTpl.recommended_queue;
      }

      [els.tSoftSelect, els.tFolderInput, els.tZipInput, els.tJobNameInput, els.tProjectNameInput, els.tQueueSelect, els.tPpn, els.tWalltime, els.tSubBtn].forEach(el => {
        if(el.disabled !== disabled) el.disabled = disabled;
      });

      if(disabled) {
        els.tSubStatus.textContent = tpls?.length===0 ? "无软件模板" : "不可通过模板提交";
        els.tSubStatus.className = "status-pill warn";
        updateElementHTML(els.tNotes, "Software templates are configured in code. Upload inputs to generate PBS.");
      } else {
        els.tSubStatus.textContent = state.mobileMode ? "等待目录 / ZIP" : "等待目录选择";
        els.tSubStatus.className = "status-pill";
      }
      updateElementText(els.tSubBtn, "生成脚本并提交");

      // Sync PPN / Walltime ONLY IF they are empty (don't overwrite user typings aggressively)
      if (selectedTpl) {
        const activeQueue = els.tQueueSelect.value || selectedTpl.recommended_queue;
        const defaultPpn = queueDefaultPpn(resources, activeQueue, selectedTpl.recommended_ppn || selectedTpl.default_ppn || "");
        if (!state.templatePpnDirty && document.activeElement !== els.tPpn && defaultPpn) els.tPpn.value = defaultPpn;
        if (!els.tWalltime.value && document.activeElement !== els.tWalltime) els.tWalltime.value = selectedTpl.recommended_walltime || "";
        const profile = findTaskProfile(sub, selectedTpl.task_profile);
        const noteBits = [selectedTpl.notes || ""];
        if (templateRecommendation?.software === selectedTpl.software) {
          noteBits.push(`Auto-recommended from local files: ${selectedTpl.software.toUpperCase()}. ${templateRecommendation.reason}`);
        } else if (templateRecommendation && !templateRecommendation.software) {
          noteBits.push(templateRecommendation.reason);
        }
        const batchSelection = templateUpload.source === "directory"
          ? detectBatchSubdirectoryUpload(templateUpload.files)
          : {enabled: false, subdirectories: []};
        if (batchSelection.enabled) {
          noteBits.push(`Batch mode detected: ${batchSelection.subdirectories.length} top-level subdirectories will become separate attempts in one project.`);
        }
        if (state.mobileMode && templateUpload.source === "zip") {
          noteBits.push("ZIP upload selected. Browser-side file inspection is unavailable; software and input-file detection will be finalized server-side.");
        }
        if (profile?.recommended_now?.queue) noteBits.push(`Task profile ${profile.name} defaults to ${profile.recommended_now.queue}.`);
        if (defaultPpn) noteBits.push(`Whole-node default PPN: ${defaultPpn}.`);
        updateElementText(els.tNotes, noteBits.filter(Boolean).join(" "));
        syncTemplateInputFiles(selectedTpl, templateUpload.source === "directory" ? templateUpload.files : []);
      }

      const pHTML = `<div class="form-group"><span class="form-label">Cluster</span><div style="font-weight:600">${escapeHtml(target.name)}</div></div>
       <div class="form-group"><span class="form-label">Task Profile</span><div>${escapeHtml(selectedTpl?.task_profile || "-")}</div></div>
       <div class="form-group"><span class="form-label">Architecture</span><div>${escapeHtml((target.scheduler||"-").toUpperCase())}</div></div>
       <div class="form-group"><span class="form-label">Recommended PPN</span><div>${escapeHtml(String(selectedTpl?.recommended_ppn || selectedTpl?.default_ppn || "-"))}</div></div>
       <div class="form-group"><span class="form-label">Root Path</span><div>${escapeHtml(target.submit_root||"-")}</div></div>`;
      updateElementHTML(els.tPreviewGrid, pHTML);
    }

    function invalidateCp2kPreview({clearCanonicalTask = false} = {}) {
      state.cp2kContextDirty = false;
      state.cp2kInputDirty = false;
      state.cp2kPreviewPayload = null;
      state.cp2kParameterValues = {};
      state.cp2kOverridesDirty = false;
      state.cp2kParsedInputParameters = {};
      state.cp2kParameterMismatchKeys = [];
      if (clearCanonicalTask) state.cp2kTaskDirty = false;
      els.cp2kInputTextarea.value = "";
      updateElementText(els.cp2kScriptPreview, "No generated submit script preview yet.");
    }

    function cp2kBuilderCatalog(payload) {
      return payload?.cp2k_input_builder || {};
    }

    function cp2kBuilderStatus(builder, taskId, systemId) {
      return String(builder?.matrix?.[taskId]?.[systemId] || "planned");
    }

    function cp2kBuilderStatusMeta(status) {
      const normalized = String(status || "planned").toLowerCase();
      return {
        key: normalized,
        symbol: ({
          supported: "✓",
          risky: "△",
          planned: "…",
          blocked: "—",
        })[normalized] || "…",
        label: ({
          supported: "Supported",
          risky: "Use With Care",
          planned: "Planned",
          blocked: "Blocked",
        })[normalized] || "Planned",
      };
    }

    function cp2kBuilderStatusBadge(status) {
      const meta = cp2kBuilderStatusMeta(status);
      return `<span class="cp2k-builder-status-pill is-${escapeHtml(meta.key)}">${escapeHtml(meta.label)}</span>`;
    }

    function cp2kBuilderAxisLabel(item, kind) {
      const full = String(item?.label || item?.id || "-");
      const short = String(item?.short_label || item?.id || item?.label || "-");
      if (kind === "task") {
        const taskId = String(item?.id || "").trim();
        const mapped = ({
          geo_opt: "GEO",
          energy_force: "SP",
          band_path: "BAND",
          dos_pdos: "DOS",
          cell_opt_bulk: "CELL-B",
          cell_opt_slab: "CELL-S",
          md_nvt: "NVT",
          md_npt_i: "NPT",
          vib: "VIB",
        })[taskId];
        return {short: mapped || short, full};
      }
      return {short, full};
    }

    function setCp2kBuilderDockVisibility() {
      const matrixVisible = Boolean(els.cp2kBuilderMatrixSection && !els.cp2kBuilderMatrixSection.classList.contains("hidden"));
      const patchVisible = Boolean(els.cp2kBuilderPatchSection && !els.cp2kBuilderPatchSection.classList.contains("hidden"));
      if (els.cp2kBuilderStage) {
        els.cp2kBuilderStage.classList.toggle("hidden", !(matrixVisible || patchVisible));
        els.cp2kBuilderStage.dataset.builderColumns = matrixVisible && patchVisible ? "split" : "single";
      }
      if (els.cp2kBuilderMatrixDock) els.cp2kBuilderMatrixDock.classList.toggle("hidden", !state.cp2kBuilderMatrixExpanded);
      if (els.cp2kBuilderPatchDock) els.cp2kBuilderPatchDock.classList.toggle("hidden", !state.cp2kBuilderPatchExpanded);
    }

    function renderCp2kBuilderToggle(button, {title, meta, expanded, disabled = false}) {
      if (!button) return;
      button.disabled = disabled;
      button.classList.toggle("active", Boolean(expanded && !disabled));
      button.setAttribute("aria-expanded", disabled ? "false" : (expanded ? "true" : "false"));
      button.title = title;
      button.setAttribute("aria-label", title);
      updateElementText(button, title);
    }

    function syncCp2kBuilderPatchSelection() {
      state.cp2kBuilderPatchIds = Array.from(document.querySelectorAll("[data-cp2k-builder-patch]:checked")).map((el) => String(el.value || ""));
    }

    function applyCp2kBuilderRecipe(builder, recipeId) {
      const recipes = builder?.recipes || [];
      const recipe = recipes.find((item) => String(item.id || "") === String(recipeId || ""));
      if (!recipe) return;
      if (els.cp2kBuilderSystemSelect) els.cp2kBuilderSystemSelect.value = String(recipe.system_profile || "");
      if (els.cp2kBuilderTaskSelect) els.cp2kBuilderTaskSelect.value = String(recipe.task_blueprint || "");
      state.cp2kBuilderPatchIds = Array.from(new Set(recipe.patch_ids || []));
    }

    function cp2kBuilderPatchAvailability(patch, systemId, taskId) {
      const patchId = String(patch?.id || "");
      let disabled = false;
      let hint = String(patch?.summary || "");
      if (patchId === "fixed_atoms" && !(taskId.startsWith("md_") || taskId.includes("opt"))) {
        disabled = true;
        hint = "Only available for motion workflows.";
      } else if (patchId === "fixed_atoms" && !(systemId.startsWith("slab") || systemId.startsWith("interface"))) {
        disabled = true;
        hint = "Only available for slab/interface systems.";
      } else if (patchId === "dipole" && !(systemId.startsWith("slab") || systemId.startsWith("interface"))) {
        disabled = true;
        hint = "Only available for slab/interface systems.";
      } else if (patchId === "keep_symmetry" && taskId !== "cell_opt_bulk") {
        disabled = true;
        hint = "Only available for bulk cell optimization.";
      } else if (patchId === "csvr_fast" && !["md_nvt", "md_npt_i"].includes(taskId)) {
        disabled = true;
        hint = "Only available for thermostatted AIMD.";
      }
      return {disabled, hint};
    }

    function cp2kBuilderPatchStats(builder, selectedSystemId, selectedTaskId) {
      const patches = builder?.patches || [];
      const systemId = String(selectedSystemId || "");
      const taskId = String(selectedTaskId || "");
      let available = 0;
      let unavailable = 0;
      let selected = 0;
      patches.forEach((patch) => {
        const patchId = String(patch?.id || "");
        const availability = cp2kBuilderPatchAvailability(patch, systemId, taskId);
        if (availability.disabled) {
          unavailable += 1;
          return;
        }
        available += 1;
        if (state.cp2kBuilderPatchIds.includes(patchId)) selected += 1;
      });
      return {total: patches.length, available, unavailable, selected};
    }

    function renderCp2kBuilderVisibility(builder, selectedSystemId, selectedTaskId, {panelDisabled = false} = {}) {
      const systems = builder?.system_profiles || [];
      const tasks = builder?.task_blueprints || [];
      const matrixAvailable = Boolean(systems.length && tasks.length);
      const selectedSystem = systems.find((system) => String(system.id || "") === String(selectedSystemId || "")) || systems[0];
      const selectedTask = tasks.find((task) => String(task.id || "") === String(selectedTaskId || "")) || tasks[0];
      if (!matrixAvailable || panelDisabled) state.cp2kBuilderMatrixExpanded = false;
      const matrixStatus = matrixAvailable ? cp2kBuilderStatusMeta(cp2kBuilderStatus(builder, selectedTask.id, selectedSystem.id)) : cp2kBuilderStatusMeta("planned");
      const matrixMeta = matrixAvailable
        ? `${selectedSystem.label || selectedSystem.id || "-"} / ${selectedTask.label || selectedTask.id || "-"} · ${matrixStatus.symbol} · ${tasks.length}×${systems.length}`
        : "没有可用的 builder 任务矩阵。";
      if (els.cp2kBuilderMatrixSection) els.cp2kBuilderMatrixSection.classList.toggle("hidden", !matrixAvailable);
      renderCp2kBuilderToggle(els.cp2kBuilderMatrixToggle, {
        title: "任务状态表格",
        meta: matrixMeta,
        expanded: state.cp2kBuilderMatrixExpanded,
        disabled: panelDisabled || !matrixAvailable,
      });

      const patchAvailable = Boolean((builder?.patches || []).length);
      if (!patchAvailable || panelDisabled) state.cp2kBuilderPatchExpanded = false;
      const patchStats = cp2kBuilderPatchStats(builder, selectedSystemId, selectedTaskId);
      const patchMeta = patchAvailable
        ? `开 ${patchStats.selected} · 选 ${patchStats.available} · 限 ${patchStats.unavailable}`
        : "没有可用的 builder 模块补丁。";
      if (els.cp2kBuilderPatchSection) els.cp2kBuilderPatchSection.classList.toggle("hidden", !patchAvailable);
      renderCp2kBuilderToggle(els.cp2kBuilderPatchToggle, {
        title: "模块补丁",
        meta: patchMeta,
        expanded: state.cp2kBuilderPatchExpanded,
        disabled: panelDisabled || !patchAvailable,
      });
      setCp2kBuilderDockVisibility();
    }

    function renderCp2kBuilderPatchGrid(builder, selectedSystemId, selectedTaskId) {
      const patches = builder?.patches || [];
      if (!patches.length) {
        updateElementHTML(els.cp2kBuilderPatchGrid, `<div class="muted">No builder patches configured.</div>`);
        return;
      }
      const systemId = String(selectedSystemId || "");
      const taskId = String(selectedTaskId || "");
      const patchCards = patches.map((patch) => {
        const patchId = String(patch.id || "");
        const availability = cp2kBuilderPatchAvailability(patch, systemId, taskId);
        const checked = !availability.disabled && state.cp2kBuilderPatchIds.includes(patchId);
        const tooltip = [String(patch.label || patchId), availability.hint || ""].filter(Boolean).join(" · ");
        return `
          <label class="cp2k-patch-tile${checked ? " active" : ""}${availability.disabled ? " disabled" : ""}" title="${escapeHtml(tooltip)}">
            <input class="cp2k-patch-checkbox" data-cp2k-builder-patch="1" type="checkbox" value="${escapeHtml(patchId)}"${checked ? " checked" : ""}${availability.disabled ? " disabled" : ""}>
            <div class="cp2k-patch-title-row">
              <span class="cp2k-patch-title">${escapeHtml(String(patch.label || patchId))}</span>
              <span class="cp2k-patch-state ${checked ? "is-active" : availability.disabled ? "is-disabled" : "is-available"}">${checked ? "开" : availability.disabled ? "限" : "选"}</span>
            </div>
            <div class="cp2k-patch-code">${escapeHtml(patchId)}</div>
          </label>
        `;
      }).map((html, index) => ({html, card: patches[index]}));
      const available = [];
      const unavailable = [];
      const nextSelected = [];
      patchCards.forEach(({html, card}) => {
        const patchId = String(card.id || "");
        const availability = cp2kBuilderPatchAvailability(card, systemId, taskId);
        const checked = !availability.disabled && state.cp2kBuilderPatchIds.includes(patchId);
        if (checked) nextSelected.push(patchId);
        (availability.disabled ? unavailable : available).push(html);
      });
      state.cp2kBuilderPatchIds = nextSelected;
      const selectedSummary = nextSelected.length
        ? nextSelected.map((patchId) => `<span class="template-chip target-chip">${escapeHtml(patchId)}</span>`).join("")
        : `<span class="template-chip">默认</span>`;
      const availableHtml = available.length
        ? `<div class="cp2k-patch-grid">${available.join("")}</div>`
        : `<div class="muted">No patches are available for the current builder combination.</div>`;
      const unavailableHtml = unavailable.length
        ? `
          <div class="cp2k-patch-summary">
            <div class="cp2k-builder-card-label">当前不适用补丁</div>
            <div class="cp2k-patch-grid">${unavailable.join("")}</div>
          </div>
        `
        : "";
      updateElementHTML(
        els.cp2kBuilderPatchGrid,
        `
          <div class="cp2k-patch-summary">
            <div class="cp2k-builder-card-label">已选补丁</div>
            <div class="cp2k-patch-selected-row">${selectedSummary}</div>
          </div>
          ${availableHtml}
          ${unavailableHtml}
        `,
      );
    }

    function renderCp2kBuilderMatrix(builder, selectedSystemId, selectedTaskId) {
      const systems = builder?.system_profiles || [];
      const tasks = builder?.task_blueprints || [];
      if (!systems.length || !tasks.length) {
        updateElementHTML(els.cp2kBuilderMatrix, `<div class="muted">No builder matrix configured.</div>`);
        return;
      }
      const selectedSystem = systems.find((system) => String(system.id || "") === String(selectedSystemId || "")) || systems[0];
      const selectedTask = tasks.find((task) => String(task.id || "") === String(selectedTaskId || "")) || tasks[0];
      const selectedStatusMeta = cp2kBuilderStatusMeta(cp2kBuilderStatus(builder, selectedTask.id, selectedSystem.id));
      const statusOrder = ["supported", "risky", "planned", "blocked"];
      const counts = Object.fromEntries(statusOrder.map((status) => [status, 0]));
      tasks.forEach((task) => {
        systems.forEach((system) => {
          const status = cp2kBuilderStatus(builder, task.id, system.id);
          counts[status] = (counts[status] || 0) + 1;
        });
      });
      const legend = statusOrder.map((status) => {
        const meta = cp2kBuilderStatusMeta(status);
        return `<span class="cp2k-builder-legend-item is-${escapeHtml(meta.key)}" title="${escapeHtml(meta.label)}">${escapeHtml(meta.symbol)} ${counts[status] || 0}</span>`;
      }).join("");
      const head = systems.map((system) => {
        const axis = cp2kBuilderAxisLabel(system, "system");
        return `<th title="${escapeHtml(axis.full)}"><span class="cp2k-builder-axis-label is-column">${escapeHtml(axis.short)}</span></th>`;
      }).join("");
      const rows = tasks.map((task) => {
        const taskAxis = cp2kBuilderAxisLabel(task, "task");
        const row = systems.map((system) => {
          const meta = cp2kBuilderStatusMeta(cp2kBuilderStatus(builder, task.id, system.id));
          const active = String(selectedSystem.id || "") === String(system.id || "") && String(selectedTask.id || "") === String(task.id || "");
          const cellTitle = `${String(task.label || task.id || "-")} / ${String(system.label || system.id || "-")} · ${String(builder?.status_labels?.[meta.key] || meta.label)}`;
          return `<td>
            <button type="button" class="cp2k-builder-matrix-cell is-${escapeHtml(meta.key)}${active ? " active" : ""}" data-cp2k-matrix-task="${encodeDataValue(String(task.id || ""))}" data-cp2k-matrix-system="${encodeDataValue(String(system.id || ""))}" title="${escapeHtml(cellTitle)}">
              <span class="cp2k-builder-matrix-symbol">${escapeHtml(meta.symbol)}</span>
            </button>
          </td>`;
        }).join("");
        return `<tr><th title="${escapeHtml(taskAxis.full)}"><span class="cp2k-builder-axis-label">${escapeHtml(taskAxis.short)}</span></th>${row}</tr>`;
      }).join("");
      updateElementHTML(
        els.cp2kBuilderMatrix,
        `
          <div class="cp2k-builder-table-meta">
            <span class="cp2k-builder-legend-item is-${escapeHtml(selectedStatusMeta.key)}" title="${escapeHtml(selectedStatusMeta.label)}">${escapeHtml(selectedStatusMeta.symbol)}</span>
            <span>${escapeHtml(String(selectedSystem.label || selectedSystem.id || "-"))} / ${escapeHtml(String(selectedTask.label || selectedTask.id || "-"))}</span>
            <span>${escapeHtml(String(tasks.length))}×${escapeHtml(String(systems.length))}</span>
            <div class="cp2k-builder-legend">${legend}</div>
          </div>
          <div class="cp2k-builder-table-wrap">
            <table class="cp2k-builder-table"><thead><tr><th title="任务 / 体系"><span class="cp2k-builder-axis-label is-column">任务</span></th>${head}</tr></thead><tbody>${rows}</tbody></table>
          </div>
        `,
      );
    }

    function renderCp2kSpecPanel(payload) {
      const { ensure, target, resources, submission_context: sub, cp2k_task_catalog: tasks } = payload;
      const builder = cp2kBuilderCatalog(payload);
      const disabled = !ensure.ok || !resources || !target.submit_root || !(tasks || []).length;
      const taskOptions = [{label: "Auto (Recommended)", value: "__auto__"}, ...(tasks || []).map(item => ({label: `${item.task_id} · ${item.display_name}`, value: item.task_id}))];
      syncSelectOptions(els.cp2kTaskSelect, taskOptions, "__auto__");
      const selectedTaskValue = els.cp2kTaskSelect.value || "__auto__";
      const preview = state.cp2kPreviewPayload && (selectedTaskValue === "__auto__" || state.cp2kPreviewPayload.task_id === selectedTaskValue)
        ? state.cp2kPreviewPayload
        : null;
      const recipeOptions = [{label: "None", value: ""}, ...((builder?.recipes || []).map(item => ({label: item.label || item.id, value: item.id})))];
      const systemOptions = (builder?.system_profiles || []).map(item => ({label: item.label || item.id, value: item.id}));
      const taskBlueprintOptions = (builder?.task_blueprints || []).map(item => ({label: item.label || item.id, value: item.id}));
      const previousTaskOptions = [{label: "None", value: "none"}, ...taskBlueprintOptions];
      const downstreamGoalOptions = (builder?.downstream_goals || []).map(item => ({label: item.label || item.id, value: item.id}));
      syncSelectOptions(els.cp2kRecipeSelect, recipeOptions);
      syncSelectOptions(els.cp2kBuilderSystemSelect, systemOptions);
      syncSelectOptions(els.cp2kBuilderTaskSelect, taskBlueprintOptions);
      syncSelectOptions(els.cp2kPreviousTaskSelect, previousTaskOptions, "none");
      syncSelectOptions(els.cp2kDownstreamGoalSelect, downstreamGoalOptions, "none");
      if ((!els.cp2kBuilderSystemSelect.value || !systemOptions.some(item => item.value === els.cp2kBuilderSystemSelect.value)) && systemOptions.length) {
        els.cp2kBuilderSystemSelect.value = preview?.assembly?.system_profile || systemOptions[0].value;
      }
      if ((!els.cp2kBuilderTaskSelect.value || !taskBlueprintOptions.some(item => item.value === els.cp2kBuilderTaskSelect.value)) && taskBlueprintOptions.length) {
        const defaultTask = taskBlueprintOptions.find(item => item.value === "geo_opt") || taskBlueprintOptions[0];
        els.cp2kBuilderTaskSelect.value = preview?.assembly?.task_blueprint || defaultTask.value;
      }
      if (!els.cp2kRecipeSelect.value && preview?.assembly?.recipe_id) {
        els.cp2kRecipeSelect.value = preview.assembly.recipe_id;
      }
      if ((!els.cp2kPreviousTaskSelect.value || !previousTaskOptions.some(item => item.value === els.cp2kPreviousTaskSelect.value)) && preview?.workflow_plan?.previous_task_blueprint) {
        els.cp2kPreviousTaskSelect.value = preview.workflow_plan.previous_task_blueprint;
      }
      if ((!els.cp2kDownstreamGoalSelect.value || !downstreamGoalOptions.some(item => item.value === els.cp2kDownstreamGoalSelect.value)) && preview?.workflow_plan?.downstream_goal) {
        els.cp2kDownstreamGoalSelect.value = preview.workflow_plan.downstream_goal;
      }
      if ((!state.cp2kBuilderPatchIds || !state.cp2kBuilderPatchIds.length) && (preview?.assembly?.patch_ids || []).length) {
        state.cp2kBuilderPatchIds = Array.from(preview.assembly.patch_ids);
      }
      const resolvedTaskId = selectedTaskValue === "__auto__" ? (preview?.task_id || "") : selectedTaskValue;
      const selectedTask = (tasks || []).find(item => item.task_id === resolvedTaskId) || null;
      const qOpts = resources ? resources.queues.map(q => q.name) : [];
      syncSelectOptions(els.cp2kQueueSelect, qOpts);
      const cp2kProfile = findTaskProfile(sub, "cp2k");
      const fallbackQueue = cp2kProfile?.recommended_now?.queue || sub?.recommended_now?.queue;
      if ((!state.cp2kQueueDirty || !qOpts.includes(els.cp2kQueueSelect.value)) && fallbackQueue && qOpts.includes(fallbackQueue)) {
        els.cp2kQueueSelect.value = fallbackQueue;
      }
      [els.cp2kRecipeSelect, els.cp2kBuilderSystemSelect, els.cp2kBuilderTaskSelect, els.cp2kPreviousTaskSelect, els.cp2kDownstreamGoalSelect, els.cp2kTaskSelect, els.cp2kCifInput, els.cp2kProjectNameInput, els.cp2kJobNameInput, els.cp2kQueueSelect, els.cp2kPpnInput, els.cp2kWalltimeInput, els.cp2kContextTextarea, els.cp2kInputTextarea, els.cp2kPreviewButton, els.cp2kExportLocalButton, els.cp2kSpecSubmitButton, els.cp2kBuilderMatrixToggle, els.cp2kBuilderPatchToggle].forEach(el => {
        if (el && el.disabled !== disabled) el.disabled = disabled;
      });
      if (disabled) {
        els.cp2kSpecSubmitStatus.textContent = tasks?.length ? "不可提交" : "无 CP2K 任务";
        els.cp2kSpecSubmitStatus.className = "status-pill warn";
        updateElementText(els.cp2kSpecNotes, "当前 target 没有开放 spec-driven CP2K 提交。");
        updateElementHTML(els.cp2kSpecPreviewGrid, `<div class="muted">No CP2K task catalog is available for this target.</div>`);
        updateElementHTML(els.cp2kPolicySummaryGrid, "");
        updateElementHTML(els.cp2kBuilderMatrix, `<div class="muted">No builder matrix configured.</div>`);
        updateElementHTML(els.cp2kBuilderPatchGrid, `<div class="muted">No builder patches configured.</div>`);
        renderCp2kBuilderVisibility(builder, els.cp2kBuilderSystemSelect.value, els.cp2kBuilderTaskSelect.value, {panelDisabled: true});
        updateElementText(els.cp2kScriptPreview, "No generated submit script preview yet.");
        return;
      }
      renderCp2kBuilderPatchGrid(builder, els.cp2kBuilderSystemSelect.value, els.cp2kBuilderTaskSelect.value);
      renderCp2kBuilderMatrix(builder, els.cp2kBuilderSystemSelect.value, els.cp2kBuilderTaskSelect.value);
      renderCp2kBuilderVisibility(builder, els.cp2kBuilderSystemSelect.value, els.cp2kBuilderTaskSelect.value);
      if (!state.cp2kPpnDirty && document.activeElement !== els.cp2kPpnInput) {
        const defaultPpn = queueDefaultPpn(resources, els.cp2kQueueSelect.value, 64);
        if (defaultPpn) els.cp2kPpnInput.value = defaultPpn;
      }
      if (!els.cp2kWalltimeInput.value && document.activeElement !== els.cp2kWalltimeInput) {
        els.cp2kWalltimeInput.value = cp2kProfile?.recommended_walltime || "";
      }
      els.cp2kSpecSubmitStatus.textContent = "等待任务选择";
      els.cp2kSpecSubmitStatus.className = "status-pill";
      const notes = [];
      const builderStatus = preview?.assembly?.status || cp2kBuilderStatus(builder, els.cp2kBuilderTaskSelect.value, els.cp2kBuilderSystemSelect.value);
      const builderSystem = (builder?.system_profiles || []).find(item => item.id === (preview?.assembly?.system_profile || els.cp2kBuilderSystemSelect.value));
      const builderTask = (builder?.task_blueprints || []).find(item => item.id === (preview?.assembly?.task_blueprint || els.cp2kBuilderTaskSelect.value));
      if (builderTask || builderSystem) {
        notes.push(`Builder: ${(builderSystem?.label || els.cp2kBuilderSystemSelect.value || "-")} · ${(builderTask?.label || els.cp2kBuilderTaskSelect.value || "-")} · ${(builder?.status_labels?.[builderStatus] || builderStatus)}.`);
      }
      if (preview?.assembly?.abstract_contract_family) {
        notes.push(`Contract: ${preview.assembly.abstract_contract_family}${preview?.assembly?.support_status_label ? ` · ${preview.assembly.support_status_label}` : ""}.`);
      }
      if (preview?.assembly?.effective_motherboard && preview?.assembly?.effective_motherboard !== preview?.assembly?.selected_motherboard) {
        notes.push(`Effective motherboard: ${preview.assembly.effective_motherboard}.`);
      }
      if ((preview?.assembly?.patch_ids || state.cp2kBuilderPatchIds || []).length) {
        notes.push(`Patches: ${(preview?.assembly?.patch_ids || state.cp2kBuilderPatchIds || []).join(", ")}.`);
      }
      if (preview?.assembly?.resolved_task_id) notes.push(`Resolved task_id: ${preview.assembly.resolved_task_id}.`);
      if (preview?.workflow_plan?.restart_mode_label) notes.push(`Workflow: ${preview.workflow_plan.restart_mode_label}.`);
      if ((preview?.workflow_plan?.inheritance || []).length) notes.push(`Inherit: ${(preview.workflow_plan.inheritance || []).join(", ")}.`);
      if ((preview?.workflow_plan?.next_steps || []).length) notes.push(`Next: ${(preview.workflow_plan.next_steps || []).map(item => item.task_blueprint).join(" -> ")}.`);
      if (selectedTask?.required_human_confirmation?.length) notes.push(`Required confirmation: ${selectedTask.required_human_confirmation.join(", ")}`);
      if (selectedTask?.applicability?.default_spin_assumption) notes.push(`Spin assumption: ${selectedTask.applicability.default_spin_assumption}`);
      if (cp2kProfile?.recommended_now?.queue) notes.push(`CP2K profile defaults to ${cp2kProfile.recommended_now.queue}.`);
      if (preview?.material_profile?.label) notes.push(`Derived profile: ${preview.material_profile.label}${preview.material_profile.auto_selected ? " (auto)" : ""}.`);
      if (preview?.periodicity_recommendation?.recommended_periodicity) {
        const pbc = preview.periodicity_recommendation;
        notes.push(`PBC recommendation: ${pbc.recommended_periodicity} (applied ${pbc.applied_periodicity}${pbc.matches_applied ? ", matched" : ", differs from current task"}).`);
      }
      if (preview?.task_selection?.mode === "auto") notes.push(`Auto-selected task: ${preview.task_selection.display_name} (${preview.task_selection.confidence}).`);
      if (preview?.task_advice?.fit_label) notes.push(`Task fit: ${preview.task_advice.fit_label}.`);
      if (state.cp2kOverridesDirty) notes.push("Parameter overrides changed; regenerate preview before submit.");
      if (preview?.warnings?.length) notes.push(`Preview warnings: ${preview.warnings.join(" ")}`);
      updateElementText(els.cp2kSpecNotes, notes.join(" "));
      if (!preview && !els.cp2kInputTextarea.value.trim()) {
        els.cp2kInputTextarea.value = "";
      }
      renderCp2kParameterOverrides(preview);
      renderCp2kPolicySummary(preview);
      renderCp2kParameterValidation();
      updateElementText(els.cp2kScriptPreview, preview?.script_content || "No generated submit script preview yet.");
      const renderPreviewValue = (value, strong = false) => `<div class="form-value${strong ? " form-value-strong" : ""}">${escapeHtml(value ?? "-")}</div>`;
      const policyHints = formatCp2kPolicyHints(preview);
      const previewHtml = selectedTask ? `
        <div class="form-group"><span class="form-label">Builder Status</span><div>${cp2kBuilderStatusBadge(builderStatus)}</div></div>
        <div class="form-group"><span class="form-label">Contract Family</span>${renderPreviewValue(preview?.assembly?.abstract_contract_family || "-")}</div>
        <div class="form-group"><span class="form-label">Support Status</span>${renderPreviewValue(preview?.assembly?.support_status_label || "-")}</div>
        <div class="form-group"><span class="form-label">Builder System</span>${renderPreviewValue(preview?.assembly?.system_profile || els.cp2kBuilderSystemSelect.value || "-")}</div>
        <div class="form-group"><span class="form-label">Effective Motherboard</span>${renderPreviewValue(preview?.assembly?.effective_motherboard || "-")}</div>
        <div class="form-group"><span class="form-label">Builder Task</span>${renderPreviewValue(preview?.assembly?.task_blueprint || els.cp2kBuilderTaskSelect.value || "-")}</div>
        <div class="form-group"><span class="form-label">Builder Patches</span>${renderPreviewValue((preview?.assembly?.patch_ids || state.cp2kBuilderPatchIds || []).join(", ") || "-")}</div>
        <div class="form-group"><span class="form-label">Workflow Restart</span>${renderPreviewValue(preview?.workflow_plan?.restart_mode_label || "-")}</div>
        <div class="form-group"><span class="form-label">Workflow Inheritance</span>${renderPreviewValue((preview?.workflow_plan?.inheritance || []).join(", ") || "-")}</div>
        <div class="form-group"><span class="form-label">Workflow Next Steps</span>${renderPreviewValue((preview?.workflow_plan?.next_steps || []).map(item => `${item.task_blueprint}: ${item.reason}`).join(" | ") || "-")}</div>
        <div class="form-group"><span class="form-label">Workflow TODOs</span>${renderPreviewValue((preview?.workflow_plan?.todos || []).join(" ") || "-")}</div>
        <div class="form-group"><span class="form-label">Handoff Files</span>${renderPreviewValue((preview?.output_bundles?.handoff?.required_from_current_step || []).join(", ") || "-")}</div>
        <div class="form-group"><span class="form-label">Next Task Outputs</span>${renderPreviewValue((preview?.output_bundles?.next_task_expected_outputs || []).map(item => item.artifact).join(", ") || "-")}</div>
        <div class="form-group"><span class="form-label">Task ID</span>${renderPreviewValue(selectedTask.task_id, true)}</div>
        <div class="form-group"><span class="form-label">Display Name</span>${renderPreviewValue(selectedTask.display_name || "-")}</div>
        <div class="form-group"><span class="form-label">Task Selection</span>${renderPreviewValue(preview?.task_selection ? `${preview.task_selection.mode} · ${preview.task_selection.confidence}` : (selectedTaskValue === "__auto__" ? "Auto will choose after preview." : "manual"))}</div>
        <div class="form-group"><span class="form-label">Summary</span>${renderPreviewValue(selectedTask.summary || "-")}</div>
        <div class="form-group"><span class="form-label">Recommended Queue</span>${renderPreviewValue(cp2kProfile?.recommended_now?.queue || "-")}</div>
        <div class="form-group"><span class="form-label">Required Fields</span>${renderPreviewValue((selectedTask.required_human_confirmation || []).join(", ") || "-")}</div>
        <div class="form-group"><span class="form-label">Applicability</span>${renderPreviewValue(`${selectedTask.applicability?.periodicity || "-"} · gamma_only=${selectedTask.applicability?.gamma_only ? "yes" : "no"} · metal_ok=${selectedTask.applicability?.metal_ok ? "yes" : "no"}`)}</div>
        <div class="form-group"><span class="form-label">Structure</span>${renderPreviewValue(preview ? `${preview.structure_summary?.formula || "-"} · ${preview.structure_summary?.natoms || "-"} atoms` : "Upload a CIF or POSCAR to build structure blocks and parameter defaults.")}</div>
        <div class="form-group"><span class="form-label">Applied PBC</span>${renderPreviewValue(preview?.periodicity_recommendation?.applied_periodicity || preview?.structure_summary?.periodicity || "-")}</div>
        <div class="form-group"><span class="form-label">Recommended PBC</span>${renderPreviewValue(preview?.periodicity_recommendation?.recommended_periodicity || "-")}</div>
        <div class="form-group"><span class="form-label">PBC Reason</span>${renderPreviewValue((preview?.periodicity_recommendation?.reasons || []).join(" ") || "-")}</div>
        <div class="form-group"><span class="form-label">Material Profile</span>${renderPreviewValue(preview?.material_profile ? `${preview.material_profile.label} (${preview.material_profile.auto_selected ? "auto" : "manual"})` : "-")}</div>
        <div class="form-group"><span class="form-label">Material Reasons</span>${renderPreviewValue((preview?.material_profile?.reasons || []).join(" ") || "-")}</div>
        <div class="form-group"><span class="form-label">Task Fit</span>${renderPreviewValue(preview?.task_advice ? `${preview.task_advice.fit_label} (${preview.task_advice.fit})` : "-")}</div>
        <div class="form-group"><span class="form-label">Task Advice</span>${renderPreviewValue((preview?.task_advice?.reasons || []).join(" ") || "-")}</div>
        <div class="form-group"><span class="form-label">Alternative Tasks</span>${renderPreviewValue((preview?.task_advice?.alternatives || []).map(item => `${item.task_id}: ${item.reason}`).join(" | ") || "-")}</div>
        <div class="form-group"><span class="form-label">Precision Tier</span>${renderPreviewValue(preview?.precision_policy?.label || "-")}</div>
        <div class="form-group"><span class="form-label">Suggested K-Mesh</span>${renderPreviewValue(preview?.structure_summary?.suggested_k_mesh || "-")}</div>
        <div class="form-group"><span class="form-label">Target K Spacing</span>${renderPreviewValue(preview?.structure_summary?.target_k_spacing_ang_inv || "-")}</div>
        <div class="form-group"><span class="form-label">Default Accuracy</span>${renderPreviewValue(preview?.precision_policy ? `CUTOFF ${preview.precision_policy.cutoff_ry} Ry · REL_CUTOFF ${preview.precision_policy.rel_cutoff_ry} Ry · MAX_SCF ${preview.precision_policy.max_scf}` : "-")}</div>
        <div class="form-group"><span class="form-label">Preview Queue</span>${renderPreviewValue(preview?.queue || els.cp2kQueueSelect.value || "-")}</div>
        <div class="form-group"><span class="form-label">Preview Walltime</span>${renderPreviewValue(preview?.walltime || els.cp2kWalltimeInput.value || "-")}</div>
        <div class="form-group" style="grid-column: 1 / -1;"><span class="form-label">Policy Hints</span>${renderPreviewValue(policyHints || "-", false)}</div>
      ` : "";
      updateElementHTML(els.cp2kSpecPreviewGrid, previewHtml);
    }

    function humanizeCp2kPolicyLayer(layer) {
      return ({
        task_base: "Task Base",
        task_family_modifiers: "Task Family",
        motherboard_defaults: "Motherboard",
        derived_profile_modifiers: "Derived Profile",
        cif_computed_values: "CIF Computed",
        workflow_downstream_modifiers: "Workflow",
        patch_modifiers: "Patch",
        user_form_overrides: "User Override",
      })[String(layer || "")] || String(layer || "-");
    }

    function summarizeCp2kPolicyOrigin(origin, fallback) {
      if (!origin || typeof origin !== "object") return fallback || "-";
      const layer = humanizeCp2kPolicyLayer(origin.layer);
      const ruleId = String(origin.rule_id || "").trim();
      return ruleId ? `${layer} · ${ruleId}` : layer;
    }

    function cp2kPolicyOutput(preview) {
      const payload = preview?.policy_output;
      return payload && typeof payload === "object" ? payload : {};
    }

    function cp2kPolicyParameters(preview) {
      const raw = cp2kPolicyOutput(preview).parameters;
      if (raw && typeof raw === "object") return raw;
      return preview?.parameter_values || {};
    }

    function cp2kPolicyHiddenParameters(preview) {
      const raw = cp2kPolicyOutput(preview).hidden_parameters;
      return raw && typeof raw === "object" ? raw : {};
    }

    function cp2kPolicyProvenance(preview) {
      const raw = cp2kPolicyOutput(preview).provenance;
      return raw && typeof raw === "object" ? raw : {};
    }

    function cp2kPolicyValidations(preview) {
      const direct = cp2kPolicyOutput(preview).validations;
      return Array.isArray(direct) ? direct : [];
    }

    function cp2kPolicyRouteDecision(preview) {
      const raw = cp2kPolicyOutput(preview).route_decision;
      return raw && typeof raw === "object" ? raw : {};
    }

    function cp2kPolicyValue(preview, key, {hidden = false} = {}) {
      const source = hidden ? cp2kPolicyHiddenParameters(preview) : cp2kPolicyParameters(preview);
      return source ? source[key] : undefined;
    }

    function formatCp2kKMesh(preview) {
      const params = cp2kPolicyParameters(preview);
      const mesh = ["KX", "KY", "KZ"].map((key) => params?.[key]);
      if (mesh.some((value) => value === undefined || value === null || String(value).trim() === "")) return "";
      return `${mesh[0]} x ${mesh[1]} x ${mesh[2]}`;
    }

    function cp2kParameterSourceText(key, preview) {
      const detail = cp2kPolicyProvenance(preview)?.[key];
      const origin = detail?.final_origin;
      if (origin) return summarizeCp2kPolicyOrigin(origin, "-");
      return "-";
    }

    function cp2kPolicyValidationBuckets(preview) {
      const validations = cp2kPolicyValidations(preview);
      const warnings = validations.filter((item) => String(item?.kind || "").toLowerCase() === "warn");
      const blocked = validations.filter((item) => Boolean(item?.blocking) || String(item?.kind || "").toLowerCase() === "forbid" || String(item?.kind || "").toLowerCase() === "require");
      return {validations, warnings, blocked};
    }

    function formatCp2kRouteSignalSummary(route) {
      const inputs = route?.route_inputs;
      if (!inputs || typeof inputs !== "object") return "";
      const flags = [];
      if (inputs.recommended_periodicity) flags.push(`PBC=${inputs.recommended_periodicity}`);
      if (inputs.slab_like) flags.push("slab_like");
      if (inputs.interface_like) flags.push("interface_like");
      if (inputs.liquid_like) flags.push("liquid_like");
      if (inputs.large_cell) flags.push("large_cell");
      if (inputs.vacuum_axis) flags.push(`vacuum=${inputs.vacuum_axis}`);
      if (inputs.metallic_risk) flags.push("metallic_risk");
      return flags.join(" · ");
    }

    function cp2kRouteRecommendationStatus(preview) {
      const route = cp2kPolicyRouteDecision(preview);
      const {warnings, blocked} = cp2kPolicyValidationBuckets(preview);
      const confidence = String(route?.metallicity_confidence || "").trim();
      if (blocked.length) return "Recommended starting point only; structured policy checks still require confirmation.";
      if (warnings.length) return "Recommended starting point; review structured warnings before treating it as a higher-confidence setup.";
      if (confidence === "high") return "Recommended starting point with no current structured route warnings and high metallicity confidence.";
      if (confidence) return `Recommended starting point with no current structured route warnings; metallicity confidence is ${confidence}.`;
      return "Recommended starting point with no current structured route warnings.";
    }

    function formatCp2kPolicyHints(preview) {
      if (!preview) return "";
      const route = cp2kPolicyRouteDecision(preview);
      const hidden = cp2kPolicyHiddenParameters(preview);
      const {warnings, blocked} = cp2kPolicyValidationBuckets(preview);
      const warningMessages = warnings.map((item) => item?.message).filter(Boolean);
      const blockedMessages = blocked.map((item) => item?.message).filter(Boolean);
      const hints = [];
      if (route.sampling_mode) hints.push(`Recommended sampling: ${route.sampling_mode}`);
      if (route.estimated_kmesh?.label) hints.push(`Estimated k-mesh: ${route.estimated_kmesh.label}`);
      if (route.scf_route) hints.push(`Recommended SCF: ${route.scf_route}`);
      if (route.metallicity_confidence) hints.push(`Metallicity confidence: ${route.metallicity_confidence}`);
      const recommendationStatus = cp2kRouteRecommendationStatus(preview);
      if (recommendationStatus) hints.push(recommendationStatus);
      if (hidden.SAMPLING_MODE) hints.push(`Rendered sampling: ${hidden.SAMPLING_MODE}`);
      if (hidden.SAMPLING_SEED_CLASS) hints.push(`Seed: ${hidden.SAMPLING_SEED_CLASS}`);
      if (hidden.WFN_RESTART_RECOMMENDED) hints.push("WFN restart recommended");
      if (hidden.FOLLOWON_FINAL_STATIC_REQUIRED) hints.push("Needs final static follow-on");
      if (hidden.FOLLOWON_BRIDGE_STATIC_REQUIRED) hints.push("Needs bridge static follow-on");
      if (hidden.FOLLOWON_ABSTRACT_FAMILY) hints.push(`Follow-on family: ${hidden.FOLLOWON_ABSTRACT_FAMILY}`);
      if (hidden.FOLLOWON_ENABLE_CHARGES_PATCH) hints.push("Follow-on charges patch");
      if (hidden.FOLLOWON_ENABLE_CUBES) hints.push("Follow-on cubes");
      if (hidden.FOLLOWON_ENABLE_MO_MOLDEN) hints.push("Follow-on MO/Molden");
      if (warningMessages.length) hints.push(`Policy warnings: ${warningMessages.join(" ")}`);
      if (blockedMessages.length) hints.push(`Blocked requirements: ${blockedMessages.join(" ")}`);
      return hints.join(" · ");
    }

    function formatCp2kPolicyGroup(title, items, {wide = false} = {}) {
      const filtered = (items || []).filter((item) => item && item.value !== undefined && item.value !== null && String(item.value).trim() !== "");
      if (!filtered.length) return "";
      const rows = filtered.map((item) => `
        <div style="display:flex; justify-content:space-between; gap:10px; padding:4px 0; border-bottom:1px solid rgba(0,0,0,0.06);">
          <span class="muted" style="font-size:12px;">${escapeHtml(item.label || "-")}</span>
          <span style="font-size:12px; text-align:right;">${escapeHtml(String(item.value))}</span>
        </div>
      `).join("");
      return `
        <div class="form-group" style="${wide ? "grid-column: 1 / -1;" : ""} margin:0; padding:12px; border:1px solid rgba(0,0,0,0.08); border-radius:12px; background:rgba(0,0,0,0.02);">
          <div style="font-weight:600; margin-bottom:8px;">${escapeHtml(title)}</div>
          ${rows}
        </div>
      `;
    }

    function formatCp2kProvenanceGroups(preview) {
      const detail = cp2kPolicyProvenance(preview);
      const grouped = {};
      Object.entries(detail).forEach(([key, entry]) => {
        const origin = entry?.final_origin || {};
        const layer = humanizeCp2kPolicyLayer(origin.layer || "Unknown");
        const label = cp2kParameterMeta[key]?.label || key;
        if (!grouped[layer]) grouped[layer] = [];
        grouped[layer].push(`${label}${origin.rule_id ? ` (${origin.rule_id})` : ""}`);
      });
      return Object.entries(grouped).map(([layer, params]) => ({
        label: layer,
        value: params.join(", "),
      }));
    }

    function renderCp2kPolicySummary(preview) {
      if (!els.cp2kPolicySummaryGrid) return;
      if (!preview?.policy_output) {
        updateElementHTML(els.cp2kPolicySummaryGrid, "");
        return;
      }
      const params = cp2kPolicyParameters(preview);
      const hidden = cp2kPolicyHiddenParameters(preview);
      const route = cp2kPolicyRouteDecision(preview);
      const {validations, warnings, blocked} = cp2kPolicyValidationBuckets(preview);
      const routeStatusItems = [
        {label: "Recommendation Status", value: cp2kRouteRecommendationStatus(preview)},
        {label: "Blocking Checks", value: blocked.length ? `${blocked.length}` : "none"},
        {label: "Warnings", value: warnings.length ? `${warnings.length}` : "none"},
        {label: "Route Signals", value: formatCp2kRouteSignalSummary(route)},
      ];
      const routeSamplingItems = [
        {label: "Recommended Sampling", value: route.sampling_mode},
        {label: "Estimated K Mesh", value: route.estimated_kmesh?.label},
        {label: "Target Spacing", value: route.estimated_kmesh?.target_spacing_ang_inv},
        {label: "Recommended PBC", value: route.route_inputs?.recommended_periodicity},
        {label: "Vacuum Axis", value: route.route_inputs?.vacuum_axis},
      ];
      const routeScfItems = [
        {label: "Recommended SCF", value: route.scf_route},
        {label: "Metallicity Confidence", value: route.metallicity_confidence},
        {label: "Metallic Risk", value: route.route_inputs?.metallic_risk === true ? "true" : (route.route_inputs?.metallic_risk === false ? "false" : "")},
        {label: "Metallic Risk Level", value: route.route_inputs?.metallic_risk_level},
        {label: "Motherboard", value: route.route_inputs?.motherboard},
      ];
      const routeReasoningItems = (Array.isArray(route.route_reasoning) ? route.route_reasoning : []).map((item, index) => ({
        label: `Reason ${index + 1}`,
        value: item,
      }));
      const samplingItems = [
        {label: "Rendered Sampling", value: hidden.SAMPLING_MODE},
        {label: "Seed Class", value: hidden.SAMPLING_SEED_CLASS},
        {label: "K Mesh", value: formatCp2kKMesh(preview)},
        {label: "Effective Spacing", value: hidden.KPOINT_SPACING_ANG_INV},
      ];
      const scfItems = [
        {label: "CUTOFF", value: params.CUTOFF_RY},
        {label: "REL_CUTOFF", value: params.REL_CUTOFF_RY},
        {label: "EPS_SCF", value: params.EPS_SCF},
        {label: "MAX_SCF", value: params.MAX_SCF},
        {label: "SCF_GUESS", value: params.SCF_GUESS},
        {label: "QS", value: params.QS_EXTRAPOLATION},
      ];
      const geometryItems = [
        {label: "MAX_GEO_ITER", value: params.MAX_GEO_ITER},
        {label: "MAX_CELL_ITER", value: params.MAX_CELL_ITER},
        {label: "MAX_FORCE", value: params.MAX_FORCE},
        {label: "PRESS_TOL", value: params.PRESSURE_TOLERANCE_BAR},
        {label: "KEEP_SYMMETRY", value: params.KEEP_SYMMETRY},
      ];
      const mdItems = [
        {label: "TIMESTEP", value: params.TIMESTEP_FS},
        {label: "TEMP", value: params.TEMPERATURE_K},
        {label: "THERMOSTAT", value: params.THERMOSTAT_TYPE},
        {label: "THERMO TAU", value: params.THERMO_TIMECON_FS},
        {label: "PRESSURE", value: params.PRESSURE_BAR},
        {label: "BARO TAU", value: params.BARO_TIMECON_FS},
      ];
      const workflowItems = [
        {label: "Restart", value: preview?.workflow_plan?.restart_mode},
        {label: "Downstream", value: preview?.workflow_plan?.downstream_goal},
        {label: "Final Static", value: hidden.FOLLOWON_FINAL_STATIC_REQUIRED ? "yes" : ""},
        {label: "Bridge Static", value: hidden.FOLLOWON_BRIDGE_STATIC_REQUIRED ? "yes" : ""},
        {label: "Follow-on Family", value: hidden.FOLLOWON_ABSTRACT_FAMILY},
        {label: "WFN Restart", value: hidden.WFN_RESTART_RECOMMENDED ? "recommended" : ""},
      ];
      const restartItems = [
        {label: "Poisson", value: params.POISSON_SOLVER},
        {label: "WFN File", value: params.WFN_RESTART_FILE_NAME},
        {label: "WFN Line", value: params.WFN_RESTART_LINE_OPTIONAL},
      ];
      const advancedItems = [
        {label: "Optimizer", value: params.OPTIMIZER},
        {label: "Smear", value: params.SCF_SMEAR_METHOD},
        {label: "NOSE LENGTH", value: params.NOSE_LENGTH},
        {label: "NOSE MTS", value: params.NOSE_MTS},
        {label: "NOSE YOSHIDA", value: params.NOSE_YOSHIDA},
        {label: "OUTER EPS", value: params.OUTER_EPS_SCF},
        {label: "OUTER MAX", value: params.OUTER_MAX_SCF},
      ];
      const validationItems = validations.map((item) => ({
        label: `${String(item?.kind || item?.severity || "validation").toUpperCase()}${item?.parameter ? ` · ${item.parameter}` : ""}`,
        value: `${item?.code ? `[${item.code}] ` : ""}${item?.message || ""}${item?.condition ? ` (${item.condition})` : ""}`,
      }));
      const provenanceItems = formatCp2kProvenanceGroups(preview);
      const html = [
        formatCp2kPolicyGroup("Route Status", routeStatusItems, {wide: true}),
        formatCp2kPolicyGroup("Sampling Decision", routeSamplingItems),
        formatCp2kPolicyGroup("SCF Route Decision", routeScfItems),
        formatCp2kPolicyGroup("Route Reasoning", routeReasoningItems, {wide: true}),
        formatCp2kPolicyGroup("Structured Validations", validationItems, {wide: true}),
        formatCp2kPolicyGroup("Rendered Sampling Defaults", samplingItems),
        formatCp2kPolicyGroup("Rendered SCF Defaults", scfItems),
        formatCp2kPolicyGroup("Geometry", geometryItems),
        formatCp2kPolicyGroup("MD / Thermostat", mdItems),
        formatCp2kPolicyGroup("Workflow", workflowItems),
        formatCp2kPolicyGroup("Restart / Poisson", restartItems),
        formatCp2kPolicyGroup("Advanced Controls", advancedItems),
        formatCp2kPolicyGroup("Parameter Sources", provenanceItems, {wide: true}),
      ].filter(Boolean).join("");
      updateElementHTML(els.cp2kPolicySummaryGrid, html || `<div class="muted">No grouped policy summary available yet.</div>`);
    }

    function renderCp2kParameterOverrides(preview) {
      const values = Object.keys(state.cp2kParameterValues || {}).length ? state.cp2kParameterValues : (preview?.parameter_values || {});
      const keys = cp2kParameterOrder.filter(key => Object.prototype.hasOwnProperty.call(values, key));
      if (!keys.length) {
        updateElementHTML(els.cp2kParameterOverrideGrid, "");
        if (els.cp2kSyncParamsButton) els.cp2kSyncParamsButton.disabled = true;
        return;
      }
      if (els.cp2kSyncParamsButton) els.cp2kSyncParamsButton.disabled = state.cp2kParameterMismatchKeys.length === 0;
      const html = keys.map((key) => {
        const meta = cp2kParameterMeta[key];
        if (!meta) return "";
        const value = values[key] ?? "";
        let control = "";
        if (meta.type === "select") {
          control = `<select class="input-control" data-cp2k-param="${escapeHtml(key)}">${meta.options.map(item => `<option value="${escapeHtml(item.value)}"${String(value) === item.value ? " selected" : ""}>${escapeHtml(item.label)}</option>`).join("")}</select>`;
        } else {
          control = `<input class="input-control" data-cp2k-param="${escapeHtml(key)}" type="${meta.type}" step="${escapeHtml(meta.step || "any")}" value="${escapeHtml(String(value))}">`;
        }
        const sourceText = cp2kParameterSourceText(key, preview);
        return `
          <div class="form-group">
            <span class="form-label">${escapeHtml(meta.label)}</span>
            ${control}
            <div class="muted" style="font-size:12px; margin-top:4px;">Source: ${escapeHtml(sourceText)}</div>
          </div>
        `;
      }).join("");
      updateElementHTML(els.cp2kParameterOverrideGrid, html);
    }

    function parseCp2kParametersFromInput(text) {
      const parsed = {};
      if (!text || !String(text).trim()) return parsed;
      Object.entries(cp2kInputParameterPatterns).forEach(([key, pattern]) => {
        const match = String(text).match(pattern);
        if (match && match[1] !== undefined) {
          parsed[key] = String(match[1]).trim();
        }
      });
      const kMatch = String(text).match(/^\\s*SCHEME\\s+MONKHORST-PACK\\s+(\\S+)\\s+(\\S+)\\s+(\\S+)\\s*$/im);
      if (kMatch) {
        parsed.KX = kMatch[1];
        parsed.KY = kMatch[2];
        parsed.KZ = kMatch[3];
      }
      return parsed;
    }

    function compareCp2kParameterValues(formValues, parsedValues) {
      const mismatches = [];
      cp2kParameterOrder.forEach((key) => {
        if (!Object.prototype.hasOwnProperty.call(formValues || {}, key)) return;
        if (!Object.prototype.hasOwnProperty.call(parsedValues || {}, key)) return;
        const meta = cp2kParameterMeta[key] || {};
        if (!_cp2kParameterValuesEqual(formValues[key], parsedValues[key], meta)) mismatches.push(key);
      });
      return mismatches;
    }

    function _cp2kParameterValuesEqual(leftValue, rightValue, meta) {
      const leftText = String(leftValue ?? "").trim();
      const rightText = String(rightValue ?? "").trim();
      if (!leftText && !rightText) return true;
      if (meta?.type === "number") {
        const leftNumber = Number(leftText);
        const rightNumber = Number(rightText);
        if (Number.isFinite(leftNumber) && Number.isFinite(rightNumber)) {
          const scale = Math.max(1, Math.abs(leftNumber), Math.abs(rightNumber));
          return Math.abs(leftNumber - rightNumber) <= scale * 1e-12;
        }
      }
      return leftText.toUpperCase() === rightText.toUpperCase();
    }

    function refreshCp2kInputParameterState() {
      state.cp2kParsedInputParameters = parseCp2kParametersFromInput(els.cp2kInputTextarea.value || "");
      state.cp2kParameterMismatchKeys = compareCp2kParameterValues(state.cp2kParameterValues || {}, state.cp2kParsedInputParameters || {});
      renderCp2kParameterValidation();
    }

    function renderCp2kParameterValidation() {
      if (!els.cp2kParameterValidation) return;
      if (state.cp2kOverridesDirty) {
        updateElementText(els.cp2kParameterValidation, "Parameter form changed after the last preview. Regenerate preview to refresh input.inp.");
      } else if ((state.cp2kParameterMismatchKeys || []).length) {
        updateElementText(els.cp2kParameterValidation, `input.inp currently differs from the parameter form for: ${state.cp2kParameterMismatchKeys.join(", ")}. Sync from input or regenerate preview.`);
      } else if (Object.keys(state.cp2kParameterValues || {}).length) {
        updateElementText(els.cp2kParameterValidation, "Parameter form and input.inp are consistent.");
      } else {
        updateElementText(els.cp2kParameterValidation, "Generate a preview first to activate parameter validation.");
      }
      if (els.cp2kSyncParamsButton) {
        els.cp2kSyncParamsButton.disabled = (state.cp2kParameterMismatchKeys || []).length === 0;
      }
    }

    function syncCp2kParametersFromInput() {
      refreshCp2kInputParameterState();
      if (!(state.cp2kParameterMismatchKeys || []).length) {
        return;
      }
      state.cp2kParameterMismatchKeys.forEach((key) => {
        if (Object.prototype.hasOwnProperty.call(state.cp2kParsedInputParameters || {}, key)) {
          state.cp2kParameterValues[key] = state.cp2kParsedInputParameters[key];
        }
      });
      state.cp2kParameterMismatchKeys = [];
      state.cp2kOverridesDirty = false;
      renderCp2kParameterOverrides(state.cp2kPreviewPayload);
      renderCp2kParameterValidation();
    }

    function syncTemplateInputFiles(selectedTpl, files) {
      const exts = selectedTpl?.input_extensions || [];
      if(!exts.length) {
        syncSelectOptions(els.tInputFileSelect, []);
        els.tInputFileSelect.disabled = true;
        return;
      }
      const valid = files
        .map(f => {
          const full = f.webkitRelativePath || f.name;
          const parts = full.split('/').filter(Boolean);
          const relative = parts.length > 1 ? parts.slice(1).join('/') : parts[0];
          return relative || full;
        })
        .filter(n => exts.some(e=>n.toLowerCase().endsWith(e)));
      syncSelectOptions(els.tInputFileSelect, valid.map(v => ({label: v, value: v})));
      els.tInputFileSelect.disabled = valid.length === 0;
    }

    function formatBatchSubmitResult(data) {
      const submitted = data.submitted || [];
      const skipped = data.skipped || [];
      const lines = [
        "Batch submitted",
        `Project: ${data.project_name || "-"}`,
        `Attempts submitted: ${submitted.length}`,
      ];
      submitted.forEach(item => {
        const idPart = item.run_id ? `run ${item.run_id}` : (item.job_id ? `job ${item.job_id}` : "submitted");
        lines.push(`- ${item.attempt_name || item.job_name || "-"}: ${idPart}`);
      });
      if (skipped.length) {
        lines.push("Skipped:");
        skipped.forEach(item => {
          lines.push(`- ${item.name || "-"}: ${item.reason || "-"}`);
        });
      }
      return lines.join("\\n");
    }

    async function submitUploadedTask() {
      if (!state.currentPayload) return;
      const uploadSelection = currentUploadSelection(els.folderInput, els.folderZipInput);
      const files = uploadSelection.files;
      if(files.length === 0) {
        els.submitStatus.textContent = "无目录或 ZIP"; return;
      }
      const batchSelection = uploadSelection.source === "directory"
        ? detectBatchSubdirectoryUpload(files)
        : {enabled: false, subdirectories: []};
      els.submitButton.disabled = true;
      els.submitStatus.textContent = batchSelection.enabled
        ? "Submitting batch..."
        : (uploadSelection.source === "zip" ? "Uploading ZIP..." : "Uploading...");
      els.submitResult.className = "submit-result hidden";
      
      const fd = new FormData();
      fd.append("mode", "direct");
      files.forEach(f => fd.append("files", f, f.webkitRelativePath||f.name));
      if(batchSelection.enabled) {
        fd.append("batch_mode", "subdirectories");
      } else if(els.jobNameInput.value) {
        fd.append("job_name", els.jobNameInput.value.trim());
      }
      if(els.projectNameInput.value) fd.append("project_name", els.projectNameInput.value.trim());
      if(els.taskProfileSelect.value) fd.append("task_profile", els.taskProfileSelect.value);
      if(els.queueSelect.value) fd.append("queue", els.queueSelect.value);

      try {
        const res = await fetch(`/api/targets/${encodeURIComponent(state.selectedTarget)}/submit-task`, { method: "POST", body: fd });
        const data = await res.json();
        if(!res.ok) throw new Error(data.error);
        els.submitResult.className = "submit-result success";
        els.submitResult.textContent = data.batch_mode
          ? formatBatchSubmitResult(data)
          : `Success\nJob ID: ${data.job_id}\nQueue: ${data.queue}\nRemote: ${data.remote_dir}`;
        els.submitStatus.textContent = "Done";
        loadSnapshot();
      } catch (err) {
        els.submitResult.className = "submit-result error";
        els.submitResult.textContent = String(err);
      } finally { els.submitButton.disabled = false; }
    }

    async function submitGeneratedTask() {
      if (!state.currentPayload) return;
      const uploadSelection = currentUploadSelection(els.tFolderInput, els.tZipInput);
      const files = uploadSelection.files;
      if(files.length === 0) {
        els.tSubStatus.textContent = "无目录或 ZIP"; return;
      }
      const batchSelection = uploadSelection.source === "directory"
        ? detectBatchSubdirectoryUpload(files)
        : {enabled: false, subdirectories: []};
      const selectedTpl = (state.currentPayload.generated_templates || []).find(t => t.software === els.tSoftSelect.value) || null;
      els.tSubBtn.disabled = true;
      els.tSubStatus.textContent = batchSelection.enabled
        ? "Submitting batch..."
        : (uploadSelection.source === "zip"
          ? "Uploading ZIP..."
          : "Generating...");
      els.tSubResult.className = "submit-result hidden";

      const fd = new FormData();
      fd.append("mode", "generated");
      files.forEach(f => fd.append("files", f, f.webkitRelativePath||f.name));
      if(batchSelection.enabled) fd.append("batch_mode", "subdirectories");
      if(els.tSoftSelect.value) fd.append("software", els.tSoftSelect.value);
      if(!batchSelection.enabled && els.tJobNameInput.value) fd.append("job_name", els.tJobNameInput.value.trim());
      if(els.tProjectNameInput.value) fd.append("project_name", els.tProjectNameInput.value.trim());
      if(selectedTpl?.task_profile) fd.append("task_profile", selectedTpl.task_profile);
      if(els.tQueueSelect.value) fd.append("queue", els.tQueueSelect.value);
      if(els.tPpn.value) fd.append("ppn", els.tPpn.value.trim());
      if(els.tWalltime.value) fd.append("walltime", els.tWalltime.value.trim());
      if(!els.tInputFileSelect.disabled && els.tInputFileSelect.value) fd.append("input_file", els.tInputFileSelect.value);

      try {
        const res = await fetch(`/api/targets/${encodeURIComponent(state.selectedTarget)}/submit-task`, { method: "POST", body: fd });
        const data = await res.json();
        if(!res.ok) throw new Error(data.error);
        els.tSubResult.className = "submit-result success";
        if (data.batch_mode) {
          els.tSubResult.textContent = formatBatchSubmitResult(data);
        } else {
          const extraLine = data.ppn ? `\nPPN: ${data.ppn}` : "";
          const runLine = data.run_id ? `\nRun ID: ${data.run_id}` : "";
          const projectLine = data.project_name ? `\nProject: ${data.project_name}` : "";
          els.tSubResult.textContent = `Success\nJob ID: ${data.job_id}${runLine}${projectLine}\nQueue: ${data.queue}${extraLine}\nRemote: ${data.remote_dir}`;
        }
        els.tSubStatus.textContent = "Done";
        loadSnapshot();
      } catch (err) {
        els.tSubResult.className = "submit-result error";
        els.tSubResult.textContent = String(err);
      } finally {
        els.tSubBtn.disabled = false;
      }
    }

    async function previewCp2kSpecTask() {
      if (!state.currentPayload) return;
      const taskId = els.cp2kTaskSelect.value === "__auto__" ? "" : (els.cp2kTaskSelect.value || "");
      const builderEnabled = !taskId && !!(els.cp2kBuilderSystemSelect.value || els.cp2kBuilderTaskSelect.value || els.cp2kRecipeSelect.value || state.cp2kBuilderPatchIds.length);
      const cifFile = Array.from(els.cp2kCifInput.files || [])[0] || null;
      if (!cifFile) {
        els.cp2kSpecSubmitStatus.textContent = "缺少结构文件";
        return;
      }
      els.cp2kPreviewButton.disabled = true;
      els.cp2kSpecSubmitStatus.textContent = "Generating preview...";
      els.cp2kSpecSubmitResult.className = "submit-result hidden";
      try {
        const fd = new FormData();
        if (taskId) fd.append("task_id", taskId);
        if (builderEnabled) {
          if (els.cp2kRecipeSelect.value) fd.append("recipe_id", els.cp2kRecipeSelect.value);
          if (els.cp2kBuilderSystemSelect.value) fd.append("system_profile", els.cp2kBuilderSystemSelect.value);
          if (els.cp2kBuilderTaskSelect.value) fd.append("task_blueprint", els.cp2kBuilderTaskSelect.value);
          (state.cp2kBuilderPatchIds || []).forEach((patchId) => {
            if (patchId) fd.append("patch_id", patchId);
          });
        }
        if (els.cp2kPreviousTaskSelect.value && els.cp2kPreviousTaskSelect.value !== "none") {
          fd.append("previous_task_blueprint", els.cp2kPreviousTaskSelect.value);
        }
        if (els.cp2kDownstreamGoalSelect.value && els.cp2kDownstreamGoalSelect.value !== "none") {
          fd.append("downstream_goal", els.cp2kDownstreamGoalSelect.value);
        }
        fd.append("files", cifFile, cifFile.name);
        Object.entries(state.cp2kParameterValues || {}).forEach(([key, value]) => {
          if (value !== null && value !== undefined && String(value).trim() !== "") {
            fd.append(`param_${key}`, String(value).trim());
          }
        });
        if (els.cp2kProjectNameInput.value.trim()) fd.append("project_name", els.cp2kProjectNameInput.value.trim());
        if (els.cp2kJobNameInput.value.trim()) fd.append("job_name", els.cp2kJobNameInput.value.trim());
        if (els.cp2kQueueSelect.value) fd.append("queue", els.cp2kQueueSelect.value);
        if (els.cp2kPpnInput.value.trim()) fd.append("ppn", els.cp2kPpnInput.value.trim());
        if (els.cp2kWalltimeInput.value.trim()) fd.append("walltime", els.cp2kWalltimeInput.value.trim());
        const res = await fetch(`/api/targets/${encodeURIComponent(state.selectedTarget)}/preview-cp2k-spec`, {
          method: "POST",
          body: fd,
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Failed to build CP2K preview");
        state.cp2kPreviewPayload = data;
        state.cp2kContextDirty = false;
        state.cp2kInputDirty = false;
        state.cp2kOverridesDirty = false;
        state.cp2kParameterValues = Object.assign({}, data.parameter_values || {});
        if ((data.assembly?.patch_ids || []).length) {
          state.cp2kBuilderPatchIds = Array.from(data.assembly.patch_ids);
        }
        els.cp2kContextTextarea.value = data.context_text || "";
        els.cp2kInputTextarea.value = data.rendered_input || "";
        refreshCp2kInputParameterState();
        if (data.assembly?.recipe_id) els.cp2kRecipeSelect.value = data.assembly.recipe_id;
        if (data.assembly?.system_profile) els.cp2kBuilderSystemSelect.value = data.assembly.system_profile;
        if (data.assembly?.task_blueprint) els.cp2kBuilderTaskSelect.value = data.assembly.task_blueprint;
        if (els.cp2kTaskSelect.value !== "__auto__") {
          els.cp2kTaskSelect.value = data.task_id || els.cp2kTaskSelect.value;
        }
        updateElementText(els.cp2kScriptPreview, data.script_content || "No generated submit script preview yet.");
        if (data.project && !els.cp2kProjectNameInput.value.trim()) els.cp2kProjectNameInput.value = data.project;
        if (data.job_name && !els.cp2kJobNameInput.value.trim()) els.cp2kJobNameInput.value = data.job_name;
        if (data.queue) els.cp2kQueueSelect.value = data.queue;
        if (data.ppn) els.cp2kPpnInput.value = String(data.ppn);
        if (data.walltime) els.cp2kWalltimeInput.value = data.walltime;
        els.cp2kSpecSubmitStatus.textContent = "Preview ready";
        if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
      } catch (err) {
        els.cp2kSpecSubmitResult.className = "submit-result error";
        els.cp2kSpecSubmitResult.textContent = String(err);
        els.cp2kSpecSubmitStatus.textContent = "Preview failed";
      } finally {
        els.cp2kPreviewButton.disabled = false;
      }
    }

    async function submitCp2kSpecTask() {
      if (!state.currentPayload) return;
      if (state.cp2kOverridesDirty) {
        els.cp2kSpecSubmitStatus.textContent = "请先重生成 preview";
        els.cp2kSpecSubmitResult.className = "submit-result error";
        els.cp2kSpecSubmitResult.textContent = "Parameter overrides changed after the last preview. Please regenerate the CP2K preview before submitting.";
        return;
      }
      if ((state.cp2kParameterMismatchKeys || []).length) {
        els.cp2kSpecSubmitStatus.textContent = "参数未同步";
        els.cp2kSpecSubmitResult.className = "submit-result error";
        els.cp2kSpecSubmitResult.textContent = `input.inp differs from the parameter form for: ${state.cp2kParameterMismatchKeys.join(", ")}. Sync from input or regenerate preview before submitting.`;
        return;
      }
      const taskId = els.cp2kTaskSelect.value === "__auto__"
        ? (state.cp2kPreviewPayload?.task_id || "")
        : (els.cp2kTaskSelect.value || "");
      const contextText = els.cp2kContextTextarea.value || "";
      if (!taskId || !contextText.trim()) {
        els.cp2kSpecSubmitStatus.textContent = "缺少 task/context";
        return;
      }
      els.cp2kSpecSubmitButton.disabled = true;
      els.cp2kSpecSubmitStatus.textContent = "Preparing...";
      els.cp2kSpecSubmitResult.className = "submit-result hidden";
      try {
        const res = await fetch(`/api/targets/${encodeURIComponent(state.selectedTarget)}/submit-cp2k-spec`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            task_id: taskId,
            context_text: contextText,
            input_text: els.cp2kInputTextarea.value || "",
            policy_output: state.cp2kPreviewPayload?.policy_output || null,
            queue: els.cp2kQueueSelect.value,
            job_name: els.cp2kJobNameInput.value.trim(),
            task_profile: "cp2k",
            ppn: els.cp2kPpnInput.value.trim(),
            walltime: els.cp2kWalltimeInput.value.trim(),
            project_name: els.cp2kProjectNameInput.value.trim(),
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Failed to submit CP2K spec task");
        els.cp2kSpecSubmitResult.className = "submit-result success";
        els.cp2kSpecSubmitResult.textContent = `Success\nTask ID: ${data.task_id}\nRun ID: ${data.run_id}\nJob ID: ${data.job_id}\nQueue: ${data.queue}\nRemote: ${data.remote_dir}`;
        els.cp2kSpecSubmitStatus.textContent = "Done";
        await loadSnapshot({preferredRunId: data.run_id});
      } catch (err) {
        els.cp2kSpecSubmitResult.className = "submit-result error";
        els.cp2kSpecSubmitResult.textContent = String(err);
      } finally {
        els.cp2kSpecSubmitButton.disabled = false;
      }
    }

    async function exportCp2kSpecTaskLocal() {
      if (!state.currentPayload) return;
      const taskId = els.cp2kTaskSelect.value === "__auto__"
        ? (state.cp2kPreviewPayload?.task_id || "")
        : (els.cp2kTaskSelect.value || "");
      const contextText = els.cp2kContextTextarea.value || "";
      if (!taskId || !contextText.trim()) {
        els.cp2kSpecSubmitStatus.textContent = "缺少 task/context";
        return;
      }
      els.cp2kExportLocalButton.disabled = true;
      els.cp2kSpecSubmitStatus.textContent = "正在写入本地...";
      els.cp2kSpecSubmitResult.className = "submit-result hidden";
      try {
        const res = await fetch(`/api/targets/${encodeURIComponent(state.selectedTarget)}/export-cp2k-spec-local`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            task_id: taskId,
            context_text: contextText,
            input_text: els.cp2kInputTextarea.value || "",
            policy_output: state.cp2kPreviewPayload?.policy_output || null,
            open_dir: true,
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Failed to export CP2K input locally");
        const openLine = data.open_error
          ? `\nOpen folder: failed (${data.open_error})`
          : `\nOpen folder: ${data.opened ? "yes" : "no"}`;
        els.cp2kSpecSubmitResult.className = "submit-result success";
        els.cp2kSpecSubmitResult.textContent = `Local export ready\nTask ID: ${data.task_id}\nProject: ${data.project}\ninput.inp: ${data.input_path}\nContext: ${data.context_path}\nFolder: ${data.local_dir}${openLine}`;
        els.cp2kSpecSubmitStatus.textContent = "本地文件已生成";
      } catch (err) {
        els.cp2kSpecSubmitResult.className = "submit-result error";
        els.cp2kSpecSubmitResult.textContent = String(err);
        els.cp2kSpecSubmitStatus.textContent = "本地导出失败";
      } finally {
        els.cp2kExportLocalButton.disabled = false;
      }
    }

    async function loadTargets() {
      const res = await fetch("/api/targets");
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to load targets");
      state.targets = data.targets || [];
      const currentURL = readCurrentURL();
      const reqTgt = currentURL.searchParams.get("target");
      if (reqTgt && state.targets.some(t => t.name === reqTgt)) {
         state.selectedTarget = reqTgt;
      } else if (state.targets.length) {
         state.selectedTarget = state.targets[0].name;
      }
      renderTargetRail();
      syncMobileFocusButtons();
    }

    function renderTargetRail() {
      const html = state.targets.map(t => {
        const active = t.name === state.selectedTarget ? " active" : "";
        const scheduler = String(t.scheduler || "-").toUpperCase();
        const vpnProfile = String(t.vpn_profile || "-");
        return `<button class="target-card${active}" type="button" data-target-name="${escapeHtml(encodeDataValue(t.name))}">
          <div class="target-name">${escapeHtml(t.name)}</div>
          <div class="target-meta">${escapeHtml(scheduler)} • ${escapeHtml(vpnProfile)}</div>
        </button>`;
      }).join("");
      updateElementHTML(els.targetRail, html);
    }

    window.selectTarget = (name) => {
      clearSnapshotRetryTimer();
      state.selectedTarget = name;
      state.submitQueueDirty = false;
      state.templateSoftwareDirty = false;
      state.templateQueueDirty = false;
      state.templatePpnDirty = false;
       state.cp2kTaskDirty = false;
       state.cp2kQueueDirty = false;
       state.cp2kPpnDirty = false;
       state.cp2kContextDirty = false;
       state.cp2kInputDirty = false;
       state.cp2kPreviewPayload = null;
       state.cp2kBuilderPatchIds = [];
       state.cp2kParameterValues = {};
       state.cp2kOverridesDirty = false;
      state.selectedTemplateSoftware = null;
      state.runs = [];
      state.runGroups = [];
      state.localRunsDataDir = "";
      state.localRunsDbPath = "";
      state.selectedRunId = null;
      state.selectedRunAttemptIndex = null;
      state.selectedRunDetail = null;
      state.retryEditor = null;
      setMobileRunView("list");
      state.runDiagnosticsTab = null;
      els.runImportTarget.value = name;
      els.runImportForm.classList.add("hidden");
      updateElementText(els.runImportToggleButton, "Import Remote Run");
      setRunImportResult("", "");
      renderRunLocalDataMeta();
      updateURLSearchParam("target", name);
      if (state.mobileMode) setMobileRailOpen(false);
      renderTargetRail();
      syncMobileFocusButtons();
      loadSnapshot();
    };

    window.selectRun = (runId) => {
      const run = findRun(runId);
      state.selectedRunId = runId;
      state.selectedRunAttemptIndex = Number(run?.current_attempt_index ?? 0);
      state.selectedRunDetail = null;
      state.retryEditor = null;
      state.runDetailSections = {};
      state.runDetailTab = null;
      state.runDiagnosticsTab = null;
      if (state.mobileMode) setMobileRunView("detail");
      renderRunsPanel();
      loadRunDetail(runId, {attemptIndex: state.selectedRunAttemptIndex});
    };

    window.selectRunAttempt = (runId, attemptIndex) => {
      state.selectedRunId = runId;
      state.selectedRunAttemptIndex = Number(attemptIndex);
      state.selectedRunDetail = null;
      state.retryEditor = null;
      state.runDetailSections = {};
      state.runDetailTab = null;
      state.runDiagnosticsTab = null;
      if (state.mobileMode) setMobileRunView("detail");
      renderRunsPanel();
      loadRunDetail(runId, {attemptIndex: state.selectedRunAttemptIndex});
    };

    window.setRailState = (mode) => {
      applyRailState(mode);
    };

    window.selectMonitorLibrarySchema = (kind) => {
      state.selectedMonitorSchema = kind;
      if (state.currentPayload) renderMonitorLibraryModule(state.currentPayload);
    };

    window.selectTemplateLibraryTemplate = (software) => {
      state.selectedTemplateSoftware = software;
      if (state.currentPayload) renderTemplateLibraryModule(state.currentPayload);
    };

    els.refreshButton.addEventListener("click", () => loadSnapshot({forceRefresh: true, forceRefreshRuns: true}));
    els.autoButton.addEventListener("click", () => {
      state.autoRefresh = !state.autoRefresh;
      els.autoButton.setAttribute("title", `自动刷新：${state.autoRefresh ? "开启" : "关闭"}`);
      els.autoButton.classList.toggle("active", state.autoRefresh);
      if(state.timer) clearInterval(state.timer);
      if(state.autoRefresh) state.timer = setInterval(() => loadSnapshot({forceRefresh: true, forceRefreshRuns: true}), 30000);
    });
    els.moduleButton.addEventListener("click", (event) => {
      event.stopPropagation();
      setModuleMenuOpen(!state.moduleMenuOpen);
    });
    els.moduleMenu.addEventListener("click", (event) => {
      event.stopPropagation();
      const actionEl = event.target.closest("[data-module-action]");
      if (!actionEl) return;
      const action = actionEl.dataset.moduleAction || "";
      if (action === "toggle") {
        toggleModuleVisibility(actionEl.dataset.moduleKey || "");
        return;
      }
      if (action === "show-all") {
        state.moduleVisibility = Object.fromEntries(moduleDefinitions.map((item) => [item.key, true]));
        applyModuleVisibility();
        return;
      }
      if (action === "defaults") {
        state.moduleVisibility = defaultModuleVisibility();
        applyModuleVisibility();
      }
    });
    document.addEventListener("click", () => {
      if (!state.moduleMenuOpen) return;
      setModuleMenuOpen(false);
    });
    els.railBackdrop.addEventListener("click", () => setMobileRailOpen(false));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && state.mobileMode && state.mobileRailOpen) {
        setMobileRailOpen(false);
      }
    });
    els.runImportResult.addEventListener("click", (event) => {
      const target = event.target.closest("[data-run-result-action]");
      if (!target || !els.runImportResult.contains(target)) return;
      const action = target.dataset.runResultAction || "";
      const runId = decodeDataValue(target.dataset.runId || "");
      const attemptIndex = decodeDataValue(target.dataset.attemptIndex || "");
      if (action === "restore-attempt" && runId) {
        restoreDeletedAttempt(runId, attemptIndex);
      }
    });
    els.targetRail.addEventListener("click", (event) => {
      const target = event.target.closest("[data-target-name]");
      if (!target || !els.targetRail.contains(target)) return;
      const targetName = decodeDataValue(target.dataset.targetName || "");
      if (targetName) window.selectTarget(targetName);
    });
    els.runLocalDataOpenButton.addEventListener("click", openLocalRunsDataDir);
    els.runImportToggleButton.addEventListener("click", () => toggleRunImportForm());
    els.runImportCancelButton.addEventListener("click", () => toggleRunImportForm(false));
    els.runImportSubmitButton.addEventListener("click", submitRunImport);
    els.runList.addEventListener("click", (event) => {
      const target = event.target.closest("[data-run-action]");
      if (!target || !els.runList.contains(target)) return;
      const action = target.dataset.runAction || "";
      if (action === "delete-run") {
        event.stopPropagation();
        deleteLocalRun(decodeDataValue(target.dataset.runId || ""));
        return;
      }
      if (action === "delete-group") {
        event.stopPropagation();
        deleteRunGroup(decodeDataValue(target.dataset.groupId || ""));
        return;
      }
      if (action === "select-attempt") {
        window.selectRunAttempt(
          decodeDataValue(target.dataset.runId || ""),
          decodeDataValue(target.dataset.attemptIndex || "0"),
        );
        return;
      }
      if (action === "select-run") {
        window.selectRun(decodeDataValue(target.dataset.runId || ""));
      }
    });
    els.runDetail.addEventListener("input", (event) => {
      const target = event.target.closest("[data-retry-editor-field]");
      if (!target || !els.runDetail.contains(target)) return;
      updateRetryEditorField(target.dataset.retryEditorField || "", target.value);
    });
    els.runDetail.addEventListener("change", (event) => {
      const target = event.target.closest("[data-retry-editor-field]");
      if (!target || !els.runDetail.contains(target)) return;
      updateRetryEditorField(target.dataset.retryEditorField || "", target.value);
    });
    els.runDetail.addEventListener("click", (event) => {
      const target = event.target.closest("[data-run-detail-action]");
      if (!target || !els.runDetail.contains(target)) return;
      const action = target.dataset.runDetailAction || "";
      if (action === "back-to-list") {
        setMobileRunView("list");
        return;
      }
      if (action === "toggle-section") {
        const sectionId = target.dataset.sectionId || "";
        const section = target.closest(".run-detail-section");
        if (!section || !sectionId) return;
        const nextOpen = section.classList.contains("collapsed");
        setRunDetailSectionOpen(sectionId, nextOpen);
        section.classList.toggle("collapsed", !nextOpen);
        target.setAttribute("aria-expanded", String(nextOpen));
        const indicator = section.querySelector(".run-detail-section-indicator");
        if (indicator) updateElementText(indicator, nextOpen ? "收起" : "展开");
        return;
      }
      if (action === "select-detail-tab") {
        const tabId = target.dataset.tabId || "";
        if (!tabId) return;
        setRunDetailTab(tabId);
        if (state.selectedRunDetail) {
          renderRunDetail(state.selectedRunDetail);
        } else if (state.selectedRunId) {
          loadRunDetail(state.selectedRunId);
        }
        return;
      }
      if (action === "select-electronic-tab") {
        const tabId = target.dataset.tabId || "";
        if (!tabId) return;
        setRunElectronicTab(tabId);
        if (state.selectedRunDetail) {
          renderRunDetail(state.selectedRunDetail);
        } else if (state.selectedRunId) {
          loadRunDetail(state.selectedRunId);
        }
        return;
      }
      if (action === "select-diagnostics-tab") {
        const tabId = target.dataset.tabId || "";
        if (!tabId) return;
        setRunDiagnosticsTab(tabId);
        if (state.selectedRunDetail) {
          renderRunDetail(state.selectedRunDetail);
        } else if (state.selectedRunId) {
          loadRunDetail(state.selectedRunId);
        }
        return;
      }
      const runId = decodeDataValue(target.dataset.runId || "");
      if (!runId) return;
      if (action === "approve") {
        approveRun(runId, target.dataset.approvalAction || "");
        return;
      }
      if (action === "request-retry") {
        requestRetry(runId, {
          attemptIndex: decodeDataValue(target.dataset.attemptIndex || String(state.selectedRunAttemptIndex ?? "")),
          queue: decodeDataValue(target.dataset.runQueue || ""),
          ppn: decodeDataValue(target.dataset.runPpn || ""),
          walltime: decodeDataValue(target.dataset.runWalltime || ""),
        });
        return;
      }
      if (action === "retry-editor-refresh") {
        refreshRetryEditor(runId);
        return;
      }
      if (action === "retry-editor-save") {
        saveRetryEditor(runId);
        return;
      }
      if (action === "retry-editor-cancel") {
        state.retryEditor = null;
        if (state.selectedRunDetail) renderRunDetail(state.selectedRunDetail);
        return;
      }
      if (action === "withdraw-retry") {
        withdrawRetry(runId);
        return;
      }
      if (action === "cancel") {
        cancelRun(runId);
        return;
      }
      if (action === "analyze") {
        analyzeRun(runId);
        return;
      }
      if (action === "delete") {
        deleteLocalRun(runId);
        return;
      }
      if (action === "delete-attempt") {
        deleteRunAttempt(runId, decodeDataValue(target.dataset.attemptIndex || String(state.selectedRunAttemptIndex ?? 0)));
        return;
      }
      if (action === "restore-attempt") {
        restoreDeletedAttempt(runId, decodeDataValue(target.dataset.attemptIndex || ""));
      }
    });
    els.runImportSoftware.addEventListener("change", () => {
      if (!els.runImportTaskProfile.value || els.runImportTaskProfile.value === "cp2k") {
        els.runImportTaskProfile.value = els.runImportSoftware.value || "";
      }
    });

    els.submissionModeSelect.addEventListener("change", () => {
      state.submissionMode = els.submissionModeSelect.value || "direct";
      if (state.currentPayload) renderSubmissionModule(state.currentPayload);
    });
    els.folderInput.addEventListener("change", () => {
       const files = Array.from(els.folderInput.files || []);
       if (files.length && els.folderZipInput.value) els.folderZipInput.value = "";
       const f = files[0];
       const batchSelection = detectBatchSubdirectoryUpload(files);
       if(f && !els.jobNameInput.value && !batchSelection.enabled) els.jobNameInput.value = (f.webkitRelativePath||f.name).split('/')[0];
    });
    els.folderZipInput.addEventListener("change", () => {
       const zipFile = Array.from(els.folderZipInput.files || [])[0];
       if (zipFile && els.folderInput.value) els.folderInput.value = "";
       if (zipFile && !els.jobNameInput.value) els.jobNameInput.value = zipStem(zipFile);
    });
    els.cp2kRecipeSelect.addEventListener("change", () => {
      if (state.currentPayload) {
        applyCp2kBuilderRecipe(cp2kBuilderCatalog(state.currentPayload), els.cp2kRecipeSelect.value || "");
      }
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kBuilderMatrixToggle.addEventListener("click", () => {
      if (els.cp2kBuilderMatrixToggle.disabled) return;
      state.cp2kBuilderMatrixExpanded = !state.cp2kBuilderMatrixExpanded;
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kBuilderPatchToggle.addEventListener("click", () => {
      if (els.cp2kBuilderPatchToggle.disabled) return;
      state.cp2kBuilderPatchExpanded = !state.cp2kBuilderPatchExpanded;
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kBuilderSystemSelect.addEventListener("change", () => {
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kBuilderTaskSelect.addEventListener("change", () => {
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kPreviousTaskSelect.addEventListener("change", () => {
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kDownstreamGoalSelect.addEventListener("change", () => {
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kBuilderPatchGrid.addEventListener("change", () => {
      syncCp2kBuilderPatchSelection();
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kBuilderMatrix.addEventListener("click", (event) => {
      const target = event.target.closest("[data-cp2k-matrix-task][data-cp2k-matrix-system]");
      if (!target) return;
      els.cp2kBuilderTaskSelect.value = decodeDataValue(target.dataset.cp2kMatrixTask || "");
      els.cp2kBuilderSystemSelect.value = decodeDataValue(target.dataset.cp2kMatrixSystem || "");
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kTaskSelect.addEventListener("change", () => {
      state.cp2kTaskDirty = true;
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kCifInput.addEventListener("change", () => {
      invalidateCp2kPreview({clearCanonicalTask: false});
      if (state.currentPayload) renderCp2kSpecPanel(state.currentPayload);
    });
    els.cp2kQueueSelect.addEventListener("change", () => { state.cp2kQueueDirty = true; });
    els.cp2kPpnInput.addEventListener("input", () => { state.cp2kPpnDirty = true; });
    els.cp2kContextTextarea.addEventListener("input", () => { state.cp2kContextDirty = true; });
    els.cp2kInputTextarea.addEventListener("input", () => {
      state.cp2kInputDirty = true;
      refreshCp2kInputParameterState();
    });
    els.cp2kParameterOverrideGrid.addEventListener("input", (event) => {
      const target = event.target.closest("[data-cp2k-param]");
      if (!target) return;
      const key = target.dataset.cp2kParam || "";
      if (!key) return;
      state.cp2kParameterValues[key] = target.value;
      state.cp2kOverridesDirty = true;
      els.cp2kSpecSubmitStatus.textContent = "Preview stale";
    });
    els.cp2kSyncParamsButton.addEventListener("click", syncCp2kParametersFromInput);
    els.cp2kParameterOverrideGrid.addEventListener("change", (event) => {
      const target = event.target.closest("[data-cp2k-param]");
      if (!target) return;
      const key = target.dataset.cp2kParam || "";
      if (!key) return;
      state.cp2kParameterValues[key] = target.value;
      state.cp2kOverridesDirty = true;
      els.cp2kSpecSubmitStatus.textContent = "Preview stale";
    });
    els.taskProfileSelect.addEventListener("change", () => {
      state.submitQueueDirty = false;
      if(state.currentPayload) renderSubmitPanel(state.currentPayload);
    });
    els.queueSelect.addEventListener("change", () => { state.submitQueueDirty = true; });
    els.tFolderInput.addEventListener("change", () => {
       const files = Array.from(els.tFolderInput.files || []);
       if (files.length && els.tZipInput.value) els.tZipInput.value = "";
       const f = files[0];
       const batchSelection = detectBatchSubdirectoryUpload(files);
       if(f && !els.tJobNameInput.value && !batchSelection.enabled) els.tJobNameInput.value = (f.webkitRelativePath||f.name).split('/')[0];
       state.templateSoftwareDirty = false;
       renderTemplatePanel(state.currentPayload); // refresh files
    });
    els.tZipInput.addEventListener("change", () => {
       const zipFile = Array.from(els.tZipInput.files || [])[0];
       if (zipFile && els.tFolderInput.value) els.tFolderInput.value = "";
       if (zipFile && !els.tJobNameInput.value) els.tJobNameInput.value = zipStem(zipFile);
       state.templateSoftwareDirty = false;
       if(state.currentPayload) renderTemplatePanel(state.currentPayload);
    });
    els.tSoftSelect.addEventListener("change", () => {
      state.templateSoftwareDirty = true;
      state.templateQueueDirty = false;
      state.templatePpnDirty = false;
      if(state.currentPayload) renderTemplatePanel(state.currentPayload);
    });
    els.tQueueSelect.addEventListener("change", () => {
      state.templateQueueDirty = true;
      state.templatePpnDirty = false;
      if(state.currentPayload) renderTemplatePanel(state.currentPayload);
    });
    els.tPpn.addEventListener("input", () => { state.templatePpnDirty = true; });
    els.submitButton.addEventListener("click", submitUploadedTask);
    els.tSubBtn.addEventListener("click", submitGeneratedTask);
    els.themeButton.addEventListener("click", toggleThemeMode);
    els.cp2kPreviewButton.addEventListener("click", previewCp2kSpecTask);
    els.cp2kExportLocalButton.addEventListener("click", exportCp2kSpecTaskLocal);
    els.cp2kSpecSubmitButton.addEventListener("click", submitCp2kSpecTask);
    window.addEventListener("resize", applyMobileLayoutMode);
    window.addEventListener("beforeunload", sendSessionDisconnect);
    window.addEventListener("pagehide", () => {
      stopSessionHeartbeat();
      sendSessionDisconnect();
    });
    document.addEventListener("visibilitychange", () => {
      if (!sessionState.enabled) return;
      if (document.visibilityState === "visible") {
        sendSessionHeartbeat();
        if (!sessionState.timer) startSessionHeartbeat();
      }
    });

    // Boot
    applyThemeMode(state.themeMode, {persist: false});
    applyMobileLayoutMode();
    startSessionHeartbeat();
    try {
      const savedRailState = localStorage.getItem(railStateStorageKey);
      applyRailState(savedRailState || "expanded");
    } catch (err) {
      applyRailState("expanded");
    }
    try {
      const savedModuleVisibility = localStorage.getItem(moduleVisibilityStorageKey);
      state.moduleVisibility = savedModuleVisibility ? normalizeModuleVisibility(JSON.parse(savedModuleVisibility)) : defaultModuleVisibility();
    } catch (err) {
      state.moduleVisibility = defaultModuleVisibility();
    }
    applyModuleVisibility({persist: false});

    loadTargets().then(() => {
        applyMobileLayoutMode();
        loadSnapshot();
        if(state.autoRefresh) state.timer = setInterval(() => loadSnapshot({forceRefresh: true, forceRefreshRuns: true}), 30000);
    }).catch((err) => {
        setStatus("Fetch Failed", "danger");
        setClientError(String(err));
    });
  </script>
</body>
</html>
"""
