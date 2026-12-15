/**
 * Every page is a React Server Component, so a fresh `OdysseySDK` per
 * request is enough — no client-side data-fetching library needed for a
 * read-only dashboard. This file is the only place that knows the base
 * URL; everything else imports `@odyssey/sdk` directly.
 *
 * The key is the *signed-in user's* (see `lib/session.ts`), never the web
 * server's own environment: a dashboard that forwarded one server-wide key
 * would show every product's conversations to anyone who can reach it.
 */
import { OdysseySDK } from "@odyssey/sdk";

export { OdysseyAPIError, OdysseyAPINotFoundError } from "@odyssey/sdk";

export function apiBaseUrl(): string {
  return process.env.ODYSSEY_API_BASE_URL ?? "http://127.0.0.1:8000";
}

export function apiClient(apiKey?: string | null): OdysseySDK {
  // "" rather than undefined: the SDK falls back to ODYSSEY_API_AUTH_KEY
  // from the environment when given no key, which is exactly the
  // server-wide key this dashboard must not use.
  return new OdysseySDK(apiBaseUrl(), apiKey ?? "");
}
