import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../lib/apiClient";

const login = vi.fn();

vi.mock("../lib/config", () => ({ AUTH_ENABLED: true, GATEWAY_URL: "http://localhost:8004" }));
vi.mock("../lib/AuthContext", () => ({ useAuth: () => ({ login }) }));

import { LoginPage } from "./LoginPage";

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={["/login"]}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/dashboard" element={<p>dashboard reached</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("LoginPage", () => {
  beforeEach(() => {
    login.mockReset();
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener: () => {}, removeEventListener: () => {} }));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("asks for a password only, with one submit button", () => {
    renderLogin();
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("signs in and goes to the dashboard", async () => {
    login.mockResolvedValue(undefined);
    renderLogin();
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct horse" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("dashboard reached")).toBeInTheDocument();
    expect(login).toHaveBeenCalledWith("correct horse");
  });

  it("says so, above the button, when the password is wrong", async () => {
    login.mockRejectedValue(new ApiError(401, "bad"));
    renderLogin();
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/could not sign in/i);
    await waitFor(() => expect(screen.getByRole("button", { name: "Sign in" })).not.toBeDisabled());
    const form = alert.closest("form")!;
    const order = Array.from(form.querySelectorAll("[role=alert], button")).map((el) => el.tagName);
    expect(order).toEqual(["P", "BUTTON"]);
  });

  it("shows no sign-in form while auth is switched off", async () => {
    vi.resetModules();
    vi.doMock("../lib/config", () => ({ AUTH_ENABLED: false, GATEWAY_URL: "http://localhost:8004" }));
    const { LoginPage: Open } = await import("./LoginPage");
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<Open />} />
          <Route path="/dashboard" element={<p>dashboard reached</p>} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("dashboard reached")).toBeInTheDocument();
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
    vi.doUnmock("../lib/config");
  });
});
