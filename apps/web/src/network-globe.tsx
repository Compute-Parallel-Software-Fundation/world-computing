import {
	geoCentroid,
	geoDistance,
	geoGraticule10,
	geoOrthographic,
	geoPath,
} from "d3-geo";
import { useEffect, useRef, useState } from "react";
import { shapes } from "./countries";

type Marker = { id: string; code: string; name: string };
const graticule = geoGraticule10();
const centers = new Map(
	shapes.features.map((shape) => [String(shape.id), geoCentroid(shape)]),
);

export function NetworkGlobe({ markers }: { markers: Marker[] }) {
	const element = useRef<SVGSVGElement>(null);
	const [longitude, setLongitude] = useState(-10);
	useEffect(() => {
		const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
		let visible = false;
		const observer = new IntersectionObserver(([entry]) => {
			visible = entry?.isIntersecting ?? false;
		});
		if (element.current) observer.observe(element.current);
		const timer = window.setInterval(() => {
			if (visible && !motion.matches && !document.hidden)
				setLongitude((value) => (value + 0.48) % 360);
		}, 80);
		return () => {
			observer.disconnect();
			window.clearInterval(timer);
		};
	}, []);
	const projection = geoOrthographic()
		.translate([300, 300])
		.scale(252)
		.rotate([longitude, -20]);
	const path = geoPath(projection);
	const facing: [number, number] = [-longitude, 20];
	const represented = new Set(markers.map(({ id }) => id));
	return (
		<svg
			ref={element}
			viewBox="0 0 600 600"
			role="img"
			aria-label="Globe des pays déclarés avec accord explicite"
		>
			<circle
				cx="300"
				cy="300"
				r="272"
				fill="none"
				stroke="#63e6be"
				strokeOpacity=".2"
			/>
			<circle
				cx="300"
				cy="300"
				r="252"
				fill="#091e35"
				stroke="#65c7ed"
				strokeOpacity=".6"
			/>
			<path
				d={path(graticule) ?? ""}
				fill="none"
				stroke="#65c7ed"
				strokeOpacity=".17"
			/>
			{shapes.features.map((shape) => (
				<path
					key={String(shape.id)}
					d={path(shape) ?? ""}
					fill={represented.has(String(shape.id)) ? "#25876e" : "#1d455e"}
					stroke="#73bad0"
					strokeOpacity=".45"
					strokeWidth=".6"
				/>
			))}
			{markers.map(({ id, code, name }) => {
				const center = centers.get(id);
				if (!center || geoDistance(center, facing) >= Math.PI / 2) return null;
				const point = projection(center);
				if (!point) return null;
				return (
					<g key={code} transform={`translate(${point[0]},${point[1]})`}>
						<title>{name} · présence déclarée avec accord</title>
						<circle r="11" fill="#63e6be" fillOpacity=".18" />
						<circle r="4" fill="#a5ffe3" stroke="#082a27" />
						<text
							x="9"
							y="-9"
							fill="#e1fff5"
							stroke="#081221"
							strokeWidth="3"
							paintOrder="stroke"
							fontSize="12"
						>
							{name}
						</text>
					</g>
				);
			})}
		</svg>
	);
}
