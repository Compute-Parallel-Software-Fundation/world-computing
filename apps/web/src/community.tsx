import {
	QueryClient,
	QueryClientProvider,
	useQuery,
} from "@tanstack/react-query";
import { geoNaturalEarth1, geoPath } from "d3-geo";
import { lazy, Suspense, useState } from "react";
import { createRoot } from "react-dom/client";
import {
	Area,
	AreaChart,
	CartesianGrid,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import atlas from "world-atlas/countries-110m.json";
import type { CpuRegion } from "./Beta";
import "./community.css";

type Stats = {
	members: number;
	machines: number;
	online: number;
	gpus: number;
	active_gpus: number;
	installed_mib: number;
	total_mib: number;
	free_mib: number;
	watts: number | null;
	power_samples: number;
	countries: { country: string; owners: number; machines: number }[];
	codes: Record<string, string>;
	local?: boolean;
	measured_at?: string;
	cpu?: number | null;
	gpu?: number | null;
	temperature?: number | null;
	ram?: number;
	available?: number;
	speed?: number | null;
	tokens?: number | null;
};
type Reading = {
	at: number;
	healthy: boolean;
	cpu: string;
	cores: number;
	cpu_percent: number;
	ram_mib: number;
	available_mib: number;
	cards: {
		slot: number;
		name: string;
		total_mib: number;
		free_mib: number;
		usage_percent: number | null;
		temperature_c: number | null;
		power_w: number | null;
	}[];
};
const localBuild = import.meta.env.MODE !== "showcase";
const Beta = lazy(() => import("./Beta"));
const fmt = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });
const gib = (n: number) => `${fmt.format(n / 1024)} Gio`;
const regions = new Intl.DisplayNames("fr", { type: "region" });
const nameOf = (code: string) => regions.of(code) ?? code;
const clock = (seconds: number) =>
	new Date(seconds * 1000).toLocaleTimeString("fr-FR");

async function read<T>(url: string): Promise<T> {
	const res = await fetch(url, {
		headers: { "X-OCN": "monitor" },
		signal: AbortSignal.timeout(9000),
	});
	if (!res.ok) throw new Error(`HTTP ${res.status}`);
	return res.json();
}

function isAtlas(
	value: typeof atlas | Topology<{ countries: GeometryCollection }>,
): value is Topology<{ countries: GeometryCollection }> {
	return (
		value.type === "Topology" &&
		value.objects.countries.type === "GeometryCollection" &&
		value.transform?.scale.length === 2 &&
		value.transform.translate.length === 2
	);
}
if (!isAtlas(atlas)) throw new Error("Atlas invalide");
const topology: Topology<{ countries: GeometryCollection }> = atlas;
const shapes = feature(topology, topology.objects.countries);
const path = geoPath(
	geoNaturalEarth1().fitExtent(
		[
			[5, 5],
			[945, 475],
		],
		shapes,
	),
);
const countries = shapes.features.map((shape, index) => ({
	id: String(shape.id),
	index,
	d: path(shape) ?? "",
	center: path.centroid(shape),
}));

function CpuFlows({
	rows,
	codes,
}: {
	rows: CpuRegion[];
	codes: Record<string, string>;
}) {
	return (
		<div className="cpu-flows">
			<p>
				Coordinateur → PC volontaires · tracés schématiques, sans localisation
				IP.
			</p>
			<svg viewBox="0 0 950 510" aria-label="Flux CPU par pays déclaré">
				{countries.map((c) => (
					<path key={c.index} d={c.d} fill="var(--line)" stroke="var(--page)" />
				))}
				{rows.map((row) => {
					if (!row.country) return null;
					const code = codes[row.country];
					const center = countries.find((c) => c.id === code)?.center;
					if (!center) return null;
					const [x, y] = center;
					return (
						<g key={row.country}>
							{row.working > 0 && (
								<path
									d={`M475,490 Q${x},450 ${x},${y}`}
									fill="none"
									stroke="var(--mint)"
									strokeWidth={2}
								/>
							)}
							<circle
								cx={x}
								cy={y}
								r={6}
								fill={row.working ? "var(--mint)" : "var(--ink)"}
							>
								<title>
									{nameOf(row.country)} · {row.ready} disponibles ·{" "}
									{row.working} en calcul
								</title>
							</circle>
						</g>
					);
				})}
				<text x="475" y="505" textAnchor="middle">
					Coordinateur OCN
				</text>
			</svg>
			{!rows.length && <p>Aucun agent CPU actif.</p>}
			{rows.map((row) => (
				<p key={row.country ?? "unknown"}>
					{row.country ? nameOf(row.country) : "Pays non déclaré"} : {row.ready}{" "}
					disponibles · {row.working} en calcul
				</p>
			))}
		</div>
	);
}

function World({ stats: s }: { stats: Stats }) {
	const [selected, select] = useState("");
	const [zoom, setZoom] = useState(1);
	const codes = Object.keys(s.codes).sort((a, b) =>
		nameOf(a).localeCompare(nameOf(b), "fr"),
	);
	const reverse = new Map(codes.map((c) => [s.codes[c], c]));
	const shown = new Map(s.countries.map((row) => [row.country, row]));
	const current = shown.get(selected);
	const [cx, cy] = countries.find((c) => c.id === s.codes[selected])
		?.center ?? [475, 240];
	const width = 950 / zoom,
		height = 480 / zoom;
	const left = Math.min(950 - width, Math.max(0, cx - width / 2)),
		top = Math.min(480 - height, Math.max(0, cy - height / 2));
	return (
		<article className="world" id="carte">
			<div>
				<small>01 / Implantation</small>
				<h2>Carte mondiale</h2>
				<label>
					Pays déclaré
					<select value={selected} onChange={(e) => select(e.target.value)}>
						<option value="">Monde entier</option>
						{codes.map((code) => (
							<option key={code} value={code}>
								{nameOf(code)}
							</option>
						))}
					</select>
				</label>
				<p aria-live="polite">
					{current
						? `${current.owners} propriétaire${current.owners > 1 ? "s" : ""} · ${current.machines} PC`
						: selected
							? "Aucun PC déclaré dans ce pays."
							: `${s.countries.length} pays représenté${s.countries.length > 1 ? "s" : ""}.`}
				</p>
				<p>
					Un seul propriétaire suffit pour afficher un pays déclaré. Aucune
					localisation par IP.
				</p>
				<div className="tools">
					<button
						type="button"
						aria-label="Zoom arrière"
						disabled={zoom === 1}
						onClick={() => setZoom(zoom - 1)}
					>
						−
					</button>
					<button
						type="button"
						aria-label="Zoom avant"
						disabled={zoom === 6}
						onClick={() => setZoom(zoom + 1)}
					>
						+
					</button>
					<button
						type="button"
						onClick={() => {
							select("");
							setZoom(1);
						}}
					>
						Réinitialiser
					</button>
				</div>
			</div>
			<svg
				viewBox={`${left} ${top} ${width} ${height}`}
				aria-label="Pays déclarés, sélection également disponible dans la liste"
			>
				{countries.map((c) => {
					const code = reverse.get(c.id);
					const row = code ? shown.get(code) : undefined;
					return (
						// biome-ignore lint/a11y/useSemanticElements: un bouton HTML ne peut pas représenter un tracé SVG.
						<path
							role="button"
							tabIndex={
								code && (selected === code || (!selected && code === "CH"))
									? 0
									: -1
							}
							aria-disabled={!code}
							aria-pressed={code === selected}
							aria-label={code ? nameOf(code) : "Territoire non référencé"}
							key={c.index}
							d={c.d}
							fill={
								code && code === selected
									? "var(--ink)"
									: row
										? "var(--mint)"
										: "var(--line)"
							}
							stroke="var(--page)"
							strokeWidth={1 / zoom}
							onClick={() => code && select(code)}
							onKeyDown={(event) => {
								if (code && (event.key === "Enter" || event.key === " ")) {
									event.preventDefault();
									select(code);
								}
							}}
						>
							<title>
								{code ? nameOf(code) : "Territoire"}
								{row ? ` · ${row.machines} PC` : ""}
							</title>
						</path>
					);
				})}
			</svg>
		</article>
	);
}

function Tile({
	label,
	value,
	hint,
}: {
	label: string;
	value: string | number;
	hint: string;
}) {
	return (
		<article>
			<small>{label}</small>
			<strong>{value}</strong>
			<span>{hint}</span>
		</article>
	);
}
function Power(p: Reading) {
	const measured = p.cards.flatMap((c) =>
		c.power_w === null ? [] : [c.power_w],
	);
	return measured.length ? measured.reduce((a, b) => a + b, 0) : null;
}
function Local() {
	const query = useQuery({
		queryKey: ["local"],
		queryFn: () => read<{ points: Reading[] }>("/community/local"),
		refetchInterval: 5000,
	});
	const [metric, setMetric] = useState("watts");
	const [minutes, setMinutes] = useState(5);
	if (query.isError)
		return (
			<p role="alert">
				Sonde locale indisponible. Nouvelle tentative automatique.
			</p>
		);
	const points = query.data?.points ?? [],
		last = points.at(-1);
	if (!last) return <p>Lecture des capteurs…</p>;
	const period = points.filter((p) => p.at >= last.at - minutes * 60);
	let energy = 0,
		intervals = 0;
	const data = period.flatMap((p, i) => {
		const watts = Power(p),
			prev = period[i - 1],
			before = prev ? Power(prev) : null;
		const gap = prev && p.at - prev.at > 15;
		if (prev && !gap && before !== null && watts !== null) {
			energy += ((before + watts) * (p.at - prev.at)) / 7200;
			intervals++;
		}
		const gpu = p.cards.flatMap((c) =>
			c.usage_percent === null ? [] : [c.usage_percent],
		);
		const point = {
			at: p.at,
			watts,
			cpu: p.cpu_percent,
			gpu: gpu.length ? gpu.reduce((a, b) => a + b, 0) / gpu.length : null,
		};
		return gap
			? [{ at: p.at - 1, watts: null, cpu: null, gpu: null }, point]
			: [point];
	});
	const watts = Power(last);
	return (
		<div className="local">
			<small>02 / Poste de développement · {clock(last.at)}</small>
			<h2>Supervision locale</h2>
			<p>
				Mesures de ce PC seulement, hors registre et jamais publiées.
				Actualisation toutes les 5 s lorsque la page est active.
			</p>
			<div className="tiles">
				<Tile
					label="Coordinateur"
					value={last.healthy ? "Actif" : "Indisponible"}
					hint="API privée · 58421"
				/>
				<Tile
					label="CPU"
					value={`${fmt.format(last.cpu_percent)} %`}
					hint={`${last.cpu} · ${last.cores} cœurs`}
				/>
				<Tile
					label="RAM disponible"
					value={gib(last.available_mib)}
					hint={`sur ${gib(last.ram_mib)}`}
				/>
				<Tile
					label="Puissance GPU"
					value={watts === null ? "—" : `${fmt.format(watts)} W`}
					hint={`${last.cards.length} GPU détecté(s)`}
				/>
				<Tile
					label="Énergie GPU estimée"
					value={intervals ? `${fmt.format(energy)} Wh` : "—"}
					hint="Intervalles mesurés uniquement"
				/>
				{last.cards.map((c) => (
					<Tile
						key={c.slot}
						label={`GPU ${c.slot} · ${c.name}`}
						value={`${c.usage_percent ?? "—"} % · ${c.temperature_c ?? "—"} °C`}
						hint={`${gib(c.free_mib)} libres sur ${gib(c.total_mib)}`}
					/>
				))}
			</div>
			<article className="chart">
				<div className="tools">
					<h3>Historique</h3>
					<select
						aria-label="Indicateur de performance"
						value={metric}
						onChange={(e) => setMetric(e.target.value)}
					>
						<option value="watts">Puissance GPU (W)</option>
						<option value="gpu">Charge GPU moyenne (%)</option>
						<option value="cpu">Charge CPU (%)</option>
					</select>
					<select
						aria-label="Période"
						value={minutes}
						onChange={(e) => setMinutes(Number(e.target.value))}
					>
						{[5, 15, 60].map((t) => (
							<option key={t} value={t}>
								{t} min
							</option>
						))}
					</select>
				</div>
				<ResponsiveContainer width="100%" height={220}>
					<AreaChart data={data}>
						<CartesianGrid vertical={false} stroke="var(--line)" />
						<XAxis
							stroke="var(--muted)"
							dataKey="at"
							type="number"
							domain={["dataMin", "dataMax"]}
							tickFormatter={clock}
							minTickGap={36}
						/>
						<YAxis width={48} stroke="var(--muted)" />
						<Tooltip
							contentStyle={{
								background: "var(--surface)",
								borderColor: "var(--line)",
							}}
							labelFormatter={(v) => clock(Number(v))}
						/>
						<Area
							dataKey={metric}
							name={metric === "watts" ? "W" : "%"}
							stroke="var(--mint)"
							fill="var(--mint)"
							fillOpacity={0.09}
							dot={{ r: 2 }}
							isAnimationActive={false}
						/>
					</AreaChart>
				</ResponsiveContainer>
				<p>
					Les tâches, agents, débits et latences d’inférence restent dans le{" "}
					<a href="http://127.0.0.1:58421/">tableau privé</a> (ouverture via
					l’icône OCN).
				</p>
			</article>
		</div>
	);
}
function Performance({ stats: s, points }: { stats: Stats; points: Stats[] }) {
	const [metric, setMetric] = useState("watts");
	const value = (n: number | null | undefined, unit: string) =>
		n == null ? "—" : `${fmt.format(n)} ${unit}`;
	return (
		<>
			<div className="tiles local">
				<Tile
					label="CPU"
					value={value(s.cpu, "%")}
					hint="Charge moyenne des PC en ligne"
				/>
				<Tile
					label="GPU"
					value={value(s.gpu, "%")}
					hint={`Température moyenne : ${value(s.temperature, "°C")}`}
				/>
				<Tile
					label="RAM disponible"
					value={s.ram ? gib(s.available ?? 0) : "—"}
					hint={s.ram ? `sur ${gib(s.ram)}` : "Aucun relevé"}
				/>
				<Tile
					label="Tokens générés · 24 h"
					value={s.tokens == null ? "—" : fmt.format(s.tokens)}
					hint="Générations locales terminées"
				/>
				<Tile
					label="Débit moyen · 24 h"
					value={value(s.speed, "tokens/s")}
					hint="Moyenne par génération mesurée"
				/>
			</div>
			<article className="chart">
				<div className="tools">
					<h3>Performances du réseau</h3>
					<select
						aria-label="Mesure réseau"
						value={metric}
						onChange={(e) => setMetric(e.target.value)}
					>
						<option value="watts">Puissance GPU (W)</option>
						<option value="gpu">Charge GPU (%)</option>
						<option value="cpu">Charge CPU (%)</option>
						<option value="speed">Débit (tokens/s)</option>
						<option value="tokens">Tokens sur 24 h</option>
					</select>
				</div>
				<ResponsiveContainer width="100%" height={220}>
					<AreaChart data={points}>
						<CartesianGrid vertical={false} stroke="var(--line)" />
						<XAxis
							stroke="var(--muted)"
							dataKey="measured_at"
							tickFormatter={(v) => new Date(v).toLocaleTimeString("fr-FR")}
							minTickGap={36}
						/>
						<YAxis width={56} stroke="var(--muted)" />
						<Tooltip
							contentStyle={{
								background: "var(--surface)",
								borderColor: "var(--line)",
							}}
							labelFormatter={(v) =>
								new Date(String(v)).toLocaleTimeString("fr-FR")
							}
						/>
						<Area
							dataKey={metric}
							stroke="var(--mint)"
							fill="var(--mint)"
							fillOpacity={0.1}
							dot={{ r: 2 }}
							isAnimationActive={false}
						/>
					</AreaChart>
				</ResponsiveContainer>
				<p>
					Historique de cette page · 90 relevés maximum. Les statistiques de
					génération concernent les PC en ligne qui les partagent. Les valeurs
					sont déclaratives.
				</p>
			</article>
		</>
	);
}
function Dashboard() {
	const codes = useQuery({
		queryKey: ["codes"],
		queryFn: () => read<Stats["codes"]>("/membres/codes.json"),
		enabled: !localBuild,
		staleTime: Infinity,
	});
	const query = useQuery({
		queryKey: ["stats"],
		queryFn: async ({ client }) => {
			if (localBuild) return [await read<Stats>("/community/stats")];
			const next = await read<Omit<Stats, "codes">>("/api/network");
			const previous = client.getQueryData<Stats[]>(["stats"]) ?? [];
			return [...previous.slice(-89), { ...next, codes: codes.data ?? {} }];
		},
		enabled: localBuild || !!codes.data,
		refetchInterval: localBuild ? 10000 : 20000,
	});
	const s = query.data?.at(-1);
	return (
		<>
			<header>
				<a className="brand" href="/">
					OpenCompute <span>Network</span>
				</a>
				<nav>
					<a href="#carte">Carte mondiale</a>
					{!localBuild && <a href="#beta">Bêta Entra</a>}
					<a href="/#prerequis">Pilotes et modèle GGUF</a>
					<a href="/">Projet ↗</a>
				</nav>
				{!localBuild && <div id="account" />}
			</header>
			<main>
				{(codes.isError || query.isError) && (
					<p role="alert">
						Actualisation impossible. Les dernières valeurs peuvent être
						périmées.
					</p>
				)}
				{!s && query.isPending && !codes.isError && (
					<p>Chargement du réseau…</p>
				)}
				{s && (
					<>
						<p className="tag">
							<i />{" "}
							{s.measured_at
								? `Azure · toutes les 20 s · relevé du ${new Date(s.measured_at).toLocaleString("fr-FR")}`
								: "Observatoire public · actualisation toutes les 10 s"}
						</p>
						<h1>
							Le réseau <em>en chiffres.</em>
						</h1>
						<p>
							<strong>Observatoire public.</strong> La télémétrie ne donne aucun
							droit de calcul. La bêta CPU nécessite une autorisation distincte
							et un démarrage volontaire. L’inférence reste privée.
						</p>
						<div className="tiles">
							<Tile
								label="Membres"
								value={s.members}
								hint={localBuild ? "Comptes actifs" : "Contributeurs distincts"}
							/>
							<Tile
								label="PC enregistrés"
								value={s.machines}
								hint={`${s.online} en ligne`}
							/>
							<Tile
								label="GPU déclarés"
								value={s.gpus}
								hint={`${s.active_gpus} sur les PC en ligne`}
							/>
							<Tile
								label="VRAM installée"
								value={gib(s.installed_mib)}
								hint={`${gib(s.total_mib)} en ligne`}
							/>
							<Tile
								label="VRAM libre"
								value={gib(s.free_mib)}
								hint="PC en ligne uniquement"
							/>
							<Tile
								label="Puissance GPU"
								value={s.watts === null ? "—" : `${fmt.format(s.watts)} W`}
								hint={`${s.power_samples} GPU mesurés`}
							/>
						</div>
						<World stats={s} />
						<article className="capacity">
							<h3>Disponibilité du réseau</h3>
							{(
								[
									["PC en ligne", s.online, s.machines],
									["GPU en ligne", s.active_gpus, s.gpus],
									["VRAM libre (Mio)", s.free_mib, s.total_mib],
								] as const
							).map(([label, n, total]) => (
								<label key={label}>
									{label}
									<progress value={n} max={total || 1} />
									<b>
										{n} / {total}
									</b>
								</label>
							))}
							<p>
								{!s.machines ? "Aucun PC enregistré. " : ""}Un PC est en ligne
								durant 60 s après son dernier signal. La VRAM de plusieurs GPU
								ne forme pas une mémoire unique.
							</p>
						</article>
						{localBuild && s.local && <Local />}
						{!localBuild && <Performance stats={s} points={query.data ?? []} />}
					</>
				)}
				{!localBuild && (
					<Suspense fallback={<p>Chargement de la bêta…</p>}>
						<Beta
							renderFlows={(rows) => (
								<CpuFlows rows={rows} codes={codes.data ?? {}} />
							)}
						/>
					</Suspense>
				)}
			</main>
			<footer>
				<a href="/">← Portail</a>
				<a href="/LICENSE.txt">AGPL-3.0</a>
				<span>Carte · Natural Earth</span>
			</footer>
		</>
	);
}
const root = document.getElementById("root");
if (!root) throw new Error("Racine introuvable");
createRoot(root).render(
	<QueryClientProvider
		client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
	>
		<Dashboard />
	</QueryClientProvider>,
);
