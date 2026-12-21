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
		Object.keys(command).length !==
			(claim ? (command.job === undefined ? 1 : 2) : 3) ||
		(claim &&
			command.job !== undefined &&
			(typeof command.job !== "string" ||
				!/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(command.job))) ||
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
	const queue = [];
	for await (const row of tasks) {
		if (row.gpu || !row.parts || row.state !== "queued" || row.expires <= now)
			continue;
		const parts = JSON.parse(row.parts);
		if (claim && parts.some((p) => p?.device === device.id && p.until > now))
			return { status: 200, body: { state: "idle" } };
		queue.push({ row, parts });
	}
	// All jobs have the same TTL, so expiration order is submission order.
	queue.sort(
		(a, b) => a.row.expires - b.row.expires || a.row.id.localeCompare(b.row.id),
	);
	for (const { row, parts } of queue) {
		const retry = parts.findIndex(
			(p) => p && p.count === undefined && p.until <= now,
		);
		const index = claim
			? retry >= 0
				? retry
				: parts.findIndex((p) => !p)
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
			if (command.job && command.job !== row.id) break;
			const lease = randomUUID();
			const missed = parts[index]
				? [...(parts[index].missed ?? []), parts[index].device]
				: [];
			parts[index] = {
				missed,
				device: device.id,
				lease,
				started: now,
				until: Math.min(now + 30000, row.expires),
			};
			body = { state: "work", index, lease };
		} else {
			if (command.count !== counts[index]) return { status: 422 };
			parts[index] = {
				missed: parts[index].missed ?? [],
				device: device.id,
				count: command.count,
				started: parts[index].started ?? null,
				finished: now,
			};
			if (parts.every((p) => p?.count !== undefined)) state = "completed";
			// Faster verified workers can request the next lot sooner; old clients wait 3 s.
			const elapsed = now - (parts[index].started ?? now);
			body = {
				state: "accepted",
				delay: Math.min(3, Math.max(1, Math.ceil(elapsed / 500))),
				completed: state === "completed",
			};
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

async function agentRequest(context, req, handler, kind) {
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
		const result = await handler(table, devices.get(id), req.body);
		context.res = { ...result, headers, body: result.body ?? { error: kind } };
	} catch {
		context.log.error(`Service ${kind.toUpperCase()} indisponible`);
		context.res = { status: 503, headers, body: { error: "service" } };
	}
}
module.exports = async function cpu(context, req) {
	return agentRequest(context, req, work, "cpu");
};
module.exports.agentRequest = agentRequest;
module.exports.work = work;
