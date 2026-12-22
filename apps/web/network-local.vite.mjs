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
		"WCN-Full-2.6.1-x64.exe",
		"3F46ED917B4F37E19B28795AD5013CF5F1646D2AF8FF827D94942FDE93CBD798",
	],
	[
		"Windows portable · ZIP",
		"WCN-Portable-2.6.1-x64.zip",
		"EB241B1626D21214D5EF8C200AA60068A63CA690DDB89BAB73AE40DCA6CD9F2E",
	],
	[
		"Linux · TAR.GZ",
		"WCN-Linux-2.6.1-x64.tar.gz",
		"5B450209B941F43EC987A3E0E9FAB2E4B6CE7B1A8853EDFCB756C59A34DE5399",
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
					const remote = `https://github.com/OpenSource4Manufacturing/world-computing/releases/download/wcn-2.6.1/${name}`;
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
