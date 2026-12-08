/**
 * Utilitários compartilhados de formatação, XSS safety, modal, lightbox e toasts.
 */

const MONTHS_PT = [
  "jan",
  "fev",
  "mar",
  "abr",
  "mai",
  "jun",
  "jul",
  "ago",
  "set",
  "out",
  "nov",
  "dez",
];

export const CONCERT_TYPE_LABELS = {
  Season: "Temporada",
  Didactic: "Didático",
  Recital: "Recital",
  Chamber: "Câmara",
};

export const EPOCH_LABELS = {
  Medieval: "Medieval",
  Renaissance: "Renascença",
  Baroque: "Barroco",
  Classical: "Clássico",
  "Early Romantic": "Romântico Inicial",
  Romantic: "Romântico",
  "Late Romantic": "Romântico Tardio",
  "20th Century": "Século XX",
  "Post-War": "Pós-Guerra",
  "21st Century": "Século XXI",
};

export const GENRE_LABELS = {
  Orchestral: "Orquestral",
  Chamber: "Câmara",
  Keyboard: "Teclado",
  Vocal: "Vocal",
  Stage: "Cênico / Ópera",
};

export function escapeHtml(value) {
  if (value === null || value === undefined) {
    return "";
  }
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function translateConcertType(value) {
  if (!value) return "";
  return CONCERT_TYPE_LABELS[value] || value;
}

export function translateEpoch(value) {
  if (!value) return "";
  return EPOCH_LABELS[value] || value;
}

export function translateGenre(value) {
  if (!value) return "";
  return GENRE_LABELS[value] || value;
}

export function formatDateBR(isoDate) {
  if (!isoDate) return "";
  const parts = String(isoDate).split("-");
  if (parts.length !== 3) return String(isoDate);
  const [year, monthStr, dayStr] = parts;
  const monthIdx = Number(monthStr) - 1;
  const day = Number(dayStr);
  const monthLabel = MONTHS_PT[monthIdx] || monthStr;
  return `${day} ${monthLabel} ${year}`;
}

export function formatDateSlash(isoDate) {
  if (!isoDate) return "";
  const parts = String(isoDate).split("-");
  if (parts.length !== 3) return String(isoDate);
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

export function formatStars(rating) {
  if (!rating) return "";
  const filled = "★".repeat(Math.max(0, Math.min(5, rating)));
  const empty = "☆".repeat(Math.max(0, 5 - rating));
  return `<span class="stars" aria-label="Avaliação ${rating} de 5">${filled}<span class="stars-empty">${empty}</span></span>`;
}

export function debounce(fn, delayMs = 200) {
  let timerId;
  return (...args) => {
    clearTimeout(timerId);
    timerId = setTimeout(() => fn(...args), delayMs);
  };
}

export function todayISO() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function showToast(message, type = "info", durationMs = 3400) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  root.appendChild(toast);
  setTimeout(() => {
    toast.remove();
  }, durationMs);
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (!root) return;
  root.classList.add("hidden");
  root.innerHTML = "";
}

export function openModal({ title, bodyHtml, onMount }) {
  const root = document.getElementById("modal-root");
  if (!root) return;

  root.innerHTML = `
    <div class="modal-card">
      <div class="modal-header">
        <h2>${escapeHtml(title)}</h2>
        <button type="button" class="btn btn-ghost btn-sm" id="modal-close-btn" aria-label="Fechar">✕</button>
      </div>
      <div id="modal-body">${bodyHtml}</div>
    </div>
  `;
  root.classList.remove("hidden");

  const closeBtn = root.querySelector("#modal-close-btn");
  closeBtn?.addEventListener("click", closeModal);
  root.onclick = (event) => {
    if (event.target === root) {
      closeModal();
    }
  };

  if (typeof onMount === "function") {
    onMount(root.querySelector("#modal-body"));
  }
}

export function closeLightbox() {
  const root = document.getElementById("lightbox-root");
  if (!root) return;
  root.classList.add("hidden");
  root.innerHTML = "";
}

export function openLightbox(imageUrl, caption = "Foto do programa") {
  const root = document.getElementById("lightbox-root");
  if (!root || !imageUrl) return;

  root.innerHTML = `
    <div class="lightbox-content">
      <img src="${escapeHtml(imageUrl)}" alt="${escapeHtml(caption)}">
      <div class="row-wrap">
        <span class="badge">${escapeHtml(caption)}</span>
        <button type="button" class="btn btn-sm" id="lightbox-close-btn">Fechar</button>
      </div>
    </div>
  `;
  root.classList.remove("hidden");
  root.querySelector("#lightbox-close-btn")?.addEventListener("click", closeLightbox);
  root.onclick = (event) => {
    if (event.target === root) {
      closeLightbox();
    }
  };
}
