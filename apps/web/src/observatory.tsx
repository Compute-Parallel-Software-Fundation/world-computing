import { QueryClient, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { countries } from "./countries";
import type { DatabaseClient } from "./network";
import { NetworkGlobe } from "./network-globe";

const labels = {
	cpu: "Cœurs CPU",
	gpu: "GPU",
	ram: "RAM (Gio)",
	vram: "VRAM (Gio)",
};
const limits = {
	cpu: [1, 4096],
	gpu: [0, 128],
	ram: [1, 65536],
	vram: [0, 16384],
};
export type Capacities = { [K in keyof typeof labels]: number | null } & {
	country: string | null;
};
export type Snapshot = Record<
	keyof typeof labels | "members" | "devices" | "online",
	number
> & {
	verified: number;
	primes: number;
	gpu_verified?: number;
	gpu_us?: number | null;
	countries: Record<string, number>;
	history: { day: string; n: number }[];
};

// ISO 3166 : identifiants numériques de Natural Earth et codes pour Intl.
const codes = new Map(
	`004AF 008AL 010AQ 012DZ 024AO 031AZ 032AR 036AU 040AT 044BS 050BD 051AM 056BE 064BT 068BO 070BA 072BW 076BR 084BZ 090SB 096BN 100BG 104MM 108BI 112BY 116KH 120CM 124CA 140CF 144LK 148TD 152CL 156CN 158TW 170CO 178CG 180CD 188CR 191HR 192CU 196CY 203CZ 204BJ 208DK 214DO 218EC 222SV 226GQ 231ET 232ER 233EE 238FK 242FJ 246FI 250FR 260TF 262DJ 266GA 268GE 270GM 275PS 276DE 288GH 300GR 304GL 320GT 324GN 328GY 332HT 340HN 348HU 352IS 356IN 360ID 364IR 368IQ 372IE 376IL 380IT 384CI 388JM 392JP 398KZ 400JO 404KE 408KP 410KR 414KW 417KG 418LA 422LB 426LS 428LV 430LR 434LY 440LT 442LU 450MG 454MW 458MY 466ML 478MR 484MX 496MN 498MD 499ME 504MA 508MZ 512OM 516NA 524NP 528NL 540NC 548VU 554NZ 558NI 562NE 566NG 578NO 586PK 591PA 598PG 600PY 604PE 608PH 616PL 620PT 624GW 626TL 630PR 634QA 642RO 643RU 646RW 682SA 686SN 688RS 694SL 703SK 704VN 705SI 706SO 710ZA 716ZW 724ES 728SS 729SD 732EH 740SR 748SZ 752SE 756CH 760SY 762TJ 764TH 768TG 780TT 784AE 788TN 792TR 795TM 800UG 804UA 807MK 818EG 826GB 834TZ 840US 854BF 858UY 860UZ 862VE 887YE 894ZM`
		.split(" ")
		.map((pair) => [pair.slice(0, 3), pair.slice(3)]),
);
const regions = new Intl.DisplayNames("fr", { type: "region" });
const options = Array.from(codes.values(), (code) => ({
	code,
	name: regions.of(code) ?? code,
})).sort((a, b) => a.name.localeCompare(b.name, "fr"));
const query = new QueryClient();
const queryKey = ["observatory"];
export function refreshStats() {
	void query.invalidateQueries({ queryKey });
}

export type CountrySettings = {
	country: string | null;
	globe_visible: boolean;
};

export function CountryVisibility({
	value,
	busy,
	save,
}: {
	value: CountrySettings & Pick<Capacities, "cpu">;
	busy: boolean;
	save: (value: CountrySettings) => void;
}) {
	const [country, setCountry] = useState(value.country ?? "");
	const [visible, setVisible] = useState(value.globe_visible);
	return (
		<details>
			<summary>Pays et visibilité sur le globe</summary>
			<p>
				Après accord, le pays est public dès un participant, sans nom, adresse
				précise ni compteur. Le repère indique un pays déclaré, pas une machine
				en ligne. Décochez pour retirer cet accord.
			</p>
			<form
				onSubmit={(event) => {
					event.preventDefault();
					save({
						country: country || null,
						globe_visible: !!country && visible,
					});
				}}
			>
				<label>
					Pays déclaré (facultatif)
					<select
						value={country}
						onChange={(event) => {
							setCountry(event.target.value);
							setVisible(false);
						}}
					>
						<option value="">Non déclaré</option>
						{options.map(({ code, name }) => (
							<option key={code} value={code}>
								{name}
							</option>
						))}
					</select>
				</label>
				<label>
					<input
						type="checkbox"
						checked={visible}
						disabled={!country || value.cpu === null}
						onChange={(event) => setVisible(event.target.checked)}
					/>
					J’accepte d’afficher mon pays sur le globe, même si je suis seul.
				</label>
				{value.cpu === null && <p>Activez d’abord le partage des capacités.</p>}
				<button type="submit" disabled={busy || value.cpu === null}>
					Enregistrer le pays et mon choix
				</button>
			</form>
		</details>
	);
}

export function HomeGlobe({ db }: { db: DatabaseClient }) {
	const { data, isError, refetch } = useQuery(
		{
			queryKey: [...queryKey, "globe"],
			queryFn: async ({ signal }) => {
				const { data, error } = await db
					.rpc("globe_countries", {})
					.abortSignal(signal);
				if (error) throw error;
				return data;
			},
			refetchInterval: 60000,
			retry: 1,
		},
		query,
	);
	const represented = new Set(data ?? []);
	const markers = Array.from(codes, ([id, code]) => ({
		id,
		code,
		name: regions.of(code) ?? code,
	})).filter(({ code }) => represented.has(code));
	return (
		<>
			<NetworkGlobe markers={markers} />
			<figcaption>
				{isError ? (
					<span role="alert">
						Pays indisponibles.{" "}
						<button type="button" onClick={() => refetch()}>
							Réessayer
						</button>
					</span>
				) : !data ? (
					"Chargement des pays…"
				) : data.length ? (
					<>
						Pays représentés avec accord :{" "}
						{data.map((code) => regions.of(code) ?? code).join(" · ")}
					</>
				) : (
					"Aucun pays rendu visible avec accord pour le moment."
				)}
				<br />
				Pays déclaré, sans géolocalisation individuelle.{" "}
				<a href="#compte">Gérer mon accord</a>
			</figcaption>
		</>
	);
}

export function Declaration({
	value,
	busy,
	save,
}: {
	value: Capacities;
	busy: boolean;
	save: (values: Capacities) => void;
}) {
	const [invalid, setInvalid] = useState(false);
	const shared = value.cpu !== null;
	return (
		<details>
			<summary>
				{shared
					? "Participation active · modifier ou retirer"
					: "Participer à l’observatoire"}
			</summary>
			<p>
				Les totaux mondiaux sont publics dès le premier partage et peuvent
				révéler vos capacités si vous êtes seul. Pays facultatif : compteurs à
				partir de trois membres, présence sur le globe uniquement avec votre
				accord distinct. Le retrait supprime aussi votre participation de
				l’historique.
			</p>
			<form
				key={JSON.stringify(value)}
				onSubmit={(event) => {
					event.preventDefault();
					const data = new FormData(event.currentTarget);
					const gpu = Number(data.get("gpu")),
						vram = Number(data.get("vram"));
					setInvalid(!gpu && !!vram);
					if (!gpu && vram) return;
					save({
						cpu: Number(data.get("cpu")),
						ram: Number(data.get("ram")),
						gpu,
						vram,
						country: String(data.get("country")) || null,
					});
				}}
			>
				<label>
					Pays de l’appareil
					<select name="country" defaultValue={value.country ?? ""}>
						<option value="">Non déclaré</option>
						{options.map(({ code, name }) => (
							<option key={code} value={code}>
								{name}
							</option>
						))}
					</select>
				</label>
				{(Object.keys(labels) as (keyof typeof labels)[]).map((k) => (
					<label key={k}>
						{labels[k]}
						<input
							name={k}
							type="number"
							required
							min={limits[k][0]}
							max={limits[k][1]}
							defaultValue={value[k] ?? undefined}
						/>
					</label>
				))}
				{invalid && <p role="alert">Sans GPU, indiquez 0 Gio de VRAM.</p>}
				<button type="submit" disabled={busy}>
					{shared ? "Mettre à jour" : "Partager dans les totaux publics"}
				</button>
				{shared && (
					<button
						type="button"
						disabled={busy}
						onClick={() => {
							setInvalid(false);
							save({
								country: null,
								cpu: null,
								gpu: null,
								ram: null,
								vram: null,
							});
						}}
					>
						Retirer ma participation
					</button>
				)}
			</form>
		</details>
	);
}

export function Observatory({ db }: { db: DatabaseClient }) {
	const [selected, setSelected] = useState("");
	const { data, isError, dataUpdatedAt, refetch } = useQuery(
		{
			queryKey,
			queryFn: async ({ signal }) => {
				const { data, error } = await db
					.rpc("observatory", {})
					.abortSignal(signal);
				if (error) throw error;
				return data;
			},
			refetchInterval: 60000,
			retry: 1,
		},
		query,
	);
	if (isError)
		return (
			<p role="alert">
				Observatoire indisponible.{" "}
				<button type="button" onClick={() => refetch()}>
					Réessayer
				</button>
			</p>
		);
	if (!data) return <p>Chargement des participations…</p>;
	const totals = {
		members: "Membres participants",
		devices: "Appareils déclarés",
		online: "Clients installés en ligne",
		...labels,
	};
	const count = data.countries[selected];
	const peak = Math.max(1, ...data.history.map((row) => row.n));
	return (
		<>
			<p>
				Actualisé à {new Date(dataUpdatedAt).toLocaleTimeString("fr-FR")} ·
				chaque minute lorsque cet onglet est visible.
			</p>
			<div className="totals">
				{(Object.keys(totals) as (keyof typeof totals)[]).map((k) => (
					<article key={k}>
						<strong>{data[k].toLocaleString("fr-FR")}</strong>
						{totals[k]}
					</article>
				))}
			</div>
			<div className="panels">
				<article>
					<small>Projet CPU · démonstration</small>
					<h3>Nombres premiers sous un million</h3>
					<progress
						max={4}
						value={data.verified}
						aria-label="Lots CPU validés"
					/>
					<p>
						{data.verified}/4 lots validés ·{" "}
						{data.primes.toLocaleString("fr-FR")} nombres premiers{" "}
						{data.verified === 4 ? "au total" : "dans les lots validés"}
					</p>
					<p>
						{data.verified === 4
							? "Projet terminé. Aucun autre lot à calculer."
							: "Chaque lot couvre 250 000 entiers. Le serveur compare le résultat à une valeur de référence."}
					</p>
				</article>
				<article>
					<h3>Participer avec Windows</h3>
					<p>
						Le partage matériel ne démarre aucun calcul. Dans le{" "}
						<a href="#windows">client 2.6.1 LTS</a>, autorisez un seul lot CPU à la
						fois : un thread avec pauses, dix secondes de calcul maximum.
						Annulation possible avant soumission.
					</p>
					<p>
						Aucun code téléchargé. Un lot CPU ne sollicite pas le GPU. Un lot
						non rendu redevient disponible après une minute.
					</p>
				</article>
			</div>
			<div className="panels">
				<article>
					<small>Projet GPU · démonstration</small>
					<h3>Produit matriciel FP32 · 512 × 512</h3>
					{data.gpu_verified === undefined ? (
						<p>Projet pas encore activé sur ce serveur.</p>
					) : (
						<>
							<progress
								max={4}
								value={data.gpu_verified}
								aria-label="Lots GPU validés"
							/>
							<p>
								{data.gpu_verified}/4 lots validés ·{" "}
								{(data.gpu_verified * 65536).toLocaleString("fr-FR")} valeurs
								vérifiées
							</p>
							<p>
								{data.gpu_us == null
									? "Aucune mesure disponible."
									: `Temps GPU cumulé déclaré : ${data.gpu_us.toLocaleString("fr-FR")} µs, hors transferts.`}
							</p>
							{data.gpu_verified === 4 && <p>Projet GPU terminé.</p>}
						</>
					)}
				</article>
				<article>
					<h3>Accord GPU distinct</h3>
					<p>
						Dans le client 2.6.1 LTS, chaque clic sur le bouton GPU autorise un lot
						de 128 lignes sur NVIDIA OpenCL. Le partage matériel et le calcul
						CPU ne donnent aucun accord GPU.
					</p>
					<p>
						1,5 Mio de matrices. Contrôle NVML avant chaque tranche : arrêt à 80
						°C, si la sonde manque ou si moins de 512 Mio sont libres. Résultats
						vérifiés par le serveur, durées non certifiées.
					</p>
				</article>
			</div>
			<div className="panels">
				<article>
					<h3>Appareils par pays</h3>
					<svg
						viewBox="0 0 950 480"
						role="img"
						aria-label="Pays représentés en rouge, carte Natural Earth"
					>
						{countries.map((c) => {
							const code = codes.get(c.id);
							const n = code && data.countries[code];
							return (
								<path
									key={c.index}
									d={c.d}
									stroke="var(--page)"
									fill={
										code && selected === code
											? "var(--ink)"
											: n
												? "var(--mint)"
												: "#475463"
									}
									onPointerUp={code ? () => setSelected(code) : undefined}
								>
									<title>
										{code
											? `${regions.of(code)} · ${n ?? "Non publié"}`
											: "Non référencé"}
									</title>
								</path>
							);
						})}
					</svg>
					<select
						aria-label="Explorer la carte"
						value={selected}
						onChange={(e) => setSelected(e.target.value)}
					>
						<option value="">Explorer un pays</option>
						{options.map(({ code, name }) => (
							<option key={code} value={code}>
								{name}
								{data.countries[code] ? ` · ${data.countries[code]}` : ""}
							</option>
						))}
					</select>
					<p aria-live="polite">
						{selected &&
							(count
								? `Appareils déclarés : ${count}. `
								: "Chiffre non publié. ")}
						Seuil : trois membres distincts par pays. Carte : Natural Earth.
					</p>
				</article>
				<article>
					<h3>7 derniers jours</h3>
					<p>Nouvelles déclarations encore actives, par jour UTC.</p>
					{data.history.map(({ day, n }) => (
						<div className="daily" key={day}>
							<time dateTime={day}>
								{day.slice(5).split("-").reverse().join("/")}
							</time>
							<meter min={0} max={peak} value={n} aria-label={day} />
							<b>{n}</b>
						</div>
					))}
					{!data.devices && (
						<p>
							Aucune participation pour le moment.{" "}
							<a href="#compte">Participer</a>
						</p>
					)}
				</article>
			</div>
		</>
	);
}
