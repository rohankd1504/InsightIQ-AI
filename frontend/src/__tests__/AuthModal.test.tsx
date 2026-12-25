import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthModal } from "@/components/AuthModal";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/DatasetProvider";

vi.mock("@/components/DatasetProvider", () => ({
  useApp: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  apiFetch: vi.fn(),
}));

const mockUseApp = vi.mocked(useApp);
const mockApiFetch = vi.mocked(apiFetch);

function setupAppMock(
  authModalOpen = true,
  authModalMode: "login" | "register" = "login",
  authModalNonce = 0
) {
  const setAuthModalOpen = vi.fn();
  const loginUser = vi.fn();
  const openAuthModal = vi.fn();
  mockUseApp.mockReturnValue({
    authModalOpen,
    setAuthModalOpen,
    authModalMode,
    authModalNonce,
    openAuthModal,
    loginUser,
  } as unknown as ReturnType<typeof useApp>);
  return { setAuthModalOpen, loginUser, openAuthModal };
}

describe("AuthModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/");
  });

  it("renders nothing when closed", () => {
    setupAppMock(false);
    const { container } = render(<AuthModal />);

    expect(container).toBeEmptyDOMElement();
  });

  it("opens in Sign In mode", () => {
    setupAppMock(true);
    render(<AuthModal />);

    expect(screen.getByText("Sign in to InsightIQ AI")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign In" })).toBeInTheDocument();
    expect(screen.getByPlaceholderText("you@company.com")).toBeInTheDocument();
  });

  it("opens directly in Register mode when authModalMode is register", () => {
    setupAppMock(true, "register", 1);
    render(<AuthModal />);

    expect(screen.getByText("Create your account")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create Account" })).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Alex Rivera")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("At least 12 characters")).toHaveAttribute(
      "minLength",
      "12"
    );
  });

  it("switches to Register mode and enforces 12-character minLength on password", () => {
    setupAppMock(true);
    render(<AuthModal />);

    fireEvent.click(screen.getByRole("button", { name: "Create an account" }));

    expect(screen.getByText("Create your account")).toBeInTheDocument();
    const passwordInput = screen.getByPlaceholderText("At least 12 characters");
    expect(passwordInput).toHaveAttribute("minLength", "12");
    expect(passwordInput).toHaveAttribute("type", "password");
  });

  it("switches to Forgot Password mode and displays generic server message without exposing tokens in production mode", async () => {
    setupAppMock(true);
    mockApiFetch.mockResolvedValueOnce({
      message: "If an account exists for that email, a reset link has been sent.",
      dev_mode: false,
    });

    render(<AuthModal />);

    fireEvent.click(screen.getByRole("button", { name: "Forgot password?" }));
    expect(screen.getByText("Reset your password")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("you@company.com"), {
      target: { value: "user@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send Reset Link" }));

    await waitFor(() => {
      expect(
        screen.getByText("If an account exists for that email, a reset link has been sent.")
      ).toBeInTheDocument();
    });

    expect(mockApiFetch).toHaveBeenCalledWith("/api/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email: "user@example.com" }),
    });
    expect(screen.queryByText(/Dev Mode Reset Token/i)).not.toBeInTheDocument();
    expect(screen.queryByText("Set a new password")).not.toBeInTheDocument();
  });

  it("closes when close button is clicked", () => {
    const { setAuthModalOpen } = setupAppMock(true);
    render(<AuthModal />);

    const headerButtons = screen.getAllByRole("button");
    const closeButton = headerButtons[0];
    fireEvent.click(closeButton);

    expect(setAuthModalOpen).toHaveBeenCalledWith(false);
  });

  it("handles reset_token query param by opening reset mode and stripping token from URL", async () => {
    window.history.replaceState({}, "", "/?reset_token=secret-reset-abc&tab=profile");
    const { setAuthModalOpen } = setupAppMock(true);

    render(<AuthModal />);

    await waitFor(() => {
      expect(screen.getByText("Set a new password")).toBeInTheDocument();
    });

    expect(setAuthModalOpen).toHaveBeenCalledWith(true);
    expect(window.location.search).toBe("?tab=profile");
    expect(window.location.href).not.toContain("reset_token");
    expect(screen.queryByText(/Dev Mode Reset Token/i)).not.toBeInTheDocument();
    expect(screen.getByPlaceholderText("At least 12 characters")).toHaveAttribute(
      "minLength",
      "12"
    );
  });
});
