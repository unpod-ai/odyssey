import { redirect } from "next/navigation";
import { Sidebar } from "@/components/Sidebar";
import { currentSession } from "@/lib/session";

/** Every dashboard page sits behind the API's own check of the signed-in
 * key: no key, or a revoked one, goes to `/login`. An API with nothing
 * configured admits everyone, and the banner says so. */
export default async function DashboardLayout({ children }: LayoutProps<"/">) {
  const session = await currentSession();
  if (session.state === "signed_out") {
    redirect("/login");
  }
  const who = session.state === "ok" ? session.who : null;

  return (
    <div className="shell">
      <Sidebar who={who} />
      <main>
        {session.state === "unreachable" ? (
          <div className="banner banner-danger" role="alert">
            The API is unreachable: {session.message}
          </div>
        ) : null}
        {who?.mode === "open" ? (
          <div className="banner banner-warning" role="status">
            Auth is off: the API has no admin key and no read keys, so anyone who can reach it can read
            every conversation. Set <code>ODYSSEY_API_AUTH_KEY</code> before exposing it.
          </div>
        ) : null}
        {children}
      </main>
    </div>
  );
}
