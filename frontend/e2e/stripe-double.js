// Browser contract double. No payment data is collected. Only the isolated test API accepts the signal.
window.Stripe = function () {
  async function confirm(secret, params) {
    if (!params?.return_url?.startsWith(window.location.origin + "/"))
      return { error: { message: "URL de retour Stripe manquante" } };
    const r = await fetch("/fixture-confirm/" + secret, { method: "POST" });
    return r.ok ? {} : { error: { message: "Échec du simulateur" } };
  }
  return {
    elements(options = {}) {
      return {
        secret: options.clientSecret,
        update() {},
        create() {
          const listeners = {};
          return {
            on(name, callback) {
              listeners[name] = callback;
            },
            off() {},
            destroy() {},
            update() {},
            mount(node) {
              node.textContent = "Formulaire Stripe simulé";
              listeners.ready?.();
            },
          };
        },
      };
    },
    createToken() {},
    createPaymentMethod() {},
    confirmCardPayment: confirm,
    confirmSetup: ({ elements, confirmParams }) =>
      confirm(elements.secret, confirmParams),
    confirmPayment: ({ elements, confirmParams }) =>
      confirm(elements.secret, confirmParams),
  };
};
