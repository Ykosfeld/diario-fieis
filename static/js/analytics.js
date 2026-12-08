/**
 * View de Analytics e Estatísticas Pessoais (estilo Last.fm).
 */

import { api } from "./api.js?v=5";
import {
  closeModal,
  escapeHtml,
  formatDateBR,
  openModal,
  showToast,
  translateEpoch,
  translateGenre,
} from "./utils.js";

const SCOPE_OPTIONS = [
  { value: "all", label: "Tudo" },
  { value: "full_works", label: "Obras na íntegra" },
  { value: "program_only", label: "Só programa" },
  { value: "excerpts_only", label: "Trechos e Bis" },
  { value: "encores_only", label: "Só Bis" },
];

const EPOCH_COLORS = [
  "#7C1D2A",
  "#B8862D",
  "#2F5D62",
  "#4A5D73",
  "#8C4A32",
  "#6B4E71",
  "#3B6E52",
  "#9B6A6C",
];

export async function renderAnalyticsView(container) {
  const state = {
    scope: "all",
    year: "",
    season: "",
  };

  container.innerHTML = `
    <div class="view-header">
      <div>
        <h1 class="page-title"><span class="illuminated-word"><span class="illuminated-initial">E</span>statísticas</span></h1>
        <p>Panorama do repertório, estreias pessoais, compositores e intérpretes.</p>
      </div>
    </div>

    <div class="card stats-controls">
      <div class="pill-group" id="stats-scope-pills">
        ${SCOPE_OPTIONS.map(
          (opt) =>
            `<button type="button" class="pill ${opt.value === state.scope ? "active" : ""}" data-scope="${
              opt.value
            }">${escapeHtml(opt.label)}</button>`
        ).join("")}
      </div>
      <div class="row-wrap">
        <select id="stats-year" aria-label="Filtrar por ano" style="width:auto; min-width:120px;">
          <option value="">Todos os anos</option>
        </select>
        <select id="stats-season" aria-label="Filtrar por temporada" style="width:auto; min-width:140px;">
          <option value="">Todas as temporadas</option>
        </select>
      </div>
    </div>

    <div id="stats-body" class="loading-state">Calculando estatísticas…</div>
  `;

  const yearSelect = container.querySelector("#stats-year");
  const seasonSelect = container.querySelector("#stats-season");
  const bodyEl = container.querySelector("#stats-body");

  async function loadFilters() {
    try {
      const filters = await api.analytics.filters();
      yearSelect.innerHTML =
        '<option value="">Todos os anos</option>' +
        filters.years.map((y) => `<option value="${escapeHtml(y)}">${escapeHtml(y)}</option>`).join("");
      seasonSelect.innerHTML =
        '<option value="">Todas as temporadas</option>' +
        filters.seasons
          .map((s) => `<option value="${escapeHtml(s)}">Temp. ${escapeHtml(s)}</option>`)
          .join("");
    } catch {
      // Segue com filtros padrão
    }
  }

  async function loadOverview() {
    bodyEl.innerHTML = `<div class="loading-state">Atualizando estatísticas…</div>`;
    try {
      const data = await api.analytics.overview({
        scope: state.scope,
        year: state.year || undefined,
        season: state.season || undefined,
        limit: 10,
      });
      renderDashboard(data);
    } catch (err) {
      bodyEl.innerHTML = `<div class="empty-state"><h3>Erro ao carregar estatísticas</h3><p class="muted">${escapeHtml(
        err.message
      )}</p></div>`;
    }
  }

  function renderDashboard(data) {
    const { summary } = data;
    if (summary.total_concerts === 0 && !state.year && !state.season && state.scope === "all") {
      bodyEl.innerHTML = `
        <div class="empty-state empty-state-manuscript">
          <img src="/static/img/eufonio.png" alt="" class="eufonio-art empty-eufonio empty-eufonio-sm" width="58" height="87">
          <div class="fieis-monogram" aria-hidden="true"><span>F</span><span>I</span><span>E</span><span>I</span><span>S</span></div>
          <h2>Sem estatísticas ainda</h2>
          <p class="muted">Assim que você registrar seus primeiros concertos, os rankings e gráficos aparecerão aqui.</p>
          <a href="#new" class="btn btn-primary" style="margin-top:12px;">+ Registrar primeiro concerto</a>
        </div>
      `;
      return;
    }

    const premieres = data.premieres_vs_repeats;
    const totalHearingsForRatio =
      premieres.personal_premieres_count + premieres.repeated_performances_count;
    const premierePct = totalHearingsForRatio
      ? Math.round((premieres.personal_premieres_count / totalHearingsForRatio) * 100)
      : 0;

    bodyEl.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Concertos</div>
          <div class="kpi-value">${summary.total_concerts}</div>
          <div class="kpi-sub">${summary.unique_venues_count} sala(s) distinta(s)</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Obras ouvidas</div>
          <div class="kpi-value">${summary.total_program_items}</div>
          <div class="kpi-sub">${summary.full_works_count} íntegras · ${summary.partial_movements_count} movs · ${summary.encores_count} bis</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Repertório único</div>
          <div class="kpi-value">${summary.unique_works_count}</div>
          <div class="kpi-sub">Obras diferentes</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Compositores</div>
          <div class="kpi-value">${summary.unique_composers_count}</div>
          <div class="kpi-sub">Diferentes ouvidos</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Nota média</div>
          <div class="kpi-value">${summary.average_rating !== null ? `${summary.average_rating} ★` : "—"}</div>
          <div class="kpi-sub">Avaliação dos concertos</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Estreias pessoais</div>
          <div class="kpi-value">${summary.personal_premieres_count}</div>
          <div class="kpi-sub">${summary.repeated_works_count} obra(s) repetida(s)</div>
        </div>
      </div>

      <div class="analytics-grid">
        <!-- Estreias vs Repetições -->
        <section class="card analytics-span-2">
          <div class="row-wrap" style="justify-content:space-between; margin-bottom:10px;">
            <h3 style="margin:0;">Estreias Pessoais vs. Repetições</h3>
            <button type="button" class="btn btn-sm" id="open-heard-works-btn">Ver todas as obras ouvidas</button>
          </div>

          ${
            totalHearingsForRatio > 0
              ? `
                <div class="segmented-bar" aria-label="Proporção entre estreias e repetições">
                  <div style="width:${premierePct}%; background:var(--accent);" title="Estreias pessoais (${premierePct}%)"></div>
                  <div style="width:${100 - premierePct}%; background:var(--gold);" title="Repetições (${100 - premierePct}%)"></div>
                </div>
                <div class="row-wrap" style="justify-content:space-between; font-size:0.86rem; margin-bottom:14px;">
                  <span><strong style="color:var(--accent);">${premieres.personal_premieres_count}</strong> estreias pessoais (${premierePct}%)</span>
                  <span><strong style="color:var(--gold);">${premieres.repeated_performances_count}</strong> audições repetidas (${100 - premierePct}%)</span>
                </div>
              `
              : '<p class="muted" style="margin:0 0 12px;">Nenhuma obra registrada neste recorte.</p>'
          }

          <div class="form-two-col" style="gap:18px;">
            <div>
              <h4 class="program-section-title">Últimas estreias pessoais</h4>
              ${
                premieres.recent_premieres.length
                  ? `<div class="stack-sm">
                      ${premieres.recent_premieres
                        .slice(0, 6)
                        .map(
                          (item) => `
                          <div class="row-wrap" style="justify-content:space-between; border-bottom:1px solid var(--border); padding-bottom:6px;">
                            <div>
                              <strong>${escapeHtml(item.composer_name)}</strong> — ${escapeHtml(item.title)}
                              ${item.is_encore ? '<span class="badge badge-accent">Bis</span>' : ""}
                            </div>
                            <span class="muted tabular" style="font-size:0.8rem;">${escapeHtml(
                              formatDateBR(item.concert_date)
                            )}</span>
                          </div>`
                        )
                        .join("")}
                    </div>`
                  : '<p class="muted" style="margin:0;">Nenhuma estreia neste filtro.</p>'
              }
            </div>

            <div>
              <h4 class="program-section-title">Obras mais repetidas</h4>
              ${
                premieres.most_repeated_works.length
                  ? `<div class="stack-sm">
                      ${premieres.most_repeated_works
                        .slice(0, 6)
                        .map(
                          (item) => `
                          <div class="row-wrap" style="justify-content:space-between; border-bottom:1px solid var(--border); padding-bottom:6px;">
                            <div>
                              <strong>${escapeHtml(item.composer_name)}</strong> — ${escapeHtml(item.title)}
                            </div>
                            <span class="badge badge-gold tabular">${item.performances_count}×</span>
                          </div>`
                        )
                        .join("")}
                    </div>`
                  : '<p class="muted" style="margin:0;">Nenhuma obra repetida ainda neste filtro.</p>'
              }
            </div>
          </div>
        </section>

        <!-- Aposta do Concerto -->
        ${renderBetStatsSection(data.bet_stats)}

        <!-- Top Compositores -->
        <section class="card">
          <h3>Compositores Mais Ouvidos</h3>
          ${renderBarList(
            data.top_composers,
            (c) => `${c.name}`,
            (c) => `${c.performances_count}× (${c.unique_works_count} obras)`,
            (c) => c.performances_count
          )}
        </section>

        <!-- Top Obras -->
        <section class="card">
          <h3>Obras Mais Ouvidas</h3>
          ${renderBarList(
            data.top_works,
            (w) => `${w.composer_name} — ${w.title}`,
            (w) => `${w.performances_count}×`,
            (w) => w.performances_count,
            "gold"
          )}
        </section>

        <!-- Distribuição por Época -->
        <section class="card">
          <h3>Distribuição por Período Musical</h3>
          ${renderEpochChart(data.by_epoch)}
        </section>

        <!-- Evolução por Ano -->
        <section class="card">
          <h3>Concertos por Ano</h3>
          ${renderYearChart(data.by_year)}
        </section>

        <!-- Regentes -->
        <section class="card">
          <h3>Regentes Mais Frequentes</h3>
          ${renderBarList(
            data.top_conductors,
            (c) => c.name,
            (c) => `${c.concerts_count} conc.`,
            (c) => c.concerts_count
          )}
        </section>

        <!-- Solistas -->
        <section class="card">
          <h3>Solistas Mais Frequentes</h3>
          ${renderBarList(
            data.top_soloists,
            (s) => (s.primary_role ? `${s.name} (${s.primary_role})` : s.name),
            (s) => `${s.appearances_count}× (${s.concerts_count} conc.)`,
            (s) => s.appearances_count,
            "gold"
          )}
        </section>

        <!-- Salas -->
        <section class="card">
          <h3>Salas de Concerto</h3>
          ${renderBarList(
            data.top_venues,
            (v) => (v.city ? `${v.name} · ${v.city}` : v.name),
            (v) => `${v.concerts_count} conc.`,
            (v) => v.concerts_count
          )}
        </section>

        <!-- Orquestras / Grupos -->
        <section class="card">
          <h3>Orquestras e Grupos</h3>
          ${renderBarList(
            data.top_ensembles,
            (e) => e.name,
            (e) => `${e.concerts_count} conc.`,
            (e) => e.concerts_count,
            "gold"
          )}
        </section>

        <!-- Nacionalidades -->
        <section class="card">
          <h3>Nacionalidade dos Compositores</h3>
          ${renderBarList(
            data.by_nationality,
            (n) => n.nationality,
            (n) => `${n.performances_count}× (${n.unique_composers_count} comp.)`,
            (n) => n.performances_count
          )}
        </section>

        <!-- Gêneros -->
        <section class="card">
          <h3>Gêneros Musicais</h3>
          ${renderBarList(
            data.by_genre,
            (g) => translateGenre(g.genre),
            (g) => `${g.performances_count}× (${g.unique_works_count} obras)`,
            (g) => g.performances_count,
            "gold"
          )}
        </section>
      </div>
    `;

    bodyEl.querySelector("#open-heard-works-btn")?.addEventListener("click", () => {
      openHeardWorksModal(state);
    });
  }

  container.querySelectorAll("#stats-scope-pills .pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      state.scope = pill.dataset.scope;
      container
        .querySelectorAll("#stats-scope-pills .pill")
        .forEach((p) => p.classList.toggle("active", p === pill));
      loadOverview();
    });
  });

  yearSelect.addEventListener("change", () => {
    state.year = yearSelect.value;
    loadOverview();
  });

  seasonSelect.addEventListener("change", () => {
    state.season = seasonSelect.value;
    loadOverview();
  });

  await loadFilters();
  await loadOverview();
}

function renderBarList(items, labelFn, countFn, valueFn, tone = "") {
  if (!items || items.length === 0) {
    return `<p class="muted" style="margin:0;">Sem dados suficientes neste filtro.</p>`;
  }
  const max = Math.max(...items.map(valueFn), 1);
  return `
    <div class="bar-list">
      ${items
        .map((item) => {
          const pct = Math.max(4, Math.round((valueFn(item) / max) * 100));
          return `
            <div>
              <div class="bar-item-head">
                <span>${escapeHtml(labelFn(item))}</span>
                <strong class="tabular">${escapeHtml(countFn(item))}</strong>
              </div>
              <div class="bar-track">
                <div class="bar-fill ${tone}" style="width:${pct}%"></div>
              </div>
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

function renderEpochChart(epochs) {
  if (!epochs || epochs.length === 0) {
    return `<p class="muted" style="margin:0;">Sem dados de período musical.</p>`;
  }
  const total = epochs.reduce((acc, item) => acc + item.performances_count, 0) || 1;
  return `
    <div class="segmented-bar">
      ${epochs
        .map((item, idx) => {
          const pct = (item.performances_count / total) * 100;
          const color = EPOCH_COLORS[idx % EPOCH_COLORS.length];
          return `<div style="width:${pct.toFixed(2)}%; background:${color};" title="${escapeHtml(
            translateEpoch(item.epoch)
          )}: ${item.performances_count}"></div>`;
        })
        .join("")}
    </div>
    <div class="legend-grid">
      ${epochs
        .map((item, idx) => {
          const pct = Math.round((item.performances_count / total) * 100);
          const color = EPOCH_COLORS[idx % EPOCH_COLORS.length];
          return `
            <div class="legend-item">
              <span class="legend-dot" style="background:${color};"></span>
              <span>${escapeHtml(translateEpoch(item.epoch))}</span>
              <strong class="tabular" style="margin-left:auto;">${item.performances_count} (${pct}%)</strong>
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

function renderYearChart(years) {
  if (!years || years.length === 0) {
    return `<p class="muted" style="margin:0;">Nenhum concerto registrado.</p>`;
  }
  const sorted = [...years].sort((a, b) => a.year.localeCompare(b.year));
  const max = Math.max(...sorted.map((y) => y.concerts_count), 1);
  return `
    <div class="year-columns">
      ${sorted
        .map((y) => {
          const heightPct = Math.max(8, Math.round((y.concerts_count / max) * 100));
          return `
            <div class="year-col" title="${escapeHtml(y.year)}: ${y.concerts_count} concertos, ${
            y.program_items_count
          } obras">
              <span class="tabular" style="font-size:0.82rem; font-weight:700;">${y.concerts_count}</span>
              <div class="year-bar" style="height:${heightPct}%;"></div>
              <span class="year-label tabular">${escapeHtml(y.year)}</span>
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

async function openHeardWorksModal(state) {
  let onlyRepeated = false;
  let offset = 0;
  const limit = 25;

  openModal({
    title: "Todas as obras ouvidas",
    bodyHtml: `
      <div class="stack-md">
        <div class="row-wrap" style="justify-content:space-between;">
          <label class="checkbox-label">
            <input type="checkbox" id="hw-only-repeated">
            <span>Apenas repetidas</span>
          </label>
          <span id="hw-total" class="muted tabular"></span>
        </div>
        <div id="hw-list" class="loading-state">Carregando obras…</div>
        <div class="row-wrap" style="justify-content:space-between;">
          <button type="button" class="btn btn-sm" id="hw-prev" disabled>Anterior</button>
          <button type="button" class="btn btn-sm" id="hw-next" disabled>Próxima</button>
        </div>
      </div>
    `,
    onMount: async (body) => {
      const listEl = body.querySelector("#hw-list");
      const totalEl = body.querySelector("#hw-total");
      const prevBtn = body.querySelector("#hw-prev");
      const nextBtn = body.querySelector("#hw-next");
      const checkEl = body.querySelector("#hw-only-repeated");

      async function loadPage() {
        listEl.innerHTML = `<div class="loading-state">Carregando…</div>`;
        try {
          const resp = await api.analytics.works({
            scope: state.scope,
            year: state.year || undefined,
            season: state.season || undefined,
            only_repeated: onlyRepeated ? "true" : undefined,
            limit,
            offset,
          });
          totalEl.textContent = `${resp.total} obra(s)`;
          prevBtn.disabled = offset === 0;
          nextBtn.disabled = offset + limit >= resp.total;

          if (resp.items.length === 0) {
            listEl.innerHTML = `<p class="muted">Nenhuma obra encontrada.</p>`;
            return;
          }

          listEl.innerHTML = `
            <div class="stack-sm">
              ${resp.items
                .map(
                  (w) => `
                  <div style="border-bottom:1px solid var(--border); padding-bottom:8px;">
                    <div class="row-wrap" style="justify-content:space-between;">
                      <div>
                        <strong>${escapeHtml(w.composer_name)}</strong> — ${escapeHtml(w.title)}
                      </div>
                      <span class="badge ${w.is_repeated ? "badge-gold" : ""} tabular">${
                        w.performances_count
                      }×</span>
                    </div>
                    <div class="muted tabular" style="font-size:0.78rem;">
                      1ª vez: ${escapeHtml(formatDateBR(w.first_heard_date))} · Última: ${escapeHtml(
                        formatDateBR(w.last_heard_date)
                      )}
                    </div>
                  </div>`
                )
                .join("")}
            </div>
          `;
        } catch (err) {
          showToast(err.message, "error");
          closeModal();
        }
      }

      checkEl.addEventListener("change", () => {
        onlyRepeated = checkEl.checked;
        offset = 0;
        loadPage();
      });
      prevBtn.addEventListener("click", () => {
        offset = Math.max(0, offset - limit);
        loadPage();
      });
      nextBtn.addEventListener("click", () => {
        offset += limit;
        loadPage();
      });

      await loadPage();
    },
  });
}

function renderBetStatsSection(betStats) {
  if (!betStats) {
    return "";
  }
  const hasAny = betStats.total_games > 0 || betStats.pending_games > 0;
  if (!hasAny) {
    return `
      <section class="card analytics-span-2">
        <h3>Aposta do Concerto (0 a 10)</h3>
        <p class="muted" style="margin:0;">Nenhuma aposta registrada neste recorte. Informe os palpites ao registrar ou editar um concerto.</p>
      </section>
    `;
  }

  const total = betStats.total_games || 0;
  const myPct = total > 0 ? (betStats.my_wins / total) * 100 : 0;
  const nonePct = total > 0 ? (betStats.no_winner_count / total) * 100 : 0;
  const dadPct = total > 0 ? (betStats.dad_wins / total) * 100 : 0;

  let duelText = "Aguardando rodadas concluídas";
  if (total > 0) {
    if (betStats.my_wins > betStats.dad_wins) {
      duelText = `Você lidera por ${betStats.my_wins} × ${betStats.dad_wins}`;
    } else if (betStats.dad_wins > betStats.my_wins) {
      duelText = `Seu pai lidera por ${betStats.dad_wins} × ${betStats.my_wins}`;
    } else {
      duelText = `Empate em ${betStats.my_wins} × ${betStats.dad_wins}`;
    }
  }

  let priorityLabel = "";
  if (betStats.next_priority === "me") {
    priorityLabel = "Próxima prioridade: Você";
  } else if (betStats.next_priority === "dad") {
    priorityLabel = "Próxima prioridade: Seu pai";
  } else if (betStats.last_game_winner === "none") {
    priorityLabel = "Última rodada sem acertador";
  }

  const recentGames = (betStats.recent_games || []).slice(0, 6);

  return `
    <section class="card analytics-span-2">
      <div class="row-wrap" style="justify-content:space-between; margin-bottom:12px;">
        <h3 style="margin:0;">Aposta do Concerto (0 a 10)</h3>
        <div class="row-wrap">
          <span class="badge tabular">${total} ${total === 1 ? "rodada concluída" : "rodadas concluídas"}</span>
          ${
            betStats.pending_games > 0
              ? `<span class="badge tabular">${betStats.pending_games} em aberto</span>`
              : ""
          }
        </div>
      </div>

      <div class="bet-scoreboard">
        <div class="bet-score-card bet-score-me">
          <div class="bet-score-label">Você</div>
          <div class="bet-score-value">${betStats.my_wins}</div>
          <div class="bet-score-sub tabular">${
            betStats.my_win_rate !== null ? `${betStats.my_win_rate}% de acerto` : "—"
          }</div>
        </div>
        <div class="bet-score-card bet-score-none">
          <div class="bet-score-label">Ninguém acertou</div>
          <div class="bet-score-value">${betStats.no_winner_count}</div>
          <div class="bet-score-sub tabular">${
            total > 0 ? `${Math.round(nonePct)}% das rodadas` : "Sem conclusão"
          }</div>
        </div>
        <div class="bet-score-card bet-score-dad">
          <div class="bet-score-label">Seu pai</div>
          <div class="bet-score-value">${betStats.dad_wins}</div>
          <div class="bet-score-sub tabular">${
            betStats.dad_win_rate !== null ? `${betStats.dad_win_rate}% de acerto` : "—"
          }</div>
        </div>
      </div>

      ${
        total > 0
          ? `
            <div class="segmented-bar" aria-label="Distribuição das rodadas da aposta">
              <div style="width:${myPct.toFixed(2)}%; background:var(--success);" title="Você: ${betStats.my_wins}"></div>
              <div style="width:${nonePct.toFixed(2)}%; background:var(--border-strong);" title="Ninguém acertou: ${betStats.no_winner_count}"></div>
              <div style="width:${dadPct.toFixed(2)}%; background:var(--gold);" title="Seu pai: ${betStats.dad_wins}"></div>
            </div>
          `
          : ""
      }

      <div class="row-wrap" style="justify-content:space-between; margin-bottom:${recentGames.length ? "14px" : "0"};">
        <span class="badge badge-accent">${escapeHtml(duelText)}</span>
        <div class="row-wrap">
          ${
            betStats.most_common_result !== null && betStats.most_common_result !== undefined
              ? `<span class="badge tabular">Número mais sorteado: ${escapeHtml(
                  betStats.most_common_result
                )} (${betStats.most_common_result_count}×)</span>`
              : ""
          }
          ${priorityLabel ? `<span class="badge badge-gold">${escapeHtml(priorityLabel)}</span>` : ""}
        </div>
      </div>

      ${
        recentGames.length
          ? `
            <h4 class="program-section-title">Últimas rodadas</h4>
            <div class="stack-sm">
              ${recentGames
                .map((g) => {
                  const myVal = g.bet_my_guess ?? "—";
                  const dadVal = g.bet_dad_guess ?? "—";
                  let outcomeBadge = `<span class="badge">Em aberto</span>`;
                  if (g.bet_winner === "me") {
                    outcomeBadge = `<span class="badge badge-success tabular">Resultado ${escapeHtml(
                      g.bet_result
                    )} · Você</span>`;
                  } else if (g.bet_winner === "dad") {
                    outcomeBadge = `<span class="badge badge-gold tabular">Resultado ${escapeHtml(
                      g.bet_result
                    )} · Pai</span>`;
                  } else if (g.bet_winner === "none") {
                    outcomeBadge = `<span class="badge tabular">Resultado ${escapeHtml(
                      g.bet_result
                    )} · Ninguém</span>`;
                  }
                  return `
                    <div class="row-wrap" style="justify-content:space-between; border-bottom:1px solid var(--border); padding-bottom:6px;">
                      <div>
                        <strong class="tabular">${escapeHtml(formatDateBR(g.concert_date))}</strong>
                        ${g.venue_name ? `<span class="muted"> · ${escapeHtml(g.venue_name)}</span>` : ""}
                        <div class="muted tabular" style="font-size:0.82rem;">
                          Você ${escapeHtml(myVal)} × Pai ${escapeHtml(dadVal)}
                        </div>
                      </div>
                      ${outcomeBadge}
                    </div>
                  `;
                })
                .join("")}
            </div>
          `
          : ""
      }
    </section>
  `;
}
