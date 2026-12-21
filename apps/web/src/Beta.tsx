import { type AccountInfo, PublicClientApplication } from "@azure/msal-browser";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Admin, type Change, type Directory, states } from "./Admin";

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
type Status = {
	admin?: Directory;
	quota: number;
	paused: boolean;
	remaining: number;
	roles: string[];
	job: { id: string; state: keyof typeof states } | null;
};
const failures: Record<number, string> = {
	401: "Session invalide ou expirée. Reconnectez-vous.",
	403: "Accès refusé. Vérifiez votre rôle ou une suspension auprès de l’administrateur.",
	409: "État modifié, empreinte déjà enregistrée ou limite atteinte. Actualisez la vue.",
	429: "Quota quotidien atteint. Réinitialisation à minuit UTC.",
	503: "Diagnostics suspendus ou service indisponible.",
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
		signal: AbortSignal.timeout(15000),
		...(action === "status"
			? {}
			: {
					method: "POST",
					body: JSON.stringify({ action, id, ...change }),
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
	return response.json();
}

export default function Beta() {
	const [status, setStatus] = useState<Status>();
	const [busy, setBusy] = useState(true);
	const [error, setError] = useState("");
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
	async function run(action: string, change?: Change) {
		setBusy(true);
		setError("");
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
			setAccount(client.getActiveAccount());
			setBusy(false);
		}
	}
	const queued = status?.job?.state === "queued";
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
										: "Mes diagnostics"}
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
			<small>Bêta fermée · Microsoft Entra ID</small>
			{!account && (
				<p>
					À la connexion, votre nom, votre e-mail et vos rôles Entra sont
					enregistrés dans le registre réservé aux administrateurs OCN.
				</p>
			)}
			<h2>
				{status?.roles.includes("OCN.Admin")
					? "Administration du coordinateur"
					: "Diagnostic du coordinateur"}
			</h2>
			{error && <p role="alert">{error}</p>}
			{status?.admin && (
				<Admin
					data={status.admin}
					busy={busy}
					save={(change) => run("admin", change)}
					refresh={() => void run("status")}
				/>
			)}
			<p>
				Simulation sans texte, sans document et sans accès à un GPU.
				L’observatoire reste public.
			</p>
			{status && (
				<p>
					{status.roles.join(" · ")} ·{" "}
					{status.paused ? "Diagnostics suspendus" : "Diagnostics disponibles"}
				</p>
			)}
			{status?.roles.includes("OCN.User") && (
				<p>
					{status.job ? states[status.job.state] : "Aucun diagnostic"} ·{" "}
					{status.remaining}/{status.quota} restants aujourd’hui (UTC).
				</p>
			)}
			{status?.roles.includes("OCN.Contributor") && (
				<p>
					Contribution GPU fermée : moteur isolé et revue indépendante requis.
				</p>
			)}
			<div className="tools">
				<button type="button" disabled={busy} onClick={() => run("status")}>
					{status ? "Actualiser" : "Se connecter à la bêta"}
				</button>
				{status?.roles.includes("OCN.User") &&
					(queued ? (
						<>
							<button
								type="button"
								disabled={busy || status.paused}
								onClick={() => run("simulate")}
							>
								Simuler le traitement
							</button>
							<button
								type="button"
								disabled={busy}
								onClick={() => run("cancel")}
							>
								Annuler
							</button>
						</>
					) : (
						<button
							type="button"
							disabled={busy || status.paused || !status.remaining}
							onClick={() => run("enqueue")}
						>
							Mettre un diagnostic en file
						</button>
					))}
				{status?.roles.includes("OCN.Admin") && (
					<button
						type="button"
						disabled={busy}
						onClick={() => run(status.paused ? "resume" : "pause")}
					>
						{status.paused
							? "Rétablir les diagnostics"
							: "Suspendre les diagnostics"}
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
