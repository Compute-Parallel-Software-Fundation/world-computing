const { createHash, randomUUID } = require("node:crypto");
const { read, storage } = require("../beta/coordinator");
const { machines, machineId } = require("../beta/directory");
const { registry } = require("../network");

// Independent reference counts for four consecutive intervals of 250,000.
const counts = [22044, 19494, 18700, 18260];

async function work(table, device, command, now = Date.now()) {
	if (!device?.cpu || device.suspended || device.revoked)
		return { status: 403 };
	const claim = command?.action === "claim";
	if (!claim && command?.action !== "result") return { status: 400 };
	if (
		Object.keys(command).length !== (claim ? 1 : 3) ||
		(!claim &&
			(typeof command.lease !== "string" || !Number.isInteger(command.count)))
	)
		return { status: 400 };
	if ((await read(table, "policy", "diagnostics"))?.paused)
		return { status: 200, body: { state: "paused" } };

	// A telemetry report does not mean the volunteer started the CPU worker.
	if (claim && device.etag)
		await table.upsertEntity(
			{
				partitionKey: "cpuPresence",
				rowKey: device.id,
				seen: now,
				permission: device.etag,
			},
			"Replace",
		);

	const tasks = table.listEntities({
		queryOptions: {
			filter: "PartitionKey eq 'diagnostic' and state eq 'queued'",
		},
	});
	for await (const row of tasks) {
		if (!row.parts || row.state !== "queued" || row.expires <= now) continue;
		const parts = JSON.parse(row.parts);
		const index = claim
			? parts.findIndex((p) => !p || (p.count === undefined && p.until <= now))
			: parts.findIndex(
					(p) =>
						p?.lease === command.lease &&
						p.device === device.id &&
						p.until > now,
				);
		if (index < 0) continue;
		if ((await read(table, "access", `user-${row.rowKey}`))?.suspended)
			continue;
		let body;
		let state = "queued";
		if (claim) {
			if (parts.some((p) => p?.device === device.id && p.until > now)) continue;
			const lease = randomUUID();
			parts[index] = {
				device: device.id,
				lease,
				started: now,
				until: Math.min(now + 30000, row.expires),
			};
			body = { state: "work", index, lease };
		} else {
			if (command.count !== counts[index]) return { status: 422 };
			parts[index] = {
				device: device.id,
				count: command.count,
				started: parts[index].started ?? null,
				finished: now,
			};
			if (parts.every((p) => p?.count !== undefined)) state = "completed";
			body = { state: "accepted" };
		}
		if (!row.etag) throw new Error("ETag absent");
		try {
			await table.updateEntity(
				{
					partitionKey: "diagnostic",
					rowKey: row.rowKey,
					id: row.id,
					day: row.day,
					used: row.used,
					expires: row.expires,
					state,
					parts: JSON.stringify(parts),
				},
				"Replace",
				{ etag: row.etag },
			);
			return { status: 200, body };
		} catch (error) {
			if (error.statusCode === 412) return { status: 409 };
			throw error;
		}
	}
	return claim ? { status: 200, body: { state: "idle" } } : { status: 409 };
}

module.exports = async function cpu(context, req) {
	const headers = {
		"Cache-Control": "no-store",
		"Content-Type": "application/json",
	};
	try {
		const token = req.headers?.["x-ocn-agent"];
		if (!/^[a-f0-9]{64}$/.test(token)) {
			context.res = { status: 401, headers, body: { error: "agent" } };
			return;
		}
		const table = storage(process.env.OCN_BETA_SAS);
		const devices = await machines(table, registry().agents);
		const id = machineId(createHash("sha256").update(token).digest("hex"));
		const result = await work(table, devices.get(id), req.body);
		context.res = { ...result, headers, body: result.body ?? { error: "cpu" } };
	} catch {
		context.log.error("Service CPU indisponible");
		context.res = { status: 503, headers, body: { error: "service" } };
	}
};
module.exports.work = work;
