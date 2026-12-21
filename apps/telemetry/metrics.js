const number = (v, max) => Number.isFinite(v) && v >= 0 && v <= max;
const integer = (v, max) => Number.isInteger(v) && number(v, max);
const optional = (v, max) => v === null || number(v, max);

exports.validSession = (s) =>
	!!s &&
	Object.keys(s).length === 2 &&
	integer(s.offered, 1048576) &&
	(s.offered === 0 || s.offered >= 1024) &&
	number(s.wh, 120000);

exports.validProbe = (p) =>
	!!p &&
	Object.keys(p).length === 5 &&
	p.cuda === 1 &&
	integer(p.vulkan, 32) &&
	number(p.ms, 10000) &&
	p.ms > 0 &&
	number(p.watts, 75) &&
	number(p.joules, 1500);

exports.valid = (r) =>
	!!r &&
	Object.keys(r).length === 7 &&
	number(r.cpu, 100) &&
	integer(r.ram, 2147483647) &&
	r.ram > 0 &&
	integer(r.available, r.ram) &&
	Array.isArray(r.cards) &&
	r.cards.length <= 32 &&
	r.cards.every(
		(c) =>
			!!c &&
			Object.keys(c).length === 5 &&
			integer(c.total, 1048576) &&
			integer(c.free, c.total) &&
			optional(c.load, 100) &&
			optional(c.temp, 200) &&
			optional(c.watts, 5000),
	) &&
	((r.tokens === null && r.speed === null && r.runs === null) ||
		(integer(r.tokens, 1e12) &&
			integer(r.runs, 1e8) &&
			optional(r.speed, 1e7) &&
			r.runs > 0 === (r.speed !== null)));

const sum = (values) => values.reduce((a, b) => a + b, 0);
function mean(values) {
	const measured = values.filter((x) => x !== null);
	return measured.length ? sum(measured) / measured.length : null;
}
exports.aggregate = (fleet, now) => {
	const owners = (rows) => new Set(rows.map((r) => r.owner)).size;
	const live = fleet.filter((r) => now - r.at < 60000);
	const cards = fleet.flatMap((r) => r.cards),
		active = live.flatMap((r) => r.cards);
	const power = active.flatMap((c) => (c.watts === null ? [] : [c.watts]));
	const inference = live.filter((r) => r.tokens !== null);
	const speeds = inference.filter((r) => r.speed !== null && r.runs > 0);
	const countries = [
		...new Set(fleet.map((r) => r.country).filter(Boolean)),
	].map((country) => {
		const group = fleet.filter((r) => r.country === country);
		return { country, owners: owners(group), machines: group.length };
	});
	return {
		members: owners(fleet),
		machines: fleet.length,
		online: live.length,
		gpus: cards.length,
		active_gpus: active.length,
		installed_mib: sum(cards.map((c) => c.total)),
		total_mib: sum(active.map((c) => c.total)),
		free_mib: sum(active.map((c) => c.free)),
		watts: power.length ? sum(power) : null,
		power_samples: power.length,
		countries,
		cpu: mean(live.map((r) => r.cpu)),
		gpu: mean(active.map((c) => c.load)),
		temperature: mean(active.map((c) => c.temp)),
		ram: sum(live.map((r) => r.ram)),
		available: sum(live.map((r) => r.available)),
		tokens: inference.length ? sum(inference.map((r) => r.tokens)) : null,
		speed: speeds.length
			? sum(speeds.map((r) => r.speed * r.runs)) /
				sum(speeds.map((r) => r.runs))
			: null,
		measured_at: new Date(now).toISOString(),
	};
};
