import { useState } from "react";

export const states = {
	queued: "En attente",
	simulated: "Simulation terminée",
	completed: "Calcul vérifié",
	cancelled: "Annulé",
	expired: "Expiré",
};
type Member = {
	id: string;
	name: string;
	email: string;
	roles: string[];
	self: boolean;
	suspended: boolean;
	quota: number;
	used: number;
	version: string;
};
const presence = {
	online: "Connecté",
	ready: "CPU disponible",
	working: "Calcul en cours",
	offline: "Hors ligne",
	suspended: "Suspendu",
	revoked: "Révoqué",
};
const stages = {
	waiting: "En attente",
	assigned: "En cours",
	verified: "Vérifié",
	retry: "À réattribuer",
	closed: "Non terminé",
};
const duration = (ms: number | null) =>
	ms == null
		? "—"
		: `${(ms / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 3 })} s`;
const gpuReasons = {
	blocked: "Accès bloqué ou PC non rattaché",
	offline: "Mesures périmées ou absentes",
	unknown: "Carte unique ou mesures requises",
	diagnostic: "Diagnostic CUDA de moins de 24 h requis",
	inactive: "Aucune session partagée récente",
	unavailable: "Indisponible selon les réglages du poste",
	memory: "VRAM libre insuffisante",
	busy: "Charge, température, puissance ou tâche en cours",
	candidate: "Candidat pour la simulation",
};
type Computer = {
	score: {
		samples: number;
		reliability: number | null;
		ms: number | null;
	} | null;
	gpu: {
		reason: keyof typeof gpuReasons;
		free: number | null;
		offered: number;
		energy: number | null;
		load: number | null;
		probe: null | {
			cuda: number;
			vulkan: number;
			ms: number;
			watts: number;
			joules: number;
			seen: number;
		};
	};
	state: keyof typeof presence;
	id: string;
	owner: string;
	online: boolean;
	unlinked: boolean;
	cpu: boolean;
	gpuEnabled: boolean;
	suspended: boolean;
	revoked: boolean;
	gpus: number;
	vram: number;
	last: string | null;
	version: string;
};
export type Job = {
	id: string;
	state: keyof typeof states;
	expires: number;
	cpu?: boolean;
	gpu?: boolean;
	lots?: number;
	baselineMs?: number | null;
	digest?: string | null;
	completed?: number;
	workers?: number;
	total?: number | null;
	elapsedMs?: number | null;
};
export function jobLabel(job: Job) {
	if (job.gpu)
		return `GPU · ${states[job.state]} · ${job.completed}/${job.lots ?? 2} ${job.lots === 8 ? "lots" : "moitiés"} · ${job.workers} PC${job.total != null ? ` · ${job.total.toLocaleString("fr-FR")} valeurs FP32` : ""}`;
	return job.cpu
		? `CPU · ${states[job.state]} · ${job.completed}/4 lots · ${job.workers} PC${job.total != null ? ` · ${job.total.toLocaleString("fr-FR")} nombres premiers` : ""}`
		: states[job.state];
}
export type Directory = {
	gpuPlan: string[];
	updated: number;
	members: Member[];
	computers: Computer[];
	jobs: (Job & {
		owner: string;
		parts?: {
			number: number;
			retries: number;
			device: string | null;
			state: keyof typeof stages;
			durationMs: number | null;
			accelerator?: string;
			kernelUs?: number;
			count: number | null;
		}[];
	})[];
};
export type Change = { version: string } & (
	| { operation: "member"; member: string; quota: number; suspended: boolean }
	| { operation: "approve"; member: string; digest: string }
	| { operation: "link" | "revoke"; id: string }
	| { operation: "cpu" | "gpu"; id: string; enabled: boolean }
);
const date = (value: string | number) =>
	new Date(value).toLocaleString("fr-FR");
const contact = (member?: Member) =>
	member?.name || member?.email || "Non rattaché";

export function Admin({
	data,
	busy,
	save,
	refresh,
	tab,
	setTab,
}: {
	data: Directory;
	busy: boolean;
	save: (change: Change) => Promise<boolean>;
	refresh: () => void;
	tab: string;
	setTab: (tab: string) => void;
}) {
	const { members, computers, jobs } = data;
	const [search, setSearch] = useState("");
	const [message, setMessage] = useState("");
	const byId = new Map(members.map((m) => [m.id, m]));
	const matches = (owner: string, extra = "") => {
		const m = byId.get(owner);
		return `${contact(m)} ${m?.email ?? ""} ${extra}`
			.toLowerCase()
			.includes(search.trim().toLowerCase());
	};
	async function update(change: Change, success: string) {
		setMessage("");
		const saved = await save(change);
		if (saved) setMessage(success);
		return saved;
	}
	const tabs = [
		["Membres", members.length],
		["Ordinateurs", computers.filter((pc) => !pc.revoked).length],
		["Tâches", jobs.length],
	] as const;
	const visibleMembers = members.filter((m) =>
		matches(m.id, m.roles.join(" ")),
	);
	const visiblePCs = computers.filter((pc) =>
		matches(pc.owner, pc.id.slice(0, 12)),
	);
	const visibleJobs = jobs.filter((job) =>
		matches(
			job.owner,
			`${job.id} ${states[job.state]} ${job.parts?.map((p) => p.device?.slice(0, 12)).join(" ") ?? ""}`,
		),
	);
	return (
		<section className="admin-panel" aria-label="Gestion de la bêta">
			<div className="admin-tabs">
				{tabs.map(([label, count]) => (
					<button
						key={label}
						type="button"
						aria-pressed={tab === label}
						onClick={() => {
							setTab(label);
							setSearch("");
							setMessage("");
						}}
					>
						{label} <strong>{count}</strong>
					</button>
				))}
			</div>
			<div className="tools">
				<input
					type="search"
					aria-label="Rechercher dans la vue"
					placeholder="Nom, e-mail ou identifiant…"
					value={search}
					onChange={(e) => setSearch(e.target.value)}
				/>
				<button
					type="button"
					disabled={busy}
					onClick={() => {
						setMessage("");
						refresh();
					}}
				>
					Actualiser la vue
				</button>
			</div>
			{tab !== "Membres" && (
				<p className="cpu-summary">
					<strong>
						{computers.filter((pc) => pc.state === "ready").length} PC
						disponibles
					</strong>
					<span>
						{computers.filter((pc) => pc.state === "working").length} en calcul
					</span>
					<span>
						Relevé : {new Date(data.updated).toLocaleTimeString("fr-FR")} ·
						suivi automatique
					</span>
				</p>
			)}
			{message && <p role="status">{message}</p>}
			{tab === "Membres" && (
				<>
					<p>
						Comptes vus dans la bêta · rôles attribués dans Entra. Suspendre
						bloque les tâches et les PC associés, sans désactiver le compte
						Microsoft.
					</p>
					{visibleMembers.map((m) => (
						<div className="admin-row" key={`${m.id}-${m.version}`}>
							<div>
								<strong>
									{contact(m)}
									{m.self ? " · Moi" : ""}
								</strong>
								<p>{m.email || "E-mail non fourni"}</p>
								<small>{m.roles.join(" · ")}</small>
							</div>
							<form
								className="tools"
								onSubmit={(e) => {
									e.preventDefault();
									const quota = Number(
										new FormData(e.currentTarget).get("quota"),
									);
									void update(
										{
											operation: "member",
											member: m.id,
											quota,
											suspended: m.suspended,
											version: m.version,
										},
										"Quota enregistré.",
									);
								}}
							>
								<label>
									Quota / jour{" "}
									<input
										name="quota"
										type="number"
										required
										min={0}
										max={100}
										defaultValue={m.quota}
									/>
								</label>
								<button type="submit" disabled={busy}>
									Enregistrer
								</button>
								<span>{m.used} utilisés (UTC)</span>
							</form>
							{m.self ? (
								<span>Compte actif</span>
							) : (
								<button
									type="button"
									disabled={busy}
									onClick={() => {
										if (
											!m.suspended &&
											!window.confirm(`Suspendre ${contact(m)} et ses PC ?`)
										)
											return;
										void update(
											{
												operation: "member",
												member: m.id,
												quota: m.quota,
												suspended: !m.suspended,
												version: m.version,
											},
											m.suspended
												? "Membre réactivé. Relancer ses sondes."
												: "Membre suspendu.",
										);
									}}
								>
									{m.suspended ? "Réactiver" : "Suspendre"}
								</button>
							)}
						</div>
					))}
					{!visibleMembers.length && <p>Aucun membre trouvé.</p>}
				</>
			)}
			{tab === "Ordinateurs" && (
				<>
					<h3>Plan GPU · simulation uniquement</h3>
					<p>
						Indépendant des tâches GPU HTTPS. Priorité à la charge la plus
						faible, puis à la VRAM proposée et au temps du test CUDA. Aucun lot
						n’est envoyé.
					</p>
					<div className="cpu-summary">
						{data.gpuPlan.length
							? data.gpuPlan
									.map((id, i) => `Lot ${i + 1} · ${id.slice(0, 12)}`)
									.join(" / ")
							: "Aucun lot proposé : aucun candidat ou file suspendue."}
					</div>
					<h3>Approuver un contributeur</h3>
					<p>
						Vérifiez l’empreinte avec le propriétaire. Cette autorisation
						concerne uniquement la télémétrie. Chaque calcul CPU ou GPU
						nécessite une autorisation distincte et un démarrage manuel sur le
						PC.
					</p>
					<form
						className="tools"
						onSubmit={async (e) => {
							e.preventDefault();
							const form = e.currentTarget;
							const values = new FormData(form);
							const m = byId.get(String(values.get("member")));
							if (!m || m.suspended) return;
							const digest = String(values.get("digest")).toLowerCase();
							if (
								!window.confirm(
									`Autoriser la sonde ${digest.slice(0, 8)}… pour ${contact(m)} ?`,
								)
							)
								return;
							if (
								await update(
									{
										operation: "approve",
										member: m.id,
										digest,
										version: m.version,
									},
									"PC approuvé. Le contributeur peut activer la sonde.",
								)
							)
								form.reset();
						}}
					>
						<select
							name="member"
							aria-label="Propriétaire du PC"
							required
							defaultValue=""
						>
							<option value="" disabled>
								Choisir un membre actif
							</option>
							{members
								.filter((m) => !m.suspended)
								.map((m) => (
									<option key={m.id} value={m.id}>
										{contact(m)} · {m.email || m.id.slice(0, 8)}
									</option>
								))}
						</select>
						<input
							name="digest"
							aria-label="Empreinte SHA-256"
							placeholder="Empreinte SHA-256"
							autoComplete="off"
							required
							pattern="[0-9a-fA-F]{64}"
							maxLength={64}
						/>
						<button type="submit" disabled={busy}>
							Approuver le PC
						</button>
					</form>
					<p>
						{computers.filter((pc) => pc.online).length} en ligne ·{" "}
						{computers.filter((pc) => pc.revoked).length} révoqués · télémétrie
						: 60 s · disponibilité CPU : demande de lot depuis moins de 35 s.
					</p>
					{visiblePCs.map((pc) => (
						<div className="admin-row" key={pc.id}>
							<div>
								<strong>PC · {pc.id.slice(0, 12)}</strong>
								<p>{contact(byId.get(pc.owner))}</p>
							</div>
							<div>
								<b className="cpu-state" data-state={pc.state}>
									{presence[pc.state]}
								</b>
								{pc.score && (
									<p>
										Fiabilité CPU ·{" "}
										{pc.score.reliability === null
											? "Pas encore de mesure"
											: `${pc.score.reliability} % sur ${pc.score.samples} tentative(s) · moyenne ${duration(pc.score.ms)} par lot`}
									</p>
								)}
								<p>
									{pc.last
										? `${pc.gpus} GPU · ${(pc.vram / 1024).toLocaleString("fr-FR", { maximumFractionDigits: 2 })} Gio VRAM · ${date(pc.last)}`
										: "Aucun relevé"}
								</p>
								<p>
									<strong>GPU · {gpuReasons[pc.gpu.reason]}</strong>
									{pc.gpu.energy != null && (
										<p>
											{pc.gpu.offered} Mio proposés · carte entière sur 24 h
											(périodes mesurées) : ≈ {pc.gpu.energy.toFixed(2)} Wh
										</p>
									)}
								</p>
								{pc.gpu.free != null && (
									<p>
										{pc.gpu.free} Mio libres · charge{" "}
										{pc.gpu.load == null ? "inconnue" : `${pc.gpu.load} %`}
									</p>
								)}
								{pc.gpu.probe && (
									<p>
										Diagnostic du {date(pc.gpu.probe.seen)} · CUDA :{" "}
										{pc.gpu.probe.cuda} · Vulkan : {pc.gpu.probe.vulkan}{" "}
										périphérique(s) détecté(s) · {pc.gpu.probe.ms.toFixed(2)} ms
										· carte entière : {pc.gpu.probe.watts.toFixed(1)} W · ≈{" "}
										{pc.gpu.probe.joules.toFixed(2)} J
									</p>
								)}
							</div>
							{!pc.revoked && (
								<div className="tools">
									{!pc.unlinked && (
										<button
											type="button"
											disabled={busy || (pc.suspended && !pc.gpuEnabled)}
											onClick={() => {
												if (
													window.confirm(
														`${pc.gpuEnabled ? "Retirer" : "Accorder"} l’autorisation GPU HTTPS du PC ${pc.id.slice(0, 12)} ?`,
													)
												)
													void update(
														{
															operation: "gpu",
															id: pc.id,
															version: pc.version,
															enabled: !pc.gpuEnabled,
														},
														pc.gpuEnabled
															? "GPU interdit."
															: "GPU autorisé. Accord local requis par lot.",
													);
											}}
										>
											{pc.gpuEnabled
												? "Retirer l’autorisation GPU"
												: "Autoriser le GPU"}
										</button>
									)}
									{!pc.unlinked && (
										<button
											type="button"
											disabled={busy || (pc.suspended && !pc.cpu)}
											onClick={() => {
												if (
													window.confirm(
														`${pc.cpu ? "Retirer" : "Accorder"} l’autorisation de calcul CPU du PC ${pc.id.slice(0, 12)} ?`,
													)
												)
													void update(
														{
															operation: "cpu",
															id: pc.id,
															version: pc.version,
															enabled: !pc.cpu,
														},
														pc.cpu
															? "Calcul CPU interdit."
															: "CPU autorisé. Le propriétaire doit encore démarrer la contribution.",
													);
											}}
										>
											{pc.cpu
												? "Retirer l’autorisation CPU"
												: "Autoriser le CPU"}
										</button>
									)}
									{pc.unlinked && (
										<button
											type="button"
											disabled={busy}
											onClick={() =>
												void update(
													{ operation: "link", id: pc.id, version: pc.version },
													"PC rattaché à votre compte.",
												)
											}
										>
											Rattacher à mon compte
										</button>
									)}
									<button
										type="button"
										disabled={busy}
										onClick={() => {
											if (
												window.confirm(
													`Révoquer définitivement le PC ${pc.id.slice(0, 12)} ? Une nouvelle identité sera nécessaire.`,
												)
											)
												void update(
													{
														operation: "revoke",
														id: pc.id,
														version: pc.version,
													},
													"PC révoqué.",
												);
										}}
									>
										Révoquer
									</button>
								</div>
							)}
						</div>
					))}
					{!visiblePCs.length && <p>Aucun ordinateur trouvé.</p>}
				</>
			)}
			{tab === "Tâches" && (
				<>
					<p>
						Dernière tâche par compte. Durées mesurées par Azure, réseau inclus.
						Un lot en cours correspond à une réservation de 30 s maximum.
					</p>
					{visibleJobs.map((job) => (
						<section className="cpu-job" key={job.id}>
							<div className="admin-row">
								<div>
									<strong>{contact(byId.get(job.owner))}</strong>
									<p>{job.id}</p>
								</div>
								<b>{jobLabel(job)}</b>
								<span>
									Créé le {date(job.expires - 120000)}
									{job.elapsedMs != null && (
										<p>Temps total : {duration(job.elapsedMs)}</p>
									)}
								</span>
							</div>
							{job.parts && (
								<>
									<div className="cpu-progress">
										<progress
											aria-label="Lots vérifiés"
											value={job.completed}
											max={job.parts.length}
										/>
										<strong>
											{((job.completed ?? 0) * 100) / job.parts.length} %
										</strong>
									</div>
									<div className="cpu-table">
										<table>
											<thead>
												<tr>
													<th>Lot</th>
													<th>PC</th>
													<th>État</th>
													<th>Durée</th>
													{job.lots === 8 && <th>GPU · noyau déclaré</th>}
													<th>
														{job.gpu ? "Valeurs FP32" : "Nombres premiers"}
													</th>
												</tr>
											</thead>
											<tbody>
												{job.parts.map((p) => (
													<tr key={p.number}>
														<th scope="row">
															{p.number}/{job.lots ?? (job.gpu ? 2 : 4)}
														</th>
														<td>{p.device?.slice(0, 12) ?? "—"}</td>
														<td>
															<span className="cpu-state" data-state={p.state}>
																{stages[p.state]}
																{p.retries > 0 &&
																	` · ${p.retries} réattribution(s)`}
															</span>
														</td>
														<td>{duration(p.durationMs)}</td>
														{job.lots === 8 && (
															<td>
																{p.kernelUs
																	? `${p.accelerator} · ${p.kernelUs} µs`
																	: "—"}
															</td>
														)}
														<td>{p.count?.toLocaleString("fr-FR") ?? "—"}</td>
													</tr>
												))}
											</tbody>
										</table>
									</div>
								</>
							)}
						</section>
					))}
					{!visibleJobs.length && <p>Aucune tâche trouvée.</p>}
				</>
			)}
		</section>
	);
}
