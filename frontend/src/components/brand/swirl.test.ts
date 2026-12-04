import { describe, expect, it } from "vitest";
import {
  INFLOW,
  angleOf,
  brightness,
  createParticles,
  edgeFade,
  mulberry32,
  phaseOf,
  radiusOf,
  rampColor,
  spiralPoint,
  type Geometry,
} from "./swirl";

const GEOMETRY: Geometry = { innerR: 100, outerR: 340 };

describe("swirl physics", () => {
  it("makes the same particles for the same seed, and different ones for another", () => {
    const a = createParticles(50, 7);
    const b = createParticles(50, 7);
    const c = createParticles(50, 8);
    expect(a).toEqual(b);
    expect(a).not.toEqual(c);
    expect(mulberry32(1)()).toBe(mulberry32(1)());
  });

  it("gathers most particles into two spiral arms, not an even ring", () => {
    const particles = createParticles(3000, 3);
    const nearArm = particles.filter((p) => {
      const a = ((p.theta0 % Math.PI) + Math.PI) % Math.PI; // fold the two arms onto one
      return a < 0.7 || a > Math.PI - 0.7;
    });
    // An even spread would put 0.7 * 2 / pi, about 45 percent, inside that band.
    expect(nearArm.length / particles.length).toBeGreaterThan(0.58);
  });

  it("keeps every particle between the event horizon and the outer rim, at any time", () => {
    for (const p of createParticles(300, 3)) {
      for (const seconds of [0, 1.3, 7, 19.9, 60, 600]) {
        const r = radiusOf(p, GEOMETRY, seconds);
        expect(r).toBeGreaterThanOrEqual(GEOMETRY.innerR);
        expect(r).toBeLessThanOrEqual(GEOMETRY.outerR);
      }
    }
  });

  it("carries a particle inward as time passes, then lets it start again at the rim", () => {
    const p = { ...createParticles(1, 4)[0], u: 0.6 };
    const start = radiusOf(p, GEOMETRY, 0);
    expect(radiusOf(p, GEOMETRY, 1)).toBeLessThan(start);
    // After one whole trip through the disk it is back where it began.
    expect(radiusOf(p, GEOMETRY, 1 / INFLOW)).toBeCloseTo(start, 6);
    // Partway through, it has dropped to the inner edge and wrapped out to the rim.
    const wrapped = radiusOf({ ...p, u: 0.02 }, GEOMETRY, 1);
    expect(wrapped).toBeGreaterThan(GEOMETRY.outerR * 0.9);
  });

  it("winds the arms: further in is further round, and the whole pattern turns with time", () => {
    const p = createParticles(1, 9)[0];
    expect(angleOf(p, 120, GEOMETRY, 0)).toBeGreaterThan(angleOf(p, 300, GEOMETRY, 0));
    expect(angleOf(p, 200, GEOMETRY, 5)).toBeGreaterThan(angleOf(p, 200, GEOMETRY, 0));
  });

  it("makes a streak follow the spiral inwards rather than a circle", () => {
    const start = spiralPoint(200, 1, 0);
    const later = spiralPoint(200, 1, 0.5);
    expect(start.r).toBe(200);
    expect(later.r).toBeLessThan(start.r);
    expect(later.angle).toBeCloseTo(1.5, 10);
  });

  it("fades a particle out at the horizon and at the rim so nothing pops", () => {
    expect(edgeFade(0)).toBe(0);
    expect(edgeFade(0.5)).toBe(1);
    expect(edgeFade(0.9999)).toBeLessThan(0.01);
    expect(phaseOf({ ...createParticles(1, 1)[0], u: 0.25 }, 0)).toBeCloseTo(0.25, 10);
  });

  it("runs from white-hot at the inner edge to dark red at the rim", () => {
    expect(rampColor(1)).toEqual([255, 241, 214]);
    expect(rampColor(0)).toEqual([143, 47, 10]);
    const [rm, gm, bm] = rampColor(0.5);
    expect(rm).toBeGreaterThan(200);
    expect(gm).toBeLessThan(241);
    expect(bm).toBeLessThan(214);
  });

  it("clamps the colour ramp outside 0 to 1", () => {
    expect(rampColor(5)).toEqual(rampColor(1));
    expect(rampColor(-3)).toEqual(rampColor(0));
  });

  it("is brighter on one side of the disk than the other (Doppler beaming)", () => {
    const values = Array.from({ length: 360 }, (_, i) => brightness((i * Math.PI) / 180));
    expect(Math.max(...values)).toBeGreaterThan(0.95);
    expect(Math.min(...values)).toBeGreaterThan(0.05);
    expect(Math.max(...values) - Math.min(...values)).toBeGreaterThan(0.5);
  });
});
