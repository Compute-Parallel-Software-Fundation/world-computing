const test = require("node:test");
const assert = require("node:assert/strict");
const { generateKeyPair, SignJWT } = require("jose");
const { authenticate } = require("./beta/identity");
const { coordinate } = require("./beta/coordinator");
const { handle, machines, machineId } = require("./beta/directory");
const beta = require("./beta");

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
				if (filter === `PartitionKey eq '${row.partitionKey}'`) yield row;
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
	assert.equal((await change("approve", approval)).status, 200);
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
