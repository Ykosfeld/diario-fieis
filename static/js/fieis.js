/**
 * View dedicada à Ordem dos FIEIS: acróstico iluminado fiel ao conceito visual.
 */

import { api } from "./api.js?v=5";

export async function renderFieisView(container) {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <h1 class="page-title">
          <span class="illuminated-word"><span class="illuminated-initial">O</span>rdem</span>
          <span>dos</span>
          <span class="brand-accent">FIEIS</span>
        </h1>
        <p>A origem do nome, do estilo iluminado e da sigla sagrada deste livro.</p>
      </div>
      <a href="#diary" class="btn">← Voltar ao livro</a>
    </div>

    <section class="card fieis-folio-card" aria-labelledby="fieis-folio-heading">
      <div class="fieis-folio-grid">
        <div>
          <h2 id="fieis-folio-heading" class="sr-only">Acróstico FIEIS</h2>
          <ol class="fieis-acrostic" aria-label="Significado do acrônimo FIEIS">
            <li class="fieis-acrostic-row">
              <span class="fieis-dropcap" aria-hidden="true">F</span>
              <span class="fieis-word">undação</span>
            </li>
            <li class="fieis-acrostic-row">
              <span class="fieis-dropcap" aria-hidden="true">I</span>
              <span class="fieis-word">nteressados por</span>
            </li>
            <li class="fieis-acrostic-row">
              <span class="fieis-dropcap" aria-hidden="true">E</span>
              <span class="fieis-word">ufônios</span>
            </li>
            <li class="fieis-acrostic-row">
              <span class="fieis-dropcap" aria-hidden="true">I</span>
            </li>
            <li class="fieis-acrostic-row">
              <span class="fieis-dropcap" aria-hidden="true">S</span>
              <span class="fieis-word">infônicas</span>
            </li>
          </ol>
        </div>

        <aside class="fieis-crest-col" aria-label="Brasão dos FIEIS">
          <img
            src="/static/img/eufonio.png"
            alt="Gravura clássica de um eufônio"
            class="eufonio-art fieis-crest-eufonio"
            width="148"
            height="221"
          >
          <div class="brand-wordmark fieis-crest-caption" aria-hidden="true">
            <span class="brand-line">Livro</span>
            <span class="brand-line brand-line-mid">dos</span>
            <span class="brand-line brand-line-fieis">FIEIS</span>
          </div>
          <div id="fieis-colophon" class="fieis-colophon">Carregando registros do tomo…</div>
        </aside>
      </div>
    </section>
  `;

  const colophonEl = container.querySelector("#fieis-colophon");
  try {
    const h = await api.health();
    if (colophonEl) {
      const concLabel = h.concerts_count === 1 ? "concerto inscrito" : "concertos inscritos";
      colophonEl.textContent = `${h.concerts_count} ${concLabel} · ${h.works_count.toLocaleString(
        "pt-BR"
      )} obras no catálogo · ${h.composers_count} compositores`;
    }
  } catch {
    if (colophonEl) {
      colophonEl.textContent = "Tomo pessoal de concertos sinfônicos e eufônicos";
    }
  }
}
