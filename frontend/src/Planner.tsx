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
      <div className="result-head">
        <Plane size={16} />
        {sl?.carrier}
      </div>
      <h4>
        {sl?.origin} → {sl?.destination}
      </h4>
      <p>
        {sl?.departure.slice(0, 10)} · {sl?.departure.slice(11, 16)} ·{" "}
        {sl?.stops ? sl.stops + " escale(s)" : "Direct"}
      </p>
      <b>{cash(f.amount, f.currency)}</b>
      <small>
        {" "}
        {f.slices.length > 1 ? "aller-retour" : "aller simple"} · tous les
        voyageurs
      </small>
      <details>
        <summary>Détails du vol</summary>
        {f.slices.map((s, i) => (
          <p key={i}>
            {s.origin} → {s.destination} · {s.departure} · {s.duration} ·{" "}
            {s.carrier}
          </p>
        ))}
        <p>
          Classe {f.cabin || "non communiquée"} · Bagage en soute{" "}
          {f.checked_bag ? "inclus sur tous les segments" : "à vérifier"}.
        </p>
        {f.expires_at && <small>Expiration {f.expires_at}</small>}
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
    [pending, setPending] = useState("");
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
  useEffect(() => {
    if (initial) {
      setDraft(initial);
    }
  }, [initial]);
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
                : "Conseiller de voyage · LM Studio"}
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
              <div className="inline-results">
                {p.inventory.flights.map((f) => (
                  <article className="choice" key={f.id}>
                    <FlightChoice f={f} />
                    <button onClick={() => pick({ flight: f.id })}>
                      {p.selection.flight?.id === f.id
                        ? "Vol sélectionné"
                        : "Ajouter le vol"}
                      <Plus size={15} />
                    </button>
                  </article>
                ))}
              </div>
              <div className="inline-results">
                {p.inventory.hotels.map((h) => (
                  <article className="choice" key={h.id}>
                    {h.photo && (
                      <img src={h.photo} alt={h.name} loading="lazy" />
                    )}
                    <div className="result-head">
                      <HotelIcon size={15} />
                      {h.address}
                    </div>
                    <h4>{h.name}</h4>
                    <b>{cash(h.amount, h.currency)}</b>
                    <HotelFacts hotel={h} />
                    {h.matches?.length ? (
                      <p>Correspond à votre demande · {h.matches.join(", ")}</p>
                    ) : null}
                    <button onClick={() => pick({ hotel: h.id })}>
                      {p.selection.hotel?.id === h.id
                        ? "Hôtel sélectionné"
                        : "Ajouter l’hôtel"}
                      <Plus size={15} />
                    </button>
                    {!p.demo && (
                      <button onClick={() => room(h)}>
                        Voir les chambres <ArrowRight size={14} />
                      </button>
                    )}
                  </article>
                ))}
              </div>
              <Comparison hotels={p.inventory.hotels} />
              {p.packages.length > 0 && (
                <section className="packs">
                  <h3>Vol + hôtel</h3>
                  <p>
                    Deux prestations distinctes. Total estimé avant vérification
                    du vol et de la chambre.
                  </p>
                  {p.packages.map((pack) => (
                    <article key={pack.name}>
                      <div>
                        <small>{pack.name}</small>
                        <strong>{cash(pack.total, pack.currency)}</strong>
                        <p>{pack.explanation}</p>
                        <small>
                          {Number(pack.price_difference) > 0
                            ? "+" +
                              cash(pack.price_difference, pack.currency) +
                              " par rapport au moins cher"
                            : "Prix le plus bas des combinaisons comparées"}
                          {pack.duration_minutes
                            ? " · " +
                              Math.floor(pack.duration_minutes / 60) +
                              " h " +
                              (pack.duration_minutes % 60) +
                              " min de vol sur le trajet complet"
                            : ""}
                          {pack.bag ? " · bagage inclus" : ""}
                        </small>
                        {pack.matches.length > 0 && (
                          <small>
                            Équipements demandés · {pack.matches.join(", ")}
                          </small>
                        )}
                        {pack.local_fees != null && (
                          <small>
                            Frais indiqués sur place ·{" "}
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
                            ·{" "}
                            {cash(
                              Math.abs(Number(pack.remaining)),
                              pack.currency,
                            )}
                          </small>
                        )}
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
              Ouvrir une conversation avec LM Studio <ArrowRight size={15} />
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
