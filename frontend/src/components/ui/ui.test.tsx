import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Dialog, Drawer } from "./Dialog";
import { Tabs } from "./Tabs";
import { ToastProvider, useToast } from "./Toast";
import { NoEdgeBadge, QuotaBanner, StaleBadge } from "../state/Badges";

function Harness({ onClose = () => {} }: { onClose?: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>open it</button>
      <Dialog
        open={open}
        title="Delete workspace"
        onClose={() => {
          setOpen(false);
          onClose();
        }}
      >
        <input aria-label="name" />
        <button>confirm</button>
      </Dialog>
    </>
  );
}

describe("Dialog", () => {
  it("is labelled by its title and takes focus when it opens", async () => {
    render(<Harness />);
    await userEvent.click(screen.getByText("open it"));
    const dialog = screen.getByRole("dialog", { name: "Delete workspace" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByLabelText("name")).toHaveFocus();
  });

  it("traps Tab inside, closes on Escape and returns focus to the opener", async () => {
    const onClose = vi.fn();
    render(<Harness onClose={onClose} />);
    const opener = screen.getByText("open it");
    await userEvent.click(opener);
    await userEvent.tab(); // name -> confirm
    expect(screen.getByText("confirm")).toHaveFocus();
    await userEvent.tab(); // wraps back to the first control, never out to the page
    expect(screen.getByLabelText("name")).toHaveFocus();
    await userEvent.tab({ shift: true }); // and backwards
    expect(screen.getByText("confirm")).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
  });

  it("a drawer is the same labelled modal", () => {
    render(
      <Drawer open title="Evidence" onClose={() => {}}>
        <p>quoted span</p>
      </Drawer>,
    );
    expect(screen.getByRole("dialog", { name: "Evidence" })).toBeInTheDocument();
  });
});

describe("Tabs", () => {
  it("moves with the arrow keys and shows the active panel", async () => {
    function T() {
      const [active, setActive] = useState("a");
      return (
        <Tabs
          active={active}
          onChange={setActive}
          tabs={[
            { id: "a", label: "Alpha", panel: <p>first panel</p> },
            { id: "b", label: "Beta", panel: <p>second panel</p> },
          ]}
        />
      );
    }
    render(<T />);
    expect(screen.getByText("first panel")).toBeInTheDocument();
    screen.getByRole("tab", { name: "Alpha" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Beta" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("second panel")).toBeInTheDocument();
    await userEvent.keyboard("{Home}");
    expect(screen.getByText("first panel")).toBeInTheDocument();
  });
});

describe("Toast", () => {
  it("announces politely and goes away", async () => {
    vi.useFakeTimers();
    function Button() {
      const toast = useToast();
      return <button onClick={() => toast.show("Saved")}>save</button>;
    }
    render(
      <ToastProvider ms={1000}>
        <Button />
      </ToastProvider>,
    );
    act(() => screen.getByText("save").click());
    expect(screen.getByText("Saved")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
    act(() => {
      vi.advanceTimersByTime(1100);
    });
    expect(screen.queryByText("Saved")).toBeNull();
    vi.useRealTimers();
  });
});

describe("state components", () => {
  it("say what is wrong in words", () => {
    render(
      <>
        <StaleBadge age="5 days" />
        <NoEdgeBadge reasons={["market data is stale"]} />
        <QuotaBanner what="chat turns" resetsAt="00:00 IST" />
      </>,
    );
    expect(screen.getByText("stale, 5 days old")).toBeInTheDocument();
    expect(screen.getByText("market data is stale")).toBeInTheDocument();
    expect(screen.getByText(/chat turns limit/)).toHaveTextContent("resets at 00:00 IST");
  });
});
