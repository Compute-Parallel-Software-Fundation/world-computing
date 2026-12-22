import { createClient } from "@supabase/supabase-js";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { createRoot } from "react-dom/client";
import { type AdminFunctions, NetworkAdmin, roles } from "./network-admin";
import {
	type Capacities,
	type CountrySettings,
	CountryVisibility,
	Declaration,
	HomeGlobe,
	Observatory,
	refreshStats,
	type Snapshot,
} from "./observatory";

const url = "https://xcskxczqvbpkureanrmc.supabase.co";
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
const providers = ["google", "github"] as const;
type Profile = { nickname: string; role: keyof typeof roles };
type Device = Capacities & {
	globe_visible: boolean;
	windows: boolean;
	last_seen: string | null;
	id: string;
	label: string;
	revoked: boolean;
	created_at: string;
};

const client =
	typeof key === "string" && key.startsWith("sb_publishable_")
		? createClient<{
				public: {
					Tables: {
						devices: {
							Row: Device & { owner_id: string };
							Insert: Pick<Device, "id" | "label">;
							Update:
								| { label?: string; revoked?: true }
								| Capacities
								| CountrySettings;
							Relationships: [];
						};
						profiles: {
							Row: Profile & { id: string; created_at: string };
							Insert: { nickname: string };
							Update: { nickname: string };
							Relationships: [];
						};
					};
					Views: Record<never, never>;
					Functions: AdminFunctions & {
						register_windows: {
							Args: { device_name: string; fingerprint: string };
							Returns: string;
						};
						observatory: { Args: Record<never, never>; Returns: Snapshot };
						globe_countries: {
							Args: Record<never, never>;
							Returns: string[];
						};
					};
				};
			}>(url, key, { auth: { flowType: "pkce", detectSessionInUrl: false } })
		: null;

export type DatabaseClient = NonNullable<typeof client>;

function Devices({ db, user }: { db: DatabaseClient; user: string }) {
	const storageKey = `wcn:browser:${user}`;
	const [current, setCurrent] = useState<string | null>(null);
	const [devices, setDevices] = useState<Device[]>();
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const [editing, setEditing] = useState<string>();
	const [pairing, setPairing] = useState<{ id: string; code: string }>();
	const fields =
		"id,label,revoked,created_at,country,cpu,gpu,ram,vram,windows,last_seen,globe_visible";
	useEffect(() => {
		if (!pairing) return;
		const expiry = window.setTimeout(() => setPairing(undefined), 600000);
		return () => window.clearTimeout(expiry);
	}, [pairing]);

	async function registerWindows(label: string) {
		if (!devices || busy) return;
		if (label.length < 2 || !crypto.subtle) {
			setError(
				"Utilisez une connexion sécurisée et un nom d’au moins deux caractères.",
			);
			return;
		}
		setBusy(true);
		setError("");
		try {
			const hex = (bytes: Uint8Array) =>
				Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
			const code = hex(crypto.getRandomValues(new Uint8Array(32)));
			const fingerprint = hex(
				new Uint8Array(
					await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code)),
				),
			);
			const result = await db.rpc("register_windows", {
				device_name: label,
				fingerprint,
			});
			if (result.error) {
				setError(
					"Création du code non confirmée. Vérifiez la liste après rechargement.",
				);
				return;
			}
			setPairing({ id: result.data, code });
			const { data, error } = await db
				.from("devices")
				.select(fields)
				.eq("owner_id", user)
				.eq("id", result.data)
				.single();
			if (error)
				setError(
					"Code créé. Après association, rechargez la liste des appareils.",
				);
			else setDevices([data, ...devices]);
		} finally {
			setBusy(false);
		}
	}
	useEffect(() => {
		let active = true;
		try {
			setCurrent(localStorage.getItem(storageKey));
		} catch {
			setError(
				"Stockage local indisponible. Autorisez-le pour associer ce navigateur.",
			);
		}
		void db
			.from("devices")
			.select(fields)
			.eq("owner_id", user)
			.order("created_at", { ascending: false })
			.then(({ data, error }) => {
				if (!active) return;
				if (error)
					setError("Liste des ordinateurs indisponible. Rechargez la page.");
				else setDevices(data);
			});
		return () => {
			active = false;
		};
	}, [db, user, storageKey]);

	async function change(
		device?: Device,
		label?: string,
		declaration?: Capacities | CountrySettings,
	) {
		if (!devices || busy) return;
		setError("");
		if (label !== undefined && Array.from(label).length < 2) {
			setError("Choisissez un nom d’au moins deux caractères.");
			return;
		}
		const table = db.from("devices");
		let request:
			| ReturnType<typeof table.update>
			| ReturnType<typeof table.insert>;
		if (device) {
			if (
				label === undefined &&
				!declaration &&
				!window.confirm(
					`Révoquer définitivement l’association « ${device.label} » ?`,
				)
			)
				return;
			request = table
				.update(
					declaration ?? (label === undefined ? { revoked: true } : { label }),
				)
				.eq("owner_id", user)
				.eq("id", device.id)
				.eq("revoked", false);
		} else {
			if (!label) return;
			let id: string;
			try {
				const stored = localStorage.getItem(storageKey);
				if (stored !== current) {
					setError(
						"Association modifiée dans un autre onglet. Rechargez la page.",
					);
					return;
				}
				id =
					stored && !devices.some((d) => d.id === stored)
						? stored
						: crypto.randomUUID();
				localStorage.setItem(storageKey, id);
				setCurrent(id);
			} catch {
				setError("Impossible de mémoriser cet ordinateur dans ce navigateur.");
				return;
			}
			request = table.insert({ id, label });
		}
		setBusy(true);
		const { data, error } = await request.select(fields).single();
		setBusy(false);
		if (error) {
			setError(
				"Modification non confirmée. Rechargez la page pour vérifier l’état de l’association.",
			);
			return;
		}
		setEditing(undefined);
		if (data.revoked && pairing?.id === data.id) setPairing(undefined);
		if (device && label === undefined) refreshStats();
		setDevices(
			device
				? devices.map((d) => (d.id === data.id ? data : d))
				: [data, ...devices],
		);
	}
	function nameForm(device?: Device) {
		return (
			<form
				onSubmit={(event) => {
					event.preventDefault();
					void change(
						device,
						String(new FormData(event.currentTarget).get("label")).trim(),
					);
				}}
			>
				<label>
					Nom privé de l’ordinateur
					<input
						name="label"
						required
						minLength={2}
						maxLength={40}
						defaultValue={device?.label}
						placeholder="Ex. PC du bureau"
					/>
				</label>
				<button type="submit" disabled={busy}>
					{device ? "Enregistrer le nom" : "Associer ce navigateur"}
				</button>
				{device && (
					<button
						type="button"
						disabled={busy}
						onClick={() => setEditing(undefined)}
					>
						Annuler
					</button>
				)}
			</form>
		);
	}
	const associated = devices?.some((d) => d.id === current && !d.revoked);
	return (
		<div className="devices">
			<h3>Mes ordinateurs</h3>
			{error && <p role="alert">{error}</p>}
			{devices?.length === 0 && <p>Aucun ordinateur associé.</p>}
			{devices?.map((device) => (
				<div className="device" key={device.id}>
					<div>
						<strong>{device.label}</strong>
						<span>
							Associé le{" "}
							{new Date(device.created_at).toLocaleDateString("fr-FR")}
						</span>
					</div>
					<div>
						{device.windows
							? "Client installé"
							: device.id === current
								? "Ce navigateur"
								: "Navigateur"}
						{device.windows && !device.revoked && (
							<span>
								{device.last_seen
									? `Dernier signal : ${new Date(device.last_seen).toLocaleString("fr-FR")}`
									: "Sans signal"}
							</span>
						)}
					</div>
					{device.revoked ? (
						<span>Association révoquée</span>
					) : editing === device.id ? (
						nameForm(device)
					) : (
						<>
							{device.windows ? (
								<div>
									{device.cpu === null ? "Sans partage" : "Capacités déclarées"}
									<span>Gérer dans le client installé</span>
								</div>
							) : (
								<Declaration
									value={device}
									busy={busy}
									save={(values) => change(device, undefined, values)}
								/>
							)}
							<CountryVisibility
								key={`${device.country}:${device.globe_visible}`}
								value={device}
								busy={busy}
								save={(values) => change(device, undefined, values)}
							/>
							<div className="device-actions">
								<button
									type="button"
									disabled={busy}
									onClick={() => setEditing(device.id)}
								>
									Renommer
								</button>
								<button
									type="button"
									className="revoke"
									disabled={busy}
									onClick={() => change(device)}
								>
									Révoquer
								</button>
							</div>
						</>
					)}
				</div>
			))}
			{devices && !associated && (
				<details>
					<summary>Associer ce navigateur</summary>
					<p>
						Cette association mémorise un identifiant aléatoire dans ce
						navigateur. Un autre navigateur ou l’effacement des données crée une
						identité distincte. Aucune mesure ni autorisation de calcul.
					</p>
					{nameForm()}
				</details>
			)}
			{devices && (
				<details>
					<summary>
						{pairing
							? "Afficher le code privé"
							: "Ajouter un PC Windows ou Linux"}
					</summary>
					<p>
						<a href="#windows">Télécharger le client x64</a>. Évitez de déclarer
						aussi le même ordinateur par navigateur : les capacités seraient
						comptées deux fois.
					</p>
					{pairing ? (
						<>
							<label>
								Code privé à usage unique · valable 10 minutes
								<input
									readOnly
									autoComplete="off"
									value={pairing.code}
									onFocus={(e) => e.target.select()}
								/>
							</label>
							<p>
								Copiez ce code dans le client de ce PC uniquement, puis activez
								le partage. Ne transmettez ce code à personne. Si le code
								expire, révoquez l’association inutilisée.
							</p>
							<button type="button" onClick={() => setPairing(undefined)}>
								Masquer définitivement le code
							</button>
						</>
					) : (
						<form
							onSubmit={(e) => {
								e.preventDefault();
								void registerWindows(
									String(new FormData(e.currentTarget).get("windows")).trim(),
								);
							}}
						>
							<label>
								Nom privé du PC
								<input name="windows" required minLength={2} maxLength={40} />
							</label>
							<button type="submit" disabled={busy}>
								Créer un code d’association
							</button>
						</form>
					)}
				</details>
			)}
		</div>
	);
}

type EmailMode = "login" | "signup" | "reset" | "update";
const emailLabels = {
	login: "Se connecter",
	signup: "Créer un compte",
	reset: "Recevoir un lien de réinitialisation",
	update: "Enregistrer le nouveau mot de passe",
};
const redirectTo = location.origin + location.pathname;

function showPage() {
	const sections = document.querySelectorAll<HTMLElement>("main > section");
	const current =
		Array.from(sections).find(
			(section) => `#${section.id}` === location.hash,
		) ?? document.getElementById("accueil");
	if (!current) return;
	for (const section of sections) section.hidden = section !== current;
	for (const link of document.querySelectorAll<HTMLAnchorElement>("nav a")) {
		if (link.hash === `#${current.id}`)
			link.setAttribute("aria-current", "page");
		else link.removeAttribute("aria-current");
	}
	document.title = `${current.querySelector("h1,h2")?.textContent} · World Computing Network`;
	current.tabIndex = -1;
	current.focus({ preventScroll: true });
	window.scrollTo(0, 0);
}
showPage();
window.addEventListener("hashchange", showPage);

function Account({ db }: { db: DatabaseClient }) {
	const [user, setUser] = useState<string>();
	const [mode, setMode] = useState<EmailMode>("login");
	const [notice, setNotice] = useState("");
	const [profile, setProfile] = useState<Profile | null>();
	const [enabled, setEnabled] = useState<string[]>();
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const [saved, setSaved] = useState(false);
	const [suspended, setSuspended] = useState(false);
	const [adminPage, setAdminPage] = useState(location.hash === "#admin");
	const isAdmin =
		user && profile?.role === "admin" && !suspended && mode !== "update";
	const adminRoot = document.getElementById("admin-content");

	useEffect(() => {
		const change = () => setAdminPage(location.hash === "#admin");
		window.addEventListener("hashchange", change);
		return () => window.removeEventListener("hashchange", change);
	}, []);
	useEffect(() => {
		const link = document.querySelector<HTMLAnchorElement>(
			'nav a[href="#admin"]',
		);
		if (link) link.hidden = !isAdmin;
	}, [isAdmin]);

	useEffect(() => {
		const query = new URLSearchParams(location.search);
		const code = query.get("code");
		const flowId = query.get("sb_flow_id");
		const denied =
			query.has("error") ||
			new URLSearchParams(location.hash.slice(1)).has("error");
		if (code || denied) {
			history.replaceState(null, "", `${location.pathname}#compte`);
			showPage();
			setAdminPage(false);
		}
		async function setup() {
			if (code && !denied) {
				const result = await db.auth.exchangeCodeForSession(
					code,
					flowId ? { flowId } : undefined,
				);
				if (result.error)
					setError(
						"Lien expiré ou invalide. Réessayez dans le navigateur utilisé pour la demande.",
					);
			}
			if (denied) setError("Connexion annulée ou refusée.");
			const { data, error } = await db.auth.getSession();
			if (error) setError("Session indisponible. Reconnectez-vous.");
			setUser(data.session?.user.id);
		}
		let previousUser: string | undefined;
		const {
			data: { subscription },
		} = db.auth.onAuthStateChange((event, session) => {
			if (session?.user.id !== previousUser) setProfile(undefined);
			setUser(session?.user.id);
			if (event === "PASSWORD_RECOVERY") setMode("update");
			if (
				event === "SIGNED_OUT" ||
				(event === "SIGNED_IN" && session?.user.id !== previousUser)
			) {
				setMode("login");
				setNotice("");
			}
			previousUser = session?.user.id;
		});
		void setup();
		return () => subscription.unsubscribe();
	}, [db]);

	useEffect(() => {
		let active = true;
		setProfile(undefined);
		setSuspended(false);
		setSaved(false);
		async function load() {
			if (user) {
				const [access, { data, error }] = await Promise.all([
					db.rpc("portal_suspended"),
					db
						.from("profiles")
						.select("nickname,role")
						.eq("id", user)
						.maybeSingle(),
				]);
				if (!active) return;
				if (access.data) setSuspended(true);
				else if (access.error?.code === "PGRST202" && !error) {
					setNotice("Serveur 2.5.0 : administration non déployée.");
					setProfile(data);
				} else if (access.error || error)
					setError("Lecture du profil impossible. Rechargez la page.");
				else setProfile(data);
				return;
			}
			try {
				const response = await fetch(`${url}/auth/v1/settings`, {
					headers: { apikey: key },
					signal: AbortSignal.timeout(10000),
				});
				if (!response.ok) throw new Error(`HTTP ${response.status}`);
				const { external } = await response.json();
				if (active)
					setEnabled(
						["email", ...providers].filter(
							(provider) => external[provider] === true,
						),
					);
			} catch (reason) {
				if (active)
					setError(
						`Service de connexion indisponible : ${reason instanceof Error ? reason.message : "réseau inaccessible"}`,
					);
			}
		}
		void load();
		return () => {
			active = false;
		};
	}, [db, user]);

	function switchMode(next: EmailMode) {
		setMode(next);
		setError("");
		setNotice("");
	}

	async function submitEmail(form: HTMLFormElement) {
		const values = new FormData(form);
		const email = String(values.get("email") ?? "").trim();
		const password = String(values.get("password") ?? "");
		setError("");
		setNotice("");
		if (
			(mode === "update" || mode === "signup") &&
			password !== values.get("confirm")
		) {
			setError("Les mots de passe ne correspondent pas.");
			return;
		}
		setBusy(true);
		try {
			const { error } =
				mode === "login"
					? await db.auth.signInWithPassword({ email, password })
					: mode === "signup"
						? await db.auth.signUp({
								email,
								password,
								options: { emailRedirectTo: redirectTo },
							})
						: mode === "reset"
							? await db.auth.resetPasswordForEmail(email, { redirectTo })
							: await db.auth.updateUser({ password });
			if (error) {
				if (error.status === 429)
					setError("Trop de demandes. Patientez avant de réessayer.");
				else if (error.code === "email_not_confirmed")
					setError("Confirmez d’abord votre adresse depuis votre boîte mail.");
				else if (mode === "login")
					setError(
						"Connexion impossible. Vérifiez vos identifiants ou réessayez plus tard.",
					);
				else if (mode === "update")
					setError(
						"Modification refusée. Choisissez un autre mot de passe ou demandez un nouveau lien.",
					);
				else
					setError(
						"Demande refusée. Vérifiez votre saisie ou réessayez plus tard.",
					);
				return;
			}
			form.reset();
			if (mode === "update") {
				setMode("login");
				setNotice("Mot de passe modifié.");
			}
			if (mode === "signup" || mode === "reset") {
				setMode("login");
				setNotice(
					mode === "signup"
						? "Si l’inscription est possible, ouvrez le lien de confirmation dans ce navigateur."
						: "Si un compte correspond, ouvrez le lien de réinitialisation dans ce navigateur.",
				);
			}
		} finally {
			setBusy(false);
		}
	}

	async function login(provider: (typeof providers)[number]) {
		setBusy(true);
		setError("");
		const { error } = await db.auth.signInWithOAuth({
			provider,
			options: { redirectTo },
		});
		if (error) {
			setError("Connexion impossible. Réessayez depuis ce navigateur.");
			setBusy(false);
		}
	}
	async function save(nickname: string) {
		if (!user || profile === undefined) return;
		setError("");
		setSaved(false);
		if (Array.from(nickname).length < 2) {
			setError("Choisissez au moins deux caractères.");
			return;
		}
		setBusy(true);
		const profiles = db.from("profiles");
		const write = profile
			? profiles.update({ nickname }).eq("id", user)
			: profiles.insert({ nickname });
		const { data, error } = await write.select("nickname,role").single();
		setBusy(false);
		if (error)
			setError(
				"Profil non enregistré. Vérifiez le pseudonyme et rechargez la page.",
			);
		else {
			setProfile(data);
			setSaved(true);
		}
	}
	async function logout() {
		setBusy(true);
		setError("");
		const { error } = await db.auth.signOut({ scope: "local" });
		if (error) setError("Déconnexion impossible. Réessayez.");
		setBusy(false);
	}
	return (
		<>
			{adminPage &&
				adminRoot &&
				createPortal(
					isAdmin ? (
						<NetworkAdmin key={user} db={db} userId={user} />
					) : (
						<p>
							Accès réservé aux administrateurs.{" "}
							<a href="#compte">Mon compte →</a>
						</p>
					),
					adminRoot,
				)}
			{suspended && (
				<p role="alert">
					Accès membre suspendu. Vos appareils ont été révoqués. Contactez un
					administrateur.
				</p>
			)}
			{error && <p role="alert">{error}</p>}
			{notice && <p role="status">{notice}</p>}
			{((mode === "update" && user) ||
				(!user && enabled?.includes("email"))) && (
				<>
					<h3>
						{mode === "reset" ? "Mot de passe oublié" : emailLabels[mode]}
					</h3>
					<form
						key={mode}
						method="post"
						onSubmit={(event) => {
							event.preventDefault();
							void submitEmail(event.currentTarget);
						}}
					>
						{mode !== "update" && (
							<label>
								Adresse e-mail
								<input
									type="email"
									name="email"
									autoComplete="email"
									required
								/>
							</label>
						)}
						{mode !== "reset" && (
							<label>
								{mode === "login"
									? "Mot de passe"
									: "Mot de passe (12 caractères minimum)"}
								<input
									type="password"
									name="password"
									required
									minLength={mode === "login" ? 1 : 12}
									autoComplete={
										mode === "login" ? "current-password" : "new-password"
									}
								/>
							</label>
						)}
						{(mode === "signup" || mode === "update") && (
							<label>
								Confirmer le mot de passe
								<input
									type="password"
									name="confirm"
									required
									autoComplete="new-password"
								/>
							</label>
						)}
						<button type="submit" disabled={busy}>
							{emailLabels[mode]}
						</button>
					</form>
					{mode === "login" ? (
						<>
							<button
								type="button"
								disabled={busy}
								onClick={() => switchMode("signup")}
							>
								Créer un compte
							</button>
							<button
								type="button"
								disabled={busy}
								onClick={() => switchMode("reset")}
							>
								Mot de passe oublié ?
							</button>
						</>
					) : (
						<button
							type="button"
							disabled={busy}
							onClick={() =>
								mode === "update" ? logout() : switchMode("login")
							}
						>
							Annuler
						</button>
					)}
				</>
			)}
			{user && mode !== "update" && (
				<>
					<div className="profile-row">
						<h3>{profile ? roles[profile.role] : "Mon compte"}</h3>
						{profile !== undefined && (
							<form
								key={user}
								onSubmit={(event) => {
									event.preventDefault();
									void save(
										String(
											new FormData(event.currentTarget).get("nickname"),
										).trim(),
									);
								}}
							>
								<label>
									Pseudonyme privé
									<input
										name="nickname"
										required
										minLength={2}
										maxLength={40}
										defaultValue={profile?.nickname}
										onChange={() => setSaved(false)}
									/>
								</label>
								<button type="submit" disabled={busy}>
									Enregistrer
								</button>
								{saved && <p role="status">Profil enregistré.</p>}
							</form>
						)}
						<button type="button" disabled={busy} onClick={logout}>
							Se déconnecter
						</button>
					</div>
					{profile && <Devices key={user} user={user} db={db} />}
				</>
			)}
			{!user &&
				mode === "login" &&
				providers
					.filter((provider) => enabled?.includes(provider))
					.map((provider) => (
						<button
							type="button"
							key={provider}
							disabled={busy}
							onClick={() => login(provider)}
						>
							Continuer avec {provider === "google" ? "Google" : "GitHub"}
						</button>
					))}
			{!user && enabled?.length === 0 && (
				<p role="status">Connexion temporairement indisponible.</p>
			)}
		</>
	);
}

const container = document.getElementById("account");
const metrics = document.getElementById("metrics");
const globe = document.getElementById("home-globe");
if (globe)
	createRoot(globe).render(
		client ? (
			<HomeGlobe db={client} />
		) : (
			<p role="alert">Configuration du globe indisponible.</p>
		),
	);
if (metrics)
	createRoot(metrics).render(
		client ? (
			<Observatory db={client} />
		) : (
			<p role="alert">
				Configuration de World Computing Network Server manquante.
			</p>
		),
	);
if (container)
	createRoot(container).render(
		client ? (
			<Account db={client} />
		) : (
			<p role="alert">
				Configuration de World Computing Network Server manquante : clé publique
				requise.
			</p>
		),
	);
