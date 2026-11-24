import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChatText } from "./ChatText";

describe("ChatText", () => {
  it("renders bold text as strong, without the asterisks", () => {
    render(<ChatText text="A **14 %** chance of a re-rating." />);
    expect(screen.getByText("14 %").tagName).toBe("STRONG");
    expect(document.body.textContent).not.toContain("**");
  });

  it("renders bullet lines as a list", () => {
    render(<ChatText text={"Outcomes:\n\n* first point\n* second point"} />);
    const items = screen.getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual(["first point", "second point"]);
    expect(screen.getByText("Outcomes:")).toBeInTheDocument();
  });

  it("renders numbered lines as an ordered list", () => {
    render(<ChatText text={"1. base rates\n2. evidence\n3. no edge"} />);
    const list = screen.getByRole("list");
    expect(list.tagName).toBe("OL");
    expect(screen.getAllByRole("listitem")).toHaveLength(3);
  });

  it("keeps each point's own number when bullets interrupt a numbered list", () => {
    render(<ChatText text={"1. base rates\n* detail a\n2. evidence\n* detail b\n3. no edge"} />);
    const lists = document.querySelectorAll("ol");
    expect(Array.from(lists).map((ol) => ol.getAttribute("start"))).toEqual(["1", "2", "3"]);
  });

  it("splits paragraphs on blank lines", () => {
    render(<ChatText text={"First paragraph.\n\nSecond paragraph."} />);
    expect(screen.getByText("First paragraph.").tagName).toBe("P");
    expect(screen.getByText("Second paragraph.").tagName).toBe("P");
  });

  it("shows both citation styles as markers and uses the fact as the tooltip", () => {
    render(<ChatText text="Re-rating is 14% [F1] and range 72%【F2】." facts={["rerate 14%", "range 72%"]} />);
    expect(screen.getByText("F1")).toHaveAttribute("title", "rerate 14%");
    expect(screen.getByText("F2")).toHaveAttribute("title", "range 72%");
    expect(document.body.textContent).not.toContain("[F1]");
    expect(document.body.textContent).not.toContain("【");
  });

  it("puts each fact of a run-on template answer on its own line", () => {
    const template =
      "TCS over 5 sessions: re-rating probability 14%. [F1] TCS over 5 sessions: range-bound probability 72%. [F2] No edge: base rate. [F3]";
    render(<ChatText text={template} />);
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("TCS over 5 sessions: re-rating probability 14%.");
    expect(items[2]).toHaveTextContent("No edge: base rate.");
  });

  it("leaves a single cited sentence as a paragraph", () => {
    render(<ChatText text="Only one fact is available. [F1]" />);
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("never turns text into markup", () => {
    render(<ChatText text={'<img src=x onerror="alert(1)"> and <b>bold</b>'} />);
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("b")).toBeNull();
    expect(document.body.textContent).toContain("<b>bold</b>");
  });
});
