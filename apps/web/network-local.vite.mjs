import { createHash } from "node:crypto";
import { createReadStream, existsSync, readFileSync } from "node:fs";
import { copyFile } from "node:fs/promises";
import { join } from "node:path";
import { defineConfig } from "vite";

const fileName = "WCN-2.5.0-x64.exe";
const sha256 =
	"E14C522E8F190C9053863597AF1BC6A856713D55BA509F142D394DD812BF7A7F";
const previews = [
	[
		"Windows Full · EXE",
		"WCN-Full-2.6.0-x64.exe",
		"908E37637AB554559C439110086F46B9283E448A0B5908E199D77B1FA0C9F0EC",
	],
	[
		"Windows portable · ZIP",
		"WCN-Portable-2.6.0-x64.zip",
		"C55ADC786CB0184B62CDF249EEBE3651297927CFA824B3A37A5798D61127A93D",
	],
	[
		"Linux · TAR.GZ",
		"WCN-Linux-2.6.0-x64.tar.gz",
		"53203C3492CCC629AB72063E968B0835ABF173BDF2AE163FEB7E3C29D98F256E",
	],
];
const packageUrl = (name) => new URL(`../../dist/wcn/${name}`, import.meta.url);
const packages = previews.filter(([, name]) =>
	existsSync(packageUrl(name)),
);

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
				for (const [id, name, expected] of packages) {
					const hash = createHash("sha256");
					for await (const chunk of createReadStream(packageUrl(name))) {
						hash.update(chunk);
					}
					const digest = hash.digest("hex").toUpperCase();
					const remote = `https://github.com/OpenSource4Manufacturing/world-computing/releases/download/wcn-2.6.0-preview.1/${name}`;
					if (
						digest !== expected ||
						!html.includes(remote) ||
						!html.includes(digest)
					) {
						throw new Error(`Préversion ${id} non conforme au portail`);
					}
					html = html.replace(remote, `./${name}`);
				}
			},
			async writeBundle({ dir }) {
				for (const [, name] of packages) {
					await copyFile(packageUrl(name), join(dir, name));
				}
			},
		},
	],
});
