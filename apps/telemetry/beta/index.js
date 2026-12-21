const { authenticate } = require("./identity");
const { storage } = require("./coordinator");
const { handle } = require("./directory");
const { registry } = require("../network");

module.exports = async function beta(context, req) {
	const headers = {
		"Cache-Control": "no-store",
		"Content-Type": "application/json",
	};
	try {
		// Static Web Apps supplies its own Authorization header to managed functions.
		const identity = await authenticate(req.headers["x-ocn-access"]);
		if (identity.status) {
			context.res = {
				status: identity.status,
				headers,
				body: { error: "Accès refusé", reason: identity.reason },
			};
			return;
		}
		const command = req.method === "GET" ? { action: "status" } : req.body;
		const result = await handle(
			storage(process.env.OCN_BETA_SAS),
			identity,
			command,
			registry(),
		);
		context.res = {
			...result,
			headers: { ...headers, ...result.headers },
			body: result.body ?? { error: "Diagnostic refusé" },
		};
	} catch {
		context.log.error("Service de diagnostic indisponible");
		context.res = {
			status: 503,
			headers,
			body: { error: "Service indisponible" },
		};
	}
};
