import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Compass, Menu, Plane, UserRound, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  Link,
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import {
  Diagnostics,
  History,
  Mandates,
  Notifications,
  Payments,
  Settings,
} from "./AccountExtras";
import { Auth } from "./Auth";
import { Home } from "./Home";
import { HotelBookingModal, HotelsPage } from "./HotelExperience";
import { Planner } from "./Planner";
import {
  Account,
  BookingModal,
  DEFAULT_SEARCH,
  FlightCard,
  SearchBar,
  Trips,
} from "./ReservationViews";
import {
  api,
  post,
  type Booking,
  type Consent,
  type Flight,
  type Hotel,
  type HotelBooking,
  type Traveler,
  type User,
} from "./api";

function Flights({
  allow,
  book,
}: {
  allow: boolean;
  book: (f: Flight) => void;
}) {
  const [query, setQuery] = useState(DEFAULT_SEARCH),
    [rows, setRows] = useState<Flight[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [searched, setSearched] = useState(false),
    [sort, setSort] = useState("price"),
    [direct, setDirect] = useState(false),
    [bag, setBag] = useState(false),
    [ages, setAges] = useState(""),
    [via, setVia] = useState(""),
    [date, setDate] = useState("");
  async function search() {
    setError("");
    setBusy(true);
    setRows([]);
    try {
      const r = await post("/flights/search", {
        ...query,
        return_date: via ? null : query.return_date || null,
        child_ages: ages.trim() ? ages.split(",").map(Number) : [],
        via: via
          ? [
              {
                origin: query.destination,
                destination: via,
                departure_date: date,
              },
            ]
          : [],
      });
      setRows(r.results);
      setSearched(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const duration = (f: Flight) =>
    f.slices.reduce((sum, s) => {
      const m = /P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?/.exec(s.duration);
      return (
        sum +
        (m
          ? Number(m[1] || 0) * 1440 +
            Number(m[2] || 0) * 60 +
            Number(m[3] || 0)
          : 1e6)
      );
    }, 0);
  const shown = rows
    .filter(
      (f) =>
        (!direct || f.slices.every((s) => s.stops === 0)) &&
        (!bag || f.checked_bag),
    )
    .sort((a, b) =>
      sort === "time"
        ? duration(a) - duration(b)
        : a.currency.localeCompare(b.currency) ||
          Number(a.amount) - Number(b.amount),
    );
  return (
    <main className="page-inner workpage">
      <small className="eyeline">DUFFEL FLIGHTS</small>
      <h1>
        Explorer les <em>vols.</em>
      </h1>
      {!allow && (
        <p className="notice-soft">
          Activez la recherche dans{" "}
          <Link to="/account/contract">Mon contrat</Link>.
        </p>
      )}
      <SearchBar
        query={query}
        setQuery={setQuery}
        onSearch={search}
        busy={busy || !allow}
      />
      <details className="compare">
        <summary>Classe, enfants et multi-destinations</summary>
        <div className="line-fields">
          <label>
            Classe
            <select
              value={query.cabin_class}
              onChange={(e) =>
                setQuery({ ...query, cabin_class: e.target.value })
              }
            >
              {["economy", "premium_economy", "business", "first"].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          <label>
            Âges des enfants, séparés par des virgules
            <input
              value={ages}
              onChange={(e) => setAges(e.target.value)}
              placeholder="4, 8"
            />
          </label>
          <label>
            Destination suivante
            <input value={via} onChange={(e) => setVia(e.target.value)} />
          </label>
          {via && (
            <label>
              Date du second vol
              <input
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
              />
            </label>
          )}
        </div>
      </details>
      {error && (
        <p className="error-inline" role="alert">
          {error}
        </p>
      )}
      {busy && <p role="status">Recherche chez les compagnies…</p>}
      {rows.length > 0 && (
        <div className="line-fields">
          <label>
            Trier
            <select value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="price">Par devise puis prix</option>
              <option value="time">Le plus rapide</option>
            </select>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={direct}
              onChange={(e) => setDirect(e.target.checked)}
            />
            Vols directs
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={bag}
              onChange={(e) => setBag(e.target.checked)}
            />
            Bagage inclus
          </label>
        </div>
      )}
      <div className="flight-results">
        {shown.map((f) => (
          <FlightCard key={f.id} item={f} onBook={book} />
        ))}
      </div>
      {searched && !shown.length && <p>Aucune offre pour ces critères.</p>}
    </main>
  );
}
function AccountSection({
  children,
  notify,
}: {
  children: React.ReactNode;
  notify: (s: string) => void;
}) {
  const { section = "profile" } = useParams();
  return (
    <div className={"account-single show-" + section}>
      <nav className="subtabs">
        {[
          ["profile", "Profil"],
          ["travelers", "Voyageurs"],
          ["contract", "Contrat"],
          ["cards", "Cartes"],
          ["/settings", "Préférences"],
        ].map(([k, v]) => (
          <NavLink key={k} to={k.startsWith("/") ? k : "/account/" + k}>
            {v}
          </NavLink>
        ))}
      </nav>
      {children}
      {section === "cards" && <Payments notify={notify} />}
      {section === "contract" && (
        <div className="page-inner">
          <History />
          <Mandates />
        </div>
      )}
    </div>
  );
}
function Dossiers({
  onlyFavorites = false,
  wallet = false,
}: {
  onlyFavorites?: boolean;
  wallet?: boolean;
}) {
  const q = useQuery({
    queryKey: ["plans"],
    queryFn: () => api<any[]>("/plans"),
  });
  const list = (q.data || []).filter((x) => !onlyFavorites || x.favorite);
  return (
    <section className="page-inner workpage">
      <h1>
        {onlyFavorites
          ? "Mes favoris"
          : wallet
            ? "Mon portefeuille"
            : "Mes voyages"}
      </h1>
      <h2>{wallet ? "Dossiers téléchargeables" : "Voyages en préparation"}</h2>
      {q.error && <p className="error-inline">{q.error.message}</p>}
      {!list.length && (
        <p>
          {onlyFavorites
            ? "Les voyages marqués d’un cœur dans le carnet apparaissent ici."
            : "Vos projets de voyage apparaîtront ici."}{" "}
          <Link className="underlink" to="/assistant">
            Ouvrir l’assistant
          </Link>
        </p>
      )}
      <div className="dossier-list">
        {list.map((x) => (
          <article key={x.id}>
            <Compass size={20} />
            <span>
              <strong>{x.criteria.destination || x.title}</strong>
              <small>
                {x.criteria.demo ? "Démonstration · " : ""}
                {x.criteria.origin || "Départ à préciser"} ·{" "}
                {x.criteria.departure_date || "Dates à préciser"}
              </small>
            </span>
            <Link to={"/assistant/" + x.id}>Reprendre</Link>
            <a href={"/api/plans/" + x.id + "/summary.pdf"} download>
              PDF ↓
            </a>
            {wallet && (
              <a href={"/api/plans/" + x.id + "/documents.zip"} download>
                Dossier ZIP ↓
              </a>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}
export default function App() {
  const nav = useNavigate(),
    loc = useLocation(),
    qc = useQueryClient();
  const [menu, setMenu] = useState(false),
    [toast, setToast] = useState(""),
    [flight, setFlight] = useState<Flight | null>(null),
    [hotel, setHotel] = useState<Hotel | null>(null),
    [seed, setSeed] = useState(""),
    [target, setTarget] = useState("");
  const toastTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => api<User>("/auth/me"),
    retry: false,
  });
  const user = me.data;
  const consent = useQuery({
    queryKey: ["consent", user?.id],
    queryFn: () => api<Consent | null>("/consent"),
    enabled: !!user,
  });
  const travelers = useQuery({
    queryKey: ["travelers", user?.id],
    queryFn: () => api<Traveler[]>("/travelers"),
    enabled: !!user,
  });
  const bookings = useQuery({
    queryKey: ["bookings", user?.id],
    queryFn: () => api<Booking[]>("/bookings"),
    enabled: !!user && ["/trips", "/wallet"].includes(loc.pathname),
  });
  const hotels = useQuery({
    queryKey: ["hotel-bookings", user?.id],
    queryFn: () => api<HotelBooking[]>("/hotels/bookings"),
    enabled: !!user && ["/trips", "/wallet"].includes(loc.pathname),
  });
  function notify(s: string) {
    setToast(s);
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(""), 6500);
  }
  useEffect(() => {
    setMenu(false);
    window.scrollTo(0, 0);
  }, [loc.pathname]);
  async function demo() {
    if (!user) {
      setTarget("/demo");
      nav("/register");
      return;
    }
    try {
      const x = await post("/demo", {});
      qc.invalidateQueries({ queryKey: ["conversations"] });
      qc.invalidateQueries({ queryKey: ["plans"] });
      nav("/assistant/" + x.id);
    } catch (e) {
      notify((e as Error).message);
    }
  }
  function start(s: string) {
    setSeed(s);
    if (!user) {
      setTarget("/assistant");
      nav("/register");
    } else nav("/assistant");
  }
  function cleared() {
    qc.clear();
    setFlight(null);
    setHotel(null);
    setSeed("");
    setTarget("");
    nav("/");
  }
  async function logout() {
    try {
      await post("/auth/logout", {});
      cleared();
    } catch (e) {
      notify((e as Error).message);
    }
  }
  const authPaths = ["/login", "/register", "/forgot", "/reset"];
  const guard = (el: React.ReactNode) =>
    me.isLoading ? (
      <div className="narrow">Ouverture de votre espace…</div>
    ) : user ? (
      el
    ) : (
      <Navigate to="/login" replace state={{ from: loc.pathname }} />
    );
  const trips = (
    <Trips bookings={bookings.data || []} hotels={hotels.data || []} />
  );
  return (
    <>
      <header className="topbar">
        <Link className="brand-v3" to="/">
          <span>
            <Plane size={20} />
          </span>
          Biliki<span>Flight</span>
        </Link>
        <nav className={menu ? "open" : ""}>
          {[
            ["/", "Explorer"],
            ["/assistant", "Assistant IA"],
            ["/flights", "Vols"],
            ["/hotels", "Hôtels"],
            ["/trips", "Mes voyages"],
          ].map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"}>
              {label}
            </NavLink>
          ))}
          {user && (
            <>
              <NavLink to="/wallet">Documents</NavLink>
              {user.admin && <NavLink to="/admin">Diagnostic</NavLink>}
            </>
          )}
        </nav>
        <div className="nav-end">
          {user ? (
            <>
              <Link className="account-link" to="/account/profile">
                <UserRound size={15} />
                {user.full_name.split(" ")[0]}
              </Link>
              <button className="exit-link" onClick={logout}>
                Déconnexion
              </button>
            </>
          ) : (
            <Link className="account-link" to="/login">
              <UserRound size={15} />
              Connexion
            </Link>
          )}
          <button
            className="nav-menu"
            aria-label="Menu de navigation"
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>
      </header>
      <Routes>
        <Route path="/" element={<Home start={start} demo={demo} />} />
        {authPaths.map((path) => (
          <Route
            key={path}
            path={path}
            element={
              <Auth
                key={path}
                onDone={async (u) => {
                  qc.clear();
                  qc.setQueryData(["me"], u);
                  const next = target || loc.state?.from || "/assistant";
                  setTarget("");
                  if (next === "/demo") {
                    try {
                      const d = await post("/demo", {});
                      nav("/assistant/" + d.id);
                    } catch (e) {
                      notify((e as Error).message);
                      nav("/assistant");
                    }
                  } else nav(next);
                }}
              />
            }
          />
        ))}
        <Route
          path="/assistant/:cid?"
          element={guard(
            <Planner
              allow={!!consent.data?.allow_search}
              initial={seed}
              consume={() => setSeed("")}
              book={setFlight}
              room={setHotel}
              notify={notify}
              demo={demo}
            />,
          )}
        />
        <Route
          path="/flights"
          element={guard(
            <Flights allow={!!consent.data?.allow_search} book={setFlight} />,
          )}
        />
        <Route
          path="/hotels"
          element={guard(
            <HotelsPage
              demo={demo}
              hasAccount={!!user}
              allowSearch={!!consent.data?.allow_search}
              onSelect={setHotel}
              notify={notify}
            />,
          )}
        />
        <Route
          path="/account/:section?"
          element={guard(
            user &&
              (consent.isLoading ? (
                <div className="narrow">Chargement du mandat…</div>
              ) : (
                <AccountSection notify={notify}>
                  <Account
                    key={user.id + "-" + (consent.data?.accepted_at || "")}
                    user={user}
                    consent={consent.data || null}
                    onUserChange={(u) => qc.setQueryData(["me"], u)}
                    onConsentChange={() => {
                      consent.refetch();
                      qc.invalidateQueries({ queryKey: ["consent-history"] });
                    }}
                    travelers={travelers.data || []}
                    refreshTravelers={() => travelers.refetch()}
                    notify={notify}
                  />
                </AccountSection>
              )),
          )}
        />
        <Route
          path="/settings"
          element={guard(
            user && (
              <Settings
                user={user}
                logout={cleared}
                notify={(s) => {
                  notify(s);
                  me.refetch();
                }}
              />
            ),
          )}
        />
        <Route
          path="/trips"
          element={guard(
            <>
              <Dossiers />
              {trips}
            </>,
          )}
        />
        <Route
          path="/wallet"
          element={guard(
            <>
              <Dossiers wallet />
              {trips}
            </>,
          )}
        />
        <Route path="/favorites" element={guard(<Dossiers onlyFavorites />)} />
        <Route path="/notifications" element={guard(<Notifications />)} />
        <Route path="/admin" element={guard(<Diagnostics />)} />
        <Route
          path="*"
          element={
            <main className="narrow">
              <h1>Page introuvable</h1>
              <Link to="/">Revenir à l’accueil</Link>
            </main>
          }
        />
      </Routes>
      {!loc.pathname.startsWith("/assistant") && (
        <footer className="footer-v3">
          <Link to="/" className="brand-v3">
            BilikiFlight
          </Link>
          <span>Parlez de votre voyage. BilikiFlight s’occupe du reste.</span>
          <Link to="/account/contract">Mandat & confidentialité ↗</Link>
        </footer>
      )}
      {flight && user && (
        <BookingModal
          flight={flight}
          user={user}
          close={() => {
            setFlight(null);
            bookings.refetch();
            qc.invalidateQueries({ queryKey: ["plan"] });
          }}
          consent={consent.data || null}
          travelers={travelers.data || []}
          notify={notify}
        />
      )}
      {hotel && user && (
        <HotelBookingModal
          hotel={hotel}
          user={user}
          close={() => {
            setHotel(null);
            hotels.refetch();
            qc.invalidateQueries({ queryKey: ["plan"] });
          }}
          consent={consent.data || null}
          travelers={travelers.data || []}
          notify={notify}
        />
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
          <button onClick={() => setToast("")} aria-label="Fermer">
            <X size={15} />
          </button>
        </div>
      )}
    </>
  );
}