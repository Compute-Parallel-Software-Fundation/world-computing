const { createHash } = require("node:crypto");
const { aggregate, valid, validProbe, validSession } = require("../metrics");
const { storage } = require("../beta/coordinator");
const directory = require("../beta/directory");

const endpoint = "https://stocnmetricschn001.table.core.windows.net/readings";
const headers = {
	Accept: "application/json;odata=nometadata",
	"x-ms-version": "2020-12-06",
};

function registry() {
	const agents = JSON.parse(process.env.OCN_AGENTS);
	const sas = process.env.OCN_TABLE_SAS;
	if (
		!sas ||
		!Array.isArray(agents) ||
		agents.length > 100 ||
		new Set(agents.map((a) => a.digest)).size !== agents.length ||
		agents.some(
			(a) =>
				!/^[a-f0-9]{64}$/.test(a.digest) ||
				!/^[a-f0-9]{32}$/.test(a.owner) ||
				(a.country != null && !/^[A-Z]{2}$/.test(a.country)),
		)
	)
		throw new Error("config");
	async function readings() {
		const options = { signal: AbortSignal.timeout(6000), redirect: "error" };
		const rows = [];
		let continuation = "";
		do {
			const result = await fetch(`${endpoint}()?${sas}${continuation}`, {
				...options,
				headers,
			});
			if (!result.ok) throw new Error(`read ${result.status}`);
			rows.push(...(await result.json()).value);
			const next = result.headers.get("x-ms-continuation-nextpartitionkey");
			continuation = next
				? "&" +
					new URLSearchParams({
						NextPartitionKey: next,
						NextRowKey:
							result.headers.get("x-ms-continuation-nextrowkey") || "",
					})
				: "";
		} while (continuation);
		return rows;
	}
	return { agents, readings };
}

module.exports = async function network(context, req) {
	function reply(status, body) {
		context.res = {
			status,
			headers: {
				"Cache-Control": "no-store",
				"Content-Type": "application/json",
			},
			body,
		};
	}
	try {
		const token = req.headers?.["x-ocn-agent"];
		if (req.method === "POST" && (!token || !/^[a-f0-9]{64}$/.test(token)))
			return reply(401, { error: "agent" });
		const { agents, readings } = registry();
		const table = storage(process.env.OCN_BETA_SAS);
		const devices = await directory.machines(table, agents);
		if (req.method === "POST") {
			const digest = createHash("sha256").update(token).digest("hex");
			const row = directory.machineId(digest);
			const device = devices.get(row);
			if (!device) return reply(401, { error: "pending" });
			if (device.revoked) return reply(403, { error: "revoked" });
			if (device.suspended) return reply(403, { error: "suspended" });
			if (req.body?.gpuSession !== undefined) {
				const session = req.body.gpuSession;
				if (Object.keys(req.body).length !== 1 || !validSession(session))
					return reply(422, { error: "session" });
				await table.upsertEntity(
					{
						partitionKey: "gpuSession",
						rowKey: row,
						seen: Date.now(),
						...session,
					},
					"Replace",
				);
				return reply(200, { accepted: true });
			}
			if (req.body?.gpuProbe !== undefined) {
				const probe = req.body.gpuProbe;
				if (Object.keys(req.body).length !== 1 || !validProbe(probe))
					return reply(422, { error: "diagnostic" });
				await table.upsertEntity(
					{ partitionKey: "gpuProbe", rowKey: row, seen: Date.now(), ...probe },
					"Replace",
				);
				return reply(200, { accepted: true });
			}
			if (!valid(req.body)) return reply(422, { error: "mesures" });
			const result = await fetch(
				`${endpoint}(PartitionKey='live',RowKey='${row}')?${process.env.OCN_TABLE_SAS}`,
				{
					signal: AbortSignal.timeout(6000),
					redirect: "error",
					method: "PUT",
					headers: { ...headers, "Content-Type": "application/json" },
					body: JSON.stringify({
						PartitionKey: "live",
						RowKey: row,
						report: JSON.stringify(req.body),
					}),
				},
			);
			if (!result.ok) throw new Error(`write ${result.status}`);
			return reply(200, { accepted: true });
		}
		const rows = await readings();
		const allowed = [...devices.values()].filter(
			(d) => !d.revoked && !d.suspended,
		);
		const fleet = allowed.flatMap((agent) => {
			const row = rows.find(
				(r) => r.RowKey === agent.id && r.PartitionKey === "live",
			);
			return row
				? [
						{
							owner: agent.owner,
							country: agent.country,
							at: Date.parse(row.Timestamp),
							...JSON.parse(row.report),
						},
					]
				: [];
		});
		reply(200, aggregate(fleet, Date.now()));
	} catch (error) {
		context.log.error(
			/^(read|write) \d+$/.test(error.message)
				? error.message
				: "Télémétrie indisponible",
		);
		reply(503, { error: "service indisponible" });
	}
};
module.exports.registry = registry;
