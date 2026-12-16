/** JSON log lines on stderr. stdout is the stdio transport's protocol channel. */

type Level = "info" | "warn" | "error";

export function log(level: Level, message: string, fields: Record<string, unknown> = {}): void {
  const line = { ts: new Date().toISOString(), level, msg: message, ...fields };
  process.stderr.write(`${JSON.stringify(line)}\n`);
}
