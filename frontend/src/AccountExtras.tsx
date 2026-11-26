import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, post, put, type User } from "./api";
import { HostedStripe, SavedCard3DS } from "./ReservationViews";

export function Settings({
  user,
  logout,
  notify,
}: {
  user: User;
  logout: () => void;
  notify: (s: string) => void;
}) {
  const dna = (user.preferences.dna || {}) as Record<string, string | number>,
    [remember, setRemember] = useState(!!user.preferences.remember),
    [style, setStyle] = useState(String(dna.style || "")),
    [airline, setAirline] = useState(String(dna.airline || "")),
    [currency, setCurrency] = useState(String(dna.currency || "EUR")),
    [budget, setBudget] = useState(String(dna.budget || "")),
    [password, setPassword] = useState(""),
    [confirm, setConfirm] = useState(false),
    [error, setError] = useState("");
  return (
    <main className="narrow">
      <h1>Mes préférences</h1>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await put("/preferences", {
              remember,
              style,
              airline,
              currency,
              budget: budget ? Number(budget) : null,
            });
            notify("Préférences enregistrées.");
            if (!remember) {
              setStyle("");
              setAirline("");
              setBudget("");
            }
          } catch (e) {
            setError((e as Error).message);
          }
        }}
      >
        <h2>Mon profil de voyage</h2>
        <label className="check">
          <input
            type="checkbox"
            checked={remember}
            onChange={(e) => setRemember(e.target.checked)}
          />{" "}
          Autoriser Biliki à mémoriser ces préférences entre mes voyages
        </label>
        {remember && (
          <>
            <label>
              Style d’hébergement
              <input
                value={style}
                onChange={(e) => setStyle(e.target.value)}
                placeholder="Petit hôtel avec piscine"
              />
            </label>
            <label>
              Compagnie préférée
              <input
                value={airline}
                onChange={(e) => setAirline(e.target.value)}
              />
            </label>
            <label>
              Budget habituel
              <input
                type="number"
                min={1}
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
              />
            </label>
            <label>
              Devise
              <select
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
              >
                {["EUR", "MAD", "GBP", "USD", "JPY"].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
          </>
        )}
        <button className="primary">Enregistrer mes préférences</button>
      </form>
      <section className="stack">
        <h2>Mes données</h2>
        <a className="underlink" href="/api/account/export" download>
          Exporter mes données (JSON)
        </a>
        <button className="underlink" onClick={() => setConfirm(!confirm)}>
          Supprimer mon compte
        </button>
        {confirm && (
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await post("/account/delete", { password });
                logout();
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            <p>
              La suppression efface vos conversations et vos voyageurs. Les
              comptes associés à une transaction nécessitent une clôture
              accompagnée.
            </p>
            <label>
              Confirmez votre mot de passe
              <input
                required
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            <button className="secondary">
              Confirmer la suppression définitive
            </button>
          </form>
        )}
      </section>
      {error && <p className="error-inline">{error}</p>}
    </main>
  );
}
export function History() {
  const q = useQuery({
    queryKey: ["consent-history"],
    queryFn: () => api<any[]>("/consent/history"),
  });
  return (
    <details className="compare">
      <summary>Historique des consentements</summary>
      {q.data?.map((x, i) => (
        <p key={i}>
          {new Date(x.accepted).toLocaleString("fr-FR")} · v{x.version} ·{" "}
          {x.revoked ? "Révoqué" : "Actif"} · réservation{" "}
          {x.book ? "autorisée" : "désactivée"}
        </p>
      ))}
      {!q.data?.length && <p>Aucun mandat enregistré.</p>}
    </details>
  );
}
export function Diagnostics() {
  const q = useQuery({
    queryKey: ["admin"],
    queryFn: () => api("/admin/diagnostics"),
  });
  const x = q.data;
  return (
    <main className="narrow">
      <h1>Diagnostic</h1>
      <button className="secondary" onClick={() => q.refetch()}>
        Actualiser les contrôles
      </button>
      {q.error && <p className="error-inline">{q.error.message}</p>}
      {x && (
        <>
          <section className="stack">
            <h2>{x.model.model}</h2>
            <p>{x.model.message}</p>
            <p>
              Duffel · mode {x.mode} · clé{" "}
              {x.configuration.duffel_configured ? "présente" : "absente"}
            </p>
            <p>
              Nuitée Connect · {x.configuration.hotel_mode} ·{" "}
              {x.configuration.stays_enabled
                ? "clé présente"
                : "désactivé"}
            </p>
            <p>
              Stripe ·{" "}
              {x.configuration.stripe_configured
                ? "clé présente"
                : "clé absente"}
            </p>
            <p>
              {x.users} compte(s) · {x.flights} commande(s) aérienne(s) ·{" "}
              {x.stays} séjour(s) · {x.review} dossier(s) à rapprocher ·{" "}
              {x.webhooks} événement(s) traité(s).
            </p>
          </section>
          <OperatorTools />
          <h2>Journal</h2>
          {x.events.map((v: any, i: number) => (
            <p key={i}>
              {new Date(v.date).toLocaleString()} · {v.action}
            </p>
          ))}
        </>
      )}
    </main>
  );
}

export function Payments({ notify }: { notify: (s: string) => void }) {
  const [active, setActive] = useState<any>(null);
  const rows = useQuery({
    queryKey: ["transactions"],
    queryFn: () => api<any[]>("/payments/history"),
  });
  async function sync(b: any) {
    try {
      await post(
        (b.kind === "hotel" ? "/hotels" : "") + "/bookings/" + b.id + "/sync",
        {},
      );
      setActive(null);
      rows.refetch();
      notify("Statut du dossier actualisé.");
    } catch (e) {
      notify((e as Error).message);
    }
  }
  async function resume(b: any) {
    try {
      const pi = await post(`/payments/${b.kind}/${b.id}/resume`, {});
      if (pi.status === "requires_capture") {
        await sync(b);
        return;
      }
      setActive({ ...pi, id: b.id });
    } catch (e) {
      notify((e as Error).message);
    }
  }
  return (
    <section className="page-inner">
      <h2>Historique des paiements</h2>
      {!rows.data?.length && <p>Aucune transaction enregistrée.</p>}
      {rows.data?.map((b) => (
        <article className="choice" key={b.id}>
          <b>
            {b.kind === "hotel" ? "Hôtel" : "Vol"} · {b.id.slice(0, 8)}
          </b>
          <p>
            {b.status} ·{" "}
            {new Intl.NumberFormat("fr-FR", {
              style: "currency",
              currency: b.currency,
            }).format(
              b.amount_minor /
                10 **
                  (new Intl.NumberFormat("fr-FR", {
                    style: "currency",
                    currency: b.currency,
                  }).resolvedOptions().maximumFractionDigits ?? 2),
            )}
          </p>
          {b.resumable && (
            <button onClick={() => resume(b)}>Reprendre ce paiement</button>
          )}
          {active?.id === b.id &&
            (active.saved ? (
              <SavedCard3DS
                publishableKey={active.publishable_key}
                clientSecret={active.client_secret}
                onDone={() => sync(b)}
              />
            ) : (
              <HostedStripe
                publishableKey={active.publishable_key}
                clientSecret={active.client_secret}
                mode="pay"
                onDone={() => sync(b)}
              />
            ))}
          {b.receipt_available && (
            <button
              onClick={async () => {
                try {
                  const r = await api(`/payments/${b.kind}/${b.id}/receipt`);
                  window.location.assign(r.url);
                } catch (e) {
                  notify((e as Error).message);
                }
              }}
            >
              Ouvrir le reçu Stripe
            </button>
          )}
        </article>
      ))}
    </section>
  );
}

export function OperatorTools() {
  const review = useQuery({
    queryKey: ["review"],
    queryFn: () => api<any[]>("/admin/review"),
  });
  const [checks, setChecks] = useState<Record<string, string>>({}),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const [row, setRow] = useState(""),
    [action, setAction] = useState("attach"),
    [remote, setRemote] = useState(""),
    [reason, setReason] = useState(""),
    [verified, setVerified] = useState(false);
  const selected = review.data?.find((r) => r.id === row);
  return (
    <section className="stack">
      <button
        className="secondary"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            setChecks(await post("/admin/check-providers", {}));
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? "Vérification en cours…" : "Vérifier les accès fournisseur"}
      </button>
      {Object.entries(checks).map(([k, v]) => (
        <p key={k}>
          <b>{k}</b> · {v}
        </p>
      ))}
      <h2>Rapprochement</h2>
      {!review.data?.length ? (
        <p>Aucune opération à rapprocher.</p>
      ) : (
        <form
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            if (!selected) return;
            try {
              await post("/admin/reconcile", {
                kind: selected.kind,
                booking_id: row,
                action,
                remote_id: remote,
                reason,
                verified,
              });
              setRow("");
              setVerified(false);
              review.refetch();
            } catch (e) {
              setError((e as Error).message);
            }
          }}
        >
          <label>
            Dossier
            <select
              required
              value={row}
              onChange={(e) => setRow(e.target.value)}
            >
              <option value="">Choisir</option>
              {review.data.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.kind} · {r.status} · {r.id}
                </option>
              ))}
            </select>
          </label>
          <label>
            Décision
            <select
              value={action}
              onChange={(e) => {
                setAction(e.target.value);
                setVerified(false);
              }}
            >
              <option value="attach">
                Rapprocher une confirmation et capturer le montant autorisé
              </option>
              <option value="release">
                Libérer l’autorisation d’une réservation refusée
              </option>
              <option value="refund">
                Rembourser le débit d’une réservation refusée
              </option>
            </select>
          </label>
          {action === "attach" && (
            <label>
              Identifiant fournisseur vérifié
              <input
                required
                value={remote}
                onChange={(e) => setRemote(e.target.value)}
              />
            </label>
          )}
          <label>
            Justification opérateur
            <input
              required
              minLength={12}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <label className="check">
            <input
              required
              type="checkbox"
              checked={verified}
              onChange={(e) => setVerified(e.target.checked)}
            />{" "}
            J’ai rapproché les références et les montants chez les deux
            fournisseurs et j’autorise cette opération.
          </label>
          <button className="primary">Exécuter la décision</button>
        </form>
      )}
      {error && <p className="error-inline">{error}</p>}
    </section>
  );
}

export function Mandates() {
  const q = useQuery({
      queryKey: ["mandates"],
      queryFn: () => api<any[]>("/authorizations"),
    }),
    cards = useQuery({
      queryKey: ["mandate-cards"],
      queryFn: () => api<any[]>("/payments/methods"),
    });
  const [scope, setScope] = useState("flight"),
    [method, setMethod] = useState(""),
    [limit, setLimit] = useState(""),
    [currency, setCurrency] = useState("EUR"),
    [until, setUntil] = useState(""),
    [trigger, setTrigger] = useState(""),
    [agree, setAgree] = useState(false),
    [error, setError] = useState("");
  return (
    <details className="compare">
      <summary>Autorisations limitées par carte</summary>
      <p>
        Le mandat enregistre le périmètre convenu. Chaque réservation du service
        actuel demande encore votre confirmation.
      </p>
      {q.data?.map((x) => (
        <div className="choice" key={x.id}>
          <b>
            {x.scope === "hotel" ? "Hôtel" : "Vol"} · {x.limit_minor / 100}{" "}
            {x.currency}
          </b>
          <p>
            {x.trigger} · jusqu’au {x.until} ·{" "}
            {x.revoked
              ? "révoquée"
              : x.until < new Date().toISOString().slice(0, 10)
                ? "expirée"
                : "enregistrée"}
          </p>
          {!x.revoked && (
            <button
              onClick={async () => {
                try {
                  await api("/authorizations/" + x.id, { method: "DELETE" });
                  q.refetch();
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              Révoquer cette autorisation
            </button>
          )}
        </div>
      ))}
      {cards.data?.length ? (
        <form
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await post("/authorizations", {
                scope,
                method: method || cards.data[0].id,
                limit_minor: Math.round(Number(limit) * 100),
                currency,
                until,
                trigger,
                agree,
              });
              setAgree(false);
              q.refetch();
            } catch (e) {
              setError((e as Error).message);
            }
          }}
        >
          <label>
            Prestation
            <select value={scope} onChange={(e) => setScope(e.target.value)}>
              <option value="flight">Vol</option>
              <option value="hotel">Hôtel</option>
            </select>
          </label>
          <label>
            Carte
            <select
              value={method || cards.data[0].id}
              onChange={(e) => setMethod(e.target.value)}
            >
              {cards.data.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.brand} •••• {m.last4}
                </option>
              ))}
            </select>
          </label>
          <label>
            Plafond par achat
            <input
              type="number"
              required
              step=".01"
              min=".01"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
            />
          </label>
          <label>
            Devise
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
            >
              {["EUR", "USD", "MAD", "GBP"].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            Valable jusqu’au
            <input
              type="date"
              required
              value={until}
              onChange={(e) => setUntil(e.target.value)}
            />
          </label>
          <label>
            Conditions de déclenchement
            <input
              required
              minLength={8}
              value={trigger}
              onChange={(e) => setTrigger(e.target.value)}
            />
          </label>
          <label className="check">
            <input
              required
              type="checkbox"
              checked={agree}
              onChange={(e) => setAgree(e.target.checked)}
            />{" "}
            J’accepte ce périmètre, cette carte et ce plafond.
          </label>
          <button className="primary">Enregistrer l’autorisation</button>
        </form>
      ) : (
        <p>
          Enregistrez une carte dans l’espace Cartes pour définir une
          autorisation.
        </p>
      )}
      {error && <p className="error-inline">{error}</p>}
    </details>
  );
}

export function Notifications() {
  const q = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<any[]>("/notifications"),
  });
  return (
    <main className="narrow">
      <h1>Notifications</h1>
      {!q.data?.length && (
        <p>Les mises à jour de vos réservations apparaîtront ici.</p>
      )}
      {q.data?.map((x) => (
        <article className="choice" key={x.id}>
          <b>{x.title}</b>
          <p>
            {x.reference || x.id.slice(0, 8)} ·{" "}
            {new Date(x.created_at).toLocaleDateString("fr-FR")}
          </p>
          <Link to="/trips">Voir mes voyages</Link>
        </article>
      ))}
    </main>
  );
}
