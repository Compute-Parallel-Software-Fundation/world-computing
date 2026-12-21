const { createHash, randomUUID } = require("node:crypto");
const { deflateSync, inflateSync } = require("node:zlib");
const { read } = require("../beta/coordinator");
const { agentRequest } = require("../cpu");

const size = 256 * 512 * 4;
const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;
function verify(data, index) {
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
		for (let row = 0; row < 256; row++)
			if (
				half.readFloatLE((col * 256 + row) * 4) !==
				512 * (1 + ((row + index * 256) % 7)) * (1 + (col % 5))
			)
				return null;
	return half;
}

async function work(table, device, command, now = Date.now()) {
	if (!device?.gpuEnabled || device.revoked || device.suspended)
		return { status: 403 };
	const claim = command?.action === "claim";
	if (
		typeof command?.job !== "string" ||
		!uuid.test(command.job) ||
		Object.keys(command).length !== (claim ? 2 : 4) ||
		(!claim &&
			(command.action !== "result" ||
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
			filter: "PartitionKey eq 'diagnostic' and state eq 'queued'",
		},
	})) {
		if (
			!row.gpu ||
			row.id !== command.job ||
			row.state !== "queued" ||
			row.expires <= now
		)
			continue;
		if ((await read(table, "access", `user-${row.rowKey}`))?.suspended)
			return { status: 403 };
		const parts = JSON.parse(row.parts);
		const index = parts.findIndex((p) =>
			claim
				? !p || p.until <= now
				: p?.device === device.id && p.lease === command.lease && p.until > now,
		);
		if (index < 0) return { status: 409 };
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
			const half = verify(command.data, index);
			if (!half) return { status: 422 };
			parts[index] = {
				device: device.id,
				started: previous.started,
				finished: now,
				missed: previous.missed,
				count: size / 4,
				data: deflateSync(half).toString("base64"),
			};
			if (parts.every((p) => p?.data)) {
				const halves = parts.map((p) =>
					inflateSync(Buffer.from(p.data, "base64"), { maxOutputLength: size }),
				);
				const matrix = Buffer.alloc(2 * size);
				for (let col = 0; col < 512; col++)
					for (const [i, block] of halves.entries())
						block.copy(
							matrix,
							(2 * col + i) * 1024,
							col * 1024,
							(col + 1) * 1024,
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
