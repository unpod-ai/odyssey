"use client";

import { useActionState } from "react";
import { login, type LoginState } from "./actions";

export function LoginForm() {
  const [state, action, pending] = useActionState<LoginState, FormData>(login, { error: null });
  return (
    <form action={action} className="login-form">
      <label htmlFor="key">Access key</label>
      <input
        id="key"
        name="key"
        type="password"
        autoComplete="current-password"
        placeholder="odr_… or the admin key"
        className="input"
        autoFocus
        required
      />
      {state.error ? (
        <p className="login-error" role="alert">
          {state.error}
        </p>
      ) : null}
      <button type="submit" className="btn btn-primary" disabled={pending}>
        {pending ? "Checking…" : "Sign in"}
      </button>
    </form>
  );
}
