import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, type BookingField, type Traveler, type User } from "./api";

type Service = "flight" | "hotel";

const labels: Record<BookingField, string> = {
  given_name: "Prénom",
  family_name: "Nom de famille",
  birth_date: "Date de naissance",
  phone: "Téléphone au format international",
  gender: "Sexe indiqué sur le document de voyage",
};

export function useBookingTravelers(
  user: User,
  service: Service,
  count: number,
  solo: boolean,
) {
  // null means the account holder. An explicit array is a manual selection.
  const [selected, setSelected] = useState<string[] | null>(null);
  const self = solo && selected === null;
  const ids = selected ?? [];
  const missing = user.booking_missing[service];
  const ready = self ? missing.length === 0 : count > 0 && ids.length === count;
  return { self, ids, setSelected, missing, ready, count, solo };
}

type Choice = ReturnType<typeof useBookingTravelers>;

function BookingProfile({
  user,
  missing,
  service,
}: {
  user: User;
  missing: BookingField[];
  service: Service;
}) {
  const cache = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Partial<Record<BookingField, string>>>({});
  function value(field: BookingField) {
    if (field === "given_name" || field === "family_name") {
      const name = user.preferences[field];
      return typeof name === "string" ? name : "";
    }
    return user[field];
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const changes = Object.fromEntries(
        missing.map((field) => [field, (draft[field] ?? value(field)).trim()]),
      );
      const updated = await api<User>("/profile/booking", {
        method: "PATCH",
        body: JSON.stringify(changes),
      });
      cache.setQueryData(["me"], updated);
      if (updated.booking_missing[service].length) {
        setError("Vérifiez les champs indiqués ci-dessus.");
      } else {
        setEditing(false);
        setDraft({});
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (!missing.length) {
    return (
      <div className="notice-soft">
        <strong>Vous voyagez avec votre profil</strong>
        <p>
          {value("given_name")} {value("family_name")} · {user.email}
        </p>
      </div>
    );
  }
  return (
    <div className="notice-soft">
      <strong>Complétez votre profil avant de réserver.</strong>
      <p>
        Informations à compléter ou à corriger ·{" "}
        {missing.map((field) => labels[field]).join(", ")}.
      </p>
      {editing ? (
        <form className="settings-form" onSubmit={save}>
          {missing.map((field) => (
            <label key={field}>
              {labels[field]}
              {field === "gender" ? (
                <select
                  required
                  value={draft[field] ?? value(field)}
                  onChange={(e) =>
                    setDraft({ ...draft, [field]: e.target.value })
                  }
                >
                  <option value="">Choisir</option>
                  <option value="f">Féminin (F)</option>
                  <option value="m">Masculin (M)</option>
                </select>
              ) : (
                <input
                  required
                  type={
                    field === "birth_date"
                      ? "date"
                      : field === "phone"
                        ? "tel"
                        : "text"
                  }
                  maxLength={field === "phone" ? 40 : 100}
                  placeholder={
                    field === "phone" ? "+212 6 12 34 56 78" : undefined
                  }
                  value={draft[field] ?? value(field)}
                  onChange={(e) =>
                    setDraft({ ...draft, [field]: e.target.value })
                  }
                />
              )}
            </label>
          ))}
          {error && (
            <p role="alert" className="error-inline">
              {error}
            </p>
          )}
          <button className="btn btn-dark" disabled={busy}>
            {busy ? "Enregistrement…" : "Enregistrer mon profil"}
          </button>
        </form>
      ) : (
        <button
          type="button"
          className="btn btn-outline"
          onClick={() => setEditing(true)}
        >
          Compléter mon profil
        </button>
      )}
    </div>
  );
}

export function BookingTravelers({
  user,
  service,
  travelers,
  choice,
}: {
  user: User;
  service: Service;
  travelers: Traveler[];
  choice: Choice;
}) {
  const { self, solo, ids, setSelected, missing, count } = choice;
  function toggle(id: string, checked: boolean) {
    setSelected((previous) => {
      const all = previous ?? [];
      return checked
        ? [...all, id].slice(0, count)
        : all.filter((item) => item !== id);
    });
  }
  return (
    <section aria-label="Identité des voyageurs">
      {self ? (
        <BookingProfile user={user} missing={missing} service={service} />
      ) : (
        <>
          <div className="section-small-heading">
            {service === "hotel" ? "Adultes" : "Voyageurs"} ({count})
          </div>
          {travelers.length ? (
            <div className="traveler-choices">
              {travelers.map((t) => (
                <label
                  key={t.id}
                  className={
                    "traveler-choice " + (ids.includes(t.id) ? "picked" : "")
                  }
                >
                  <input
                    type="checkbox"
                    checked={ids.includes(t.id)}
                    disabled={!ids.includes(t.id) && ids.length >= count}
                    onChange={(e) => toggle(t.id, e.target.checked)}
                  />
                  <span>
                    {t.given_name} {t.family_name}
                  </span>
                </label>
              ))}
            </div>
          ) : (
            <p className="notice-soft">
              Ajoutez un voyageur dans Mon espace → Voyageurs.
            </p>
          )}
          {service === "flight" && count > 1 && (
            <p className="legal-small">
              Sélectionnez les adultes en premier, puis les enfants dans l’ordre
              des âges saisis.
            </p>
          )}
        </>
      )}
      {solo && (
        <button
          type="button"
          className="underlink"
          onClick={() => setSelected(self ? [] : null)}
        >
          {self ? "Je réserve pour quelqu’un d’autre" : "Je réserve pour moi"}
        </button>
      )}
    </section>
  );
}