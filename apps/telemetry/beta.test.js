const test = require("node:test");
const assert = require("node:assert/strict");
const { generateKeyPair, SignJWT } = require("jose");
const { authenticate } = require("./beta/identity");
const { coordinate } = require("./beta/coordinator");
const { handle, machines, machineId } = require("./beta/directory");
const beta = require("./beta");
const { work } = require("./cpu");
const { work: gpu } = require("./gpu");
const { deflateSync } = require("node:zlib");

test("Entra: signed delegated v2 access token, audience, tenant, scope and role required", async () => {
	const context = {};
	await beta(context, { method: "GET", headers: {} });
	assert.equal(context.res.status, 401);
	await beta(context, {
		method: "GET",
		headers: { authorization: "Bearer platform" },
	});
	assert.equal(context.res.body.reason, "missing_token");
	await beta(context, {
		method: "GET",
		headers: { "x-ocn-access": "Bearer malformed" },
	});
	assert.equal(context.res.body.reason, "invalid_token");
	const { privateKey, publicKey } = await generateKeyPair("RS256");
	const tid = "122af547-1901-4078-b3c0-9f19943d851f";
	const aud = "c0abbad2-467e-4c85-819d-bb9836016952";
	async function authorize(overrides) {
		const jwt = await new SignJWT({
			iss: `https://login.microsoftonline.com/${tid}/v2.0`,
			tid,
			aud,
			azp: aud,
			ver: "2.0",
			oid: "synthetic-user",
			scp: "beta.access",
			roles: ["OCN.User"],
			...overrides,
		})
			.setProtectedHeader({ alg: "RS256" })
			.setNotBefore(0)
			.setExpirationTime("1m")
			.sign(privateKey);
		return authenticate(`Bearer ${jwt}`, publicKey);
	}
	assert.deepEqual((await authorize({})).roles, ["OCN.User"]);
	assert.equal((await authorize({ aud: "other" })).status, 401);
	for (const claims of [
		{ roles: [] },
		{ tid: "other" },
		{ azp: "other" },
		{ scp: "openid" },
	])
		assert.equal((await authorize(claims)).status, 403);
});

function memory() {
	const rows = new Map();
	return {
		async *listEntities({ queryOptions: { filter } }) {
			for (const row of rows.values()) {
				const key = `PartitionKey eq '${row.partitionKey}'`;
				if (
					filter === key ||
					filter === `${key} and state eq '${row.state}'` ||
					filter === `${key} and id eq '${row.id}'`
				)
					yield row;
			}
		},
		async getEntity(p, k) {
			if (!rows.has(p + k))
				throw Object.assign(new Error(), {
					statusCode: 404,
					code: "ResourceNotFound",
				});
			return rows.get(p + k);
		},
		async createEntity(row) {
			if (rows.has(row.partitionKey + row.rowKey))
				throw Object.assign(new Error(), { statusCode: 409 });
			await this.upsertEntity(row);
		},
		async upsertEntity(row) {
			rows.set(row.partitionKey + row.rowKey, {
				...row,
				etag: crypto.randomUUID(),
			});
		},
		async updateEntity(row, mode, options) {
			if (rows.get(row.partitionKey + row.rowKey).etag !== options.etag)
				throw Object.assign(new Error(), { statusCode: 412 });
			await this.upsertEntity(row);
		},
	};
}
const user = { owner: "fixture", roles: ["OCN.User"] };
const admin = { owner: "operator", roles: ["OCN.Admin"] };
const enqueue = { action: "enqueue" };
test("Private downloads require Entra, active membership and an allowed file and range", async (t) => {
	const table = memory();
	const command = { action: "download", id: "SHA256SUMS", offset: 0 };
	const context = {};
	await beta(context, { method: "POST", headers: {}, body: command });
	assert.equal(context.res.status, 401);
	await table.upsertEntity({
		partitionKey: "access",
		rowKey: `user-${user.owner}`,
		suspended: true,
	});
	assert.equal((await handle(table, user, command, {})).status, 403);
	for (const invalid of [{ id: "../private" }, { offset: -1 }, { offset: 1 }])
		assert.equal(
			(await handle(table, admin, { ...command, ...invalid }, {})).status,
			400,
		);
	const { download } = require("./beta/download");
	t.mock.method(globalThis, "fetch", async (_, options) => {
		assert.ok(
			["bytes=0-4194303", "bytes=4194304-8388607"].includes(
				options.headers.Range,
			),
		);
		return new Response("abc", {
			status: 206,
			headers: { "Content-Range": "bytes 0-2/3", ETag: "v1" },
		});
	});
	const result = await download(command, "fixture");
	assert.equal(result.body.toString(), "abc");
	assert.equal(result.headers["X-OCN-Size"], "3");
	assert.equal(
		(await download({ ...command, offset: 4194304 }, "fixture")).status,
		502,
	);
});
test("GPU grouped leases: two machines, atomic rejection and retry", async () => {
	const table = memory();
	const a = { id: "a", gpuEnabled: true },
		b = { id: "b", gpuEnabled: true };
	const { job } = (await coordinate(table, user, { action: "adaptive" }, 0))
		.body;
	const claim = { action: "reserve", job: job.id };
	const first = (await gpu(table, a, claim, 1)).body.reservations;
	const second = (await gpu(table, b, claim, 2)).body.reservations;
	assert.deepEqual(
		first.map((p) => p.index),
		[0, 1, 2, 3],
	);
	assert.deepEqual(
		second.map((p) => p.index),
		[4, 5, 6, 7],
	);
	const blocks = first.map(({ index, lease }) => {
		const data = Buffer.alloc(64 * 512 * 4);
		for (let j = 0; j < 32768; j++)
			data.writeFloatLE(
				512 *
					(1 + ((index * 64 + (j % 64)) % 7)) *
					(1 + (Math.floor(j / 64) % 5)),
				4 * j,
			);
		return {
			lease,
			accelerator: "intel",
			kernelUs: 38,
			data: deflateSync(data).toString("base64"),
		};
	});
	const submit = { action: "submit", job: job.id, blocks };
	assert.equal((await gpu(table, b, submit, 3)).status, 409);
	assert.equal(
		(await gpu(table, a, { ...submit, blocks: [blocks[0], blocks[0]] }, 4))
			.status,
		409,
	);
	assert.equal(
		(
			await gpu(
				table,
				a,
				{ ...submit, blocks: [blocks[0], { ...blocks[1], data: "" }] },
				5,
			)
		).status,
		422,
	);
	assert.equal((await gpu(table, a, submit, 6)).body.completed, false);
	assert.equal((await gpu(table, a, submit, 7)).status, 409);
	assert.equal((await gpu(table, a, claim, 8)).body.state, "waiting");
	assert.deepEqual(
		(await gpu(table, a, claim, 30003)).body.reservations.map((p) => p.index),
		[4, 5, 6, 7],
	);
});
test("GPU adaptive: expired lease, two PCs, eight validated blocks and no manual mixing", async () => {
	const table = memory();
	const a = { id: "A", gpuEnabled: true };
	const b = { id: "B", gpuEnabled: true };
	const { job } = (await coordinate(table, user, { action: "adaptive" }, 0))
		.body;
	const next = { action: "next", job: job.id };
	assert.equal(
		(await gpu(table, a, { ...next, action: "claim" }, 1)).status,
		409,
	);
	const expired = (await gpu(table, a, next, 2)).body;
	assert.equal((await gpu(table, a, next, 3)).body.state, "waiting");
	for (let i = 0; i < 8; i++) {
		const pc = i % 2 ? a : b;
		const now = 31000 + i * 100;
		const { lease, index } = (await gpu(table, pc, next, now)).body;
		assert.equal(index, i);
		const block = Buffer.alloc(64 * 512 * 4);
		for (let j = 0; j < 64 * 512; j++)
			block.writeFloatLE(
				512 * (1 + ((64 * i + (j % 64)) % 7)) * (1 + (Math.floor(j / 64) % 5)),
				4 * j,
			);
		const result = {
			job: job.id,
			action: "block",
			lease,
			accelerator: i % 2 ? "intel" : "nvidia",
			kernelUs: 42,
			data: deflateSync(block).toString("base64"),
		};
		if (!i) {
			assert.equal(
				(await gpu(table, a, { ...result, lease: expired.lease }, now + 1))
					.status,
				409,
			);
			assert.equal(
				(await gpu(table, pc, { ...result, kernelUs: -1 }, now + 1)).status,
				400,
			);
		}
		assert.equal(
			(await gpu(table, pc, result, now + 2)).body.completed,
			i === 7,
		);
	}
	assert.equal((await gpu(table, a, next, 32000)).body.state, "completed");
	const status = (await coordinate(table, user, { action: "status" }, 32000))
		.body.job;
	assert.equal(status.workers, 2);
	assert.equal(status.total, 262144);
	assert.equal(status.completed, 8);
	assert.equal(
		status.digest,
		"b1facd1e0de99fda6a6375283b7f529737f8ad7d8ff3a58dc15020accc0dc3b2",
	);
});
test("GPU: independent permission, fixed halves, verified assembly and CPU separation", async () => {
	const table = memory();
	const network = { agents: [], readings: async () => [] };
	const id = "a".repeat(64);
	await table.createEntity({
		partitionKey: "access",
		rowKey: `pc-${id}`,
		owner: user.owner,
		cpu: true,
	});
	const pc = async () => (await machines(table, [])).get(id);
	const { job } = (await coordinate(table, user, { action: "matrix" }, 0)).body;
	const claim = { action: "claim", job: job.id };
	assert.equal((await work(table, await pc(), claim, 1)).body.state, "idle");
	assert.equal((await gpu(table, await pc(), claim, 1)).status, 403);
	const change = {
		action: "admin",
		operation: "gpu",
		id,
		version: (await pc()).etag,
		enabled: true,
	};
	assert.equal((await handle(table, user, change, network, 1)).status, 403);
	assert.equal((await handle(table, admin, change, network, 1)).status, 200);
	assert.equal((await pc()).cpu, true);
	assert.equal(
		(await coordinate(table, user, { action: "simulate", id: job.id }, 1))
			.status,
		409,
	);
	const a = await pc();
	const b = { ...a, id: "b".repeat(64) };
	const first = (await gpu(table, a, claim, 2)).body;
	const second = (await gpu(table, b, claim, 3)).body;
	assert.deepEqual([first.index, second.index], [0, 1]);
	function result(lease, start) {
		const half = Buffer.alloc(524288);
		for (let i = 0; i < 131072; i++)
			half.writeFloatLE(
				512 * (1 + ((start + (i % 256)) % 7)) * (1 + (Math.floor(i / 256) % 5)),
				i * 4,
			);
		return {
			action: "result",
			job: job.id,
			lease,
			data: deflateSync(half).toString("base64"),
		};
	}
	const left = result(first.lease, 0);
	const right = result(second.lease, 256);
	assert.equal((await gpu(table, b, left, 4)).status, 409);
	assert.equal(
		(await gpu(table, a, { ...left, data: right.data }, 4)).status,
		422,
	);
	assert.equal((await gpu(table, b, right, 5)).body.completed, false);
	assert.equal((await gpu(table, b, right, 6)).status, 409);
	assert.equal((await gpu(table, a, left, 7)).body.completed, true);
	const status = (await handle(table, user, { action: "status" }, network, 8))
		.body;
	assert.equal(status.job.total, 262144);
	assert.equal(status.job.workers, 2);
	assert.equal(
		status.job.digest,
		"b1facd1e0de99fda6a6375283b7f529737f8ad7d8ff3a58dc15020accc0dc3b2",
	);
	assert.equal(status.catalog.queued, 0);
	assert.equal(status.remaining, 19);
	assert.ok(!JSON.stringify(status).includes(left.data));
});

test("GPU: leases, pause, suspension, cancellation and late results", async () => {
	const table = memory();
	const device = { id: "pc", gpuEnabled: true };
	const { job } = (await coordinate(table, user, { action: "matrix" }, 0)).body;
	const claim = { action: "claim", job: job.id };
	const { lease } = (await gpu(table, device, claim, 1)).body;
	assert.equal(
		(await gpu(table, { ...device, revoked: true }, claim, 2)).status,
		403,
	);
	assert.equal(
		(await gpu(table, { ...device, suspended: true }, claim, 2)).status,
		403,
	);
	await coordinate(table, admin, { action: "pause" }, 3);
	assert.equal((await gpu(table, device, claim, 4)).status, 503);
	await coordinate(table, admin, { action: "resume" }, 5);
	assert.equal(
		(
			await gpu(
				table,
				device,
				{ ...claim, action: "result", lease, data: "" },
				30001,
			)
		).status,
		409,
	);
	assert.equal((await gpu(table, device, claim, 30002)).body.index, 0);
	await coordinate(table, user, { action: "cancel", id: job.id }, 30003);
	assert.equal((await gpu(table, device, claim, 30004)).status, 409);
});

test("CPU: FIFO across accounts, bounded claims, retries and private scores", async () => {
	const table = memory();
	const network = { agents: [], readings: async () => [] };
	const another = { ...user, owner: "another" };
	const primes = { action: "primes" };
	const status = { action: "status" };
	const claim = { action: "claim" };
	const later = (await coordinate(table, another, primes, 200)).body.job;
	const first = (await coordinate(table, user, primes, 100)).body.job;
	for (const id of ["slow", "fast"])
		await table.createEntity({
			partitionKey: "access",
			rowKey: `pc-${id}`,
			owner: user.owner,
			cpu: true,
		});
	const devices = await machines(table, []);
	const fast = devices.get("fast"),
		slow = devices.get("slow");
	const view = async (who, now) =>
		(await handle(table, who, status, network, now)).body;
	assert.equal((await view(another, 201)).catalog.position, 2);
	assert.equal((await view(user, 201)).catalog.estimate, null);
	assert.equal(
		(await work(table, fast, { ...claim, job: later.id }, 202)).body.state,
		"idle",
	);
	const lease = (await work(table, slow, { ...claim, job: first.id }, 203))
		.body;
	assert.equal(lease.index, 0);
	assert.equal((await work(table, slow, claim, 204)).body.state, "idle");
	const live = await view(user, 205);
	assert.deepEqual(live.catalog.regions, [
		{ country: null, ready: 1, working: 1 },
	]);
	assert.ok(live.catalog.estimate > 0);
	assert.equal(live.catalog.pending, 8);
	assert.doesNotMatch(
		JSON.stringify(live.catalog),
		/fast|slow|reliability|fixture|another/,
	);
	const retry = (await work(table, fast, claim, 30203)).body;
	assert.equal(retry.index, 0);
	const result = await work(
		table,
		fast,
		{ action: "result", lease: retry.lease, count: 22044 },
		30500,
	);
	assert.equal(result.body.delay, 1);
	const details = (await view(admin, 30501)).admin;
	assert.equal(details.jobs.find((j) => j.id === first.id).parts[0].retries, 1);
	assert.equal(
		details.computers.find((pc) => pc.id === "slow").score.reliability,
		0,
	);
	assert.deepEqual(details.computers.find((pc) => pc.id === "fast").score, {
		reliability: 100,
		samples: 1,
		ms: 297,
	});
	assert.equal((await view(user, 65204)).catalog.estimate, null);
});
test("GPU preview ranks fresh diagnostics only, never dispatches or exposes them to users", async () => {
	const table = memory();
	const rows = [];
	const network = { agents: [], readings: async () => rows };
	const now = 90000000;
	for (const [id, load, free, age] of [
		["a", 10, 2000, 1],
		["b", 5, 1200, 1],
		["c", 0, 5000, 86400000],
		["d", 0, 100, 1],
		["e", 60, 6000, 1],
		["f", 5, 2200, 1],
		["g", 0, 3000, 1],
		["h", 0, 3000, 1],
	]) {
		await table.createEntity({
			partitionKey: "access",
			rowKey: `pc-${id}`,
			owner: user.owner,
			cpu: true,
		});
		await table.createEntity({
			partitionKey: "gpuProbe",
			rowKey: id,
			seen: now - age,
			ms: 1,
			watts: 5,
			cuda: 1,
			vulkan: 2,
			joules: 2,
		});
		if (id !== "g")
			await table.createEntity({
				partitionKey: "gpuSession",
				rowKey: id,
				seen: now,
				offered: id === "h" ? 0 : 2048,
				wh: 3.5,
			});
		rows.push({
			PartitionKey: "live",
			RowKey: id,
			Timestamp: new Date(now).toISOString(),
			report: JSON.stringify({
				cards: [{ total: 8000, free, load, temp: 40, watts: 12 }],
			}),
		});
	}
	const view = async (time) =>
		(await handle(table, admin, { action: "status" }, network, time)).body
			.admin;
	assert.deepEqual((await view(now)).gpuPlan, ["f", "b", "a", "f"]);
	assert.equal(
		(await view(now)).computers.find((pc) => pc.id === "f").gpu.energy,
		3.5,
	);
	assert.deepEqual((await view(now + 45000)).gpuPlan, []);
	assert.deepEqual((await view(now + 60000)).gpuPlan, []);
	assert.equal(
		(await handle(table, user, { action: "status" }, network, now)).body.admin,
		undefined,
	);
	assert.equal(
		(await handle(table, user, { action: "gpu" }, network, now)).status,
		400,
	);
	assert.equal(
		(await work(table, { id: "a", cpu: true }, { action: "claim" }, now)).body
			.state,
		"idle",
	);
	await coordinate(table, admin, { action: "pause" }, now);
	assert.deepEqual((await view(now)).gpuPlan, []);
});
test("only admins see member profiles and jobs; quota changes preserve usage", async () => {
	const table = memory();
	const network = { agents: [], readings: async () => [] };
	const member = {
		...user,
		owner: "1".repeat(64),
		name: "Example",
		email: "test@example.org",
	};
	const call = (who, command) => handle(table, who, command, network, 100);
	const status = { action: "status" };
	const edit = {
		action: "admin",
		operation: "member",
		member: member.owner,
		quota: 1,
		suspended: false,
		version: "",
	};
	assert.equal((await call(member, status)).body.admin, undefined);
	assert.equal((await call(member, edit)).status, 403);
	await call(member, enqueue);
	const changed = await call(admin, edit);
	const entry = changed.body.admin.members.find((m) => m.id === member.owner);
	assert.equal(entry.email, member.email);
	assert.equal(entry.used, 1);
	assert.equal(changed.body.admin.jobs[0].state, "queued");
	assert.equal((await call(member, status)).body.remaining, 0);
	const job = changed.body.admin.jobs[0];
	await call(member, { action: "cancel", id: job.id });
	assert.equal((await call(member, enqueue)).status, 429);
	assert.equal((await call(admin, edit)).status, 409);
	assert.equal(
		(await call(admin, { ...edit, version: entry.version, quota: 101 })).status,
		400,
	);
	await call(admin, { ...edit, version: entry.version, quota: 5 });
	assert.equal((await call(member, status)).body.remaining, 4);
});

test("link the existing PC without changing its row; suspension and permanent revocation affect telemetry", async () => {
	const table = memory();
	const digest = "a".repeat(64);
	const legacy = { digest, owner: "b".repeat(32) };
	const id = machineId(digest);
	const network = {
		agents: [legacy],
		readings: async () => [
			{
				PartitionKey: "live",
				RowKey: id,
				Timestamp: new Date(0).toISOString(),
				report: JSON.stringify({ cards: [{ total: 8192 }] }),
			},
		],
	};
	const member = { ...user, owner: "3".repeat(64) };
	const operator = { ...admin, owner: "4".repeat(64) };
	const call = (who, command) => handle(table, who, command, network, 100);
	const change = (operation, values) =>
		call(operator, { action: "admin", operation, version: "", ...values });
	await call(member, { action: "status" });
	const linked = await change("link", { id });
	const pc = linked.body.admin.computers[0];
	assert.equal(pc.owner, operator.owner);
	assert.equal(pc.vram, 8192);
	assert.equal(pc.online, true);
	assert.equal(
		(
			await change("member", {
				member: operator.owner,
				suspended: true,
				quota: 20,
			})
		).status,
		403,
	);
	const approval = { member: member.owner, digest: "c".repeat(64) };
	const approved = await change("approve", approval);
	assert.equal(approved.status, 200);
	const fresh = approved.body.admin.computers.find(
		(c) => c.owner === member.owner,
	);
	assert.equal(fresh.cpu, false);
	const grant = { id: fresh.id, version: fresh.version, enabled: true };
	assert.equal(
		(await call(member, { action: "admin", operation: "cpu", ...grant }))
			.status,
		403,
	);
	assert.equal((await change("cpu", grant)).status, 200);
	assert.ok((await machines(table, [legacy])).get(fresh.id).cpu);
	assert.equal((await change("approve", approval)).status, 409);
	const suspended = await change("member", {
		member: member.owner,
		suspended: true,
		quota: 20,
	});
	assert.ok(
		suspended.body.admin.computers.find((c) => c.owner === member.owner)
			.suspended,
	);
	assert.equal((await call(member, enqueue)).status, 403);
	await change("revoke", { id, version: pc.version });
	assert.equal((await machines(table, [legacy])).get(id).revoked, true);
	assert.equal((await change("approve", { ...approval, digest })).status, 409);
});
test("only fixed diagnostics, per-user isolation, pause and cancellation", async () => {
	const table = memory();
	assert.equal(
		(await coordinate(table, user, { ...enqueue, prompt: "not allowed" }))
			.status,
		400,
	);
	assert.equal(
		(await coordinate(table, { ...user, roles: ["OCN.Contributor"] }, enqueue))
			.status,
		403,
	);
	const job = (await coordinate(table, user, enqueue)).body.job;
	const simulate = { action: "simulate", id: job.id };
	assert.equal(
		(await coordinate(table, { ...user, owner: "other" }, simulate)).status,
		404,
	);
	assert.equal(
		(await coordinate(table, user, { action: "pause" })).status,
		403,
	);
	await coordinate(table, admin, { action: "pause" });
	assert.equal((await coordinate(table, user, simulate)).status, 503);
	assert.equal(
		(await coordinate(table, user, { ...simulate, action: "cancel" })).body.job
			.state,
		"cancelled",
	);
	await coordinate(table, admin, { action: "resume" });
	assert.equal((await coordinate(table, user, simulate)).status, 409);
});
test("one active slot, 120s expiry, daily quota and UTC reset", async () => {
	const table = memory();
	const at = (now, command = enqueue) => coordinate(table, user, command, now);
	const results = await Promise.all([at(0), at(0)]);
	assert.deepEqual(results.map((r) => r.status).sort(), [200, 409]);
	assert.equal((await at(119999)).status, 409);
	assert.equal(
		(await at(120000, { action: "status" })).body.job.state,
		"expired",
	);
	for (let i = 1; i < 20; i++) assert.equal((await at(i * 120000)).status, 200);
	assert.equal((await at(20 * 120000)).status, 429);
	assert.equal((await at(86400000)).body.remaining, 19);
});

test("CPU: four verified shards, two workers, no replay or simulation, shared quota", async () => {
	const table = memory();
	const a = { id: "a", cpu: true },
		b = { id: "b", cpu: true };
	const claim = { action: "claim" };
	const start = await coordinate(table, user, { action: "primes" }, 0, 1);
	const id = start.body.job.id;
	assert.equal(start.body.remaining, 0);
	assert.equal(
		(await coordinate(table, user, { action: "simulate", id }, 1)).status,
		409,
	);
	for (const device of [
		{},
		{ ...a, suspended: true },
		{ ...a, revoked: true },
	]) {
		assert.equal((await work(table, device, claim, 1)).status, 403);
	}
	const result = (lease, count) => ({ action: "result", lease, count });
	const first = (await work(table, a, claim, 1)).body;
	assert.deepEqual(Object.keys(first).sort(), ["index", "lease", "state"]);
	assert.equal(
		(await work(table, b, result(first.lease, 22044), 2)).status,
		409,
	);
	assert.equal((await work(table, a, result(first.lease, 42), 2)).status, 422);
	const second = (await work(table, b, claim, 3)).body;
	assert.equal(second.index, 1);
	for (const [device, part, count] of [
		[a, first, 22044],
		[b, second, 19494],
	]) {
		assert.equal(
			(await work(table, device, result(part.lease, count), 4)).body.state,
			"accepted",
		);
		assert.equal(
			(await work(table, device, result(part.lease, count), 5)).status,
			409,
		);
	}
	for (const count of [18700, 18260]) {
		const { lease } = (await work(table, a, claim, 6)).body;
		assert.equal((await work(table, a, result(lease, count), 7)).status, 200);
	}
	const { job } = (await coordinate(table, user, { action: "status" }, 8, 1))
		.body;
	assert.equal(job.total, 78498);
	assert.equal(job.workers, 2);
	assert.equal(job.state, "completed");
	assert.equal(job.elapsedMs, 7);
	assert.equal(job.parts, undefined);
	const view = await handle(
		table,
		admin,
		{ action: "status" },
		{ agents: [], readings: async () => [] },
		9,
	);
	const parts = view.body.admin.jobs[0].parts;
	assert.deepEqual(
		parts.map((p) => [p.device, p.count, p.durationMs]),
		[
			["a", 22044, 3],
			["b", 19494, 1],
			["a", 18700, 1],
			["a", 18260, 1],
		],
	);
	assert.ok(parts.every((p) => p.state === "verified" && !("lease" in p)));
	assert.equal((await coordinate(table, user, enqueue, 9, 1)).status, 429);
});

test("CPU supervision distinguishes reporting, idle, assigned, stale and blocked PCs", async () => {
	const table = memory();
	const digest = "e".repeat(64);
	const id = machineId(digest);
	const owner = "f".repeat(64);
	const pc = {
		partitionKey: "access",
		rowKey: `pc-${id}`,
		owner,
		cpu: true,
		revoked: false,
	};
	await table.createEntity(pc);
	const network = {
		agents: [],
		readings: async () => [
			{
				PartitionKey: "live",
				RowKey: id,
				Timestamp: new Date(0).toISOString(),
				report: '{"cards":[]}',
			},
		],
	};
	const view = async (now) =>
		(await handle(table, admin, { action: "status" }, network, now)).body.admin;
	const state = async (now) => (await view(now)).computers[0].state;
	const device = (await machines(table, [])).get(id);
	assert.equal(await state(0), "online");
	await work(table, device, { action: "claim" }, 100);
	assert.equal(await state(101), "ready");
	await coordinate(table, user, { action: "primes" }, 110);
	await work(table, device, { action: "claim" }, 120);
	const live = await view(121);
	assert.equal(live.computers[0].state, "working");
	assert.deepEqual(
		live.jobs[0].parts.map((p) => p.state),
		["assigned", "waiting", "waiting", "waiting"],
	);
	assert.equal((await view(30120)).jobs[0].parts[0].state, "retry");
	assert.equal(await state(35120), "online");
	assert.equal(await state(60000), "offline");
	await work(table, device, { action: "claim" }, 130000);
	assert.equal(await state(130001), "ready");
	await table.upsertEntity({ ...pc, revoked: true });
	assert.equal(await state(130002), "revoked");
	await table.upsertEntity(pc);
	assert.equal(await state(130003), "offline");
	await table.upsertEntity({
		partitionKey: "access",
		rowKey: `user-${owner}`,
		suspended: true,
	});
	assert.equal(await state(130004), "suspended");
});

test("CPU: pause, expired leases, suspension and cancellation stop dispatch and late results", async () => {
	const table = memory();
	const device = { id: "worker", cpu: true };
	const claim = { action: "claim" };
	const id = (await coordinate(table, user, { action: "primes" }, 0)).body.job
		.id;
	const first = (await work(table, device, claim, 10)).body;
	const submit = { action: "result", lease: first.lease, count: 22044 };
	await coordinate(table, admin, { action: "pause" }, 20);
	assert.equal((await work(table, device, submit, 30)).body.state, "paused");
	await coordinate(table, admin, { action: "resume" }, 40);
	await table.upsertEntity({
		partitionKey: "access",
		rowKey: `user-${user.owner}`,
		suspended: true,
	});
	assert.equal((await work(table, device, claim, 50)).body.state, "idle");
	await table.upsertEntity({
		partitionKey: "access",
		rowKey: `user-${user.owner}`,
		suspended: false,
	});
	assert.equal((await work(table, device, submit, 30010)).status, 409);
	const next = (await work(table, device, claim, 30011)).body;
	assert.equal(next.index, 0);
	await coordinate(table, user, { action: "cancel", id }, 30012);
	assert.equal(
		(await work(table, device, { ...submit, lease: next.lease }, 30013)).status,
		409,
	);
});
