import { copy } from "../../copy";

/** Pinned to the bottom of every page while the site is showing made-up data. */
export function DemoNotice() {
  return (
    <aside className="demo-notice" role="note" aria-label="About the data shown">
      <strong>{copy.demoTitle}</strong> {copy.demoNotice}
    </aside>
  );
}
