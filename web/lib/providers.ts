import type { ProviderId } from "./types";

export type CanonProvider = Exclude<ProviderId, "claude">;
export interface ProviderMeta { id: CanonProvider; label: string; note: string; auth: "key" | "cli" | "local" | "none"; modelField?: "claude_model" | "openai_model" | "gemini_model" | "ollama_model"; keyFlag?: string; testPath?: string }

export const PROVIDERS: ProviderMeta[] = [
  { id: "basic", label: "Basic (no AI)", note: "Instant, rule-based picks. No setup.", auth: "none" },
  { id: "ollama", label: "Local (Ollama)", note: "Runs on this Mac. Free, private.", auth: "local", modelField: "ollama_model" },
  { id: "claude_code", label: "Claude (your Claude plan)", note: "Uses your Claude plan via the Claude Code login. Counts toward plan limits. No API key.", auth: "cli" },
  { id: "claude_api", label: "Claude API", note: "Paid API key from Anthropic.", auth: "key", modelField: "claude_model", keyFlag: "anthropic_key_set", testPath: "claude" },
  { id: "openai", label: "ChatGPT / OpenAI API", note: "Paid API key. A ChatGPT Plus plan does not include API access.", auth: "key", modelField: "openai_model", keyFlag: "openai_key_set", testPath: "openai" },
  { id: "gemini", label: "Google Gemini API", note: "Free tier available with a key from Google AI Studio.", auth: "key", modelField: "gemini_model", keyFlag: "gemini_key_set", testPath: "gemini" },
];

export const canon = (p: ProviderId): CanonProvider => (p === "claude" ? "claude_api" : p);
export const providerMeta = (p: ProviderId) => PROVIDERS.find((x) => x.id === canon(p))!;
