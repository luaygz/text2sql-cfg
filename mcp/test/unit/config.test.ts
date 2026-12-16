import { describe, expect, it } from "vitest";

import { ConfigError, loadConfig } from "../../src/config.ts";

describe("loadConfig", () => {
  it("defaults to stdio against the local API, HTTP bound to loopback", () => {
    const config = loadConfig([], { T2SQL_API_TOKEN: "t" });
    expect(config.transport).toBe("stdio");
    expect(config.token).toBe("t");
    expect(config.api.target).toEqual({ kind: "tcp", url: new URL("http://127.0.0.1:8765") });
    expect(config.http).toMatchObject({
      host: "127.0.0.1",
      port: 8766,
      allowedHosts: ["127.0.0.1", "localhost", "[::1]"],
      requestsPerMinute: 120,
      asksPerMinute: 10,
    });
  });

  it("reads the transport and address from flags", () => {
    const config = loadConfig(["--http", "--port", "9000"], {});
    expect(config.transport).toBe("http");
    expect(config.http.port).toBe(9000);
  });

  it("prefers a Unix socket when one is configured", () => {
    const config = loadConfig([], { T2SQL_API_SOCKET: "/run/t2sql.sock" });
    expect(config.api.target).toEqual({ kind: "unix", socketPath: "/run/t2sql.sock" });
  });

  it.each([
    ["http://192.168.1.10:8765"],
    ["https://127.0.0.1:8765"],
    ["http://127.0.0.1:8765/prefix"],
  ])("refuses an API URL that would send the token off the machine: %s", (url) => {
    expect(() => loadConfig([], { T2SQL_API_URL: url })).toThrow(ConfigError);
  });

  it("needs explicit allowed hosts when HTTP binds beyond loopback", () => {
    expect(() => loadConfig(["--http", "--host", "0.0.0.0"], {})).toThrow(/MCP_ALLOWED_HOSTS/);
    const config = loadConfig(["--http", "--host", "0.0.0.0"], {
      MCP_ALLOWED_HOSTS: "mcp.internal",
    });
    expect(config.http.allowedHosts).toEqual(["mcp.internal"]);
  });

  it("refuses both transports, unknown flags and bad numbers", () => {
    expect(() => loadConfig(["--stdio", "--http"], {})).toThrow(ConfigError);
    expect(() => loadConfig(["--tenant", "2"], {})).toThrow(/Unknown option/);
    expect(() => loadConfig(["--port", "x"], {})).toThrow(ConfigError);
    expect(() => loadConfig([], { MCP_ASKS_PER_MINUTE: "0" })).toThrow(ConfigError);
  });
});
