import React from "react";

type Props = { children: React.ReactNode };
type State = { error: string | null };

/** Empêche une erreur React d'afficher une page entièrement blanche. */
export default class ErrorBoundary extends React.Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return {
      error:
        error?.message || "Erreur inconnue lors de l’affichage de la page.",
    };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error("Erreur React BilikiFlight :", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <main className="bf-boot-screen">
        <section className="bf-boot-card" role="alert">
          <p className="bf-boot-logo">✈ bilikiflight.</p>
          <h1 className="bf-boot-title">
            Un problème empêche l’affichage de BilikiFlight
          </h1>
          <p className="bf-boot-description">
            L’application a rencontré une erreur. Voici les détails pour le
            débogage :
          </p>
          <code className="bf-boot-command">{this.state.error}</code>
          <p className="bf-boot-note">
            Ouvrez F12 → Console pour voir la trace complète, puis réessayez.
          </p>
          <button
            onClick={() => window.location.reload()}
            style={{
              background: "#0baaa2",
              color: "#fff",
              border: 0,
              padding: "12px 18px",
              borderRadius: 10,
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            Recharger la page
          </button>
        </section>
      </main>
    );
  }
}
