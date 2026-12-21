// Projection orthographique d'une sphère de points, sans données de localisation.
const canvas = document.querySelector("canvas");
const ctx = canvas.getContext("2d");
ctx.translate(550, 550);
ctx.rotate(-0.26);
const tau = 2 * Math.PI;
const radius = 393;
const halo = ctx.createRadialGradient(0, 0, 90, 0, 0, 536);
halo.addColorStop(0, "#0b2023");
halo.addColorStop(0.72, "#15504b");
halo.addColorStop(1, "#0d393500");
ctx.fillStyle = halo;
ctx.fillRect(-540, -540, 1080, 1080);
for (let i = 0; i < 9600; i++) {
	const y = 1 - (i + 0.5) / 4800;
	const angle = i * 2.39996323;
	const x = Math.sqrt(1 - y * y) * Math.cos(angle);
	const z = Math.sqrt(1 - y * y) * Math.sin(angle);
	if (z < 0) continue;
	const wave =
		Math.sin(11 * x + 3 * y) +
		Math.cos(14 * y - 2 * z) +
		Math.sin(9 * z + 7 * x);
	ctx.fillStyle = `rgba(128,255,211,${wave > 0 ? 0.72 : 0.23})`;
	ctx.beginPath();
	ctx.arc(x * radius, y * radius, wave > 0 ? 2.8 : 1.7, 0, tau);
	ctx.fill();
}
for (let i = 0; i < 3; i++) {
	ctx.beginPath();
	ctx.ellipse(0, 0, 498, 137 + i * 32, i * 0.95, 0, tau);
	ctx.strokeStyle = "#77f5c070";
	ctx.lineWidth = 1.6;
	ctx.stroke();
}
const nodes = [
	[-313, -124],
	[-142, 209],
	[-44, -280],
	[115, 25],
	[318, -102],
	[234, 248],
	[-378, 71],
	[18, 334],
];
for (const [i, j] of [
	[0, 2],
	[0, 1],
	[1, 3],
	[2, 3],
	[2, 4],
	[3, 4],
	[4, 5],
	[3, 5],
	[0, 6],
	[1, 7],
	[5, 7],
	[6, 1],
]) {
	const [x, y] = nodes[i],
		[u, v] = nodes[j];
	ctx.beginPath();
	ctx.moveTo(x, y);
	ctx.quadraticCurveTo((x + u) / 2 + 60, (y + v) / 2 - 108, u, v);
	ctx.strokeStyle = "#afffe0";
	ctx.lineWidth = 2.3;
	ctx.stroke();
}
for (const [x, y] of nodes) {
	ctx.beginPath();
	ctx.arc(x, y, 21, 0, tau);
	ctx.stroke();
	ctx.beginPath();
	ctx.arc(x, y, 10, 0, tau);
	ctx.fillStyle = "#fff7d7";
	ctx.shadowBlur = 26;
	ctx.shadowColor = "#86ffd7";
	ctx.fill();
	ctx.shadowBlur = 0;
}
