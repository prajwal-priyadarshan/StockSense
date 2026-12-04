/**
 * The motion behind the landing page's accretion disk. Pure functions, no canvas: the component
 * draws what these return, and the tests pin the behaviour that makes it look like a disk.
 *
 *  - Matter falls inward along a logarithmic spiral, so strands sweep towards the horizon instead
 *    of circling it in rings, and starts again at the rim when it reaches the centre.
 *  - Most particles gather in two arms; the arms and everything in them turn together.
 *  - Colour runs from white-hot at the inner edge to dark red at the rim.
 *  - One side of the disk is brighter than the other (relativistic beaming).
 *
 * Nothing here accumulates with time: a particle's place is a function of `seconds` that repeats
 * every trip through the disk, so the picture never winds itself into rings however long the page
 * stays open.
 */

export interface Geometry {
  /** Radius of the event horizon (the black disk), in pixels. */
  innerR: number;
  /** Radius where the disk fades out, in pixels. */
  outerR: number;
}

export interface Particle {
  /** Where on its trip through the disk it starts, 0 (horizon) to 1 (rim). */
  u: number;
  /** The arm this particle belongs to, in radians. */
  theta0: number;
  /** Length of the streak, in radians. */
  len: number;
  width: number;
  /** A per-particle shift of the brightness, so the disk is not uniform. */
  tone: number;
}

/** Share of the disk a particle crosses each second: a whole trip takes 1 / INFLOW seconds. */
export const INFLOW = 0.055;
/** Radians per second that the whole spiral pattern turns. */
export const PATTERN_SPEED = 0.2;
/** How tightly the arms wind. More twist means more turns between the rim and the horizon. */
export const TWIST = 2.7;
/** The angle of the brightest part of the disk, in radians. */
export const BRIGHT_ANGLE = 2.35;

/** A small deterministic generator, so the same seed draws the same disk. */
export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** An approximately normal number (sum of uniforms), for the spread of a particle around its arm. */
function spread(random: () => number): number {
  return (random() + random() + random() - 1.5) * 0.8;
}

export function createParticles(count: number, seed = 7): Particle[] {
  const random = mulberry32(seed);
  return Array.from({ length: count }, () => {
    // Three in four sit in one of two arms (opposite each other); the rest fill the gaps.
    const inArm = random() < 0.75;
    const theta0 = inArm ? (random() < 0.5 ? 0 : Math.PI) + spread(random) : random() * Math.PI * 2;
    return {
      u: random(),
      theta0,
      len: 0.12 + random() * 0.5,
      width: 0.5 + random() * 1.5,
      tone: 0.65 + random() * 0.35,
    };
  });
}

/** How far through its trip a particle is at `seconds`, 0 (horizon) to 1 (rim). It falls inward. */
export function phaseOf(particle: Particle, seconds: number): number {
  const phase = particle.u - seconds * INFLOW;
  return phase - Math.floor(phase);
}

/** Particles crowd towards the inner edge, where the disk is brightest. */
export function radiusOf(particle: Particle, geometry: Geometry, seconds = 0): number {
  const f = phaseOf(particle, seconds);
  const span = geometry.outerR - geometry.innerR * 1.02;
  return geometry.innerR * 1.02 + span * Math.pow(f, 1.45);
}

/** 0 at the horizon and the rim, 1 across the middle: a particle appears and goes without popping. */
export function edgeFade(phase: number): number {
  const smooth = (x: number) => x * x * (3 - 2 * x);
  const inner = Math.min(1, Math.max(0, phase / 0.07));
  const outer = Math.min(1, Math.max(0, (1 - phase) / 0.22));
  return smooth(inner) * smooth(outer);
}

/** The place on a particle's arm at radius `r`: further in is further round, so the arm spirals. */
export function angleOf(particle: Particle, r: number, geometry: Geometry, seconds: number): number {
  return particle.theta0 + PATTERN_SPEED * seconds - TWIST * Math.log(r / geometry.innerR);
}

/** A point `along` radians further on from (`r`, `angle`), staying on the same spiral arm. */
export function spiralPoint(r: number, angle: number, along: number): { r: number; angle: number } {
  return { r: r * Math.exp(-along / TWIST), angle: angle + along };
}

type Rgb = [number, number, number];

/** Hot to cool: white-hot, pale gold, amber, deep orange, dark red. Matches the --glow tokens. */
const RAMP: Array<[number, Rgb]> = [
  [1, [255, 241, 214]],
  [0.7, [255, 200, 128]],
  [0.42, [255, 157, 74]],
  [0.2, [232, 100, 31]],
  [0, [143, 47, 10]],
];

/** `heat` is 1 at the inner edge and 0 at the rim. */
export function rampColor(heat: number): Rgb {
  const h = Math.min(1, Math.max(0, heat));
  for (let i = 0; i < RAMP.length - 1; i += 1) {
    const [hotHeat, hot] = RAMP[i];
    const [coolHeat, cool] = RAMP[i + 1];
    if (h <= hotHeat && h >= coolHeat) {
      const f = (h - coolHeat) / (hotHeat - coolHeat);
      return [
        Math.round(cool[0] + (hot[0] - cool[0]) * f),
        Math.round(cool[1] + (hot[1] - cool[1]) * f),
        Math.round(cool[2] + (hot[2] - cool[2]) * f),
      ];
    }
  }
  return RAMP[RAMP.length - 1][1];
}

/** 1 at the bright side of the disk, falling to about 0.1 on the far side. */
export function brightness(angle: number): number {
  return 0.55 + 0.45 * Math.cos(angle - BRIGHT_ANGLE);
}
