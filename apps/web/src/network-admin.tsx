import { Fragment, lazy, Suspense, useEffect, useState } from "react";
import type { DatabaseClient } from "./network";
import type { Reading } from "./network-charts";
import { refreshStats, type Snapshot } from "./observatory";

const NetworkCharts = lazy(() => import("./network-charts"));

export const roles = {
	member: "Membre",
	contributor: "Contributeur",
	moderator: "Modérateur",
	admin: "Administrateur",
};
const labels = {
	login: "Connexion",
	revoke: "Appareil révoqué",
	suspend: "Compte suspendu",
	restore: "Compte rétabli",
};
type Operation = Exclude<keyof typeof labels, "login">;
type Account = {
	id: string;
	email: string | null;
	nickname: string | null;
	role: keyof typeof roles | null;
	last_sign_in_at: string | null;
	suspended_at: string | null;
	devices: {
		id: string;
		label: string;
		windows: boolean;
		last_seen: string | null;
		shared: boolean;
		online: boolean;
		revoked: boolean;
	}[];
};
type Overview = {
	stats: Snapshot;
	total: number;
	suspended: number;
	accounts: Account[];
	events: {
		id: number;
		occurred_at: string;
		action: keyof typeof labels;
		actor: string;
		target: string;
		device_id: string | null;
	}[];
};
export type AdminFunctions = {
	portal_suspended: { Args: Record<never, never>; Returns: boolean };
	portal_admin_action: {
		Args: { operation: Operation; account_id: string; device_id?: string };
		Returns: undefined;
	};
	portal_admin_overview: {
		Args: { account_page: number; event_page: number; search_term: string };
		Returns: Overview;
	};
};

function date(value: string | null) {
	return value ? new Date(value).toLocaleString("fr-FR") : "Jamais";
}

export function NetworkAdmin({
	db,
	userId,
}: {
	db: DatabaseClient;
	userId: string;
}) {
	const [view, setView] = useState<"accounts" | "events" | "charts">(
		"accounts",
	);
	const [readings, setReadings] = useState<Reading[]>([]);
	const [query, setQuery] = useState({
		account_page: 0,
		event_page: 0,
		search_term: "",
	});
	const [data, setData] = useState<Overview>();
	const [error, setError] = useState("");
	const [feedback, setFeedback] = useState("");
	const [busy, setBusy] = useState(false);
	const [expanded, setExpanded] = useState<string>();
	const reload = () => setQuery((previous) => ({ ...previous }));

	useEffect(() => {
		let active = true;
		const controller = new AbortController();
		async function load() {
			const result = await db
				.rpc("portal_admin_overview", query)
				.abortSignal(controller.signal);
			if (!active) return;
			if (result.error) {
				setData(undefined);
				setError("Suivi indisponible. Vérifiez vos droits ou la connexion.");
			} else {
				setError("");
				setData(result.data);
				const { online, devices, cpu, gpu, ram, vram } = result.data.stats;
				const at = Date.now();
				const reading = { at, online, devices, cpu, gpu, ram, vram };
				setReadings((previous) => [
					...previous.filter(
						(r) =>
							r.at > at - 3600000 &&
							Math.floor(r.at / 60000) !== Math.floor(at / 60000),
					),
					reading,
				]);
			}
		}
		void load();
		const timer = window.setInterval(() => {
			if (!document.hidden) setQuery((previous) => ({ ...previous }));
		}, 60000);
		return () => {
			active = false;
			controller.abort();
			clearInterval(timer);
		};
	}, [db, query]);

	async function change(
		operation: Operation,
		account: Account,
		device?: Account["devices"][number],
	) {
		const target = account.email ?? account.id;
		const prompt = device
			? `Révoquer définitivement « ${device.label} » pour ${target} ?`
			: operation === "suspend"
				? `Suspendre ${target} et révoquer définitivement tous ses appareils ?`
				: `Rétablir l’accès de ${target} sans réactiver ses appareils ?`;
		if (!window.confirm(prompt)) return;
		setBusy(true);
		const { error } = await db.rpc("portal_admin_action", {
			operation,
			account_id: account.id,
			...(device && { device_id: device.id }),
		});
		setBusy(false);
		setFeedback(
			error
				? "Action non confirmée. Vérifiez le journal avant de réessayer."
				: `${labels[operation]} · ${target}`,
		);
		refreshStats();
		reload();
	}
	const listing = view === "accounts";
	const pageKey = listing ? "account_page" : "event_page";
	const page = query[pageKey];
	const turn = (number: number) => setQuery({ ...query, [pageKey]: number });
	return (
		<>
			<div className="admin-tools">
				<button
					type="button"
					aria-pressed={listing}
					onClick={() => setView("accounts")}
				>
					Comptes et appareils
				</button>
				<button
					type="button"
					aria-pressed={view === "events"}
					onClick={() => setView("events")}
				>
					Journal · 30 jours
				</button>
				<button
					type="button"
					aria-pressed={view === "charts"}
					onClick={() => setView("charts")}
				>
					Graphiques
				</button>
				<button type="button" onClick={reload}>
					Actualiser
				</button>
			</div>
			{feedback && <p role="status">{feedback}</p>}
			{error && <p role="alert">{error}</p>}
			{!data && !error && <p role="status">Chargement du suivi…</p>}
			{data && (
				<>
					<div className="totals">
						{Object.entries({
							Comptes: data.total,
							Suspendus: data.suspended,
							"PC en ligne": data.stats.online,
							"Appareils partagés": data.stats.devices,
							"Lots CPU": `${data.stats.verified}/4`,
							"Lots GPU": `${data.stats.gpu_verified}/4`,
						}).map(([label, value]) => (
							<article key={label}>
								{label}
								<strong>{value}</strong>
							</article>
						))}
					</div>
					<p>
						Actualisation chaque minute · Présence : signal depuis moins de 12
						minutes.
					</p>
					{view === "charts" ? (
						<Suspense
							fallback={<p role="status">Chargement des graphiques…</p>}
						>
							<NetworkCharts readings={readings} history={data.stats.history} />
						</Suspense>
					) : listing ? (
						<>
							<form
								className="admin-tools"
								onSubmit={(event) => {
									event.preventDefault();
									const search = String(
										new FormData(event.currentTarget).get("search"),
									).trim();
									setQuery({ ...query, search_term: search, account_page: 0 });
								}}
							>
								<input
									type="search"
									name="search"
									aria-label="E-mail, pseudonyme ou identifiant"
									placeholder="E-mail, pseudonyme ou identifiant"
									maxLength={160}
									defaultValue={query.search_term}
								/>
								<button type="submit">Rechercher</button>
							</form>
							<p>
								Ouvrez les appareils du membre, puis choisissez « Révoquer ».
								Pour vos propres appareils :{" "}
								<a href="#compte">Mon compte → Mes ordinateurs</a>.
							</p>
							{!data.accounts.length && <p>Aucun compte trouvé.</p>}
							{data.accounts.length > 0 && (
								<div className="admin-grid">
									<table aria-label="Comptes et appareils">
										<thead>
											<tr>
												<th>Compte</th>
												<th>Accès</th>
												<th>Dernière connexion</th>
												<th>Appareils</th>
												<th>Action</th>
											</tr>
										</thead>
										<tbody>
											{data.accounts.slice(0, 10).map((account) => (
												<Fragment key={account.id}>
													<tr>
														<th scope="row">
															{account.nickname ?? "Sans pseudonyme"}
															<span>{account.email ?? account.id}</span>
														</th>
														<td>
															{account.suspended_at
																? "Suspendu"
																: account.role
																	? roles[account.role]
																	: "Sans profil"}
														</td>
														<td>{date(account.last_sign_in_at)}</td>
														<td>
															<button
																type="button"
																disabled={!account.devices.length}
																aria-expanded={expanded === account.id}
																onClick={() =>
																	setExpanded(
																		expanded === account.id
																			? undefined
																			: account.id,
																	)
																}
															>
																{expanded === account.id
																	? "Masquer"
																	: account.role !== "admin" &&
																			account.devices.some((d) => !d.revoked)
																		? "Voir et révoquer"
																		: "Voir"}{" "}
																({account.devices.length})
															</button>
															{account.devices.length > 0 && (
																<span>
																	{
																		account.devices.filter((d) => d.online)
																			.length
																	}{" "}
																	en ligne
																</span>
															)}
														</td>
														<td>
															{account.role !== "admin" ? (
																<button
																	type="button"
																	disabled={busy}
																	onClick={() =>
																		change(
																			account.suspended_at
																				? "restore"
																				: "suspend",
																			account,
																		)
																	}
																>
																	{account.suspended_at
																		? "Rétablir"
																		: "Suspendre"}
																</button>
															) : account.id === userId ? (
																<a href="#compte">Mes appareils →</a>
															) : (
																"Protégé"
															)}
														</td>
													</tr>
													{expanded === account.id &&
														account.devices.map((device) => (
															<tr className="device-row" key={device.id}>
																<th scope="row">
																	↳ {device.label}
																	<span>{device.id}</span>
																</th>
																<td>
																	{device.windows
																		? "Client installé"
																		: "Navigateur"}
																</td>
																<td>
																	{device.windows
																		? `Signal : ${date(device.last_seen)}`
																		: "—"}
																</td>
																<td>
																	{device.revoked
																		? "Révoqué"
																		: device.online
																			? "En ligne"
																			: device.shared
																				? "Déclaré"
																				: "Sans partage"}
																</td>
																<td>
																	{device.revoked ? (
																		"—"
																	) : account.id === userId ? (
																		<a href="#compte">Gérer dans Mon compte</a>
																	) : account.role === "admin" ? (
																		"Protégé"
																	) : (
																		<button
																			type="button"
																			disabled={busy}
																			onClick={() =>
																				change("revoke", account, device)
																			}
																		>
																			Révoquer
																		</button>
																	)}
																</td>
															</tr>
														))}
												</Fragment>
											))}
										</tbody>
									</table>
								</div>
							)}
						</>
					) : (
						<>
							<p>
								Connexions réussies à World Computing Network Server et actions
								de gestion depuis l’activation du journal. Une connexion ne
								signifie pas que l’accès membre a été accordé.
							</p>
							{!data.events.length && <p>Aucun événement.</p>}
							{data.events.length > 0 && (
								<div className="admin-grid">
									<table aria-label="Historique des accès">
										<thead>
											<tr>
												<th>Date</th>
												<th>Événement</th>
												<th>Acteur</th>
												<th>Cible</th>
											</tr>
										</thead>
										<tbody>
											{data.events.slice(0, 20).map((event) => (
												<tr key={event.id}>
													<td>{date(event.occurred_at)}</td>
													<td>{labels[event.action]}</td>
													<td>{event.actor}</td>
													<td>
														{event.action === "login" ? "—" : event.target}
														{event.device_id && <span>{event.device_id}</span>}
													</td>
												</tr>
											))}
										</tbody>
									</table>
								</div>
							)}
						</>
					)}
					{view !== "charts" && (
						<div className="admin-tools">
							<button
								type="button"
								disabled={!page}
								onClick={() => turn(page - 1)}
							>
								Précédent
							</button>
							Page {page + 1}
							<button
								type="button"
								disabled={
									listing
										? data.accounts.length <= 10
										: data.events.length <= 20
								}
								onClick={() => turn(page + 1)}
							>
								Suivant
							</button>
						</div>
					)}
				</>
			)}
		</>
	);
}
