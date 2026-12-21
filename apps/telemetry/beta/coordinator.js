const { randomUUID } = require("node:crypto");
const { TableClient, AzureSASCredential } = require("@azure/data-tables");

function storage(sas) {
	if (!sas) throw new Error("Configuration de la bêta absente");
	return new TableClient(
		"https://stocnmetricschn001.table.core.windows.net",
		"ocnbeta",
		new AzureSASCredential(sas),
		{ retryOptions: { maxRetries: 1 } },
	);
}

async function read(table, partitionKey, rowKey) {
	try {
		return await table.getEntity(partitionKey, rowKey);
	} catch (error) {
		if (
			error.statusCode === 404 &&
			(error.code ?? error.details?.odataError?.code) === "ResourceNotFound"
		)
			return null;
		throw error;
	}
}

function currentJob(previous, now, includeParts = false) {
	if (!previous) return null;
	const { id, state, expires } = previous;
	const parts = previous.parts ? JSON.parse(previous.parts) : null;
	const done = parts?.filter((part) => part?.count !== undefined);
	const active = state === "queued" && expires > now;
	const finished =
		state === "completed" && done?.every((p) => p.finished != null)
			? Math.max(...done.map((p) => p.finished))
			: null;
	return {
		id,
		state: state === "queued" && expires <= now ? "expired" : state,
		expires,
		...(parts && {
			...(previous.gpu
				? {
						gpu: true,
						lots: parts.length,
						digest: previous.digest ?? null,
						baselineMs: previous.baselineMs ?? null,
					}
				: { cpu: true }),
			completed: done.length,
			elapsedMs:
				finished == null ? null : Math.max(0, finished - (expires - 120000)),
			...(includeParts && {
				parts: parts.map((p, index) => ({
					number: index + 1,
					retries: p?.missed?.length ?? 0,
					device: p?.device ?? null,
					state:
						p?.count !== undefined
							? "verified"
							: !active
								? "closed"
								: !p
									? "waiting"
									: p.until > now
										? "assigned"
										: "retry",
					durationMs:
						p?.started != null && p.finished != null
							? Math.max(0, p.finished - p.started)
							: null,
					count: p?.count ?? null,
					...(p?.kernelUs && {
						kernelUs: p.kernelUs,
						accelerator: p.accelerator,
					}),
				})),
			}),
			workers: new Set(done.map((part) => part.device)).size,
			total:
				state === "completed"
					? done.reduce((sum, p) => sum + p.count, 0)
					: null,
		}),
	};
}

async function coordinate(
	table,
	identity,
	command,
	now = Date.now(),
	quota = 20,
) {
	const { owner, roles } = identity;
	const admin = roles.includes("OCN.Admin");
	const user = roles.includes("OCN.User");
	const { action, id } = command ?? {};
	const transition = action === "simulate" || action === "cancel";
	const submit =
		action === "enqueue" ||
		action === "primes" ||
		action === "matrix" ||
		action === "adaptive";
	if (
		!action ||
		Object.keys(command).length !== (transition ? 2 : 1) ||
		(transition && typeof id !== "string")
	)
		return { status: 400 };
	if (action === "pause" || action === "resume") {
		if (!admin) return { status: 403 };
		await table.upsertEntity(
			{
				partitionKey: "policy",
				rowKey: "diagnostics",
				paused: action === "pause",
			},
			"Replace",
		);
	} else if (action !== "status" && !submit && !transition) {
		return { status: 400 };
	} else if (action !== "status" && !user) return { status: 403 };

	const policy = await read(table, "policy", "diagnostics");
	const paused = policy !== null && policy.paused !== false;
	if (paused && (submit || action === "simulate")) return { status: 503 };
	const previous = user ? await read(table, "diagnostic", owner) : null;
	const day = new Date(now).toISOString().slice(0, 10);
	let used = previous?.day === day ? previous.used : 0;
	let job = currentJob(previous, now);
	if (submit) {
		if (job?.state === "queued") return { status: 409 };
		if (used >= quota) return { status: 429 };
		job = { id: randomUUID(), state: "queued", expires: now + 120000 };
		used++;
	}
	if (transition) {
		if (job?.id !== id) return { status: 404 };
		if (job.state !== "queued") return { status: 409 };
		if ((job.cpu || job.gpu) && action === "simulate") return { status: 409 };
		// The simulator consumes only a fixed diagnostic, never a prompt or a model.
		job.state = action === "cancel" ? "cancelled" : "simulated";
	}
	if (transition || submit) {
		const row = {
			partitionKey: "diagnostic",
			rowKey: owner,
			day,
			used,
			id: job.id,
			state: job.state,
			expires: job.expires,
		};
		if (action === "matrix" || action === "adaptive") {
			row.gpu = true;
			row.parts = JSON.stringify(
				Array(action === "adaptive" ? 8 : 2).fill(null),
			);
			const prior = currentJob(previous, now);
			if (
				action === "adaptive" &&
				prior?.gpu &&
				prior.lots === 2 &&
				prior.elapsedMs > 0
			)
				row.baselineMs = prior.elapsedMs;
		} else if (action === "primes")
			row.parts = JSON.stringify([null, null, null, null]);
		else if (transition && previous.parts) {
			if (previous.gpu) row.gpu = true;
			row.parts = previous.parts;
		}
		job = currentJob(row, now);
		try {
			if (!previous) await table.createEntity(row);
			else {
				if (!previous.etag) throw new Error("ETag absent");
				await table.updateEntity(row, "Replace", { etag: previous.etag });
			}
		} catch (error) {
			if ([409, 412].includes(error.statusCode)) return { status: 409 };
			throw error;
		}
	}
	return {
		status: 200,
		body: {
			roles,
			paused,
			job,
			quota,
			remaining: Math.max(0, quota - used),
			inference: false,
		},
	};
}
module.exports = { coordinate, storage, read, currentJob };
