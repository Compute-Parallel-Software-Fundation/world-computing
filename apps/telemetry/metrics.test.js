const test = require("node:test");
const assert = require("node:assert/strict");
const { valid, aggregate, validProbe } = require("./metrics");
const probe = { cuda: 1, vulkan: 2, ms: 3.5, watts: 20, joules: 15 };
test("GPU reports accept only bounded numerical diagnostics", () => {
	assert.ok(validProbe(probe));
	for (const fields of [
		{ ms: 0 },
		{ watts: 76 },
		{ vulkan: 1.5 },
		{ cuda: 0 },
		{ joules: -1 },
		{ name: "private" },
	])
		assert.ok(!validProbe({ ...probe, ...fields }));
});
const { createHash, randomBytes } = require("node:crypto");
const network = require("./network");
const directory = require("./beta/directory");
const report = {
	cpu: 7,
	ram: 16000,
	available: 8000,
	cards: [{ total: 8000, free: 2000, load: 30, temp: 55, watts: 18 }],
	tokens: 300,
	runs: 3,
	speed: 10,
};
test("an invitation permits telemetry only and can be revoked", async (t) => {
	const { TableClient } = require("@azure/data-tables");
	const writes = t.mock.method(
		TableClient.prototype,
		"upsertEntity",
		async () => ({}),
	);
	const machines = directory.machines;
	const policies = [];
	t.mock.method(directory, "machines", (_, agents) =>
		machines(
			{
				async *listEntities() {
					yield* policies;
				},
			},
			agents,
		),
	);
	const oldBeta = process.env.OCN_BETA_SAS;
	process.env.OCN_BETA_SAS = "mock";
	t.after(() => {
		if (oldBeta === undefined) delete process.env.OCN_BETA_SAS;
		else process.env.OCN_BETA_SAS = oldBeta;
	});
	const token = randomBytes(32).toString("hex");
	const digest = createHash("sha256").update(token).digest("hex");
	const context = { log: { error: assert.fail } };
	const storage = t.mock.method(
		globalThis,
		"fetch",
		async () => new Response(null, { status: 204 }),
	);
	const headers = { "x-ocn-agent": token };
	const original = {
		agents: process.env.OCN_AGENTS,
		sas: process.env.OCN_TABLE_SAS,
	};
	t.after(() => {
		if (original.agents === undefined) delete process.env.OCN_AGENTS;
		else process.env.OCN_AGENTS = original.agents;
		if (original.sas === undefined) delete process.env.OCN_TABLE_SAS;
		else process.env.OCN_TABLE_SAS = original.sas;
	});
	process.env.OCN_TABLE_SAS = "mock";
	process.env.OCN_AGENTS = JSON.stringify([{ digest, owner: "a".repeat(32) }]);
	await network(context, { method: "POST", headers: {}, body: report });
	assert.equal(context.res.status, 401);
	await network(context, {
		method: "POST",
		headers,
		body: { ...report, prompt: "private" },
	});
	assert.equal(context.res.status, 422);
	assert.equal(storage.mock.callCount(), 0);
	await network(context, { method: "POST", headers, body: report });
	assert.equal(context.res.status, 200);
	await network(context, {
		method: "POST",
		headers,
		body: { gpuProbe: probe },
	});
	assert.equal(context.res.status, 200);
	assert.equal(writes.mock.calls[0].arguments[0].partitionKey, "gpuProbe");
	const session = { offered: 2048, wh: 4.5 };
	await network(context, {
		method: "POST",
		headers,
		body: { gpuSession: session },
	});
	assert.equal(context.res.status, 200);
	assert.equal(writes.mock.calls[1].arguments[0].partitionKey, "gpuSession");
	for (const fields of [
		{ cents: 25 },
		{ wh: -1 },
		{ offered: 512 },
		{ offered: true },
	]) {
		await network(context, {
			method: "POST",
			headers,
			body: { gpuSession: { ...session, ...fields } },
		});
		assert.equal(context.res.status, 422);
	}
	await network(context, {
		method: "POST",
		headers,
		body: { gpuProbe: probe, prompt: "private" },
	});
	assert.equal(context.res.status, 422);
	process.env.OCN_AGENTS = "[]";
	await network(context, { method: "POST", headers, body: report });
	assert.equal(context.res.status, 401);
	assert.deepEqual(context.res.body, { error: "pending" });
	const owner = "b".repeat(64);
	const pc = {
		rowKey: `pc-${directory.machineId(digest)}`,
		owner,
		revoked: false,
	};
	policies.push(pc, { rowKey: `user-${owner}`, suspended: true });
	for (const error of ["suspended", "revoked"]) {
		pc.revoked = error === "revoked";
		await network(context, { method: "POST", headers, body: report });
		assert.equal(context.res.status, 403);
		assert.deepEqual(context.res.body, { error });
		await network(context, {
			method: "POST",
			headers,
			body: { gpuProbe: probe },
		});
		assert.equal(context.res.status, 403);
	}
	assert.equal(writes.mock.callCount(), 2);
	assert.equal(storage.mock.callCount(), 1);
});
test("strictly numerical reports, without identifying fields", () => {
	assert.ok(valid(report));
	assert.ok(valid({ ...report, runs: 0, speed: null }));
	assert.ok(!valid({ ...report, runs: 0 }));
	assert.ok(!valid({ ...report, prompt: "private" }));
	assert.ok(!valid({ ...report, available: 18000 }));
	assert.ok(
		!valid({ ...report, cards: [{ ...report.cards[0], name: "private" }] }),
	);
});
test("publish declared countries from one owner, without inferring missing countries", () => {
	const pc = { ...report, owner: "alpha", country: "CH", at: 1000 };
	assert.deepEqual(
		aggregate([pc, pc, { ...pc, country: null }], 1000).countries,
		[{ country: "CH", owners: 1, machines: 2 }],
	);
});
test("online window, weighted generation speed and distinct owners", () => {
	const a = { ...report, owner: "alpha", country: "CH", at: 1000 };
	const b = { ...a, owner: "beta", speed: 2, runs: 1 };
	const s = aggregate([a, b, { ...a, at: 0 }], 60000);
	assert.deepEqual(s.countries, [{ country: "CH", owners: 2, machines: 3 }]);
	assert.equal(s.members, 2);
	assert.equal(s.online, 2);
	assert.equal(s.gpus, 3);
	assert.equal(s.free_mib, 4000);
	assert.equal(s.speed, 8);
	assert.equal(s.tokens, 600);
	assert.ok(!JSON.stringify(s).includes("alpha"));
	assert.equal(
		aggregate([a, b, { ...a, owner: "gamma" }], 61000).countries[0].owners,
		3,
	);
	assert.equal(aggregate([a], 61000).tokens, null);
});
