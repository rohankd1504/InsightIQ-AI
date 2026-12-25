import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch, getToken, setToken } from "@/lib/api";

describe("api utilities", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    localStorage.clear();
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  describe("getToken and setToken", () => {
    it("returns null when no token is stored", () => {
      expect(getToken()).toBeNull();
    });

    it("stores and retrieves a token", () => {
      setToken("jwt-token-123");
      expect(getToken()).toBe("jwt-token-123");
      expect(localStorage.getItem("insightiq_token")).toBe("jwt-token-123");
    });

    it("removes the token when set to null", () => {
      setToken("jwt-token-123");
      setToken(null);
      expect(getToken()).toBeNull();
      expect(localStorage.getItem("insightiq_token")).toBeNull();
    });
  });

  describe("apiFetch", () => {
    it("attaches Bearer token and parses JSON response", async () => {
      setToken("secret-token");
      fetchMock.mockResolvedValueOnce(
        new Response(JSON.stringify({ ok: true, id: 7 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );

      const data = await apiFetch<{ ok: boolean; id: number }>("/api/datasets");

      expect(data).toEqual({ ok: true, id: 7 });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      const [url, init] = fetchMock.mock.calls[0];
      expect(url).toBe("http://localhost:8000/api/datasets");
      const headers = new Headers(init?.headers);
      expect(headers.get("Authorization")).toBe("Bearer secret-token");
      expect(headers.get("Content-Type")).toBeNull();
    });

    it("sets Content-Type application/json when body is JSON string", async () => {
      fetchMock.mockResolvedValueOnce(
        new Response(JSON.stringify({ created: true }), { status: 201 })
      );

      const body = JSON.stringify({ email: "a@example.com" });
      await apiFetch("/api/auth/login", { method: "POST", body });

      const [, init] = fetchMock.mock.calls[0];
      const headers = new Headers(init?.headers);
      expect(headers.get("Content-Type")).toBe("application/json");
    });

    it("does not override Content-Type for FormData bodies", async () => {
      fetchMock.mockResolvedValueOnce(
        new Response(JSON.stringify({ uploaded: true }), { status: 200 })
      );

      const formData = new FormData();
      formData.append("file", new Blob(["a,b\n1,2"], { type: "text/csv" }), "data.csv");

      await apiFetch("/api/datasets/upload", { method: "POST", body: formData });

      const [, init] = fetchMock.mock.calls[0];
      const headers = new Headers(init?.headers);
      expect(headers.get("Content-Type")).toBeNull();
    });

    it("throws server detail error message on non-OK response", async () => {
      fetchMock.mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Invalid credentials" }), { status: 401 })
      );

      await expect(apiFetch("/api/auth/login", { method: "POST" })).rejects.toThrow(
        "Invalid credentials"
      );
    });

    it("throws status fallback error when error body is not JSON", async () => {
      fetchMock.mockResolvedValueOnce(new Response("Server error", { status: 500 }));

      await expect(apiFetch("/api/health")).rejects.toThrow("Request failed (500)");
    });

    it("handles 204 No Content response", async () => {
      fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));

      const result = await apiFetch<Record<string, never>>("/api/datasets/1", {
        method: "DELETE",
      });

      expect(result).toEqual({});
    });
  });
});
