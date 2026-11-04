/**
 * UI-SPEC §6.9 Settings. Not built: the gateway has no workspace, members, broker-connect, usage
 * or data-export endpoints (it is single-user/single-tenant - TRD §7.1), so the six tabs the spec
 * describes have nothing to call. Rather than build forms that submit nowhere, this is an
 * explicit placeholder naming what each tab needs before it can exist, per §1.10 "honest about
 * itself" - a half-built settings form would be worse than an honest stub.
 */
const TABS: { name: string; needs: string }[] = [
  { name: "Workspace", needs: "a workspace entity - there is currently exactly one implicit user" },
  { name: "Members", needs: "a multi-user identity model" },
  { name: "Broker", needs: "a broker-connect endpoint (none exists in trading.py yet)" },
  { name: "Trading", needs: "risk-limit fields on the trading API beyond the kill switch, which is on the Trading page today" },
  { name: "Usage", needs: "a quota/usage-reporting endpoint" },
  { name: "Data", needs: "export and deletion endpoints" },
];

export function SettingsPage() {
  return (
    <div>
      <h1 style={{ fontSize: "var(--fs-xl)" }}>Settings</h1>
      <p className="muted">Not yet available for this single-user build. Each tab below names what it needs.</p>
      <ul>
        {TABS.map((t) => (
          <li key={t.name} style={{ marginBottom: "var(--s-2)" }}>
            <strong>{t.name}</strong> <span className="muted">&mdash; needs {t.needs}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
