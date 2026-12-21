const container =
	"https://stocnmetricschn001.blob.core.windows.net/ocn-pilot-101";
const files = [
	"OpenCompute-Offline-x64.exe",
	"OCN-Pilote-1.0.1-x64.zip",
	"OpenCompute-source.zip",
	"SHA256SUMS",
];
const block = 4 * 1024 * 1024;

// Keep the read-only container SAS on the server and recheck membership per block.
async function download({ id, offset }, sas = process.env.OCN_PILOT_SAS) {
	if (
		!files.includes(id) ||
		!Number.isSafeInteger(offset) ||
		offset < 0 ||
		offset >= 2 ** 31 ||
		offset % block !== 0
	)
		return { status: 400 };
	if (!sas) return { status: 503 };
	const response = await fetch(`${container}/${id}?${sas}`, {
		headers: { Range: `bytes=${offset}-${offset + block - 1}` },
		redirect: "error",
		signal: AbortSignal.timeout(20000),
	});
	const range = /^bytes (\d+)-(\d+)\/(\d+)$/.exec(
		response.headers.get("content-range"),
	);
	if (
		response.status !== 206 ||
		!range ||
		Number(range[1]) !== offset ||
		Number(range[2]) !== Math.min(offset + block, Number(range[3])) - 1
	)
		return { status: 502 };
	const body = Buffer.from(await response.arrayBuffer());
	if (body.length !== Number(range[2]) - offset + 1) return { status: 502 };
	return {
		status: 200,
		isRaw: true,
		headers: {
			"Content-Type": "application/octet-stream",
			"X-OCN-Size": range[3],
			"X-OCN-Version": response.headers.get("etag"),
		},
		body,
	};
}

module.exports = { download };
