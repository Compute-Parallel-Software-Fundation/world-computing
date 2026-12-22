const $ = (id) => document.getElementById(id);
const key = location.hash.slice(1) || sessionStorage.getItem("session");
sessionStorage.setItem("session", key);
history.replaceState(null, "", "/");
let samples = [],
	models = [],
	messages = [],
	loaded = false,
	busy = false,
	closed = false;
async function api(route, data = {}) {
	const res = await fetch(`/${route}`, {
		method: "POST",
		headers: { "X-WCN": key, "Content-Type": "application/json" },
		body: JSON.stringify(data),
	});
	if (res.status === 403)
		throw new Error("Relancez le portail depuis le menu Démarrer.");
	const value = await res.json();
	if (!res.ok) throw new Error(value.error);
	return value;
}
function text(tag, value) {
	const node = document.createElement(tag);
	node.textContent = value;
	return node;
}
function fmt(value, unit = "", digits = 1) {
	return Number.isFinite(value) ? `${value.toFixed(digits)} ${unit}` : "—";
}
function chart(id, series, max) {
	const canvas = $(id);
	const w = canvas.clientWidth,
		h = canvas.clientHeight;
	if (!w || !h) return;
	canvas.width = w * devicePixelRatio;
	canvas.height = h * devicePixelRatio;
	const ctx = canvas.getContext("2d");
	ctx.scale(devicePixelRatio, devicePixelRatio);
	ctx.fillStyle = "#b3c7de";
	ctx.font = "11px system-ui";
	for (let n = 0; n <= 4; n++) {
		const y = 14 + ((h - 40) * n) / 4;
		ctx.fillText(Math.round(max * (1 - n / 4)), 0, y + 4);
		ctx.fillRect(32, y, w - 36, 0.25);
	}
	const span = Number($("period").value) * 60000,
		end = Date.now();
	ctx.fillText(`−${span / 60000} min`, 32, h - 3);
	ctx.fillText("maintenant", w - 66, h - 3);
	series.forEach(([field, color]) => {
		ctx.strokeStyle = color;
		ctx.lineWidth = 2;
		ctx.beginPath();
		let last = 0;
		for (const row of samples) {
			const value =
				field === "cpu"
					? row.cpu
					: row.cards.find((c) => c.uid === $("gpu").value)?.[field];
			if (row.time < end - span || value == null) {
				last = 0;
				continue;
			}
			const x = w - 5 - ((w - 37) * (end - row.time)) / span,
				y = 14 + (h - 40) * (1 - value / max);
			if (row.time - last > 8000) ctx.moveTo(x - 1, y);
			ctx.lineTo(x, y);
			last = row.time;
		}
		ctx.stroke();
	});
}
function render() {
	const row = samples.at(-1);
	if (!row) return;
	const gpu = row.cards.find((c) => c.uid === $("gpu").value);
	$("device").textContent =
		gpu?.name || row.warning || "Aucune carte NVIDIA détectée";
	const metrics = [
		["CPU", fmt(row.cpu, "%"), `${row.cores} logiques`],
		["RAM", fmt(row.ram, "Gio"), `sur ${fmt(row.capacity, "Gio")}`],
		["GPU", fmt(gpu?.load, "%"), "charge"],
		[
			"VRAM",
			fmt(gpu?.used / 1024, "Gio"),
			`sur ${fmt(gpu?.capacity / 1024, "Gio")}`,
		],
		["Temp. GPU", fmt(gpu?.temp, "°C", 0), "capteur"],
		["Puissance", fmt(gpu?.watts, "W", 2), "GPU seul"],
		["Énergie", fmt(gpu?.wh, "Wh", 3), "GPU · session"],
	];
	$("metrics").replaceChildren(
		...metrics.map(([name, value, note]) => {
			const card = document.createElement("article");
			card.append(
				text("small", name),
				text("strong", value),
				text("small", note),
			);
			return card;
		}),
	);
	const peak = Math.max(
		10,
		...samples.map((s) => s.cards.find((c) => c.uid === gpu?.uid)?.watts || 0),
	);
	chart("power", [["watts", "#ff93ca"]], Math.ceil(peak / 10) * 10);
	chart(
		"usage",
		[
			["cpu", "#75c6ff"],
			["load", "#ff93ca"],
		],
		100,
	);
}
function controls() {
	const model = models.find((m) => m.name === $("model").value);
	for (const id of ["backend", "model", "local"])
		$(id).disabled = busy || loaded;
	$("download").disabled =
		busy ||
		loaded ||
		!model?.download ||
		model.present ||
		!!$("local").value.trim();
	$("load").disabled =
		busy || loaded || !model || (!model.present && !$("local").value.trim());
	$("send").disabled = busy || !loaded;
	$("stop").disabled = !busy && !loaded;
	$("clear").disabled = busy;
	$("quit").disabled = busy;
}
async function poll() {
	try {
		const row = await api("status");
		if (closed) return;
		row.time = Date.now();
		samples = samples.filter((s) => s.time > row.time - 3600000);
		samples.push(row);
		$("live").textContent = `Local · ${new Date().toLocaleTimeString()}`;
		if (row.progress && busy) $("state").textContent = row.progress;
		const uid = $("gpu").value;
		$("gpu").replaceChildren(
			...row.cards.map(
				(c, i) => new Option(`GPU ${i + 1}`, c.uid, false, c.uid === uid),
			),
		);
		$("gpu").hidden = row.cards.length < 2;
		if (JSON.stringify(models) !== JSON.stringify(row.models)) {
			const selected = $("model").value;
			models = row.models;
			$("model").replaceChildren(
				...models.map(
					(m) =>
						new Option(
							`${m.name} · ${fmt(m.size / 2 ** 30, "Gio", 2)}${m.present ? " ✓" : m.download ? "" : " · local"}`,
							m.name,
							false,
							m.name === selected,
						),
				),
			);
		}
		controls();
		render();
	} catch (e) {
		if (!closed) {
			$("live").textContent = `Mesures indisponibles : ${e.message}`;
			$("metrics").replaceChildren();
		}
	} finally {
		if (!closed) setTimeout(poll, 2500);
	}
}
function clearChat() {
	messages = [];
	$("messages").replaceChildren();
	$("question").value = "";
}
async function run(route) {
	if (busy) return;
	const model = $("model").value;
	if (
		route === "download" &&
		!confirm(
			`Télécharger ${$("model").selectedOptions[0].text} depuis Hugging Face sur ce PC ?`,
		)
	)
		return;
	const input = $("question").value.trim();
	if (route === "chat" && !input) return;
	busy = true;
	controls();
	$("state").textContent =
		route === "chat" ? "Génération locale…" : "Opération en cours…";
	try {
		if (route === "chat") {
			const pending = [...messages, { role: "user", content: input }];
			const response = await api("chat", { messages: pending });
			messages = [...pending, { role: "assistant", content: response.answer }];
			const bubble = text("p", input);
			bubble.className = "user";
			$("messages").append(bubble, text("p", response.answer));
			$("messages").scrollTop = $("messages").scrollHeight;
			if ($("question").value.trim() === input) $("question").value = "";
			$("state").textContent = `${model} · ${fmt(response.speed, "tokens/s")}`;
		} else {
			await api(route, {
				model,
				backend: $("backend").value,
				local: $("local").value.trim(),
			});
			if (route === "load") {
				loaded = true;
				clearChat();
			}
			$("state").textContent = loaded
				? `${model} · prêt`
				: "Téléchargement vérifié. Chargez le modèle.";
		}
	} catch (e) {
		$("state").textContent = e.message;
	} finally {
		busy = false;
		controls();
	}
}
for (const id of ["chat", "monitor"])
	$(id).onclick = () => {
		$("graphs").hidden = id === "chat";
		$("conversation").hidden = id !== "chat";
		for (const tab of ["chat", "monitor"])
			$(tab).setAttribute("aria-pressed", tab === id);
		render();
	};
for (const action of ["load", "download"])
	$(action).onclick = () => run(action);
document.querySelector("form").onsubmit = (e) => {
	e.preventDefault();
	if (loaded) run("chat");
};
$("stop").onclick = async () => {
	try {
		await api("stop");
		loaded = false;
		$("state").textContent =
			"Arrêt demandé · rechargez un modèle pour recommencer.";
		controls();
	} catch (e) {
		$("state").textContent = e.message;
	}
};
$("quit").onclick = async () => {
	try {
		await api("quit");
		closed = true;
		sessionStorage.removeItem("session");
		clearChat();
		document.body.replaceChildren(
			text("h2", "Portail arrêté. Vous pouvez fermer cet onglet."),
		);
	} catch (e) {
		$("live").textContent = e.message;
	}
};
$("clear").onclick = clearChat;
$("model").onchange = controls;
$("local").oninput = controls;
$("period").onchange = $("gpu").onchange = render;
window.onresize = render;
controls();
poll();
