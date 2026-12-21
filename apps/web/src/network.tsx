import { createClient } from "@supabase/supabase-js";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

const url = "https://xcskxczqvbpkureanrmc.supabase.co";
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
const providers = ["google", "github"] as const;
const roles = {
	member: "Membre",
	contributor: "Contributeur",
	moderator: "Modérateur",
	admin: "Administrateur",
};
type Profile = { nickname: string; role: keyof typeof roles };
type Device = {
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
							Update: { label?: string; revoked?: true };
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
					Functions: Record<never, never>;
				};
			}>(url, key, { auth: { flowType: "pkce", detectSessionInUrl: false } })
		: null;

type DatabaseClient = NonNullable<typeof client>;

function Devices({ db, user }: { db: DatabaseClient; user: string }) {
	const storageKey = `wcn:browser:${user}`;
	const [current, setCurrent] = useState<string | null>(null);
	const [devices, setDevices] = useState<Device[]>();
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const [editing, setEditing] = useState<string>();
	const fields = "id,label,revoked,created_at";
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

	async function change(device?: Device, label?: string) {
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
				!window.confirm(
					`Révoquer définitivement l’association « ${device.label} » ?`,
				)
			)
				return;
			request = table
				.update(label === undefined ? { revoked: true } : { label })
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
			<p>
				Cette association mémorise un identifiant aléatoire dans ce navigateur.
				Un autre navigateur ou l’effacement des données crée une identité
				distincte. Aucune mesure ni autorisation de calcul.
			</p>
			{error && <p role="alert">{error}</p>}
			{devices && !associated && nameForm()}
			{devices?.map((device) => (
				<div className="device" key={device.id}>
					<strong>{device.label}</strong>
					<p>
						{new Date(device.created_at).toLocaleDateString("fr-FR")} ·{" "}
						{device.revoked
							? "Association révoquée"
							: device.id === current
								? "Ce navigateur"
								: "Associé"}
					</p>
					{!device.revoked &&
						(editing === device.id ? (
							nameForm(device)
						) : (
							<>
								<button
									type="button"
									disabled={busy}
									onClick={() => setEditing(device.id)}
								>
									Renommer
								</button>
								<button
									type="button"
									disabled={busy}
									onClick={() => change(device)}
								>
									Révoquer
								</button>
							</>
						))}
				</div>
			))}
		</div>
	);
}

function Account({ db }: { db: DatabaseClient }) {
	const [user, setUser] = useState<string>();
	const [profile, setProfile] = useState<Profile | null>();
	const [enabled, setEnabled] = useState<string[]>();
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const [saved, setSaved] = useState(false);

	useEffect(() => {
		const query = new URLSearchParams(location.search);
		const code = query.get("code");
		const denied =
			query.has("error") ||
			new URLSearchParams(location.hash.slice(1)).has("error");
		if (code || denied)
			history.replaceState(null, "", `${location.pathname}#compte`);
		async function setup() {
			if (code && !denied) {
				const result = await db.auth.exchangeCodeForSession(code);
				if (result.error)
					setError("Connexion expirée ou interrompue. Veuillez réessayer.");
			}
			if (denied) setError("Connexion annulée ou refusée.");
			const { data, error } = await db.auth.getSession();
			if (error) setError("Session indisponible. Reconnectez-vous.");
			setUser(data.session?.user.id);
		}
		const {
			data: { subscription },
		} = db.auth.onAuthStateChange((_, session) => setUser(session?.user.id));
		void setup();
		return () => subscription.unsubscribe();
	}, [db]);

	useEffect(() => {
		let active = true;
		setProfile(undefined);
		setSaved(false);
		async function load() {
			if (user) {
				const { data, error } = await db
					.from("profiles")
					.select("nickname,role")
					.eq("id", user)
					.maybeSingle();
				if (!active) return;
				if (error) setError("Lecture du profil impossible. Rechargez la page.");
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
						providers.filter((provider) => external[provider] === true),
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

	async function login(provider: (typeof providers)[number]) {
		setBusy(true);
		setError("");
		const { error } = await db.auth.signInWithOAuth({
			provider,
			options: { redirectTo: location.origin + location.pathname },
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
			{error && <p role="alert">{error}</p>}
			{user ? (
				<>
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
					{profile && <Devices key={user} user={user} db={db} />}
					<button type="button" disabled={busy} onClick={logout}>
						Se déconnecter
					</button>
				</>
			) : (
				<>
					<h3>Connexion</h3>
					{providers.map((provider) => (
						<button
							type="button"
							key={provider}
							disabled={busy || !enabled?.includes(provider)}
							onClick={() => login(provider)}
						>
							Continuer avec {provider === "google" ? "Google" : "GitHub"}
						</button>
					))}
					{enabled?.length === 0 && (
						<p role="status">
							Ouverture des inscriptions à venir. Google et GitHub ne sont pas
							encore activés.
						</p>
					)}
				</>
			)}
		</>
	);
}

const container = document.getElementById("account");
if (container)
	createRoot(container).render(
		client ? (
			<Account db={client} />
		) : (
			<p role="alert">
				Configuration Supabase manquante : clé publique requise.
			</p>
		),
	);
