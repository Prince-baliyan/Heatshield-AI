import { useEffect, useState, type FormEvent } from "react";
import { ApiError, register } from "../services/api";
import { useAuth } from "./AuthContext";
import { Button, Card } from "../components/ui";

function errorText(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return error instanceof Error
      ? error.message
      : "The request could not be completed.";
  }
  if (error.details && typeof error.details === "object") {
    const details = Object.values(error.details as Record<string, unknown>)
      .flatMap((value) => (Array.isArray(value) ? value : [value]))
      .filter((value): value is string => typeof value === "string");
    if (details.length > 0) return details.join(" ");
  }
  return error.message;
}

function destinationAfterLogin() {
  const next = new URLSearchParams(window.location.search).get("next");
  return next &&
    (next === "/app" || next.startsWith("/app/")) &&
    !next.startsWith("//")
    ? next
    : "/app";
}

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const { login, state } = useAuth();
  const isRegistration = mode === "register";
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (mode === "login" && state.status === "ready" && state.user) {
      window.location.replace("/app");
    }
  }, [mode, state]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      if (isRegistration) {
        await register(username.trim(), email.trim(), password, confirmPassword);
        setSuccess("Account created. Sign in with your new account to continue.");
        setPassword("");
        setConfirmPassword("");
      } else {
        await login(username.trim(), password);
        window.location.replace(destinationAfterLogin());
      }
    } catch (requestError) {
      setError(errorText(requestError));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main id="main-content" className="hs-auth-page">
      <a href="#auth-form" className="hs-skip-link">Skip to sign-in form</a>
      <div className="hs-auth-shell">
        <aside className="hs-auth-story">
          <a href="/" className="hs-brand" aria-label="HeatShield AI home">
            <span className="hs-brand-mark" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5">
                <path d="M12 3v10.2a4.3 4.3 0 1 0 3 4.1V3a3 3 0 0 0-6 0v9.2" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                <path d="M12 17V7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
              </svg>
            </span>
            <span className="font-display text-lg font-bold text-primary-text">HeatShield-AI</span>
          </a>
          <div className="mt-12 max-w-xl">
            <p className="hs-eyebrow">Urban climate intelligence</p>
            <h2 className="hs-display mt-3 text-3xl font-bold leading-tight text-primary-text sm:text-4xl">
              Clearer context for urban heat planning.
            </h2>
            <p className="mt-4 max-w-lg text-base leading-7 text-secondary-text">
              Explore an evidence-aware decision-support prototype built around configured locations, transparent data coverage, and reviewable assessment outputs.
            </p>
          </div>
          <AuthIllustration />
          <div className="mt-6 grid gap-3 sm:grid-cols-3">
            {["Location context", "Data provenance", "Human review"].map((item) => (
              <div key={item} className="rounded-xl border border-border-subtle bg-white/80 px-3 py-3 text-sm font-medium text-secondary-text">
                <span aria-hidden="true" className="mr-2 text-primary">✓</span>{item}
              </div>
            ))}
          </div>
          <p className="mt-5 text-xs leading-5 text-muted-text">
            Prototype only. Coverage is limited; assessments are provisional and are not official heat warnings.
          </p>
        </aside>

        <section id="auth-form" className="hs-auth-form-panel">
          <div className="w-full max-w-md">
            <p className="hs-eyebrow">{isRegistration ? "Create account" : "Welcome back"}</p>
            <h1 className="hs-display mt-3 text-3xl font-bold text-primary-text sm:text-4xl">
              {isRegistration ? "Create your account" : "Sign in"}
            </h1>
            <p className="mt-3 leading-6 text-secondary-text">
              {isRegistration
                ? "Set up an account to access the HeatShield workspace."
                : "Sign in with your username to continue to the HeatShield workspace."}
            </p>
            <Card className="mt-7 p-6 sm:p-8">
              <form onSubmit={handleSubmit} className="space-y-5">
            <label className="block text-sm font-medium text-slate-300">
              Username
              <input
                autoComplete="username"
                required
                maxLength={150}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                className="mt-2 min-h-11 w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-primary-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
              />
            </label>
            {isRegistration && (
              <label className="block text-sm font-medium text-slate-300">
                Email
                <input
                  type="email"
                  autoComplete="email"
                  required
                  maxLength={254}
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  className="mt-2 min-h-11 w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-primary-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
                />
              </label>
            )}
            <label className="block text-sm font-medium text-slate-300">
              Password
              <input
                type="password"
                autoComplete={isRegistration ? "new-password" : "current-password"}
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="mt-2 min-h-11 w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-primary-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
              />
            </label>
            {isRegistration && (
              <label className="block text-sm font-medium text-slate-300">
                Confirm password
                <input
                  type="password"
                  autoComplete="new-password"
                  required
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  className="mt-2 min-h-11 w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-primary-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
                />
              </label>
            )}
            {error && (
              <p role="alert" className="text-sm leading-6 text-red-200">
                {error}
              </p>
            )}
            {success && (
              <p role="status" className="text-sm leading-6 text-emerald-200">
                {success}
              </p>
            )}
            <Button type="submit" disabled={submitting} className="w-full">
              {submitting
                ? isRegistration
                  ? "Creating account…"
                  : "Signing in…"
                : isRegistration
                  ? "Create account"
                  : "Sign in"}
            </Button>
          </form>
          <p className="mt-6 text-sm text-secondary-text">
            {isRegistration ? "Already registered?" : "Need an account?"}{" "}
            <a
              href={isRegistration ? "/login" : "/register"}
              className="font-semibold text-primary hover:underline"
            >
              {isRegistration ? "Sign in" : "Create one"}
            </a>
          </p>
            </Card>
            <a href="/" className="mt-5 inline-flex min-h-10 items-center text-sm font-medium text-secondary-text hover:text-primary">
              ← Back to home
            </a>
          </div>
        </section>
      </div>
    </main>
  );
}

function AuthIllustration() {
  return (
    <div className="hs-auth-illustration mt-8" aria-label="Illustrative urban heat intelligence visual">
      <div className="hs-auth-illustration-caption">
        <span className="hs-auth-illustration-dot" />
        Conceptual visualization · not measured data
      </div>
      <svg viewBox="0 0 620 280" role="img" aria-labelledby="auth-illustration-title" className="h-auto w-full">
        <title id="auth-illustration-title">Illustrative city blocks with environmental data layers</title>
        <defs>
          <linearGradient id="auth-road" x1="0" x2="1">
            <stop offset="0" stopColor="#EAF6FF" />
            <stop offset="1" stopColor="#D8EEFF" />
          </linearGradient>
          <linearGradient id="auth-building" x1="0" x2="1" y1="0" y2="1">
            <stop offset="0" stopColor="#FFFFFF" />
            <stop offset="1" stopColor="#CDE8FC" />
          </linearGradient>
          <radialGradient id="auth-heat">
            <stop stopColor="#F4B740" stopOpacity=".35" />
            <stop offset="1" stopColor="#F4B740" stopOpacity="0" />
          </radialGradient>
        </defs>
        <rect x="26" y="24" width="568" height="226" rx="22" fill="#F7FBFF" />
        <ellipse cx="355" cy="152" rx="160" ry="98" fill="url(#auth-heat)" />
        <path d="M35 205 210 112l180 92 190-101" stroke="url(#auth-road)" strokeWidth="28" fill="none" />
        <path d="m75 232 158-85 112 57 143-75" stroke="#B8DDF8" strokeWidth="2" strokeDasharray="5 8" fill="none" />
        <g stroke="#A8CDE9" strokeWidth="1.5">
          <path d="M113 191v-72l42-22 42 22v72z" fill="url(#auth-building)" />
          <path d="M251 179V80l48-25 48 25v99z" fill="url(#auth-building)" />
          <path d="M404 173V98l39-20 39 20v75z" fill="url(#auth-building)" />
        </g>
        <g fill="#89C5F2">
          <path d="M126 126h10v12h-10zm20-10h10v12h-10zm20 10h10v12h-10zM264 91h11v13h-11zm22-12h11v13h-11zm22 12h11v13h-11zm-44 25h11v13h-11zm22-12h11v13h-11zm22 12h11v13h-11zM416 109h10v12h-10zm20-10h10v12h-10zm20 10h10v12h-10z" />
        </g>
        <g fill="none" stroke="#2998F4" strokeWidth="2">
          <path d="M86 63c18-14 40-14 58 0m-48 12c12-9 27-9 39 0" opacity=".8" />
          <path d="M477 51c18-14 40-14 58 0m-48 12c12-9 27-9 39 0" opacity=".65" />
        </g>
        <circle cx="356" cy="150" r="7" fill="#2998F4" stroke="#FFFFFF" strokeWidth="4" />
        <circle cx="356" cy="150" r="21" fill="none" stroke="#2998F4" strokeOpacity=".35" strokeWidth="2" />
      </svg>
    </div>
  );
}
