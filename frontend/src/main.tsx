import "@fontsource/dm-sans/latin-400.css";
import "@fontsource/dm-sans/latin-600.css";
import "@fontsource/instrument-serif/latin-400-italic.css";
import "@fontsource/instrument-serif/latin-400.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React, { useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import ErrorBoundary from "./ErrorBoundary";
import "./studio.css";
import "./styles.css";
const client = new QueryClient({
  defaultOptions: {
    queries: { retry: false, refetchOnWindowFocus: false },
    mutations: { retry: false },
  },
});

function BootedApp() {
  useEffect(() => {
    // L'écran de démarrage disparaît seulement une fois React monté.
    const root = document.getElementById("root");
    if (root) root.dataset.appReady = "true";
  }, []);
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <QueryClientProvider client={client}>
          <App />
        </QueryClientProvider>
      </BrowserRouter>
    </ErrorBoundary>
  );
}

const root = document.getElementById("root");
if (!root) throw new Error("Élément #root introuvable dans index.html");
createRoot(root).render(
  <React.StrictMode>
    <BootedApp />
  </React.StrictMode>,
);
