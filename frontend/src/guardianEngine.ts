// Biliki AI Guardian — pure, read-only constraint verification.
// No network, LLM, booking, storage or external dependency.
import type { Flight, Hotel } from "./api";

export type GuardianCriteria = {
  origin?: string; destination?: string; departure_date?: string;
  return_date?: string; check_in_date?: string; check_out_date?: string;
  adults?: number; child_ages?: number[]; rooms?: number;
  budget?: number; currency?: string; interests?: string[];
  scope?: "both" | "flights" | "hotels"; one_way?: boolean;
  nonstop?: boolean; morning?: boolean; checked_bag?: boolean;
  cabin_class?: string; refundable_hotel?: boolean;
};
export type GuardianPlan = {
  id: string; revision: number; demo: boolean; criteria: GuardianCriteria;
  inventory: { flights: Flight[]; hotels: Hotel[] };
  selection: { flight?: Flight; hotel?: Hotel };
  packages?: { flight: string; hotel: string }[];
};
export type Pair = { flight?: Flight; hotel?: Hotel };
export type Status = "pass" | "fail" | "unknown";
export type Check = { id: string; label: string; status: Status; detail: string; preference?: boolean };
export type Audit = { checks: Check[]; pass: number; fail: number; unknown: number;
  score: number | null; coverage: number | null; hardFails: number; hardUnknown: number;
  price: Price; pair: Pair };
export type Price = { currency?: string; subtotal: number | null; total: number | null; note: string };
const finite = (x: unknown): number | null => {
  if (typeof x !== "number" && typeof x !== "string") return null;
  if (typeof x === "string" && !x.trim()) return null;
  const n = Number(x); return Number.isFinite(n) && n >= 0 ? n : null;
};
const norm = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
export const money = (v: number, currency?: string) => `${v.toLocaleString("fr-FR", { maximumFractionDigits: 2 })}${currency ? " " + currency : ""}`;
export function scopeOf(c: GuardianCriteria) { return c.scope || "both"; }
const needed = (c: GuardianCriteria) => ({ flight: scopeOf(c) !== "hotels", hotel: scopeOf(c) !== "flights" });
const key = (p: Pair) => JSON.stringify([p.flight?.id || null, p.hotel?.id || null]);
export function priceOf(pair: Pair, c: GuardianCriteria): Price {
  const req = needed(c);
  const items = [req.flight ? pair.flight : undefined, req.hotel ? pair.hotel : undefined].filter((v): v is Flight | Hotel => !!v);
  if (!items.length) return { subtotal: null, total: null, note: "Aucune prestation sélectionnée." };
  const currency = items[0].currency;
  if (!currency || items.some(i => i.currency !== currency)) return { subtotal: null, total: null, note: "Devises distinctes ou absentes : aucun total combiné." };
  const amounts = items.map(i => finite(i.amount));
  if (amounts.some(a => a === null)) return { currency, subtotal: null, total: null, note: "Montant manquant ou invalide." };
  const subtotal = amounts.reduce<number>((s, a) => s + (a ?? 0), 0);
  if ((req.flight && !pair.flight) || (req.hotel && !pair.hotel)) return { currency, subtotal, total: null, note: "Sélection partielle : total incomplet." };
  if (!req.hotel || !pair.hotel) return { currency, subtotal, total: subtotal, note: "Tarif de vol affiché, à revérifier." };
  const fee = finite(pair.hotel.local_fees);
  if (fee === null) return { currency, subtotal, total: null, note: "Frais à payer sur place non renseignés." };
  if (fee > 0 && pair.hotel.local_fees_currency !== currency) return { currency, subtotal, total: null, note: "Frais locaux dans une autre devise ou devise inconnue." };
  return { currency, subtotal, total: subtotal + fee, note: "Tarifs affichés et frais locaux renseignés ; devis final requis." };
}
const groups = [["piscine","pool"],["wifi","wi-fi","internet"],["plage","beach"],["parking","car park"],["spa","wellness"],["petit dejeuner","breakfast"],["vue sur mer","sea view","ocean view"],["centre-ville","city centre","city center","downtown"]];
const contains = (text: string, term: string) => (` ${text.replace(/[^a-z0-9]+/g," ")} `).includes(` ${term.replace(/[^a-z0-9]+/g," ")} `);
export function auditPair(pair: Pair, c: GuardianCriteria, demo = false, now = Date.now()): Audit {
  const checks: Check[] = [];
  const add = (id: string, label: string, status: Status, detail: string, preference = false) => checks.push({id,label,status,detail,preference});
  const match = (id: string, label: string, expected: string | number, actual: string | number | undefined | null) => {
    if (actual === undefined || actual === null || actual === "") add(id,label,"unknown",`Attendu : ${expected} ; donnée absente.`);
    else add(id,label,actual === expected ? "pass" : "fail",`Attendu : ${expected} · Offre : ${actual}`);
  };
  const flag = (id: string,label: string, value: boolean | undefined, yes: string, no: string) => add(id,label,value === undefined ? "unknown" : value ? "pass" : "fail",value === undefined ? "Information non disponible." : value ? yes : no);
  const req = needed(c), f = req.flight ? pair.flight : undefined, h = req.hotel ? pair.hotel : undefined;
  const first = f?.slices?.[0], last = f?.slices?.[f.slices.length - 1];
  const price = priceOf(pair,c);
  if (req.flight) {
    add("flight","Vol demandé",f ? "pass":"unknown",f ? `Offre ${first?.origin || "?"} → ${first?.destination || "?"}` : "Aucun vol dans cette combinaison.");
    // City names and metropolitan IATA codes cannot be independently mapped from the public offer.
    for (const [id,label,expected,actual] of [["origin","Aéroport de départ",c.origin,first?.origin],["destination","Destination aérienne",c.destination,first?.destination]] as const) {
      if (!expected) continue;
      if (actual && norm(expected) === norm(actual)) add(id,label,"pass",`Code ou libellé identique : ${actual}.`);
      else add(id,label,"unknown",`Demandé : ${expected} · Code offre : ${actual || "—"}. Correspondance ville/aéroport non vérifiable ici.`);
    }
    if (c.departure_date) match("departure","Date de départ",c.departure_date,first?.departure?.slice(0,10));
    if (c.return_date && !c.one_way) {
      if (f?.slices?.length === 1) add("return","Date de retour","fail","Le vol proposé ne contient pas de trajet retour.");
      else match("return","Date de retour",c.return_date,f && f.slices.length > 1 ? last?.departure?.slice(0,10) : undefined);
    }
    if (c.one_way) flag("oneway","Aller simple",f?.slices?.length ? f.slices.length === 1 : undefined,"Un seul trajet.","Plusieurs trajets présents.");
    if (c.adults !== undefined) match("passengers","Nombre total de voyageurs",c.adults + (c.child_ages?.length || 0),f?.passenger_count);
    if (c.nonstop) flag("nonstop","Vol sans escale",f?.slices?.length && f.slices.every(s => Number.isInteger(s.stops) && s.stops >= 0) ? f.slices.every(s=>s.stops===0) : undefined,"Tous les trajets sont directs.","Au moins une escale.");
    if (c.checked_bag) flag("bag","Bagage en soute",typeof f?.checked_bag === "boolean" ? f.checked_bag : undefined,"Bagage indiqué comme inclus.","Bagage non indiqué comme inclus.");
    if (c.cabin_class) match("cabin","Classe de voyage",c.cabin_class,f?.cabin);
    if (c.morning) { const hour = first?.departure?.match(/T(\d{2}):/)?.[1]; flag("morning","Départ le matin",hour === undefined ? undefined : +hour >= 5 && +hour < 12,"Départ entre 05 h et 12 h.","Départ hors de la plage demandée."); }
    if (f && !demo && !f.demo) { const t = Date.parse(f.expires_at || ""); flag("expiry","Validité temporelle du vol",Number.isFinite(t) ? t>now : undefined,"Date d’expiration non atteinte.","Offre expirée : relancer la recherche."); }
  }
  if (req.hotel) {
    add("hotel","Hébergement demandé",h ? "pass":"unknown",h ? h.name : "Aucun hôtel dans cette combinaison.");
    const inDate = c.check_in_date || c.departure_date, outDate = c.check_out_date || c.return_date;
    if (inDate) match("checkin","Date d’arrivée à l’hôtel",inDate,h?.check_in_date);
    if (outDate) match("checkout","Date de départ de l’hôtel",outDate,h?.check_out_date);
    if (c.adults !== undefined) match("hoteladults","Adultes à l’hôtel",c.adults,h?.adults);
    if (c.child_ages?.length) add("hotelchildren","Enfants à l’hôtel","unknown","Les âges et l’occupation des enfants ne sont pas exposés dans l’offre publique.");
    if (c.rooms !== undefined) match("rooms","Nombre de chambres",c.rooms,h?.rooms);
    if (c.refundable_hotel) add("refund","Annulation gratuite","unknown","À contrôler dans les conditions du tarif et du devis.");
    for (const [i, pref] of (c.interests || []).entries()) {
      const word = norm(pref); if (!word) continue;
      const synonyms = groups.find(g => g.some(s=>contains(word,s))) || [word];
      const confirmed = h?.amenities?.some(a=>typeof a === "string" && synonyms.some(s=>contains(norm(a),s)));
      add(`pref${i}`,`Préférence : ${pref}`,confirmed ? "pass":"unknown",confirmed ? "Mention trouvée dans les équipements fournisseur." : "Non attestée par les équipements disponibles ; à confirmer.",true);
    }
  }
  if (c.budget !== undefined && finite(c.budget) !== null) {
    const budget = Number(c.budget);
    if (!c.currency || c.currency !== price.currency || price.subtotal === null) add("budget","Budget maximal","unknown",`Budget : ${money(budget,c.currency)}. ${price.note} Aucun taux de change supposé.`);
    else if ((price.total ?? price.subtotal) > budget + 1e-7) add("budget","Budget maximal","fail",`Dépassement ${price.total === null ? "au minimum " : ""}de ${money((price.total ?? price.subtotal)-budget,c.currency)}.`);
    else if (price.total === null) add("budget","Budget maximal","unknown",`Sous-total ${money(price.subtotal,c.currency)} ; ${price.note}`);
    else add("budget","Budget maximal","pass",`Marge estimée : ${money(budget-price.total,c.currency)}.`);
  }
  const pass = checks.filter(x=>x.status==="pass").length, fail = checks.filter(x=>x.status==="fail").length;
  const unknown = checks.length-pass-fail;
  return { checks,pass,fail,unknown,score:pass+fail ? Math.round(100*pass/(pass+fail)):null,
    coverage:checks.length ? Math.round(100*(pass+fail)/checks.length):null,
    hardFails:checks.filter(x=>!x.preference && x.status==="fail").length,
    hardUnknown:checks.filter(x=>!x.preference && x.status==="unknown").length,price,pair };
}
export function candidates(plan: GuardianPlan): Pair[] {
  const req = needed(plan.criteria);
  const fs = req.flight ? (plan.inventory.flights.length ? plan.inventory.flights : [plan.selection.flight]) : [undefined];
  const hs = req.hotel ? (plan.inventory.hotels.length ? plan.inventory.hotels : [plan.selection.hotel]) : [undefined];
  const map = new Map<string,Pair>();
  for (const f of fs) for (const h of hs) if (f || h) { const p={flight:f,hotel:h}; map.set(key(p),p); }
  return [...map.values()];
}
export function baselineFor(plan: GuardianPlan): {pair: Pair; label: string} {
  const req=needed(plan.criteria);
  const selection={flight:req.flight ? plan.selection.flight:undefined,hotel:req.hotel?plan.selection.hotel:undefined};
  if (selection.flight || selection.hotel) return {pair:selection,label:"Sélection actuelle"};
  if (req.flight && req.hotel) for (const p of plan.packages || []) {
    const f=plan.inventory.flights.find(x=>x.id===p.flight),h=plan.inventory.hotels.find(x=>x.id===p.hotel);
    if (f && h) return {pair:{flight:f,hotel:h},label:"Première combinaison proposée (non sélectionnée)"};
  }
  return {pair:candidates(plan)[0] || {},label:"Première offre disponible (non sélectionnée)"};
}
export function alternatives(plan: GuardianPlan, base: Pair, now=Date.now()): Audit[] {
  const original = auditPair(base,plan.criteria,plan.demo,now);
  const priceRank=(a: Audit)=>a.price.currency === (plan.criteria.currency || original.price.currency) ? a.price.total ?? a.price.subtotal ?? Infinity : Infinity;
  const distance=(p: Pair)=>Number(p.flight?.id!==base.flight?.id)+Number(p.hotel?.id!==base.hotel?.id);
  return candidates(plan).filter(p=>key(p)!==key(base)).map(p=>auditPair(p,plan.criteria,plan.demo,now))
    .filter(a=>!a.checks.some(c=>c.id==="expiry"&&c.status==="fail"))
    .sort((a,b)=>a.hardFails-b.hardFails || a.hardUnknown-b.hardUnknown || b.pass-a.pass || distance(a.pair)-distance(b.pair) || (priceRank(a)===priceRank(b)?0:priceRank(a)<priceRank(b)?-1:1));
}
