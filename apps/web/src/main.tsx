import {
	QueryClient,
	QueryClientProvider,
	useQuery,
} from "@tanstack/react-query";
import i18n from "i18next";
import { useState } from "react";
import { createRoot } from "react-dom/client";
import { initReactI18next, useTranslation } from "react-i18next";
import { type Machine, stats } from "./stats.ts";
import "./style.css";

void i18n.use(initReactI18next).init({
	lng: "fr",
	fallbackLng: "fr",
	resources: {
		fr: {
			translation: {
				network: "Réseau privé",
				title: "Vue d’ensemble",
				login: "Accéder au registre",
				key: "Jeton opérateur",
				logout: "Déconnexion",
				denied: "Jeton refusé. Déconnectez-vous pour réessayer.",
				error: "Registre indisponible.",
				loading: "Connexion au registre…",
				connected: "Nœuds en ligne",
				gpu: "Nœuds avec GPU en ligne",
				memory: "VRAM libre déclarée",
				nodes: "Machines inscrites",
				empty: "Aucune machine inscrite. Utilisez l’API d’inscription.",
				online: "En ligne",
				offline: "Hors ligne",
				waiting: "Aucun signal reçu",
				last: "Dernier signal",
				cpu: "Sans GPU",
				unit: "Mio",
				refresh: "Actualisation toutes les 10 s",
			},
		},
	},
});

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
		refetchInterval: 10000,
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
				</article>
			))}
		</>
	);
}

function App() {
	const { t } = useTranslation();
	const [token, setToken] = useState("");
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
		</main>
	);
}

const root = document.getElementById("root");
if (!root) throw new Error("Élément racine introuvable");
createRoot(root).render(<App />);
