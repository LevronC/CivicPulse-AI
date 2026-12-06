import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";

export default defineConfig([
  ...nextVitals,
  {
    files: [
      "features/events/hooks/use-events.ts",
      "features/intelligence/hooks/use-intelligence.ts",
      "features/news/hooks/use-blavity-feed.ts",
    ],
    // Preserve the existing loading resets during this framework-only migration.
    // These hooks synchronize async requests; their behavior is regression-tested.
    rules: { "react-hooks/set-state-in-effect": "off" },
  },
  globalIgnores([".next/**", "next-env.d.ts", "playwright-report/**", "test-results/**"]),
]);
