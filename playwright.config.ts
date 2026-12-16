import { defineConfig } from "@playwright/test";
export default defineConfig({
  timeout: 60000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:8193",
    viewport: { width: 1280, height: 720 },
  },
  webServer: {
    command:
      ".venv\\Scripts\\python.exe -m uvicorn browser_fixture:app --port 8193",
    url: "http://127.0.0.1:8193/api/state",
  },
});
