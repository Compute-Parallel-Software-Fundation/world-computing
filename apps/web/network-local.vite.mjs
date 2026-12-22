import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { defineConfig } from "vite";

const fileName = "WCN-2.5.0-x64.exe";
const sha256 = "E14C522E8F190C9053863597AF1BC6A856713D55BA509F142D394DD812BF7A7F";

export default defineConfig({
	plugins: [
		{
			name: "local-windows-preview",
			buildStart() {
				const source = readFileSync(new URL(`../../dist/wcn/${fileName}`, import.meta.url));
				const hash = createHash("sha256").update(source).digest("hex").toUpperCase();
				if (hash !== sha256) {
					this.error(`Empreinte SHA-256 incorrecte pour ${fileName}`);
				}
				this.emitFile({ type: "asset", fileName, source });
			},
		},
	],
});
