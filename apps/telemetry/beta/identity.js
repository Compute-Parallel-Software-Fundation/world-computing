const { createHash } = require("node:crypto");
const tenant = "122af547-1901-4078-b3c0-9f19943d851f";
const audience = "c0abbad2-467e-4c85-819d-bb9836016952";
const authority = `https://login.microsoftonline.com/${tenant}`;
const { createRemoteJWKSet, jwtVerify, errors } = require("jose");
const keys = createRemoteJWKSet(new URL(`${authority}/discovery/v2.0/keys`));

async function authenticate(header, key = keys) {
	const token = /^Bearer ([\w.-]+)$/i.exec(header ?? "")?.[1];
	if (!token) return { status: 401, reason: "missing_token" };
	let claims;
	try {
		({ payload: claims } = await jwtVerify(token, key, {
			issuer: `${authority}/v2.0`,
			audience,
			algorithms: ["RS256"],
			requiredClaims: ["exp", "nbf", "oid"],
		}));
	} catch (error) {
		if (
			error instanceof errors.JOSEError &&
			!(error instanceof errors.JWKSTimeout)
		)
			return {
				status: 401,
				reason:
					error instanceof errors.JWTExpired
						? "expired_token"
						: "invalid_token",
			};
		throw error;
	}
	if (
		claims.ver !== "2.0" ||
		claims.tid !== tenant ||
		claims.azp !== audience ||
		typeof claims.oid !== "string" ||
		!claims.oid ||
		typeof claims.scp !== "string" ||
		!claims.scp.split(" ").includes("beta.access")
	)
		return { status: 403 };
	const roles = ["OCN.User", "OCN.Contributor", "OCN.Admin"].filter(
		(role) => Array.isArray(claims.roles) && claims.roles.includes(role),
	);
	if (!roles.length) return { status: 403 };
	const email = [claims.email, claims.preferred_username].find(
		(value) => typeof value === "string" && /^[^\s@]+@[^\s@]+$/.test(value),
	);
	return {
		roles,
		name: typeof claims.name === "string" ? claims.name.slice(0, 200) : "",
		email: email?.slice(0, 320) ?? "",
		owner: createHash("sha256").update(`${tenant}:${claims.oid}`).digest("hex"),
	};
}
module.exports = { authenticate };
