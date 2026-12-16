#!/usr/bin/env node
/** Entry point: `node src/index.ts [--stdio | --http]` (Node 24 runs the TypeScript directly). */
import { serveStdio } from "@modelcontextprotocol/server/stdio";

import { HttpText2SqlApi } from "./api.ts";
import { ConfigError, loadConfig, USAGE } from "./config.ts";
import { startHttpServer } from "./http.ts";
import { log } from "./log.ts";
import { SlidingWindowLimiter } from "./rateLimit.ts";
import { createMcpServer } from "./server.ts";

async function main(): Promise<void> {
  const config = loadConfig(process.argv.slice(2), process.env);
  const api = new HttpText2SqlApi(config.api);
  let stop: () => Promise<void>;

  if (config.transport === "http") {
    const running = await startHttpServer(api, config.http);
    log("info", "mcp_http_listening", { url: running.url.href });
    stop = () => running.close();
  } else {
    const token = config.token;
    if (token === undefined) throw new ConfigError("stdio mode needs T2SQL_API_TOKEN");
    const askLimiter = new SlidingWindowLimiter(config.http.asksPerMinute, 60_000);
    const handle = serveStdio(() =>
      createMcpServer({ api, token, sessionKey: "stdio", askLimiter }),
    );
    stop = () => handle.close();
  }

  const shutdown = (): void => {
    stop().then(
      () => {
        api.close();
      },
      (error: unknown) => {
        log("error", "shutdown_failed", { error: String(error) });
        process.exitCode = 1;
      },
    );
  };
  process.once("SIGINT", shutdown);
  process.once("SIGTERM", shutdown);
}

main().catch((error: unknown) => {
  if (
    error instanceof ConfigError ||
    (error instanceof Error && "code" in error && String(error.code).startsWith("ERR_PARSE_ARGS"))
  ) {
    process.stderr.write(`${error.message}\n\n${USAGE}\n`);
  } else {
    log("error", "startup_failed", { error: String(error) });
  }
  process.exit(2);
});
