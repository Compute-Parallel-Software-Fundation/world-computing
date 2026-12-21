const { createHash } = require("node:crypto");
const { aggregate, valid } = require("../metrics");

const endpoint = "https://stocnmetricschn001.table.core.windows.net/readings";
const headers = {
	Accept: "application/json;odata=nometadata",
	"x-ms-version": "2020-12-06",
};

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
		const options = { signal: AbortSignal.timeout(6000), redirect: "error" };
		if (req.method === "POST") {
			const token = req.headers["x-ocn-agent"];
			if (!token || !/^[a-f0-9]{64}$/.test(token))
				return reply(401, { error: "agent" });
			const digest = createHash("sha256").update(token).digest("hex");
			const agent = agents.find((a) => a.digest === digest);
			if (!agent) return reply(401, { error: "agent" });
			if (!valid(req.body)) return reply(422, { error: "mesures" });
			const row = createHash("sha256").update(digest).digest("hex");
			const result = await fetch(
				`${endpoint}(PartitionKey='live',RowKey='${row}')?${sas}`,
				{
					...options,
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
		const fleet = agents.flatMap((agent) => {
			const key = createHash("sha256").update(agent.digest).digest("hex");
			const row = rows.find((r) => r.RowKey === key);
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
