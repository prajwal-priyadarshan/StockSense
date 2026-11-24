import { useEffect, useRef, type CSSProperties } from "react";
import {
  BRIGHT_ANGLE,
  angleOf,
  brightness,
  createParticles,
  edgeFade,
  phaseOf,
  radiusOf,
  rampColor,
  spiralPoint,
  type Geometry,
  type Particle,
} from "./swirl";

export interface BlackHoleProps {
  /** Where the centre sits, as a share of the width and height of the box it fills. */
  centerX?: number;
  centerY?: number;
  /** Radius of the black disk, as a share of the smaller of (half the width, the height). */
  radius?: number;
  /** 0 to 1. Dims the whole disk, for use as a quiet background. */
  intensity?: number;
  /** Follow the pointer with a slight drift and fade as the page scrolls. */
  interactive?: boolean;
  seed?: number;
  style?: CSSProperties;
}

const OUTER_TO_INNER = 3.4;
const STILL_FRAMES = 90;
const WARM_UP_FRAMES = 22;
const STREAK_STEPS = 5;
/** Drawing a frame should take well under a frame. Above this, thin the disk out. */
const SLOW_FRAME_MS = 20;
const MIN_PARTICLES = 700;
const MAX_DPR = 1.5;
const MAX_DRIFT_PX = 16;

/**
 * An animated accretion disk, drawn on a canvas that fills its (positioned) parent. It is
 * decoration only: hidden from assistive technology and never takes a click. The disk turns at a
 * Keplerian speed, drifts a little with the pointer, fades as the page scrolls away, pauses when
 * the tab is hidden, and under `prefers-reduced-motion` paints a single still frame instead.
 */
export function BlackHole({
  centerX = 0.5,
  centerY = 0.5,
  radius = 0.24,
  intensity = 1,
  interactive = true,
  seed = 7,
  style,
}: BlackHoleProps) {
  const wrapperRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const wrapper = wrapperRef.current;
    const canvas = canvasRef.current;
    if (!wrapper || !canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const background = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim() || "#050506";

    let width = 0;
    let height = 0;
    let geometry: Geometry = { innerR: 1, outerR: OUTER_TO_INNER };
    let particles: Particle[] = [];
    let seconds = 0;
    let lastNow = 0;
    let raf = 0;
    let pointerX = 0;
    let pointerY = 0;
    let driftX = 0;
    let driftY = 0;
    let averageCost = 0;
    let drawn = 0;

    function measure(): boolean {
      const rect = wrapper!.getBoundingClientRect();
      if (!rect.width || !rect.height) return false;
      width = rect.width;
      height = rect.height;
      const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      canvas!.width = Math.round(width * dpr);
      canvas!.height = Math.round(height * dpr);
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
      const innerR = Math.min(width * 0.5, height) * radius;
      geometry = { innerR, outerR: innerR * OUTER_TO_INNER };
      const count = Math.min(3000, Math.max(1200, Math.round((width * height) / 520)));
      particles = createParticles(count, seed);
      ctx!.clearRect(0, 0, width, height);
      return true;
    }

    function draw(): void {
      const cx = width * centerX;
      const cy = height * centerY;
      const { innerR, outerR } = geometry;

      // Fade what is already there, so each streak leaves a short trail.
      ctx!.globalCompositeOperation = "destination-out";
      ctx!.fillStyle = "rgba(0, 0, 0, 0.16)";
      ctx!.fillRect(0, 0, width, height);

      ctx!.globalCompositeOperation = "lighter";
      ctx!.lineCap = "round";
      ctx!.lineJoin = "round";
      for (const particle of particles) {
        const phase = phaseOf(particle, seconds);
        const fade = edgeFade(phase);
        if (fade < 0.02) continue;
        const r = radiusOf(particle, geometry, seconds);
        const angle = angleOf(particle, r, geometry, seconds);
        const heat = 1 - (r - innerR) / (outerR - innerR);
        const alpha = intensity * fade * brightness(angle) * particle.tone * (0.16 + 0.7 * Math.pow(heat, 1.3));
        if (alpha < 0.012) continue;
        const [red, green, blue] = rampColor(heat);
        ctx!.strokeStyle = `rgba(${red}, ${green}, ${blue}, ${alpha.toFixed(3)})`;
        ctx!.lineWidth = particle.width * (0.55 + heat);
        // A streak is a short stretch of the spiral, so strands sweep inward rather than circle.
        ctx!.beginPath();
        for (let step = 0; step <= STREAK_STEPS; step += 1) {
          const point = spiralPoint(r, angle, (particle.len * step) / STREAK_STEPS);
          const x = cx + point.r * Math.cos(point.angle);
          const y = cy + point.r * Math.sin(point.angle);
          if (step === 0) ctx!.moveTo(x, y);
          else ctx!.lineTo(x, y);
        }
        ctx!.stroke();
      }

      // The photon ring: a bright halo hugging the horizon, then the horizon itself.
      ctx!.globalCompositeOperation = "source-over";
      const halo = ctx!.createRadialGradient(cx, cy, innerR * 0.97, cx, cy, innerR * 1.22);
      halo.addColorStop(0, `rgba(255, 246, 228, ${0.95 * intensity})`);
      halo.addColorStop(0.25, `rgba(255, 205, 140, ${0.5 * intensity})`);
      halo.addColorStop(1, "rgba(255, 150, 70, 0)");
      ctx!.fillStyle = halo;
      ctx!.beginPath();
      ctx!.arc(cx, cy, innerR * 1.22, 0, Math.PI * 2);
      ctx!.fill();

      // A thin full ring hugging the horizon, so the black disk reads as a sharp edge.
      ctx!.strokeStyle = `rgba(255, 236, 205, ${0.32 * intensity})`;
      ctx!.lineWidth = Math.max(1, innerR * 0.012);
      ctx!.beginPath();
      ctx!.arc(cx, cy, innerR * 1.01, 0, Math.PI * 2);
      ctx!.stroke();

      ctx!.save();
      ctx!.shadowColor = "rgba(255, 190, 110, 0.9)";
      ctx!.shadowBlur = innerR * 0.14;
      ctx!.strokeStyle = `rgba(255, 250, 240, ${0.55 * intensity})`;
      ctx!.lineWidth = innerR * 0.045;
      ctx!.beginPath();
      ctx!.arc(cx, cy, innerR * 1.015, BRIGHT_ANGLE - 1.1, BRIGHT_ANGLE + 1.1);
      ctx!.stroke();
      ctx!.restore();

      ctx!.fillStyle = background;
      ctx!.beginPath();
      ctx!.arc(cx, cy, innerR, 0, Math.PI * 2);
      ctx!.fill();
    }

    function loop(now: number): void {
      const dt = lastNow ? Math.min((now - lastNow) / 1000, 0.05) : 0;
      lastNow = now;
      if (!document.hidden) {
        seconds += dt;
        const started = performance.now();
        draw();
        // Keep up: if drawing is slow, quietly draw fewer streaks until it is not.
        drawn += 1;
        averageCost = averageCost === 0 ? performance.now() - started : averageCost * 0.9 + (performance.now() - started) * 0.1;
        if (drawn > 20 && averageCost > SLOW_FRAME_MS && particles.length > MIN_PARTICLES) {
          particles = particles.slice(0, Math.max(MIN_PARTICLES, Math.floor(particles.length * 0.8)));
          averageCost = SLOW_FRAME_MS * 0.7; // give the thinner disk time to prove itself
        }
        if (interactive) {
          // Ease towards the pointer, and fade the disk as the page scrolls past the hero.
          driftX += (pointerX * MAX_DRIFT_PX - driftX) * 0.06;
          driftY += (pointerY * MAX_DRIFT_PX - driftY) * 0.06;
          const away = Math.min(1, Math.max(0, window.scrollY / (height * 0.9)));
          wrapper!.style.transform = `translate3d(${driftX.toFixed(2)}px, ${(driftY - away * 40).toFixed(2)}px, 0)`;
          wrapper!.style.opacity = String(1 - away);
        }
      }
      raf = requestAnimationFrame(loop);
    }

    function onPointer(event: PointerEvent): void {
      pointerX = (event.clientX / window.innerWidth - 0.5) * 2;
      pointerY = (event.clientY / window.innerHeight - 0.5) * 2;
    }

    function paintStill(): void {
      // Run the trails forward off-screen so the still frame looks like a settled disk.
      for (let i = 0; i < STILL_FRAMES; i += 1) {
        seconds = i * 0.05;
        draw();
      }
    }

    function warmUp(): void {
      // Lay the trails down before the first frame is shown, so the disk never fades in.
      const from = seconds;
      for (let i = 0; i < WARM_UP_FRAMES; i += 1) {
        seconds = from + i * 0.03;
        draw();
      }
      seconds = from + WARM_UP_FRAMES * 0.03;
    }

    let running = false;

    function start(): void {
      if (running || !measure()) return;
      running = true;
      if (reduceMotion) {
        paintStill();
        return;
      }
      warmUp();
      if (interactive) window.addEventListener("pointermove", onPointer, { passive: true });
      raf = requestAnimationFrame(loop);
    }

    function onResize(): void {
      // Layout may not have a size yet when this mounts; start as soon as it does, and redraw
      // at the new size after that.
      if (!running) {
        start();
        return;
      }
      if (!measure()) return;
      if (reduceMotion) paintStill();
      else warmUp();
    }

    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(onResize);
    observer?.observe(wrapper);
    window.addEventListener("resize", onResize);
    start();

    return () => {
      observer?.disconnect();
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointermove", onPointer);
    };
  }, [centerX, centerY, radius, intensity, interactive, seed]);

  return (
    <div
      ref={wrapperRef}
      data-testid="black-hole"
      aria-hidden="true"
      style={{ position: "absolute", inset: 0, pointerEvents: "none", willChange: "transform", ...style }}
    >
      <canvas ref={canvasRef} style={{ width: "100%", height: "100%", display: "block" }} />
    </div>
  );
}
