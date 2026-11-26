import {
  Elements,
  PaymentElement,
  useElements,
  useStripe,
} from "@stripe/react-stripe-js";
import { loadStripe } from "@stripe/stripe-js";
import {
  Plane as Airplane,
  ArrowLeftRight,
  ArrowRight,
  CalendarDays,
  Check,
  CheckCheck,
  Compass,
  CreditCard,
  Hotel as HotelIcon,
  LockKeyhole,
  Plus,
  Search,
  ShieldCheck,
  Ticket,
  Trash2,
  UserRound,
  Users,
  X,
} from "lucide-react";
import React, { useEffect, useState } from "react";
import {
  api,
  del,
  post,
  put,
  type Booking,
  type Consent,
  type Flight,
  type HotelBooking,
  type Traveler,
  type User,
} from "./api";
import { BookingTravelers, useBookingTravelers } from "./BookingTravelers";
import { useModal } from "./useModal";

type Page = "home" | "assistant" | "flights" | "hotels" | "trips" | "account";
type PaymentConfig = {
  publishable_key: string;
  enabled: boolean;
  booking_enabled: boolean;
};
const dateDisplay = (value: string) => {
  try {
    return new Date(value).toLocaleDateString("fr-FR", {
      day: "numeric",
      month: "short",
    });
  } catch {
    return value;
  }
};
const timeDisplay = (value: string) => (value ? value.slice(11, 16) : "--:--");
export const money = (value: string | number, currency: string) => {
  const n = Number(value);
  return Number.isFinite(n)
    ? `${n.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} ${currency || ""}`
    : "Prix indisponible";
};
const minorMoney = (value: number, currency: string) =>
  money(
    value /
      (["JPY", "KRW", "XOF", "XAF"].includes(currency)
        ? 1
        : ["KWD", "BHD", "OMR", "TND", "JOD"].includes(currency)
          ? 1000
          : 100),
    currency,
  );
const today = () => new Date().toISOString().slice(0, 10);
const soon = (days: number) =>
  new Date(Date.now() + days * 86400000).toISOString().slice(0, 10);
export const DEFAULT_SEARCH = {
  origin: "Casablanca",
  destination: "Paris",
  departure_date: soon(24),
  return_date: soon(31),
  adults: 1,
  cabin_class: "economy",
};
export function Brand({ dark = false }: { dark?: boolean }) {
  return (
    <div className={"brand " + (dark ? "brand-dark" : "")}>
      <div className="brand-symbol">
        <Airplane size={22} strokeWidth={2.4} />
      </div>
      <span>
        biliki<span className="brand-flight">flight</span>
        <span className="brand-point">.</span>
      </span>
    </div>
  );
}
export function FlightCard({
  item,
  onBook,
}: {
  item: Flight;
  onBook: (x: Flight) => void;
}) {
  const first = item.slices[0];
  if (!first) return null;
  return (
    <div className="flight-card">
      <div className="flight-head">
        <div className="carrier-mark">
          <Airplane size={18} />
        </div>
        <div>
          <strong>{first.carrier}</strong>
          <div className="tiny-muted">
            {item.slices.length === 2 ? "Aller-retour" : "Aller simple"} ·{" "}
            {item.passenger_count} voyageur(s)
          </div>
        </div>
        <span className="flight-currency">
          {item.demo ? "Exemple fictif" : "Offre Duffel"}
        </span>
      </div>
      <div className="flight-middle">
        <div className="flight-location">
          <b>{timeDisplay(first.departure)}</b>
          <strong>{first.origin}</strong>
          <small>{dateDisplay(first.departure)}</small>
        </div>
        <div className="flight-journey">
          <span className="journey-time">
            {first.duration
              ? first.duration.replace("PT", "").toLowerCase()
              : first.stops === 0
                ? "Direct"
                : "Avec escale"}
          </span>
          <div className="journey-line">
            <span></span>
            <Airplane size={15} />
          </div>
          <span>
            {first.stops === 0 ? "Vol direct" : `${first.stops} escale(s)`}
          </span>
        </div>
        <div className="flight-location align-right">
          <b>{timeDisplay(first.arrival)}</b>
          <strong>{first.destination}</strong>
          <small>{dateDisplay(first.arrival)}</small>
        </div>
      </div>
      {item.slices[1] && (
        <div className="return-info">
          <ArrowLeftRight size={14} /> Retour le{" "}
          {dateDisplay(item.slices[1].departure)} · {item.slices[1].carrier}
        </div>
      )}
      <div className="flight-foot">
        <div>
          <span className="tiny-muted">Total TTC indiqué</span>
          <div className="flight-price">
            {money(item.amount, item.currency)}
          </div>
        </div>
        <button className="btn btn-dark btn-small" onClick={() => onBook(item)}>
          Choisir ce vol <ArrowRight size={15} />
        </button>
      </div>
    </div>
  );
}
export function SearchBar({
  query,
  setQuery,
  onSearch,
  busy,
}: {
  query: typeof DEFAULT_SEARCH;
  setQuery: (x: typeof DEFAULT_SEARCH) => void;
  onSearch: () => void;
  busy: boolean;
}) {
  function field<K extends keyof typeof DEFAULT_SEARCH>(
    key: K,
    value: (typeof DEFAULT_SEARCH)[K],
  ) {
    setQuery({ ...query, [key]: value });
  }
  const [round, setRound] = useState(true);
  return (
    <div className="search-panel">
      <div className="search-mode">
        <button
          className={round ? "chip active" : "chip"}
          onClick={() => {
            setRound(true);
            if (!query.return_date) field("return_date", soon(31));
          }}
        >
          <span className="mini-radio" /> Aller-retour
        </button>
        <button
          className={!round ? "chip active" : "chip"}
          onClick={() => {
            setRound(false);
            field("return_date", "");
          }}
        >
          <span className="mini-radio" /> Aller simple
        </button>
        <span className="search-note">
          <ShieldCheck size={14} /> Tarifs via Duffel
        </span>
      </div>
      <div className="search-fields">
        <label>
          <span>Départ</span>
          <div>
            <Airplane size={18} />
            <input
              aria-label="Ville de départ"
              value={query.origin}
              onChange={(e) => field("origin", e.target.value)}
              placeholder="Votre ville"
            />
          </div>
        </label>
        <button
          className="swap-icon"
          title="Inverser"
          onClick={() =>
            setQuery({
              ...query,
              origin: query.destination,
              destination: query.origin,
            })
          }
        >
          <ArrowLeftRight size={19} />
        </button>
        <label>
          <span>Destination</span>
          <div>
            <Compass size={18} />
            <input
              aria-label="Destination"
              value={query.destination}
              onChange={(e) => field("destination", e.target.value)}
              placeholder="Où allez-vous ?"
            />
          </div>
        </label>
        <label className="search-date">
          <span>Départ le</span>
          <div>
            <CalendarDays size={18} />
            <input
              type="date"
              min={today()}
              value={query.departure_date}
              onChange={(e) => field("departure_date", e.target.value)}
            />
          </div>
        </label>
        {round && (
          <label className="search-date">
            <span>Retour le</span>
            <div>
              <CalendarDays size={18} />
              <input
                type="date"
                min={query.departure_date}
                value={query.return_date}
                onChange={(e) => field("return_date", e.target.value)}
              />
            </div>
          </label>
        )}
        <label className="search-count">
          <span>Voyageurs</span>
          <div>
            <Users size={18} />
            <select
              value={query.adults}
              onChange={(e) => field("adults", Number(e.target.value))}
            >
              {Array.from({ length: 9 }, (_, i) => (
                <option key={i} value={i + 1}>
                  {i + 1} adulte{i ? "s" : ""}
                </option>
              ))}
            </select>
          </div>
        </label>
        <button
          className="btn btn-primary search-btn"
          disabled={busy}
          onClick={onSearch}
        >
          <Search size={18} />
          {busy ? "Recherche..." : "Rechercher"}
        </button>
      </div>
    </div>
  );
}
function StripeForm({
  clientSecret,
  publishableKey,
  mode,
  onDone,
}: {
  clientSecret: string;
  publishableKey: string;
  mode: "setup" | "pay";
  onDone: () => void;
}) {
  const stripe = useStripe();
  const elements = useElements();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function pay(e: React.FormEvent) {
    e.preventDefault();
    if (!stripe || !elements) return;
    setBusy(true);
    setError("");
    let result;
    if (mode === "setup")
      result = await stripe.confirmSetup({
        elements,
        confirmParams: {
          return_url: window.location.origin + "/account/cards",
        },
        redirect: "if_required",
      });
    else
      result = await stripe.confirmPayment({
        elements,
        confirmParams: {
          return_url: window.location.origin + "/trips",
        },
        redirect: "if_required",
      });
    if (result.error)
      setError(result.error.message || "Erreur de confirmation");
    else onDone();
    setBusy(false);
  }
  return (
    <form onSubmit={pay} className="stripe-form">
      <PaymentElement options={{ layout: "tabs" }} />
      {error && <div className="error-inline">{error}</div>}
      <button className="btn btn-primary btn-block" disabled={!stripe || busy}>
        {busy
          ? "Validation..."
          : mode === "setup"
            ? "Enregistrer avec Stripe"
            : "Autoriser le paiement"}{" "}
        <LockKeyhole size={16} />
      </button>
      <p className="legal-small">
        <ShieldCheck size={13} /> Les données de carte sont saisies directement
        dans le formulaire sécurisé Stripe.
      </p>
    </form>
  );
}
const stripeCache = new Map<string, ReturnType<typeof loadStripe>>();
export function HostedStripe({
  clientSecret,
  publishableKey,
  mode,
  onDone,
}: {
  clientSecret: string;
  publishableKey: string;
  mode: "setup" | "pay";
  onDone: () => void;
}) {
  if (!stripeCache.has(publishableKey))
    stripeCache.set(publishableKey, loadStripe(publishableKey));
  return (
    <Elements
      stripe={stripeCache.get(publishableKey)!}
      options={{
        clientSecret,
        appearance: {
          theme: "stripe",
          variables: {
            colorPrimary: "#09a7a5",
            fontFamily: "DM Sans, sans-serif",
            borderRadius: "12px",
          },
        },
      }}
    >
      <StripeForm
        clientSecret={clientSecret}
        publishableKey={publishableKey}
        mode={mode}
        onDone={onDone}
      />
    </Elements>
  );
}

export function SavedCard3DS({
  clientSecret,
  publishableKey,
  onDone,
}: {
  clientSecret: string;
  publishableKey: string;
  onDone: () => void;
}) {
  if (!stripeCache.has(publishableKey))
    stripeCache.set(publishableKey, loadStripe(publishableKey));
  return (
    <Elements stripe={stripeCache.get(publishableKey)!}>
      <SavedCard3DSForm clientSecret={clientSecret} onDone={onDone} />
    </Elements>
  );
}
function SavedCard3DSForm({
  clientSecret,
  onDone,
}: {
  clientSecret: string;
  onDone: () => void;
}) {
  const stripe = useStripe(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function confirm() {
    if (!stripe) return;
    setBusy(true);
    setError("");
    try {
      const result = await stripe.confirmCardPayment(clientSecret, {
        return_url: window.location.origin + "/trips",
      });
      if (result.error) setError(result.error.message || "Échec 3D Secure");
      else onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="notice-soft">
      <p>
        Confirmez la carte choisie. Votre banque peut demander une vérification.
      </p>
      <button
        className="btn btn-primary btn-block"
        onClick={confirm}
        disabled={!stripe || busy}
      >
        {busy ? "Validation…" : "Confirmer avec ma banque"}
      </button>
      {error && <div className="error-inline">{error}</div>}
    </div>
  );
}
export function BookingModal({
  flight,
  close,
  travelers,
  consent,
  user,
  notify,
}: {
  flight: Flight;
  close: () => void;
  travelers: Traveler[];
  consent: Consent | null;
  user: User;
  notify: (x: string) => void;
}) {
  const modalRef = useModal(close);
  const choice = useBookingTravelers(user, "flight", flight.passenger_count, flight.passenger_count === 1);
  const [confirm, setConfirm] = useState(false);
  const [terms, setTerms] = useState(false);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [checkout, setCheckout] = useState<{
    booking_id: string;
    status: string;
    client_secret: string | null;
    amount: string;
    currency: string;
  } | null>(null);
  const [paymentConfig, setPaymentConfig] = useState<PaymentConfig | null>(
    null,
  );
  const [methods, setMethods] = useState<
    { id: string; brand: string; last4: string }[]
  >([]);
  const [done, setDone] = useState(false);
  useEffect(() => {
    api<PaymentConfig>("/payments/config")
      .then(setPaymentConfig)
      .catch(() => {});
    api<any[]>("/payments/methods")
      .then(setMethods)
      .catch(() => {});
  }, []);
  const [methodId, setMethodId] = useState("");
  async function submit() {
    setError("");
    if (!choice.ready) return;
    setBusy(true);
    try {
      const item = await post<typeof checkout>("/bookings/checkout", {
        offer_id: flight.id,
        travelers: choice.ids,
        confirm_purchase: confirm,
        accepted_terms: terms,
        use_saved_payment: saved,
        payment_method_id: saved ? methodId || methods[0]?.id : null,
      });
      setCheckout(item);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function sync() {
    if (!checkout) return;
    try {
      const b = await post<Booking>(
        `/bookings/${checkout.booking_id}/sync`,
        {},
      );
      setDone(true);
      notify(
        b.status === "booked"
          ? "Réservation confirmée · " + b.booking_reference
          : "Paiement en cours : " + b.status,
      );
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const first = flight.slices[0];
  return (
    <div className="modal-backdrop" onMouseDown={close}>
      <div
        className="modal checkout-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Vérification du vol"
        ref={modalRef}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <button
          className="icon-btn modal-close"
          aria-label="Fermer le récapitulatif"
          onClick={close}
        >
          <X size={20} />
        </button>
        <div className="modal-header-icon">
          <Ticket size={23} />
        </div>
        <h2>{done ? "Statut de la réservation" : "Votre prochain voyage"}</h2>
        <p>Vérifiez chaque détail avant de continuer.</p>
        <div className="checkout-route">
          <span>{first?.origin}</span>
          <Airplane size={19} />
          <span>{first?.destination}</span>
          <small>{first ? dateDisplay(first.departure) : ""}</small>
        </div>
        <details className="compare">
          <summary>Itinéraire, bagages et conditions</summary>
          {flight.slices.map((sl, i) => (
            <div key={i}>
              <p>
                {sl.origin} → {sl.destination} · {sl.departure} → {sl.arrival}
              </p>
              {sl.segments.map((seg, j) => (
                <small key={j}>
                  {seg.origin} → {seg.destination} · {seg.carrier}{" "}
                  {seg.flight}{" "}
                </small>
              ))}
            </div>
          ))}
          <p>
            Bagage en soute{" "}
            {flight.checked_bag
              ? "inclus sur tous les segments"
              : "à vérifier selon le segment"}
            .
          </p>
          {Object.entries(flight.fare_conditions || {}).map(([k, val]) => {
            const rule = val as {
              allowed?: boolean;
              penalty_amount?: string;
              penalty_currency?: string;
            } | null;
            return (
              rule && (
                <p key={k}>
                  {(
                    {
                      change_before_departure: "Modification avant départ",
                      refund_before_departure: "Remboursement avant départ",
                    } as Record<string, string>
                  )[k] || k}{" "}
                  ·{" "}
                  {rule.allowed === true
                    ? "autorisé"
                    : rule.allowed === false
                      ? "indisponible"
                      : "à vérifier"}{" "}
                  {rule.penalty_amount &&
                    " · frais " +
                      rule.penalty_amount +
                      " " +
                      rule.penalty_currency}
                </p>
              )
            );
          })}
          {flight.expires_at && (
            <p>Expiration de l’offre · {flight.expires_at}</p>
          )}
        </details>
        <div className="checkout-amount">
          <span>Tarif trouvé chez Duffel</span>
          <strong>{money(flight.amount, flight.currency)}</strong>
        </div>
        {!checkout ? (
          <>
            <BookingTravelers service="flight" user={user} travelers={travelers} choice={choice} />
            <div className="checkout-agreements">
              <label>
                <input
                  type="checkbox"
                  checked={terms}
                  onChange={(e) => setTerms(e.target.checked)}
                />{" "}
                J'accepte les règles du transporteur et les conditions
                applicables à l'offre.
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={confirm}
                  onChange={(e) => setConfirm(e.target.checked)}
                />{" "}
                J'autorise cet achat précis après vérification du prix
                actualisé.
              </label>
              {consent?.allow_saved_payment && methods.length > 0 && (
                <label>
                  <input
                    type="checkbox"
                    checked={saved}
                    onChange={(e) => setSaved(e.target.checked)}
                  />{" "}
                  Utiliser ma carte enregistrée chez Stripe (••••{" "}
                  {(methods.find((m) => m.id === methodId) || methods[0]).last4}
                  )
                </label>
              )}
            </div>
            {saved && methods.length > 1 && (
              <label>
                Carte à utiliser
                <select
                  value={methodId || methods[0].id}
                  onChange={(e) => setMethodId(e.target.value)}
                >
                  {methods.map((m) => (
                    <option value={m.id} key={m.id}>
                      •••• {m.last4}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {error && <div className="error-inline">{error}</div>}
            <button
              className="btn btn-primary btn-block"
              onClick={submit}
              disabled={
                !choice.ready || !terms || !confirm || busy || !paymentConfig?.booking_enabled
              }
            >
              {busy ? "Vérification en cours..." : "Continuer vers le paiement"}{" "}
              <ArrowRight size={17} />
            </button>
            {!paymentConfig?.booking_enabled && (
              <p className="warning-note">
                La recherche fonctionne. Pour activer les achats de test,
                configurez Stripe, Duffel et les deux autorisations serveur dans
                .env.
              </p>
            )}
          </>
        ) : (
          <>
            {checkout.status === "requires_action" && (
              <div className="notice-soft">
                Une vérification supplémentaire peut être demandée par votre
                banque.
              </div>
            )}
            {saved ? (
              <>
                {checkout.status === "requires_action" &&
                checkout.client_secret &&
                paymentConfig?.publishable_key ? (
                  <SavedCard3DS
                    clientSecret={checkout.client_secret}
                    publishableKey={paymentConfig.publishable_key}
                    onDone={sync}
                  />
                ) : (
                  <div className="notice-soft">
                    Paiement avec moyen enregistré initié. Vérifiez son état
                    dans Mes voyages.
                  </div>
                )}
              </>
            ) : checkout.client_secret && paymentConfig?.publishable_key ? (
              <HostedStripe
                clientSecret={checkout.client_secret}
                publishableKey={paymentConfig.publishable_key}
                mode="pay"
                onDone={sync}
              />
            ) : null}
            <button className="btn btn-outline btn-block" onClick={sync}>
              <CheckCheck size={16} /> Actualiser le statut de réservation
            </button>
            {done && (
              <p className="notice-soft">
                La confirmation définitive apparaît dans l'onglet « Mes voyages
                ».
              </p>
            )}
          </>
        )}
      </div>
    </div>
  );
}

export function Account({
  user,
  onUserChange,
  consent,
  onConsentChange,
  travelers,
  refreshTravelers,
  notify,
}: {
  user: User;
  onUserChange: (u: User) => void;
  consent: Consent | null;
  onConsentChange: () => void;
  travelers: Traveler[];
  refreshTravelers: () => void;
  notify: (x: string) => void;
}) {
  const [profile, setProfile] = useState(user);
  const [traveler, setTraveler] = useState({
    given_name: "",
    family_name: "",
    born_on: "1995-01-01",
    gender: "m",
    email: user.email,
    phone_number: "",
    passport_country: "",
    passport_number: "",
  });
  const [contract, setContract] = useState("");
  const [allowBook, setAllowBook] = useState(!!consent?.allow_book);
  const [allowSaved, setAllowSaved] = useState(!!consent?.allow_saved_payment);
  const [limit, setLimit] = useState(
    consent?.payment_limit_minor
      ? String(consent.payment_limit_minor / 100)
      : "500",
  );
  const [currency, setCurrency] = useState(consent?.payment_currency || "EUR");
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState("");
  const [setup, setSetup] = useState<{
    client_secret: string;
    publishable_key: string;
  } | null>(null);
  const [methods, setMethods] = useState<
    {
      id: string;
      brand: string;
      last4: string;
      exp_month: number;
      exp_year: number;
    }[]
  >([]);
  useEffect(() => {
    api<{ text: string }>("/contract")
      .then((x) => setContract(x.text))
      .catch(() => {});
    api<typeof methods>("/payments/methods")
      .then(setMethods)
      .catch(() => {});
  }, []);
  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    try {
      onUserChange(await put<User>("/profile", profile));
      notify("Profil mis à jour.");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function addTraveler(e: React.FormEvent) {
    e.preventDefault();
    try {
      await post("/travelers", traveler);
      refreshTravelers();
      notify("Voyageur enregistré.");
      setTraveler({ ...traveler, given_name: "", family_name: "" });
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function saveContract() {
    try {
      await post("/consent", {
        agree_contract: agreed,
        allow_search: true,
        allow_book: allowBook,
        allow_saved_payment: allowSaved,
        payment_limit_minor: Math.round(Number(limit) * 100),
        payment_currency: currency,
      });
      onConsentChange();
      notify("Contrat signé avec vos autorisations.");
      setAgreed(false);
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function revoke() {
    if (
      !window.confirm(
        "Révoquer le contrat pour toutes les opérations futures ?",
      )
    )
      return;
    try {
      await post("/consent/revoke", {});
      onConsentChange();
      notify("Autorisations révoquées.");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function startCard() {
    try {
      setSetup(await post("/payments/setup-card", {}));
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <div className="page-inner account-page">
      <div className="page-heading">
        <span className="eyebrow">
          <span />
          MON ESPACE
        </span>
        <h1>
          Votre espace voyage <span>personnel.</span>
        </h1>
        <p>
          Gardez vos informations prêtes et maîtrisez les autorisations données
          à Biliki.
        </p>
      </div>
      <div className="account-grid">
        <div className="account-column">
          <section className="content-card" id="profile">
            <div className="card-title">
              <div className="card-icon teal">
                <UserRound size={21} />
              </div>
              <div>
                <h3>Mes informations</h3>
                <p>Votre profil personnel</p>
              </div>
            </div>
            <form className="settings-form" onSubmit={saveProfile}>
              <label>
                Nom complet
                <input
                  value={profile.full_name}
                  onChange={(e) =>
                    setProfile({ ...profile, full_name: e.target.value })
                  }
                />
              </label>
              <label>
                Téléphone
                <input
                  value={profile.phone}
                  onChange={(e) =>
                    setProfile({ ...profile, phone: e.target.value })
                  }
                  placeholder="+212 6..."
                />
              </label>
              <div className="two-fields">
                <label>
                  Date de naissance
                  <input
                    type="date"
                    value={profile.birth_date}
                    onChange={(e) =>
                      setProfile({ ...profile, birth_date: e.target.value })
                    }
                  />
                </label>
                <label>
                  Nationalité
                  <input
                    value={profile.nationality}
                    onChange={(e) =>
                      setProfile({ ...profile, nationality: e.target.value })
                    }
                    placeholder="Marocaine"
                  />
                </label>
              </div>
              <label>
                Sexe indiqué sur le document de voyage (vols)
                <select value={profile.gender} onChange={e => setProfile({ ...profile, gender: e.target.value })}>
                  <option value="">À compléter pour un vol</option>
                  <option value="f">Féminin (F)</option>
                  <option value="m">Masculin (M)</option>
                </select>
              </label>
              <label>
                Aéroport préféré
                <input
                  value={profile.home_airport}
                  maxLength={8}
                  onChange={(e) =>
                    setProfile({ ...profile, home_airport: e.target.value })
                  }
                  placeholder="CMN"
                />
              </label>
              <div className="two-fields">
                {[
                  ["given_name", "Prénom"],
                  ["family_name", "Nom de famille"],
                  ["address", "Adresse"],
                  ["residence", "Pays de résidence"],
                  ["currency", "Devise préférée"],
                ].map(([k, title]) => (
                  <label key={k}>
                    {title}
                    <input
                      value={String(profile.preferences[k] || "")}
                      maxLength={180}
                      onChange={(e) =>
                        setProfile({
                          ...profile,
                          preferences: {
                            ...profile.preferences,
                            [k]: e.target.value,
                          },
                        })
                      }
                    />
                  </label>
                ))}
              </div>
              <button className="btn btn-dark">
                <Check size={16} /> Enregistrer mon profil
              </button>
            </form>
          </section>
          <section className="content-card" id="travelers">
            <div className="card-title">
              <div className="card-icon violet">
                <Users size={21} />
              </div>
              <div>
                <h3>Voyageurs enregistrés</h3>
                <p>Vos compagnons de voyage</p>
              </div>
            </div>
            {travelers.map((t) => (
              <div className="saved-traveler" key={t.id}>
                <span className="circle-initial">
                  {t.given_name[0]}
                  {t.family_name[0]}
                </span>
                <div>
                  <b>
                    {t.given_name} {t.family_name}
                  </b>
                  <small>
                    {t.born_on} · {t.email}
                  </small>
                </div>
                <button
                  aria-label="Supprimer"
                  className="icon-btn"
                  onClick={async () => {
                    try {
                      await del("/travelers/" + t.id);
                      refreshTravelers();
                    } catch (e) {
                      setError((e as Error).message);
                    }
                  }}
                >
                  <Trash2 size={16} />
                </button>
              </div>
            ))}
            <div className="divider-line" />
            <h4 className="section-small-heading">Ajouter un voyageur</h4>
            <form className="settings-form" onSubmit={addTraveler}>
              <div className="two-fields">
                <label>
                  Prénom
                  <input
                    required
                    value={traveler.given_name}
                    onChange={(e) =>
                      setTraveler({ ...traveler, given_name: e.target.value })
                    }
                  />
                </label>
                <label>
                  Nom
                  <input
                    required
                    value={traveler.family_name}
                    onChange={(e) =>
                      setTraveler({ ...traveler, family_name: e.target.value })
                    }
                  />
                </label>
              </div>
              <div className="two-fields">
                <label>
                  Date de naissance
                  <input
                    required
                    type="date"
                    value={traveler.born_on}
                    onChange={(e) =>
                      setTraveler({ ...traveler, born_on: e.target.value })
                    }
                  />
                </label>
                <label>
                  Genre
                  <select
                    value={traveler.gender}
                    onChange={(e) =>
                      setTraveler({ ...traveler, gender: e.target.value })
                    }
                  >
                    <option value="m">Masculin</option>
                    <option value="f">Féminin</option>
                  </select>
                </label>
              </div>
              <label>
                Email
                <input
                  type="email"
                  required
                  value={traveler.email}
                  onChange={(e) =>
                    setTraveler({ ...traveler, email: e.target.value })
                  }
                />
              </label>
              <label>
                Téléphone (indicatif inclus)
                <input
                  required
                  placeholder="+212612345678"
                  value={traveler.phone_number}
                  onChange={(e) =>
                    setTraveler({ ...traveler, phone_number: e.target.value })
                  }
                />
              </label>
              <button className="btn btn-outline">
                <Plus size={16} /> Ajouter ce voyageur
              </button>
            </form>
          </section>
        </div>
        <div className="account-column">
          <section className="content-card" id="contract">
            <div className="card-title">
              <div className="card-icon yellow">
                <ShieldCheck size={21} />
              </div>
              <div>
                <h3>Mandat & autorisations</h3>
                <p>Vous gardez le contrôle, toujours.</p>
              </div>
              {consent && (
                <span className="tag-success">
                  <Check size={14} /> Signé
                </span>
              )}
            </div>
            <a
              className="subtle-link"
              href="/api/contract/document.pdf"
              download
            >
              Télécharger le contrat PDF
            </a>
            <div className="contract-preview">
              {contract || "Chargement du contrat..."}{" "}
            </div>
            <div className="consent-choices">
              <label>
                <input type="checkbox" checked readOnly disabled /> Recherche de
                vols et hôtels
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={allowBook}
                  onChange={(e) => {
                    setAllowBook(e.target.checked);
                    if (!e.target.checked) setAllowSaved(false);
                  }}
                />{" "}
                Autoriser les réservations après confirmation explicite
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={allowSaved}
                  disabled={!allowBook}
                  onChange={(e) => setAllowSaved(e.target.checked)}
                />{" "}
                Permettre l'utilisation d'une carte enregistrée
              </label>
            </div>
            {allowSaved && (
              <div className="limit-control">
                <label>
                  Plafond par achat
                  <input
                    type="number"
                    min="1"
                    step="0.01"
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
                    <option>EUR</option>
                    <option>USD</option>
                    <option>GBP</option>
                    <option>MAD</option>
                  </select>
                </label>
              </div>
            )}
            <label className="consent-agree">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
              />{" "}
              J'ai lu et j'accepte le contrat BilikiFlight v1.0 et ces
              autorisations.
            </label>
            <button
              disabled={!agreed}
              onClick={saveContract}
              className="btn btn-primary btn-block"
            >
              <ShieldCheck size={16} />{" "}
              {consent
                ? "Modifier et re-signer le mandat"
                : "Signer mon mandat"}
            </button>
            {consent && (
              <button onClick={revoke} className="text-danger">
                Révoquer toutes mes autorisations
              </button>
            )}
          </section>
          <section className="content-card" id="cards">
            <div className="card-title">
              <div className="card-icon teal">
                <CreditCard size={21} />
              </div>
              <div>
                <h3>Mes cartes de paiement</h3>
                <p>Enregistrées chez Stripe, jamais chez nous</p>
              </div>
            </div>
            {methods.map((m) => (
              <div key={m.id} className="bank-card-mini">
                <CreditCard size={22} />
                <div>
                  <b>
                    {m.brand.toUpperCase()} •••• {m.last4}
                  </b>
                  <small>
                    Expire {m.exp_month}/{m.exp_year}
                  </small>
                </div>
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={"Supprimer la carte " + m.last4}
                  onClick={async () => {
                    try {
                      await del("/payments/methods/" + m.id);
                      setMethods(methods.filter((x) => x.id !== m.id));
                    } catch (e) {
                      setError((e as Error).message);
                    }
                  }}
                >
                  <Trash2 size={18} />
                </button>
              </div>
            ))}
            {!methods.length && (
              <p className="notice-soft">
                Aucune carte enregistrée pour le moment.
              </p>
            )}
            {setup ? (
              <HostedStripe
                clientSecret={setup.client_secret}
                publishableKey={setup.publishable_key}
                mode="setup"
                onDone={() => {
                  setSetup(null);
                  api<typeof methods>("/payments/methods").then(setMethods);
                  notify("Carte enregistrée avec Stripe.");
                }}
              />
            ) : (
              <button
                className="btn btn-outline btn-block"
                onClick={startCard}
                disabled={!consent?.allow_saved_payment}
              >
                <Plus size={17} /> Ajouter une carte sécurisée
              </button>
            )}
            <p className="legal-small">
              <LockKeyhole size={13} /> Certaines transactions peuvent demander
              une validation 3D Secure.
            </p>
          </section>
          {error && <div className="error-inline">{error}</div>}
        </div>
      </div>
    </div>
  );
}

export function Trips({
  bookings,
  hotels,
}: {
  bookings: Booking[];
  hotels: HotelBooking[];
}) {
  const [details, setDetails] = useState<Record<string, any>>({});
  const [error, setError] = useState("");
  async function show(id: string) {
    setError("");
    try {
      const r = await api(`/bookings/${id}/details`);
      setDetails((prev) => ({ ...prev, [id]: r }));
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <div className="page-inner">
      <div className="page-heading">
        <span className="eyebrow">
          <span />
          VOS RÉSERVATIONS
        </span>
        <h1>
          Vos aventures, <span>au même endroit.</span>
        </h1>
        <p>
          Retrouvez vos réservations de vols et d’hôtels et téléchargez leurs
          confirmations.
        </p>
      </div>
      {error && <div className="error-inline">{error}</div>}
      {!bookings.length && !hotels.length ? (
        <div className="empty-trips">
          <div className="empty-trips-icon">
            <Ticket size={38} />
          </div>
          <h3>Votre carnet de voyage est encore vierge</h3>
          <p>
            Les documents apparaîtront ici après confirmation de votre
            réservation.
          </p>
        </div>
      ) : (
        <div className="trip-list">
          {bookings.map((b) => (
            <div className="bf-trip-card" key={b.id}>
              <div className="trip-row">
                <div className="trip-icon">
                  <Airplane size={22} />
                </div>
                <div className="trip-content">
                  <b>Vol · {b.booking_reference || b.id.slice(0, 8)}</b>
                  <small>
                    Offre Duffel : {b.offer_id} · {dateDisplay(b.created_at)}
                  </small>
                  {b.failure_reason && (
                    <small className="error-text">{b.failure_reason}</small>
                  )}
                </div>
                <span
                  className={
                    "status-badge " +
                    (b.status === "booked"
                      ? "is-booked"
                      : b.status === "manual_review"
                        ? "is-alert"
                        : "")
                  }
                >
                  {b.status === "booked"
                    ? "Commande confirmée"
                    : b.status === "manual_review"
                      ? "À vérifier"
                      : b.status}
                </span>
                <div className="trip-money">
                  {minorMoney(b.amount_minor, b.currency)}
                </div>
              </div>
              {(b.status === "booked" || b.status === "capture_failed") &&
                b.duffel_order_id && (
                  <div className="bf-trip-actions">
                    <button
                      className="btn btn-outline"
                      onClick={() => show(b.id)}
                    >
                      <Ticket size={16} /> Détails et numéros de billet
                    </button>
                    <a
                      className="btn btn-primary"
                      href={`/api/bookings/${b.id}/ticket.pdf`}
                      download
                    >
                      <Ticket size={16} /> Télécharger mon PDF
                    </a>
                  </div>
                )}
              {details[b.id] && (
                <div className="bf-trip-details">
                  <b>Référence : {details[b.id].reference}</b>
                  {details[b.id].documents?.filter(
                    (d: any) => d.type === "electronic_ticket",
                  ).length ? (
                    <ul>
                      {details[b.id].documents
                        .filter((d: any) => d.type === "electronic_ticket")
                        .map((d: any, i: number) => (
                          <li key={i}>Billet électronique : {d.number}</li>
                        ))}
                    </ul>
                  ) : (
                    <p>
                      Duffel ne renvoie pas encore de numéro de billet
                      électronique pour cette commande. Le PDF est une
                      confirmation de réservation.
                    </p>
                  )}
                  {!details[b.id].live_mode && (
                    <small>
                      MODE TEST : document sans validité pour voyager.
                    </small>
                  )}
                </div>
              )}
            </div>
          ))}
          {hotels.map((b) => (
            <div className="bf-trip-card" key={b.id}>
              <div className="trip-row">
                <div className="trip-icon">
                  <HotelIcon size={22} />
                </div>
                <div className="trip-content">
                  <b>Hôtel · {b.hotel?.hotel_name || "Séjour"}</b>
                  <small>
                    {b.hotel?.check_in_date} → {b.hotel?.check_out_date} ·{" "}
                    {b.booking_reference || b.id.slice(0, 8)}
                  </small>
                  {b.failure_reason && (
                    <small className="error-text">{b.failure_reason}</small>
                  )}
                </div>
                <span
                  className={
                    "status-badge " + (b.status === "booked" ? "is-booked" : "")
                  }
                >
                  {b.status === "booked" ? "Séjour confirmé" : b.status}
                </span>
                <div className="trip-money">
                  {minorMoney(b.amount_minor, b.currency)}
                </div>
              </div>
              {b.status === "booked" && (
                <div className="bf-trip-actions">
                  <a
                    className="btn btn-primary"
                    href={`/api/hotels/bookings/${b.id}/confirmation.pdf`}
                    download
                  >
                    <Ticket size={16} /> Confirmation hôtel PDF
                  </a>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
