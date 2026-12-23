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
let job = null,
	jobBusy = false,
	importedCsv = null;
let attachments = [], attachmentBusy = false;
const jobActive = () => job && ["running", "cancelling"].includes(job.state);
const jobPending = () => job && ["prepared", "running", "cancelling"].includes(job.state);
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
		$(id).disabled = busy || loaded || jobPending();
	$("download").disabled =
		busy ||
		loaded ||
		!model?.download ||
		model.present ||
		!!$("local").value.trim();
	$("load").disabled =
		busy || loaded || !model || (!model.present && !$("local").value.trim());
	$("send").disabled = busy || attachmentBusy || !loaded || jobActive();
	$("stop").disabled = jobActive() || (!busy && !loaded);
	$("clear").disabled = busy || attachmentBusy;
	$("quit").disabled = busy || attachmentBusy || jobActive();
	$("attachment-files").disabled = busy || attachmentBusy || jobActive() || attachments.length >= 3;
	for (const button of $("attachment-list").querySelectorAll("button"))
		button.disabled = busy || attachmentBusy || jobActive();
	for (const id of ["csv-file", "csv-delimiter", "csv-categories", "csv-column", "inspect-csv", "prepare-job"])
		$(id).disabled = busy || jobBusy || jobPending();
	$("start-job").disabled = jobBusy || busy || !loaded || job?.state !== "prepared";
	$("cancel-job").disabled = jobBusy || !jobPending() || job?.state === "cancelling";
	for (const id of ["export-csv", "export-jsonl"])
		$(id).disabled = jobBusy || !job || jobPending();
	if (attachmentBusy)
		for (const id of ["backend", "model", "local", "load", "download", "stop", "start-job", "prepare-job", "inspect-csv", "csv-file", "csv-delimiter", "csv-column", "csv-categories"])
			$(id).disabled = true;
}
async function poll() {
	try {
		const row = await api("status");
		if (closed) return;
		loaded = row.loaded;
		job = row.job;
		if (!attachmentBusy) {
			attachments = row.attachments;
			renderAttachments();
		}
		renderJob();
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
			const selected = row.loaded_model || $("model").value;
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
		if (row.loaded_model) $("model").value = row.loaded_model;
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
	$("attachment-notice").textContent = "";
}
async function run(route) {
	if (busy || attachmentBusy) return;
	const model = $("model").value;
	if (
		route === "download" &&
		!confirm(
			`Télécharger ${$("model").selectedOptions[0].text} depuis Hugging Face sur ce PC ?`,
		)
	)
		return;
	const input = $("question").value.trim();
	if (route === "chat" && input === "/classifier") {
		$("classification").hidden = false;
		$("question").value = "";
		return;
	}
	if (route === "chat" && !input) return;
	busy = true;
	controls();
	$("state").textContent =
		route === "chat" ? "Génération locale…" : "Opération en cours…";
	try {
		if (route === "chat") {
			const pending = [...messages, { role: "user", content: input }];
			const response = await api("chat", { messages: pending, attachments: attachments.map((doc) => doc.id) });
			messages = [...pending.slice(response.history_removed * 2), { role: "assistant", content: response.answer }];
			const bubble = text("p", input);
			bubble.className = "user";
			$("messages").append(bubble, text("p", response.answer));
			if (response.sources.length) {
				const sources = text("small", response.sources.map((source) => `[${source.reference}] ${source.name} · ${source.location}`).join("\n"));
				sources.className = "document-sources";
				$("messages").append(sources);
			}
			$("attachment-notice").textContent = response.notice;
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
function renderAttachments() {
	$("attachment-list").replaceChildren(...attachments.map((doc) => {
		const item = document.createElement("div");
		item.className = "attachment";
		const remove = text("button", `Retirer ${doc.name}`);
		remove.type = "button";
		remove.onclick = () => removeAttachment(doc.id);
		item.append(text("b", doc.name), text("small", `${fmt(doc.size / 2 ** 20, "Mio", 2)} · ${doc.chunks} extrait(s)`), remove);
		if (doc.warning) item.append(text("small", doc.warning));
		return item;
	}));
}
async function removeAttachment(id) {
	if (attachmentBusy || busy || jobActive()) return;
	attachmentBusy = true;
	controls();
	try {
		await api("attachments/remove", { id });
		attachments = attachments.filter((doc) => doc.id !== id);
		clearChat();
		$("attachment-notice").textContent = "Pièce retirée de la mémoire ; conversation réinitialisée.";
	} catch (error) {
		$("attachment-notice").textContent = error.message;
	} finally {
		attachmentBusy = false;
		renderAttachments();
		controls();
	}
}
$("attachment-files").onchange = async () => {
	if (busy || attachmentBusy || jobActive()) return;
	const files = Array.from($("attachment-files").files);
	attachmentBusy = true;
	controls();
	let imported = 0;
	try {
		if (files.length + attachments.length > 3) throw new Error("Trois pièces jointes maximum.");
		if (files.some((file) => !file.size || file.size > 25 * 2 ** 20)) throw new Error("Fichier vide ou supérieur à 25 Mio.");
		for (const file of files) {
			$("attachment-notice").textContent = `Lecture locale de ${file.name}…`;
			const response = await fetch("/attachments/upload", {
				method: "POST", headers: { "X-WCN": key, "X-WCN-Filename": encodeURIComponent(file.name), "Content-Type": "application/octet-stream" },
				body: file,
			});
			if (response.status === 403) throw new Error("Relancez le portail depuis le menu Démarrer.");
			const document = await response.json();
			if (!response.ok) throw new Error(`${file.name} : ${document.error}`);
			attachments.push(document);
			imported += 1;
			renderAttachments();
		}
		$("attachment-notice").textContent = `${imported} document(s) importé(s). Posez une question précise ; les extraits utilisés seront indiqués.`;
	} catch (error) {
		$("attachment-notice").textContent = `${imported} document(s) importé(s). ${error.message}`;
	} finally {
		attachmentBusy = false;
		$("attachment-files").value = "";
		renderAttachments();
		controls();
	}
};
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
$("chat-form").onsubmit = (e) => {
	e.preventDefault();
	if (loaded || $("question").value.trim() === "/classifier") run("chat");
};
function renderJob() {
	$("job-card").hidden = !job;
	if (!job) return;
	const states = {
		prepared: "Préparé · confirmez pour lancer",
		running: "Classification en cours",
		cancelling: "Annulation demandée · attend la fin de l’entrée en cours ou le délai du moteur",
		completed: "Classification terminée",
		completed_with_errors: "Terminé avec des erreurs · consultez l’export",
		failed: "Traitement en échec",
		cancelled: "Traitement annulé",
		interrupted: "Traitement interrompu · aucune reprise automatique",
	};
	$("job-state").textContent = `${states[job.state] || job.state} · ${job.processed}/${job.total} · ${job.succeeded} réussis · ${job.failed} échecs · ${job.categories.join(" / ")}${job.model ? ` · ${job.model}` : ""}`;
	$("job-progress").max = job.total;
	$("job-progress").value = job.processed;
	$("job-error").textContent = job.error;
	$("start-job").hidden = job.state !== "prepared";
	$("cancel-job").hidden = !jobPending();
}
async function jobAction(route, data) {
	if (jobBusy) return;
	jobBusy = true;
	$("job-notice").textContent = "";
	controls();
	try {
		const result = await api(route, data);
		if (route === "jobs/export") {
			const mime = data.format === "csv" ? "text/csv;charset=utf-8" : "application/x-ndjson";
			const url = URL.createObjectURL(new Blob([data.format === "csv" ? "\ufeff" : "", result.content], { type: mime }));
			const link = document.createElement("a");
			link.href = url;
			link.download = result.filename;
			link.click();
			setTimeout(() => URL.revokeObjectURL(url), 1000);
			$("job-notice").textContent = "Export demandé au navigateur. Le CSV neutralise les formules de tableur ; JSONL conserve les textes originaux.";
		} else {
			job = result;
			renderJob();
		}
	} catch (e) {
		$("job-notice").textContent = e.message;
	} finally {
		jobBusy = false;
		controls();
	}
}
$("classify").onclick = () => { $("classification").hidden = false; };
$("close-job").onclick = () => { $("classification").hidden = true; };
function invalidateCsv() {
	importedCsv = null;
	$("csv-column").replaceChildren(new Option("Importez le CSV", ""));
}
$("csv-file").onchange = $("csv-delimiter").onchange = invalidateCsv;
$("inspect-csv").onclick = async () => {
	if (jobBusy || jobPending()) return;
	jobBusy = true;
	controls();
	$("job-notice").textContent = "";
	try {
		const file = $("csv-file").files[0];
		if (!file || file.size > 256 * 1024) throw new Error("Choisissez un CSV UTF-8 de 256 Kio maximum.");
		const content = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
		const delimiter = $("csv-delimiter").value;
		const result = await api("jobs/inspect", { csv: content, delimiter });
		importedCsv = { content, delimiter };
		$("csv-column").replaceChildren(...result.columns.map((c) => new Option(c, c)));
		$("job-notice").textContent = `${result.total} entrées détectées. Choisissez la colonne et les catégories.`;
	} catch (e) {
		invalidateCsv();
		$("job-notice").textContent = e.message;
	} finally {
		jobBusy = false;
		controls();
	}
};
$("job-form").onsubmit = (event) => {
	event.preventDefault();
	if (!importedCsv) {
		$("job-notice").textContent = "Lisez les colonnes du CSV avant de préparer.";
		return;
	}
	void jobAction("jobs/prepare", {
		csv: importedCsv.content, delimiter: importedCsv.delimiter,
		column: $("csv-column").value,
		categories: $("csv-categories").value.split(/\r?\n/).map((c) => c.trim()).filter(Boolean),
	});
};
$("start-job").onclick = () => job && jobAction("jobs/start", { id: job.id });
$("cancel-job").onclick = () => job && jobAction("jobs/cancel", { id: job.id });
for (const format of ["csv", "jsonl"])
	$(`export-${format}`).onclick = () => job && jobAction("jobs/export", { id: job.id, format });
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
