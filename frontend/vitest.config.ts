import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    // No jsdom: the tests exercise pure functions and the api client, and jsdom pulls a tree
    // that needs Node 22. The few places that touch document use a stub.
    environment: "node",
    // One worker: the default pool reserves more virtual memory than this container has, and
    // vitest dies at startup before running a single test.
    pool: "forks",
    poolOptions: { forks: { singleFork: true } },
    fileParallelism: false,
    include: ["**/*.test.ts", "**/*.test.tsx"],
    // .next holds compiled copies of the same files; scanning it would run every test twice.
    exclude: ["node_modules/**", ".next/**"],
  },
  resolve: {
    alias: { "@": new URL("./", import.meta.url).pathname },
  },
});
