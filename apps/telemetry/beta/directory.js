const { createHash } = require("node:crypto");
const { read, currentJob, coordinate } = require("./coordinator");

const machineId = (digest) => createHash("sha256").update(digest).digest("hex");
const validId = (id) => typeof id === "string" && /^[a-f0-9]{64}$/.test(id);

async function partition(table, name) {
	const rows = new Map();
	for await (const row of table.listEntities({
		queryOptions: { filter: `PartitionKey eq '${name}'` },
	}))
		rows.set(row.rowKey, row);
	return rows;
}

async function machines(table, configured, access = null) {
	const devices = new Map(
		configured.map((agent) => {
			const id = machineId(agent.digest);
			return [
				id,
				{
					id,
					owner: agent.owner,
					country: agent.country,
					legacy: true,
					revoked: false,
				},
			];
		}),
	);
	access ??= await partition(table, "access");
	for (const row of access.values()) {
		if (!row.rowKey.startsWith("pc-")) continue;
		const id = row.rowKey.slice(3);
		const original = devices.get(id);
		if (row.legacy && !original && !row.revoked) continue;
		devices.set(id, {
			...original,
			id,
			owner: row.owner,
			revoked: row.revoked,
			cpu: row.cpu === true,
			etag: row.etag,
			legacy: row.legacy,
		});
	}
	for (const device of devices.values())
		device.suspended = access.get(`user-${device.owner}`)?.suspended === true;
	return devices;
}

async function save(table, record, etag) {
	try {
		if (etag) await table.updateEntity(record, "Replace", { etag });
		else await table.createEntity(record);
		return { status: 200, body: { saved: true } };
	} catch (error) {
		if ([409, 412].includes(error.statusCode)) return { status: 409 };
		throw error;
	}
}

function gpuPreview(device, cards, probe, session, fresh, busy, now) {
	const card = cards.length === 1 ? cards[0] : null;
	const active = session && session.seen <= now && now - session.seen < 45000;
	const offered = active && card ? Math.min(card.free, session.offered) : 0;
	const reason =
		device.revoked || device.suspended || !device.etag
			? "blocked"
			: !fresh
				? "offline"
				: !card
					? "unknown"
					: !active
						? "inactive"
						: !session.offered
							? "unavailable"
							: !probe || now - probe.seen >= 86400000
								? "diagnostic"
								: offered < 1024
									? "memory"
									: card.load == null || card.temp == null || card.watts == null
										? "unknown"
										: busy ||
												card.load >= 50 ||
												card.temp >= 75 ||
												card.watts >= 75
											? "busy"
											: "candidate";
	return {
		reason,
		offered,
		energy: active ? session.wh : null,
		free: card?.free ?? null,
		load: card?.load ?? null,
		probe: probe
			? {
					cuda: probe.cuda,
					vulkan: probe.vulkan,
					ms: probe.ms,
					watts: probe.watts,
					joules: probe.joules,
					seen: probe.seen,
				}
			: null,
	};
}

async function overview(table, identity, network, now, paused) {
	const [profiles, tasks, readings, access, presence, probes, sessions] =
		await Promise.all([
			partition(table, "member"),
			partition(table, "diagnostic"),
			network.readings(),
			partition(table, "access"),
			partition(table, "cpuPresence"),
			partition(table, "gpuProbe"),
			partition(table, "gpuSession"),
		]);
	const jobs = Array.from(tasks, ([owner, row]) => ({
		owner,
		...currentJob(row, now, true),
	}));
	const assigned = new Set(
		jobs.flatMap(
			(job) =>
				job.parts?.filter((p) => p.state === "assigned").map((p) => p.device) ??
				[],
		),
	);
	const devices = await machines(table, network.agents, access);
	const day = new Date(now).toISOString().slice(0, 10);
	const members = Array.from(profiles, ([id, p]) => {
		const policy = access.get(`user-${id}`);
		const task = tasks.get(id);
		return {
			id,
			name: p.name,
			email: p.email,
			roles: p.roles.split(" "),
			self: id === identity.owner,
			quota: policy?.quota ?? 20,
			suspended: policy?.suspended ?? false,
			version: policy?.etag ?? "",
			used: task?.day === day ? task.used : 0,
		};
	});
	const computers = Array.from(devices.values(), (device) => {
		const row = readings.find(
			(r) => r.RowKey === device.id && r.PartitionKey === "live",
		);
		const cards = row ? JSON.parse(row.report).cards : [];
		const worker = presence.get(device.id);
		const recent =
			device.cpu &&
			worker &&
			worker.permission === device.etag &&
			now - worker.seen < 35000;
		const online = !!row && now - Date.parse(row.Timestamp) < 60000;
		const state = device.revoked
			? "revoked"
			: device.suspended
				? "suspended"
				: device.cpu && assigned.has(device.id)
					? "working"
					: recent && !paused
						? "ready"
						: online || recent
							? "online"
							: "offline";
		return {
			id: device.id,
			owner: device.owner,
			revoked: device.revoked,
			cpu: device.cpu === true,
			suspended: device.suspended,
			unlinked: device.legacy && !profiles.has(device.owner),
			version: device.etag ?? "",
			last: row?.Timestamp ?? null,
			state,
			online: ["working", "ready", "online"].includes(state),
			gpus: cards.length,
			gpu: gpuPreview(
				device,
				cards,
				probes.get(device.id),
				sessions.get(device.id),
				online,
				assigned.has(device.id),
				now,
			),
			vram: cards.reduce((total, card) => total + card.total, 0),
		};
	});
	// Planning only: no GPU command, lease or contribution permission exists.
	const candidates = computers
		.filter((pc) => pc.gpu.reason === "candidate")
		.sort(
			(a, b) =>
				a.gpu.load - b.gpu.load ||
				b.gpu.offered - a.gpu.offered ||
				a.gpu.probe.ms - b.gpu.probe.ms ||
				a.id.localeCompare(b.id),
		);
	const gpuPlan =
		!paused && candidates.length
			? Array.from(
					{ length: 4 },
					(_, i) => candidates[i % candidates.length].id,
				)
			: [];
	return { members, computers, jobs, updated: now, gpuPlan };
}

async function manage(table, identity, command, network, now) {
	if (!identity.roles.includes("OCN.Admin")) return { status: 403 };
	const { operation, member, id, version } = command;
	if (typeof version !== "string") return { status: 400 };
	if (operation === "revoke" || operation === "link" || operation === "cpu") {
		const device = (await machines(table, network.agents)).get(id);
		if (!device || device.revoked || version !== (device.etag ?? ""))
			return { status: 409 };
		if (operation === "link" && (!device.legacy || device.etag))
			return { status: 409 };
		if (
			operation === "cpu" &&
			(typeof command.enabled !== "boolean" ||
				!device.etag ||
				(command.enabled && device.suspended))
		)
			return { status: 409 };
		return save(
			table,
			{
				partitionKey: "access",
				rowKey: `pc-${id}`,
				legacy: !!device.legacy,
				owner: operation === "link" ? identity.owner : device.owner,
				revoked: operation === "revoke",
				cpu: operation === "cpu" && command.enabled,
			},
			device.etag,
		);
	}
	if (!validId(member)) return { status: 400 };
	const profile = await read(table, "member", member);
	if (!profile) return { status: 404 };
	const key = `user-${member}`;
	const previous = await read(table, "access", key);
	if (version !== (previous?.etag ?? "")) return { status: 409 };
	if (operation === "approve") {
		if (!validId(command.digest)) return { status: 400 };
		if (previous?.suspended) return { status: 403 };
		const devices = await machines(table, network.agents);
		const pc = machineId(command.digest);
		if (
			devices.has(pc) ||
			(await read(table, "access", `pc-${pc}`)) ||
			[...devices.values()].filter((d) => !d.revoked).length >= 100
		)
			return { status: 409 };
		return save(table, {
			partitionKey: "access",
			rowKey: `pc-${pc}`,
			owner: member,
			legacy: false,
			revoked: false,
		});
	}
	if (
		operation !== "member" ||
		!Number.isInteger(command.quota) ||
		command.quota < 0 ||
		command.quota > 100 ||
		typeof command.suspended !== "boolean"
	)
		return { status: 400 };
	if (command.suspended && member === identity.owner) return { status: 403 };
	return save(
		table,
		{
			partitionKey: "access",
			rowKey: key,
			quota: command.quota,
			suspended: command.suspended,
		},
		previous?.etag,
	);
}

async function handle(table, identity, command, network, now = Date.now()) {
	const { owner, name, email, roles } = identity;
	const policy = await read(table, "access", `user-${owner}`);
	if (policy?.suspended) return { status: 403 };
	if (command?.action === "admin") {
		const result = await manage(table, identity, command, network, now);
		if (result.status !== 200) return result;
		command = { action: "status" };
	}
	if (command?.action === "status") {
		const profile = await read(table, "member", owner);
		const roleList = roles.join(" ");
		if (
			!profile ||
			profile.name !== name ||
			profile.email !== email ||
			profile.roles !== roleList
		)
			await table.upsertEntity(
				{ partitionKey: "member", rowKey: owner, name, email, roles: roleList },
				"Replace",
			);
	}
	const result = await coordinate(
		table,
		identity,
		command,
		now,
		policy?.quota ?? 20,
	);
	if (result.status === 200 && roles.includes("OCN.Admin")) {
		result.body.admin = await overview(
			table,
			identity,
			network,
			now,
			result.body.paused,
		);
	}
	return result;
}

module.exports = { handle, machines, machineId };
