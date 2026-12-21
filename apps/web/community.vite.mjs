import { defineConfig } from "vite";

export default defineConfig(({ mode }) => ({
	base: "/membres/",
	build: {
		outDir: mode === "showcase" ? "dist/showcase" : "community-dist",
		rolldownOptions: { input: "community.html" },
	},
}));
