import { type AccountInfo, PublicClientApplication } from "@azure/msal-browser";
import { type ReactNode, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import {
	Admin,
	type Change,
	type Directory,
	type Job,
	jobLabel,
} from "./Admin";

const clientId = "c0abbad2-467e-4c85-819d-bb9836016952";
const scopes = [`${clientId}/beta.access`];
const client = new PublicClientApplication({
	auth: {
		clientId,
		authority:
			"https://login.microsoftonline.com/122af547-1901-4078-b3c0-9f19943d851f",
		redirectUri: "https://icy-mud-0a447fc03.3.azurestaticapps.net/membres/",
		navigateToLoginRequestUrl: false,
	},
	cache: { cacheLocation: "sessionStorage" },
});
const ready = client.initialize().then(() => client.handleRedirectPromise());
export type CpuRegion = {
	country: string | null;
	ready: number;
	working: number;
};
type Status = {
	catalog: {
		ready: number;
		working: number;
		queued: number;
		pending: number;
		position: number | null;
		estimate: number | null;
		regions: CpuRegion[];
	};
	admin?: Directory;
	quota: number;
	paused: boolean;
	remaining: number;
	roles: string[];
	job: Job | null;
};
const failures: Record<number, string> = {
	401: "Session invalide ou expirée. Reconnectez-vous.",
	403: "Accès refusé. Vérifiez votre rôle ou une suspension auprès de l’administrateur.",
	409: "État modifié, empreinte déjà enregistrée ou limite atteinte. Actualisez la vue.",
	429: "Quota quotidien atteint. Réinitialisation à minuit UTC.",
	503: "Tâches suspendues ou service indisponible.",
};

class DiagnosticError extends Error {}

const photoScopes = ["https://graph.microsoft.com/User.Read"];

function Avatar({ account }: { account: AccountInfo }) {
	const [photo, setPhoto] = useState("");
	const [unavailable, setUnavailable] = useState(false);
	const name = account.name?.trim() || "Mon compte";
	const initials = name
		.split(/\s+/)
		.slice(0, 2)
		.map((part) => part.charAt(0))
		.join("")
		.toUpperCase();
	useEffect(() => {
		const controller = new AbortController();
		let url = "";
		async function load() {
			const graph = await client.acquireTokenSilent({
				account,
				scopes: photoScopes,
			});
			const response = await fetch(
				"https://graph.microsoft.com/v1.0/me/photos/96x96/$value",
				{
					headers: { Authorization: `Bearer ${graph.accessToken}` },
					cache: "no-store",
					redirect: "error",
					credentials: "omit",
					signal: AbortSignal.any([
						controller.signal,
						AbortSignal.timeout(10000),
					]),
				},
			);
			if (response.status === 404) return;
			if (!response.ok) throw new Error("Photo indisponible");
			const image = await response.blob();
			if (controller.signal.aborted) return;
			url = URL.createObjectURL(image);
			setPhoto(url);
		}
		load().catch(() => {
			if (!controller.signal.aborted) setUnavailable(true);
		});
		return () => {
			controller.abort();
			if (url) URL.revokeObjectURL(url);
		};
	}, [account]);
	return (
		<span
			className="avatar"
			title={unavailable ? `${name} · Photo indisponible` : name}
		>
			{photo && !unavailable ? (
				<img src={photo} alt="" onError={() => setUnavailable(true)} />
			) : (
				initials
			)}
		</span>
	);
}

async function request(
	action: string,
	id?: string,
	change?: Change,
): Promise<Status> {
	return (await betaResponse(action, id, change)).json();
}

async function betaResponse(
	action: string,
	id?: string,
	change?: Change,
	offset?: number,
) {
	const account = client.getActiveAccount();
	if (!account) throw new DiagnosticError(failures[401]);
	const login = await client
		.acquireTokenSilent({ account, scopes })
		.catch(() => {
			client.setActiveAccount(null);
			throw new DiagnosticError(
				"Microsoft Entra n’a pas renouvelé la session. Reconnectez-vous.",
			);
		});
	const response = await fetch("/api/beta", {
		headers: {
			"X-OCN-Access": `Bearer ${login.accessToken}`,
			"Content-Type": "application/json",
		},
		redirect: "error",
		cache: "no-store",
		signal: AbortSignal.timeout(action === "download" ? 45000 : 15000),
		...(action === "status"
			? {}
			: {
					method: "POST",
					body: JSON.stringify({ action, id, ...change, offset }),
				}),
	});
	if (!response.ok) {
		if ([401, 403].includes(response.status)) await client.clearCache();
		if (
			response.status === 401 &&
			response.headers.get("content-type")?.includes("application/json")
		) {
			const { reason } = await response.json();
			if (reason === "missing_token")
				throw new DiagnosticError("L’API n’a pas reçu le jeton Entra.");
			if (reason === "invalid_token")
				throw new DiagnosticError("L’API n’a pas pu valider le jeton Entra.");
		}
		throw new DiagnosticError(
			failures[response.status] ?? `Diagnostic refusé (${response.status}).`,
		);
	}
	return response;
}

async function download(id: string, progress: (value: string) => void) {
	const chunks: Blob[] = [];
	let offset = 0;
	let total = 0;
	let version: string | null = null;
	do {
		const response = await betaResponse("download", id, undefined, offset);
		const size = Number(response.headers.get("X-OCN-Size"));
		const etag = response.headers.get("X-OCN-Version");
		const chunk = await response.blob();
		if (
			!etag ||
			!Number.isSafeInteger(size) ||
			size <= 0 ||
			size > 2 ** 31 ||
			(offset && (size !== total || version !== etag)) ||
			chunk.size !== Math.min(4 * 1024 * 1024, size - offset)
		)
			throw new DiagnosticError(
				"Fichier incomplet ou modifié. Relancez le téléchargement.",
			);
		version = etag;
		total = size;
		chunks.push(chunk);
		offset += chunk.size;
		progress(`${id} · ${Math.floor((100 * offset) / total)} %`);
	} while (offset < total);
	const link = document.createElement("a");
	link.href = URL.createObjectURL(
		new Blob(chunks, { type: "application/octet-stream" }),
	);
	link.download = id;
	link.click();
	window.setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}

export default function Beta({
	renderFlows,
}: {
	renderFlows: (regions: CpuRegion[]) => ReactNode;
}) {
	const [status, setStatus] = useState<Status>();
	const [busy, setBusy] = useState(true);
	const [tab, setTab] = useState("Membres");
	const [syncError, setSyncError] = useState("");
	const [error, setError] = useState("");
	const [progress, setProgress] = useState("");
	const [account, setAccount] = useState<AccountInfo | null>(null);
	const header = document.getElementById("account");
	useEffect(() => {
		ready
			.then(async (result) => {
				if (result) {
					client.setActiveAccount(result.account);
					location.hash = "beta";
				}
				if (client.getActiveAccount()) setStatus(await request("status"));
			})
			.catch((e) => {
				location.hash = "beta";
				setError(
					e instanceof DiagnosticError
						? e.message
						: "Connexion Entra interrompue ou service indisponible.",
				);
			})
			.finally(() => {
				setAccount(client.getActiveAccount());
				setBusy(false);
			});
	}, []);
	const active =
		(status?.job?.state === "queued" && (status.job.cpu || status.job.gpu)) ||
		status?.admin?.jobs.some(
			(job) => (job.cpu || job.gpu) && job.state === "queued",
		);
	const interval = active ? 3000 : status ? 15000 : 0;
	useEffect(() => {
		if (!interval || busy || !account) return;
		let cancelled = false;
		let timer: number;
		async function poll() {
			if (!document.hidden) {
				try {
					const next = await request("status");
					if (cancelled) return;
					setStatus(next);
					setSyncError("");
				} catch (e) {
					if (cancelled) return;
					if (!client.getActiveAccount()) {
						setStatus(undefined);
						setAccount(null);
					}
					setSyncError(
						e instanceof DiagnosticError
							? e.message
							: "Suivi interrompu. Dernier relevé affiché.",
					);
				}
			}
			if (!cancelled) timer = window.setTimeout(poll, interval);
		}
		timer = window.setTimeout(poll, interval);
		return () => {
			cancelled = true;
			window.clearTimeout(timer);
		};
	}, [interval, busy, account]);
	async function run(action: string, change?: Change, file?: string) {
		setBusy(true);
		setError("");
		setSyncError("");
		try {
			if (action === "logout") {
				await client.clearCache();
				setStatus(undefined);
				return false;
			}
			if (!client.getActiveAccount()) {
				await client.loginRedirect({
					scopes,
					extraScopesToConsent: photoScopes,
					prompt: "select_account",
				});
				return false;
			}
			if (action === "download" && file) {
				setProgress("Préparation du téléchargement…");
				await download(file, setProgress);
				return true;
			}
			setStatus(
				await request(
					action,
					action === "simulate" || action === "cancel"
						? status?.job?.id
						: undefined,
					change,
				),
			);
			return true;
		} catch (e) {
			if (!client.getActiveAccount()) setStatus(undefined);
			setError(
				e instanceof DiagnosticError ? e.message : "Connexion interrompue.",
			);
			return false;
		} finally {
			setProgress("");
			setAccount(client.getActiveAccount());
			setBusy(false);
		}
	}
	const queued = status?.job?.state === "queued";
	const catalog = status?.catalog;
	return (
		<article id="beta" className="chart">
			{header &&
				createPortal(
					account ? (
						<details className="account-menu">
							<summary aria-label="Mon compte Microsoft">
								<Avatar key={account.homeAccountId} account={account} />
							</summary>
							<div>
								<strong>{account.name || "Mon compte"}</strong>
								<p>{status?.roles.join(" · ")}</p>
								<a href="#beta">
									{status?.roles.includes("OCN.Admin")
										? "Administration"
										: "Mes tâches"}
								</a>
								<button
									type="button"
									disabled={busy}
									onClick={() => run("logout")}
								>
									Quitter la session locale
								</button>
							</div>
						</details>
					) : (
						<button
							type="button"
							className="signin"
							disabled={busy}
							onClick={() => run("status")}
						>
							<svg
								width="20"
								height="20"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								strokeWidth="2"
								aria-hidden="true"
							>
								<circle cx="12" cy="8" r="4" />
								<path d="M4 21a8 8 0 0 1 16 0" />
							</svg>
							Connexion
						</button>
					),
					header,
				)}
			<small>Pilote Sonceboz 1.0.1 · Microsoft Entra ID</small>
			<h2>Télécharger le client Windows x64</h2>
			<p>
				Deux formats complets, non signés : validation IT requise. Moteurs IA
				CUDA et Vulkan sans modèle, agents CPU/GPU à démarrage manuel.
				Choisissez le mode Communauté Azure. Après votre accord et l’approbation
				du PC, les mesures matérielles sont partagées au lancement. Accord
				révocable depuis l’icône OCN.
			</p>
			{account && status ? (
				<section aria-label="Téléchargements privés">
					{[
						["OpenCompute-Offline-x64.exe", "Installateur Windows (.exe)"],
						["OCN-Pilote-1.0.1-x64.zip", "Kit portable (.zip)"],
						["SHA256SUMS", "Empreintes SHA-256"],
						["OpenCompute-source.zip", "Code source"],
					].map(([file, label]) => (
						<button
							type="button"
							key={file}
							disabled={busy}
							onClick={() => void run("download", undefined, file)}
						>
							{label}
						</button>
					))}
					{progress && (
						<p role="status">{progress} · Gardez cette page ouverte.</p>
					)}
				</section>
			) : (
				<button
					type="button"
					disabled={busy}
					onClick={() => void run("status")}
				>
					Accéder aux téléchargements avec Microsoft Entra
				</button>
			)}
			{!account && (
				<p>
					À la connexion, votre nom, votre e-mail et vos rôles Entra sont
					enregistrés dans le registre réservé aux administrateurs OCN.
				</p>
			)}
			<h2>
				{status?.roles.includes("OCN.Admin")
					? "Administration du coordinateur"
					: "Calcul distribué CPU et GPU"}
			</h2>
			{error && <p role="alert">{error}</p>}
			{syncError && <p role="alert">{syncError}</p>}
			{catalog && (
				<section aria-label="Catalogue CPU">
					<h3>Réseau de calcul communautaire · CPU</h3>
					<div className="cpu-summary">
						<strong>{catalog.ready} PC disponibles</strong>
						<span>{catalog.working} en calcul</span>
						<span>
							{catalog.queued} tâche(s) active(s) · {catalog.pending} lot(s)
							restant(s)
						</span>
					</div>
					<p>
						{catalog.position &&
							`Votre position : ${catalog.position}/${catalog.queued} · `}
						{status?.paused
							? "File suspendue"
							: catalog.estimate == null
								? "Durée inconnue : aucun agent CPU actif."
								: `Nouvelle tâche : ≈ ${catalog.estimate} s, attente comprise${catalog.estimate >= 120 ? " · risque d’expiration" : ""}.`}
					</p>
					<details>
						<summary>Flux CPU par pays déclaré</summary>
						{renderFlows(catalog.regions)}
					</details>
				</section>
			)}
			{status?.admin && (
				<Admin
					data={status.admin}
					tab={tab}
					setTab={setTab}
					busy={busy}
					save={(change) => run("admin", change)}
					refresh={() => void run("status")}
				/>
			)}
			<p>
				Bêta calcul · nombres premiers sur CPU ou matrice fixe 512 × 512 sur
				GPU. Aucun texte ni document. Le calcul et la simulation partagent le
				quota. Sans PC actif, la tâche expire après 120 s.
			</p>
			{status && (
				<p>
					{status.roles.join(" · ")} ·{" "}
					{status.paused ? "Tâches suspendues" : "File ouverte"}
				</p>
			)}
			{status?.roles.includes("OCN.User") && (
				<p>
					{status.job ? jobLabel(status.job) : "Aucune tâche"} ·{" "}
					{status.remaining}/{status.quota} restants aujourd’hui (UTC).
				</p>
			)}
			{status && (
				<p>
					IA privée : ouvrez le tableau de bord depuis l’icône OCN sur votre PC
					pour discuter avec le modèle GGUF et traiter des lots indépendants. Ce
					portail ne reçoit ni questions ni réponses.
				</p>
			)}
			{status && (
				<>
					<p>
						GPU : HTTPS sortant sans VPN par défaut. Après accord de votre
						organisation, créez une tâche puis saisissez son identifiant dans «
						Calcul GPU distribué » sur chaque PC autorisé. Automatique : un
						accord par tâche et par PC, huit lots regroupés par quatre au
						maximum. Les GPU compatibles peuvent travailler en parallèle. Manuel
						: deux contributions distinctes. Pour le VPN privé + mTLS, utilisez
						GPU Pair sans créer de tâche Azure.
					</p>
					<p>
						Sonceboz · contribution volontaire : pour une tâche GPU automatique,
						choisissez « Inactivité uniquement » sur le PC NVIDIA et validez
						rapidement l’identifiant. Laissez ensuite le poste inactif 60 s. Le
						délai Azure de 120 s inclut cette attente. La reprise arrête la
						contribution de ce PC, pas celle des autres. Aucun horaire ni
						événement clavier ou souris n’est envoyé.
					</p>
				</>
			)}
			{status?.job?.gpu && (
				<p style={{ overflowWrap: "anywhere" }}>
					Tâche GPU : <code>{status.job.id}</code>
					{status.job.lots === 8 && (
						<>
							{" "}
							<progress
								aria-label="Lots GPU vérifiés"
								max={8}
								value={status.job.completed}
							/>
							{status.job.baselineMs && status.job.elapsedMs != null && (
								<span>
									{" "}
									Durée totale : {(status.job.elapsedMs / 1000).toFixed(3)} s ·
									variation par rapport à la tâche GPU précédente :{" "}
									{(
										(status.job.elapsedMs / status.job.baselineMs - 1) *
										100
									).toFixed(1)}{" "}
									% (attente et réseau inclus).
								</span>
							)}
						</>
					)}
					{status.job.digest && (
						<>
							{" "}
							· SHA-256 : <code>{status.job.digest}</code>
						</>
					)}
				</p>
			)}
			{status && (
				<p>
					Le menu Windows « Diagnostic GPU local » teste CUDA et détecte Vulkan.
					L’envoi du bilan à l’administration est facultatif. Pour participer à
					la simulation, ouvrez « Disponibilité GPU » dans le menu Windows et
					choisissez vos horaires et seuils. La simulation nécessite une session
					partagée et un diagnostic partagé de moins de 24 h.
				</p>
			)}
			<div className="tools">
				<button type="button" disabled={busy} onClick={() => run("status")}>
					{status ? "Actualiser" : "Se connecter à la bêta"}
				</button>
				{status?.roles.includes("OCN.User") &&
					(queued ? (
						<>
							{!status.job?.cpu && !status.job?.gpu && (
								<button
									type="button"
									disabled={busy || status.paused}
									onClick={() => run("simulate")}
								>
									Simuler le traitement
								</button>
							)}
							<button
								type="button"
								disabled={busy}
								onClick={() => run("cancel")}
							>
								Annuler
							</button>
						</>
					) : (
						<>
							<button
								type="button"
								disabled={busy || status.paused || !status.remaining}
								onClick={() => run("primes")}
							>
								Lancer le calcul CPU
							</button>
							<button
								type="button"
								disabled={busy || status.paused || !status.remaining}
								onClick={() => run("adaptive")}
							>
								Créer une tâche GPU automatique · HTTPS
							</button>
							<button
								type="button"
								disabled={busy || status.paused || !status.remaining}
								onClick={() => run("matrix")}
							>
								Créer une tâche GPU manuelle
							</button>
							<button
								type="button"
								disabled={busy || status.paused || !status.remaining}
								onClick={() => run("enqueue")}
							>
								Préparer une simulation
							</button>
						</>
					))}
				{status?.roles.includes("OCN.Admin") && (
					<button
						type="button"
						disabled={busy}
						onClick={() => run(status.paused ? "resume" : "pause")}
					>
						{status.paused ? "Rétablir les tâches" : "Suspendre les tâches"}
					</button>
				)}
				{status && (
					<button type="button" disabled={busy} onClick={() => run("logout")}>
						Quitter la session locale
					</button>
				)}
			</div>
		</article>
	);
}
