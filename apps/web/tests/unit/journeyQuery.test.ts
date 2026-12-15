import { describe, expect, it } from "vitest";
import {
  activeLens,
  exportHref,
  lensHref,
  listHref,
  parseFilters,
  parseSort,
  toApiOptions,
} from "@/lib/journeyQuery";

describe("parseFilters", () => {
  it("keeps known keys, drops unknown and empty ones", () => {
    expect(parseFilters({ product: "acme", foo: "x", q: "" })).toEqual({ product: "acme" });
  });

  it("only accepts true/false for boolean filters", () => {
    expect(parseFilters({ complete: "yes", trainable: "true" })).toEqual({ trainable: "true" });
  });

  it("takes the first value of a repeated param", () => {
    expect(parseFilters({ framework: ["livekit", "pipecat"] })).toEqual({ framework: "livekit" });
  });
});

describe("parseSort", () => {
  it("defaults to newest first", () => {
    expect(parseSort({})).toEqual({ sort: "date", order: "desc" });
  });

  it("rejects an unknown sort key", () => {
    expect(parseSort({ sort: "drop table", order: "asc" })).toEqual({ sort: "date", order: "asc" });
  });
});

describe("lenses", () => {
  it("recognises the lens a filter set amounts to", () => {
    expect(activeLens({})).toBe("all");
    expect(activeLens({ product: "acme", trainable: "true" })).toBe("trainable");
    expect(activeLens({ trainable: "true", has_signals: "true" })).toBe("");
  });

  it("switching lens keeps non-boolean filters and replaces boolean ones", () => {
    const href = lensHref({ product: "acme", complete: "false" }, { sort: "date", order: "desc" }, "signals");
    expect(href).toBe("/journeys?product=acme&has_signals=true");
  });
});

describe("links", () => {
  it("omits default sort and order from list links", () => {
    expect(listHref({ q: "abc" }, { sort: "date", order: "desc" })).toBe("/journeys?q=abc");
    expect(listHref({}, { sort: "tokens", order: "asc" })).toBe("/journeys?sort=tokens&order=asc");
  });

  it("exports exactly the filtered view", () => {
    const href = exportHref({ product: "acme", trainable: "true" }, { sort: "date", order: "desc" }, "sft");
    expect(href).toBe("/api/export?product=acme&trainable=true&sort=date&order=desc&format=sft");
  });

  it("hands booleans to the SDK as booleans", () => {
    expect(toApiOptions({ complete: "false", product: "acme" })).toEqual({ complete: false, product: "acme" });
  });
});
