import { useEffect, useRef, useState } from "react";

/** A number that counts up from zero once it is on screen. Shows the final value at once without
 * IntersectionObserver or under reduced motion. */
export function CountUp({ to, durationMs = 1400 }: { to: number; durationMs?: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const reduce = typeof window !== "undefined" && (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false);
  const supported = typeof IntersectionObserver !== "undefined" && !reduce;
  const [value, setValue] = useState(supported ? 0 : to);

  useEffect(() => {
    const el = ref.current;
    if (!el || !supported) return;
    let raf = 0;
    const observer = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      observer.disconnect();
      const start = performance.now();
      const tick = (now: number) => {
        const t = Math.min(1, (now - start) / durationMs);
        setValue(Math.round(to * (1 - Math.pow(1 - t, 3))));
        if (t < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    });
    observer.observe(el);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(raf);
    };
  }, [to, durationMs, supported]);

  return (
    <span ref={ref} className="numeric">
      {value}
    </span>
  );
}
