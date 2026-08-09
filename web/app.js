const form = document.querySelector("#calc-form");
const fileInput = document.querySelector("#csv-files");
const fileSummary = document.querySelector("#file-summary");
const fileList = document.querySelector("#file-list");
const dropzone = document.querySelector("#dropzone");
const calculateButton = document.querySelector("#calculate");
const downloadReportButton = document.querySelector("#download-report");
const taxYearSelect = document.querySelector("#tax-year");
const statusEl = document.querySelector("#status");
const assetList = document.querySelector("#asset-list");
const assetTemplate = document.querySelector("#asset-row-template");
const FALLBACK_TAX_YEARS = [2021, 2022, 2023, 2024, 2025];

const summaryFields = {
  gains: document.querySelector("#total-gains"),
  losses: document.querySelector("#total-losses"),
  disposals: document.querySelector("#total-disposals"),
  proceeds: document.querySelector("#total-proceeds"),
  costs: document.querySelector("#total-costs"),
  fees: document.querySelector("#total-fees"),
};

let worker;
let currentFiles = [];
let currentResult;

function currentUkTaxYear(date = new Date()) {
  const year = date.getFullYear();
  const afterTaxYearStart = date.getMonth() > 3 || (date.getMonth() === 3 && date.getDate() >= 6);
  return afterTaxYearStart ? year : year - 1;
}

function setStatus(message, mode = "") {
  statusEl.textContent = message;
  statusEl.className = `status ${mode}`.trim();
}

function formatMoney(value) {
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency: "GBP",
  }).format(value);
}

function formatTaxYear(year) {
  return `${year}-${year + 1}`;
}

async function loadSupportedTaxYears() {
  try {
    const response = await fetch(new URL("fx_rates/manifest.json", window.location.href));
    if (!response.ok) {
      throw new Error("FX manifest unavailable");
    }

    const manifest = await response.json();
    const years = manifest.files
      .map((file) => Number(file.slice(0, 4)))
      .filter((year) => Number.isInteger(year));

    const supportedYears = [...new Set(years)].sort((a, b) => a - b);
    return supportedYears.length > 0 ? supportedYears : FALLBACK_TAX_YEARS;
  } catch {
    return FALLBACK_TAX_YEARS;
  }
}

async function populateTaxYears() {
  const supportedTaxYears = await loadSupportedTaxYears();
  const current = currentUkTaxYear();
  const lastSupportedYear = supportedTaxYears[supportedTaxYears.length - 1];
  const defaultYear = Math.min(current, lastSupportedYear);

  taxYearSelect.replaceChildren();

  supportedTaxYears.forEach((year) => {
    const option = document.createElement("option");
    option.value = year;
    option.textContent = formatTaxYear(year);
    option.selected = year === defaultYear;
    taxYearSelect.append(option);
  });
}

function updateFileSummary(files) {
  currentFiles = Array.from(files || []);
  renderFileList();
}

function renderFileList() {
  calculateButton.disabled = currentFiles.length === 0;
  downloadReportButton.disabled = true;
  currentResult = undefined;
  fileSummary.textContent = currentFiles.length === 0
    ? "No files selected"
    : `${currentFiles.length} file${currentFiles.length === 1 ? "" : "s"} selected`;
  fileList.replaceChildren();

  currentFiles.forEach((file, index) => {
    const item = document.createElement("li");
    const name = document.createElement("span");
    const remove = document.createElement("button");
    name.className = "file-name";
    name.textContent = file.name;
    name.title = file.name;
    remove.className = "remove-file";
    remove.type = "button";
    remove.textContent = "x";
    remove.setAttribute("aria-label", `Remove ${file.name}`);
    remove.addEventListener("click", () => {
      currentFiles.splice(index, 1);
      fileInput.value = "";
      renderFileList();
    });
    item.append(name, remove);
    fileList.append(item);
  });
}

async function readFiles(files) {
  return Promise.all(files.map((file) => file.text()));
}

function getWorker() {
  if (!worker) {
    worker = new Worker("worker.js", { type: "classic" });
    worker.addEventListener("message", (event) => {
      const { type, result, error } = event.data;
      if (type === "ready") {
        setStatus("Ready");
      }
      if (type === "result") {
        renderResult(result);
        currentResult = result;
        setStatus("Complete");
        calculateButton.disabled = currentFiles.length === 0;
        downloadReportButton.disabled = false;
      }
      if (type === "error") {
        setStatus("Error", "error");
        currentResult = undefined;
        downloadReportButton.disabled = true;
        assetList.replaceChildren();
        const message = document.createElement("p");
        message.className = "empty";
        message.textContent = error;
        assetList.append(message);
        calculateButton.disabled = currentFiles.length === 0;
      }
    });
  }
  return worker;
}

function renderResult(result) {
  const summary = result.summary;
  summaryFields.gains.textContent = formatMoney(summary.total_gains);
  summaryFields.losses.textContent = formatMoney(summary.total_losses);
  summaryFields.disposals.textContent = summary.total_disposals.toString();
  summaryFields.proceeds.textContent = formatMoney(summary.total_disposal_proceeds);
  summaryFields.costs.textContent = formatMoney(summary.total_allowable_costs);
  summaryFields.fees.textContent = formatMoney(summary.total_fees);

  assetList.replaceChildren();
  if (result.assets.length === 0) {
    const message = document.createElement("p");
    message.className = "empty";
    message.textContent = "No matching assets for this selection.";
    assetList.append(message);
    return;
  }

  result.assets.forEach((asset) => {
    const row = assetTemplate.content.firstElementChild.cloneNode(true);
    const gainLoss = asset.gains + asset.losses;
    row.querySelector(".symbol").textContent = asset.symbol;
    row.querySelector(".asset-type").textContent = asset.asset_type;
    row.querySelector(".disposals").textContent = asset.disposals;
    row.querySelector(".gain-loss").textContent = formatMoney(gainLoss);
    row.querySelector(".gain-loss").classList.toggle("gain", gainLoss >= 0);
    row.querySelector(".gain-loss").classList.toggle("loss", gainLoss < 0);
    row.querySelector(".proceeds").textContent = formatMoney(asset.disposal_proceeds);
    row.querySelector(".costs").textContent = formatMoney(asset.allowable_costs);
    row.querySelector(".fees").textContent = formatMoney(asset.fees);
    row.querySelector(".match-log").textContent = asset.match_log;
    row.querySelector(".final-report").textContent = asset.final_report;
    assetList.append(row);
  });
}

function buildTxtReport(result) {
  const { summary, assets } = result;
  const lines = [
    `IBKR UK CGT calculation`,
    `Tax year: ${formatTaxYear(summary.tax_year)}`,
    "",
    `Total gains: ${formatMoney(summary.total_gains)}`,
    `Total losses: ${formatMoney(summary.total_losses)}`,
    `Number of disposals: ${summary.total_disposals}`,
    `Disposal proceeds: ${formatMoney(summary.total_disposal_proceeds)}`,
    `Allowable costs: ${formatMoney(summary.total_allowable_costs)}`,
    `Total fees: ${formatMoney(summary.total_fees)}`,
    "",
    `Uploaded files:`,
    ...currentFiles.map((file) => `- ${file.name}`),
    "",
  ];

  assets.forEach((asset) => {
    lines.push("=".repeat(80));
    lines.push(`${asset.asset_type}: ${asset.symbol}`);
    lines.push(`Disposals: ${asset.disposals}`);
    lines.push(`Disposal proceeds: ${formatMoney(asset.disposal_proceeds)}`);
    lines.push(`Allowable costs: ${formatMoney(asset.allowable_costs)}`);
    lines.push(`Gains: ${formatMoney(asset.gains)}`);
    lines.push(`Losses: ${formatMoney(asset.losses)}`);
    lines.push(`Fees: ${formatMoney(asset.fees)}`);
    lines.push("");
    lines.push("Initial report");
    lines.push(asset.initial_report);
    lines.push("");

    if (asset.match_log) {
      lines.push("Matches");
      lines.push(asset.match_log);
      lines.push("");
    }

    lines.push("Final report");
    lines.push(asset.final_report);
    lines.push("");
  });

  return `${lines.join("\n").trim()}\n`;
}

function downloadTxtReport() {
  if (!currentResult) {
    return;
  }

  const blob = new Blob([buildTxtReport(currentResult)], { type: "text/plain;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `ibkr-cgt-${formatTaxYear(currentResult.summary.tax_year)}.txt`;
  link.click();
  URL.revokeObjectURL(link.href);
}

fileInput.addEventListener("change", () => updateFileSummary(fileInput.files));

dropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropzone.classList.add("dragging");
});

dropzone.addEventListener("dragleave", () => {
  dropzone.classList.remove("dragging");
});

dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropzone.classList.remove("dragging");
  updateFileSummary(event.dataTransfer.files);
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (currentFiles.length === 0) {
    return;
  }

  calculateButton.disabled = true;
  setStatus("Loading", "busy");

  const filter = new FormData(form).get("asset-filter");
  const payload = {
    csv_texts: await readFiles(currentFiles),
    tax_year: Number(taxYearSelect.value),
    options_only: filter === "options",
    shares_only: filter === "shares",
  };

  getWorker().postMessage({ type: "calculate", payload });
});

downloadReportButton.addEventListener("click", downloadTxtReport);

populateTaxYears();
updateFileSummary([]);
