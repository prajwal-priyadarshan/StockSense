/**
 * Illustration mode: the web app shows made-up sample data and sends nothing to a gateway. It is
 * all or nothing, so real and invented figures never share a screen.
 *
 * Only the public website turns it on, because it has no backend: `vercel.json` builds with
 * `VITE_DEMO_DATA=true`. A local run never sets it and always shows the gateway's own data.
 */
export const DEMO_MODE: boolean = import.meta.env.VITE_DEMO_DATA === "true";
