/**
 * View do Diário de Concertos: feed filtrável + ficha completa (split-view no PC, detalhe dedicado no mobile).
 */

import { api } from "./api.js?v=5";
import {
  closeModal,
  debounce,
  escapeHtml,
  formatDateBR,
  formatStars,
  openLightbox,
  openModal,
  showToast,
  translateConcertType,
  translateEpoch,
  translateGenre,
} from "./utils.js";

const PAGE_SIZE = 20;

export async function renderDiaryView(container, appState) {
  const state = {
    concerts: [],
    total: 0,
    offset: 0,
    selectedId: appState.selectedConcertId || null,
    mobileDetailOpen: Boolean(appState.selectedConcertId),
    filters: {
      q: "",
      year: "",
      season: "",
      concert_type: "",
    },
    filterOptions: {
      years: [],
      seasons: [],
      concert_types: [],
    },
  };
  appState.selectedConcertId = null;

  container.innerHTML = `
    <div class="view-header">
      <div>
        <h1 class="page-title">
          <span class="illuminated-word"><span class="illuminated-initial">L</span>ivro</span>
          <span>dos</span>
          <span class="brand-accent">FIEIS</span>
        </h1>
        <p id="diary-subtitle">Carregando histórico de concertos…</p>
      </div>
      <a href="#new" class="btn btn-primary">+ Registrar concerto</a>
    </div>

    <div class="card filter-bar" id="diary-filters">
      <label class="field">
        <span>Buscar (obra, compositor, sala, regente, notas)</span>
        <input type="search" id="filter-q" data-shortcut-search placeholder="Ex: Beethoven, Sala Minas Gerais, pai…">
      </label>
      <label class="field">
        <span>Ano</span>
        <select id="filter-year"><option value="">Todos</option></select>
      </label>
      <label class="field">
        <span>Temporada</span>
        <select id="filter-season"><option value="">Todas</option></select>
      </label>
      <label class="field">
        <span>Tipo</span>
        <select id="filter-type"><option value="">Todos</option></select>
      </label>
      <button type="button" id="filter-clear" class="btn btn-ghost">Limpar</button>
    </div>

    <div id="diary-content" class="loading-state">Carregando concertos…</div>
  `;

  const qInput = container.querySelector("#filter-q");
  const yearSelect = container.querySelector("#filter-year");
  const seasonSelect = container.querySelector("#filter-season");
  const typeSelect = container.querySelector("#filter-type");
  const clearBtn = container.querySelector("#filter-clear");
  const subtitleEl = container.querySelector("#diary-subtitle");
  const contentEl = container.querySelector("#diary-content");

  async function loadFilterOptions() {
    try {
      const data = await api.analytics.filters();
      state.filterOptions = data;
      populateSelect(yearSelect, data.years, "Todos");
      populateSelect(seasonSelect, data.seasons, "Todas");
      populateSelect(
        typeSelect,
        data.concert_types,
        "Todos",
        (v) => translateConcertType(v)
      );
    } catch {
      // Filtros continuam funcionais mesmo se falhar
    }
  }

  function populateSelect(selectEl, values, emptyLabel, formatter = (v) => v) {
    const current = selectEl.value;
    selectEl.innerHTML =
      `<option value="">${escapeHtml(emptyLabel)}</option>` +
      values
        .map((val) => `<option value="${escapeHtml(val)}">${escapeHtml(formatter(val))}</option>`)
        .join("");
    if (values.includes(current)) {
      selectEl.value = current;
    }
  }

  async function fetchConcerts({ append = false } = {}) {
    if (!append) {
      state.offset = 0;
    }
    try {
      const resp = await api.concerts.list({
        ...state.filters,
        limit: PAGE_SIZE,
        offset: state.offset,
      });
      state.total = resp.total;
      state.concerts = append ? [...state.concerts, ...resp.items] : resp.items;

      if (state.concerts.length === 0) {
        state.selectedId = null;
        state.mobileDetailOpen = false;
      } else if (!state.concerts.some((c) => c.id === state.selectedId)) {
        state.selectedId = state.concerts[0].id;
        if (!append) {
          state.mobileDetailOpen = false;
        }
      }

      renderResults();
    } catch (err) {
      contentEl.innerHTML = `<div class="empty-state"><h3>Erro ao carregar concertos</h3><p class="muted">${escapeHtml(err.message)}</p></div>`;
    }
  }

  function renderResults() {
    subtitleEl.textContent =
      state.total === 1
        ? "1 concerto encontrado"
        : `${state.total} concertos encontrados`;

    if (state.concerts.length === 0) {
      const hasFilters = Object.values(state.filters).some(Boolean);
      if (hasFilters) {
        contentEl.innerHTML = `
          <div class="empty-state">
            <h2>Nenhum concerto encontrado com esses filtros</h2>
            <p class="muted">Tente limpar ou ajustar os termos da busca.</p>
            <div class="row-wrap" style="justify-content:center; margin-top:14px;">
              <button type="button" class="btn" id="empty-clear-filters">Limpar filtros</button>
            </div>
          </div>
        `;
        contentEl.querySelector("#empty-clear-filters")?.addEventListener("click", resetFilters);
      } else {
        contentEl.innerHTML = `
          <div class="empty-state empty-state-manuscript">
            <img src="/static/img/eufonio.png" alt="" class="eufonio-art empty-eufonio" width="76" height="114">
            <div class="fieis-monogram" aria-hidden="true"><span>F</span><span>I</span><span>E</span><span>I</span><span>S</span></div>
            <h2>O Livro dos FIEIS ainda está em branco</h2>
            <p class="muted">Registre o primeiro concerto que você e seu pai assistiram juntos.</p>
            <div class="row-wrap" style="justify-content:center; margin-top:14px;">
              <a href="#new" class="btn btn-primary">+ Registrar primeiro concerto</a>
            </div>
          </div>
        `;
      }
      return;
    }

    const selectedConcert =
      state.concerts.find((c) => c.id === state.selectedId) || state.concerts[0];

    const listHtml = `
      <div class="diary-list-col ${state.mobileDetailOpen ? "mobile-hidden-list" : ""}">
        <div class="diary-list">
          ${state.concerts.map((c) => renderConcertCard(c, c.id === selectedConcert.id)).join("")}
        </div>
        ${
          state.concerts.length < state.total
            ? `<div style="margin-top:14px; text-align:center;">
                 <button type="button" id="load-more-concerts" class="btn">
                   Carregar mais (${state.concerts.length} de ${state.total})
                 </button>
               </div>`
            : ""
        }
      </div>
    `;

    const detailHtml = renderConcertDetail(selectedConcert);

    contentEl.innerHTML = `
      <div class="diary-layout">
        ${listHtml}
        <aside class="diary-detail-panel" id="diary-detail-desktop">${detailHtml}</aside>
        <section class="diary-mobile-detail ${state.mobileDetailOpen ? "" : "hidden"}" id="diary-detail-mobile">
          ${detailHtml}
        </section>
      </div>
    `;

    // No mobile (< 1180px), se o detalhe estiver aberto, oculta a lista para dar tela cheia
    const listCol = contentEl.querySelector(".diary-list-col");
    if (state.mobileDetailOpen && window.innerWidth < 1180 && listCol) {
      listCol.classList.add("hidden");
    }

    contentEl.querySelectorAll(".concert-card").forEach((card) => {
      card.addEventListener("click", () => {
        state.selectedId = Number(card.dataset.id);
        state.mobileDetailOpen = true;
        renderResults();
        if (window.innerWidth < 1180) {
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      });
    });

    contentEl.querySelector("#load-more-concerts")?.addEventListener("click", () => {
      state.offset += PAGE_SIZE;
      fetchConcerts({ append: true });
    });

    bindDetailHandlers(contentEl.querySelector("#diary-detail-desktop"), selectedConcert);
    bindDetailHandlers(contentEl.querySelector("#diary-detail-mobile"), selectedConcert);
  }

  function bindDetailHandlers(panelEl, concert) {
    if (!panelEl) return;
    panelEl.querySelector(".detail-back-btn")?.addEventListener("click", () => {
      state.mobileDetailOpen = false;
      renderResults();
    });

    panelEl.querySelector(".open-photo-btn")?.addEventListener("click", () => {
      if (concert.program_image_url) {
        openLightbox(
          concert.program_image_url,
          `${formatDateBR(concert.concert_date)} — ${concert.venue?.name || "Programa"}`
        );
      }
    });

    panelEl.querySelector(".delete-concert-btn")?.addEventListener("click", () => {
      confirmDeleteConcert(concert);
    });
  }

  function confirmDeleteConcert(concert) {
    const title = concert.venue?.name || formatDateBR(concert.concert_date);
    openModal({
      title: "Excluir concerto",
      bodyHtml: `
        <div class="stack-md">
          <p style="margin:0;">Deseja realmente excluir o concerto de <strong>${escapeHtml(
            formatDateBR(concert.concert_date)
          )}</strong> (${escapeHtml(title)})?</p>
          <p class="muted" style="margin:0;">O programa, os solistas vinculados e a foto anexada a este registro também serão removidos.</p>
          <div class="row-wrap" style="justify-content:flex-end;">
            <button type="button" class="btn" id="cancel-delete-btn">Cancelar</button>
            <button type="button" class="btn btn-danger" id="confirm-delete-btn">Excluir concerto</button>
          </div>
        </div>
      `,
      onMount: (body) => {
        body.querySelector("#cancel-delete-btn")?.addEventListener("click", closeModal);
        body.querySelector("#confirm-delete-btn")?.addEventListener("click", async (ev) => {
          const btn = ev.currentTarget;
          btn.disabled = true;
          try {
            await api.concerts.delete(concert.id);
            closeModal();
            showToast("Concerto excluído.", "success");
            state.mobileDetailOpen = false;
            await loadFilterOptions();
            await fetchConcerts();
            appState.refreshSidebarStats?.();
          } catch (err) {
            showToast(err.message, "error");
            btn.disabled = false;
          }
        });
      },
    });
  }

  function resetFilters() {
    state.filters = { q: "", year: "", season: "", concert_type: "" };
    qInput.value = "";
    yearSelect.value = "";
    seasonSelect.value = "";
    typeSelect.value = "";
    fetchConcerts();
  }

  qInput.addEventListener(
    "input",
    debounce(() => {
      state.filters.q = qInput.value.trim();
      fetchConcerts();
    }, 220)
  );

  yearSelect.addEventListener("change", () => {
    state.filters.year = yearSelect.value;
    fetchConcerts();
  });

  seasonSelect.addEventListener("change", () => {
    state.filters.season = seasonSelect.value;
    fetchConcerts();
  });

  typeSelect.addEventListener("change", () => {
    state.filters.concert_type = typeSelect.value;
    fetchConcerts();
  });

  clearBtn.addEventListener("click", resetFilters);

  await loadFilterOptions();
  await fetchConcerts();
}

function renderConcertCard(concert, isSelected) {
  const headline = concert.ensemble?.name || concert.venue?.name || "Concerto sem local/grupo";
  const subParts = [];
  if (concert.venue?.name && concert.ensemble?.name) subParts.push(concert.venue.name);
  if (concert.conductor?.name) subParts.push(`Reg. ${concert.conductor.name}`);
  if (concert.series) subParts.push(concert.series);

  const previewItems = concert.program_items.slice(0, 4);
  const extraCount = Math.max(0, concert.program_items.length - previewItems.length);

  return `
    <button type="button" class="concert-card ${isSelected ? "selected" : ""}" data-id="${concert.id}">
      <div class="concert-card-top">
        <span class="concert-date-label tabular">${escapeHtml(formatDateBR(concert.concert_date))}</span>
        <div class="row-wrap">
          ${concert.program_image_url ? '<span class="badge">Foto</span>' : ""}
          ${concert.dad_notes ? '<span class="badge badge-gold">Pai</span>' : ""}
          ${renderConcertBetBadge(concert)}
          ${formatStars(concert.rating)}
        </div>
      </div>

      <div>
        <h3 class="concert-card-title">${escapeHtml(headline)}</h3>
        ${
          subParts.length
            ? `<div class="concert-card-meta">${escapeHtml(subParts.join(" · "))}</div>`
            : ""
        }
      </div>

      ${
        previewItems.length
          ? `<ul class="concert-card-program">
              ${previewItems
                .map(
                  (item) => `
                  <li>
                    <strong>${escapeHtml(item.composer_name)}</strong>
                    <span>${escapeHtml(item.work_title)}</span>
                    ${item.is_encore ? '<span class="badge badge-accent">Bis</span>' : ""}
                    ${
                      item.movements_played
                        ? `<span class="badge">${escapeHtml(item.movements_played)}</span>`
                        : ""
                    }
                  </li>`
                )
                .join("")}
              ${
                extraCount > 0
                  ? `<li class="muted">+ ${extraCount} obra(s) no programa</li>`
                  : ""
              }
             </ul>`
          : '<div class="concert-card-meta">Programa ainda não preenchido</div>'
      }
    </button>
  `;
}

function renderConcertDetail(concert) {
  const regularItems = concert.program_items.filter((item) => !item.is_encore);
  const encoreItems = concert.program_items.filter((item) => item.is_encore);

  const title = concert.ensemble?.name || concert.venue?.name || "Registro de Concerto";
  const locationText = concert.venue
    ? [concert.venue.name, concert.venue.city, concert.venue.country].filter(Boolean).join(", ")
    : "Não informado";

  return `
    <article class="detail-card">
      <img src="/static/img/eufonio.png" alt="" aria-hidden="true" class="eufonio-art detail-watermark">
      <div class="row-wrap detail-back-row">
        <button type="button" class="btn btn-sm detail-back-btn">← Voltar à lista</button>
      </div>

      <div class="detail-header">
        <div>
          <span class="concert-date-label tabular">${escapeHtml(formatDateBR(concert.concert_date))}</span>
          <h2>${escapeHtml(title)}</h2>
          <div class="row-wrap">
            ${
              concert.concert_type
                ? `<span class="badge badge-accent">${escapeHtml(
                    translateConcertType(concert.concert_type)
                  )}</span>`
                : ""
            }
            ${concert.series ? `<span class="badge">${escapeHtml(concert.series)}</span>` : ""}
            ${concert.season ? `<span class="badge tabular">Temp. ${escapeHtml(concert.season)}</span>` : ""}
            ${formatStars(concert.rating)}
          </div>
        </div>
        <div class="row-wrap">
          <a href="#edit/${concert.id}" class="btn btn-sm">Editar</a>
          <button type="button" class="btn btn-danger btn-sm delete-concert-btn">Excluir</button>
        </div>
      </div>

      <div class="detail-meta-grid">
        <div class="detail-meta-item">
          <small>Local</small>
          <strong>${escapeHtml(locationText)}</strong>
        </div>
        <div class="detail-meta-item">
          <small>Grupo / Orquestra</small>
          <strong>${escapeHtml(concert.ensemble?.name || "Recital / Não informado")}</strong>
        </div>
        <div class="detail-meta-item">
          <small>Regente</small>
          <strong>${escapeHtml(concert.conductor?.name || "Sem regente / Não informado")}</strong>
        </div>
        <div class="detail-meta-item">
          <small>Assento</small>
          <strong>${escapeHtml(concert.seat || "Não informado")}</strong>
        </div>
      </div>

      <div>
        <h3 class="program-section-title">Programa (${regularItems.length})</h3>
        ${
          regularItems.length
            ? `<div class="program-list">${regularItems.map(renderProgramRow).join("")}</div>`
            : '<p class="muted" style="margin:0;">Nenhuma obra cadastrada no programa principal.</p>'
        }
      </div>

      ${
        encoreItems.length
          ? `<div>
               <h3 class="program-section-title">Bis / Encores (${encoreItems.length})</h3>
               <div class="program-list">${encoreItems.map(renderProgramRow).join("")}</div>
             </div>`
          : ""
      }

      ${
        concert.notes
          ? `<div class="notes-box">
               <h4>Minhas impressões</h4>
               <p>${escapeHtml(concert.notes)}</p>
             </div>`
          : ""
      }

      ${
        concert.dad_notes
          ? `<div class="notes-box dad-notes">
               <h4>Impressões do meu pai</h4>
               <p>${escapeHtml(concert.dad_notes)}</p>
             </div>`
          : ""
      }

      ${renderConcertBetDetail(concert)}

      ${
        concert.program_image_url
          ? `<div>
               <h3 class="program-section-title">Foto do programa</h3>
               <button type="button" class="program-photo-thumb open-photo-btn" title="Ampliar foto do programa">
                 <img src="${escapeHtml(concert.program_image_url)}" alt="Foto do programa do concerto">
               </button>
             </div>`
          : ""
      }
    </article>
  `;
}

function renderProgramRow(item) {
  const details = [
    item.work_subtitle,
    item.work_catalogue_number,
    item.work_genre ? translateGenre(item.work_genre) : null,
    item.composer_epoch ? translateEpoch(item.composer_epoch) : null,
  ].filter(Boolean);

  return `
    <div class="program-row">
      <div class="program-row-head">
        <div>
          <div class="program-composer">${escapeHtml(item.composer_complete_name)}</div>
          <div class="program-work-title">${escapeHtml(item.work_title)}</div>
          ${
            details.length
              ? `<div class="muted" style="font-size:0.84rem;">${escapeHtml(details.join(" · "))}</div>`
              : ""
          }
        </div>
        <div class="row-wrap">
          ${item.is_encore ? '<span class="badge badge-accent">Bis</span>' : ""}
          ${
            item.is_full_work
              ? '<span class="badge badge-success">Na íntegra</span>'
              : item.movements_played
              ? `<span class="badge">${escapeHtml(item.movements_played)}</span>`
              : ""
          }
        </div>
      </div>

      ${
        item.performers.length
          ? `<div class="row-wrap" style="margin-top:8px;">
               ${item.performers
                 .map(
                   (p) =>
                     `<span class="badge">${escapeHtml(p.performer_name)} · ${escapeHtml(p.role)}</span>`
                 )
                 .join("")}
             </div>`
          : ""
      }

      ${
        item.notes
          ? `<div class="muted" style="margin-top:8px; font-size:0.88rem;">“${escapeHtml(item.notes)}”</div>`
          : ""
      }
    </div>
  `;
}

function hasBetValue(value) {
  return value !== null && value !== undefined;
}

function hasBetData(concert) {
  return (
    hasBetValue(concert.bet_my_guess) ||
    hasBetValue(concert.bet_dad_guess) ||
    hasBetValue(concert.bet_result)
  );
}

function renderConcertBetBadge(concert) {
  if (!hasBetData(concert)) {
    return "";
  }
  if (concert.bet_winner === "me") {
    return `<span class="badge badge-success tabular">Aposta: Você (${escapeHtml(concert.bet_result)})</span>`;
  }
  if (concert.bet_winner === "dad") {
    return `<span class="badge badge-gold tabular">Aposta: Pai (${escapeHtml(concert.bet_result)})</span>`;
  }
  if (concert.bet_winner === "none") {
    return `<span class="badge tabular">Aposta: Ninguém (${escapeHtml(concert.bet_result)})</span>`;
  }
  return `<span class="badge">Aposta em aberto</span>`;
}

function renderConcertBetDetail(concert) {
  if (!hasBetData(concert)) {
    return "";
  }

  let outcomeBadge = `<span class="badge">Aguardando resultado</span>`;
  let footNote = "";
  if (concert.bet_winner === "me") {
    outcomeBadge = `<span class="badge badge-success">Você acertou</span>`;
    footNote = `<div class="bet-detail-foot">Próxima escolha: prioridade do seu pai.</div>`;
  } else if (concert.bet_winner === "dad") {
    outcomeBadge = `<span class="badge badge-gold">Seu pai acertou</span>`;
    footNote = `<div class="bet-detail-foot">Próxima escolha: prioridade sua.</div>`;
  } else if (concert.bet_winner === "none") {
    outcomeBadge = `<span class="badge">Ninguém acertou</span>`;
    footNote = `<div class="bet-detail-foot">Vitória somente no acerto exato do número sorteado.</div>`;
  }

  return `
    <section class="bet-detail-box" aria-label="Aposta do concerto">
      <div class="bet-detail-head">
        <h4>Aposta do concerto (0 a 10)</h4>
        ${outcomeBadge}
      </div>
      <div class="bet-detail-grid">
        <div class="bet-detail-cell ${concert.bet_winner === "me" ? "winner" : ""}">
          <small>Meu palpite</small>
          <strong class="tabular">${hasBetValue(concert.bet_my_guess) ? escapeHtml(concert.bet_my_guess) : "—"}</strong>
        </div>
        <div class="bet-detail-cell ${concert.bet_winner === "dad" ? "winner" : ""}">
          <small>Palpite do meu pai</small>
          <strong class="tabular">${hasBetValue(concert.bet_dad_guess) ? escapeHtml(concert.bet_dad_guess) : "—"}</strong>
        </div>
        <div class="bet-detail-cell result">
          <small>Resultado correto</small>
          <strong class="tabular">${hasBetValue(concert.bet_result) ? escapeHtml(concert.bet_result) : "—"}</strong>
        </div>
      </div>
      ${footNote}
    </section>
  `;
}
