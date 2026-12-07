/** BilikiFlight — carte en lecture seule, sans appel LLM ni réservation. */
import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Map as MapIcon, X } from "lucide-react";
import { latLngBounds, type LatLngTuple } from "leaflet";
import {
  MapContainer, TileLayer, CircleMarker, Circle, Polyline, Popup, useMap, useMapEvents,
} from "react-leaflet";
import type { Flight, Hotel } from "./api";
import { AIRPORTS } from "./airportCoordinates";
import "leaflet/dist/leaflet.css";
import "./travel-map.css";

type MapPlan = {
  id: string;
  demo: boolean;
  criteria: { origin?: string; destination?: string };
  inventory: { flights: Flight[]; hotels: Hotel[] };
  selection: { flight?: Flight; hotel?: Hotel };
};
type Point = LatLngTuple;
type Airport = { code: string; point: Point };
type Leg = { from: Airport; to: Airport; label: string };
type MappedHotel = { hotel: Hotel; point: Point; distance: number | null };

function numberOrNull(value: unknown): number | null {
  if (typeof value !== "number" && typeof value !== "string") return null;
  if (typeof value === "string" && !value.trim()) return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}
function coordinates(lat: unknown, lon: unknown): Point | null {
  const a = numberOrNull(lat), b = numberOrNull(lon);
  return a !== null && b !== null && Math.abs(a) <= 90 && Math.abs(b) <= 180
    ? [a, b] : null;
}
function airport(code: string): Airport | null {
  const id = String(code || "").trim().toUpperCase();
  const p = AIRPORTS[id];
  const point = p ? coordinates(p[0], p[1]) : null;
  return point ? { code: id, point } : null;
}
function hotelPoint(hotel: Hotel): Point | null {
  return coordinates(hotel.coordinates?.latitude, hotel.coordinates?.longitude);
}
export function distanceKm(a: Point, b: Point): number {
  const rad = Math.PI / 180;
  const dLat = (b[0] - a[0]) * rad;
  const dLon = (b[1] - a[1]) * rad;
  const h = Math.sin(dLat / 2) ** 2 +
    Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.sqrt(Math.max(0, Math.min(1, h))));
}
function money(value: string, currency: string): string {
  const n = numberOrNull(value);
  return n === null ? "Prix non disponible" : `${n.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} ${currency}`;
}
function unique<T extends { id: string }>(rows: T[], selected?: T): T[] {
  const values = selected ? [selected, ...rows] : rows;
  return values.filter((item, index) => values.findIndex(v => v.id === item.id) === index);
}
function flightGeometry(flight?: Flight) {
  const airports = new Map<string, Airport>();
  const missing = new Set<string>();
  const legs: Leg[] = [];
  function add(code: string) {
    const a = airport(code);
    if (a) airports.set(a.code, a);
    else if (code) missing.add(code);
    return a;
  }
  for (const [index, slice] of (flight?.slices || []).entries()) {
    add(slice.origin);
    add(slice.destination);
    const segments = slice.segments?.length ? slice.segments : [slice];
    for (const segment of segments) {
      const from = add(segment.origin), to = add(segment.destination);
      if (from && to) legs.push({ from, to, label: `Trajet ${index + 1}` });
    }
  }
  return { airports: [...airports.values()], legs, missing: [...missing] };
}
// Split an illustrative line at the antimeridian instead of crossing the map.
function lineParts(a: Point, b: Point): Point[][] {
  const delta = b[1] - a[1];
  if (Math.abs(delta) <= 180) return [[a, b]];
  const edge = delta > 180 ? -180 : 180;
  const adjusted = b[1] + (delta > 180 ? -360 : 360);
  const t = adjusted === a[1] ? 0 : (edge - a[1]) / (adjusted - a[1]);
  const lat = a[0] + t * (b[0] - a[0]);
  return [[a, [lat, edge]], [[lat, -edge], b]];
}
function FitMap({ points }: { points: Point[] }) {
  const map = useMap();
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      map.invalidateSize();
      if (points.length === 1) map.setView(points[0], 12);
      else if (points.length > 1) map.fitBounds(latLngBounds(points), { padding: [30, 30], maxZoom: 13 });
    });
    return () => cancelAnimationFrame(frame);
  }, [map, points]);
  return null;
}
function PickPoint({ enabled, onPick }: { enabled: boolean; onPick: (point: Point) => void }) {
  useMapEvents({ click: e => { if (enabled) onPick([e.latlng.lat, ((e.latlng.lng + 180) % 360 + 360) % 360 - 180]); } });
  return null;
}
class MapBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed
      ? <p className="bf-map-notice">La carte est momentanément indisponible. Les offres restent accessibles dans le carnet de voyage.</p>
      : this.props.children;
  }
}

function MapDialog({ plan, onClose }: { plan: MapPlan; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (dialog.current && !dialog.current.open) dialog.current.showModal();
  }, []);
  const flights = useMemo(() => unique(plan.inventory.flights, plan.selection.flight), [plan.inventory.flights, plan.selection.flight]);
  const hotels = useMemo(() => unique(plan.inventory.hotels, plan.selection.hotel), [plan.inventory.hotels, plan.selection.hotel]);
  const [flightId, setFlightId] = useState("");
  const flight = flights.find(f => f.id === flightId) || flights[0];
  const geometry = useMemo(() => flightGeometry(flight), [flight]);
  const arrival = airport(flight?.slices[0]?.destination || "");
  const [custom, setCustom] = useState<Point | null>(null);
  const [picking, setPicking] = useState(false);
  const [radius, setRadius] = useState(0);
  const [currency, setCurrency] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [view, setView] = useState<"trip" | "hotels">(flights.length ? "trip" : "hotels");
  const [tilesFailed, setTilesFailed] = useState(false);
  const rawHotels = useMemo(() => hotels.flatMap(hotel => {
    const point = hotelPoint(hotel);
    return point ? [{ hotel, point }] : [];
  }), [hotels]);
  const selectedPoint = plan.selection.hotel ? hotelPoint(plan.selection.hotel) : null;
  const refLat = custom?.[0] ?? arrival?.point[0] ?? selectedPoint?.[0] ?? null;
  const refLon = custom?.[1] ?? arrival?.point[1] ?? selectedPoint?.[1] ?? null;
  const reference = useMemo<Point | null>(() => refLat !== null && refLon !== null ? [refLat, refLon] : null, [refLat, refLon]);
  const refLabel = custom ? "Point choisi sur la carte" : arrival ? `Aéroport ${arrival.code}` : selectedPoint ? "Hôtel sélectionné" : "Aucun point de référence";
  const currencies = useMemo(() => [...new Set(hotels.map(h => h.currency).filter(Boolean))].sort(), [hotels]);
  const limit = numberOrNull(maxPrice);
  const shown = useMemo<MappedHotel[]>(() => rawHotels.map(row => ({
    ...row, distance: reference ? distanceKm(reference, row.point) : null,
  })).filter(row => {
    if (currency && row.hotel.currency !== currency) return false;
    if (currency && limit !== null) {
      const price = numberOrNull(row.hotel.amount);
      if (price === null || price > limit) return false;
    }
    return !radius || !reference || (row.distance !== null && row.distance <= radius);
  }).sort((a, b) => (a.distance ?? Infinity) - (b.distance ?? Infinity)), [rawHotels, reference, currency, limit, radius]);
  const points = useMemo<Point[]>(() => {
    const hp = shown.map(h => h.point);
    const ap = geometry.airports.map(a => a.point);
    if (view === "hotels") return hp.length ? [...hp, ...(reference ? [reference] : [])] : reference ? [reference] : ap;
    return [...ap, ...hp, ...(reference ? [reference] : [])];
  }, [view, shown, geometry, reference]);

  return (
    <dialog ref={dialog} className="bf-map-dialog" aria-label="Explorer mon voyage" onCancel={e => { e.preventDefault(); onClose(); }} onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      <header className="bf-map-header">
        <div><small>BILIKI · TRAVEL MAP</small><h2>Explorer mon voyage</h2><p>{plan.criteria.origin || "Départ à préciser"} → {plan.criteria.destination || "Destination à préciser"}</p></div>
        <button type="button" className="bf-map-close" onClick={onClose} aria-label="Fermer la carte"><X size={22} /></button>
      </header>
      {plan.demo && <p className="bf-map-notice">Démonstration : les offres et tarifs de ce dossier sont fictifs.</p>}
      <div className="bf-map-layout">
        <section className="bf-map-main">
          <div className="bf-map-tabs" aria-label="Vue de la carte">
            <button type="button" aria-pressed={view === "trip"} onClick={() => { setView("trip"); setPicking(false); }}>Trajet complet</button>
            <button type="button" aria-pressed={view === "hotels"} onClick={() => setView("hotels")}>Hôtels</button>
          </div>
          <MapBoundary>
            <MapContainer center={[30, 0]} zoom={2} scrollWheelZoom className="bf-map-canvas" minZoom={2}>
              <TileLayer url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" maxZoom={19} attribution={'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'} eventHandlers={{ tileerror: () => setTilesFailed(true), tileload: () => setTilesFailed(false) }} />
              <FitMap points={points} />
              <PickPoint enabled={picking} onPick={point => { setCustom(point); setPicking(false); }} />
              {view === "trip" && geometry.legs.flatMap((leg, i) => lineParts(leg.from.point, leg.to.point).map((part, j) => (
                <Polyline key={`${i}-${j}`} positions={part} pathOptions={{ color: "#2659da", weight: 3, dashArray: "7 8" }}><Popup>{leg.label} : {leg.from.code} → {leg.to.code}<br />Liaison indicative, pas une trajectoire réelle.</Popup></Polyline>
              )))}
              {view === "trip" && geometry.airports.map(a => (
                <CircleMarker key={a.code} center={a.point} radius={9} pathOptions={{ color: "white", weight: 2, fillColor: "#2659da", fillOpacity: 1 }}><Popup><strong>Aéroport {a.code}</strong><br />Coordonnées OurAirports</Popup></CircleMarker>
              ))}
              {reference && radius > 0 && <Circle center={reference} radius={radius * 1000} pathOptions={{ color: "#64748b", weight: 1, fillOpacity: 0.08 }} />}
              {reference && <CircleMarker center={reference} radius={6} pathOptions={{ color: "#0e7490", weight: 2, fillColor: "#fff", fillOpacity: 1 }}><Popup>{refLabel}</Popup></CircleMarker>}
              {shown.map(({ hotel, point, distance }) => (
                <CircleMarker key={hotel.id} center={point} radius={hotel.id === plan.selection.hotel?.id ? 11 : 8} pathOptions={{ color: "white", weight: 2, fillColor: hotel.id === plan.selection.hotel?.id ? "#d97706" : "#087c68", fillOpacity: 1 }}>
                  <Popup><strong>{hotel.name}</strong><br />{hotel.address}<br />Séjour : {money(hotel.amount, hotel.currency)}{distance !== null && <><br />{distance.toFixed(1)} km à vol d’oiseau</>}{hotel.id === plan.selection.hotel?.id && <><br />Hôtel sélectionné</>}</Popup>
                </CircleMarker>
              ))}
            </MapContainer>
          </MapBoundary>
          {tilesFailed && <p className="bf-map-notice">Le fond cartographique est temporairement inaccessible.</p>}
          {!points.length && <p className="bf-map-notice">Aucune coordonnée exploitable pour ce dossier. Les offres sans position ne sont pas inventées.</p>}
          <div className="bf-map-legend"><span><i className="airport" /> Aéroport / liaison indicative</span><span><i className="hotel" /> Hôtel</span><span><i className="selected" /> Hôtel sélectionné</span></div>
        </section>
        <aside className="bf-map-panel">
          <h3>Analyse géographique</h3>
          {flights.length > 0 && <label>Vol à visualiser<select value={flight?.id || ""} onChange={e => setFlightId(e.target.value)}>{flights.map((f, i) => <option key={f.id} value={f.id}>{f.id === plan.selection.flight?.id ? "Sélectionné · " : `Offre ${i + 1} · `}{f.slices[0]?.origin} → {f.slices[0]?.destination} · {money(f.amount, f.currency)}</option>)}</select></label>}
          <p className="bf-map-hint">Référence : <strong>{refLabel}</strong></p>
          <div className="bf-map-tabs"><button type="button" aria-pressed={picking} onClick={() => { setView("hotels"); setPicking(!picking); }}>{picking ? "Cliquez sur la carte…" : "Choisir un point"}</button>{custom && <button type="button" onClick={() => { setCustom(null); setPicking(false); }}>Réinitialiser</button>}</div>
          <label>Rayon : {radius ? `${radius} km` : "Tous les hôtels"}<input type="range" min={0} max={100} step={1} value={radius} disabled={!reference} onChange={e => setRadius(Number(e.target.value))} /></label>
          <label>Devise<select value={currency} onChange={e => { setCurrency(e.target.value); setMaxPrice(""); }}><option value="">Toutes les devises</option>{currencies.map(cur => <option key={cur}>{cur}</option>)}</select></label>
          <label>Prix total maximal du séjour<input type="number" min={0} step="any" value={maxPrice} disabled={!currency} placeholder={currency ? `Montant en ${currency}` : "Choisir une devise"} onChange={e => setMaxPrice(e.target.value)} /></label>
          <h3>{shown.length} hôtel(s) sur la carte</h3>
          <p className="bf-map-hint">{hotels.length - rawHotels.length} offre(s) sans coordonnées. Distances à vol d’oiseau, sans estimation de trajet routier.</p>
          {geometry.missing.length > 0 && <p className="bf-map-hint">Aéroports non localisés : {geometry.missing.join(", ")}.</p>}
          <div className="bf-map-list">
            {!shown.length && <p>Aucun hôtel géolocalisé ne correspond aux filtres.</p>}
            {shown.map(({ hotel, point, distance }) => <article key={hotel.id}><strong>{hotel.name}</strong><span>{money(hotel.amount, hotel.currency)} · séjour{hotel.sandbox ? " · sandbox" : ""}</span>{distance !== null && <span>{distance.toFixed(1)} km du point de référence</span>}<a href={`https://www.openstreetmap.org/?mlat=${point[0]}&mlon=${point[1]}#map=16/${point[0]}/${point[1]}`} target="_blank" rel="noreferrer">Ouvrir sur OpenStreetMap ↗</a></article>)}
          </div>
        </aside>
      </div>
      <footer className="bf-map-footer">Visualisation en lecture seule · aucun achat ni modification de la sélection · coordonnées hôtels : Nuitée ; aéroports : OurAirports.</footer>
    </dialog>
  );
}

export function TravelMapButton({ plan }: { plan: MapPlan }) {
  const [open, setOpen] = useState(false);
  return <><button type="button" className="bf-map-launch" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(value => !value)}><MapIcon size={17} /> Explorer mon voyage</button>{open && createPortal(<MapBoundary><MapDialog plan={plan} onClose={() => setOpen(false)} /></MapBoundary>, document.body)}</>;
}
