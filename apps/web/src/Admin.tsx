import { useState } from "react";

export const states = {
	queued: "En attente",
	simulated: "Simulation terminée",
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
type Computer = {
	id: string;
	owner: string;
	online: boolean;
	unlinked: boolean;
	suspended: boolean;
	revoked: boolean;
	gpus: number;
	vram: number;
	last: string | null;
	version: string;
};
export type Directory = {
	members: Member[];
	computers: Computer[];
	jobs: {
		id: string;
		owner: string;
		state: keyof typeof states;
		expires: number;
	}[];
};
export type Change = { version: string } & (
	| { operation: "member"; member: string; quota: number; suspended: boolean }
	| { operation: "approve"; member: string; digest: string }
	| { operation: "link" | "revoke"; id: string }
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
}: {
	data: Directory;
	busy: boolean;
	save: (change: Change) => Promise<boolean>;
	refresh: () => void;
}) {
	const { members, computers, jobs } = data;
	const [tab, setTab] = useState("Membres");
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
		matches(job.owner, `${job.id} ${states[job.state]}`),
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
			{message && <p role="status">{message}</p>}
			{tab === "Membres" && (
				<>
					<p>
						Comptes vus dans la bêta · rôles attribués dans Entra. Suspendre
						bloque les diagnostics et les PC associés, sans désactiver le compte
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
					<h3>Approuver un contributeur</h3>
					<p>
						Vérifiez l’empreinte avec le propriétaire. Cette autorisation
						concerne uniquement la télémétrie, jamais le calcul.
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
						{computers.filter((pc) => pc.revoked).length} révoqués · seuil de
						présence : 60 s.
					</p>
					{visiblePCs.map((pc) => (
						<div className="admin-row" key={pc.id}>
							<div>
								<strong>PC · {pc.id.slice(0, 12)}</strong>
								<p>{contact(byId.get(pc.owner))}</p>
							</div>
							<div>
								<b>
									{pc.revoked
										? "Révoqué"
										: pc.suspended
											? "Suspendu"
											: pc.online
												? "En ligne"
												: pc.last
													? "Hors ligne"
													: "En attente"}
								</b>
								<p>
									{pc.last
										? `${pc.gpus} GPU · ${(pc.vram / 1024).toLocaleString("fr-FR", { maximumFractionDigits: 2 })} Gio VRAM · ${date(pc.last)}`
										: "Aucun relevé"}
								</p>
							</div>
							{!pc.revoked && (
								<div className="tools">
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
						Dernier diagnostic par compte · aucun contenu de requête. Actualisez
						pour suivre les changements.
					</p>
					{visibleJobs.map((job) => (
						<div className="admin-row" key={job.id}>
							<div>
								<strong>{contact(byId.get(job.owner))}</strong>
								<p>{job.id}</p>
							</div>
							<b>{states[job.state]}</b>
							<span>Créé le {date(job.expires - 120000)}</span>
						</div>
					))}
					{!visibleJobs.length && <p>Aucune tâche trouvée.</p>}
				</>
			)}
		</section>
	);
}
