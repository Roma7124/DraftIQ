import tailwindcss from "@tailwindcss/vite";
export default {
  root: "web",
  plugins: [tailwindcss()],
  build: { outDir: "../dist" },
};
