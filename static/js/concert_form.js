/**
 * View de Cadastro e Edição de Concerto (2 colunas no PC, 1 coluna no Mobile).
 * Inclui busca instantânea FTS5, criação rápida inline e upload da foto do programa.
 */

import { api } from "./api.js?v=5";
import {
  closeModal,
  debounce,
  escapeHtml,
  formatDateBR,
  openModal,
  showToast,
  todayISO,
  translateGenre,
} from "./utils.js";

const ROLE_SUGGESTIONS = [
  "Soloist - Piano",
  "Soloist - Violin",
  "Soloist - Cello",
  "Soprano",
  "Mezzo-Soprano",
  "Tenor",
  "Baritone",
  "Guest Conductor",
];

const EPOCH_OPTIONS = [
  "Medieval",
  "Renaissance",
  "Baroque",
  "Classical",
  "Early Romantic",
  "Romantic",
  "Late Romantic",
  "20th Century",
  "Post-War",
  "21st Century",
];

const GENRE_OPTIONS = ["Orchestral", "Chamber", "Keyboard", "Vocal", "Stage"];

export async function renderConcertFormView(container, appState, concertId = null) {
  const isEdit = concertId !== null;
  container.innerHTML = `<div class="loading-state">Preparando formulário…</div>`;

  let venues = [];
  let ensembles = [];
  let performers = [];
  let existingConcert = null;
  let betStatus = null;

  try {
    const requests = [
      api.entities.list("venues", { limit: 200 }),
      api.entities.list("ensembles", { limit: 200 }),
      api.entities.list("performers", { limit: 200 }),
    ];
    if (isEdit) {
      requests.push(api.concerts.get(concertId));
    } else {
      requests.push(api.concerts.betStatus().catch(() => null));
    }
    const results = await Promise.all(requests);
    venues = results[0];
    ensembles = results[1];
    performers = results[2];
    existingConcert = isEdit ? results[3] : null;
    betStatus = !isEdit ? results[3] : null;
  } catch (err) {
    container.innerHTML = `
      <div class="empty-state">
        <h2>Não foi possível carregar o concerto</h2>
        <p class="muted">${escapeHtml(err.message)}</p>
        <a href="#diary" class="btn" style="margin-top:12px;">Voltar ao diário</a>
      </div>
    `;
    return;
  }

  const formState = {
    rating: existingConcert?.rating || null,
    betMyGuess: existingConcert?.bet_my_guess ?? null,
    betDadGuess: existingConcert?.bet_dad_guess ?? null,
    betResult: existingConcert?.bet_result ?? null,
    programItems: (existingConcert?.program_items || []).map((item) => ({
      work_id: item.work_id,
      work_title: item.work_title,
      work_subtitle: item.work_subtitle,
      work_catalogue_number: item.work_catalogue_number,
      work_genre: item.work_genre,
      composer_name: item.composer_name,
      is_encore: Boolean(item.is_encore),
      movements_played: item.movements_played || "",
      notes: item.notes || "",
      performers: (item.performers || []).map((p) => ({
        performer_id: p.performer_id,
        performer_name: p.performer_name,
        role: p.role,
      })),
    })),
    existingImageUrl: existingConcert?.program_image_url || null,
    pendingFile: null,
    pendingPreviewUrl: null,
    removeExistingImage: false,
    searchResults: [],
    highlightIdx: -1,
    saving: false,
  };

  container.innerHTML = `
    <div class="view-header">
      <div>
        <h1 class="page-title">${
          isEdit
            ? '<span class="illuminated-word"><span class="illuminated-initial">E</span>ditar</span> <span class="illuminated-word"><span class="illuminated-initial">C</span>oncerto</span>'
            : '<span class="illuminated-word"><span class="illuminated-initial">R</span>egistrar</span> <span class="illuminated-word"><span class="illuminated-initial">C</span>oncerto</span>'
        }</h1>
        <p>${
          isEdit
            ? "Ajuste metadados, programa, solistas ou foto do programa."
            : "Busque obras no catálogo ou cadastre compositores e intérpretes na hora."
        }</p>
      </div>
      <a href="#diary" class="btn">Cancelar</a>
    </div>

    <form id="concert-editor-form">
      <div class="concert-form-grid">
        <!-- Coluna Esquerda: Metadados, Impressões e Foto -->
        <div class="stack-md">
          <div class="card stack-md">
            <div class="form-two-col">
              <label class="field">
                <span>Data do concerto *</span>
                <input type="date" id="cf-date" required value="${escapeHtml(
                  existingConcert?.concert_date || todayISO()
                )}">
              </label>

              <div class="field">
                <span>Avaliação</span>
                <div class="star-picker" id="cf-rating-picker">
                  ${[1, 2, 3, 4, 5]
                    .map(
                      (n) =>
                        `<button type="button" class="star-btn" data-star="${n}" aria-label="${n} estrela(s)">★</button>`
                    )
                    .join("")}
                  <button type="button" class="btn btn-ghost btn-sm" id="cf-rating-clear">Limpar</button>
                </div>
              </div>
            </div>

            <label class="field">
              <span>Local / Sala</span>
              <div class="input-with-btn">
                <select id="cf-venue"></select>
                <button type="button" class="btn btn-sm" id="quick-add-venue" title="Novo local">+</button>
              </div>
            </label>

            <label class="field">
              <span>Orquestra / Grupo</span>
              <div class="input-with-btn">
                <select id="cf-ensemble"></select>
                <button type="button" class="btn btn-sm" id="quick-add-ensemble" title="Novo grupo/orquestra">+</button>
              </div>
            </label>

            <label class="field">
              <span>Regente principal</span>
              <div class="input-with-btn">
                <select id="cf-conductor"></select>
                <button type="button" class="btn btn-sm" id="quick-add-conductor" title="Novo regente">+</button>
              </div>
            </label>

            <div class="form-two-col">
              <label class="field">
                <span>Tipo</span>
                <select id="cf-type">
                  <option value="">Não informado</option>
                  <option value="Season">Temporada</option>
                  <option value="Didactic">Didático</option>
                  <option value="Recital">Recital</option>
                  <option value="Chamber">Câmara</option>
                </select>
              </label>
              <label class="field">
                <span>Temporada</span>
                <input type="text" id="cf-season" placeholder="Ex: 2026" value="${escapeHtml(
                  existingConcert?.season || ""
                )}">
              </label>
            </div>

            <div class="form-two-col">
              <label class="field">
                <span>Série</span>
                <input type="text" id="cf-series" placeholder="Ex: Série Allegro" value="${escapeHtml(
                  existingConcert?.series || ""
                )}">
              </label>
              <label class="field">
                <span>Assento</span>
                <input type="text" id="cf-seat" placeholder="Ex: Plateia Central - F12" value="${escapeHtml(
                  existingConcert?.seat || ""
                )}">
              </label>
            </div>
          </div>

          <div class="card stack-md" id="cf-bet-card">
            <div class="row-wrap" style="justify-content:space-between;">
              <div>
                <span class="field-label" style="display:block; color:var(--text); font-size:0.95rem;">Aposta do concerto (0 a 10)</span>
                <p class="muted" style="margin:2px 0 0; font-size:0.8rem;">Palpites diferentes entre si · vitória só no acerto exato.</p>
              </div>
              <button type="button" class="btn btn-ghost btn-sm" id="cf-bet-clear">Limpar</button>
            </div>

            ${!isEdit && betStatus?.has_history ? renderBetPriorityBanner(betStatus) : ""}

            <div class="stack-sm">
              <div class="field">
                <div class="row-wrap" style="justify-content:space-between;">
                  <span>Meu palpite</span>
                  <strong id="cf-bet-my-val" class="tabular">${formState.betMyGuess !== null ? formState.betMyGuess : "—"}</strong>
                </div>
                <div class="bet-number-grid" id="cf-bet-my" role="group" aria-label="Meu palpite">
                  ${renderBetNumberButtons()}
                </div>
              </div>

              <div class="field">
                <div class="row-wrap" style="justify-content:space-between;">
                  <span>Palpite do meu pai</span>
                  <strong id="cf-bet-dad-val" class="tabular">${formState.betDadGuess !== null ? formState.betDadGuess : "—"}</strong>
                </div>
                <div class="bet-number-grid" id="cf-bet-dad" role="group" aria-label="Palpite do meu pai">
                  ${renderBetNumberButtons()}
                </div>
              </div>

              <div class="field">
                <div class="row-wrap" style="justify-content:space-between;">
                  <span>Resultado correto</span>
                  <strong id="cf-bet-result-val" class="tabular">${formState.betResult !== null ? formState.betResult : "—"}</strong>
                </div>
                <div class="bet-number-grid" id="cf-bet-result" role="group" aria-label="Resultado correto">
                  ${renderBetNumberButtons()}
                </div>
              </div>
            </div>

            <div id="cf-bet-preview" class="bet-preview"></div>
          </div>

          <div class="card stack-md">
            <label class="field">
              <span>Impressões gerais da noite</span>
              <textarea id="cf-notes" placeholder="Acústica, energia da orquestra, momentos marcantes…">${escapeHtml(
                existingConcert?.notes || ""
              )}</textarea>
            </label>

            <label class="field">
              <span>Impressões / destaque do meu pai</span>
              <textarea id="cf-dad-notes" placeholder="O que o seu pai comentou ou mais gostou?">${escapeHtml(
                existingConcert?.dad_notes || ""
              )}</textarea>
            </label>
          </div>

          <div class="card stack-sm">
            <span class="field-label">Foto do programa físico</span>
            <div class="photo-dropzone" id="photo-dropzone">
              <div id="photo-preview-wrap"></div>
              <input type="file" id="cf-photo-input" accept="image/*" class="hidden">
              <div class="row-wrap" style="justify-content:center;">
                <button type="button" class="btn btn-sm" id="photo-pick-btn">Escolher ou tirar foto</button>
                <button type="button" class="btn btn-danger btn-sm hidden" id="photo-remove-btn">Remover foto</button>
              </div>
              <p class="muted" style="margin:8px 0 0; font-size:0.8rem;">Arraste uma imagem aqui (PC) ou abra a câmera no celular.</p>
            </div>
          </div>
        </div>

        <!-- Coluna Direita: Busca FTS5 e Montador do Programa -->
        <div class="stack-md">
          <div class="card stack-md">
            <div class="row-wrap" style="justify-content:space-between;">
              <div>
                <h2 class="section-gothic-title"><span class="illuminated-word"><span class="illuminated-initial illuminated-initial-sm">P</span>rograma</span> do <span class="illuminated-word"><span class="illuminated-initial illuminated-initial-sm">C</span>oncerto</span></h2>
                <p class="muted" style="margin:2px 0 0; font-size:0.85rem;">Digite compositor, título ou número de catálogo para adicionar.</p>
              </div>
              <button type="button" class="btn btn-sm" id="quick-add-work">+ Obra / Compositor manual</button>
            </div>

            <div class="field" style="position:relative;">
              <input type="search" id="work-search-input" data-shortcut-search placeholder="Ex: Beethoven 5, Dvorak 9, Villa-Lobos Bachianas…">
              <div id="work-search-results" class="search-results-box hidden"></div>
            </div>

            <div id="program-items-list" class="stack-md"></div>
          </div>
        </div>
      </div>

      <div class="sticky-save-bar">
        <span class="muted" id="program-count-label">0 obras no programa</span>
        <div class="row-wrap">
          <a href="#diary" class="btn">Cancelar</a>
          <button type="submit" id="save-concert-btn" class="btn btn-primary">
            ${isEdit ? "Salvar alterações" : "Salvar concerto"}
          </button>
        </div>
      </div>
    </form>
  `;

  const dateInput = container.querySelector("#cf-date");
  const venueSelect = container.querySelector("#cf-venue");
  const ensembleSelect = container.querySelector("#cf-ensemble");
  const conductorSelect = container.querySelector("#cf-conductor");
  const typeSelect = container.querySelector("#cf-type");
  const seasonInput = container.querySelector("#cf-season");
  const seriesInput = container.querySelector("#cf-series");
  const seatInput = container.querySelector("#cf-seat");
  const notesInput = container.querySelector("#cf-notes");
  const dadNotesInput = container.querySelector("#cf-dad-notes");
  const workSearchInput = container.querySelector("#work-search-input");
  const workResultsBox = container.querySelector("#work-search-results");
  const programListEl = container.querySelector("#program-items-list");
  const programCountEl = container.querySelector("#program-count-label");
  const photoDropzone = container.querySelector("#photo-dropzone");
  const photoInput = container.querySelector("#cf-photo-input");
  const photoPreviewWrap = container.querySelector("#photo-preview-wrap");
  const photoRemoveBtn = container.querySelector("#photo-remove-btn");

  if (existingConcert?.concert_type) {
    if (![...typeSelect.options].some((o) => o.value === existingConcert.concert_type)) {
      const opt = document.createElement("option");
      opt.value = existingConcert.concert_type;
      opt.textContent = existingConcert.concert_type;
      typeSelect.appendChild(opt);
    }
    typeSelect.value = existingConcert.concert_type;
  }

  function refreshEntitySelects(preserve = true) {
    fillSelect(
      venueSelect,
      venues,
      "Selecione o local (opcional)",
      (v) => (v.city ? `${v.name} (${v.city})` : v.name),
      preserve ? venueSelect.value : existingConcert?.venue?.id
    );
    fillSelect(
      ensembleSelect,
      ensembles,
      "Selecione a orquestra/grupo (opcional)",
      (e) => e.name,
      preserve ? ensembleSelect.value : existingConcert?.ensemble?.id
    );
    const sortedPerformers = [...performers].sort((a, b) => {
      const aCond = (a.primary_role || "").toLowerCase().includes("conductor") ? 0 : 1;
      const bCond = (b.primary_role || "").toLowerCase().includes("conductor") ? 0 : 1;
      return aCond - bCond || a.name.localeCompare(b.name);
    });
    fillSelect(
      conductorSelect,
      sortedPerformers,
      "Sem regente / Selecione",
      (p) => (p.primary_role ? `${p.name} (${p.primary_role})` : p.name),
      preserve ? conductorSelect.value : existingConcert?.conductor?.id
    );
  }

  function fillSelect(selectEl, items, emptyLabel, labelFn, selectedId) {
    const sorted = items === venues || items === ensembles
      ? [...items].sort((a, b) => a.name.localeCompare(b.name))
      : items;
    selectEl.innerHTML =
      `<option value="">${escapeHtml(emptyLabel)}</option>` +
      sorted
        .map((item) => `<option value="${item.id}">${escapeHtml(labelFn(item))}</option>`)
        .join("");
    if (selectedId) {
      selectEl.value = String(selectedId);
    }
  }

  refreshEntitySelects(false);

  // Avaliação por estrelas
  function renderRating() {
    container.querySelectorAll(".star-btn").forEach((btn) => {
      const n = Number(btn.dataset.star);
      btn.classList.toggle("active", formState.rating !== null && n <= formState.rating);
    });
  }
  renderRating();
  container.querySelectorAll(".star-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      formState.rating = Number(btn.dataset.star);
      renderRating();
    });
  });
  container.querySelector("#cf-rating-clear")?.addEventListener("click", () => {
    formState.rating = null;
    renderRating();
  });

  // Aposta do concerto (0 a 10)
  const betMyValEl = container.querySelector("#cf-bet-my-val");
  const betDadValEl = container.querySelector("#cf-bet-dad-val");
  const betResultValEl = container.querySelector("#cf-bet-result-val");
  const betPreviewEl = container.querySelector("#cf-bet-preview");

  function renderBetUI() {
    if (betMyValEl) {
      betMyValEl.textContent = formState.betMyGuess !== null ? String(formState.betMyGuess) : "—";
    }
    if (betDadValEl) {
      betDadValEl.textContent = formState.betDadGuess !== null ? String(formState.betDadGuess) : "—";
    }
    if (betResultValEl) {
      betResultValEl.textContent = formState.betResult !== null ? String(formState.betResult) : "—";
    }

    container.querySelectorAll("#cf-bet-my .bet-num-btn").forEach((btn) => {
      const n = Number(btn.dataset.num);
      const isSelected = n === formState.betMyGuess;
      const isTaken = n === formState.betDadGuess;
      btn.classList.toggle("active-me", isSelected);
      btn.classList.toggle("taken", isTaken);
      btn.disabled = isTaken;
      btn.setAttribute("aria-pressed", isSelected ? "true" : "false");
    });

    container.querySelectorAll("#cf-bet-dad .bet-num-btn").forEach((btn) => {
      const n = Number(btn.dataset.num);
      const isSelected = n === formState.betDadGuess;
      const isTaken = n === formState.betMyGuess;
      btn.classList.toggle("active-dad", isSelected);
      btn.classList.toggle("taken", isTaken);
      btn.disabled = isTaken;
      btn.setAttribute("aria-pressed", isSelected ? "true" : "false");
    });

    container.querySelectorAll("#cf-bet-result .bet-num-btn").forEach((btn) => {
      const n = Number(btn.dataset.num);
      const isSelected = n === formState.betResult;
      btn.classList.toggle("active-result", isSelected);
      btn.setAttribute("aria-pressed", isSelected ? "true" : "false");
    });

    if (!betPreviewEl) return;
    const { betMyGuess, betDadGuess, betResult } = formState;
    if (betMyGuess === null && betDadGuess === null && betResult === null) {
      betPreviewEl.innerHTML = `<span class="muted">Opcional — registre os palpites e o número correto quando jogarem.</span>`;
    } else if (betResult === null) {
      betPreviewEl.innerHTML = `<span class="badge">Aguardando resultado correto</span>`;
    } else if (betMyGuess === null && betDadGuess === null) {
      betPreviewEl.innerHTML = `<span class="badge">Informe ao menos um palpite para apurar o vencedor</span>`;
    } else if (betMyGuess !== null && betMyGuess === betResult) {
      betPreviewEl.innerHTML = `<span class="badge badge-success">Você acertou!</span> <span class="muted">Seu pai escolhe primeiro no próximo concerto.</span>`;
    } else if (betDadGuess !== null && betDadGuess === betResult) {
      betPreviewEl.innerHTML = `<span class="badge badge-gold">Seu pai acertou!</span> <span class="muted">Você escolhe primeiro no próximo concerto.</span>`;
    } else {
      betPreviewEl.innerHTML = `<span class="badge">Ninguém acertou</span> <span class="muted">Sem vencedor nesta rodada.</span>`;
    }
  }

  container.querySelectorAll("#cf-bet-my .bet-num-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const n = Number(btn.dataset.num);
      if (n === formState.betDadGuess) return;
      formState.betMyGuess = formState.betMyGuess === n ? null : n;
      renderBetUI();
    });
  });

  container.querySelectorAll("#cf-bet-dad .bet-num-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const n = Number(btn.dataset.num);
      if (n === formState.betMyGuess) return;
      formState.betDadGuess = formState.betDadGuess === n ? null : n;
      renderBetUI();
    });
  });

  container.querySelectorAll("#cf-bet-result .bet-num-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const n = Number(btn.dataset.num);
      formState.betResult = formState.betResult === n ? null : n;
      renderBetUI();
    });
  });

  container.querySelector("#cf-bet-clear")?.addEventListener("click", () => {
    formState.betMyGuess = null;
    formState.betDadGuess = null;
    formState.betResult = null;
    renderBetUI();
  });

  renderBetUI();

  // Foto do programa
  function renderPhotoPreview() {
    const src = formState.pendingPreviewUrl || (!formState.removeExistingImage ? formState.existingImageUrl : null);
    if (src) {
      photoPreviewWrap.innerHTML = `<img src="${escapeHtml(src)}" alt="Prévia do programa" class="photo-preview">`;
      photoRemoveBtn.classList.remove("hidden");
    } else {
      photoPreviewWrap.innerHTML = "";
      photoRemoveBtn.classList.add("hidden");
    }
  }
  renderPhotoPreview();

  function setPendingFile(file) {
    if (!file) return;
    if (formState.pendingPreviewUrl) {
      URL.revokeObjectURL(formState.pendingPreviewUrl);
    }
    formState.pendingFile = file;
    formState.pendingPreviewUrl = URL.createObjectURL(file);
    formState.removeExistingImage = false;
    renderPhotoPreview();
  }

  container.querySelector("#photo-pick-btn")?.addEventListener("click", () => photoInput.click());
  photoInput.addEventListener("change", () => {
    if (photoInput.files?.[0]) {
      setPendingFile(photoInput.files[0]);
    }
  });
  photoRemoveBtn.addEventListener("click", () => {
    if (formState.pendingPreviewUrl) {
      URL.revokeObjectURL(formState.pendingPreviewUrl);
    }
    formState.pendingFile = null;
    formState.pendingPreviewUrl = null;
    formState.removeExistingImage = Boolean(formState.existingImageUrl);
    photoInput.value = "";
    renderPhotoPreview();
  });
  photoDropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    photoDropzone.classList.add("dragover");
  });
  photoDropzone.addEventListener("dragleave", () => photoDropzone.classList.remove("dragover"));
  photoDropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    photoDropzone.classList.remove("dragover");
    const file = e.dataTransfer?.files?.[0];
    if (file) setPendingFile(file);
  });

  // Criação rápida inline de entidades
  container.querySelector("#quick-add-venue")?.addEventListener("click", () => {
    openQuickEntityModal("Novo local / sala", [
      { name: "name", label: "Nome *", required: true, placeholder: "Ex: Sala Minas Gerais" },
      { name: "city", label: "Cidade", placeholder: "Ex: Belo Horizonte" },
      { name: "country", label: "País", placeholder: "Ex: Brazil" },
    ], async (data) => {
      const created = await api.entities.create("venues", data);
      venues.push(created);
      refreshEntitySelects(true);
      venueSelect.value = String(created.id);
    });
  });

  container.querySelector("#quick-add-ensemble")?.addEventListener("click", () => {
    openQuickEntityModal("Nova orquestra / grupo", [
      { name: "name", label: "Nome *", required: true, placeholder: "Ex: Filarmônica de Minas Gerais" },
      { name: "ensemble_type", label: "Tipo", placeholder: "Orchestra, Quartet, Choir…" },
      { name: "city", label: "Cidade", placeholder: "Ex: Belo Horizonte" },
      { name: "country", label: "País", placeholder: "Ex: Brazil" },
    ], async (data) => {
      const created = await api.entities.create("ensembles", data);
      ensembles.push(created);
      refreshEntitySelects(true);
      ensembleSelect.value = String(created.id);
    });
  });

  container.querySelector("#quick-add-conductor")?.addEventListener("click", () => {
    openQuickEntityModal("Novo regente", [
      { name: "name", label: "Nome *", required: true, placeholder: "Ex: Fabio Mechetti" },
      { name: "primary_role", label: "Papel principal", value: "Conductor" },
      { name: "nationality", label: "Nacionalidade", placeholder: "Ex: Brazil" },
    ], async (data) => {
      const created = await api.entities.create("performers", data);
      performers.push(created);
      refreshEntitySelects(true);
      conductorSelect.value = String(created.id);
    });
  });

  // Busca instantânea FTS5 de obras
  const runWorkSearch = debounce(async () => {
    const query = workSearchInput.value.trim();
    if (!query) {
      formState.searchResults = [];
      formState.highlightIdx = -1;
      workResultsBox.classList.add("hidden");
      workResultsBox.innerHTML = "";
      return;
    }
    try {
      const works = await api.catalog.searchWorks({ q: query, limit: 15 });
      formState.searchResults = works;
      formState.highlightIdx = works.length > 0 ? 0 : -1;
      renderSearchResults();
    } catch (err) {
      showToast(err.message, "error");
    }
  }, 180);

  function renderSearchResults() {
    if (!workSearchInput.value.trim()) {
      workResultsBox.classList.add("hidden");
      return;
    }
    if (formState.searchResults.length === 0) {
      workResultsBox.innerHTML = `
        <div style="padding:12px; display:flex; justify-content:space-between; align-items:center; gap:8px;">
          <span class="muted">Nenhuma obra encontrada no catálogo.</span>
          <button type="button" class="btn btn-sm" id="search-empty-create">Cadastrar manual</button>
        </div>
      `;
      workResultsBox.classList.remove("hidden");
      workResultsBox.querySelector("#search-empty-create")?.addEventListener("click", openManualWorkModal);
      return;
    }

    workResultsBox.innerHTML = formState.searchResults
      .map((w, idx) => {
        const meta = [w.subtitle, w.catalogue_number, w.genre ? translateGenre(w.genre) : null]
          .filter(Boolean)
          .join(" · ");
        return `
          <button type="button" class="search-result-item ${
            idx === formState.highlightIdx ? "highlighted" : ""
          }" data-idx="${idx}">
            <div>
              <div style="font-weight:700;">${escapeHtml(w.composer_name)} — ${escapeHtml(w.title)}</div>
              ${meta ? `<div class="muted" style="font-size:0.8rem;">${escapeHtml(meta)}</div>` : ""}
            </div>
            <span class="badge badge-accent">+ Adicionar</span>
          </button>
        `;
      })
      .join("");
    workResultsBox.classList.remove("hidden");

    workResultsBox.querySelectorAll(".search-result-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        const work = formState.searchResults[Number(btn.dataset.idx)];
        addWorkToProgram(work);
      });
    });
  }

  workSearchInput.addEventListener("input", runWorkSearch);
  workSearchInput.addEventListener("keydown", (e) => {
    if (workResultsBox.classList.contains("hidden") || formState.searchResults.length === 0) {
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      formState.highlightIdx = (formState.highlightIdx + 1) % formState.searchResults.length;
      renderSearchResults();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      formState.highlightIdx =
        (formState.highlightIdx - 1 + formState.searchResults.length) % formState.searchResults.length;
      renderSearchResults();
    } else if (e.key === "Enter" && formState.highlightIdx >= 0) {
      e.preventDefault();
      addWorkToProgram(formState.searchResults[formState.highlightIdx]);
    } else if (e.key === "Escape") {
      workResultsBox.classList.add("hidden");
    }
  });

  function addWorkToProgram(work) {
    formState.programItems.push({
      work_id: work.id,
      work_title: work.title,
      work_subtitle: work.subtitle,
      work_catalogue_number: work.catalogue_number,
      work_genre: work.genre,
      composer_name: work.composer_name,
      is_encore: false,
      movements_played: "",
      notes: "",
      performers: [],
    });
    workSearchInput.value = "";
    formState.searchResults = [];
    workResultsBox.classList.add("hidden");
    renderProgramItems();
  }

  container.querySelector("#quick-add-work")?.addEventListener("click", openManualWorkModal);

  async function openManualWorkModal() {
    let composers = [];
    try {
      composers = await api.catalog.listComposers({ limit: 500 });
    } catch (err) {
      showToast(err.message, "error");
      return;
    }

    openModal({
      title: "Cadastrar obra manual",
      bodyHtml: `
        <form id="manual-work-form" class="stack-md">
          <div class="pill-group">
            <button type="button" class="pill active" data-mode="existing">Compositor existente</button>
            <button type="button" class="pill" data-mode="new">Novo compositor</button>
          </div>

          <div id="existing-composer-box" class="stack-sm">
            <label class="field">
              <span>Filtrar compositor</span>
              <input type="search" id="mw-comp-filter" placeholder="Digite para filtrar (ex: Villa-Lobos, Mozart)…">
            </label>
            <label class="field">
              <span>Compositor *</span>
              <select id="mw-comp-select" required></select>
            </label>
          </div>

          <div id="new-composer-box" class="stack-sm hidden">
            <div class="form-two-col">
              <label class="field">
                <span>Nome curto *</span>
                <input type="text" id="mw-new-name" placeholder="Ex: Villa-Lobos">
              </label>
              <label class="field">
                <span>Nome completo</span>
                <input type="text" id="mw-new-complete" placeholder="Ex: Heitor Villa-Lobos">
              </label>
            </div>
            <div class="form-two-col">
              <label class="field">
                <span>Período</span>
                <select id="mw-new-epoch">
                  <option value="">Não informado</option>
                  ${EPOCH_OPTIONS.map((ep) => `<option value="${ep}">${ep}</option>`).join("")}
                </select>
              </label>
              <label class="field">
                <span>Nacionalidade</span>
                <input type="text" id="mw-new-nat" placeholder="Ex: Brazil">
              </label>
            </div>
          </div>

          <label class="field">
            <span>Título da obra *</span>
            <input type="text" id="mw-title" required placeholder="Ex: Bachianas Brasileiras No. 4">
          </label>
          <div class="form-two-col">
            <label class="field">
              <span>Subtítulo / Apelido</span>
              <input type="text" id="mw-subtitle" placeholder="Ex: Para orquestra">
            </label>
            <label class="field">
              <span>Catálogo</span>
              <input type="text" id="mw-cat" placeholder="Ex: W424, Op. 67">
            </label>
          </div>
          <div class="form-two-col">
            <label class="field">
              <span>Gênero</span>
              <select id="mw-genre">
                <option value="">Não informado</option>
                ${GENRE_OPTIONS.map(
                  (g) => `<option value="${g}">${escapeHtml(translateGenre(g))}</option>`
                ).join("")}
              </select>
            </label>
            <label class="field">
              <span>Ano de composição</span>
              <input type="number" id="mw-year" min="1000" max="2100" placeholder="Ex: 1941">
            </label>
          </div>

          <p id="mw-error" class="form-error hidden"></p>
          <div class="row-wrap" style="justify-content:flex-end;">
            <button type="button" class="btn" id="mw-cancel">Cancelar</button>
            <button type="submit" class="btn btn-primary" id="mw-submit">Cadastrar e adicionar ao programa</button>
          </div>
        </form>
      `,
      onMount: (body) => {
        let mode = "existing";
        const compFilter = body.querySelector("#mw-comp-filter");
        const compSelect = body.querySelector("#mw-comp-select");
        const existingBox = body.querySelector("#existing-composer-box");
        const newBox = body.querySelector("#new-composer-box");
        const errorEl = body.querySelector("#mw-error");

        function renderComposerOptions(filterTerm = "") {
          const norm = filterTerm.trim().toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");
          const list = norm
            ? composers.filter((c) => {
                const hay = `${c.name} ${c.complete_name}`.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");
                return hay.includes(norm);
              })
            : composers;
          compSelect.innerHTML = list
            .map((c) => `<option value="${c.id}">${escapeHtml(c.complete_name)} (${escapeHtml(c.name)})</option>`)
            .join("");
        }
        renderComposerOptions();
        compFilter.addEventListener("input", () => renderComposerOptions(compFilter.value));

        body.querySelectorAll("[data-mode]").forEach((pill) => {
          pill.addEventListener("click", () => {
            mode = pill.dataset.mode;
            body.querySelectorAll("[data-mode]").forEach((p) => p.classList.toggle("active", p === pill));
            existingBox.classList.toggle("hidden", mode !== "existing");
            newBox.classList.toggle("hidden", mode !== "new");
            compSelect.required = mode === "existing";
            body.querySelector("#mw-new-name").required = mode === "new";
          });
        });

        body.querySelector("#mw-cancel")?.addEventListener("click", closeModal);
        body.querySelector("#manual-work-form")?.addEventListener("submit", async (ev) => {
          ev.preventDefault();
          errorEl.classList.add("hidden");
          const submitBtn = body.querySelector("#mw-submit");
          submitBtn.disabled = true;

          try {
            let composerId;
            if (mode === "new") {
              const createdComp = await api.catalog.createComposer({
                name: body.querySelector("#mw-new-name").value,
                complete_name: body.querySelector("#mw-new-complete").value || null,
                epoch: body.querySelector("#mw-new-epoch").value || null,
                nationality: body.querySelector("#mw-new-nat").value || null,
              });
              composerId = createdComp.id;
            } else {
              composerId = Number(compSelect.value);
            }

            const yearVal = body.querySelector("#mw-year").value.trim();
            const createdWork = await api.catalog.createWork({
              composer_id: composerId,
              title: body.querySelector("#mw-title").value,
              subtitle: body.querySelector("#mw-subtitle").value || null,
              catalogue_number: body.querySelector("#mw-cat").value || null,
              genre: body.querySelector("#mw-genre").value || null,
              composition_year: yearVal ? Number(yearVal) : null,
            });
            addWorkToProgram(createdWork);
            closeModal();
            showToast("Obra cadastrada e adicionada ao programa.", "success");
          } catch (err) {
            errorEl.textContent = err.message;
            errorEl.classList.remove("hidden");
            submitBtn.disabled = false;
          }
        });
      },
    });
  }

  function renderProgramItems() {
    const count = formState.programItems.length;
    programCountEl.textContent =
      count === 1 ? "1 obra no programa" : `${count} obras no programa`;

    if (count === 0) {
      programListEl.innerHTML = `
        <div class="empty-state" style="padding:26px 14px;">
          <p class="muted" style="margin:0;">Nenhuma obra adicionada ainda. Use a busca acima para montar o programa.</p>
        </div>
      `;
      return;
    }

    const performerOptionsHtml = performers
      .map(
        (p) =>
          `<option value="${p.id}">${escapeHtml(p.name)}${
            p.primary_role ? ` (${escapeHtml(p.primary_role)})` : ""
          }</option>`
      )
      .join("");

    programListEl.innerHTML = formState.programItems
      .map((item, idx) => {
        const meta = [item.work_subtitle, item.work_catalogue_number].filter(Boolean).join(" · ");
        return `
          <div class="program-editor-item" data-index="${idx}">
            <div class="program-editor-top">
              <div>
                <div class="program-composer">${idx + 1}. ${escapeHtml(item.composer_name)}</div>
                <div class="program-work-title">${escapeHtml(item.work_title)}</div>
                ${meta ? `<div class="muted" style="font-size:0.82rem;">${escapeHtml(meta)}</div>` : ""}
              </div>
              <div class="row-wrap">
                <button type="button" class="btn btn-sm move-up-btn" ${idx === 0 ? "disabled" : ""} title="Subir">↑</button>
                <button type="button" class="btn btn-sm move-down-btn" ${idx === count - 1 ? "disabled" : ""} title="Descer">↓</button>
                <button type="button" class="btn btn-danger btn-sm remove-item-btn" title="Remover">×</button>
              </div>
            </div>

            <div class="form-two-col">
              <label class="field">
                <span>Movimentos tocados (vazio = íntegra)</span>
                <input type="text" class="item-movements-input" placeholder="Ex: II. Adagio" value="${escapeHtml(
                  item.movements_played
                )}">
              </label>
              <div class="field" style="justify-content:flex-end;">
                <label class="checkbox-label" style="min-height:40px;">
                  <input type="checkbox" class="item-encore-input" ${item.is_encore ? "checked" : ""}>
                  <span>Bis (Encore)</span>
                </label>
              </div>
            </div>

            <label class="field">
              <span>Nota sobre esta peça</span>
              <input type="text" class="item-notes-input" placeholder="Ex: Execução eletrizante do finale" value="${escapeHtml(
                item.notes
              )}">
            </label>

            <div class="stack-sm">
              <span class="field-label">Solistas / Intérpretes desta obra</span>
              <div class="row-wrap">
                ${
                  item.performers.length
                    ? item.performers
                        .map(
                          (p, pIdx) => `
                          <span class="performer-chip">
                            <span><strong>${escapeHtml(p.performer_name)}</strong> · ${escapeHtml(p.role)}</span>
                            <button type="button" class="remove-perf-chip" data-pidx="${pIdx}" aria-label="Remover">×</button>
                          </span>`
                        )
                        .join("")
                    : '<span class="muted" style="font-size:0.82rem;">Nenhum solista vinculado.</span>'
                }
              </div>

              <div class="form-two-col" style="margin-top:4px;">
                <div class="input-with-btn">
                  <select class="add-perf-select">
                    <option value="">Selecionar intérprete…</option>
                    ${performerOptionsHtml}
                  </select>
                  <button type="button" class="btn btn-sm quick-add-perf-btn" title="Cadastrar novo intérprete">+</button>
                </div>
                <div class="input-with-btn">
                  <input type="text" class="add-perf-role" list="role-suggestions" placeholder="Papel (ex: Soloist - Piano)">
                  <button type="button" class="btn btn-sm add-perf-confirm-btn">Incluir</button>
                </div>
              </div>
            </div>
          </div>
        `;
      })
      .join("") +
      `<datalist id="role-suggestions">${ROLE_SUGGESTIONS.map(
        (r) => `<option value="${escapeHtml(r)}">`
      ).join("")}</datalist>`;

    programListEl.querySelectorAll(".program-editor-item").forEach((el) => {
      const idx = Number(el.dataset.index);
      const item = formState.programItems[idx];

      el.querySelector(".move-up-btn")?.addEventListener("click", () => {
        [formState.programItems[idx - 1], formState.programItems[idx]] = [
          formState.programItems[idx],
          formState.programItems[idx - 1],
        ];
        renderProgramItems();
      });

      el.querySelector(".move-down-btn")?.addEventListener("click", () => {
        [formState.programItems[idx + 1], formState.programItems[idx]] = [
          formState.programItems[idx],
          formState.programItems[idx + 1],
        ];
        renderProgramItems();
      });

      el.querySelector(".remove-item-btn")?.addEventListener("click", () => {
        formState.programItems.splice(idx, 1);
        renderProgramItems();
      });

      el.querySelector(".item-movements-input")?.addEventListener("input", (e) => {
        item.movements_played = e.target.value;
      });
      el.querySelector(".item-encore-input")?.addEventListener("change", (e) => {
        item.is_encore = e.target.checked;
      });
      el.querySelector(".item-notes-input")?.addEventListener("input", (e) => {
        item.notes = e.target.value;
      });

      el.querySelectorAll(".remove-perf-chip").forEach((btn) => {
        btn.addEventListener("click", () => {
          item.performers.splice(Number(btn.dataset.pidx), 1);
          renderProgramItems();
        });
      });

      const perfSelect = el.querySelector(".add-perf-select");
      const roleInput = el.querySelector(".add-perf-role");

      perfSelect?.addEventListener("change", () => {
        const chosen = performers.find((p) => p.id === Number(perfSelect.value));
        if (chosen && !roleInput.value.trim()) {
          if (chosen.primary_role && chosen.primary_role.toLowerCase() !== "conductor") {
            roleInput.value = `Soloist - ${chosen.primary_role}`;
          }
        }
      });

      el.querySelector(".add-perf-confirm-btn")?.addEventListener("click", () => {
        const perfId = Number(perfSelect.value);
        const perf = performers.find((p) => p.id === perfId);
        if (!perf) {
          showToast("Selecione um intérprete primeiro.", "error");
          return;
        }
        const role = roleInput.value.trim() || (perf.primary_role ? `Soloist - ${perf.primary_role}` : "Soloist");
        const exists = item.performers.some((p) => p.performer_id === perf.id && p.role === role);
        if (!exists) {
          item.performers.push({ performer_id: perf.id, performer_name: perf.name, role });
        }
        renderProgramItems();
      });

      el.querySelector(".quick-add-perf-btn")?.addEventListener("click", () => {
        openQuickEntityModal("Novo intérprete", [
          { name: "name", label: "Nome *", required: true, placeholder: "Ex: Martha Argerich" },
          { name: "primary_role", label: "Instrumento / Voz / Papel", placeholder: "Ex: Piano, Violin, Soprano" },
          { name: "nationality", label: "Nacionalidade", placeholder: "Ex: Argentina" },
        ], async (data) => {
          const created = await api.entities.create("performers", data);
          performers.push(created);
          refreshEntitySelects(true);
          const role = created.primary_role ? `Soloist - ${created.primary_role}` : "Soloist";
          item.performers.push({ performer_id: created.id, performer_name: created.name, role });
          renderProgramItems();
        });
      });
    });
  }

  renderProgramItems();

  container.querySelector("#concert-editor-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (formState.saving) return;
    formState.saving = true;

    const saveBtn = container.querySelector("#save-concert-btn");
    saveBtn.disabled = true;
    saveBtn.textContent = "Salvando…";

    const payload = {
      concert_date: dateInput.value,
      venue_id: venueSelect.value ? Number(venueSelect.value) : null,
      ensemble_id: ensembleSelect.value ? Number(ensembleSelect.value) : null,
      conductor_id: conductorSelect.value ? Number(conductorSelect.value) : null,
      concert_type: typeSelect.value || null,
      season: seasonInput.value.trim() || null,
      series: seriesInput.value.trim() || null,
      seat: seatInput.value.trim() || null,
      rating: formState.rating,
      notes: notesInput.value.trim() || null,
      dad_notes: dadNotesInput.value.trim() || null,
      bet_my_guess: formState.betMyGuess,
      bet_dad_guess: formState.betDadGuess,
      bet_result: formState.betResult,
      program_items: formState.programItems.map((item, idx) => ({
        work_id: item.work_id,
        order_index: idx + 1,
        is_encore: item.is_encore,
        movements_played: item.movements_played.trim() || null,
        notes: item.notes.trim() || null,
        performers: item.performers.map((p) => ({
          performer_id: p.performer_id,
          role: p.role,
        })),
      })),
    };

    try {
      let saved = isEdit
        ? await api.concerts.update(concertId, payload)
        : await api.concerts.create(payload);

      if (formState.pendingFile) {
        saved = await api.concerts.uploadImage(saved.id, formState.pendingFile);
      } else if (formState.removeExistingImage && isEdit) {
        saved = await api.concerts.deleteImage(saved.id);
      }

      if (formState.pendingPreviewUrl) {
        URL.revokeObjectURL(formState.pendingPreviewUrl);
      }
      appState.selectedConcertId = saved.id;
      appState.refreshSidebarStats?.();
      showToast(isEdit ? "Concerto atualizado!" : "Concerto registrado!", "success");
      window.location.hash = "#diary";
    } catch (err) {
      showToast(err.message, "error");
      formState.saving = false;
      saveBtn.disabled = false;
      saveBtn.textContent = isEdit ? "Salvar alterações" : "Salvar concerto";
    }
  });
}

function openQuickEntityModal(title, fields, onSave) {
  openModal({
    title,
    bodyHtml: `
      <form id="quick-entity-form" class="stack-md">
        ${fields
          .map(
            (f) => `
          <label class="field">
            <span>${escapeHtml(f.label)}</span>
            <input type="text" name="${escapeHtml(f.name)}" ${
              f.required ? "required" : ""
            } value="${escapeHtml(f.value || "")}" placeholder="${escapeHtml(f.placeholder || "")}">
          </label>`
          )
          .join("")}
        <p id="qe-error" class="form-error hidden"></p>
        <div class="row-wrap" style="justify-content:flex-end;">
          <button type="button" class="btn" id="qe-cancel">Cancelar</button>
          <button type="submit" class="btn btn-primary" id="qe-submit">Salvar</button>
        </div>
      </form>
    `,
    onMount: (body) => {
      body.querySelector("#qe-cancel")?.addEventListener("click", closeModal);
      body.querySelector("input")?.focus();
      body.querySelector("#quick-entity-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = body.querySelector("#qe-error");
        const submitBtn = body.querySelector("#qe-submit");
        errEl.classList.add("hidden");
        submitBtn.disabled = true;

        const data = {};
        for (const f of fields) {
          const val = body.querySelector(`[name="${f.name}"]`).value.trim();
          data[f.name] = val || null;
        }
        try {
          await onSave(data);
          closeModal();
          showToast("Cadastro realizado!", "success");
        } catch (err) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
          submitBtn.disabled = false;
        }
      });
    },
  });
}

function renderBetNumberButtons() {
  return Array.from({ length: 11 }, (_, n) =>
    `<button type="button" class="bet-num-btn tabular" data-num="${n}" aria-pressed="false">${n}</button>`
  ).join("");
}

function renderBetPriorityBanner(betStatus) {
  const dateLabel = betStatus.last_concert_date ? formatDateBR(betStatus.last_concert_date) : "último concerto";
  const venueLabel = betStatus.last_venue_name ? ` · ${escapeHtml(betStatus.last_venue_name)}` : "";
  const myGuess = betStatus.last_bet_my_guess ?? "—";
  const dadGuess = betStatus.last_bet_dad_guess ?? "—";
  const result = betStatus.last_bet_result ?? "—";
  const summary = `Em ${escapeHtml(dateLabel)}${venueLabel}: Você ${escapeHtml(myGuess)} × Pai ${escapeHtml(dadGuess)} · Resultado ${escapeHtml(result)}.`;

  if (betStatus.priority_player === "me") {
    return `
      <div class="bet-priority-banner bet-priority-me">
        <strong>Prioridade sua para escolher primeiro</strong>
        <span>Seu pai acertou na última aposta. ${summary}</span>
      </div>
    `;
  }
  if (betStatus.priority_player === "dad") {
    return `
      <div class="bet-priority-banner bet-priority-dad">
        <strong>Prioridade do seu pai para escolher primeiro</strong>
        <span>Você acertou na última aposta. ${summary}</span>
      </div>
    `;
  }
  return `
    <div class="bet-priority-banner bet-priority-neutral">
      <strong>Última aposta sem acertador</strong>
      <span>Ninguém cravou o número exato (sem prioridade definida). ${summary}</span>
    </div>
  `;
}
