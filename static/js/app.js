/**
 * Controlador principal do PWA / Web App (roteamento, tema, Service Worker e autenticação).
 */

import { renderAnalyticsView } from "./analytics.js?v=5";
import { api } from "./api.js?v=5";
import { renderCatalogView } from "./catalog.js?v=5";
import { renderConcertFormView } from "./concert_form.js?v=5";
import { renderDiaryView } from "./diary.js?v=5";
import { renderFieisView } from "./fieis.js?v=5";
import { closeLightbox, closeModal, showToast } from "./utils.js";

const appState = {
  authEnabled: false,
  authenticated: false,
  selectedConcertId: null,
  refreshSidebarStats: null,
};

function applyTheme(theme) {
  const isDark = theme === "dark";
  document.documentElement.setAttribute("data-theme", isDark ? "dark" : "light");
  localStorage.setItem("diario-theme", isDark ? "dark" : "light");

  document.querySelectorAll(".theme-label").forEach((el) => {
    el.textContent = isDark ? "Tema claro" : "Tema escuro";
  });
  const metaTheme = document.querySelector('meta[name="theme-color"]');
  if (metaTheme) {
    metaTheme.setAttribute("content", isDark ? "#141211" : "#7C1D2A");
  }
}

function initTheme() {
  const saved = localStorage.getItem("diario-theme");
  const initial = saved === "dark" ? "dark" : "light";
  applyTheme(initial);

  document.querySelectorAll(".theme-toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      applyTheme(current === "dark" ? "light" : "dark");
    });
  });
}

function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => undefined);
  }
}

function parseRoute() {
  const raw = (window.location.hash || "#diary").replace(/^#/, "");
  if (raw === "new") {
    return { name: "new", nav: "new" };
  }
  if (raw.startsWith("edit/")) {
    const id = Number(raw.slice(5));
    if (Number.isInteger(id) && id > 0) {
      return { name: "edit", nav: "diary", concertId: id };
    }
  }
  if (raw === "stats") {
    return { name: "stats", nav: "stats" };
  }
  if (raw === "catalog") {
    return { name: "catalog", nav: "catalog" };
  }
  if (raw === "fieis") {
    return { name: "fieis", nav: "fieis" };
  }
  return { name: "diary", nav: "diary" };
}

function updateActiveNav(navName) {
  document.querySelectorAll("[data-route]").forEach((el) => {
    el.classList.toggle("active", el.dataset.route === navName);
  });
}

async function refreshSidebarStats() {
  try {
    const h = await api.health();
    const el = document.getElementById("sidebar-stats");
    if (el) {
      el.textContent = `${h.concerts_count} conc. · ${h.works_count.toLocaleString("pt-BR")} obras`;
    }
  } catch {
    // Silencioso
  }
}
appState.refreshSidebarStats = refreshSidebarStats;

async function renderCurrentRoute() {
  if (appState.authEnabled && !appState.authenticated) {
    return;
  }

  const route = parseRoute();
  updateActiveNav(route.nav);
  const viewEl = document.getElementById("app-view");
  if (!viewEl) return;

  if (route.name === "new") {
    await renderConcertFormView(viewEl, appState, null);
  } else if (route.name === "edit") {
    await renderConcertFormView(viewEl, appState, route.concertId);
  } else if (route.name === "stats") {
    await renderAnalyticsView(viewEl, appState);
  } else if (route.name === "catalog") {
    await renderCatalogView(viewEl, appState);
  } else if (route.name === "fieis") {
    await renderFieisView(viewEl, appState);
  } else {
    await renderDiaryView(viewEl, appState);
  }
}

function syncAuthUI() {
  const overlay = document.getElementById("login-overlay");
  const mustLogin = appState.authEnabled && !appState.authenticated;
  overlay?.classList.toggle("hidden", !mustLogin);

  document.querySelectorAll(".logout-btn").forEach((btn) => {
    btn.classList.toggle("hidden", !appState.authEnabled || !appState.authenticated);
  });

  if (mustLogin) {
    document.getElementById("login-password")?.focus();
  }
}

function initAuthHandlers() {
  const loginForm = document.getElementById("login-form");
  const passwordInput = document.getElementById("login-password");
  const errorEl = document.getElementById("login-error");

  loginForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorEl?.classList.add("hidden");
    try {
      const status = await api.auth.login(passwordInput.value);
      appState.authEnabled = status.auth_enabled;
      appState.authenticated = status.authenticated;
      passwordInput.value = "";
      syncAuthUI();
      await refreshSidebarStats();
      await renderCurrentRoute();
    } catch (err) {
      if (errorEl) {
        errorEl.textContent = err.message || "Senha inválida.";
        errorEl.classList.remove("hidden");
      }
    }
  });

  document.querySelectorAll(".logout-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const status = await api.auth.logout();
        appState.authEnabled = status.auth_enabled;
        appState.authenticated = status.authenticated;
        syncAuthUI();
        showToast("Sessão encerrada.");
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  window.addEventListener("auth:unauthorized", () => {
    appState.authEnabled = true;
    appState.authenticated = false;
    syncAuthUI();
  });
}

function initKeyboardShortcuts() {
  window.addEventListener("keydown", (e) => {
    const lightboxOpen = !document.getElementById("lightbox-root")?.classList.contains("hidden");
    const modalOpen = !document.getElementById("modal-root")?.classList.contains("hidden");

    if (e.key === "Escape") {
      if (lightboxOpen) {
        closeLightbox();
        return;
      }
      if (modalOpen) {
        closeModal();
        return;
      }
    }

    if (lightboxOpen || modalOpen || (appState.authEnabled && !appState.authenticated)) {
      return;
    }

    const active = document.activeElement;
    const isTyping =
      active &&
      (active.tagName === "INPUT" ||
        active.tagName === "TEXTAREA" ||
        active.tagName === "SELECT" ||
        active.isContentEditable);
    if (isTyping || e.ctrlKey || e.metaKey || e.altKey) {
      return;
    }

    if (e.key === "n" || e.key === "N") {
      e.preventDefault();
      window.location.hash = "#new";
    } else if (e.key === "/") {
      const searchEl = document.querySelector("[data-shortcut-search]");
      if (searchEl) {
        e.preventDefault();
        searchEl.focus();
      }
    }
  });
}

async function bootstrap() {
  initTheme();
  registerServiceWorker();
  initAuthHandlers();
  initKeyboardShortcuts();

  window.addEventListener("hashchange", renderCurrentRoute);

  try {
    const authStatus = await api.auth.status();
    appState.authEnabled = authStatus.auth_enabled;
    appState.authenticated = authStatus.authenticated;
  } catch {
    appState.authEnabled = false;
    appState.authenticated = true;
  }

  syncAuthUI();
  if (!appState.authEnabled || appState.authenticated) {
    await refreshSidebarStats();
    await renderCurrentRoute();
  }
}

bootstrap();
