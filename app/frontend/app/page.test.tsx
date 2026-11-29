import { render, screen } from "@testing-library/react";
import Home from "./page";

describe("Home", () => {
  it("renders both badge kinds and states there is no overall score", () => {
    render(<Home />);
    expect(screen.getByText("Measured")).toBeInTheDocument();
    expect(screen.getByText("Experimental")).toBeInTheDocument();
    expect(screen.getByText(/no overall score/i)).toBeInTheDocument();
  });
});
