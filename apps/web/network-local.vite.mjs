import { createHash } from "node:crypto";
import { createReadStream, existsSync, readFileSync } from "node:fs";
import { copyFile } from "node:fs/promises";
import { join } from "node:path";
import { defineConfig } from "vite";

const fileName = "WCN-2.5.0-x64.exe";
const sha256 =
	"E14C522E8F190C9053863597AF1BC6A856713D55BA509F142D394DD812BF7A7F";
const previews = [
	["full", "WCN-Full-2.5.0-x64.exe"],
	["linux", "WCN-Linux-2.5.0-x64.tar.gz"],
];
const packageUrl = (name) => new URL(`../../dist/wcn/${name}`, import.meta.url);
const lightOnly = previews.every(([, name]) => !existsSync(packageUrl(name)));

export default defineConfig({
	plugins: [
		{
			name: "local-windows-preview",
			buildStart() {
				const source = readFileSync(packageUrl(fileName));
				const hash = createHash("sha256")
					.update(source)
					.digest("hex")
					.toUpperCase();
				if (hash !== sha256) {
					this.error(`Empreinte SHA-256 incorrecte pour ${fileName}`);
				}
				this.emitFile({ type: "asset", fileName, source });
			},
			async transformIndexHtml(html) {
				if (lightOnly) return html;
				for (const [id, name] of previews) {
					const hash = createHash("sha256");
					for await (const chunk of createReadStream(packageUrl(name))) {
						hash.update(chunk);
					}
					const remote = `https://github.com/OpenSource4Manufacturing/world-computing/releases/download/wcn-2.5.0-preview.1/${name}`;
					if (
						!html.includes(remote) ||
						!html.includes(hash.digest("hex").toUpperCase())
					) {
						throw new Error(`Préversion ${id} non conforme au portail`);
					}
					html = html.replace(remote, `./${name}`);
				}
				return html;
			},
			async writeBundle({ dir }) {
				if (lightOnly) return;
				for (const [, name] of previews) {
					await copyFile(packageUrl(name), join(dir, name));
				}
			},
		},
	],
});
