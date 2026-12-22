import { geoNaturalEarth1, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import atlas from "world-atlas/countries-110m.json";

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
export const shapes = feature(topology, topology.objects.countries);
const path = geoPath(
	geoNaturalEarth1().fitExtent(
		[
			[5, 5],
			[945, 475],
		],
		shapes,
	),
);
export const countries = shapes.features.map((shape, index) => ({
	id: String(shape.id),
	index,
	d: path(shape) ?? "",
	center: path.centroid(shape),
}));
