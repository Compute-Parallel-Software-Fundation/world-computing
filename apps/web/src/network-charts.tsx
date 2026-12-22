import { useState } from "react";
import {
	Area,
	AreaChart,
	Bar,
	BarChart,
	CartesianGrid,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import type { Snapshot } from "./observatory";

const metrics = {
	online: "PC en ligne",
	devices: "Appareils partagés",
	cpu: "Cœurs CPU déclarés",
	gpu: "GPU déclarés",
	ram: "RAM déclarée (Gio)",
	vram: "VRAM déclarée (Gio)",
};
export type Reading = Pick<Snapshot, keyof typeof metrics> & { at: number };
const tooltip = { background: "var(--surface)", borderColor: "var(--line)" };
const clock = (at: number) =>
	new Date(at).toLocaleTimeString("fr-FR", {
		hour: "2-digit",
		minute: "2-digit",
	});

export default function NetworkCharts({
	readings,
	history,
}: {
	readings: Reading[];
	history: Snapshot["history"];
}) {
	const [metric, setMetric] = useState<keyof typeof metrics>("online");
	const [minutes, setMinutes] = useState(15);
	const last = readings.at(-1);
	const points = last
		? readings.filter((r) => r.at >= last.at - minutes * 60000)
		: [];
	return (
		<div className="modes network-charts">
			<article>
				<h3>Suivi du réseau</h3>
				<div className="admin-tools">
					<select
						aria-label="Mesure réseau"
						value={metric}
						onChange={(event) =>
							setMetric(event.target.value as keyof typeof metrics)
						}
					>
						{Object.entries(metrics).map(([key, label]) => (
							<option key={key} value={key}>
								{label}
							</option>
						))}
					</select>
					<select
						aria-label="Période"
						value={minutes}
						onChange={(event) => setMinutes(Number(event.target.value))}
					>
						{[5, 15, 60].map((n) => (
							<option key={n} value={n}>
								{n} min
							</option>
						))}
					</select>
				</div>
				<ResponsiveContainer width="100%" height={200}>
					<AreaChart data={points} margin={{ right: 20 }}>
						<CartesianGrid vertical={false} stroke="var(--line)" />
						<XAxis
							dataKey="at"
							type="number"
							domain={["dataMin", "dataMax"]}
							ticks={points.map((p) => p.at)}
							tickFormatter={clock}
							minTickGap={25}
							stroke="var(--muted)"
						/>
						<YAxis width={50} allowDecimals={false} stroke="var(--muted)" />
						<Tooltip
							contentStyle={tooltip}
							labelFormatter={(value) => clock(Number(value))}
						/>
						<Area
							dataKey={metric}
							name={metrics[metric]}
							stroke="var(--mint)"
							fill="var(--mint)"
							fillOpacity={0.18}
							dot={{ r: 3 }}
							isAnimationActive={false}
						/>
					</AreaChart>
				</ResponsiveContainer>
				<p>
					Relevés depuis l’ouverture de l’administration, uniquement quand la
					page est visible.{" "}
					{points.length === 1 && "La courbe apparaîtra au prochain relevé."}
				</p>
			</article>
			<article>
				<h3>Partages sur 7 jours</h3>
				<p>Nouvelles déclarations encore actives, par jour UTC.</p>
				<ResponsiveContainer width="100%" height={200}>
					<BarChart data={history}>
						<CartesianGrid vertical={false} stroke="var(--line)" />
						<XAxis
							dataKey="day"
							tickFormatter={(day: string) =>
								day.slice(5).split("-").reverse().join("/")
							}
							stroke="var(--muted)"
						/>
						<YAxis width={36} allowDecimals={false} stroke="var(--muted)" />
						<Tooltip contentStyle={tooltip} cursor={{ fill: "var(--line)" }} />
						<Bar
							dataKey="n"
							name="Déclarations"
							fill="var(--rose)"
							radius={[5, 5, 0, 0]}
							isAnimationActive={false}
						/>
					</BarChart>
				</ResponsiveContainer>
				{history.every(({ n }) => !n) && (
					<p>Aucune nouvelle déclaration encore active sur cette période.</p>
				)}
			</article>
		</div>
	);
}
