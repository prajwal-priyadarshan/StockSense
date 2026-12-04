import { useEffect, useState } from "react";

/**
 * The id of the page section crossing the middle of the viewport, for a navigation that shows
 * where you are. Falls back to `initial` where IntersectionObserver is unavailable (and in tests).
 */
export function useActiveSection(ids: readonly string[], initial: string): string {
  const [active, setActive] = useState(initial);

  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) setActive(entry.target.id);
        }
      },
      // A band across the middle of the screen: the section in it is the one being read.
      { rootMargin: "-45% 0px -50% 0px" },
    );
    for (const id of ids) {
      const element = document.getElementById(id);
      if (element) observer.observe(element);
    }
    return () => observer.disconnect();
  }, [ids]);

  return active;
}
