import { describe, expect, test } from "bun:test";
import { join } from "node:path";
import {
  htmlToText,
  keywordTotal,
  normalizeId,
  parseDetail,
  parseKeywordResults,
  parseListing,
  parseRelativeDate,
  parseSpanishDate,
  stripTracking,
} from "../src/helpers";

const fixture = (name: string) => Bun.file(join(import.meta.dir, "fixtures", name)).text();
// The day the fixtures were captured; dates on cards are relative to it.
const TODAY = new Date("2026-11-10T12:00:00Z");

describe("keyword results (/jobs?q=full stack)", () => {
  test("parses every card and the portal-reported total", async () => {
    const { total, cards } = parseKeywordResults(await fixture("keyword-full-stack.html"), TODAY);
    expect(total).toBe(45);
    expect(cards).toHaveLength(3);
    expect(cards[0]).toEqual({
      id: "1035ed56-0ab7-4202-b8f0-0ee55db409c9",
      title: "Mobile Engineer (Argentina, All Levels)",
      company: "Sezzle",
      location: "Argentina",
      date: "2026-11-06",
      url: "https://www.startupsargentina.com/empleos/sezzle/1035ed56-0ab7-4202-b8f0-0ee55db409c9/mobile-engineer-argentina-all-levels",
      dateText: "6 nov",
      dateApproximate: false,
      department: "DV-Development",
      workMode: null,
      companySlug: "sezzle",
    });
    expect(cards[2].title).toBe("Senior Security Engineer, Network & Zero Trust");
    expect(cards[2].location).toBe("Argentina, Remote");
  });

  test("an empty result page yields total 0 and no cards", async () => {
    const html = await fixture("keyword-empty.html");
    expect(keywordTotal(html)).toBe(0);
    expect(parseKeywordResults(html, TODAY).cards).toEqual([]);
  });

  test("one malformed card does not break the rest", async () => {
    const html = (await fixture("keyword-full-stack.html")).replace(
      '<article class="job-card"',
      '<article class="job-card"><h2>broken</h2></article><article class="job-card"',
    );
    expect(parseKeywordResults(html, TODAY).cards).toHaveLength(3);
  });
});

describe("browse listing (/empleos?area=engineering&modo=remoto&page=2)", () => {
  test("parses rows, work mode, approximate dates and the pager", async () => {
    const { page, totalPages, cards } = parseListing(await fixture("listing-engineering-remoto-p2.html"), TODAY);
    expect(page).toBe(2);
    expect(totalPages).toBe(2);
    expect(cards).toHaveLength(3);
    expect(cards[1]).toMatchObject({
      id: "44d1be0a-05e1-4aea-934e-dd0b7d4c2d24",
      title: "Software Engineer Ssr",
      company: "Litebox",
      location: "LATAM",
      workMode: "Remoto",
      dateText: "hace 8 semanas",
      date: "2026-09-15",
      dateApproximate: true,
      url: "https://www.startupsargentina.com/empleos/litebox/44d1be0a-05e1-4aea-934e-dd0b7d4c2d24/software-engineer-ssr",
    });
  });
});

describe("detail page", () => {
  test("takes visible fields, the JSON-LD date and the rendered description", async () => {
    const job = parseDetail(await fixture("detail-sezzle-data-engineer.html"), "f0d5a302-5b45-494d-b96b-f3bc6c9acfc6", TODAY);
    expect(job).toMatchObject({
      id: "f0d5a302-5b45-494d-b96b-f3bc6c9acfc6",
      title: "Data Engineer II, Credit Reporting",
      company: "Sezzle",
      location: "Argentina",
      date: "2026-11-06",
      department: "DS-Data Science",
      url: "https://www.startupsargentina.com/empleos/sezzle/f0d5a302-5b45-494d-b96b-f3bc6c9acfc6/data-engineer-ii-credit-reporting",
      applyUrl: "https://job-boards.greenhouse.io/sezzle/jobs/8061192003",
      facts: { "Ubicación": "Argentina", Publicada: "6 de noviembre de 2026" },
    });
    expect(job.description).toStartWith("The salary range for this role is $2,800 - $4,500 per month");
    expect(job.description).toContain("About the Role:\n\nWe are seeking");
    expect(job.description).toContain("\n- Own recurring credit bureau furnishing operations");
    // The action bar (Guardar / Ya me postulé / Aplicar) is not part of the description.
    expect(job.description).not.toMatch(/Guardar|Ya me postulé|Aplicar/);
  });
});

describe("dates", () => {
  test("short Spanish dates take the most recent past year", () => {
    expect(parseSpanishDate("6 nov", TODAY)).toBe("2026-11-06");
    expect(parseSpanishDate("28 dic", new Date("2027-01-05T00:00:00Z"))).toBe("2026-12-28");
    expect(parseSpanishDate("6 de noviembre de 2026", TODAY)).toBe("2026-11-06");
    expect(parseSpanishDate("31 feb", TODAY)).toBeNull();
    expect(parseSpanishDate("Remoto", TODAY)).toBeNull();
  });

  test("relative ages: days exact, weeks/months approximate", () => {
    expect(parseRelativeDate("hoy", TODAY)).toEqual({ date: "2026-11-10", approximate: false });
    expect(parseRelativeDate("ayer", TODAY)).toEqual({ date: "2026-11-09", approximate: false });
    expect(parseRelativeDate("hace 4 días", TODAY)).toEqual({ date: "2026-11-06", approximate: false });
    expect(parseRelativeDate("hace 3 semanas", TODAY)).toEqual({ date: "2026-10-20", approximate: true });
    expect(parseRelativeDate("hace un mes", TODAY)).toEqual({ date: "2026-10-11", approximate: true });
    expect(parseRelativeDate("la semana pasada", TODAY)).toBeNull();
  });
});

describe("normalizeId", () => {
  const uuid = "f0d5a302-5b45-494d-b96b-f3bc6c9acfc6";
  test("a UUID resolves through the redirecting placeholder path", () => {
    expect(normalizeId(uuid.toUpperCase())).toEqual({ id: uuid, path: `/empleos/x/${uuid}/x` });
  });
  test("a posting URL keeps its canonical path, minus query", () => {
    expect(
      normalizeId(`https://www.startupsargentina.com/empleos/sezzle/${uuid}/data-engineer-ii-credit-reporting?from=jobs&q=python`),
    ).toEqual({ id: uuid, path: `/empleos/sezzle/${uuid}/data-engineer-ii-credit-reporting` });
    expect(normalizeId(`startupsargentina.com/empleos/sezzle/${uuid}`)).toEqual({ id: uuid, path: `/empleos/sezzle/${uuid}/x` });
  });
  test("other hosts, look-alikes and non-posting paths are rejected", () => {
    expect(normalizeId("https://job-boards.greenhouse.io/sezzle/jobs/8061192003")).toBeNull();
    expect(normalizeId(`https://startupsargentina.com.evil.io/empleos/a/${uuid}/b`)).toBeNull();
    expect(normalizeId(`https://startupsargentina.com@evil.io/empleos/a/${uuid}/b`)).toBeNull();
    expect(normalizeId("https://www.startupsargentina.com/startups/sezzle")).toBeNull();
    expect(normalizeId("sezzle")).toBeNull();
  });
});

describe("misc", () => {
  test("stripTracking removes only utm_* parameters", () => {
    expect(stripTracking("https://x.io/jobs/1?id=7&utm_source=startupsargentina&utm_medium=referral")).toBe(
      "https://x.io/jobs/1?id=7",
    );
    expect(stripTracking("mailto:jobs@example.com")).toBe("mailto:jobs@example.com");
  });
  test("htmlToText keeps list items together and paragraphs apart", () => {
    expect(htmlToText("<p>Intro</p><ul><li>One</li><li>Two</li></ul><p>Outro</p>")).toBe(
      "Intro\n\n- One\n- Two\n\nOutro",
    );
  });
});
