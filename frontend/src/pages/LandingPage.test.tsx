import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LandingPage } from "./LandingPage";

function renderLanding() {
  return render(
    <MemoryRouter>
      <LandingPage />
    </MemoryRouter>,
  );
}

describe("LandingPage", () => {
  beforeEach(() => {
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener: () => {}, removeEventListener: () => {} }));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("leads with the product's promise", () => {
    renderLanding();
    const heading = screen.getByRole("heading", { level: 1 });
    expect(heading).toHaveTextContent("Ranges and evidence");
    expect(heading).toHaveTextContent("not confident guesses");
  });

  it("sends both the call to action and sign in to the login page", () => {
    renderLanding();
    const ctas = screen.getAllByRole("link", { name: /open the dashboard/i });
    expect(ctas.length).toBeGreaterThanOrEqual(2);
    for (const cta of ctas) expect(cta).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: /^sign in$/i })).toHaveAttribute("href", "/login");
  });

  it("has a section navigation that points at real sections", () => {
    renderLanding();
    const nav = screen.getByRole("navigation", { name: /sections/i });
    for (const link of within(nav).getAllByRole("link")) {
      const id = link.getAttribute("href")!.replace("#", "");
      expect(document.getElementById(id)).not.toBeNull();
    }
    expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  });

  it("still describes every capability and every step of how a forecast is made", () => {
    renderLanding();
    expect(screen.getAllByRole("heading", { level: 3 })).toHaveLength(8);
    expect(screen.getByRole("heading", { name: "Ranges, not single numbers" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Analysis, never orders" })).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").length).toBeGreaterThanOrEqual(5);
  });

  it("keeps the honest statements: no orders, and not investment advice", () => {
    renderLanding();
    expect(screen.getAllByText(/places no orders/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/investment advice/i).length).toBeGreaterThan(0);
  });

  it("sends the StockSense logo to the landing page", () => {
    renderLanding();
    for (const logo of screen.getAllByRole("link", { name: "StockSense home" })) {
      expect(logo).toHaveAttribute("href", "/");
    }
  });

  it("shows the headline numbers and the illustrative forecast, labelled as invented", () => {
    renderLanding();
    expect(screen.getByText("orders ever placed")).toBeInTheDocument();
    expect(screen.getByText(/illustrative example/i)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /80 percent range/i })).toBeInTheDocument();
  });

  it("draws the swirl as decoration", () => {
    renderLanding();
    expect(screen.getByTestId("black-hole")).toHaveAttribute("aria-hidden", "true");
  });
});
