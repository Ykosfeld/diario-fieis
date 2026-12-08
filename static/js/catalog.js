/**
 * View de Catálogo e Cadastros: gerenciamento de compositores, obras, locais, grupos e intérpretes.
 */

import { api } from "./api.js?v=5";
import {
  closeModal,
  debounce,
  escapeHtml,
  openModal,
  showToast,
  translateEpoch,
  translateGenre,
} from "./utils.js";

const TABS = [
  { id: "composers", label: "Compositores", singular: "Compositor" },
  { id: "works", label: "Obras", singular: "Obra" },
  { id: "venues", label: "Locais", singular: "Local" },
  { id: "ensembles", label: "Grupos / Orquestras", singular: "Grupo / Orquestra" },
  { id: "performers", label: "Intérpretes", singular: "Intérprete" },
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

export async function renderCatalogView(container, appState) {
  const state = {
    tab: "composers",
    q: "",
    manualOnly: false,
    items: [],
  };

  container.innerHTML = `
    <div class="view-header">
      <div>
        <h1 class="page-title"><span class="illuminated-word"><span class="illuminated-initial">C</span>atálogo</span> e <span class="illuminated-word"><span class="illuminated-initial">C</span>adastros</span></h1>
        <p>Adicione compositores brasileiros/contemporâneos, obras manuais e entidades.</p>
      </div>
      <button type="button" class="btn btn-primary" id="cat-create-btn">+ Novo compositor</button>
    </div>

    <div class="pill-group" id="cat-tabs" style="margin-bottom:14px;">
      ${TABS.map(
        (t) =>
          `<button type="button" class="pill ${t.id === state.tab ? "active" : ""}" data-tab="${
            t.id
          }">${escapeHtml(t.label)}</button>`
      ).join("")}
    </div>

    <div class="card catalog-toolbar">
      <input type="search" id="cat-search" data-shortcut-search placeholder="Buscar no catálogo…" style="max-width:420px;">
      <label class="checkbox-label" id="cat-manual-wrap">
        <input type="checkbox" id="cat-manual-only">
        <span>Somente cadastros manuais</span>
      </label>
    </div>

    <div id="cat-table-wrap" class="loading-state">Carregando catálogo…</div>
  `;

  const searchInput = container.querySelector("#cat-search");
  const manualWrap = container.querySelector("#cat-manual-wrap");
  const manualCheck = container.querySelector("#cat-manual-only");
  const createBtn = container.querySelector("#cat-create-btn");
  const tableWrap = container.querySelector("#cat-table-wrap");

  function updateToolbar() {
    const activeTab = TABS.find((t) => t.id === state.tab);
    createBtn.textContent = `+ Novo ${activeTab.singular.toLowerCase()}`;
    const supportsManual = state.tab === "composers" || state.tab === "works";
    manualWrap.classList.toggle("hidden", !supportsManual);
  }

  async function fetchItems() {
    tableWrap.innerHTML = `<div class="loading-state">Carregando…</div>`;
    try {
      if (state.tab === "composers") {
        state.items = await api.catalog.listComposers({
          q: state.q || undefined,
          manual_only: state.manualOnly ? "true" : undefined,
          limit: 100,
        });
      } else if (state.tab === "works") {
        state.items = await api.catalog.listWorks({
          q: state.q || undefined,
          manual_only: state.manualOnly ? "true" : undefined,
          limit: 80,
        });
      } else {
        state.items = await api.entities.list(state.tab, {
          q: state.q || undefined,
          limit: 150,
        });
      }
      renderTable();
    } catch (err) {
      tableWrap.innerHTML = `<div class="empty-state"><h3>Erro</h3><p class="muted">${escapeHtml(
        err.message
      )}</p></div>`;
    }
  }

  function renderTable() {
    if (state.items.length === 0) {
      tableWrap.innerHTML = `
        <div class="empty-state">
          <h3>Nenhum registro encontrado</h3>
          <p class="muted">Ajuste o filtro ou adicione um novo cadastro manual.</p>
        </div>
      `;
      return;
    }

    let headHtml = "";
    let rowsHtml = "";

    if (state.tab === "composers") {
      headHtml = `<tr><th>Compositor</th><th>Período</th><th>Nacionalidade</th><th>Obras</th><th>Origem</th><th></th></tr>`;
      rowsHtml = state.items
        .map(
          (c) => `
          <tr>
            <td>
              <strong>${escapeHtml(c.complete_name)}</strong>
              <div class="muted" style="font-size:0.8rem;">${escapeHtml(c.name)}</div>
            </td>
            <td>${escapeHtml(translateEpoch(c.epoch) || "—")}</td>
            <td>${escapeHtml(c.nationality || "—")}</td>
            <td class="tabular">${c.works_count}</td>
            <td>${
              c.is_manual
                ? '<span class="badge badge-gold">Manual</span>'
                : '<span class="badge">Open Opus</span>'
            }</td>
            <td style="text-align:right; white-space:nowrap;">
              <button type="button" class="btn btn-sm edit-item-btn" data-id="${c.id}">Editar</button>
              <button type="button" class="btn btn-danger btn-sm delete-item-btn" data-id="${c.id}">Excluir</button>
            </td>
          </tr>`
        )
        .join("");
    } else if (state.tab === "works") {
      headHtml = `<tr><th>Obra</th><th>Compositor</th><th>Gênero</th><th>Catálogo</th><th>Origem</th><th></th></tr>`;
      rowsHtml = state.items
        .map(
          (w) => `
          <tr>
            <td>
              <strong>${escapeHtml(w.title)}</strong>
              ${w.subtitle ? `<div class="muted" style="font-size:0.8rem;">${escapeHtml(w.subtitle)}</div>` : ""}
            </td>
            <td>${escapeHtml(w.composer_name)}</td>
            <td>${escapeHtml(translateGenre(w.genre) || "—")}</td>
            <td>${escapeHtml(w.catalogue_number || "—")}</td>
            <td>${
              w.is_manual
                ? '<span class="badge badge-gold">Manual</span>'
                : '<span class="badge">Open Opus</span>'
            }</td>
            <td style="text-align:right; white-space:nowrap;">
              <button type="button" class="btn btn-sm edit-item-btn" data-id="${w.id}">Editar</button>
              <button type="button" class="btn btn-danger btn-sm delete-item-btn" data-id="${w.id}">Excluir</button>
            </td>
          </tr>`
        )
        .join("");
    } else if (state.tab === "venues") {
      headHtml = `<tr><th>Local</th><th>Cidade</th><th>País</th><th></th></tr>`;
      rowsHtml = state.items
        .map(
          (v) => `
          <tr>
            <td><strong>${escapeHtml(v.name)}</strong></td>
            <td>${escapeHtml(v.city || "—")}</td>
            <td>${escapeHtml(v.country || "—")}</td>
            <td style="text-align:right; white-space:nowrap;">
              <button type="button" class="btn btn-sm edit-item-btn" data-id="${v.id}">Editar</button>
              <button type="button" class="btn btn-danger btn-sm delete-item-btn" data-id="${v.id}">Excluir</button>
            </td>
          </tr>`
        )
        .join("");
    } else if (state.tab === "ensembles") {
      headHtml = `<tr><th>Grupo / Orquestra</th><th>Tipo</th><th>Cidade</th><th>País</th><th></th></tr>`;
      rowsHtml = state.items
        .map(
          (e) => `
          <tr>
            <td><strong>${escapeHtml(e.name)}</strong></td>
            <td>${escapeHtml(e.ensemble_type || "—")}</td>
            <td>${escapeHtml(e.city || "—")}</td>
            <td>${escapeHtml(e.country || "—")}</td>
            <td style="text-align:right; white-space:nowrap;">
              <button type="button" class="btn btn-sm edit-item-btn" data-id="${e.id}">Editar</button>
              <button type="button" class="btn btn-danger btn-sm delete-item-btn" data-id="${e.id}">Excluir</button>
            </td>
          </tr>`
        )
        .join("");
    } else {
      headHtml = `<tr><th>Intérprete</th><th>Papel principal</th><th>Nacionalidade</th><th></th></tr>`;
      rowsHtml = state.items
        .map(
          (p) => `
          <tr>
            <td><strong>${escapeHtml(p.name)}</strong></td>
            <td>${escapeHtml(p.primary_role || "—")}</td>
            <td>${escapeHtml(p.nationality || "—")}</td>
            <td style="text-align:right; white-space:nowrap;">
              <button type="button" class="btn btn-sm edit-item-btn" data-id="${p.id}">Editar</button>
              <button type="button" class="btn btn-danger btn-sm delete-item-btn" data-id="${p.id}">Excluir</button>
            </td>
          </tr>`
        )
        .join("");
    }

    tableWrap.innerHTML = `
      <div class="data-table-wrap">
        <table class="data-table">
          <thead>${headHtml}</thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    `;

    tableWrap.querySelectorAll(".edit-item-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = state.items.find((row) => row.id === Number(btn.dataset.id));
        if (item) openItemModal(item);
      });
    });

    tableWrap.querySelectorAll(".delete-item-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = state.items.find((row) => row.id === Number(btn.dataset.id));
        if (item) confirmDeleteItem(item);
      });
    });
  }

  function confirmDeleteItem(item) {
    const label = item.complete_name || item.title || item.name;
    openModal({
      title: "Confirmar exclusão",
      bodyHtml: `
        <div class="stack-md">
          <p style="margin:0;">Excluir <strong>${escapeHtml(label)}</strong> do catálogo?</p>
          <div class="row-wrap" style="justify-content:flex-end;">
            <button type="button" class="btn" id="cd-cancel">Cancelar</button>
            <button type="button" class="btn btn-danger" id="cd-confirm">Excluir</button>
          </div>
        </div>
      `,
      onMount: (body) => {
        body.querySelector("#cd-cancel")?.addEventListener("click", closeModal);
        body.querySelector("#cd-confirm")?.addEventListener("click", async (ev) => {
          ev.currentTarget.disabled = true;
          try {
            if (state.tab === "composers") {
              await api.catalog.deleteComposer(item.id);
            } else if (state.tab === "works") {
              await api.catalog.deleteWork(item.id);
            } else {
              await api.entities.delete(state.tab, item.id);
            }
            closeModal();
            showToast("Registro excluído.", "success");
            appState.refreshSidebarStats?.();
            await fetchItems();
          } catch (err) {
            showToast(err.message, "error");
            closeModal();
          }
        });
      },
    });
  }

  async function openItemModal(existing = null) {
    const isEdit = existing !== null;
    if (state.tab === "works") {
      await openWorkModal(existing);
      return;
    }

    let fields = [];
    if (state.tab === "composers") {
      fields = [
        { name: "name", label: "Nome curto *", required: true, value: existing?.name },
        { name: "complete_name", label: "Nome completo", value: existing?.complete_name },
        {
          name: "epoch",
          label: "Período musical",
          type: "select",
          options: EPOCH_OPTIONS,
          value: existing?.epoch,
        },
        { name: "nationality", label: "Nacionalidade", value: existing?.nationality },
        { name: "birth_date", label: "Nascimento (AAAA-MM-DD ou AAAA)", value: existing?.birth_date },
        { name: "death_date", label: "Falecimento", value: existing?.death_date },
      ];
    } else if (state.tab === "venues") {
      fields = [
        { name: "name", label: "Nome *", required: true, value: existing?.name },
        { name: "city", label: "Cidade", value: existing?.city },
        { name: "country", label: "País", value: existing?.country },
      ];
    } else if (state.tab === "ensembles") {
      fields = [
        { name: "name", label: "Nome *", required: true, value: existing?.name },
        { name: "ensemble_type", label: "Tipo (Orchestra, Quartet, Choir…)", value: existing?.ensemble_type },
        { name: "city", label: "Cidade", value: existing?.city },
        { name: "country", label: "País", value: existing?.country },
      ];
    } else {
      fields = [
        { name: "name", label: "Nome *", required: true, value: existing?.name },
        { name: "primary_role", label: "Papel principal (Conductor, Piano, Violin…)", value: existing?.primary_role },
        { name: "nationality", label: "Nacionalidade", value: existing?.nationality },
      ];
    }

    const activeTab = TABS.find((t) => t.id === state.tab);
    openModal({
      title: `${isEdit ? "Editar" : "Novo"} ${activeTab.singular.toLowerCase()}`,
      bodyHtml: `
        <form id="cat-entity-form" class="stack-md">
          ${fields
            .map((f) => {
              if (f.type === "select") {
                return `
                  <label class="field">
                    <span>${escapeHtml(f.label)}</span>
                    <select name="${escapeHtml(f.name)}">
                      <option value="">Não informado</option>
                      ${f.options
                        .map(
                          (opt) =>
                            `<option value="${escapeHtml(opt)}" ${
                              f.value === opt ? "selected" : ""
                            }>${escapeHtml(opt)}</option>`
                        )
                        .join("")}
                    </select>
                  </label>`;
              }
              return `
                <label class="field">
                  <span>${escapeHtml(f.label)}</span>
                  <input type="text" name="${escapeHtml(f.name)}" ${
                    f.required ? "required" : ""
                  } value="${escapeHtml(f.value || "")}">
                </label>`;
            })
            .join("")}
          <p id="ce-error" class="form-error hidden"></p>
          <div class="row-wrap" style="justify-content:flex-end;">
            <button type="button" class="btn" id="ce-cancel">Cancelar</button>
            <button type="submit" class="btn btn-primary" id="ce-submit">Salvar</button>
          </div>
        </form>
      `,
      onMount: (body) => {
        body.querySelector("#ce-cancel")?.addEventListener("click", closeModal);
        body.querySelector("input")?.focus();
        body.querySelector("#cat-entity-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const errEl = body.querySelector("#ce-error");
          const submitBtn = body.querySelector("#ce-submit");
          errEl.classList.add("hidden");
          submitBtn.disabled = true;

          const data = {};
          for (const f of fields) {
            const val = body.querySelector(`[name="${f.name}"]`).value.trim();
            data[f.name] = val || null;
          }

          try {
            if (state.tab === "composers") {
              if (isEdit) {
                await api.catalog.updateComposer(existing.id, data);
              } else {
                await api.catalog.createComposer(data);
              }
            } else {
              if (isEdit) {
                await api.entities.update(state.tab, existing.id, data);
              } else {
                await api.entities.create(state.tab, data);
              }
            }
            closeModal();
            showToast(isEdit ? "Cadastro atualizado!" : "Cadastro criado!", "success");
            appState.refreshSidebarStats?.();
            await fetchItems();
          } catch (err) {
            errEl.textContent = err.message;
            errEl.classList.remove("hidden");
            submitBtn.disabled = false;
          }
        });
      },
    });
  }

  async function openWorkModal(existing = null) {
    const isEdit = existing !== null;
    let composers = [];
    try {
      composers = await api.catalog.listComposers({ limit: 500 });
    } catch (err) {
      showToast(err.message, "error");
      return;
    }

    openModal({
      title: isEdit ? "Editar obra" : "Nova obra manual",
      bodyHtml: `
        <form id="cat-work-form" class="stack-md">
          <label class="field">
            <span>Filtrar compositor</span>
            <input type="search" id="cw-comp-filter" placeholder="Digite o nome do compositor…">
          </label>
          <label class="field">
            <span>Compositor *</span>
            <select id="cw-comp-select" required></select>
          </label>
          <label class="field">
            <span>Título *</span>
            <input type="text" id="cw-title" required value="${escapeHtml(existing?.title || "")}">
          </label>
          <label class="field">
            <span>Subtítulo / Apelido</span>
            <input type="text" id="cw-subtitle" value="${escapeHtml(existing?.subtitle || "")}">
          </label>
          <div class="form-two-col">
            <label class="field">
              <span>Gênero</span>
              <select id="cw-genre">
                <option value="">Não informado</option>
                ${GENRE_OPTIONS.map(
                  (g) =>
                    `<option value="${g}" ${existing?.genre === g ? "selected" : ""}>${escapeHtml(
                      translateGenre(g)
                    )}</option>`
                ).join("")}
              </select>
            </label>
            <label class="field">
              <span>Catálogo</span>
              <input type="text" id="cw-cat" value="${escapeHtml(existing?.catalogue_number || "")}">
            </label>
          </div>
          <div class="form-two-col">
            <label class="field">
              <span>Ano de composição</span>
              <input type="number" id="cw-year" min="1000" max="2100" value="${escapeHtml(
                existing?.composition_year || ""
              )}">
            </label>
            <label class="field">
              <span>Termos extras de busca</span>
              <input type="text" id="cw-terms" value="${escapeHtml(existing?.search_terms || "")}">
            </label>
          </div>
          <p id="cw-error" class="form-error hidden"></p>
          <div class="row-wrap" style="justify-content:flex-end;">
            <button type="button" class="btn" id="cw-cancel">Cancelar</button>
            <button type="submit" class="btn btn-primary" id="cw-submit">Salvar</button>
          </div>
        </form>
      `,
      onMount: (body) => {
        const compFilter = body.querySelector("#cw-comp-filter");
        const compSelect = body.querySelector("#cw-comp-select");

        function fillComposers(term = "") {
          const norm = term.trim().toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");
          const list = norm
            ? composers.filter((c) => {
                const hay = `${c.name} ${c.complete_name}`.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");
                return hay.includes(norm);
              })
            : composers;
          const currentVal = compSelect.value || (existing ? String(existing.composer_id) : "");
          compSelect.innerHTML = list
            .map((c) => `<option value="${c.id}">${escapeHtml(c.complete_name)} (${escapeHtml(c.name)})</option>`)
            .join("");
          if (currentVal && [...compSelect.options].some((o) => o.value === currentVal)) {
            compSelect.value = currentVal;
          }
        }
        fillComposers();
        compFilter.addEventListener("input", () => fillComposers(compFilter.value));

        body.querySelector("#cw-cancel")?.addEventListener("click", closeModal);
        body.querySelector("#cat-work-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const errEl = body.querySelector("#cw-error");
          const submitBtn = body.querySelector("#cw-submit");
          errEl.classList.add("hidden");
          submitBtn.disabled = true;

          const yearVal = body.querySelector("#cw-year").value.trim();
          const payload = {
            composer_id: Number(compSelect.value),
            title: body.querySelector("#cw-title").value.trim(),
            subtitle: body.querySelector("#cw-subtitle").value.trim() || null,
            genre: body.querySelector("#cw-genre").value || null,
            catalogue_number: body.querySelector("#cw-cat").value.trim() || null,
            composition_year: yearVal ? Number(yearVal) : null,
            search_terms: body.querySelector("#cw-terms").value.trim() || null,
          };

          try {
            if (isEdit) {
              await api.catalog.updateWork(existing.id, payload);
            } else {
              await api.catalog.createWork(payload);
            }
            closeModal();
            showToast(isEdit ? "Obra atualizada!" : "Obra cadastrada!", "success");
            appState.refreshSidebarStats?.();
            await fetchItems();
          } catch (err) {
            errEl.textContent = err.message;
            errEl.classList.remove("hidden");
            submitBtn.disabled = false;
          }
        });
      },
    });
  }

  container.querySelectorAll("#cat-tabs .pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      state.tab = pill.dataset.tab;
      container
        .querySelectorAll("#cat-tabs .pill")
        .forEach((p) => p.classList.toggle("active", p === pill));
      updateToolbar();
      fetchItems();
    });
  });

  searchInput.addEventListener(
    "input",
    debounce(() => {
      state.q = searchInput.value.trim();
      fetchItems();
    }, 200)
  );

  manualCheck.addEventListener("change", () => {
    state.manualOnly = manualCheck.checked;
    fetchItems();
  });

  createBtn.addEventListener("click", () => openItemModal(null));

  updateToolbar();
  await fetchItems();
}
