import { AIGuardianButton } from "./AIGuardian";
import { TravelMapButton } from "./TravelMap";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  Compass,
  Download,
  Heart,
  Hotel as HotelIcon,
  Layers,
  Menu,
  MessageSquare,
  Plane,
  Plus,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  post,
  put,
  type Conversation,
  type Flight,
  type Hotel,
  type Message,
} from "./api";
import { Comparison, HotelFacts } from "./Compare";

type Criteria = {
  origin?: string;
  destination?: string;
  departure_date?: string;
  return_date?: string;
  check_in_date?: string;
  check_out_date?: string;
  adults?: number;
  budget?: number;
  currency?: string;
  interests?: string[];
};
type Pack = {
  price_difference: string;
  duration_minutes?: number;
  local_fees?: string;
  local_fees_currency?: string;
  bag?: boolean;
  cabin?: string;
  name: string;
  flight: string;
  hotel: string;
  total: string;
  currency: string;
  remaining: string | null;
  explanation: string;
  matches: string[];
};
type Plan = {
  bookings?: { kind: string; status: string; reference?: string }[];
  id: string;
  revision: number;
  demo: boolean;
  criteria: Criteria;
  inventory: { flights: Flight[]; hotels: Hotel[] };
  selection: { flight?: Flight; hotel?: Hotel };
  packages: Pack[];
  totals: Record<string, string>;
  state: string;
};
type Props = {
  allow: boolean;
  initial: string;
  consume: () => void;
  book: (f: Flight) => void;
  room: (h: Hotel) => void;
  demo: () => void;
  notify: (m: string) => void;
};
const dates = (s?: string) =>
  s
    ? new Date(s + "T12:00").toLocaleDateString("fr-FR", {
        day: "numeric",
        month: "short",
      })
    : "À préciser";
const cash = (amount: string | number, currency: string) =>
  Number(amount).toLocaleString("fr-FR") + " " + currency;
function FlightChoice({ f }: { f: Flight }) {
  const sl = f.slices[0];
  return (
    <>
      <div className="offer-card-top">
        <span className="offer-type">
          <Plane size={15} /> Vol
        </span>
        <span className="offer-provider">
          {sl?.carrier || "Compagnie à préciser"}
        </span>
      </div>
      <h4>{sl ? `${sl.origin} → ${sl.destination}` : "Trajet à préciser"}</h4>
      <p className="offer-summary">
        {sl?.departure ? dates(sl.departure.slice(0, 10)) : "Date à préciser"}
        {sl?.departure ? ` · ${sl.departure.slice(11, 16)}` : ""}
        {" · "}
        {sl
          ? sl.stops
            ? `${sl.stops} escale(s)`
            : "Direct"
          : "Itinéraire à vérifier"}
      </p>
      <div className="offer-price">
        <strong>{cash(f.amount, f.currency)}</strong>
        <span>
          {f.slices.length > 1 ? "Aller-retour" : "Aller simple"} · tous les
          voyageurs
        </span>
      </div>
      <details className="offer-details">
        <summary>Horaires, bagages et conditions</summary>
        {f.slices.map((s, i) => (
          <p key={i}>
            {i === 0 ? "Aller" : `Trajet ${i + 1}`} : {s.origin} →{" "}
            {s.destination}
            {" · "}
            {s.departure.replace("T", " ")}
            {" · "}
            {s.duration} · {s.carrier}
          </p>
        ))}
        <p>
          Classe : {f.cabin || "à préciser"} · Bagage en soute :{" "}
          {f.checked_bag ? "inclus" : "à vérifier"}
        </p>
        {f.conditions && <p>{f.conditions}</p>}
        {f.expires_at && (
          <small>Offre valable jusqu’au {f.expires_at.replace("T", " ")}</small>
        )}
      </details>
    </>
  );
}
export function Planner({
  allow,
  initial,
  consume,
  book,
  room,
  demo,
  notify,
}: Props) {
  const { cid } = useParams();
  const nav = useNavigate(),
    qc = useQueryClient();
  const [draft, setDraft] = useState(initial),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [mobile, setMobile] = useState(""),
    [pending, setPending] = useState(""),
    [showAllFlights, setShowAllFlights] = useState(false),
    [showAllHotels, setShowAllHotels] = useState(false),
    [showAllPacks, setShowAllPacks] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const history = useQuery({
    queryKey: ["conversations"],
    queryFn: () => api<Conversation[]>("/conversations"),
  });
  const messages = useQuery({
    queryKey: ["messages", cid],
    enabled: !!cid,
    queryFn: () => api<{ messages: Message[] }>("/conversations/" + cid),
  });
  const plan = useQuery({
    queryKey: ["plan", cid],
    enabled: !!cid,
    queryFn: () => api<Plan>("/plans/" + cid),
  });
  const p = plan.data;
  const c = p?.criteria || {};
  const flights = p?.selection.flight
    ? [
        ...p.inventory.flights.filter((f) => f.id === p.selection.flight?.id),
        ...p.inventory.flights.filter((f) => f.id !== p.selection.flight?.id),
      ]
    : p?.inventory.flights || [];
  const hotels = p?.selection.hotel
    ? [
        ...p.inventory.hotels.filter((h) => h.id === p.selection.hotel?.id),
        ...p.inventory.hotels.filter((h) => h.id !== p.selection.hotel?.id),
      ]
    : p?.inventory.hotels || [];
  useEffect(() => {
    if (initial) {
      setDraft(initial);
    }
  }, [initial]);
  useEffect(() => {
    setShowAllFlights(false);
    setShowAllHotels(false);
    setShowAllPacks(false);
  }, [cid]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" });
  }, [messages.data, pending]);
  async function send(text = draft) {
    if (busy || !text.trim()) return;
    setBusy(true);
    setError("");
    setPending(text);
    let id = cid;
    try {
      if (!id) {
        id = (await post("/conversations", {})).id;
        nav("/assistant/" + id, { replace: true });
      }
      const result = await post("/chat", {
        conversation_id: id,
        message: text,
      });
      qc.setQueryData(["plan", id], result.plan);
      setShowAllFlights(false);
      setShowAllHotels(false);
      setShowAllPacks(false);
      consume();
      setDraft("");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["messages", id] }),
        qc.invalidateQueries({ queryKey: ["conversations"] }),
        qc.invalidateQueries({ queryKey: ["plans"] }),
      ]);
    } catch (e) {
      setError((e as Error).message);
      setDraft(text);
    } finally {
      setBusy(false);
      setPending("");
    }
  }
  async function pick(changes: Record<string, string | null>) {
    if (!p) return;
    try {
      qc.setQueryData(
        ["plan", cid],
        await put("/plans/" + cid + "/selection", {
          ...changes,
          revision: p.revision,
        }),
      );
      qc.invalidateQueries({ queryKey: ["plans"] });
    } catch (e) {
      notify((e as Error).message);
      plan.refetch();
    }
  }
  const onNew = () => {
    setDraft("");
    setError("");
    setMobile("");
    nav("/assistant");
  };
  const timeline = [
    ["Vol aller", p?.selection.flight?.slices[0]?.departure],
    ["Arrivée à l’hôtel", p?.selection.hotel?.check_in_date],
    ["Départ de l’hôtel", p?.selection.hotel?.check_out_date],
    ["Vol retour", p?.selection.flight?.slices[1]?.departure],
  ].filter((x) => x[1]);
  return (
    <main className="planner">
      <div className="mobile-tools">
        <button
          onClick={() => setMobile(mobile === "history" ? "" : "history")}
        >
          <Menu size={17} /> Menu
        </button>
        <button onClick={() => setMobile(mobile === "trip" ? "" : "trip")}>
          <Layers size={16} /> Mon voyage
        </button>
      </div>
      <aside
        className={"planner-nav " + (mobile === "history" ? "drawer-open" : "")}
      >
        <button className="nav-new" disabled={busy} onClick={onNew}>
          <Plus size={17} /> Nouvelle conversation
        </button>
        <small>CONVERSATIONS</small>
        {history.data?.map((x) => (
          <button
            className={x.id === cid ? "current" : ""}
            disabled={busy}
            key={x.id}
            onClick={() => {
              setError("");
              setDraft("");
              setMobile("");
              nav("/assistant/" + x.id);
            }}
          >
            <MessageSquare size={15} />
            {x.title}
          </button>
        ))}
        <small>MON ESPACE</small>
        {[
          ["/trips", "Mes voyages"],
          ["/favorites", "Mes favoris"],
          ["/wallet", "Mes documents"],
          ["/notifications", "Notifications"],
          ["/account/cards", "Mes paiements"],
          ["/account/profile", "Mon profil"],
          ["/account/contract", "Mon contrat"],
          ["/settings", "Paramètres"],
        ].map(([path, label]) => (
          <Link to={path} key={path}>
            {label}
            <ArrowUpRight size={13} />
          </Link>
        ))}
      </aside>
      <section className="dialogue">
        <div className="dialogue-head">
          <span className="ai-tile">
            <Sparkles size={19} />
          </span>
          <div>
            <b>Biliki Assistant</b>
            <small>
              {p?.demo
                ? "Démonstration · données fictives"
                : "Conseiller de voyage · IA hébergée"}
            </small>
          </div>
        </div>
        <div className="dialogue-scroll">
          {!messages.data?.messages.length && !pending && (
            <div className="welcome">
              <Compass size={29} />
              <h2>
                Où partons-<em>nous ?</em>
              </h2>
              <p>
                Donnez-moi votre point de départ, ou racontez-moi simplement le
                voyage dont vous rêvez.
              </p>
              {[
                "Une semaine à Istanbul en couple",
                "Du soleil en février, où partir ?",
              ].map((t) => (
                <button className="chip-v3" onClick={() => setDraft(t)} key={t}>
                  {t}
                  <ArrowUpRight size={13} />
                </button>
              ))}
              <button className="underlink" onClick={demo}>
                Explorer un exemple fictif
              </button>
            </div>
          )}
          {(messages.data?.messages || []).map((m, i) => (
            <div className={"msg msg-" + m.role} key={m.id || i}>
              <b>{m.role === "user" ? "Vous" : "Biliki"}</b>
              <p>{m.content}</p>
            </div>
          ))}
          {pending && (
            <>
              <div className="msg msg-user">
                <b>Vous</b>
                <p>{pending}</p>
              </div>
              <div role="status" className="waiting">
                Biliki prépare votre réponse…
              </div>
            </>
          )}
          {(messages.error || plan.error) && (
            <p role="alert" className="error-inline">
              {(messages.error || plan.error)?.message}
            </p>
          )}
          {p && (
            <>
              {(flights.length > 0 || hotels.length > 0) && (
                <div className="offer-catalogue-head">
                  <strong>Offres actuelles du voyage</strong>
                  <small>Cette sélection reflète la dernière recherche.</small>
                </div>
              )}
              {p.inventory.flights.length > 0 && (
                <section className="offer-section" aria-label="Offres de vol">
                  <div className="offer-section-head">
                    <h3>
                      Vols <span>{p.inventory.flights.length}</span>
                    </h3>
                    <small>
                      {p.selection.flight
                        ? "Vol sélectionné en premier."
                        : "Aucun vol sélectionné pour le moment."}
                    </small>
                  </div>
                  <div className="inline-results">
                    {flights
                      .slice(0, showAllFlights ? undefined : 2)
                      .map((f) => (
                        <article
                          className={
                            "choice " +
                            (p.selection.flight?.id === f.id
                              ? "is-selected"
                              : "")
                          }
                          key={f.id}
                        >
                          <FlightChoice f={f} />
                          <button
                            className="offer-card-action"
                            aria-pressed={p.selection.flight?.id === f.id}
                            onClick={() => pick({ flight: f.id })}
                          >
                            {p.selection.flight?.id === f.id
                              ? "Vol sélectionné"
                              : "Ajouter le vol"}
                            <ArrowRight size={15} />
                          </button>
                        </article>
                      ))}
                  </div>
                  {p.inventory.flights.length > 2 && (
                    <button
                      className="offer-more"
                      onClick={() => setShowAllFlights(!showAllFlights)}
                    >
                      {showAllFlights
                        ? "Afficher moins de vols"
                        : `Voir les ${p.inventory.flights.length - 2} autres vols`}
                    </button>
                  )}
                </section>
              )}
              {p.inventory.hotels.length > 0 && (
                <section className="offer-section" aria-label="Offres d’hôtel">
                  <div className="offer-section-head">
                    <h3>
                      Hôtels <span>{p.inventory.hotels.length}</span>
                    </h3>
                    <small>Prix indicatif avant le choix de la chambre.</small>
                  </div>
                  <div className="inline-results">
                    {hotels.slice(0, showAllHotels ? undefined : 2).map((h) => (
                      <article
                        className={
                          "choice " +
                          (p.selection.hotel?.id === h.id ? "is-selected" : "")
                        }
                        key={h.id}
                      >
                        {h.photo && <img src={h.photo} alt="" loading="lazy" />}
                        <div className="offer-card-top">
                          <span className="offer-type">
                            <HotelIcon size={15} /> Hôtel
                          </span>
                          {!!h.rating && (
                            <span className="offer-provider">
                              {h.rating} étoiles
                            </span>
                          )}
                        </div>
                        <h4>{h.name}</h4>
                        <p className="offer-summary" title={h.address}>
                          {h.address || "Adresse à préciser"}
                        </p>
                        <div className="offer-price">
                          <strong>{cash(h.amount, h.currency)}</strong>
                          <span>Prix affiché · chambre à vérifier</span>
                        </div>
                        <details className="offer-details">
                          <summary>Équipements et détails</summary>
                          <HotelFacts hotel={h} />
                          {!!h.matches?.length && (
                            <p>Vos critères : {h.matches.join(", ")}</p>
                          )}
                          {h.check_in_date && h.check_out_date && (
                            <p>
                              Séjour : {dates(h.check_in_date)} –{" "}
                              {dates(h.check_out_date)}
                            </p>
                          )}
                        </details>
                        <button
                          className="offer-card-action"
                          aria-pressed={p.selection.hotel?.id === h.id}
                          onClick={() => pick({ hotel: h.id })}
                        >
                          {p.selection.hotel?.id === h.id
                            ? "Hôtel sélectionné"
                            : "Choisir cet hôtel"}
                          <ArrowRight size={15} />
                        </button>
                        {!p.demo && (
                          <button
                            className="offer-card-secondary"
                            onClick={() => room(h)}
                          >
                            Voir les chambres <ArrowRight size={14} />
                          </button>
                        )}
                      </article>
                    ))}
                  </div>
                  {p.inventory.hotels.length > 2 && (
                    <button
                      className="offer-more"
                      onClick={() => setShowAllHotels(!showAllHotels)}
                    >
                      {showAllHotels
                        ? "Afficher moins d’hôtels"
                        : `Voir les ${p.inventory.hotels.length - 2} autres hôtels`}
                    </button>
                  )}
                </section>
              )}
              {p.inventory.hotels.length > 1 && (
                <Comparison hotels={p.inventory.hotels} />
              )}
              {p.packages.length > 0 && (
                <section className="packs">
                  <h3>Vol + hôtel</h3>
                  <p>Total estimé avant vérification des deux offres.</p>
                  {p.packages
                    .slice(0, showAllPacks ? undefined : 3)
                    .map((pack) => (
                      <article key={pack.name}>
                        <div>
                          <small>{pack.name}</small>
                          <strong>{cash(pack.total, pack.currency)}</strong>
                          <details className="offer-details">
                            <summary>Pourquoi cette combinaison ?</summary>
                            <p>{pack.explanation}</p>
                            <small>
                              {Number(pack.price_difference) > 0
                                ? "+" +
                                  cash(pack.price_difference, pack.currency) +
                                  " par rapport au moins cher"
                                : "Prix le plus bas des combinaisons comparées"}
                            </small>
                            {!!pack.duration_minutes && (
                              <small>
                                Durée du vol :{" "}
                                {Math.floor(pack.duration_minutes / 60)} h{" "}
                                {pack.duration_minutes % 60} min
                              </small>
                            )}
                            {pack.bag && <small>Bagage inclus</small>}
                            {pack.matches.length > 0 && (
                              <small>
                                Équipements demandés : {pack.matches.join(", ")}
                              </small>
                            )}
                            {pack.local_fees != null && (
                              <small>
                                Frais sur place :{" "}
                                {cash(
                                  pack.local_fees,
                                  pack.local_fees_currency || pack.currency,
                                )}
                              </small>
                            )}
                            {pack.remaining != null && (
                              <small>
                                {Number(pack.remaining) < 0
                                  ? "Dépassement"
                                  : "Budget restant"}{" "}
                                :{" "}
                                {cash(
                                  Math.abs(Number(pack.remaining)),
                                  pack.currency,
                                )}
                              </small>
                            )}
                          </details>
                        </div>
                        <button
                          aria-label={"Choisir le voyage " + pack.name}
                          onClick={() =>
                            pick({ flight: pack.flight, hotel: pack.hotel })
                          }
                        >
                          <ArrowUpRight size={16} />
                        </button>
                      </article>
                    ))}
                  {p.packages.length > 3 && (
                    <button
                      className="offer-more"
                      onClick={() => setShowAllPacks(!showAllPacks)}
                    >
                      {showAllPacks
                        ? "Afficher moins de combinaisons"
                        : `Voir les ${p.packages.length - 3} autres combinaisons`}
                    </button>
                  )}
                </section>
              )}
            </>
          )}
          <div ref={bottom} />
        </div>
        <div className="composer">
          {!allow && !p?.demo && (
            <p className="notice-soft">
              Pour rechercher les offres,{" "}
              <Link to="/account/contract">
                consultez et acceptez le mandat de recherche
              </Link>
              .
            </p>
          )}
          {error && (
            <div role="alert" className="error-inline">
              {error}{" "}
              <button
                className="underlink"
                onClick={() => send()}
                disabled={busy}
              >
                Réessayer
              </button>
            </div>
          )}
          {p?.demo ? (
            <button className="underlink" onClick={onNew}>
              Ouvrir une conversation avec Biliki <ArrowRight size={15} />
            </button>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send();
              }}
            >
              <textarea
                rows={2}
                aria-label="Message à Biliki"
                value={draft}
                maxLength={2500}
                placeholder="Écrivez à Biliki…"
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    if (allow) send();
                  }
                }}
              />
              <button
                className="primary"
                disabled={!allow || busy || !draft.trim()}
                aria-label="Envoyer le message"
              >
                <Send size={18} />
              </button>
            </form>
          )}
        </div>
      </section>
      <aside
        className={"plan-side " + (mobile === "trip" ? "drawer-open" : "")}
      >
        <small className="eyeline">
          <Layers size={14} /> CARNET DE VOYAGE
        </small>
        <h2>{c.destination || "Mon voyage"}</h2>
        <span className="phase">
          {p?.demo
            ? "Exemple fictif"
            : p?.state === "confirmed"
              ? "Confirmé"
              : p?.state === "review"
                ? "À vérifier"
                : p?.state === "booking"
                  ? "Réservation en cours"
                  : p?.state === "selected"
                    ? "Sélection en cours"
                    : "En préparation"}
        </span>
        <dl>
          <dt>Départ</dt>
          <dd>{c.origin || "À préciser"}</dd>
          <dt>Dates</dt>
          <dd>
            {dates(c.departure_date)} – {dates(c.return_date)}
          </dd>
          <dt>Voyageurs</dt>
          <dd>
            {c.adults || "À préciser"} {c.adults ? "adulte(s)" : ""}
          </dd>
          <dt>Budget</dt>
          <dd>{c.budget ? cash(c.budget, c.currency || "") : "À préciser"}</dd>
        </dl>
        {p && (
          <>
            <div className="bill">
              {(["flight", "hotel"] as const).map((k) => {
                const item = p.selection[k];
                return (
                  <div key={k}>
                    <span>{k === "flight" ? "Vol" : "Hôtel"}</span>
                    <b>{item ? cash(item.amount, item.currency) : "—"}</b>
                    {item && (
                      <button
                        aria-label={"Retirer " + k}
                        onClick={() => pick({ [k]: null })}
                      >
                        <X size={13} />
                      </button>
                    )}
                  </div>
                );
              })}
              <div>
                <strong>Total estimé</strong>
                <strong>
                  {Object.entries(p.totals)
                    .map(([k, v]) => cash(v, k))
                    .join(" + ") || "—"}
                </strong>
              </div>
            </div>
            {!!c.budget && c.currency && p.totals[c.currency] && (
              <p>
                Budget restant ·{" "}
                {cash(c.budget - Number(p.totals[c.currency]), c.currency)}
              </p>
            )}
            {timeline.length > 0 && (
              <ol className="timeline">
                {timeline.map(([label, time]) => (
                  <li key={label}>
                    <small>{label}</small>
                    {time?.replace("T", " · ")}
                  </li>
                ))}
              </ol>
            )}
            {p.bookings?.map((b) => (
              <p key={b.kind}>
                {b.kind === "hotel" ? "Hôtel" : "Vol"} · {b.status}{" "}
                {b.reference}
              </p>
            ))}
            {p.selection.flight &&
              !p.demo &&
              !p.bookings?.some((b) => b.kind === "flight") && (
                <button
                  className="primary"
                  onClick={() => book(p.selection.flight!)}
                >
                  Vérifier le vol <ArrowRight size={15} />
                </button>
              )}
            {p.selection.hotel &&
              !p.demo &&
              !p.bookings?.some((b) => b.kind === "hotel") && (
                <button
                  className="secondary"
                  onClick={() => room(p.selection.hotel!)}
                >
                  Vérifier la chambre <ArrowRight size={15} />
                </button>
              )}
            <TravelMapButton key={p.id} plan={p} />
            <AIGuardianButton key={"guardian-" + p.id} plan={p} />
            <a
              className="underlink"
              href={"/api/plans/" + p.id + "/summary.pdf"}
              download
            >
              <Download size={15} /> Dossier PDF
            </a>
            <a
              className="underlink"
              href={"/api/plans/" + p.id + "/documents.zip"}
              download
            >
              <Download size={15} /> Télécharger mes documents
            </a>
            <button
              className="underlink"
              onClick={async () => {
                try {
                  const x = await post("/plans/" + p.id + "/favorite", {});
                  notify(
                    x.favorite ? "Ajouté aux favoris" : "Retiré des favoris",
                  );
                  qc.invalidateQueries({ queryKey: ["plans"] });
                } catch (e) {
                  notify((e as Error).message);
                }
              }}
            >
              <Heart size={15} /> Favori
            </button>
          </>
        )}
      </aside>
    </main>
  );
}
