import {
  Elements,
  PaymentElement,
  useElements,
  useStripe,
} from "@stripe/react-stripe-js";
import { loadStripe } from "@stripe/stripe-js";
import {
  ArrowRight,
  BedDouble,
  CheckCheck,
  Hotel,
  LockKeyhole,
  MapPin,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import React, { useEffect, useState } from "react";
import {
  api,
  post,
  type Consent,
  type HotelBooking,
  type HotelQuote,
  type HotelRate,
  type Hotel as HotelType,
  type Traveler,
  type User,
} from "./api";
import { Comparison, HotelFacts } from "./Compare";
import { BookingTravelers, useBookingTravelers } from "./BookingTravelers";
import { useModal } from "./useModal";

const stripeCache = new Map<string, ReturnType<typeof loadStripe>>();
function stripeFor(key: string) {
  if (!stripeCache.has(key)) stripeCache.set(key, loadStripe(key));
  return stripeCache.get(key)!;
}
const tomorrow = (n: number) =>
  new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
const format = (v: string | number, currency: string) =>
  `${Number(v).toLocaleString("fr-FR", { maximumFractionDigits: 2 })} ${currency || ""}`;
export function HotelResult({
  hotel,
  onSelect,
}: {
  hotel: HotelType;
  onSelect: (x: HotelType) => void;
}) {
  return (
    <article className="bf-hotel-card">
      <div className="bf-hotel-photo">
        {hotel.photo ? (
          <img src={hotel.photo} alt={hotel.name} loading="lazy" />
        ) : (
          <Hotel size={48} />
        )}
      </div>
      <div className="bf-hotel-copy">
        <div className="bf-overline">
          <MapPin size={15} /> {hotel.address || "Destination"}
        </div>
        <h3>{hotel.name}</h3>
        <p>
          {hotel.rating ? `★ ${hotel.rating} étoiles · ` : ""}
          {hotel.review_score ? `Avis ${hotel.review_score}/10` : ""}
        </p>
        <HotelFacts hotel={hotel} />
        <div className="bf-hotel-bottom">
          <div>
            <small>Prix indicatif du séjour</small>
            <strong>
              {hotel.amount
                ? format(hotel.amount, hotel.currency)
                : "Sur demande"}
            </strong>
          </div>
          <button
            type="button"
            className="btn btn-dark"
            onClick={() => onSelect(hotel)}
          >
            Voir les chambres <ArrowRight size={17} />
          </button>
        </div>
        <small className="bf-disclaimer">
          Prix confirmé uniquement après sélection d'une chambre et devis
          Nuitée.
        </small>
      </div>
    </article>
  );
}
export function HotelsPage({
  onSelect,
  notify,
  hasAccount,
  allowSearch,
  demo,
}: {
  demo: () => void;
  onSelect: (h: HotelType) => void;
  notify: (s: string) => void;
  hasAccount: boolean;
  allowSearch: boolean;
}) {
  const [query, setQuery] = useState({
    city: "Paris",
    check_in_date: tomorrow(24),
    check_out_date: tomorrow(28),
    adults: 2,
    rooms: 1,
  });
  const [results, setResults] = useState<HotelType[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function search(e: React.FormEvent) {
    e.preventDefault();
    if (!hasAccount) {
      notify("Connecte-toi pour rechercher les hôtels.");
      return;
    }
    if (!allowSearch) {
      notify("Accepte le contrat dans Mon espace avant la recherche.");
      return;
    }
    setBusy(true);
    setError("");
    setResults([]);
    try {
      const r = await post<{ results: HotelType[] }>("/hotels/search", query);
      setResults(r.results);
      if (!r.results.length)
        notify("Aucun hôtel Nuitée trouvé pour ces dates.");
    } catch (ex) {
      setError((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="page-inner bf-hotels-page">
      <div className="page-heading">
        <span className="eyebrow">
          <span /> NUITÉE CONNECT
        </span>
        <h1>
          Des nuits à <span>votre image.</span>
        </h1>
        <p>
          Recherchez un hôtel, choisissez votre chambre, vérifiez le devis final
          et réservez en toute confiance.
        </p>
      </div>
      <form onSubmit={search} className="bf-hotel-search">
        <label>
          Destination
          <input
            required
            minLength={2}
            value={query.city}
            onChange={(e) => setQuery({ ...query, city: e.target.value })}
            placeholder="Paris ou Paris, FR"
          />
        </label>
        <label>
          Arrivée
          <input
            type="date"
            min={tomorrow(0)}
            required
            value={query.check_in_date}
            onChange={(e) =>
              setQuery({ ...query, check_in_date: e.target.value })
            }
          />
        </label>
        <label>
          Départ
          <input
            type="date"
            min={query.check_in_date}
            required
            value={query.check_out_date}
            onChange={(e) =>
              setQuery({ ...query, check_out_date: e.target.value })
            }
          />
        </label>
        <label>
          Adultes
          <select
            value={query.adults}
            onChange={(e) => setQuery({ ...query, adults: +e.target.value })}
          >
            {Array.from({ length: 12 }, (_, i) => (
              <option value={i + 1} key={i}>
                {i + 1}
              </option>
            ))}
          </select>
        </label>
        <label>
          Chambres
          <select
            value={query.rooms}
            onChange={(e) => setQuery({ ...query, rooms: +e.target.value })}
          >
            {Array.from({ length: Math.min(query.adults, 6) }, (_, i) => (
              <option value={i + 1} key={i}>
                {i + 1}
              </option>
            ))}
          </select>
        </label>
        <button className="btn btn-primary" disabled={busy}>
          <Search size={18} />
          {busy ? "Recherche..." : "Rechercher"}
        </button>
      </form>
      {error && <div className="error-inline">{error}</div>}
      <button className="underlink" onClick={demo}>
        Explorer des hôtels fictifs en démonstration
      </button>
      <div className="bf-hotels-results">
        {results.length ? (
          <>
            <div className="bf-hotel-heading">
              <h2>{results.length} hébergement(s) disponibles</h2>
              <span>
                {results[0]?.sandbox
                  ? "Nuitée Connect · mode test"
                  : "Tarifs Nuitée Connect"}
              </span>
            </div>
            <Comparison hotels={results} />
            {results.map((h) => (
              <HotelResult key={h.id} hotel={h} onSelect={onSelect} />
            ))}
          </>
        ) : !busy ? (
          <div className="bf-hotels-empty">
            <BedDouble size={40} />
            <h3>Trouvez votre prochain séjour</h3>
            <p>
              Choisissez votre ville et vos dates pour afficher les
              disponibilités.
            </p>
          </div>
        ) : (
          <div className="loading-state">
            <div className="spinner" />
            <h3>Recherche des hôtels chez Nuitée</h3>
          </div>
        )}
      </div>
    </main>
  );
}

function HotelStripeForm({ onDone }: { onDone: () => void }) {
  const stripe = useStripe(),
    elements = useElements(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!stripe || !elements) return;
    setBusy(true);
    setError("");
    const res = await stripe.confirmPayment({
      elements,
      confirmParams: { return_url: window.location.origin + "/trips" },
      redirect: "if_required",
    });
    if (res.error) setError(res.error.message || "Échec Stripe");
    else onDone();
    setBusy(false);
  }
  return (
    <form className="stripe-form" onSubmit={submit}>
      <PaymentElement />
      {error && <div className="error-inline">{error}</div>}
      <button disabled={busy || !stripe} className="btn btn-primary btn-block">
        {busy ? "Vérification…" : "Autoriser le paiement hôtel"}{" "}
        <LockKeyhole size={15} />
      </button>
    </form>
  );
}
function SavedHotelCardAction({
  clientSecret,
  onDone,
}: {
  clientSecret: string;
  onDone: () => void;
}) {
  const stripe = useStripe(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function verify() {
    if (!stripe) return;
    setBusy(true);
    setError("");
    try {
      const result = await stripe.confirmCardPayment(clientSecret, {
        return_url: window.location.origin + "/trips",
      });
      if (result.error)
        setError(result.error.message || "Validation bancaire impossible");
      else onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="bf-policy">
      <p>Confirmez la carte choisie. Une vérification bancaire peut suivre.</p>
      <button
        type="button"
        className="btn btn-primary btn-block"
        disabled={!stripe || busy}
        onClick={verify}
      >
        {busy ? "Vérification…" : "Valider auprès de ma banque"}
      </button>
      {error && <div className="error-inline">{error}</div>}
    </div>
  );
}
export function HotelBookingModal({
  hotel,
  close,
  travelers,
  user,
  consent,
  notify,
}: {
  hotel: HotelType;
  close: () => void;
  travelers: Traveler[];
  user: User;
  consent: Consent | null;
  notify: (s: string) => void;
}) {
  const modalRef = useModal(close);
  const [rates, setRates] = useState<HotelRate[]>([]),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [quote, setQuote] = useState<HotelQuote | null>(null);
  const [terms, setTerms] = useState(false),
    [confirm, setConfirm] = useState(false),
    [saved, setSaved] = useState(false);
  const [checkout, setCheckout] = useState<{
    booking_id: string;
    status: string;
    client_secret: string;
    amount: string;
    currency: string;
  } | null>(null);
  const [confirmed, setConfirmed] = useState<HotelBooking | null>(null);
  const [paymentConfig, setPaymentConfig] = useState<{
    publishable_key: string;
    enabled: boolean;
    stay_booking_enabled?: boolean;
    hotel_mode?: string;
  }>({ publishable_key: "", enabled: false });
  const [methods, setMethods] = useState<{ id: string; last4: string }[]>([]);
  useEffect(() => {
    post<{ rates: HotelRate[] }>(
      `/hotels/results/${encodeURIComponent(hotel.id)}/rates`,
      {},
    )
      .then((r) => setRates(r.rates))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
    api<{ publishable_key: string; enabled: boolean }>("/payments/config")
      .then(setPaymentConfig)
      .catch(() => {});
    api<{ id: string; last4: string }[]>("/payments/methods")
      .then(setMethods)
      .catch(() => {});
  }, [hotel.id]);
  const [methodId, setMethodId] = useState("");
  const adults =
    quote?.guests?.filter((g) => g.type === "adult").length ||
    hotel.adults ||
    1;
  const solo = quote?.guests.length === 1 && quote.guests[0].type === "adult";
  const choice = useBookingTravelers(user, "hotel", adults, solo);
  async function chooseRate(rate: HotelRate) {
    setBusy(true);
    setError("");
    try {
      setQuote(await post<HotelQuote>("/hotels/quotes", { rate_id: rate.id }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function checkoutStay() {
    if (!quote || !choice.ready) return;
    setBusy(true);
    setError("");
    try {
      const r = await post<typeof checkout>("/hotels/checkout", {
        quote_id: quote.id,
        travelers: choice.ids,
        accepted_terms: terms,
        confirm_purchase: confirm,
        use_saved_payment: saved,
        payment_method_id: saved ? methodId || methods[0]?.id : null,
      });
      setCheckout(r);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function sync() {
    if (!checkout) return;
    setBusy(true);
    setError("");
    try {
      const r = await post<HotelBooking>(
        `/hotels/bookings/${checkout.booking_id}/sync`,
        {},
      );
      setConfirmed(r);
      notify(
        r.status === "booked"
          ? "Votre hôtel est confirmé : " + (r.booking_reference || r.id)
          : "Statut hôtel : " + r.status,
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="modal-backdrop" onMouseDown={close}>
      <div
        className="modal bf-hotel-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Chambre et devis hôtel"
        ref={modalRef}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          className="icon-btn modal-close"
          aria-label="Fermer le récapitulatif"
          onClick={close}
        >
          <X size={20} />
        </button>
        <div className="modal-header-icon">
          <Hotel size={22} />
        </div>
        <h2>{hotel.name}</h2>
        <p>
          {hotel.address} · {hotel.check_in_date} → {hotel.check_out_date}
        </p>
        {loading ? (
          <div className="loading-state">
            <div className="spinner" />
            <p>Récupération des chambres disponibles…</p>
          </div>
        ) : null}
        {!quote && !loading ? (
          <>
            <h3 className="section-small-heading">Choisissez votre chambre</h3>
            {rates.map((r) => (
              <div key={r.id} className="bf-room-option">
                <div>
                  <b>{r.room_name}</b>
                  <small>
                    {r.name} ·{" "}
                    {r.conditions?.length
                      ? "Voir les conditions du tarif"
                      : "Tarif non remboursable / conditions à vérifier"}{" "}
                    ·{" "}
                    {r.payment_type === "pay_now"
                      ? "Paiement à la réservation"
                      : "Règlement sur place / autre"}
                  </small>
                  <strong>{format(r.amount, r.currency)}</strong>
                </div>
                <button
                  disabled={busy || r.payment_type !== "pay_now"}
                  className="btn btn-outline"
                  onClick={() => chooseRate(r)}
                >
                  {r.payment_type === "pay_now"
                    ? "Obtenir le devis"
                    : "Indisponible ici"}
                </button>
              </div>
            ))}
            {!rates.length && (
              <div className="notice-soft">
                Nuitée n'a pas renvoyé de tarif pour cet hôtel. Relance la
                recherche.
              </div>
            )}
          </>
        ) : null}
        {quote && !checkout ? (
          <>
            <div className="bf-quote">
              <div>
                <span>Devis Nuitée actualisé</span>
                <strong>{format(quote.amount, quote.currency)}</strong>
              </div>
              <small>
                {quote.check_in_date} → {quote.check_out_date} · {quote.rooms}{" "}
                chambre(s)
              </small>
              <small>
                Frais éventuellement payables sur place :{" "}
                {quote.due_at_accommodation_amount
                  ? format(
                      quote.due_at_accommodation_amount,
                      quote.due_at_accommodation_currency || quote.currency,
                    )
                  : "voir conditions du fournisseur"}
              </small>
              <div className="bf-policy">
                <b>Conditions d'annulation</b>
                {quote.cancellation_timeline?.length ? (
                  quote.cancellation_timeline.map((x, i) => (
                    <small key={i}>
                      Remboursement {x.refund_amount}{" "}
                      {x.currency || quote.currency} avant{" "}
                      {x.before || "la date limite"}
                    </small>
                  ))
                ) : (
                  <small>Consultez les conditions du tarif ci-dessous.</small>
                )}
                {quote.conditions?.map((c, i) => (
                  <small key={i}>
                    {c.title} : {c.description}
                  </small>
                ))}
              </div>
            </div>
            <p>
              Nationalité utilisée pour le tarif : {quote.guest_nationality}.
              Modifiez le code pays dans votre profil avant une nouvelle
              recherche si nécessaire.
            </p>
            <BookingTravelers service="hotel" user={user} travelers={travelers} choice={choice} />
            <div className="checkout-agreements">
              <label>
                <input
                  type="checkbox"
                  checked={terms}
                  onChange={(e) => setTerms(e.target.checked)}
                />{" "}
                J'accepte les conditions de l'hôtel et les frais éventuels sur
                place.
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={confirm}
                  onChange={(e) => setConfirm(e.target.checked)}
                />{" "}
                Je confirme le prix du devis et autorise cet achat précis.
              </label>
              {consent?.allow_saved_payment && methods.length > 0 && (
                <label>
                  <input
                    type="checkbox"
                    checked={saved}
                    onChange={(e) => setSaved(e.target.checked)}
                  />{" "}
                  Utiliser ma carte Stripe enregistrée (••••{" "}
                  {(methods.find((m) => m.id === methodId) || methods[0]).last4}
                  )
                </label>
              )}
            </div>
            {!paymentConfig.stay_booking_enabled && (
              <p className="warning-note">
                Configurez la clé Nuitée, la réservation hôtel et la capture
                Stripe dans la configuration pour payer ce devis.
              </p>
            )}
            <p className="legal-small">
              Environnement{" "}
              {paymentConfig.hotel_mode === "live" ? "réel" : "de test"} ·
              validez les deux conditions avant le paiement.
            </p>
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
            <button
              disabled={
                busy ||
                !terms ||
                !confirm ||
                !choice.ready ||
                !paymentConfig.stay_booking_enabled
              }
              className="btn btn-primary btn-block"
              onClick={checkoutStay}
            >
              {busy ? "Préparation…" : "Continuer vers le paiement"}{" "}
              <ArrowRight size={16} />
            </button>
          </>
        ) : null}
        {checkout ? (
          <>
            <div className="notice-soft">
              Paiement de {format(checkout.amount, checkout.currency)} · Statut
              : {confirmed?.status || checkout.status}
            </div>
            {saved &&
              checkout.status === "requires_action" &&
              paymentConfig.publishable_key &&
              checkout.client_secret && (
                <Elements stripe={stripeFor(paymentConfig.publishable_key)}>
                  <SavedHotelCardAction
                    clientSecret={checkout.client_secret}
                    onDone={sync}
                  />
                </Elements>
              )}
            {!saved &&
              paymentConfig.publishable_key &&
              checkout.client_secret && (
                <Elements
                  stripe={stripeFor(paymentConfig.publishable_key)}
                  options={{
                    clientSecret: checkout.client_secret,
                    appearance: {
                      theme: "stripe",
                      variables: { colorPrimary: "#09a7a5" },
                    },
                  }}
                >
                  <HotelStripeForm onDone={sync} />
                </Elements>
              )}
            <button
              className="btn btn-outline btn-block"
              onClick={sync}
              disabled={busy}
            >
              <CheckCheck size={16} /> Vérifier la confirmation Nuitée
            </button>
            {confirmed?.status === "booked" && (
              <a
                className="btn btn-primary btn-block"
                href={`/api/hotels/bookings/${confirmed.id}/confirmation.pdf`}
                download
              >
                <Hotel size={16} /> Télécharger la confirmation PDF
              </a>
            )}
            {confirmed?.status === "manual_review" && (
              <div className="warning-note">
                Réservation incertaine : ne relance pas le paiement. Contacte le
                support.
              </div>
            )}
          </>
        ) : null}
        {error && <div className="error-inline">{error}</div>}
        <p className="bf-disclaimer">
          <ShieldCheck size={13} />{" "}
          {hotel.sandbox
            ? "Mode test · réservation simulée dans Nuitée Connect."
            : "Réservation hôtelière via Nuitée Connect."}
        </p>
      </div>
    </div>
  );
}