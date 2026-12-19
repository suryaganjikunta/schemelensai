"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { StateBanner } from "@/components/ui/StateBanner";
import { UI_COPY, withLang } from "@/lib/i18n";
import type { ApiEnvelope, Language, UserProfile } from "@/types/api";

export function AuthForm({
  mode,
  lang,
}: {
  mode: "login" | "register";
  lang: Language;
}) {
  const router = useRouter();
  const isRegister = mode === "register";
  const copy = UI_COPY[lang];

  const [identifier, setIdentifier] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorState, setErrorState] = useState<{ title: string; description: string } | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorState(null);
    setSuccessMsg(null);
    setSubmitting(true);

    try {
      if (isRegister) {
        const res = await fetch("/api/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          cache: "no-store",
          body: JSON.stringify({
            username: username.trim(),
            email: email.trim(),
            password,
            full_name: fullName.trim() || null,
          }),
        });
        const body = (await res.json()) as Partial<ApiEnvelope<UserProfile>>;
        if (res.ok && body.success === true) {
          setSuccessMsg(
            lang === "te"
              ? "ఖాతా సృష్టించబడింది! దయచేసి మీ వివరాలతో సైన్ ఇన్ చేయండి."
              : lang === "hi"
                ? "नागरिक खाता बन गया! कृपया अब साइन इन करें।"
                : "Citizen account created cleanly. Redirecting to Sign In...",
          );
          window.setTimeout(() => {
            router.push(withLang("/login", lang));
          }, 800);
          return;
        }
        const detailMsg =
          body.success === false && body.error?.details
            ? body.error.details.map((d) => d.msg).join(" ")
            : "";
        setErrorState({
          title:
            res.status === 409
              ? "Account already exists"
              : res.status === 429
                ? "Too many attempts"
                : "Registration could not be completed",
          description:
            detailMsg ||
            (body.success === false ? body.error?.message : undefined) ||
            `HTTP ${res.status}`,
        });
        return;
      }

      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          identifier: identifier.trim(),
          password,
        }),
      });
      const body = (await res.json()) as Partial<ApiEnvelope<{ user: UserProfile }>>;
      if (res.ok && body.success === true && body.data?.user) {
        window.dispatchEvent(new CustomEvent("schemeproof-auth-changed"));
        const target = body.data.user.role === "ADMIN" ? withLang("/admin", lang) : withLang("/schemes", lang);
        router.push(target);
        router.refresh();
        return;
      }

      setErrorState({
        title:
          res.status === 429
            ? "Too many login attempts"
            : res.status === 401
              ? "Sign in failed"
              : "Unable to sign in",
        description:
          (body.success === false ? body.error?.message : undefined) ||
          "Please verify your credentials and try again.",
      });
    } catch {
      setErrorState({
        title: "Network error",
        description: "Unable to reach the authentication service. Please retry.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="mx-auto max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-8">
      <h1 className="text-2xl font-bold text-[#0f2744]">
        {isRegister ? copy.registerTitle : copy.loginTitle}
      </h1>
      <p className="mt-1.5 text-sm text-slate-600">
        {isRegister ? copy.registerSubtitle : copy.loginSubtitle}
      </p>

      <form onSubmit={handleSubmit} aria-busy={submitting} className="mt-6 space-y-4">
        {isRegister ? (
          <>
            <div>
              <label htmlFor="reg-username" className="block text-sm font-semibold text-[#0f2744]">
                {copy.usernameLabel} *
              </label>
              <input
                id="reg-username"
                type="text"
                required
                minLength={3}
                maxLength={32}
                pattern="[a-zA-Z0-9_.\-]{3,32}"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. ravi_kumar"
                className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>

            <div>
              <label htmlFor="reg-email" className="block text-sm font-semibold text-[#0f2744]">
                {copy.emailLabel} *
              </label>
              <input
                id="reg-email"
                type="email"
                required
                maxLength={255}
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="ravi@example.com"
                className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>

            <div>
              <label htmlFor="reg-fullname" className="block text-sm font-semibold text-[#0f2744]">
                {copy.fullNameLabel}
              </label>
              <input
                id="reg-fullname"
                type="text"
                maxLength={120}
                autoComplete="name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder={copy.fullNameLabel}
                className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
          </>
        ) : (
          <div>
            <label htmlFor="login-identifier" className="block text-sm font-semibold text-[#0f2744]">
              {copy.identifierLabel} *
            </label>
            <input
              id="login-identifier"
              type="text"
              required
              minLength={3}
              maxLength={255}
              autoComplete="username"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              placeholder={copy.identifierLabel}
              className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            />
          </div>
        )}

        <div>
          <label htmlFor="auth-password" className="block text-sm font-semibold text-[#0f2744]">
            {copy.passwordLabel} *
          </label>
          <input
            id="auth-password"
            type="password"
            required
            minLength={isRegister ? 10 : 1}
            maxLength={128}
            autoComplete={isRegister ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={copy.passwordLabel}
            className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
          {isRegister ? <p className="mt-1 text-xs text-slate-500">{copy.passwordHint}</p> : null}
        </div>

        {errorState ? (
          <StateBanner tone="error" title={errorState.title} description={errorState.description} />
        ) : null}
        {successMsg ? (
          <StateBanner tone="info" title={copy.navLogin} description={successMsg} />
        ) : null}

        <button
          type="submit"
          disabled={submitting}
          className="min-h-[44px] w-full rounded-md bg-[#1d4ed8] px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {submitting
            ? "..."
            : isRegister
              ? copy.registerBtn
              : copy.signInBtn}
        </button>
      </form>

      <div className="mt-5 border-t border-slate-100 pt-4 text-center text-xs text-slate-600">
        {isRegister ? (
          <>
            {copy.signingInPrompt}{" "}
            <Link href={withLang("/login", lang)} className="font-semibold text-[#1d4ed8] hover:underline">
              {copy.navLogin}
            </Link>
          </>
        ) : (
          <>
            {copy.createAccountPrompt}{" "}
            <Link
              href={withLang("/register", lang)}
              className="font-semibold text-[#1d4ed8] hover:underline"
            >
              {copy.navRegister}
            </Link>
          </>
        )}
      </div>
    </section>
  );
}
