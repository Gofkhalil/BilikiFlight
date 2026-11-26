export type BookingField = "given_name" | "family_name" | "birth_date" | "phone" | "gender";
export type User = {
  booking_missing: Record<"flight" | "hotel", BookingField[]>;
  admin?: boolean;
  id: string;
  email: string;
  full_name: string;
  phone: string;
  birth_date: string;
  gender: string;
  nationality: string;
  home_airport: string;
  preferences: Record<string, unknown>;
};
export type Traveler = {
  id: string;
  given_name: string;
  family_name: string;
  born_on: string;
  gender: string;
  email: string;
  phone_number: string;
  passport_country: string;
  has_passport: boolean;
};
export type Consent = {
  version: string;
  allow_search: boolean;
  allow_book: boolean;
  allow_saved_payment: boolean;
  payment_limit_minor: number;
  payment_currency: string;
  accepted_at: string;
};
export type FlightSlice = {
  origin: string;
  destination: string;
  departure: string;
  arrival: string;
  stops: number;
  duration: string;
  carrier: string;
  segments: {
    carrier: string;
    flight: string;
    origin: string;
    destination: string;
  }[];
};
export type Flight = {
  demo?: boolean;
  checked_bag?: boolean;
  cabin?: string;
  fare_conditions?: Record<string, unknown>;
  kind: "flight";
  id: string;
  amount: string;
  currency: string;
  expires_at: string;
  slices: FlightSlice[];
  passenger_count: number;
  conditions: string;
};
export type Hotel = {
  sandbox?: boolean;
  demo?: boolean;
  description?: string;
  amenities?: string[];
  matches?: string[];
  nightly?: string;
  coordinates?: { latitude: number; longitude: number };
  local_fees?: string;
  local_fees_currency?: string;
  kind: "hotel";
  id: string;
  name: string;
  amount: string;
  currency: string;
  rating: number;
  review_score: number;
  address: string;
  photo: string | null;
  note: string;
  check_in_date?: string;
  check_out_date?: string;
  rooms?: number;
  adults?: number;
};
export type ResultCard = Flight | Hotel;
export type Message = {
  id?: string;
  role: "user" | "assistant";
  content: string;
  cards?: ResultCard[];
};
export type Conversation = { id: string; title: string; created_at: string };
export type Booking = {
  id: string;
  offer_id: string;
  status: string;
  amount_minor: number;
  currency: string;
  booking_reference: string | null;
  duffel_order_id: string | null;
  failure_reason: string;
  created_at: string;
};

export function csrfToken() {
  return decodeURIComponent(
    document.cookie
      .split("; ")
      .find((c) => c.startsWith("bf_csrf="))
      ?.split("=")[1] || "",
  );
}
export async function api<T = any>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((options.headers as Record<string, string>) || {}),
  };
  if (!["GET", "HEAD", "OPTIONS"].includes(method))
    headers["X-CSRF-Token"] = csrfToken();
  let response: Response;
  try {
    response = await fetch("/api" + path, {
      ...options,
      headers,
      credentials: "include",
    });
  } catch {
    throw new Error(
      "Connexion au serveur impossible. Démarre le backend FastAPI sur le port 8000.",
    );
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = body?.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : detail
          ? Array.isArray(detail)
            ? detail
                .map((e) => e.loc?.slice(1).join(".") + " · " + e.msg)
                .join(" / ")
            : "Données non valides."
          : `Erreur HTTP ${response.status}`,
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}
export const post = <T = any>(path: string, data: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(data) });
export const put = <T = any>(path: string, data: unknown) =>
  api<T>(path, { method: "PUT", body: JSON.stringify(data) });
export const del = <T = any>(path: string) =>
  api<T>(path, { method: "DELETE" });
export type HotelRate = {
  id: string;
  search_result_id: string;
  room_name: string;
  name: string;
  amount: string;
  currency: string;
  payment_type: string;
  due_at_accommodation_amount?: string;
  quantity_available?: number;
  cancellation_timeline?: {
    before?: string;
    refund_amount?: string;
    currency?: string;
  }[];
  board_type?: string;
  conditions?: { title: string; description: string }[];
};
export type HotelQuote = {
  guest_nationality?: string;
  due_at_accommodation_currency?: string;
  id: string;
  rate_id: string;
  amount: string;
  currency: string;
  hotel_name: string;
  check_in_date: string;
  check_out_date: string;
  expires_at: string;
  rooms: number;
  guests: { type: string }[];
  due_at_accommodation_amount?: string;
  rate_payment_type: string;
  notice: string;
  cancellation_timeline?: {
    before?: string;
    refund_amount?: string;
    currency?: string;
  }[];
  conditions?: { title: string; description: string }[];
};
export type HotelBooking = {
  id: string;
  kind: "hotel";
  quote_id: string;
  status: string;
  amount_minor: number;
  currency: string;
  booking_reference: string | null;
  duffel_booking_id: string | null;
  failure_reason: string;
  created_at: string;
  hotel: HotelQuote;
};