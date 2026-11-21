import { describe, expect, it } from "vitest";
import {
  authDestination,
  authPath,
  authReturnPath,
  safeReturnPath,
} from "@/features/auth/authNavigation";

describe("Authentication destinations", () => {
  it.each([
    "https://example.test",
    "//example.test",
    "/\\example.test",
    "/login",
    "/login/",
    "/register?next=/login",
    "/\nexample.test",
  ])("rejects unsafe or looping destinations: %s", (path) => {
    expect(safeReturnPath(path)).toBeNull();
  });
  it("preserves a diagnostic return URL through switching auth modes", () => {
    const path = "/diagnostic/attempt-1/results";
    expect(
      authReturnPath(
        null,
        new URL(authPath("register", path), "https://tef.invalid").search,
      ),
    ).toBe(path);
    expect(
      authReturnPath(
        null,
        new URL(authPath("login", path), "https://tef.invalid").search,
      ),
    ).toBe(path);
  });
  it("preserves pathname, query and fragment from a protected route", () => {
    expect(
      authReturnPath(
        {
          from: {
            pathname: "/practice",
            search: "?category=reading",
            hash: "#exercises",
          },
        },
        "",
      ),
    ).toBe("/practice?category=reading#exercises");
  });
  it("ignores an unsafe state destination and accepts a safe next parameter", () => {
    expect(
      authReturnPath(
        { from: { pathname: "//example.test" } },
        "?next=/diagnostic",
      ),
    ).toBe("/diagnostic");
  });
  it("takes a new student to the diagnostic and a returning student to their dashboard", () => {
    const user = {
      id: "student",
      email: "student@example.test",
      role: "student" as const,
    };
    expect(authDestination(user, "register", null)).toBe("/diagnostic");
    expect(authDestination(user, "login", null)).toBe("/dashboard");
    expect(
      authDestination(user, "register", "/diagnostic/attempt-1/results"),
    ).toBe("/diagnostic/attempt-1/results");
  });
  it.each([
    ["admin", "/admin"],
    ["teacher", "/teacher"],
  ] as const)("uses the %s workspace after login", (role, destination) => {
    expect(
      authDestination(
        { id: "member", email: "member@example.test", role },
        "login",
        null,
      ),
    ).toBe(destination);
  });
});
