/**
 * The signed-in key, kept in an httpOnly cookie so page scripts can never
 * read it, and sent by the server on each API call. There is no session
 * store: the cookie *is* the session, and the API re-checks the key on
 * every request, so revoking it there signs the user out here too.
 */
import { cookies } from "next/headers";
import type { OdysseySDK, WhoAmIOut } from "@odyssey/sdk";
import { apiClient, OdysseyAPIError } from "@/lib/api";

export const SESSION_COOKIE = "odyssey_key";

export async function sessionKey(): Promise<string | null> {
  return (await cookies()).get(SESSION_COOKIE)?.value ?? null;
}

export async function sessionClient(): Promise<OdysseySDK> {
  return apiClient(await sessionKey());
}

export type Session =
  | { state: "ok"; who: WhoAmIOut }
  | { state: "signed_out" }
  | { state: "unreachable"; message: string };

/** Who the cookie's key is, or why there is no one. */
export async function currentSession(): Promise<Session> {
  try {
    const who = await (await sessionClient()).auth.whoami();
    return { state: "ok", who };
  } catch (err) {
    if (err instanceof OdysseyAPIError && err.status === 401) {
      return { state: "signed_out" };
    }
    return { state: "unreachable", message: (err as Error).message };
  }
}
