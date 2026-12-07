// Biliki AI Guardian — read-only modal for constraint checks and what-if alternatives.
import { useEffect, useMemo, useRef, useState } from "react";
import { auditPair, alternatives, baselineFor, candidates, money, type Audit, type GuardianPlan, type Pair } from "./guardianEngine";
import "./ai-guardian.css";

const statusLabel = { pass: "Conforme", fail: "Conflit", unknown: "Non vérifié" };
const statusIcon = { pass: "✓", fail: "!", unknown: "?" };
function pairName(p: Pair) {
  const f = p.flight?.slices?.[0];
  return [f ? `${f.origin} → ${f.destination} · ${f.carrier}` : p.flight ? "Vol" : "", p.hotel?.name].filter(Boolean).join(" + ") || "Aucune offre";
}
function priceLabel(a: Audit) {
  return a.price.total !== null ? money(a.price.total,a.price.currency) : a.price.subtotal !== null ? `${money(a.price.subtotal,a.price.currency)} (sous-total)` : "Non comparable";
}
function Summary({audit}:{audit:Audit}) {
  return <>
    <div className="bfag-metrics">
      <div><small>Conformité des contrôles vérifiés</small><strong>{audit.score === null ? "—" : `${audit.score}%`}</strong><span>{audit.pass} / {audit.pass+audit.fail} vérifiés conformes</span></div>
      <div><small>Couverture des contrôles</small><strong>{audit.coverage === null ? "—" : `${audit.coverage}%`}</strong><span>{audit.unknown} non vérifié(s)</span></div>
      <div><small>Conflits de contraintes</small><strong className={audit.hardFails ? "bfag-red" : ""}>{audit.hardFails}</strong><span>{audit.hardUnknown} contrainte(s) non vérifiée(s)</span></div>
    </div>
    <div className="bfag-bar" aria-label="Distribution des contrôles">
      {(["pass","fail","unknown"] as const).map(k=><span key={k} className={`bfag-${k}`} style={{width:`${100*audit[k]/Math.max(1,audit.checks.length)}%`}}/>)}
    </div>
    <p className="bfag-note">Conformité = conformes / contrôles vérifiés. Couverture = contrôles vérifiés / contrôles applicables. Ce ne sont pas des scores de précision du LLM.</p>
  </>;
}
function Checks({audit}:{audit:Audit}) {
  return <div className="bfag-checklist">
    {audit.checks.map(c=><div className="bfag-check" key={c.id}>
      <span className={`bfag-icon bfag-${c.status}`}>{statusIcon[c.status]}</span>
      <div><strong>{c.label}{c.preference && <small> · préférence</small>}</strong><p>{c.detail}</p></div>
      <span className={`bfag-pill bfag-${c.status}`}>{statusLabel[c.status]}</span>
    </div>)}
  </div>;
}
function Alternatives({items,base}:{items:Audit[];base:Audit}) {
  if (!items.length) return <div className="bfag-empty">Aucune alternative exploitable dans l’inventaire actuel. Relancez une recherche si nécessaire.</div>;
  return <div className="bfag-alts">{items.slice(0,5).map((a,i)=>{
    const sameServices = Boolean(a.pair.flight) === Boolean(base.pair.flight) && Boolean(a.pair.hotel) === Boolean(base.pair.hotel);
    const same = sameServices && !!a.price.currency && a.price.currency===base.price.currency;
    const full = same && a.price.total !== null && base.price.total !== null;
    const partial = same && !full && a.price.subtotal !== null && base.price.subtotal !== null;
    const delta = full ? a.price.total!-base.price.total! : partial ? a.price.subtotal!-base.price.subtotal! : null;
    const changes = [a.pair.flight?.id!==base.pair.flight?.id ? "Vol modifié" : "",a.pair.hotel?.id!==base.pair.hotel?.id ? "Hôtel modifié" : ""].filter(Boolean);
    const improved=a.checks.filter(c=>c.status==="pass"&&base.checks.some(b=>b.id===c.id&&b.status!=="pass"));
    const remaining=a.checks.filter(c=>!c.preference&&c.status!=="pass");
    return <article className="bfag-alt" key={JSON.stringify([a.pair.flight?.id,a.pair.hotel?.id])}>
      <div className="bfag-alt-head"><div><small>OPTION {String(i+1).padStart(2,"0")}</small><h4>{pairName(a.pair)}</h4></div><strong>{priceLabel(a)}</strong></div>
      <div className="bfag-tags"><span>{changes.join(" · ") || "Même sélection"}</span><span>{a.hardFails} conflit(s)</span><span>{a.hardUnknown} inconnu(s)</span></div>
      {delta !== null && <p className={delta<0?"bfag-green":""}>{delta<0?"Écart à la baisse : ":delta>0?"Surcoût : ":"Écart : "}{money(Math.abs(delta),a.price.currency)}{partial?" sur les sous-totaux (frais non comparés)":""}.</p>}
      {improved.length>0 && <p>Contrôles améliorés : {improved.map(c=>c.label).join(", ")}.</p>}
      {remaining.length>0 && <p>À résoudre ou confirmer : {remaining.map(c=>c.label).join(", ")}.</p>}
      <details><summary>Voir les contrôles de cette alternative</summary><Checks audit={a}/></details>
    </article>;
  })}</div>;
}
export function AIGuardianButton({plan}:{plan:GuardianPlan}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open,setOpen]=useState(false);
  const [tab,setTab]=useState<"audit"|"alternatives"|"inspector">("audit");
  const [now,setNow]=useState(0);
  const [budgetInput,setBudgetInput]=useState("");
  const hasOffers = !!(plan.inventory?.flights?.length || plan.inventory?.hotels?.length || plan.selection?.flight || plan.selection?.hotel);
  useEffect(()=>{
    if (open && !hasOffers) { dialog.current?.close(); setOpen(false); }
    else if (open && !dialog.current?.open) dialog.current?.showModal();
  },[open,hasOffers]);
  const result = useMemo(()=>{
    if (!open || !hasOffers) return null;
    const start=performance.now();
    const baseline=baselineFor(plan);
    const audit=auditPair(baseline.pair,plan.criteria,plan.demo,now);
    const items=alternatives(plan,baseline.pair,now);
    const count=candidates(plan).length;
    return {baseline,audit,items,count,ms:performance.now()-start};
  },[open,hasOffers,plan,now]);
  const simulatedBudget=budgetInput.trim()!=="" ? Number(budgetInput) : NaN;
  const simulation= result && plan.criteria.currency && Number.isFinite(simulatedBudget) && simulatedBudget>=0 ? auditPair(result.baseline.pair,{...plan.criteria,budget:simulatedBudget},plan.demo,now).checks.find(c=>c.id==="budget") : undefined;
  function show(){setNow(Date.now());setTab("audit");setBudgetInput(plan.criteria.budget?.toString() || "");setOpen(true);}
  return <div className="bfag-root">
    <button type="button" className="bfag-launch" onClick={show} disabled={!hasOffers} title={!hasOffers?"Recherchez des offres pour lancer l’audit":"Ouvrir l’analyse des offres"}>
      <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="M12 2 21 6v6c0 5-4 8-9 10-5-2-9-5-9-10V6z"/><path d="m8 12 3 3 5-6"/></svg>
      <span><b>AI Guardian</b><small>Vérifier & expliquer mon voyage</small></span><span aria-hidden="true">↗</span>
    </button>
    <dialog ref={dialog} className="bfag-dialog" aria-labelledby="bfag-title" onClose={()=>setOpen(false)} onClick={e=>{if(e.target===e.currentTarget)dialog.current?.close();}}>
      {open && result && <div className="bfag-shell">
        <header className="bfag-header"><div><small>BILIKI INTELLIGENCE / AUDIT DU VOYAGE</small><h2 id="bfag-title">AI Guardian</h2><p>Vérification déterministe · Explications traçables · Aucun appel IA supplémentaire</p></div><button type="button" className="bfag-close" aria-label="Fermer AI Guardian" onClick={()=>dialog.current?.close()}>×</button></header>
        <div className="bfag-body">
          {plan.demo ? <div className="bfag-alert">Mode démonstration : les offres de ce voyage sont fictives.</div> : null}
          {!plan.demo && (result.baseline.pair.hotel?.sandbox || result.baseline.pair.hotel?.demo || result.baseline.pair.flight?.demo) && <div className="bfag-alert">Une offre de référence provient d’un environnement de test ou de démonstration.</div>}
          <div className="bfag-baseline"><div><small>{result.baseline.label}</small><h3>{pairName(result.baseline.pair)}</h3></div><strong>{priceLabel(result.audit)}</strong></div>
          <p className="bfag-note">{result.audit.price.note} Analyse des données déjà reçues, sans contrôle de disponibilité en temps réel ni validation de réservation.</p>
          <nav className="bfag-tabs" aria-label="Sections AI Guardian">
            <button type="button" aria-pressed={tab==="audit"} onClick={()=>setTab("audit")}>01 · Vérification</button>
            <button type="button" aria-pressed={tab==="alternatives"} onClick={()=>setTab("alternatives")}>02 · What-if</button>
            <button type="button" aria-pressed={tab==="inspector"} onClick={()=>setTab("inspector")}>03 · Inspecteur</button>
          </nav>
          {tab==="audit" && <>
            <Summary audit={result.audit}/>
            {result.audit.hardFails>0 ? <div className="bfag-alert">{result.audit.hardFails} conflit(s) identifié(s). Consultez les alternatives avant de poursuivre.</div> : result.audit.hardUnknown>0 ? <div className="bfag-alert">Aucun conflit détecté parmi les contraintes vérifiées ; certaines restent à confirmer.</div> : <div className="bfag-ok">Toutes les contraintes contrôlées sont conformes aux données disponibles. Le devis final reste nécessaire.</div>}
            <Checks audit={result.audit}/>
          </>}
          {tab==="alternatives" && <>
            <section className="bfag-simulation"><h3>Et si votre budget changeait ?</h3><p>Simulation locale, sans changement de sélection ni nouvelle recherche.</p>
              {plan.criteria.currency ? <label>Budget simulé ({plan.criteria.currency})<input type="number" min="0" step="1" value={budgetInput} onChange={e=>setBudgetInput(e.target.value)} placeholder="Saisir un budget"/></label> : <p>Précisez une devise au chatbot avant la simulation.</p>}
              {simulation && <p className={`bfag-sim-result bfag-${simulation.status}`}>{statusLabel[simulation.status]} — {simulation.detail}</p>}
              <button type="button" className="bfag-textbutton" onClick={()=>setBudgetInput(plan.criteria.budget?.toString() || "")}>Restaurer le budget initial</button>
            </section>
            <h3 className="bfag-sectiontitle">Alternatives issues des offres existantes</h3><p className="bfag-note">Tri : conflits, contraintes inconnues, contrôles conformes, nombre de changements, puis prix dans la devise de référence. Le budget simulé n’affecte pas ce classement, basé sur vos critères initiaux.</p>
            <Alternatives items={result.items} base={result.audit}/>
          </>}
          {tab==="inspector" && <>
            <div className="bfag-metrics"><div><small>Offres aériennes</small><strong>{plan.inventory.flights.length}</strong><span>Inventaire reçu</span></div><div><small>Offres hôtelières</small><strong>{plan.inventory.hotels.length}</strong><span>Inventaire reçu</span></div><div><small>Combinaisons générées</small><strong>{result.count}</strong><span>À partir de cet inventaire</span></div></div>
            <div className="bfag-trace"><div><b>01 · Contexte du voyage</b><span>Révision {plan.revision}</span></div><div><b>02 · Analyse de la référence</b><span>{result.audit.checks.length} contrôles</span></div><div><b>03 · Comparaison des alternatives</b><span>{result.items.length} alternatives retenues</span></div><div><b>04 · Calcul local</b><span>{result.ms.toFixed(2)} ms</span></div></div>
            <p className="bfag-note">Temps mesuré avec performance.now() pendant le calcul de cet audit dans le navigateur. Ne comprend ni réseau, ni génération LLM, ni appels Duffel/Nuitée. Ce panneau ne présente pas les traces internes du modèle.</p>
            <details className="bfag-json"><summary>Critères structurés utilisés par le moteur</summary><pre>{JSON.stringify(plan.criteria,null,2)}</pre></details>
          </>}
        </div>
        <footer className="bfag-footer"><span>Analyse consultative · Aucune réservation ni paiement déclenché.</span><button type="button" onClick={()=>dialog.current?.close()}>Fermer</button></footer>
      </div>}
    </dialog>
  </div>;
}
