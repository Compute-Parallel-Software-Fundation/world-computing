const { createHash, randomUUID } = require("node:crypto");
const { deflateSync, inflateSync } = require("node:zlib");
const { read } = require("../beta/coordinator");
const { agentRequest } = require("../cpu");

const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;
function verify(data, index, rows) {
	const size = rows * 512 * 4;
	let half;
	try {
		half = inflateSync(Buffer.from(data, "base64"), { maxOutputLength: size });
	} catch (error) {
		if (
			["Z_DATA_ERROR", "Z_BUF_ERROR", "ERR_BUFFER_TOO_LARGE"].includes(
				error.code,
			)
		)
			return null;
		throw error;
	}
	if (half.length !== size) return null;
	for (let col = 0; col < 512; col++)
		for (let row = 0; row < rows; row++)
			if (
				half.readFloatLE((col * rows + row) * 4) !==
				512 * (1 + ((row + index * rows) % 7)) * (1 + (col % 5))
			)
				return null;
	return half;
}

async function work(table, device, command, now = Date.now()) {
	if (!device?.gpuEnabled || device.revoked || device.suspended)
		return { status: 403 };
	const adaptive = command?.action === "next" || command?.action === "block";
	const claim = command?.action === "claim" || command?.action === "next";
	if (
		typeof command?.job !== "string" ||
		!uuid.test(command.job) ||
		Object.keys(command).length !== (claim ? 2 : adaptive ? 6 : 4) ||
		(adaptive &&
			!claim &&
			(!["intel", "nvidia"].includes(command.accelerator) ||
				!Number.isSafeInteger(command.kernelUs) ||
				command.kernelUs < 1 ||
				command.kernelUs > 30000000)) ||
		(!claim &&
			((!adaptive && command.action !== "result") ||
				typeof command.lease !== "string" ||
				!uuid.test(command.lease) ||
				typeof command.data !== "string" ||
				command.data.length > 8192))
	)
		return { status: 400 };
	const policy = await read(table, "policy", "diagnostics");
	if (policy && policy.paused !== false) return { status: 503 };
	for await (const row of table.listEntities({
		queryOptions: {
			filter: adaptive
				? `PartitionKey eq 'diagnostic' and id eq '${command.job}'`
				: "PartitionKey eq 'diagnostic' and state eq 'queued'",
		},
	})) {
		if (!row.gpu || row.id !== command.job || !row.parts) continue;
		if ((await read(table, "access", `user-${row.rowKey}`))?.suspended)
			return { status: 403 };
		const parts = JSON.parse(row.parts);
		if (parts.length !== (adaptive ? 8 : 2)) return { status: 409 };
		if (adaptive && claim && row.state === "completed")
			return { status: 200, body: { state: "completed" } };
		if (row.state !== "queued" || row.expires <= now) return { status: 409 };
		const rows = 512 / parts.length;
		const size = rows * 512 * 4;
		const wait = { status: 200, body: { state: "waiting" } };
		if (
			adaptive &&
			claim &&
			parts.some((p) => p?.device === device.id && p.until > now)
		)
			return wait;
		const index = parts.findIndex((p) =>
			claim
				? !p || p.until <= now
				: p?.device === device.id && p.lease === command.lease && p.until > now,
		);
		if (index < 0) return adaptive && claim ? wait : { status: 409 };
		const previous = parts[index];
		const updated = {
			partitionKey: "diagnostic",
			rowKey: row.rowKey,
			gpu: true,
			id: row.id,
			day: row.day,
			used: row.used,
			expires: row.expires,
			state: "queued",
			...(row.baselineMs && { baselineMs: row.baselineMs }),
		};
		let body;
		if (claim) {
			const lease = randomUUID();
			parts[index] = {
				device: device.id,
				lease,
				started: now,
				until: Math.min(now + 30000, row.expires),
				missed: previous ? [...previous.missed, previous.device] : [],
			};
			body = { state: "work", index, lease };
		} else {
			const half = verify(command.data, index, rows);
			if (!half) return { status: 422 };
			parts[index] = {
				device: device.id,
				started: previous.started,
				finished: now,
				missed: previous.missed,
				count: size / 4,
				...(adaptive && {
					accelerator: command.accelerator,
					kernelUs: command.kernelUs,
				}),
				data: deflateSync(half).toString("base64"),
			};
			if (parts.every((p) => p?.data)) {
				const halves = parts.map((p) =>
					inflateSync(Buffer.from(p.data, "base64"), { maxOutputLength: size }),
				);
				const matrix = Buffer.alloc(parts.length * size);
				const stride = rows * 4;
				for (let col = 0; col < 512; col++)
					for (const [i, block] of halves.entries())
						block.copy(
							matrix,
							(parts.length * col + i) * stride,
							col * stride,
							(col + 1) * stride,
						);
				updated.digest = createHash("sha256").update(matrix).digest("hex");
				if (
					updated.digest !==
					"b1facd1e0de99fda6a6375283b7f529737f8ad7d8ff3a58dc15020accc0dc3b2"
				)
					throw new Error("Matrice incorrecte");
				updated.state = "completed";
				for (const p of parts) delete p.data;
			}
			body = { state: "accepted", completed: updated.state === "completed" };
		}
		if (!row.etag) throw new Error("ETag absent");
		updated.parts = JSON.stringify(parts);
		try {
			await table.updateEntity(updated, "Replace", { etag: row.etag });
			return { status: 200, body };
		} catch (error) {
			if (error.statusCode === 412) return { status: 409 };
			throw error;
		}
	}
	return { status: 409 };
}

module.exports = async function gpu(context, req) {
	return agentRequest(context, req, work, "gpu");
};
module.exports.work = work;
