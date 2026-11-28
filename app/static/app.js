let catalogItems = [];
let cart = [];
let scatterChart = null;
let topLiftChart = null;
let dashboardLoaded = false;
let activeAcIndex = -1;

const els = {
  headerBadges: document.getElementById("headerBadges"),
  itemInput: document.getElementById("itemInput"),
  addItemBtn: document.getElementById("addItemBtn"),
  autocompleteList: document.getElementById("autocompleteList"),
  cartItems: document.getElementById("cartItems"),
  cartCount: document.getElementById("cartCount"),
  clearCartBtn: document.getElementById("clearCartBtn"),
  topNSelect: document.getElementById("topNSelect"),
  recommendBtn: document.getElementById("recommendBtn"),
  recStatusBadge: document.getElementById("recStatusBadge"),
  recSubtitle: document.getElementById("recSubtitle"),
  recommendationsList: document.getElementById("recommendationsList"),
  filterItem: document.getElementById("filterItem"),
  filterLift: document.getElementById("filterLift"),
  filterLiftVal: document.getElementById("filterLiftVal"),
  filterConf: document.getElementById("filterConf"),
  filterConfVal: document.getElementById("filterConfVal"),
  filterSort: document.getElementById("filterSort"),
  filterLimit: document.getElementById("filterLimit"),
  rulesTableBody: document.getElementById("rulesTableBody"),
  tableCount: document.getElementById("tableCount"),
};

function fmtPct(v) {
  return `${(v * 100).toFixed(2)}%`;
}

function fmtNum(v, digits = 2) {
  return v == null ? "∞" : Number(v).toFixed(digits);
}

// Alternância de abas
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.remove("active");
      b.setAttribute("aria-selected", "false");
    });
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));

    btn.classList.add("active");
    btn.setAttribute("aria-selected", "true");
    const target = btn.dataset.tab;
    document.getElementById(`tab-${target}`).classList.add("active");

    if (target === "dashboard" && !dashboardLoaded) {
      dashboardLoaded = true;
      loadDashboardRules();
    }
  });
});

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function fetchJsonWithRetry(url, options = {}, retries = 4) {
  let lastError;
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(url, options);
      if (!res.ok) {
        if ((res.status >= 500 || res.status === 429) && attempt < retries) {
          await sleep(1000 * (attempt + 1));
          continue;
        }
        throw new Error(`HTTP ${res.status} em ${url}`);
      }
      return await res.json();
    } catch (err) {
      lastError = err;
      if (attempt < retries) {
        await sleep(1000 * (attempt + 1));
      }
    }
  }
  throw lastError;
}

async function bootstrap() {
  try {
    const health = await fetchJsonWithRetry("/health");
    els.headerBadges.textContent =
      `${health.rules_loaded} regras · ${health.items_loaded.toLocaleString("pt-BR")} itens`;

    cart = ["GREEN REGENCY TEACUP AND SAUCER"];
    renderCart();

    const [, itemsData] = await Promise.all([
      fetchRecommendations(),
      fetchJsonWithRetry("/api/items?limit=3000"),
    ]);
    catalogItems = itemsData.details || [];

    if (
      window.location.hash === "#dashboard" ||
      new URLSearchParams(window.location.search).get("tab") === "dashboard"
    ) {
      document.querySelector('.tab-btn[data-tab="dashboard"]').click();
    }
  } catch (err) {
    console.error("Erro ao inicializar aplicação:", err);
    els.headerBadges.textContent = "Falha ao conectar · recarregue";
  }
}

function renderAutocomplete(query) {
  const q = query.trim().toUpperCase();
  activeAcIndex = -1;
  if (!q) {
    els.autocompleteList.classList.add("hidden");
    return;
  }

  const matches = catalogItems.filter((it) => it.name.includes(q)).slice(0, 15);
  if (matches.length === 0) {
    els.autocompleteList.classList.add("hidden");
    return;
  }

  els.autocompleteList.innerHTML = matches
    .map(
      (it) => `
      <li data-name="${it.name.replace(/"/g, "&quot;")}">
        <span>${it.name}</span>
        <span class="ac-meta">${it.in_rules ? "com regra" : "popular"} · ${it.count}</span>
      </li>`
    )
    .join("");
  els.autocompleteList.classList.remove("hidden");
}

function updateAcHighlight(items) {
  items.forEach((li, i) => li.classList.toggle("is-active", i === activeAcIndex));
  if (activeAcIndex >= 0 && items[activeAcIndex]) {
    items[activeAcIndex].scrollIntoView({ block: "nearest" });
  }
}

els.itemInput.addEventListener("input", (e) => renderAutocomplete(e.target.value));
els.itemInput.addEventListener("keydown", (e) => {
  const listItems = els.autocompleteList.querySelectorAll("li");
  const isOpen = !els.autocompleteList.classList.contains("hidden") && listItems.length > 0;

  if (e.key === "ArrowDown" && isOpen) {
    e.preventDefault();
    activeAcIndex = (activeAcIndex + 1) % listItems.length;
    updateAcHighlight(listItems);
  } else if (e.key === "ArrowUp" && isOpen) {
    e.preventDefault();
    activeAcIndex = (activeAcIndex - 1 + listItems.length) % listItems.length;
    updateAcHighlight(listItems);
  } else if (e.key === "Escape") {
    els.autocompleteList.classList.add("hidden");
  } else if (e.key === "Enter") {
    e.preventDefault();
    if (isOpen && activeAcIndex >= 0 && listItems[activeAcIndex]) {
      addToCart(listItems[activeAcIndex].dataset.name);
      els.itemInput.value = "";
      els.autocompleteList.classList.add("hidden");
    } else {
      addItemFromInput();
    }
  }
});

els.autocompleteList.addEventListener("click", (e) => {
  const li = e.target.closest("li");
  if (!li) return;
  addToCart(li.dataset.name);
  els.itemInput.value = "";
  els.autocompleteList.classList.add("hidden");
});

document.addEventListener("click", (e) => {
  if (!e.target.closest(".autocomplete-wrap")) {
    els.autocompleteList.classList.add("hidden");
  }
});

els.addItemBtn.addEventListener("click", addItemFromInput);

function addItemFromInput() {
  const val = els.itemInput.value.trim().toUpperCase();
  if (!val) return;
  addToCart(val);
  els.itemInput.value = "";
  els.autocompleteList.classList.add("hidden");
}

function addToCart(name) {
  if (!cart.includes(name)) {
    cart.push(name);
    renderCart();
    fetchRecommendations();
  }
}

function removeFromCart(name) {
  cart = cart.filter((item) => item !== name);
  renderCart();
  fetchRecommendations();
}

function renderCart() {
  els.cartCount.textContent = cart.length;
  if (cart.length === 0) {
    els.cartItems.innerHTML = '<span class="muted">Nenhum item no carrinho.</span>';
    return;
  }
  els.cartItems.innerHTML = cart
    .map(
      (item) => `
      <span class="pill">
        <span>${item}</span>
        <button type="button" title="Remover" data-remove="${item.replace(/"/g, "&quot;")}">×</button>
      </span>`
    )
    .join("");
}

els.cartItems.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-remove]");
  if (!btn) return;
  removeFromCart(btn.dataset.remove);
});

els.clearCartBtn.addEventListener("click", () => {
  cart = [];
  renderCart();
  fetchRecommendations();
});

document.querySelectorAll("[data-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    cart = JSON.parse(btn.dataset.preset);
    renderCart();
    fetchRecommendations();
  });
});

els.recommendBtn.addEventListener("click", fetchRecommendations);
els.topNSelect.addEventListener("change", fetchRecommendations);

async function fetchRecommendations() {
  const topN = Number(els.topNSelect.value || 5);
  try {
    const data = await fetchJsonWithRetry("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: cart, top_n: topN }),
    });
    renderRecommendations(data);
  } catch (err) {
    console.error("Erro ao gerar recomendações:", err);
    els.recSubtitle.textContent = "Não foi possível obter recomendações do servidor. Tente novamente.";
  }
}

function renderRecommendations(data) {
  els.recStatusBadge.classList.remove("hidden", "is-fallback");
  if (data.used_fallback) {
    els.recStatusBadge.classList.add("is-fallback");
    els.recStatusBadge.textContent = "Fallback por popularidade";
    els.recSubtitle.textContent =
      "Nenhuma regra ativada para este carrinho; exibindo itens mais frequentes.";
  } else {
    els.recStatusBadge.textContent = `${data.matched_rules_count} por regra`;
    els.recSubtitle.textContent = "Ranqueadas pelo maior score (confiança × lift).";
  }

  els.recommendationsList.innerHTML = data.recommendations
    .map((rec, idx) => {
      const isRule = rec.source === "rule" && rec.rule;
      const rank = String(idx + 1).padStart(2, "0");
      const originLabel = isRule
        ? `<span class="rec-origin">Regra FP-Growth</span>`
        : `<span class="rec-origin is-fallback">Popularidade</span>`;

      const details = isRule
        ? `
          <div class="rec-rule">
            {${rec.rule.antecedents.join(", ")}} → {${rec.rule.consequents.join(", ")}}
          </div>
          <div class="rec-metrics">
            <span>Suporte <strong>${fmtPct(rec.rule.support)}</strong></span>
            <span>Confiança <strong>${fmtPct(rec.rule.confidence)}</strong></span>
            <span>Lift <strong>${fmtNum(rec.rule.lift)}</strong></span>
            <span>Score <strong>${fmtNum(rec.score)}</strong></span>
          </div>`
        : `
          <div class="rec-rule">Sugerido pela frequência global no varejo do Reino Unido.</div>
          <div class="rec-metrics">
            <span>Ocorrências <strong>${rec.popularity.count}</strong></span>
            <span>Suporte <strong>${fmtPct(rec.popularity.support)}</strong></span>
          </div>`;

      return `
        <div class="rec-row">
          <div class="rec-main">
            <div class="rec-title-line">
              <span class="rec-rank">${rank}</span>
              <span class="rec-name">${rec.item}</span>
              ${originLabel}
            </div>
            ${details}
          </div>
          <button type="button" class="btn-add-rec" data-add-rec="${rec.item.replace(/"/g, "&quot;")}">
            + Carrinho
          </button>
        </div>`;
    })
    .join("");
}

els.recommendationsList.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-add-rec]");
  if (!btn) return;
  addToCart(btn.dataset.addRec);
});

// Dashboard de Regras
let filterTimer = null;
function scheduleDashboardReload() {
  clearTimeout(filterTimer);
  filterTimer = setTimeout(loadDashboardRules, 180);
}

els.filterLift.addEventListener("input", () => {
  els.filterLiftVal.textContent = Number(els.filterLift.value).toFixed(1);
  scheduleDashboardReload();
});

els.filterConf.addEventListener("input", () => {
  els.filterConfVal.textContent = `${Math.round(Number(els.filterConf.value) * 100)}%`;
  scheduleDashboardReload();
});

els.filterItem.addEventListener("input", scheduleDashboardReload);
els.filterSort.addEventListener("change", loadDashboardRules);
els.filterLimit.addEventListener("change", loadDashboardRules);

async function loadDashboardRules() {
  const params = new URLSearchParams({
    item: els.filterItem.value.trim(),
    min_lift: els.filterLift.value,
    min_conf: els.filterConf.value,
    sort: els.filterSort.value,
    limit: els.filterLimit.value,
  });

  try {
    const data = await fetchJsonWithRetry(`/api/rules?${params.toString()}`);

    document.getElementById("kpiRules").textContent = data.total_rules;
    document.getElementById("kpiBaskets").textContent =
      data.metrics_summary.n_baskets?.toLocaleString("pt-BR") ?? "-";
    document.getElementById("kpiMinSup").textContent =
      data.metrics_summary.min_support != null
        ? fmtPct(data.metrics_summary.min_support)
        : "-";
    document.getElementById("kpiMinConf").textContent =
      data.metrics_summary.min_confidence != null
        ? fmtPct(data.metrics_summary.min_confidence)
        : "-";

    els.tableCount.textContent = `${data.returned_count} regra(s)`;
    renderRulesTable(data.rules);
    renderCharts(data.rules);
  } catch (err) {
    console.error("Erro ao carregar regras do dashboard:", err);
    els.tableCount.textContent = "Erro ao carregar regras";
  }
}

function renderRulesTable(rules) {
  if (rules.length === 0) {
    els.rulesTableBody.innerHTML =
      '<tr><td colspan="7" class="muted">Nenhuma regra encontrada para os filtros selecionados.</td></tr>';
    return;
  }
  els.rulesTableBody.innerHTML = rules
    .map(
      (r) => `
      <tr>
        <td>${r.antecedents.join(" + ")}</td>
        <td>${r.consequents.join(" + ")}</td>
        <td class="num">${fmtPct(r.support)}</td>
        <td class="num">${fmtPct(r.confidence)}</td>
        <td class="num"><strong>${fmtNum(r.lift)}</strong></td>
        <td class="num">${fmtNum(r.leverage, 4)}</td>
        <td class="num">${fmtNum(r.conviction)}</td>
      </tr>`
    )
    .join("");
}

function liftColor(lift) {
  if (lift >= 20) return "rgba(190, 18, 60, 0.78)";
  if (lift >= 10) return "rgba(180, 83, 9, 0.75)";
  if (lift >= 5) return "rgba(15, 118, 110, 0.72)";
  return "rgba(63, 63, 70, 0.50)";
}

function renderCharts(rules) {
  if (typeof Chart === "undefined") {
    return;
  }
  const scatterPoints = rules.map((r) => ({
    x: +(r.support * 100).toFixed(2),
    y: +(r.confidence * 100).toFixed(2),
    lift: r.lift,
    label: `${r.antecedents.join(" + ")} → ${r.consequents.join(" + ")}`,
  }));

  if (scatterChart) scatterChart.destroy();
  scatterChart = new Chart(document.getElementById("scatterChart"), {
    type: "scatter",
    data: {
      datasets: [
        {
          label: "Regras",
          data: scatterPoints,
          backgroundColor: scatterPoints.map((p) => liftColor(p.lift)),
          pointRadius: 4,
          pointHoverRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#18181b",
          padding: 10,
          callbacks: {
            label: (ctx) => {
              const p = ctx.raw;
              return `${p.label} | Sup: ${p.x}% · Conf: ${p.y}% · Lift: ${p.lift.toFixed(2)}`;
            },
          },
        },
      },
      scales: {
        x: {
          title: { display: true, text: "Suporte (%)", color: "#71717a" },
          grid: { color: "#f4f4f5" },
          ticks: { color: "#71717a" },
        },
        y: {
          title: { display: true, text: "Confiança (%)", color: "#71717a" },
          grid: { color: "#f4f4f5" },
          ticks: { color: "#71717a" },
        },
      },
    },
  });

  const top10 = [...rules].sort((a, b) => b.lift - a.lift).slice(0, 10).reverse();
  const topLabels = top10.map((r) => {
    const txt = `${r.antecedents[0]} → ${r.consequents[0]}`;
    return txt.length > 34 ? `${txt.slice(0, 32)}…` : txt;
  });

  if (topLiftChart) topLiftChart.destroy();
  topLiftChart = new Chart(document.getElementById("topLiftChart"), {
    type: "bar",
    data: {
      labels: topLabels,
      datasets: [
        {
          label: "Lift",
          data: top10.map((r) => r.lift),
          backgroundColor: "#27272a",
          borderRadius: 3,
          barThickness: 14,
        },
      ],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#18181b",
          padding: 10,
          callbacks: {
            title: (items) => {
              const r = top10[items[0].dataIndex];
              return `${r.antecedents.join(" + ")} → ${r.consequents.join(" + ")}`;
            },
          },
        },
      },
      scales: {
        x: {
          title: { display: true, text: "Lift", color: "#71717a" },
          grid: { color: "#f4f4f5" },
          ticks: { color: "#71717a" },
        },
        y: {
          grid: { display: false },
          ticks: { color: "#3f3f46", font: { size: 11 } },
        },
      },
    },
  });
}

bootstrap();
