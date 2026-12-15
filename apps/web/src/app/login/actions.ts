"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { apiClient, OdysseyAPIError } from "@/lib/api";
import { SESSION_COOKIE } from "@/lib/session";

export type LoginState = { error: string | null };

// A week: long enough not to nag a reviewer, short enough that a key left
// in a shared browser does not outlive its holder's interest by much.
const MAX_AGE_SECONDS = 7 * 24 * 60 * 60;

/** Check the key against the API before keeping it, so a typo fails here
 * with a message rather than as a redirect loop. */
export async function login(_prev: LoginState, form: FormData): Promise<LoginState> {
  const key = String(form.get("key") ?? "").trim();
  if (!key) {
    return { error: "Paste an admin key or a product read key." };
  }
  try {
    await apiClient(key).auth.whoami();
  } catch (err) {
    if (err instanceof OdysseyAPIError && err.status === 401) {
      return { error: "That key was not accepted. It may be mistyped or revoked." };
    }
    return { error: `Could not reach the API: ${(err as Error).message}` };
  }
  (await cookies()).set(SESSION_COOKIE, key, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: MAX_AGE_SECONDS,
  });
  redirect("/");
}

export async function logout(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
  redirect("/login");
}
