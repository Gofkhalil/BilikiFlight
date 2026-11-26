import { ArrowRight } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { post, type User } from "./api";

export function Auth({ onDone }: { onDone: (u: User) => void }) {
  const nav = useNavigate(),
    path = useLocation().pathname.slice(1);
  const [email, setEmail] = useState(""),
    [name, setName] = useState(""),
    [password, setPassword] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [info, setInfo] = useState("");
  const title = (
    {
      login: "Bon retour.",
      register: "Votre espace voyage.",
      forgot: "Retrouver mon accès.",
      reset: "Nouveau mot de passe.",
    } as Record<string, string>
  )[path];
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (path === "forgot") {
        setInfo((await post("/auth/forgot", { email })).message);
        return;
      }
      if (path === "reset") {
        await post("/auth/reset", {
          token: new URLSearchParams(location.hash.slice(1)).get("token"),
          password,
        });
        nav("/login");
        return;
      }
      onDone(
        await post<User>(
          "/auth/" + path,
          path === "register"
            ? { email, password, full_name: name }
            : { email, password },
        ),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth-layout">
      <div className="auth-image">
        <span>Istanbul · Türkiye</span>
      </div>
      <form className="auth-fields" onSubmit={submit}>
        <small className="eyeline">BILIKIFLIGHT</small>
        <h1>{title}</h1>
        {path === "register" && (
          <label>
            Nom complet
            <input
              required
              minLength={2}
              value={name}
              onChange={(e) => setName(e.target.value)}
              autoComplete="name"
            />
          </label>
        )}
        {path !== "reset" && (
          <label>
            Adresse e-mail
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
            />
          </label>
        )}
        {path !== "forgot" && (
          <label>
            Mot de passe
            <input
              type="password"
              required
              minLength={path === "login" ? 1 : 10}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={
                path === "login" ? "current-password" : "new-password"
              }
            />
          </label>
        )}
        {error && (
          <p role="alert" className="error-inline">
            {error}
          </p>
        )}
        {info && <p role="status">{info}</p>}
        <button className="primary" disabled={busy}>
          {busy
            ? "Patientez…"
            : (
                {
                  login: "Me connecter",
                  register: "Créer mon compte",
                  forgot: "Envoyer le lien",
                  reset: "Enregistrer",
                } as Record<string, string>
              )[path]}
          <ArrowRight size={16} />
        </button>
        <div className="auth-links">
          {path !== "login" && <Link to="/login">Me connecter</Link>}
          {path === "login" && (
            <>
              <Link to="/register">Créer mon compte</Link>
              <Link to="/forgot">Mot de passe oublié ?</Link>
            </>
          )}
        </div>
      </form>
    </main>
  );
}
