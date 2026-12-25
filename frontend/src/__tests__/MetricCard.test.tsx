import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MetricCard } from "@/components/MetricCard";

describe("MetricCard", () => {
  it("renders label and value", () => {
    render(<MetricCard label="Total Rows" value={1250} />);

    expect(screen.getByText("Total Rows")).toBeInTheDocument();
    expect(screen.getByText("1250")).toBeInTheDocument();
  });

  it("renders string values and optional sublabel", () => {
    render(
      <MetricCard
        label="Model Accuracy"
        value="94.2%"
        sublabel="Validated on holdout set"
      />
    );

    expect(screen.getByText("Model Accuracy")).toBeInTheDocument();
    expect(screen.getByText("94.2%")).toBeInTheDocument();
    expect(screen.getByText("Validated on holdout set")).toBeInTheDocument();
  });

  it("omits sublabel when not provided", () => {
    const { container } = render(<MetricCard label="Columns" value={18} />);

    expect(screen.getByText("Columns")).toBeInTheDocument();
    expect(container.querySelector(".text-gray-500")).toBeNull();
  });

  it("applies default indigo accent styling", () => {
    const { container } = render(<MetricCard label="Default" value="OK" />);
    const dot = container.querySelector(".rounded-full");

    expect(dot).toHaveClass("text-indigo-300", "bg-indigo-500/10", "border-indigo-500/20");
  });

  it.each([
    ["indigo", ["text-indigo-300", "bg-indigo-500/10", "border-indigo-500/20"]],
    ["emerald", ["text-emerald-300", "bg-emerald-500/10", "border-emerald-500/20"]],
    ["amber", ["text-amber-300", "bg-amber-500/10", "border-amber-500/20"]],
    ["cyan", ["text-cyan-300", "bg-cyan-500/10", "border-cyan-500/20"]],
    ["rose", ["text-rose-300", "bg-rose-500/10", "border-rose-500/20"]],
  ] as const)("applies %s accent variant styling", (accent, expectedClasses) => {
    const { container } = render(
      <MetricCard label={`Metric ${accent}`} value={42} accent={accent} />
    );
    const dot = container.querySelector(".rounded-full");

    expect(dot).toHaveClass(...expectedClasses);
  });
});
