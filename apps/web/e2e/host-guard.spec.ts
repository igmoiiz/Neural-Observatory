import { request as httpRequest } from "node:http";
import { expect, test } from "@playwright/test";

// DNS rebinding: a hostile page can point its own domain at 127.0.0.1 and read
// same-origin responses. The API rejects unknown Host headers, but the rewrite
// replaces Host, so the web server must check it too (Security.md §13).
function statusFor(baseURL: string, path: string, host: string, method = "GET"): Promise<number> {
  const url = new URL(path, baseURL);
  return new Promise((resolve, reject) => {
    const req = httpRequest(
      { hostname: url.hostname, port: url.port, path: url.pathname, method, headers: { Host: host } },
      (res) => {
        res.resume();
        resolve(res.statusCode ?? 0);
      },
    );
    req.on("error", reject);
    req.end();
  });
}

for (const path of ["/api/v1/projects", "/"]) {
  test(`foreign Host headers are refused on ${path}`, async ({ baseURL }) => {
    const port = new URL(baseURL!).port;
    expect(await statusFor(baseURL!, path, `evil.example:${port}`)).toBe(400);
    expect(await statusFor(baseURL!, path, `127.0.0.1.evil.example:${port}`)).toBe(400);
    expect(await statusFor(baseURL!, path, `127.0.0.1:${port}`)).toBe(200);
    expect(await statusFor(baseURL!, path, `localhost:${port}`)).toBe(200);
  });
}
