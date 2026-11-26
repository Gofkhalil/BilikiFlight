import { useState } from "react";
import type { Hotel } from "./api";

export function HotelFacts({ hotel: h }: { hotel: Hotel }) {
  const coords = h.coordinates;
  return (
    <div className="facts">
      {h.description && (
        <details>
          <summary>Description</summary>
          <p>{h.description}</p>
        </details>
      )}
      {h.amenities?.length ? <p>{h.amenities.join(" · ")}</p> : null}
      {h.nightly && (
        <small>
          {h.nightly} {h.currency} / nuit en moyenne
        </small>
      )}
      {coords &&
        Number.isFinite(coords.latitude) &&
        Number.isFinite(coords.longitude) && (
          <a
            href={`https://www.openstreetmap.org/?mlat=${coords.latitude}&mlon=${coords.longitude}#map=16/${coords.latitude}/${coords.longitude}`}
            target="_blank"
            rel="noreferrer"
          >
            Voir sur la carte ↗
          </a>
        )}
    </div>
  );
}
export function Comparison({ hotels }: { hotels: Hotel[] }) {
  const [first, setFirst] = useState(""),
    [second, setSecond] = useState("");
  if (hotels.length < 2) return null;
  const a = hotels.find((h) => h.id === first) || hotels[0];
  const b =
    hotels.find((h) => h.id === second && h.id !== a.id) ||
    hotels.find((h) => h.id !== a.id)!;
  const details = (h: Hotel) => [
    h.address,
    h.amount ? h.amount + " " + h.currency : "Non communiqué",
    h.nightly ? h.nightly + " " + h.currency : "Non communiqué",
    h.amenities?.join(", ") || "Non communiqué",
    h.matches?.join(", ") || "Aucun critère documenté",
    h.local_fees != null
      ? h.local_fees + " " + (h.local_fees_currency || h.currency)
      : "À vérifier au devis",
  ];
  return (
    <details className="compare">
      <summary>Comparer deux hôtels</summary>
      <div className="compare-scroll">
        <table>
          <thead>
            <tr>
              <th>Votre comparaison</th>
              {[a, b].map((h, i) => (
                <th key={i}>
                  <select
                    aria-label={i ? "Deuxième hôtel" : "Premier hôtel"}
                    value={h.id}
                    onChange={(e) => (i ? setSecond : setFirst)(e.target.value)}
                  >
                    {hotels
                      .filter((x) => !i || x.id !== a.id)
                      .map((x) => (
                        <option value={x.id} key={x.id}>
                          {x.name}
                        </option>
                      ))}
                  </select>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[
              "Adresse",
              "Séjour",
              "Par nuit",
              "Équipements",
              "Vos préférences",
              "Frais sur place",
            ].map((label, i) => (
              <tr key={label}>
                <th>{label}</th>
                <td>{details(a)[i]}</td>
                <td>{details(b)[i]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
