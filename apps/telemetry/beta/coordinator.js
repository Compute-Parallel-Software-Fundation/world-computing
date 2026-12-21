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

// A single conditional write reserves both the daily quota and the owner's only slot.
function currentJob(previous, now) {
	if (!previous) return null;
	const { id, state, expires } = previous;
	return {
		id,
		state: state === "queued" && expires <= now ? "expired" : state,
		expires,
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
	} else if (action !== "status" && action !== "enqueue" && !transition) {
		return { status: 400 };
	} else if (action !== "status" && !user) return { status: 403 };

	const policy = await read(table, "policy", "diagnostics");
	const paused = policy !== null && policy.paused !== false;
	if (paused && (action === "enqueue" || action === "simulate"))
		return { status: 503 };
	const previous = user ? await read(table, "diagnostic", owner) : null;
	const day = new Date(now).toISOString().slice(0, 10);
	let used = previous?.day === day ? previous.used : 0;
	let job = currentJob(previous, now);
	if (action === "enqueue") {
		if (job?.state === "queued") return { status: 409 };
		if (used >= quota) return { status: 429 };
		job = { id: randomUUID(), state: "queued", expires: now + 120000 };
		used++;
	}
	if (transition) {
		if (job?.id !== id) return { status: 404 };
		if (job.state !== "queued") return { status: 409 };
		// The simulator consumes only a fixed diagnostic, never a prompt or a model.
		job.state = action === "cancel" ? "cancelled" : "simulated";
	}
	if (transition || action === "enqueue") {
		const row = {
			partitionKey: "diagnostic",
			rowKey: owner,
			day,
			used,
			...job,
		};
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
