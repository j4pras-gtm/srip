/**
 * OpenAI-compatible LLM adapter for deal-processor.mjs.
 *
 * deal-processor.mjs only ever calls:
 *   new LlmClient({ timeoutMs, maxRetries })
 *   llm.chat({ model, messages, max_completion_tokens, reasoning, response_format })
 *     -> { choices: [{ message: { content: "<json string>" } }] }
 *
 * That is the OpenAI Chat Completions shape, so any compatible endpoint can
 * back the processor. This module maps the call onto POST /chat/completions.
 *
 * Configuration (env or constructor):
 *   SITERIP_LLM_BASE   base URL, e.g. https://api.longcat.chat/openai/v1
 *   SITERIP_LLM_KEY    API key
 *   SITERIP_LLM_MODEL  default model id
 *
 * Falls back to DEEPINFRA_API_KEY / HERMES_PROVIDER_CUSTOM_*_API_KEY so an
 * existing Hermes install needs no new secrets.
 */

const DEFAULT_BASE = "https://api.longcat.chat/openai/v1";

function pickKey(explicit) {
  return explicit
    || process.env.SITERIP_LLM_KEY
    || process.env.HERMES_PROVIDER_CUSTOM_6CDFD271_API_KEY
    || process.env.DEEPINFRA_API_KEY
    || "";
}

export class LlmClient {
  constructor(opts = {}) {
    this.baseUrl = String(opts.baseUrl || process.env.SITERIP_LLM_BASE || DEFAULT_BASE).replace(/\/+$/, "");
    this.apiKey = pickKey(opts.apiKey);
    this.defaultModel = opts.model || process.env.SITERIP_LLM_MODEL || "gpt-4o-mini";
    this.timeoutMs = opts.timeoutMs || 300000;
    this.maxRetries = opts.maxRetries || 3;
  }

  async chat({ model, messages, max_completion_tokens, response_format } = {}) {
    if (!this.apiKey) throw new Error("No API key: set SITERIP_LLM_KEY (or DEEPINFRA_API_KEY).");
    const payload = {
      model: model || this.defaultModel,
      messages,
      max_tokens: max_completion_tokens || 4096,
    };

    // Structured output: prefer strict JSON schema, fall back to plain json_object.
    const js = response_format?.json_schema;
    let attempts = [];
    if (js) {
      attempts.push({ type: "json_schema", json_schema: { name: js.name, strict: true, schema: js.schema } });
      attempts.push({ type: "json_schema", json_schema: { name: js.name, strict: false, schema: js.schema } });
    }
    attempts.push({ type: "json_object" });

    let lastErr;
    for (const fmt of attempts) {
      payload.response_format = fmt;
      try {
        return await this._post(payload);
      } catch (e) {
        lastErr = e;
        if (!js) break;
      }
    }
    throw lastErr || new Error("LLM call failed");
  }

  async _post(payload) {
    let lastErr;
    for (let attempt = 0; attempt <= this.maxRetries; attempt += 1) {
      try {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), this.timeoutMs);
        const res = await fetch(`${this.baseUrl}/chat/completions`, {
          method: "POST",
          headers: { "content-type": "application/json", authorization: `Bearer ${this.apiKey}` },
          body: JSON.stringify(payload),
          signal: controller.signal,
        });
        clearTimeout(timer);
        const text = await res.text();
        if (!res.ok) throw new Error(`HTTP ${res.status}: ${text.slice(0, 300)}`);
        const json = JSON.parse(text);
        const content = json?.choices?.[0]?.message?.content;
        if (!content) throw new Error(`Empty completion: ${text.slice(0, 300)}`);
        return json;
      } catch (e) {
        lastErr = e;
        if (attempt < this.maxRetries) await new Promise((r) => setTimeout(r, 1500 * (attempt + 1)));
      }
    }
    throw lastErr;
  }
}

export default LlmClient;
