import { redirect } from "next/navigation";
import { LogoMark } from "@/components/Logo";
import { currentSession } from "@/lib/session";
import { LoginForm } from "./LoginForm";

export default async function LoginPage() {
  const session = await currentSession();
  // Already signed in, or an open API that needs no key: nothing to do here.
  if (session.state === "ok") {
    redirect("/");
  }
  return (
    <div className="login-shell">
      <div className="card login-card">
        <div className="login-brand">
          <LogoMark size={32} />
          <span>odyssey</span>
        </div>
        <h1>Sign in</h1>
        <p className="login-help">
          Use the admin key (<code>ODYSSEY_API_AUTH_KEY</code>) to see every product, or a product read key to see
          one. Create a read key with{" "}
          <code>odyssey api read-key create --product &lt;slug&gt; --name &lt;you&gt;</code>.
        </p>
        <LoginForm />
        {session.state === "unreachable" ? (
          <p className="login-error">The API is unreachable: {session.message}</p>
        ) : null}
      </div>
    </div>
  );
}
