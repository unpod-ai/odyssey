import { apiBaseUrl } from "@/lib/api";
import { sessionKey } from "@/lib/session";

/**
 * Downloads go through here so the browser never holds the API key: the
 * request carries only the httpOnly session cookie, and this handler adds
 * the key and streams the API's response straight back.
 */
export async function GET(request: Request): Promise<Response> {
  const key = await sessionKey();
  const query = new URL(request.url).search;
  const upstream = await fetch(`${apiBaseUrl()}/journeys/export${query}`, {
    headers: key ? { Authorization: `Bearer ${key}` } : {},
    cache: "no-store",
  });
  if (!upstream.ok || !upstream.body) {
    return new Response(await upstream.text(), { status: upstream.status });
  }
  const headers = new Headers();
  for (const name of ["content-type", "content-disposition", "x-odyssey-export-manifest"]) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(upstream.body, { status: 200, headers });
}
