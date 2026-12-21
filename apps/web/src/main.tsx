import {
	QueryClient,
	QueryClientProvider,
	useQuery,
} from "@tanstack/react-query";
import i18n from "i18next";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { initReactI18next, useTranslation } from "react-i18next";
import { type Machine, stats } from "./stats.ts";
import { Monitoring, supervisionFr } from "./Monitoring.tsx";
import "./style.css";

void i18n.use(initReactI18next).init({
	lng: "fr",
	fallbackLng: "fr",
	resources: {
		fr: {
			translation: {
				...supervisionFr,
				network: "Réseau privé",
				inference: "IA privée · 1.0.0 pilote",
				dual: "Mode expérimental : icône OCN → IA privée · essayer deux GPU Vulkan. Les couches restent sur ce PC. Un redémarrage normal rétablit la sélection automatique.",
				manager:
					"Icône OCN → Gestionnaire de modèles IA : vérifier, télécharger ou choisir le modèle au prochain démarrage. Les autres PC restent en consultation uniquement.",
				rates: "Débits locaux sur 24 h · moyennes par modèle et périphérique",
				ratesHelp:
					"Les questions et leurs longueurs varient. Ces mesures ne sont pas un test à charge identique.",
				noRates: "Aucune génération locale mesurée.",
				samples: "mesure(s)",
				catalog: "Catalogue GGUF · modèles actifs et déclarés",
				replicas: "déclarations en ligne",
				unloaded: "Non chargé sur ce PC · consultation uniquement",
				batch: "Lot indépendant · 2 à 4 questions, une par ligne",
				batchHelp:
					"Sans contexte. Traitement en série sur ce PC ou en parallèle selon les répliques libres. Les résultats restent dans l’ordre des questions.",
				chatMemory:
					"Conversation en mémoire dans cet onglet. Sur ce PC, jusqu’à 4 échanges locaux récents selon la place disponible. Aucun historique envoyé aux agents.",
				clear: "Effacer les échanges",
				batchInvalid:
					"Saisissez 2 à 4 questions non vides de 1 024 caractères maximum chacune.",
				batchSend: "Traiter le lot sur ce PC",
				you: "Vous",
				privateLocal: "Privé · ce PC uniquement",
				privateTrusted: "Privé · agents approuvés en mTLS 1.3",
				publicClosed:
					"Public · indisponible. Aucune requête ne sera envoyée au réseau public.",
				distribute:
					"Pour cet envoi uniquement, autoriser chaque question saisie à partir vers un agent approuvé et, en cas d’échec, un seul autre. Ces PC peuvent lire les questions. Évitez toute donnée sensible.",
				agents: "Agents de calcul libres",
				zone: "Zone obligatoire pour cette requête et sa réattribution",
				allZones: "Sans filtre géographique",
				agent: "Réponse de",
				reassigned: "Réattribution effectuée",
				remoteFailure:
					"Aucune réponse complète des agents. Vérifiez leur disponibilité.",
				remoteSend: "Envoyer aux agents approuvés",
				remotePending: "Génération sur le réseau privé…",
				local: "Local",
				agentError: "Liste des agents indisponible. Mode local uniquement.",
				prompt: "Votre question",
				send: "Générer sur ce PC",
				pending: "Génération en cours…",
				disclaimer:
					"Pour les documents confidentiels, restez sur ce PC. Un agent distant peut lire la question même si le transport est chiffré. Vérifiez les réponses du modèle.",
				failed: "Le moteur local ne répond pas. Vérifiez son démarrage.",
				busy: "Une génération est déjà en cours. Réessayez plus tard.",
				shorten: "Demande refusée. Essayez une question plus courte.",
				truncated: "Réponse limitée au nombre maximal de jetons.",
				tokens: "jetons",
				speed: "jetons/s",
				title: "Vue d’ensemble",
				login: "Accéder au registre",
				desktopError:
					"Connexion automatique impossible ou expirée. Rouvrez le tableau de bord depuis l’icône OCN ou avec O en mode console.",
				key: "Jeton opérateur",
				logout: "Déconnexion",
				denied: "Jeton refusé. Déconnectez-vous pour réessayer.",
				error: "Registre indisponible.",
				loading: "Connexion au registre…",
				connected: "Nœuds en ligne",
				gpu: "Nœuds avec GPU en ligne",
				memory: "VRAM libre déclarée",
				nodes: "Machines inscrites",
				empty: "Aucune machine inscrite. Démarrez un agent approuvé.",
				online: "En ligne",
				offline: "Hors ligne",
				waiting: "Aucun signal reçu",
				last: "Dernier signal",
				cpu: "Aucun GPU déclaré",
				cores: "cœurs",
				ram: "RAM disponible",
				disk: "Disque libre",
				delay: "Connexion TLS",
				unit: "Mio",
				refresh: "Dernières mesures des sondes · actualisation toutes les 5 s",
			},
		},
	},
});

type Answer = {
	agent?: string;
	attempts?: number;
	text: string;
	tokens: number;
	latency_ms: number;
	tokens_per_second: number | null;
	truncated: boolean;
};

type Exchange = {
	id: string;
	question: string;
	answer?: Answer;
	failure?: string;
	contextual: boolean;
};
type ModelRate = {
	digest: string;
	device: string;
	samples: number;
	speed: number;
};
type Model = {
	label: string;
	digest: string;
	size: number | null;
	device: string | null;
	replicas: number;
	ready: boolean;
};

function LocalInference({ token, nodes }: { token: string; nodes: Machine[] }) {
	const { t, i18n } = useTranslation();
	const [turns, setTurns] = useState<Exchange[]>([]);
	const transcript = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (turns.length && transcript.current)
			transcript.current.scrollTop = transcript.current.scrollHeight;
	}, [turns]);
	const [batch, setBatch] = useState(false);
	const [draft, setDraft] = useState("");
	const [pending, setPending] = useState(false);
	const [error, setError] = useState("");
	const [share, setShare] = useState(false);
	const [zone, setZone] = useState("");
	const zones = [
		...new Set(
			nodes.flatMap((n) =>
				n.online && n.telemetry?.zone ? [n.telemetry.zone] : [],
			),
		),
	];
	const [remotePending, setRemotePending] = useState(false);
	const headers = { Authorization: `Bearer ${token}` };
	const agents = useQuery({
		queryKey: ["agents"],
		queryFn: async ({ signal }): Promise<string[]> => {
			const response = await fetch("/api/v1/inference/agents", {
				headers,
				signal,
			});
			if (!response.ok) throw new Error("agents");
			return response.json();
		},
		retry: false,
		refetchInterval: 5000,
	});
	const models = useQuery({
		queryKey: ["models"],
		queryFn: async ({ signal }): Promise<string[]> => {
			const response = await fetch("/api/v1/models", { headers, signal });
			if (!response.ok) throw new Error("models");
			return response.json();
		},
		retry: false,
	});
	const catalog = useQuery({
		queryKey: ["catalog"],
		queryFn: async ({ signal }): Promise<Model[]> => {
			const response = await fetch("/api/v1/models/catalog", {
				headers,
				signal,
			});
			if (!response.ok) throw new Error("catalog");
			return response.json();
		},
		retry: false,
		refetchInterval: 10000,
	});
	const rates = useQuery({
		queryKey: ["model-rates"],
		queryFn: async ({ signal }): Promise<ModelRate[]> => {
			const response = await fetch("/api/v1/models/rates", { headers, signal });
			if (!response.ok) throw new Error("model-rates");
			return response.json();
		},
		retry: false,
		refetchInterval: 10000,
	});
	if (models.isError) return <p role="alert">{t("failed")}</p>;
	if (!models.data?.length) return null;
	return (
		<form
			className="mt-6 grid gap-3"
			onSubmit={async (event) => {
				event.preventDefault();
				if (pending) return;
				const questions = batch
					? draft
							.trim()
							.split(/\r?\n/)
							.map((q) => q.trim())
					: [draft.trim()];
				if (
					(batch && (questions.length < 2 || questions.length > 4)) ||
					questions.some((q) => !q || q.length > 1024)
				) {
					setError(batch ? "batchInvalid" : "shorten");
					return;
				}
				setError("");
				const remote = share;
				setZone("");
				setShare(false);
				setRemotePending(remote);
				setPending(true);
				const history = turns
					.flatMap((turn) =>
						turn.contextual && turn.answer
							? [{ question: turn.question, reply: turn.answer.text }]
							: [],
					)
					.slice(-4);
				const results: Exchange[] = questions.map((question) => ({
					question,
					id: crypto.randomUUID(),
					contextual: !batch && !remote,
				}));
				const run = async (item: Exchange) => {
					try {
						const response = await fetch(
							remote ? "/api/v1/inference/distributed" : "/api/v1/inference",
							{
								method: "POST",
								headers: { ...headers, "Content-Type": "application/json" },
								body: JSON.stringify({
									prompt: item.question,
									...(item.contextual ? { history } : {}),
									...(remote ? { scope: "trusted" } : {}),
									...(remote && zone ? { zone } : {}),
								}),
								signal: AbortSignal.timeout(remote ? 200000 : 95000),
							},
						);
						if (response.ok) item.answer = await response.json();
						else
							item.failure =
								response.status === 429
									? "busy"
									: response.status === 422
										? "shorten"
										: response.status === 401
											? "denied"
											: remote
												? "remoteFailure"
												: "failed";
					} catch (error) {
						if (
							!(
								error instanceof TypeError ||
								error instanceof DOMException ||
								error instanceof SyntaxError
							)
						)
							throw error;
						item.failure = remote ? "remoteFailure" : "failed";
					}
				};
				try {
					const width =
						remote && !zone ? Math.max(1, agents.data?.length ?? 0) : 1;
					for (let i = 0; i < results.length; i += width) {
						await Promise.all(results.slice(i, i + width).map(run));
					}
					setTurns((previous) => [...previous, ...results].slice(-20));
					if (results.every((item) => item.answer)) setDraft("");
				} finally {
					setPending(false);
					setRemotePending(false);
				}
			}}
		>
			<h2 className="text-xl font-bold">
				{t("inference")} · {models.data[0]}
			</h2>
			<details>
				<summary>{t("catalog")}</summary>
				<p className="my-2 text-sm">{t("manager")}</p>
				<p className="my-2 text-sm">{t("dual")}</p>
				{catalog.isError && <p role="alert">{t("error")}</p>}
				{catalog.data?.map((model) => (
					<div className="my-2 break-all text-sm" key={model.digest}>
						<strong>{model.label}</strong> ·{" "}
						{model.ready && model.size != null
							? `${model.device} · ${(model.size / 2 ** 30).toLocaleString(i18n.language, { maximumFractionDigits: 2 })} Gio`
							: t("unloaded")}{" "}
						· {model.replicas} {t("replicas")}
						<p>SHA-256 · {model.digest}</p>
					</div>
				))}
				<h3 className="mt-4 font-semibold">{t("rates")}</h3>
				{rates.isError && <p role="alert">{t("error")}</p>}
				{rates.data?.length === 0 && <p>{t("noRates")}</p>}
				{rates.data?.map((rate) => (
					<p
						key={`${rate.digest}:${rate.device}`}
						className="my-2 break-words text-sm"
					>
						{catalog.data?.find((m) => m.digest === rate.digest)?.label ??
							"GGUF"}{" "}
						· <code title={rate.digest}>{rate.digest.slice(0, 12)}</code> ·{" "}
						{rate.device} ·{" "}
						<strong>
							{rate.speed.toLocaleString(i18n.language, {
								maximumFractionDigits: 1,
							})}{" "}
							{t("speed")}
						</strong>{" "}
						· {rate.samples} {t("samples")}
					</p>
				))}
				<p className="text-sm text-slate-400">{t("ratesHelp")}</p>
			</details>
			<strong aria-live="polite">
				{t(
					(pending ? remotePending : share) ? "privateTrusted" : "privateLocal",
				)}
			</strong>
			<p className="text-sm text-slate-400">{t("publicClosed")}</p>
			<p className="text-sm text-slate-300">{t("disclaimer")}</p>
			<label className="flex items-center gap-2">
				<input
					type="checkbox"
					disabled={pending}
					checked={batch}
					onChange={(event) => {
						setBatch(event.target.checked);
						setShare(false);
						setError("");
					}}
				/>
				{t("batch")}
			</label>
			<p className="text-sm">{t(batch ? "batchHelp" : "chatMemory")}</p>
			<label htmlFor="prompt">{t("prompt")}</label>
			<textarea
				className="rounded-lg border border-slate-500 p-3"
				name="prompt"
				id="prompt"
				rows={3}
				maxLength={batch ? 4099 : 1024}
				value={draft}
				autoComplete="off"
				spellCheck={false}
				required
				disabled={pending}
				onChange={(event) => {
					setDraft(event.target.value);
					setShare(false);
				}}
			/>
			{agents.isError && <p role="alert">{t("agentError")}</p>}
			{!pending && (share || (!agents.isError && !!agents.data?.length)) && (
				<div className="grid gap-2 text-sm">
					<p>
						{t("agents")} : {agents.data?.join(", ") || "0"}
					</p>
					<label className="grid gap-1">
						{t("zone")}
						<select
							className="rounded bg-slate-800 p-2"
							value={zone}
							onChange={(e) => {
								setZone(e.target.value);
								setShare(false);
							}}
						>
							<option value="">{t("allZones")}</option>
							{[...new Set([...zones, ...(zone ? [zone] : [])])].map((z) => (
								<option key={z} value={z}>
									{z}
								</option>
							))}
						</select>
					</label>
					<label className="flex items-start gap-2 text-amber-200">
						<input
							type="checkbox"
							checked={share}
							onChange={(event) => setShare(event.target.checked)}
						/>
						{t("distribute")}
					</label>
				</div>
			)}
			<button
				className="justify-self-start disabled:opacity-60"
				type="submit"
				disabled={
					pending || (share && (agents.isError || !agents.data?.length))
				}
			>
				{t(
					pending
						? remotePending
							? "remotePending"
							: "pending"
						: share
							? "remoteSend"
							: batch
								? "batchSend"
								: "send",
				)}
			</button>
			{error && <p role="alert">{t(error)}</p>}
			{(turns.length > 0 || draft) && (
				<button
					type="button"
					disabled={pending}
					className="justify-self-start"
					onClick={() => {
						setTurns([]);
						setDraft("");
						setShare(false);
						setZone("");
						setError("");
					}}
				>
					{t("clear")}
				</button>
			)}
			<div
				ref={transcript}
				aria-live="polite"
				className="grid max-h-96 gap-3 overflow-auto"
			>
				{turns.map(({ id, question, answer, failure }) => (
					<div
						key={id}
						className="grid min-w-0 gap-2 rounded-lg border border-slate-500 p-3"
					>
						<strong className="whitespace-pre-wrap break-words">
							{t("you")} · {question}
						</strong>
						{failure && <p role="alert">{t(failure)}</p>}
						{answer && (
							<>
								<p className="whitespace-pre-wrap break-words">{answer.text}</p>
								{answer.truncated && <p>{t("truncated")}</p>}
								<p className="text-sm text-teal-300">
									{answer.agent
										? `${t("agent")} ${answer.agent}${answer.attempts === 2 ? ` · ${t("reassigned")}` : ""}`
										: t("local")}{" "}
									· {answer.tokens} {t("tokens")} · {answer.latency_ms} ms
									{answer.tokens_per_second !== null &&
										` · ${answer.tokens_per_second.toLocaleString(i18n.language, { maximumFractionDigits: 1 })} ${t("speed")}`}
								</p>
							</>
						)}
					</div>
				))}
			</div>
		</form>
	);
}

function Dashboard({ token }: { token: string }) {
	const { t, i18n } = useTranslation();
	const query = useQuery({
		queryKey: ["nodes"],
		queryFn: async ({ signal }): Promise<Machine[]> => {
			const response = await fetch("/api/v1/nodes", {
				signal,
				headers: { Authorization: `Bearer ${token}` },
			});
			if (!response.ok)
				throw new Error(response.status === 401 ? "denied" : "error");
			return response.json();
		},
		retry: false,
		refetchInterval: 5000,
	});
	if (query.isError)
		return (
			<p role="alert">
				{t(query.error.message === "denied" ? "denied" : "error")}
			</p>
		);
	if (query.isPending) return <p role="status">{t("loading")}</p>;
	const nodes = query.data;
	const { connected, gpu, free } = stats(nodes);
	return (
		<>
			<section className="grid gap-4 sm:grid-cols-3">
				{[
					[t("connected"), `${connected} / ${nodes.length}`],
					[t("gpu"), gpu],
					[t("memory"), `${free.toLocaleString(i18n.language)} ${t("unit")}`],
				].map(([label, value]) => (
					<article key={label}>
						<p className="text-slate-300">{label}</p>
						<strong className="mt-3 block text-3xl tabular-nums">
							{value}
						</strong>
					</article>
				))}
			</section>
			<Monitoring token={token} nodes={nodes} />
			<LocalInference token={token} nodes={nodes} />
			<h2 className="mt-10 text-xl font-bold">{t("nodes")}</h2>
			<p className="mb-4 text-sm text-slate-400">{t("refresh")}</p>
			{!nodes.length && <article>{t("empty")}</article>}
			{nodes.map((n) => (
				<article
					key={n.id}
					className="mb-3 grid items-center gap-3 sm:grid-cols-3"
				>
					<div>
						<h3 className="break-all font-semibold">{n.name}</h3>
						<span className={n.online ? "text-teal-300" : "text-slate-400"}>
							{t(n.online ? "online" : "offline")}
						</span>
					</div>
					<div className="break-words">
						{n.gpu ?? t("cpu")}
						{n.gpu && n.online && (
							<p>
								{n.vram_free_mib} / {n.vram_total_mib} {t("unit")} ·{" "}
								{t("memory")}
							</p>
						)}
					</div>
					<p className="text-sm text-slate-300">
						{n.last_seen
							? `${t("last")} : ${new Date(n.last_seen).toLocaleString(i18n.language)}`
							: t("waiting")}
					</p>
					{n.online && n.telemetry && (
						<div className="border-t border-slate-700 pt-3 text-sm text-slate-300 sm:col-span-3">
							<p>
								{n.telemetry.cpu} · {n.telemetry.cores} {t("cores")} · CPU{" "}
								{n.telemetry.cpu_percent.toLocaleString(i18n.language)} %
							</p>
							<p>
								{t("ram")} : {n.telemetry.available_mib} / {n.telemetry.ram_mib}{" "}
								{t("unit")} · {t("disk")} : {n.telemetry.disk_free_mib}{" "}
								{t("unit")}
							</p>
							<p>
								{t("delay")} : {n.telemetry.latency_ms} ms
								{n.telemetry.gpu_percent !== null &&
									` · GPU ${n.telemetry.gpu_percent} %`}
								{n.telemetry.temperature_c !== null &&
									` · ${n.telemetry.temperature_c} °C`}
								{n.telemetry.power_w != null &&
									` · ${n.telemetry.power_w.toLocaleString(i18n.language)} W`}
							</p>
						</div>
					)}
				</article>
			))}
		</>
	);
}

function App({
	initialToken,
	loginError,
}: {
	initialToken: string;
	loginError: boolean;
}) {
	const { t } = useTranslation();
	const [token, setToken] = useState(initialToken);
	const [client] = useState(() => new QueryClient());
	return (
		<main className="mx-auto max-w-5xl px-5 py-10">
			<header className="flex flex-wrap items-center justify-between gap-4">
				<p className="font-bold tracking-wide text-teal-300">
					OpenCompute Network · {t("network")}
				</p>
				{token && (
					<button
						type="button"
						onClick={() => {
							client.clear();
							setToken("");
						}}
					>
						{t("logout")}
					</button>
				)}
			</header>
			<h1 className="my-8 text-4xl font-bold tracking-tight">{t("title")}</h1>
			{token ? (
				<QueryClientProvider client={client}>
					<Dashboard token={token} />
				</QueryClientProvider>
			) : (
				<form
					className="grid max-w-md gap-4"
					onSubmit={(e) => {
						e.preventDefault();
						setToken(String(new FormData(e.currentTarget).get("token")).trim());
					}}
				>
					{loginError && <p role="alert">{t("desktopError")}</p>}
					<label htmlFor="token">{t("key")}</label>
					<input
						className="rounded-lg border border-slate-500 p-3"
						type="password"
						autoComplete="off"
						name="token"
						id="token"
						required
					/>
					<button type="submit">{t("login")}</button>
				</form>
			)}
			<footer className="mt-12 text-sm text-slate-300">
				<a
					className="underline"
					href="https://github.com/OpenSource4Manufacturing/world-computing"
				>
					Code source · AGPL-3.0
				</a>
			</footer>
		</main>
	);
}

async function start() {
	const root = document.getElementById("root");
	if (!root) throw new Error("Élément racine introuvable");
	const code = new URLSearchParams(location.hash.slice(1)).get("ocn");
	let token = "";
	if (code !== null) {
		history.replaceState(null, "", location.pathname + location.search);
		if (location.hostname === "127.0.0.1" && /^[\w-]{43}$/.test(code)) {
			try {
				const response = await fetch("/api/v1/desktop/session", {
					method: "POST",
					headers: { "X-OCN-Code": code },
					redirect: "error",
					signal: AbortSignal.timeout(10000),
				});
				if (response.ok) {
					const value: unknown = await response.json();
					if (typeof value === "string") token = value;
				}
			} catch (error) {
				if (
					!(
						error instanceof TypeError ||
						error instanceof DOMException ||
						error instanceof SyntaxError
					)
				)
					throw error;
			}
		}
	}
	createRoot(root).render(
		<App initialToken={token} loginError={code !== null && !token} />,
	);
}

void start();
