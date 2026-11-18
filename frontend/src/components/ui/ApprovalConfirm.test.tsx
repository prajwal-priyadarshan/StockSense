import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApprovalConfirm } from "./ApprovalConfirm";
import { ModeBadge } from "../state/ModeBadge";

const base = { symbol: "INFY", summary: "10 INFY @ 1,500", pending: false, onCancel: () => {} };

describe("ApprovalConfirm", () => {
  it("on paper confirms with one click", async () => {
    const onConfirm = vi.fn();
    render(<ApprovalConfirm {...base} decision="approve" mode="paper" onConfirm={onConfirm} />);
    await userEvent.click(screen.getByText("Confirm"));
    expect(onConfirm).toHaveBeenCalledOnce();
  });

  it("live approval needs the symbol typed exactly", async () => {
    const onConfirm = vi.fn();
    render(<ApprovalConfirm {...base} decision="approve" mode="live" onConfirm={onConfirm} />);
    const confirm = screen.getByText("Confirm");
    expect(confirm).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Type INFY to confirm"), "TCS");
    expect(confirm).toBeDisabled(); // the wrong symbol does not unlock it
    await userEvent.clear(screen.getByLabelText("Type INFY to confirm"));
    await userEvent.type(screen.getByLabelText("Type INFY to confirm"), "infy");
    expect(confirm).toBeEnabled(); // case does not matter, the symbol does
    await userEvent.click(confirm);
    expect(onConfirm).toHaveBeenCalledOnce();
  });

  it("rejecting is never gated, even live", () => {
    render(<ApprovalConfirm {...base} decision="reject" mode="live" onConfirm={() => {}} />);
    expect(screen.getByText("Confirm")).toBeEnabled();
    expect(screen.queryByLabelText("Type INFY to confirm")).toBeNull();
  });
});

describe("ModeBadge", () => {
  it("says PAPER unless the deployment is live, and never guesses live", () => {
    const { rerender } = render(<ModeBadge mode={undefined} />);
    expect(screen.getByText("PAPER")).toBeInTheDocument();
    rerender(<ModeBadge mode="live" />);
    expect(screen.getByText("LIVE")).toBeInTheDocument();
    rerender(<ModeBadge mode="local" />);
    expect(screen.getByText("PAPER")).toBeInTheDocument();
  });
});
