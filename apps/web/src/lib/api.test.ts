import { ApiRequestError, fetchJson } from "./api";

function mockFetch(status: number, body: string) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(body, { status })));
}

afterEach(() => vi.unstubAllGlobals());

describe("fetchJson", () => {
  it("returns JSON on success", async () => {
    mockFetch(200, '{"items":[],"next_cursor":null}');
    await expect(fetchJson("/projects")).resolves.toEqual({ items: [], next_cursor: null });
  });

  it("surfaces the API error envelope", async () => {
    mockFetch(404, '{"error":{"code":"graph_not_found","message":"graph \'x\' does not exist","details":null,"request_id":"r1"}}');
    const err = await fetchJson("/graphs/x").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiRequestError);
    expect(err).toMatchObject({ status: 404, code: "graph_not_found", requestId: "r1" });
  });

  it("survives a non-JSON body (API down behind the proxy)", async () => {
    mockFetch(500, "Internal Server Error");
    await expect(fetchJson("/projects")).rejects.toMatchObject({ status: 500, code: "api_unavailable" });
  });

  it("reports network failures", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("failed"); }));
    await expect(fetchJson("/projects")).rejects.toMatchObject({ status: 0, code: "network_error" });
  });
});
