import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
	Area,
	AreaChart,
	CartesianGrid,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { type Machine, livePower } from "./stats.ts";

export const supervisionFr = {
	supervision: "Supervision",
	power: "Puissance GPU",
	measured_one: "{{count}} GPU mesuré",
	measured_other: "{{count}} GPU mesurés",
	energy: "Énergie GPU estimée",
	coverage: "Intervalles mesurés uniquement",
	history: "Historique",
	live: "Suivi toutes les 2 s",
	period: "Période",
	metric: "Indicateur de performance",
	speedLabel: "Débit de génération",
	latencyLabel: "Latence d’inférence",
	noPower: "Aucune mesure de puissance sur cette période.",
	noPerf: "Aucune génération mesurée sur cette période.",
	load: "Charge des machines",
	workers: "Agents de calcul",
	noWorkers: "Aucun agent de calcul connecté.",
	noSensors: "Aucune sonde active.",
	tasks: "Activité des tâches",
	recent: "30 dernières sur 24 h · tâches en cours en premier",
	noTasks: "Aucune tâche sur les dernières 24 h.",
	job: "Tâche",
	route: "Exécution",
	duration: "Durée",
	status: "État",
	taskState: {
		running: "En cours",
		completed: "Terminées",
		failed: "Échecs",
		interrupted: "Interrompue",
	},
	rowState: {
		running: "En cours",
		completed: "Terminée",
		failed: "Échec",
		interrupted: "Interrompue",
	},
	workerState: { free: "Libre", busy: "En calcul", stale: "Sans signal" },
	monitorError: "Suivi des tâches indisponible.",
	historyError: "Historique indisponible.",
	unknown: "Non mesuré",
	privateNetwork: "Réseau privé",
};

type Point = {
	at: string;
	watts: number | null;
	cpu: number | null;
	gpu: number | null;
	speed: number | null;
	latency: number | null;
};
type History = { energy_wh: number | null; points: Point[] };
type Activity = {
	id: string;
	started_at: string;
	state: "running" | "completed" | "failed" | "interrupted";
	distributed: boolean;
	agents: string[];
	tokens: number | null;
	latency_ms: number | null;
	tokens_per_second: number | null;
};
type Snapshot = {
	agents: Record<string, "free" | "busy" | "stale">;
	tasks: Activity[];
	running: number;
	completed: number;
	failed: number;
};

function Trend({
	points,
	metric,
	title,
	unit,
	empty,
	short,
}: {
	points: Point[];
	metric: "watts" | "speed" | "latency" | "cpu" | "gpu";
	title: string;
	unit: string;
	empty: string;
	short: boolean;
}) {
	const { i18n } = useTranslation();
	const clock = new Intl.DateTimeFormat(i18n.language, {
		hour: "2-digit",
		minute: "2-digit",
		...(short ? { second: "2-digit" } : {}),
	});
	const color = metric === "watts" ? "#5eead4" : "#a5b4fc";
	const last = points.findLast((point) => point[metric] !== null)?.[metric];
	return (
		<figure className="min-w-0">
			<figcaption className="mb-3 flex flex-wrap justify-between gap-2 text-sm text-slate-300">
				{title}
				{last != null && (
					<span style={{ color }}>
						{last.toLocaleString(i18n.language, { maximumFractionDigits: 2 })}{" "}
						{unit}
					</span>
				)}
			</figcaption>
			{last == null ? (
				<p className="grid h-40 place-items-center rounded-xl border border-dashed border-slate-700 px-6 text-center text-sm text-slate-400">
					{empty}
				</p>
			) : (
				<div className="h-40">
					<ResponsiveContainer width="100%" height="100%">
						<AreaChart
							data={points}
							margin={{ top: 8, right: 18, left: -12, bottom: 0 }}
						>
							<CartesianGrid
								vertical={false}
								stroke="#334155"
								strokeDasharray="4 5"
							/>
							<XAxis
								dataKey="at"
								tickFormatter={(v: string) => clock.format(new Date(v))}
								minTickGap={28}
								fontSize={11}
								stroke="#94a3b8"
								tickLine={false}
								axisLine={false}
							/>
							<YAxis
								fontSize={11}
								stroke="#94a3b8"
								tickLine={false}
								axisLine={false}
								width={55}
							/>
							<Tooltip
								contentStyle={{
									background: "#0f172a",
									borderColor: "#475569",
									borderRadius: 12,
								}}
								labelFormatter={(v) => clock.format(new Date(String(v)))}
								formatter={(v) =>
									`${Number(v).toLocaleString(i18n.language, { maximumFractionDigits: 2 })} ${unit}`
								}
							/>
							<Area
								type="linear"
								dataKey={metric}
								name={title}
								stroke={color}
								strokeWidth={2}
								fill={color}
								fillOpacity={0.1}
								dot={{ r: 2, fill: color, strokeWidth: 0 }}
								isAnimationActive={false}
							/>
						</AreaChart>
					</ResponsiveContainer>
				</div>
			)}
		</figure>
	);
}

function Load({ name, value }: { name: string; value: number | null }) {
	const { t, i18n } = useTranslation();
	return (
		<div className="flex items-center gap-3 text-xs">
			<span>{name}</span>
			{value == null ? (
				<span className="text-slate-400">{t("unknown")}</span>
			) : (
				<>
					<meter
						className="h-3 min-w-0 flex-1"
						min={0}
						max={100}
						value={value}
						aria-label={name}
					/>
					<span className="w-14 text-right tabular-nums">
						{value.toLocaleString(i18n.language)} %
					</span>
				</>
			)}
		</div>
	);
}

export function Monitoring({
	token,
	nodes,
}: {
	token: string;
	nodes: Machine[];
}) {
	const { t, i18n } = useTranslation();
	const [minutes, setMinutes] = useState(60);
	const [metric, setMetric] = useState<"speed" | "latency" | "cpu" | "gpu">(
		"speed",
	);
	const metrics = {
		speed: [t("speedLabel"), t("speed")],
		latency: [t("latencyLabel"), "ms"],
		cpu: ["CPU", "%"],
		gpu: ["GPU", "%"],
	} as const;
	async function read<T>(suffix: string, signal: AbortSignal): Promise<T> {
		const response = await fetch(`/api/v1/monitoring${suffix}`, {
			headers: { Authorization: `Bearer ${token}` },
			signal,
		});
		if (!response.ok) throw new Error("monitoring");
		return response.json();
	}
	const current = useQuery({
		queryKey: ["monitoring"],
		queryFn: ({ signal }) => read<Snapshot>("", signal),
		refetchInterval: 2000,
		retry: false,
	});
	const history = useQuery({
		queryKey: ["history", minutes],
		queryFn: ({ signal }) =>
			read<History>(`/history?minutes=${minutes}`, signal),
		refetchInterval: 10000,
		retry: false,
	});
	const power = livePower(nodes);
	const sensors = nodes.filter((n) => n.online && n.telemetry);
	const data = current.isError ? undefined : current.data;
	const series = history.isError ? undefined : history.data;
	const format = (value: number | null | undefined, unit: string) =>
		value == null
			? "—"
			: `${value.toLocaleString(i18n.language, { maximumFractionDigits: 2 })} ${unit}`;
	const time = new Intl.DateTimeFormat(i18n.language, {
		hour: "2-digit",
		minute: "2-digit",
		second: "2-digit",
	});
	return (
		<section aria-label={t("supervision")} className="mt-8 space-y-4">
			<div className="flex flex-wrap items-center justify-between gap-3">
				<h2 className="text-xl font-bold">{t("supervision")}</h2>
				<fieldset
					aria-label={t("period")}
					className="flex gap-1 rounded-xl bg-slate-900 p-1 text-sm"
				>
					{[15, 60, 1440].map((m) => (
						<button
							key={m}
							type="button"
							aria-pressed={minutes === m}
							className="px-3 py-1.5 aria-pressed:bg-teal-300 aria-pressed:text-slate-950"
							onClick={() => setMinutes(m)}
						>
							{m === 15 ? "15 min" : `${m / 60} h`}
						</button>
					))}
				</fieldset>
			</div>
			<article>
				<div className="mb-6 flex flex-wrap items-end justify-between gap-4">
					<div>
						<p className="text-sm text-slate-300">
							{t("power")} · {t("measured", { count: power.count })}
						</p>
						<strong className="text-3xl tabular-nums text-teal-300">
							{format(power.watts, "W")}
						</strong>
					</div>
					<div>
						<p className="text-sm text-slate-300">{t("energy")}</p>
						<strong className="text-2xl tabular-nums">
							{format(series?.energy_wh, "Wh")}
						</strong>
						<p className="text-xs text-slate-400">{t("coverage")}</p>
					</div>
					<select
						aria-label={t("metric")}
						className="max-w-full rounded-lg border border-slate-600 bg-slate-950 p-2 text-sm"
						value={metric}
						onChange={(event) => {
							const value = event.target.value;
							if (
								value === "speed" ||
								value === "latency" ||
								value === "cpu" ||
								value === "gpu"
							)
								setMetric(value);
						}}
					>
						{Object.entries(metrics).map(([key, [title]]) => (
							<option key={key} value={key}>
								{title}
							</option>
						))}
					</select>
				</div>
				{history.isError ? (
					<p role="alert">{t("historyError")}</p>
				) : !series ? (
					<p role="status">{t("loading")}</p>
				) : (
					<div className="grid gap-6 md:grid-cols-2">
						<Trend
							points={series.points}
							metric="watts"
							title={`${t("history")} · W`}
							unit="W"
							empty={t("noPower")}
							short={minutes < 1440}
						/>
						<Trend
							points={series.points}
							metric={metric}
							title={metrics[metric][0]}
							unit={metrics[metric][1]}
							empty={t(
								metric === "cpu" || metric === "gpu" ? "unknown" : "noPerf",
							)}
							short={minutes < 1440}
						/>
					</div>
				)}
			</article>
			<div className="grid gap-4 md:grid-cols-2">
				<article className="space-y-3">
					<h3 className="font-semibold">{t("load")}</h3>
					{!sensors.length && (
						<p className="text-sm text-slate-400">{t("noSensors")}</p>
					)}
					{sensors.map(
						(n) =>
							n.telemetry && (
								<div key={n.id} className="space-y-1">
									<p className="flex justify-between gap-3 text-sm">
										<span className="break-all">{n.name}</span>
										<span className="shrink-0 text-teal-300">
											{format(n.telemetry.power_w, "W")}
										</span>
									</p>
									<Load name="CPU" value={n.telemetry.cpu_percent} />
									<Load name="GPU" value={n.telemetry.gpu_percent} />
								</div>
							),
					)}
				</article>
				<article className="space-y-3">
					<h3 className="font-semibold">{t("workers")}</h3>
					{current.isError && <p role="alert">{t("monitorError")}</p>}
					{data && !Object.keys(data.agents).length && (
						<p className="text-sm text-slate-400">{t("noWorkers")}</p>
					)}
					{data &&
						Object.entries(data.agents).map(([name, status]) => (
							<div key={name} className="flex justify-between gap-2 text-sm">
								<span className="break-all">{name}</span>
								<span
									className={
										status === "free" ? "text-teal-300" : "text-amber-200"
									}
								>
									{t(`workerState.${status}`)}
								</span>
							</div>
						))}
				</article>
			</div>
			{data && (
				<article>
					<div className="flex flex-wrap justify-between gap-2">
						<h3 className="font-semibold">{t("tasks")}</h3>
						<span className="text-xs text-teal-300">{t("live")}</span>
					</div>
					<p className="mt-1 text-xs text-slate-400">{t("recent")}</p>
					<div className="my-4 flex flex-wrap gap-4 text-sm">
						{(["running", "completed", "failed"] as const).map((state) => (
							<span key={state}>
								{t(`taskState.${state}`)} : <strong>{data[state]}</strong>
							</span>
						))}
					</div>
					{!data.tasks.length ? (
						<p className="text-sm text-slate-400">{t("noTasks")}</p>
					) : (
						<div className="max-h-72 overflow-auto">
							<table className="w-full text-left text-sm tabular-nums">
								<thead className="sticky top-0 bg-slate-900 text-slate-300">
									<tr>
										{[
											"job",
											"route",
											"status",
											"duration",
											"tokens",
											"speed",
										].map((k) => (
											<th className="whitespace-nowrap py-2 pr-5" key={k}>
												{t(k)}
											</th>
										))}
									</tr>
								</thead>
								<tbody>
									{data.tasks.map((task) => (
										<tr key={task.id} className="border-t border-slate-700">
											<td className="whitespace-nowrap py-2 pr-5">
												{time.format(new Date(task.started_at))}{" "}
												<span className="font-mono text-xs text-slate-400">
													#{task.id.slice(0, 8)}
												</span>
											</td>
											<td className="pr-5">
												{task.distributed
													? task.agents.join(" → ") || t("privateNetwork")
													: t("local")}
											</td>
											<td
												className={
													task.state === "completed"
														? "text-teal-300"
														: task.state === "running"
															? "text-amber-200"
															: "text-rose-300"
												}
											>
												{t(`rowState.${task.state}`)}
											</td>
											<td className="whitespace-nowrap pr-5">
												{format(task.latency_ms, "ms")}
											</td>
											<td>{task.tokens ?? "—"}</td>
											<td>{format(task.tokens_per_second, "")}</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					)}
				</article>
			)}
		</section>
	);
}
