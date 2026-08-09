const PYODIDE_VERSION = "0.26.4";
const PYODIDE_BASE = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

let runtimePromise;
let fxTextsPromise;

async function fetchJson(path) {
  const response = await fetch(new URL(path, self.location.href));
  if (!response.ok) {
    throw new Error(`Could not load ${path}`);
  }
  return response.json();
}

async function fetchText(path) {
  const response = await fetch(new URL(path, self.location.href));
  if (!response.ok) {
    throw new Error(`Could not load ${path}`);
  }
  return response.text();
}

async function loadRuntime() {
  if (!runtimePromise) {
    runtimePromise = (async () => {
      importScripts(`${PYODIDE_BASE}pyodide.js`);
      const pyodide = await loadPyodide({ indexURL: PYODIDE_BASE });
      await pyodide.loadPackage(["micropip", "pandas"]);

      const manifest = await fetchJson("python/manifest.json");
      const wheelUrl = new URL(manifest.wheel, self.location.href).toString();
      const micropip = pyodide.pyimport("micropip");
      await micropip.install(wheelUrl);

      self.postMessage({ type: "ready" });
      return pyodide;
    })();
  }
  return runtimePromise;
}

async function loadFxTexts() {
  if (!fxTextsPromise) {
    fxTextsPromise = (async () => {
      const manifest = await fetchJson("fx_rates/manifest.json");
      return Promise.all(manifest.files.map((file) => fetchText(`fx_rates/${file}`)));
    })();
  }
  return fxTextsPromise;
}

async function calculate(payload) {
  const [pyodide, fxCsvTexts] = await Promise.all([loadRuntime(), loadFxTexts()]);
  const fullPayload = {
    ...payload,
    fx_csv_texts: fxCsvTexts,
  };

  pyodide.globals.set("payload_json", JSON.stringify(fullPayload));
  const resultJson = await pyodide.runPythonAsync(`
from ibkr_cgt.web_api import calculate_cgt_json
calculate_cgt_json(payload_json)
`);
  return JSON.parse(resultJson);
}

function cleanError(error) {
  const message = error.message || String(error);
  const lines = message.split("\n").map((line) => line.trim()).filter(Boolean);
  const lastLine = [...lines].reverse().find((line) => (
    line.startsWith("ValueError:")
    || line.startsWith("ParserError:")
    || line.startsWith("AssertionError:")
    || line.startsWith("KeyError:")
    || line.startsWith("ModuleNotFoundError:")
  ));

  if (!lastLine) {
    return message;
  }
  return lastLine.replace(/^(ValueError|ParserError|AssertionError):\s*/, "");
}

self.addEventListener("message", async (event) => {
  if (event.data.type !== "calculate") {
    return;
  }

  try {
    const result = await calculate(event.data.payload);
    self.postMessage({ type: "result", result });
  } catch (error) {
    self.postMessage({
      type: "error",
      error: cleanError(error),
    });
  }
});
