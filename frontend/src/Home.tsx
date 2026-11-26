import {
  ArrowRight,
  ArrowUpRight,
  BedDouble,
  Compass,
  MapPin,
  MessageCircle,
  Sparkles,
  Ticket,
} from "lucide-react";
import { useState } from "react";

const destinations = [
  {
    name: "Istanbul",
    country: "Türkiye",
    photo: "istanbul",
    text: "Les rives du Bosphore",
  },
  {
    name: "Paris",
    country: "France",
    photo: "paris",
    text: "Les rues de la rive gauche",
  },
  {
    name: "Tokyo",
    country: "Japon",
    photo: "tokyo",
    text: "Les lumières de Shinjuku",
  },
];

export function Home({
  start,
  demo,
}: {
  start: (text: string) => void;
  demo: () => void;
}) {
  const [draft, setDraft] = useState("");
  return (
    <main className="home-v3">
      <section className="cover">
        <img
          className="cover-img"
          src="/images/istanbul.webp"
          alt="La tour de Galata et les toits d’Istanbul au soleil couchant"
          fetchPriority="high"
        />
        <div className="cover-copy">
          <div className="cover-location">
            <span className="beacon" /> ASSISTANT DE VOYAGE
          </div>
          <h1>
            Votre prochain
            <br />
            voyage commence
            <br />
            <em>par une conversation.</em>
          </h1>
          <p>
            Un vol, un hôtel, un budget. Parlez de votre voyage.
            <br className="wide" /> BilikiFlight s’occupe du reste.
          </p>
        </div>
        <div className="photo-caption">
          <MapPin size={15} />
          <span>
            Galata, <b>Istanbul</b>
          </span>
        </div>
      </section>
      <div className="home-container">
        <form
          className="departure-box"
          onSubmit={(e) => {
            e.preventDefault();
            start(draft);
          }}
        >
          <div className="departure-title">
            <span className="ai-tile">
              <Sparkles size={20} />
            </span>
            <div>
              <strong>Où aimeriez-vous partir ?</strong>
              <small>Décrivez vos envies à votre assistant</small>
            </div>
          </div>
          <div className="departure-input">
            <input
              aria-label="Votre projet de voyage"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              maxLength={2500}
              placeholder="Une semaine à Istanbul pour deux, au départ de Casablanca…"
            />
            <button className="primary">
              Planifier mon voyage <ArrowRight size={17} />
            </button>
          </div>
          <div className="quick-ideas">
            {[
              "Un week-end à deux",
              "Du soleil en hiver",
              "Voyager en famille",
            ].map((x) => (
              <button key={x} type="button" onClick={() => setDraft(x)}>
                {x}
                <ArrowUpRight size={13} />
              </button>
            ))}
          </div>
        </form>
        <section className="atlas">
          <div className="section-line">
            <div>
              <small className="eyeline">
                <Compass size={15} /> LES DESTINATIONS
              </small>
              <h2>
                Envies <em>d’ailleurs.</em>
              </h2>
            </div>
            <button
              className="underlink"
              onClick={() =>
                start("Je ne sais pas où partir. Aide-moi à choisir.")
              }
            >
              Trouver ma destination <ArrowUpRight size={16} />
            </button>
          </div>
          <div className="atlas-grid">
            {destinations.map((x) => (
              <button
                key={x.name}
                className="atlas-card"
                onClick={() =>
                  start("Je veux organiser un voyage à " + x.name + ".")
                }
              >
                <img
                  loading="lazy"
                  src={"/images/" + x.photo + ".webp"}
                  alt={x.text}
                />
                <span className="atlas-caption">
                  <small>{x.country}</small>
                  <b>{x.name}</b>
                </span>
                <span className="atlas-arrow">
                  <ArrowUpRight size={18} />
                </span>
              </button>
            ))}
          </div>
        </section>
        <section className="how">
          <div>
            <small className="eyeline">
              <Sparkles size={14} /> LE PARCOURS
            </small>
            <h2>
              De l’idée <em>au départ.</em>
            </h2>
            <button className="underlink" onClick={demo}>
              Ouvrir un voyage de démonstration <ArrowUpRight size={15} />
            </button>
          </div>
          <div className="how-steps">
            {[
              [
                MessageCircle,
                "Racontez votre voyage",
                "Destination, dates et préférences se précisent au fil de l’échange.",
              ],
              [
                BedDouble,
                "Composez votre séjour",
                "Comparez les vols, les chambres et leur coût total.",
              ],
              [
                Ticket,
                "Gardez vos documents",
                "Validez chaque prestation et retrouvez ses confirmations.",
              ],
            ].map(([Icon, title, desc]: any) => (
              <div key={title}>
                <Icon size={21} />
                <section>
                  <b>{title}</b>
                  <p>{desc}</p>
                </section>
              </div>
            ))}
          </div>
        </section>
      </div>
    </main>
  );
}
